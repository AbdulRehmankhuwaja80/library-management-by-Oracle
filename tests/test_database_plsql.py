"""Oracle Database 19c PL/SQL, constraints, views, triggers, and transaction tests."""

from datetime import date, timedelta
import oracledb
import pytest
from werkzeug.security import generate_password_hash
from app.database import get_db_connection


def test_oracle_views_return_seeded_data(app):
    with app.app_context():
        with get_db_connection() as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT COUNT(*) FROM VW_AVAILABLE_BOOKS")
                assert cur.fetchone()[0] >= 24
                cur.execute("SELECT COUNT(*) FROM VW_AVAILABLE_BOOKS WHERE AVAILABLE_COPIES > 0")
                assert cur.fetchone()[0] >= 20
                cur.execute("SELECT COUNT(*) FROM VW_ACTIVE_BORROWS")
                assert cur.fetchone()[0] >= 0
                cur.execute("SELECT COUNT(*) FROM VW_OVERDUE_BORROWS")
                assert cur.fetchone()[0] >= 0
                cur.execute("SELECT COUNT(*) FROM VW_FINE_SUMMARY")
                assert cur.fetchone()[0] >= 0


def test_fn_calculate_fine_policy(app):
    with app.app_context():
        with get_db_connection() as conn:
            with conn.cursor() as cur:
                # 5 days overdue at rate 10, grace 0 => 50
                cur.execute(
                    "SELECT FN_CALCULATE_FINE(TRUNC(SYSDATE) - 5, TRUNC(SYSDATE), 10, 0) FROM DUAL"
                )
                assert float(cur.fetchone()[0]) == 50.0

                # 2 days overdue with 3 grace days => 0
                cur.execute(
                    "SELECT FN_CALCULATE_FINE(TRUNC(SYSDATE) - 2, TRUNC(SYSDATE), 10, 3) FROM DUAL"
                )
                assert float(cur.fetchone()[0]) == 0.0

                # Returned on due date => 0
                cur.execute(
                    "SELECT FN_CALCULATE_FINE(TRUNC(SYSDATE), TRUNC(SYSDATE), 10, 0) FROM DUAL"
                )
                assert float(cur.fetchone()[0]) == 0.0


