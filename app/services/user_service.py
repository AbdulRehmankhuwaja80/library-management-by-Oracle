"""User authentication, profile management, feedback, and admin user management service."""

import oracledb
from werkzeug.security import generate_password_hash, check_password_hash
from app.database import fetch_all, fetch_one, get_db_connection, extract_oracle_error


def register_user(full_name, email, phone, password):
    email_clean = email.strip().lower()
    pw_hash = generate_password_hash(password)
    try:
        with get_db_connection(commit=True) as conn:
            with conn.cursor() as cur:
                uid_var = cur.var(oracledb.NUMBER)
                cur.execute(
                    """
                    INSERT INTO USERS (FULL_NAME, EMAIL, PHONE, PASSWORD_HASH, ACCOUNT_STATUS)
                    VALUES (:full_name, :email, :phone, :pw_hash, 'Active')
                    RETURNING USER_ID INTO :user_id
                    """,
                    {
                        "full_name": full_name.strip(),
                        "email": email_clean,
                        "phone": (phone or "").strip() or None,
                        "pw_hash": pw_hash,
                        "user_id": uid_var,
                    },
                )
                uid = int(uid_var.getvalue()[0])
                cur.execute(
                    """
                    INSERT INTO AUDIT_LOGS (USER_ID, ACTION, ENTITY_TYPE, ENTITY_ID, DETAILS)
                    VALUES (:user_id, 'USER_REGISTERED', 'USER', :user_id, :details)
                    """,
                    {"user_id": uid, "details": f"Registered new member '{email_clean}'"},
                )
                return uid
    except oracledb.IntegrityError as exc:
        if "UQ_USERS_EMAIL" in str(exc) or "ORA-00001" in str(exc):
            raise ValueError("An account with this email address already exists.") from exc
        raise ValueError(extract_oracle_error(exc)) from exc


def authenticate_user(email, password):
    user = fetch_one(
        """
        SELECT USER_ID, FULL_NAME, EMAIL, PHONE, PASSWORD_HASH, ACCOUNT_STATUS, CREATED_AT
        FROM USERS
        WHERE LOWER(EMAIL) = :email
        """,
        {"email": email.strip().lower()},
    )
    if not user or not check_password_hash(user["password_hash"], password):
        return None, "Invalid email address or password."
    if user["account_status"] != "Active":
        return None, "Your account is currently inactive. Please contact a library administrator."
    return user, None


def authenticate_admin(email, password):
    admin = fetch_one(
        """
        SELECT ADMIN_ID, FULL_NAME, EMAIL, PASSWORD_HASH, ADMIN_ROLE, IS_ACTIVE, CREATED_AT
        FROM ADMINS
        WHERE LOWER(EMAIL) = :email
        """,
        {"email": email.strip().lower()},
    )
    if not admin or not check_password_hash(admin["password_hash"], password):
        return None, "Invalid administrator email or password."
    if int(admin["is_active"]) != 1:
        return None, "This administrator account has been deactivated."
    return admin, None


def get_user_by_id(user_id):
    return fetch_one(
        """
        SELECT USER_ID, FULL_NAME, EMAIL, PHONE, ACCOUNT_STATUS, CREATED_AT
        FROM USERS
        WHERE USER_ID = :user_id
        """,
        {"user_id": int(user_id)},
    )


