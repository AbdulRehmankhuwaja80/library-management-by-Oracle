"""Book reservation and borrowing request workflows."""

import oracledb
from app.database import fetch_all, fetch_one, fetch_scalar, get_db_connection, extract_oracle_error

MAX_ACTIVE_RESERVATIONS_PER_USER = 5


def create_reservation(user_id, book_id, notes=None):
    user = fetch_one("SELECT USER_ID, ACCOUNT_STATUS FROM USERS WHERE USER_ID = :user_id", {"user_id": int(user_id)})
    if not user or user["account_status"] != "Active":
        raise ValueError("Only active member accounts can submit reservations.")

    book = fetch_one("SELECT BOOK_ID, TITLE, TOTAL_COPIES FROM VW_AVAILABLE_BOOKS WHERE BOOK_ID = :bid", {"bid": int(book_id)})
    if not book:
        raise ValueError("Selected book does not exist.")

    user_active_count = fetch_scalar(
        """
        SELECT COUNT(*) FROM RESERVATIONS
        WHERE USER_ID = :user_id AND RESERVATION_STATUS IN ('Pending', 'Approved')
        """,
        {"user_id": int(user_id)},
    )
    if user_active_count >= MAX_ACTIVE_RESERVATIONS_PER_USER:
        raise ValueError(f"You have reached the maximum of {MAX_ACTIVE_RESERVATIONS_PER_USER} active reservations.")

    # Capacity check: active reservations for a book should not exceed library queue capacity
    capacity_limit = max(int(book["total_copies"] or 0), 1) * 3
    book_queue_count = fetch_scalar(
        """
        SELECT COUNT(*) FROM RESERVATIONS
        WHERE BOOK_ID = :bid AND RESERVATION_STATUS IN ('Pending', 'Approved')
        """,
        {"bid": int(book_id)},
    )
    if book_queue_count >= capacity_limit:
        raise ValueError("The reservation queue for this book is currently at capacity.")

    try:
        with get_db_connection(commit=True) as conn:
            with conn.cursor() as cur:
                res_id_var = cur.var(oracledb.NUMBER)
                cur.execute(
                    """
                    INSERT INTO RESERVATIONS (USER_ID, BOOK_ID, RESERVATION_STATUS, NOTES)
                    VALUES (:user_id, :bid, 'Pending', :notes)
                    RETURNING RESERVATION_ID INTO :res_id
                    """,
                    {
                        "user_id": int(user_id),
                        "bid": int(book_id),
                        "notes": (notes or "").strip() or None,
                        "res_id": res_id_var,
                    },
                )
                res_id = int(res_id_var.getvalue()[0])
                cur.execute(
                    """
                    INSERT INTO AUDIT_LOGS (USER_ID, ACTION, ENTITY_TYPE, ENTITY_ID, DETAILS)
                    VALUES (:user_id, 'RESERVATION_CREATED', 'RESERVATION', :rid, :details)
                    """,
                    {
                        "user_id": int(user_id),
                        "rid": res_id,
                        "details": f"Reserved book '{book['title']}'",
                    },
                )
                return res_id
    except oracledb.IntegrityError as exc:
        if "UQ_ACTIVE_RESERVATION_USER_BOOK" in str(exc) or "ORA-00001" in str(exc):
            raise ValueError("You already have an active pending or approved reservation for this book.") from exc
        raise ValueError(extract_oracle_error(exc)) from exc