def test_plsql_issue_return_trigger_and_overdue_fine(app, test_admin, unique_suffix):
    """End-to-end Oracle test: PROC_ISSUE_BOOK, TRG_UPDATE_COPY_STATUS, duplicate guard, PROC_RETURN_BOOK, fine creation."""
    user_email = f"plsql_user_{unique_suffix}@test.edu"
    isbn = f"97899{unique_suffix[:8]}"
    accession = f"ACC-TST-{unique_suffix}"
    user_id = book_id = copy_id = borrow_id = None

    with app.app_context():
        try:
            with get_db_connection(commit=True) as conn:
                with conn.cursor() as cur:
                    # Create test user, category/book, and copy
                    uid_var = cur.var(oracledb.NUMBER)
                    cur.execute(
                        "INSERT INTO USERS (FULL_NAME, EMAIL, PASSWORD_HASH) VALUES ('PLSQL Tester', :em, :pw) RETURNING USER_ID INTO :user_id",
                        {"em": user_email, "pw": generate_password_hash("Test1234"), "user_id": uid_var},
                    )
                    user_id = int(uid_var.getvalue()[0])

                    cur.execute("SELECT CATEGORY_ID FROM CATEGORIES FETCH FIRST 1 ROWS ONLY")
                    cat_id = int(cur.fetchone()[0])

                    bid_var = cur.var(oracledb.NUMBER)
                    cur.execute(
                        "INSERT INTO BOOKS (ISBN, TITLE, CATEGORY_ID) VALUES (:isbn, :title, :cid) RETURNING BOOK_ID INTO :bid",
                        {"isbn": isbn, "title": f"Test Book {unique_suffix}", "cid": cat_id, "bid": bid_var},
                    )
                    book_id = int(bid_var.getvalue()[0])

                    cid_var = cur.var(oracledb.NUMBER)
                    cur.execute(
                        "INSERT INTO BOOK_COPIES (BOOK_ID, ACCESSION_NUMBER, COPY_STATUS, CONDITION_STATUS) VALUES (:bid, :acc, 'Available', 'Good') RETURNING COPY_ID INTO :cid",
                        {"bid": book_id, "acc": accession, "cid": cid_var},
                    )
                    copy_id = int(cid_var.getvalue()[0])

                    # Issue via stored procedure
                    b_out = cur.var(oracledb.NUMBER)
                    cur.callproc(
                        "PROC_ISSUE_BOOK",
                        [user_id, copy_id, test_admin["admin_id"], date.today() + timedelta(days=7), None, "Pytest issue", b_out],
                    )
                    borrow_id = int(b_out.getvalue())

                    # Trigger must have set COPY_STATUS = 'Borrowed'
                    cur.execute("SELECT COPY_STATUS FROM BOOK_COPIES WHERE COPY_ID = :cid", {"cid": copy_id})
                    assert cur.fetchone()[0] == "Borrowed"

                    # Duplicate active issue on the same copy must fail
                    with pytest.raises(oracledb.Error):
                        cur.callproc(
                            "PROC_ISSUE_BOOK",
                            [user_id, copy_id, test_admin["admin_id"], date.today() + timedelta(days=7), None, None, b_out],
                        )

                    # Backdate issue/due dates to simulate 4 days overdue (keeping DUE_DATE > ISSUE_DATE constraint)
                    cur.execute(
                        "UPDATE BORROW_RECORDS SET ISSUE_DATE = TRUNC(SYSDATE) - 10, DUE_DATE = TRUNC(SYSDATE) - 4 WHERE BORROW_ID = :bid",
                        {"bid": borrow_id},
                    )

                    # Return via stored procedure
                    fine_out = cur.var(oracledb.NUMBER)
                    cur.callproc(
                        "PROC_RETURN_BOOK",
                        [borrow_id, test_admin["admin_id"], 10.0, 0, "Good", fine_out],
                    )
                    assert float(fine_out.getvalue()) == 40.0

                    # Trigger must have restored COPY_STATUS = 'Available'
                    cur.execute("SELECT COPY_STATUS FROM BOOK_COPIES WHERE COPY_ID = :cid", {"cid": copy_id})
                    assert cur.fetchone()[0] == "Available"

                    # Fine row must exist with Unpaid status and amount 40
                    cur.execute("SELECT AMOUNT, FINE_STATUS FROM FINES WHERE BORROW_ID = :bid", {"bid": borrow_id})
                    f_row = cur.fetchone()
                    assert f_row is not None
                    assert float(f_row[0]) == 40.0
                    assert f_row[1] == "Unpaid"
        finally:
            with get_db_connection(commit=True) as conn:
                with conn.cursor() as cur:
                    if borrow_id:
                        cur.execute("DELETE FROM AUDIT_LOGS WHERE ENTITY_ID = :bid AND ENTITY_TYPE = 'BORROW_RECORD'", {"bid": borrow_id})
                        cur.execute("DELETE FROM FINES WHERE BORROW_ID = :bid", {"bid": borrow_id})
                        cur.execute("DELETE FROM BORROW_RECORDS WHERE BORROW_ID = :bid", {"bid": borrow_id})
                    if copy_id:
                        cur.execute("DELETE FROM BOOK_COPIES WHERE COPY_ID = :cid", {"cid": copy_id})
                    if book_id:
                        cur.execute("DELETE FROM AUDIT_LOGS WHERE ENTITY_ID = :bid AND ENTITY_TYPE = 'BOOK'", {"bid": book_id})
                        cur.execute("DELETE FROM BOOKS WHERE BOOK_ID = :bid", {"bid": book_id})
                    if user_id:
                        cur.execute("DELETE FROM AUDIT_LOGS WHERE USER_ID = :user_id", {"user_id": user_id})
                        cur.execute("DELETE FROM USERS WHERE USER_ID = :user_id", {"user_id": user_id})
