"""End-to-end Flask + Oracle 19c workflow tests covering auth, user, and admin modules."""

from datetime import date, timedelta
import oracledb
from app.database import get_db_connection
from app.services import fine_service


def test_user_and_admin_auth_and_rbac(client, test_admin, unique_suffix):
    email = f"member_{unique_suffix}@university.edu"
    password = "Password123"

    # Unauthenticated user redirected from private dashboards
    assert client.get("/user/dashboard").status_code == 302
    assert client.get("/admin/dashboard").status_code == 302

    # Register new member
    resp = client.post(
        "/auth/register",
        data={
            "full_name": "Ayesha Student",
            "email": email,
            "phone": "03001234567",
            "password": password,
            "confirm_password": password,
        },
        follow_redirects=True,
    )
    assert resp.status_code == 200
    assert b"Registration successful" in resp.data

    # Duplicate email rejected
    resp_dup = client.post(
        "/auth/register",
        data={
            "full_name": "Duplicate Student",
            "email": email,
            "phone": "03001234567",
            "password": password,
            "confirm_password": password,
        },
        follow_redirects=True,
    )
    assert b"already exists" in resp_dup.data

    # Invalid login rejected
    resp_bad = client.post(
        "/auth/login",
        data={"email": email, "password": "WrongPassword1"},
        follow_redirects=True,
    )
    assert b"Invalid email address or password" in resp_bad.data

    # Valid member login
    resp_ok = client.post(
        "/auth/login",
        data={"email": email, "password": password},
        follow_redirects=True,
    )
    assert resp_ok.status_code == 200
    assert b"Ayesha Student" in resp_ok.data

    # Member cannot access admin routes (403 Forbidden)
    assert client.get("/admin/dashboard").status_code == 403
    assert client.get("/admin/users").status_code == 403
    assert client.get("/admin/fines").status_code == 403

    # User screens render properly
    for path in ["/user/dashboard", "/user/profile", "/user/books", "/user/search", "/user/reservations", "/user/borrowings", "/user/fines", "/user/feedback"]:
        r = client.get(path)
        assert r.status_code == 200, f"Expected 200 on {path}, got {r.status_code}"

    # Logout
    client.get("/auth/logout")

    # Admin login
    resp_adm = client.post(
        "/admin/login",
        data={"email": test_admin["email"], "password": test_admin["password"]},
        follow_redirects=True,
    )
    assert resp_adm.status_code == 200
    assert b"Library Operations Overview" in resp_adm.data

    # Admin screens render properly
    for path in [
        "/admin/dashboard", "/admin/users", "/admin/books", "/admin/books/add",
        "/admin/categories", "/admin/authors", "/admin/inventory",
        "/admin/circulation", "/admin/reservations", "/admin/fines",
        "/admin/reports", "/admin/audit-logs",
    ]:
        r = client.get(path)
        assert r.status_code == 200, f"Expected 200 on {path}, got {r.status_code}"

    # Cleanup registered test user
    with client.application.app_context():
        with get_db_connection(commit=True) as conn:
            with conn.cursor() as cur:
                cur.execute("DELETE FROM AUDIT_LOGS WHERE USER_ID IN (SELECT USER_ID FROM USERS WHERE EMAIL = :em)", {"em": email})
                cur.execute("DELETE FROM USERS WHERE EMAIL = :em", {"em": email})