def cancel_reservation(reservation_id, user_id):
    with get_db_connection(commit=True) as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                UPDATE RESERVATIONS
                SET RESERVATION_STATUS = 'Cancelled'
                WHERE RESERVATION_ID = :rid
                  AND USER_ID = :user_id
                  AND RESERVATION_STATUS = 'Pending'
                """,
                {"rid": int(reservation_id), "user_id": int(user_id)},
            )
            if cur.rowcount == 0:
                raise ValueError("Only your own pending reservations can be cancelled.")
            cur.execute(
                """
                INSERT INTO AUDIT_LOGS (USER_ID, ACTION, ENTITY_TYPE, ENTITY_ID, DETAILS)
                VALUES (:user_id, 'RESERVATION_CANCELLED', 'RESERVATION', :rid, :details)
                """,
                {"user_id": int(user_id), "rid": int(reservation_id), "details": f"Member cancelled reservation #{reservation_id}"},
            )


def get_user_reservations(user_id, status=""):
    clauses = ["r.USER_ID = :user_id"]
    params = {"user_id": int(user_id)}
    if status:
        clauses.append("r.RESERVATION_STATUS = :status")
        params["status"] = status
    where_sql = " AND ".join(clauses)
    return fetch_all(
        f"""
        SELECT r.RESERVATION_ID, r.BOOK_ID, vb.TITLE AS BOOK_TITLE, vb.ISBN,
               vb.AUTHORS, vb.CATEGORY_NAME, vb.AVAILABLE_COPIES,
               r.RESERVATION_DATE, r.RESERVATION_STATUS, r.FULFILLED_AT, r.NOTES,
               adm.FULL_NAME AS APPROVED_BY_NAME
        FROM RESERVATIONS r
        INNER JOIN VW_AVAILABLE_BOOKS vb ON r.BOOK_ID = vb.BOOK_ID
        LEFT JOIN ADMINS adm ON r.APPROVED_BY = adm.ADMIN_ID
        WHERE {where_sql}
        ORDER BY r.RESERVATION_DATE DESC
        """,
        params,
    )


def get_all_reservations(status="", search=""):
    clauses = ["1 = 1"]
    params = {}
    if status:
        clauses.append("r.RESERVATION_STATUS = :status")
        params["status"] = status
    if search and search.strip():
        clauses.append("(UPPER(u.FULL_NAME) LIKE :q OR UPPER(u.EMAIL) LIKE :q OR UPPER(vb.TITLE) LIKE :q)")
        params["q"] = f"%{search.strip().upper()}%"
    where_sql = " AND ".join(clauses)
    return fetch_all(
        f"""
        SELECT r.RESERVATION_ID, r.USER_ID, u.FULL_NAME AS USER_NAME, u.EMAIL AS USER_EMAIL,
               r.BOOK_ID, vb.TITLE AS BOOK_TITLE, vb.ISBN, vb.AVAILABLE_COPIES,
               r.RESERVATION_DATE, r.RESERVATION_STATUS, r.FULFILLED_AT, r.NOTES,
               adm.FULL_NAME AS APPROVED_BY_NAME
        FROM RESERVATIONS r
        INNER JOIN USERS u ON r.USER_ID = u.USER_ID
        INNER JOIN VW_AVAILABLE_BOOKS vb ON r.BOOK_ID = vb.BOOK_ID
        LEFT JOIN ADMINS adm ON r.APPROVED_BY = adm.ADMIN_ID
        WHERE {where_sql}
        ORDER BY
            CASE r.RESERVATION_STATUS
                WHEN 'Pending' THEN 1
                WHEN 'Approved' THEN 2
                ELSE 3
            END,
            r.RESERVATION_DATE DESC
        """,
        params,
    )


def approve_reservation(reservation_id, admin_id):
    with get_db_connection(commit=True) as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                UPDATE RESERVATIONS
                SET RESERVATION_STATUS = 'Approved',
                    APPROVED_BY = :admin_id
                WHERE RESERVATION_ID = :rid
                  AND RESERVATION_STATUS = 'Pending'
                """,
                {"admin_id": int(admin_id), "rid": int(reservation_id)},
            )
            if cur.rowcount == 0:
                raise ValueError("Pending reservation not found.")
            cur.execute(
                """
                INSERT INTO AUDIT_LOGS (ADMIN_ID, ACTION, ENTITY_TYPE, ENTITY_ID, DETAILS)
                VALUES (:admin_id, 'RESERVATION_APPROVED', 'RESERVATION', :rid, :details)
                """,
                {"admin_id": int(admin_id), "rid": int(reservation_id), "details": f"Approved reservation #{reservation_id}"},
            )


def reject_reservation(reservation_id, admin_id, reason=None):
    with get_db_connection(commit=True) as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                UPDATE RESERVATIONS
                SET RESERVATION_STATUS = 'Rejected',
                    APPROVED_BY = :admin_id,
                    NOTES = COALESCE(:reason, NOTES)
                WHERE RESERVATION_ID = :rid
                  AND RESERVATION_STATUS IN ('Pending', 'Approved')
                """,
                {"admin_id": int(admin_id), "rid": int(reservation_id), "reason": (reason or "").strip() or None},
            )
            if cur.rowcount == 0:
                raise ValueError("Eligible reservation not found.")
            cur.execute(
                """
                INSERT INTO AUDIT_LOGS (ADMIN_ID, ACTION, ENTITY_TYPE, ENTITY_ID, DETAILS)
                VALUES (:admin_id, 'RESERVATION_REJECTED', 'RESERVATION', :rid, :details)
                """,
                {"admin_id": int(admin_id), "rid": int(reservation_id), "details": f"Rejected reservation #{reservation_id}"},
            )


def admin_cancel_reservation(reservation_id, admin_id):
    with get_db_connection(commit=True) as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                UPDATE RESERVATIONS
                SET RESERVATION_STATUS = 'Cancelled',
                    APPROVED_BY = :admin_id
                WHERE RESERVATION_ID = :rid
                  AND RESERVATION_STATUS IN ('Pending', 'Approved')
                """,
                {"admin_id": int(admin_id), "rid": int(reservation_id)},
            )
            if cur.rowcount == 0:
                raise ValueError("Eligible reservation not found.")
            cur.execute(
                """
                INSERT INTO AUDIT_LOGS (ADMIN_ID, ACTION, ENTITY_TYPE, ENTITY_ID, DETAILS)
                VALUES (:admin_id, 'RESERVATION_CANCELLED_BY_ADMIN', 'RESERVATION', :rid, :details)
                """,
                {"admin_id": int(admin_id), "rid": int(reservation_id), "details": f"Admin cancelled reservation #{reservation_id}"},
            )
