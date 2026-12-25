"""Fine assessment, calculation, payment recording, and waiver service."""

import oracledb
from flask import current_app
from app.database import fetch_all, fetch_one, fetch_scalar, get_db_connection, extract_oracle_error


def calculate_fine_preview(due_date, daily_rate=10, grace_days=0):
    """Invoke Oracle stored function FN_CALCULATE_FINE for consistent policy computation."""
    val = fetch_scalar(
        "SELECT FN_CALCULATE_FINE(:due_date, TRUNC(SYSDATE), :rate, :grace) FROM DUAL",
        {"due_date": due_date, "rate": float(daily_rate), "grace": int(grace_days)},
        default=0,
    )
    return float(val)


def get_user_fine_summary(user_id):
    return fetch_one(
        "SELECT * FROM VW_FINE_SUMMARY WHERE USER_ID = :user_id",
        {"user_id": int(user_id)},
    )


def get_user_estimates(user_id):
    return fetch_all("""SELECT b.TITLE AS BOOK_TITLE, br.DUE_DATE,
        FN_CALCULATE_FINE(br.DUE_DATE, TRUNC(SYSDATE), :rate, :grace) AS ESTIMATED_AMOUNT
        FROM BORROW_RECORDS br JOIN BOOK_COPIES bc ON bc.COPY_ID = br.COPY_ID
        JOIN BOOKS b ON b.BOOK_ID = bc.BOOK_ID
        WHERE br.USER_ID = :member_id AND br.RETURN_DATE IS NULL AND br.DUE_DATE < TRUNC(SYSDATE)
        ORDER BY br.DUE_DATE""", dict(member_id=int(user_id), rate=current_app.config['FINE_PER_DAY'], grace=current_app.config['FINE_GRACE_DAYS']))


def get_user_payments(user_id):
    return fetch_all("""SELECT p.PAYMENT_ID, p.AMOUNT, p.PAYMENT_DATE, p.PAYMENT_METHOD,
        p.PAYMENT_REFERENCE, b.TITLE AS BOOK_TITLE
        FROM PAYMENTS p JOIN FINES f ON f.FINE_ID = p.FINE_ID
        JOIN BORROW_RECORDS br ON br.BORROW_ID = f.BORROW_ID
        JOIN BOOK_COPIES bc ON bc.COPY_ID = br.COPY_ID JOIN BOOKS b ON b.BOOK_ID = bc.BOOK_ID
        WHERE br.USER_ID = :member_id ORDER BY p.PAYMENT_DATE DESC""", {'member_id': int(user_id)})


def get_user_fines(user_id):
    return fetch_all(
        """
        SELECT f.FINE_ID, f.BORROW_ID, f.AMOUNT, f.REASON, f.FINE_STATUS,
               f.ASSESSED_AT, f.PAID_AT,
               b.TITLE AS BOOK_TITLE, bc.ACCESSION_NUMBER,
               br.ISSUE_DATE, br.DUE_DATE, br.RETURN_DATE,
               NVL(pay.PAID_TOTAL, 0) AS PAID_TOTAL,
               CASE WHEN f.FINE_STATUS = 'Waived' THEN 0 ELSE GREATEST(f.AMOUNT - NVL(pay.PAID_TOTAL, 0), 0) END AS REMAINING_AMOUNT
        FROM FINES f
        INNER JOIN BORROW_RECORDS br ON f.BORROW_ID = br.BORROW_ID
        INNER JOIN BOOK_COPIES bc ON br.COPY_ID = bc.COPY_ID
        INNER JOIN BOOKS b ON bc.BOOK_ID = b.BOOK_ID
        LEFT JOIN (
            SELECT FINE_ID, SUM(AMOUNT) AS PAID_TOTAL
            FROM PAYMENTS
            GROUP BY FINE_ID
        ) pay ON f.FINE_ID = pay.FINE_ID
        WHERE br.USER_ID = :user_id
        ORDER BY f.ASSESSED_AT DESC
        """,
        {"user_id": int(user_id)},
    )


def get_all_fines(status="", search=""):
    clauses = ["1 = 1"]
    params = {}
    if status:
        clauses.append("f.FINE_STATUS = :status")
        params["status"] = status
    if search and search.strip():
        clauses.append("(UPPER(u.FULL_NAME) LIKE :q OR UPPER(u.EMAIL) LIKE :q OR UPPER(b.TITLE) LIKE :q)")
        params["q"] = f"%{search.strip().upper()}%"

    where_sql = " AND ".join(clauses)
    return fetch_all(
        f"""
        SELECT f.FINE_ID, f.BORROW_ID, f.AMOUNT, f.REASON, f.FINE_STATUS,
               f.ASSESSED_AT, f.PAID_AT,
               u.USER_ID, u.FULL_NAME AS USER_NAME, u.EMAIL AS USER_EMAIL,
               b.TITLE AS BOOK_TITLE, bc.ACCESSION_NUMBER,
               NVL(pay.PAID_TOTAL, 0) AS PAID_TOTAL,
               CASE WHEN f.FINE_STATUS = 'Waived' THEN 0 ELSE GREATEST(f.AMOUNT - NVL(pay.PAID_TOTAL, 0), 0) END AS REMAINING_AMOUNT
        FROM FINES f
        INNER JOIN BORROW_RECORDS br ON f.BORROW_ID = br.BORROW_ID
        INNER JOIN USERS u ON br.USER_ID = u.USER_ID
        INNER JOIN BOOK_COPIES bc ON br.COPY_ID = bc.COPY_ID
        INNER JOIN BOOKS b ON bc.BOOK_ID = b.BOOK_ID
        LEFT JOIN (
            SELECT FINE_ID, SUM(AMOUNT) AS PAID_TOTAL
            FROM PAYMENTS
            GROUP BY FINE_ID
        ) pay ON f.FINE_ID = pay.FINE_ID
        WHERE {where_sql}
        ORDER BY
            CASE f.FINE_STATUS WHEN 'Unpaid' THEN 1 ELSE 2 END,
            f.ASSESSED_AT DESC
        """,
        params,
    )