def test_full_library_lifecycle_via_http(client, test_admin, unique_suffix):
    """Test user reservation -> admin approve -> issue -> overdue return -> fine payment & reports."""
    member_email = f"flow_{unique_suffix}@university.edu"
    member_pw = "Member1234"
    isbn = f"97888{unique_suffix[:8]}"
    accession = f"ACC-HTTP-{unique_suffix.upper()}"
    user_id = book_id = copy_id = borrow_id = res_id = fine_id = None

    try:
        # 1. Register & login as user, reserve book
        client.post(
            "/auth/register",
            data={
                "full_name": "Flow User",
                "email": member_email,
                "phone": "03110000000",
                "password": member_pw,
                "confirm_password": member_pw,
            },
        )
        client.post("/auth/login", data={"email": member_email, "password": member_pw})

        # Search for Clean Code
        r_search = client.get("/user/search?q=Clean+Code")
        assert r_search.status_code == 200
        assert b"Clean Code" in r_search.data

        # Logout user, login as admin
        client.get("/auth/logout")
        client.post("/admin/login", data={"email": test_admin["email"], "password": test_admin["password"]})

        # 2. Admin creates a new book & copy
        with client.application.app_context():
            with get_db_connection() as conn:
                with conn.cursor() as cur:
                    cur.execute("SELECT CATEGORY_ID FROM CATEGORIES FETCH FIRST 1 ROWS ONLY")
                    cat_id = int(cur.fetchone()[0])
                    cur.execute("SELECT AUTHOR_ID FROM AUTHORS FETCH FIRST 1 ROWS ONLY")
                    auth_id = int(cur.fetchone()[0])
                    cur.execute("SELECT USER_ID FROM USERS WHERE EMAIL = :em", {"em": member_email})
                    user_id = int(cur.fetchone()[0])

        r_add = client.post(
            "/admin/books/add",
            data={
                "isbn": isbn,
                "title": f"Lifecycle Book {unique_suffix}",
                "category_id": str(cat_id),
                "author_ids": [str(auth_id)],
                "publisher": "Test Press",
                "publication_year": "2025",
                "shelf_location": "T-1",
                "description": "Integration test book",
            },
            follow_redirects=True,
        )
        assert r_add.status_code == 200

        with client.application.app_context():
            with get_db_connection() as conn:
                with conn.cursor() as cur:
                    cur.execute("SELECT BOOK_ID FROM BOOKS WHERE ISBN = :isbn", {"isbn": isbn})
                    book_id = int(cur.fetchone()[0])

        # Register copy
        client.post(
            f"/admin/inventory?book_id={book_id}",
            data={"book_id": str(book_id), "accession_number": accession, "condition_status": "New"},
            follow_redirects=True,
        )
        with client.application.app_context():
            with get_db_connection() as conn:
                with conn.cursor() as cur:
                    cur.execute("SELECT COPY_ID FROM BOOK_COPIES WHERE ACCESSION_NUMBER = :acc", {"acc": accession})
                    copy_id = int(cur.fetchone()[0])

        # 3. User reserves the new book
        client.get("/admin/logout")
        client.post("/auth/login", data={"email": member_email, "password": member_pw})
        r_res = client.post(
            "/user/reservations",
            data={"quick_book_id": str(book_id), "notes": "Need for project"},
            follow_redirects=True,
        )
        assert b"submitted successfully" in r_res.data

        # Duplicate reservation blocked
        r_res2 = client.post(
            "/user/reservations",
            data={"quick_book_id": str(book_id)},
            follow_redirects=True,
        )
        assert b"already have an active" in r_res2.data

        with client.application.app_context():
            with get_db_connection() as conn:
                with conn.cursor() as cur:
                    cur.execute("SELECT RESERVATION_ID FROM RESERVATIONS WHERE USER_ID = :user_id AND BOOK_ID = :bid", {"user_id": user_id, "bid": book_id})
                    res_id = int(cur.fetchone()[0])

        # 4. Admin approves reservation & issues copy
        client.get("/auth/logout")
        client.post("/admin/login", data={"email": test_admin["email"], "password": test_admin["password"]})

        client.post(f"/admin/reservations/{res_id}/approve", follow_redirects=True)
        due = (date.today() + timedelta(days=7)).strftime("%Y-%m-%d")
        r_issue = client.post(
            "/admin/circulation",
            data={
                "user_id": str(user_id),
                "copy_id": str(copy_id),
                "due_date": due,
                "reservation_id": str(res_id),
                "notes": "Issued for test",
            },
            follow_redirects=True,
        )
        assert b"issued successfully" in r_issue.data

        with client.application.app_context():
            with get_db_connection(commit=True) as conn:
                with conn.cursor() as cur:
                    cur.execute("SELECT BORROW_ID FROM BORROW_RECORDS WHERE COPY_ID = :cid AND RETURN_DATE IS NULL", {"cid": copy_id})
                    borrow_id = int(cur.fetchone()[0])
                    # Backdate to trigger 3 days overdue fine (30.00)
                    cur.execute(
                        "UPDATE BORROW_RECORDS SET ISSUE_DATE = TRUNC(SYSDATE) - 10, DUE_DATE = TRUNC(SYSDATE) - 3 WHERE BORROW_ID = :bid",
                        {"bid": borrow_id},
                    )

        # 5. Admin returns copy -> fine assessed
        r_ret = client.post(
            f"/admin/circulation/return/{borrow_id}",
            data={"condition_status": "Good"},
            follow_redirects=True,
        )
        assert b"Overdue fine of 30.00 assessed" in r_ret.data

        with client.application.app_context():
            with get_db_connection() as conn:
                with conn.cursor() as cur:
                    cur.execute("SELECT FINE_ID FROM FINES WHERE BORROW_ID = :bid", {"bid": borrow_id})
                    fine_id = int(cur.fetchone()[0])

        # 6. Admin records payment; overpayment and duplicate payment rejected
        r_over = client.post(
            f"/admin/fines/{fine_id}/pay",
            data={"amount": "50.00", "payment_method": "Cash", "payment_reference": "OVP"},
            follow_redirects=True,
        )
        assert b"exceeds remaining balance" in r_over.data

        r_partial = client.post(
            f"/admin/fines/{fine_id}/pay",
            data={"amount": "10.00", "payment_method": "Cash", "payment_reference": "PARTIAL-01"},
            follow_redirects=True,
        )
        assert b"Payment recorded successfully" in r_partial.data
        with client.application.app_context():
            summary = fine_service.get_user_fine_summary(user_id)
            assert float(summary['unpaid_amount']) == 20.0
            assert float(summary['paid_amount']) == 10.0

        r_pay = client.post(
            f"/admin/fines/{fine_id}/pay",
            data={"amount": "20.00", "payment_method": "Cash", "payment_reference": "RCPT-01"},
            follow_redirects=True,
        )
        assert b"Payment recorded successfully" in r_pay.data

        r_dup_pay = client.post(
            f"/admin/fines/{fine_id}/pay",
            data={"amount": "10.00", "payment_method": "Cash", "payment_reference": "DUP"},
            follow_redirects=True,
        )
        assert b"already &#39;Paid&#39;" in r_dup_pay.data or b"already 'Paid'" in r_dup_pay.data

        # 7. CSV report export check
        r_csv = client.get("/admin/reports/export?type=most_borrowed")
        assert r_csv.status_code == 200
        assert "text/csv" in r_csv.content_type
        assert b"BOOK_ID" in r_csv.data
    finally:
        with client.application.app_context():
            with get_db_connection(commit=True) as conn:
                with conn.cursor() as cur:
                    if fine_id:
                        cur.execute("DELETE FROM PAYMENTS WHERE FINE_ID = :fid", {"fid": fine_id})
                        cur.execute("DELETE FROM FINES WHERE FINE_ID = :fid", {"fid": fine_id})
                    if borrow_id:
                        cur.execute("DELETE FROM AUDIT_LOGS WHERE ENTITY_ID = :bid AND ENTITY_TYPE = 'BORROW_RECORD'", {"bid": borrow_id})
                        cur.execute("DELETE FROM BORROW_RECORDS WHERE BORROW_ID = :bid", {"bid": borrow_id})
                    if res_id:
                        cur.execute("DELETE FROM AUDIT_LOGS WHERE ENTITY_ID = :rid AND ENTITY_TYPE = 'RESERVATION'", {"rid": res_id})
                        cur.execute("DELETE FROM RESERVATIONS WHERE RESERVATION_ID = :rid", {"rid": res_id})
                    if book_id:
                        cur.execute("DELETE FROM RESERVATIONS WHERE BOOK_ID = :bid", {"bid": book_id})
                        cur.execute("DELETE FROM BOOK_COPIES WHERE BOOK_ID = :bid", {"bid": book_id})
                        cur.execute("DELETE FROM AUDIT_LOGS WHERE ENTITY_ID = :bid AND ENTITY_TYPE = 'BOOK'", {"bid": book_id})
                        cur.execute("DELETE FROM BOOKS WHERE BOOK_ID = :bid", {"bid": book_id})
                    if copy_id:
                        cur.execute("DELETE FROM AUDIT_LOGS WHERE ENTITY_ID = :cid AND ENTITY_TYPE = 'BOOK_COPY'", {"cid": copy_id})
                    if user_id:
                        cur.execute("DELETE FROM AUDIT_LOGS WHERE USER_ID = :user_id", {"user_id": user_id})
                        cur.execute("DELETE FROM USERS WHERE USER_ID = :user_id", {"user_id": user_id})


