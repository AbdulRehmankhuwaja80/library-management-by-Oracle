"""Borrowing, circulation, issuance, and return service backed by Oracle PL/SQL."""

import oracledb
from app.database import fetch_all, fetch_one, get_db_connection, extract_oracle_error


def issue_book(user_id, copy_id, admin_id, due_date, reservation_id=None, notes=None):
    """Invoke Oracle stored procedure PROC_ISSUE_BOOK inside a transaction."""
    try:
        with get_db_connection(commit=True) as conn:
            with conn.cursor() as cur:
                borrow_id_out = cur.var(oracledb.NUMBER)
                cur.callproc(
                    "PROC_ISSUE_BOOK",
                    [
                        int(user_id),
                        int(copy_id),
                        int(admin_id),
                        due_date,
                        int(reservation_id) if reservation_id else None,
                        (notes or "").strip() or None,
                        borrow_id_out,
                    ],
                )
                return int(borrow_id_out.getvalue())
    except oracledb.Error as exc:
        raise ValueError(extract_oracle_error(exc)) from exc


def return_book(borrow_id, admin_id, daily_rate=10, grace_days=0, condition_status=None):
    """Invoke Oracle stored procedure PROC_RETURN_BOOK inside a transaction."""
    try:
        with get_db_connection(commit=True) as conn:
            with conn.cursor() as cur:
                fine_out = cur.var(oracledb.NUMBER)
                cur.callproc(
                    "PROC_RETURN_BOOK",
                    [
                        int(borrow_id),
                        int(admin_id),
                        float(daily_rate),
                        int(grace_days),
                        condition_status or None,
                        fine_out,
                    ],
                )
                val = fine_out.getvalue()
                return float(val) if val is not None else 0.0
    except oracledb.Error as exc:
        raise ValueError(extract_oracle_error(exc)) from exc


def get_active_borrows(search="", daily_rate=10, grace_days=0):
    clauses = ["1 = 1"]
    params = {'rate': float(daily_rate), 'grace': int(grace_days)}
    if search and search.strip():
        clauses.append(
            "(UPPER(USER_NAME) LIKE :q OR UPPER(USER_EMAIL) LIKE :q "
            "OR UPPER(BOOK_TITLE) LIKE :q OR UPPER(ACCESSION_NUMBER) LIKE :q)"
        )
        params["q"] = f"%{search.strip().upper()}%"

    where_sql = " AND ".join(clauses)
    return fetch_all(
        f"""
        SELECT BORROW_ID, USER_ID, USER_NAME, USER_EMAIL, COPY_ID, ACCESSION_NUMBER,
               BOOK_ID, BOOK_TITLE, ISBN, ISSUED_BY_NAME, ISSUE_DATE, DUE_DATE,
               BORROW_STATUS, RETURN_REQUESTED, DAYS_REMAINING, IS_OVERDUE,
               FN_CALCULATE_FINE(DUE_DATE, TRUNC(SYSDATE), :rate, :grace) AS ESTIMATED_FINE
        FROM VW_ACTIVE_BORROWS
        WHERE {where_sql}
        ORDER BY DUE_DATE ASC, BORROW_ID DESC
        """,
        params,
    )


def get_overdue_borrows():
    return fetch_all(
        """
        SELECT BORROW_ID, USER_ID, USER_NAME, USER_EMAIL, USER_PHONE,
               COPY_ID, ACCESSION_NUMBER, BOOK_ID, BOOK_TITLE,
               ISSUE_DATE, DUE_DATE, OVERDUE_DAYS
        FROM VW_OVERDUE_BORROWS
        ORDER BY OVERDUE_DAYS DESC, DUE_DATE ASC
        """
    )


def get_recent_borrows(limit=10):
    return fetch_all(
        """
        SELECT br.BORROW_ID, u.FULL_NAME AS USER_NAME, b.TITLE AS BOOK_TITLE,
               bc.ACCESSION_NUMBER, br.ISSUE_DATE, br.DUE_DATE, br.RETURN_DATE,
               br.BORROW_STATUS
        FROM BORROW_RECORDS br
        INNER JOIN USERS u ON br.USER_ID = u.USER_ID
        INNER JOIN BOOK_COPIES bc ON br.COPY_ID = bc.COPY_ID
        INNER JOIN BOOKS b ON bc.BOOK_ID = b.BOOK_ID
        ORDER BY br.BORROW_ID DESC
        FETCH FIRST :lim ROWS ONLY
        """,
        {"lim": int(limit)},
    )


def get_user_borrowings(user_id):
    return fetch_all(
        """
        SELECT br.BORROW_ID, br.COPY_ID, bc.ACCESSION_NUMBER, b.BOOK_ID, b.TITLE AS BOOK_TITLE,
               b.ISBN, c.CATEGORY_NAME, br.ISSUE_DATE, br.DUE_DATE, br.RETURN_DATE,
               br.BORROW_STATUS, br.RETURN_REQUESTED,
               CASE
                   WHEN br.RETURN_DATE IS NULL AND TRUNC(SYSDATE) > TRUNC(br.DUE_DATE)
                   THEN TRUNC(SYSDATE) - TRUNC(br.DUE_DATE)
                   ELSE 0
               END AS OVERDUE_DAYS,
               f.FINE_ID, f.AMOUNT AS FINE_AMOUNT, f.FINE_STATUS
        FROM BORROW_RECORDS br
        INNER JOIN BOOK_COPIES bc ON br.COPY_ID = bc.COPY_ID
        INNER JOIN BOOKS b ON bc.BOOK_ID = b.BOOK_ID
        INNER JOIN CATEGORIES c ON b.CATEGORY_ID = c.CATEGORY_ID
        LEFT JOIN FINES f ON br.BORROW_ID = f.BORROW_ID
        WHERE br.USER_ID = :user_id
        ORDER BY
            CASE WHEN br.RETURN_DATE IS NULL THEN 0 ELSE 1 END,
            br.ISSUE_DATE DESC,
            br.BORROW_ID DESC
        """,
        {"user_id": int(user_id)},
    )


def request_return(borrow_id, user_id):
    with get_db_connection(commit=True) as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                UPDATE BORROW_RECORDS
                SET RETURN_REQUESTED = 1
                WHERE BORROW_ID = :bid
                  AND USER_ID = :user_id
                  AND RETURN_DATE IS NULL
                  AND BORROW_STATUS IN ('Active', 'Overdue')
                """,
                {"bid": int(borrow_id), "user_id": int(user_id)},
            )
            if cur.rowcount == 0:
                raise ValueError("Eligible active borrowing record not found.")
            cur.execute(
                """
                INSERT INTO AUDIT_LOGS (USER_ID, ACTION, ENTITY_TYPE, ENTITY_ID, DETAILS)
                VALUES (:user_id, 'RETURN_REQUESTED', 'BORROW_RECORD', :bid, :details)
                """,
                {
                    "user_id": int(user_id),
                    "bid": int(borrow_id),
                    "details": f"Member requested return for borrow ID {borrow_id}",
                },
            )