def get_recent_payments(limit=25):
    return fetch_all(
        """
        SELECT p.PAYMENT_ID, p.FINE_ID, p.AMOUNT, p.PAYMENT_METHOD,
               p.PAYMENT_REFERENCE, p.PAYMENT_DATE,
               u.FULL_NAME AS USER_NAME, adm.FULL_NAME AS RECORDED_BY_NAME,
               b.TITLE AS BOOK_TITLE
        FROM PAYMENTS p
        INNER JOIN FINES f ON p.FINE_ID = f.FINE_ID
        INNER JOIN BORROW_RECORDS br ON f.BORROW_ID = br.BORROW_ID
        INNER JOIN USERS u ON br.USER_ID = u.USER_ID
        INNER JOIN BOOK_COPIES bc ON br.COPY_ID = bc.COPY_ID
        INNER JOIN BOOKS b ON bc.BOOK_ID = b.BOOK_ID
        INNER JOIN ADMINS adm ON p.RECORDED_BY = adm.ADMIN_ID
        ORDER BY p.PAYMENT_DATE DESC
        FETCH FIRST :lim ROWS ONLY
        """,
        {"lim": int(limit)},
    )


def record_payment(fine_id, amount, payment_method, payment_reference, admin_id):
    """Record a payment against an unpaid fine, enforcing balance and status rules."""
    amount = round(float(amount), 2)
    if amount <= 0:
        raise ValueError("Payment amount must be greater than zero.")

    try:
        with get_db_connection(commit=True) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT f.FINE_STATUS, f.AMOUNT, br.USER_ID
                    FROM FINES f
                    INNER JOIN BORROW_RECORDS br ON f.BORROW_ID = br.BORROW_ID
                    WHERE f.FINE_ID = :fid
                    FOR UPDATE OF f.FINE_STATUS
                    """,
                    {"fid": int(fine_id)},
                )
                row = cur.fetchone()
                if not row:
                    raise ValueError("Fine record not found.")

                fine_status, total_amount, user_id = row[0], float(row[1]), int(row[2])
                if fine_status != "Unpaid":
                    raise ValueError(f"This fine is already '{fine_status}' and cannot be collected again.")

                cur.execute(
                    "SELECT NVL(SUM(AMOUNT), 0) FROM PAYMENTS WHERE FINE_ID = :fid",
                    {"fid": int(fine_id)},
                )
                already_paid = float(cur.fetchone()[0] or 0)
                remaining = round(total_amount - already_paid, 2)

                if amount > remaining:
                    raise ValueError(f"Payment amount ({amount:.2f}) exceeds remaining balance ({remaining:.2f}).")

                pay_id_var = cur.var(oracledb.NUMBER)
                cur.execute(
                    """
                    INSERT INTO PAYMENTS (FINE_ID, AMOUNT, PAYMENT_METHOD, PAYMENT_REFERENCE, RECORDED_BY)
                    VALUES (:fid, :amount, :method, :ref, :admin_id)
                    RETURNING PAYMENT_ID INTO :pay_id
                    """,
                    {
                        "fid": int(fine_id),
                        "amount": amount,
                        "method": payment_method,
                        "ref": (payment_reference or "").strip() or None,
                        "admin_id": int(admin_id),
                        "pay_id": pay_id_var,
                    },
                )
                pay_id = int(pay_id_var.getvalue()[0])

                if round(already_paid + amount, 2) >= round(total_amount, 2):
                    cur.execute(
                        """
                        UPDATE FINES
                        SET FINE_STATUS = 'Paid', PAID_AT = SYSTIMESTAMP
                        WHERE FINE_ID = :fid
                        """,
                        {"fid": int(fine_id)},
                    )

                cur.execute(
                    """
                    INSERT INTO AUDIT_LOGS (ADMIN_ID, USER_ID, ACTION, ENTITY_TYPE, ENTITY_ID, DETAILS)
                    VALUES (:admin_id, :user_id, 'FINE_PAYMENT_RECORDED', 'PAYMENT', :pay_id, :details)
                    """,
                    {
                        "admin_id": int(admin_id),
                        "user_id": user_id,
                        "pay_id": pay_id,
                        "details": f"Recorded payment of {amount:.2f} via {payment_method} for fine #{fine_id}",
                    },
                )
                return pay_id
    except oracledb.Error as exc:
        raise ValueError(extract_oracle_error(exc)) from exc


def waive_fine(fine_id, admin_id):
    with get_db_connection(commit=True) as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                UPDATE FINES
                SET FINE_STATUS = 'Waived'
                WHERE FINE_ID = :fid AND FINE_STATUS = 'Unpaid'
                """,
                {"fid": int(fine_id)},
            )
            if cur.rowcount == 0:
                raise ValueError("Only unpaid fines can be waived.")
            cur.execute(
                """
                INSERT INTO AUDIT_LOGS (ADMIN_ID, ACTION, ENTITY_TYPE, ENTITY_ID, DETAILS)
                VALUES (:admin_id, 'FINE_WAIVED', 'FINE', :fid, :details)
                """,
                {
                    "admin_id": int(admin_id),
                    "fid": int(fine_id),
                    "details": f"Waived unpaid fine #{fine_id}",
                },
            )