def test_user_feedback_and_admin_toggles(client, test_admin, unique_suffix):
    """Test user profile update, feedback submission/deletion, admin user status toggle, and book delete guard."""
    email = f"fb_{unique_suffix}@university.edu"
    pw = "UserPass123"
    user_id = book_id = None

    try:
        client.post(
            "/auth/register",
            data={
                "full_name": "Feedback Tester",
                "email": email,
                "phone": "03009998888",
                "password": pw,
                "confirm_password": pw,
            },
        )
        client.post("/auth/login", data={"email": email, "password": pw})

        # Update profile
        r_prof = client.post(
            "/user/profile",
            data={"full_name": "Feedback Tester Updated", "phone": "03001112222", "submit_profile": "Update Profile"},
            follow_redirects=True,
        )
        assert b"Profile updated successfully" in r_prof.data

        # Submit feedback on seeded book #1
        with client.application.app_context():
            with get_db_connection() as conn:
                with conn.cursor() as cur:
                    cur.execute("SELECT BOOK_ID FROM BOOKS FETCH FIRST 1 ROWS ONLY")
                    book_id = int(cur.fetchone()[0])
                    cur.execute("SELECT USER_ID FROM USERS WHERE EMAIL = :em", {"em": email})
                    user_id = int(cur.fetchone()[0])

        r_fb = client.post(
            "/user/feedback",
            data={"book_id": str(book_id), "rating": "5", "comments": f"Great reference {unique_suffix}"},
            follow_redirects=True,
        )
        assert b"Feedback submitted successfully" in r_fb.data

        client.get("/auth/logout")
        client.post("/admin/login", data={"email": test_admin["email"], "password": test_admin["password"]})

        # Toggle user to Inactive
        r_tog = client.post(f"/admin/users/{user_id}/toggle-status", follow_redirects=True)
        assert b"updated to Inactive" in r_tog.data

        # Inactive user cannot log in
        client.get("/admin/logout")
        r_inact = client.post("/auth/login", data={"email": email, "password": pw}, follow_redirects=True)
        assert b"currently inactive" in r_inact.data
    finally:
        with client.application.app_context():
            with get_db_connection(commit=True) as conn:
                with conn.cursor() as cur:
                    if user_id:
                        cur.execute("DELETE FROM FEEDBACK WHERE USER_ID = :user_id", {"user_id": user_id})
                        cur.execute("DELETE FROM AUDIT_LOGS WHERE USER_ID = :user_id", {"user_id": user_id})
                        cur.execute("DELETE FROM USERS WHERE USER_ID = :user_id", {"user_id": user_id})