def update_user_profile(user_id, full_name, phone):
    with get_db_connection(commit=True) as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                UPDATE USERS
                SET FULL_NAME = :full_name, PHONE = :phone
                WHERE USER_ID = :user_id
                """,
                {
                    "full_name": full_name.strip(),
                    "phone": (phone or "").strip() or None,
                    "user_id": int(user_id),
                },
            )
            if cur.rowcount == 0:
                raise ValueError("User not found.")


def change_user_password(user_id, current_password, new_password):
    user = fetch_one(
        "SELECT PASSWORD_HASH FROM USERS WHERE USER_ID = :user_id",
        {"user_id": int(user_id)},
    )
    if not user or not check_password_hash(user["password_hash"], current_password):
        raise ValueError("Current password is incorrect.")

    new_hash = generate_password_hash(new_password)
    with get_db_connection(commit=True) as conn:
        with conn.cursor() as cur:
            cur.execute(
                "UPDATE USERS SET PASSWORD_HASH = :pw WHERE USER_ID = :user_id",
                {"pw": new_hash, "user_id": int(user_id)},
            )


# ----------------------------
# ADMIN USER MANAGEMENT
# ----------------------------
def get_all_users(search="", status=""):
    clauses = ["1 = 1"]
    params = {}
    if search and search.strip():
        clauses.append("(UPPER(u.FULL_NAME) LIKE :q OR UPPER(u.EMAIL) LIKE :q OR UPPER(NVL(u.PHONE, '')) LIKE :q)")
        params["q"] = f"%{search.strip().upper()}%"
    if status:
        clauses.append("u.ACCOUNT_STATUS = :status")
        params["status"] = status

    where_sql = " AND ".join(clauses)
    return fetch_all(
        f"""
        SELECT u.USER_ID, u.FULL_NAME, u.EMAIL, u.PHONE, u.ACCOUNT_STATUS, u.CREATED_AT,
               COUNT(DISTINCT CASE WHEN br.RETURN_DATE IS NULL THEN br.BORROW_ID END) AS ACTIVE_BORROWS,
               NVL(vfs.UNPAID_AMOUNT, 0) AS UNPAID_FINES
        FROM USERS u
        LEFT JOIN BORROW_RECORDS br ON u.USER_ID = br.USER_ID
        LEFT JOIN VW_FINE_SUMMARY vfs ON u.USER_ID = vfs.USER_ID
        WHERE {where_sql}
        GROUP BY u.USER_ID, u.FULL_NAME, u.EMAIL, u.PHONE, u.ACCOUNT_STATUS, u.CREATED_AT, vfs.UNPAID_AMOUNT
        ORDER BY u.CREATED_AT DESC
        """,
        params,
    )


def get_active_users():
    return fetch_all(
        """
        SELECT USER_ID, FULL_NAME, EMAIL
        FROM USERS
        WHERE ACCOUNT_STATUS = 'Active'
        ORDER BY FULL_NAME ASC
        """
    )


def admin_update_user(user_id, full_name, phone, account_status, admin_id):
    with get_db_connection(commit=True) as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                UPDATE USERS
                SET FULL_NAME = :full_name, PHONE = :phone, ACCOUNT_STATUS = :status
                WHERE USER_ID = :user_id
                """,
                {
                    "full_name": full_name.strip(),
                    "phone": (phone or "").strip() or None,
                    "status": account_status,
                    "user_id": int(user_id),
                },
            )
            if cur.rowcount == 0:
                raise ValueError("User not found.")
            cur.execute(
                """
                INSERT INTO AUDIT_LOGS (ADMIN_ID, USER_ID, ACTION, ENTITY_TYPE, ENTITY_ID, DETAILS)
                VALUES (:admin_id, :user_id, 'USER_UPDATED', 'USER', :user_id, :details)
                """,
                {
                    "admin_id": int(admin_id),
                    "user_id": int(user_id),
                    "details": f"Updated member '{full_name.strip()}' (Status: {account_status})",
                },
            )


def toggle_user_status(user_id, admin_id):
    user = get_user_by_id(user_id)
    if not user:
        raise ValueError("User not found.")
    new_status = "Inactive" if user["account_status"] == "Active" else "Active"
    with get_db_connection(commit=True) as conn:
        with conn.cursor() as cur:
            cur.execute(
                "UPDATE USERS SET ACCOUNT_STATUS = :status WHERE USER_ID = :user_id",
                {"status": new_status, "user_id": int(user_id)},
            )
            cur.execute(
                """
                INSERT INTO AUDIT_LOGS (ADMIN_ID, USER_ID, ACTION, ENTITY_TYPE, ENTITY_ID, DETAILS)
                VALUES (:admin_id, :user_id, 'USER_STATUS_CHANGED', 'USER', :user_id, :details)
                """,
                {
                    "admin_id": int(admin_id),
                    "user_id": int(user_id),
                    "details": f"Changed account status of '{user['email']}' to {new_status}",
                },
            )
    return new_status


# ----------------------------
# FEEDBACK CRUD
# ----------------------------
def submit_feedback(user_id, book_id, rating, comments):
    with get_db_connection(commit=True) as conn:
        with conn.cursor() as cur:
            fb_id_var = cur.var(oracledb.NUMBER)
            cur.execute(
                """
                INSERT INTO FEEDBACK (USER_ID, BOOK_ID, RATING, COMMENTS, MODERATION_STATUS)
                VALUES (:user_id, :bid, :rating, :comments, 'Approved')
                RETURNING FEEDBACK_ID INTO :fb_id
                """,
                {
                    "user_id": int(user_id),
                    "bid": int(book_id),
                    "rating": int(rating),
                    "comments": (comments or "").strip() or None,
                    "fb_id": fb_id_var,
                },
            )
            return int(fb_id_var.getvalue()[0])


def get_user_feedback(user_id):
    return fetch_all(
        """
        SELECT f.FEEDBACK_ID, f.BOOK_ID, b.TITLE AS BOOK_TITLE, f.RATING,
               f.COMMENTS, f.CREATED_AT, f.MODERATION_STATUS
        FROM FEEDBACK f
        INNER JOIN BOOKS b ON f.BOOK_ID = b.BOOK_ID
        WHERE f.USER_ID = :user_id
        ORDER BY f.CREATED_AT DESC
        """,
        {"user_id": int(user_id)},
    )


def delete_user_feedback(feedback_id, user_id):
    with get_db_connection(commit=True) as conn:
        with conn.cursor() as cur:
            cur.execute(
                "DELETE FROM FEEDBACK WHERE FEEDBACK_ID = :fid AND USER_ID = :user_id",
                {"fid": int(feedback_id), "user_id": int(user_id)},
            )
            if cur.rowcount == 0:
                raise ValueError("Feedback entry not found.")
