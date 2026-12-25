"""HTTP and business-rule regressions that run without an Oracle instance."""
from contextlib import contextmanager
from datetime import datetime, timedelta
from unittest.mock import MagicMock

import oracledb
import pytest

import app as app_module
from app.config import Config
from app.services import (book_service, borrowing_service, fine_service, lookup_service,
                          notification_service, report_service, reservation_service, user_service)


@pytest.fixture
def ui_app(monkeypatch):
    class UIConfig(Config):
        TESTING = True
        SECRET_KEY = 'local-regression-test-only'
        WTF_CSRF_ENABLED = False

    monkeypatch.setattr(app_module, 'close_pool', lambda: None)
    application = app_module.create_app(UIConfig)
    monkeypatch.setattr('app.database.fetch_one', lambda *a, **kw: {'is_active': 1, 'admin_role': 'SuperAdmin', 'account_status': 'Active'})
    monkeypatch.setattr(reservation_service, 'expire_holds', lambda: None)
    monkeypatch.setattr(reservation_service, 'get_user_reservations', lambda *a, **kw: [])
    monkeypatch.setattr(reservation_service, 'get_all_reservations', lambda *a, **kw: [])
    monkeypatch.setattr(borrowing_service, 'get_user_borrowings', lambda *a, **kw: [])
    monkeypatch.setattr(borrowing_service, 'get_active_borrows', lambda *a, **kw: [])
    monkeypatch.setattr(borrowing_service, 'get_recent_borrows', lambda *a, **kw: [])
    monkeypatch.setattr(book_service, 'get_categories', lambda: [{'category_id': 1, 'category_name': 'Computing', 'book_count': 1}])
    monkeypatch.setattr(book_service, 'get_authors', lambda: [{'author_id': 1, 'author_name': 'Test Author'}])
    monkeypatch.setattr(book_service, 'get_publication_years', lambda: [2025])
    monkeypatch.setattr(book_service, 'browse_books', lambda **kw: ([], 0))
    monkeypatch.setattr(book_service, 'get_inventory', lambda **kw: [])
    monkeypatch.setattr(lookup_service, 'choices', lambda *a, **kw: [(0, 'Choose'), (1, 'Example')])
    monkeypatch.setattr(user_service, 'get_all_users', lambda **kw: [])
    monkeypatch.setattr(user_service, 'get_user_feedback', lambda *a: [])
    monkeypatch.setattr(user_service, 'get_user_by_id', lambda *a: {'user_id': 1, 'full_name': 'Reader', 'phone': '', 'email': 'reader@example.edu', 'account_status': 'Active', 'created_at': datetime.now()})
    stats = dict(currently_borrowed=0, pending_reservations=0, overdue_books=0, outstanding_fines=0,
                 total_users=1, total_books=1, total_copies=1, available_copies=1, borrowed_copies=0,
                 overdue_transactions=0)
    monkeypatch.setattr(report_service, 'get_user_dashboard_stats', lambda *a: stats)
    monkeypatch.setattr(report_service, 'get_admin_dashboard_stats', lambda: stats)
    monkeypatch.setattr(report_service, 'get_dashboard_charts', lambda: dict(category_labels=[], category_counts=[], monthly_labels=[], monthly_counts=[], copy_labels=[], copy_counts=[], fine_labels=[], fine_amounts=[]))
    monkeypatch.setattr(report_service, 'get_recent_user_registrations', lambda **kw: [])
    monkeypatch.setattr(report_service, 'get_audit_logs', lambda **kw: [])
    monkeypatch.setattr(report_service, 'generate_report', lambda *a, **kw: dict(title='Report', columns=[], rows=[]))
    monkeypatch.setattr(fine_service, 'get_user_fine_summary', lambda *a: dict(unpaid_amount=0, paid_amount=0, waived_amount=0))
    for method in ['get_user_fines', 'get_user_estimates', 'get_user_payments', 'get_all_fines', 'get_recent_payments']:
        monkeypatch.setattr(fine_service, method, lambda *a, **kw: [])
    return application


def sign_in(client, role='user'):
    with client.session_transaction() as session:
        session.update(role=role, user_id=1, user_name='Reader', admin_id=1,
                       admin_name='Librarian', admin_role='SuperAdmin')


def test_single_entry_page_and_auth_links(ui_app):
    client = ui_app.test_client()
    response = client.get('/')
    assert response.status_code == 200
    for path in ['/auth/login', '/auth/register', '/admin/login']:
        assert f'href="{path}"'.encode() in response.data
        page = client.get(path)
        assert page.status_code == 200
        assert b'Library home' in page.data
    sign_in(client)
    assert b'Continue to my dashboard' in client.get('/').data
    assert client.get('/auth/logout').location == '/'


@pytest.mark.parametrize('path', ['/user/dashboard', '/user/books', '/user/search', '/user/reservations', '/user/borrowings', '/user/fines', '/user/feedback', '/user/profile', '/user/notifications'])
def test_member_screens_render_empty_states(ui_app, path):
    client = ui_app.test_client()
    sign_in(client)
    assert client.get(path).status_code == 200


@pytest.mark.parametrize('path', ['/admin/dashboard', '/admin/users', '/admin/books', '/admin/books/add', '/admin/categories', '/admin/authors', '/admin/inventory', '/admin/circulation', '/admin/reservations', '/admin/fines', '/admin/reports', '/admin/audit-logs'])
def test_admin_screens_render_empty_states(ui_app, path):
    client = ui_app.test_client()
    sign_in(client, 'admin')
    assert client.get(path).status_code == 200


@pytest.mark.parametrize('path', ['/admin/users', '/admin/books/add', '/admin/inventory', '/admin/reports', '/admin/audit-logs'])
def test_assistant_cannot_manage_catalogue_members_or_reports(ui_app, monkeypatch, path):
    monkeypatch.setattr('app.database.fetch_one', lambda *a, **kw: {'is_active': 1, 'admin_role': 'Assistant'})
    client = ui_app.test_client()
    sign_in(client, 'admin')
    assert client.get(path).status_code == 403
    assert client.post('/admin/fines/1/waive').status_code == 403
    assert client.get('/admin/circulation').status_code == 200


def test_deactivated_sessions_are_revoked(ui_app, monkeypatch):
    client = ui_app.test_client()
    sign_in(client)
    monkeypatch.setattr('app.database.fetch_one', lambda *a, **kw: {'account_status': 'Inactive'})
    assert client.get('/user/dashboard').location == '/'
    with client.session_transaction() as session:
        assert 'role' not in session


@pytest.mark.parametrize('target', ['https://outside.example', '//outside.example', '/\\outside.example'])
def test_quick_reserve_cannot_redirect_to_external_site(ui_app, monkeypatch, target):
    monkeypatch.setattr(reservation_service, 'create_reservation', lambda *a: 1)
    client = ui_app.test_client()
    sign_in(client)
    response = client.post('/user/reservations', data={'quick_book_id': 1, 'next': target})
    assert response.location == '/user/reservations'


def test_mutations_still_require_csrf(ui_app):
    ui_app.config['WTF_CSRF_ENABLED'] = True
    client = ui_app.test_client()
    sign_in(client)
    assert client.post('/user/reservations', data={'quick_book_id': 1}).status_code == 400


def test_lookup_pages_and_binds_search_without_interpolation(monkeypatch):
    captured = {}
    def rows(sql, params):
        captured.update(sql=sql, params=params)
        return [dict(id=i, label=f'Title {i}') for i in range(21)]
    monkeypatch.setattr(lookup_service, 'fetch_all', rows)
    result = lookup_service.lookup('books', "x' OR 1=1 --", page=3)
    assert len(result['items']) == 20 and result['has_more']
    assert captured['params']['offset'] == 40
    assert "x' OR" not in captured['sql']
    assert captured['params']['q'] == "%X' OR 1=1 --%"
    lookup_service.lookup('copies', selected=8, user_id=7)
    assert captured['params']['selected'] == 8 and captured['params']['member_id'] == 7
    assert "r.USER_ID = :member_id" in captured['sql']


@pytest.mark.parametrize('status', ['Pending', 'Approved', 'Ready', 'Fulfilled', 'Expired', 'Cancelled', 'Rejected'])
def test_reservation_cards_explain_next_action(ui_app, monkeypatch, status):
    now = datetime.now()
    row = dict(reservation_id=1, book_id=1, book_title='Test Book', reservation_date=now,
               reservation_status=status, return_date=None, due_date=now + timedelta(days=14),
               queue_position=1, held_accession='ACC-1', hold_expires_at=now + timedelta(days=3), notes=None)
    monkeypatch.setattr(reservation_service, 'get_user_reservations', lambda *a, **kw: [row])
    client = ui_app.test_client()
    sign_in(client)
    response = client.get('/user/reservations')
    assert response.status_code == 200
    assert b'Test Book' in response.data
    if status == 'Ready':
        assert b'ACC-1' in response.data and b'collect your book' in response.data
    if status == 'Approved':
        assert b'waiting for a copy' in response.data


def test_notifications_distinguish_ready_due_return_requested_and_completed():
    now = datetime.now()
    loans = [dict(book_title='Due', due_date=now + timedelta(days=1), return_date=None, return_requested=0),
             dict(book_title='Returning', due_date=now, return_date=None, return_requested=1),
             dict(book_title='Done', due_date=now, return_date=now, return_requested=0)]
    reservations = [dict(book_title='Held', reservation_status='Ready', hold_expires_at=now + timedelta(days=3))]
    updates = notification_service.member_updates(1, loans, reservations)
    assert {u['title'] for u in updates} == {'Ready to collect', 'Due in 1 day', 'Bring your copy to the desk', 'Return completed'}


def mock_transaction(monkeypatch, responses):
    cur = MagicMock()
    cur.__enter__.return_value = cur
    cur.fetchone.side_effect = responses
    conn = MagicMock()
    conn.cursor.return_value = cur
    @contextmanager
    def connection(**kw):
        yield conn
    monkeypatch.setattr(reservation_service, 'get_db_connection', connection)
    return cur


def test_approval_holds_copy_and_sets_collection_deadline(monkeypatch):
    cur = mock_transaction(monkeypatch, [(2, 'Pending'), (9,)])
    assert reservation_service.approve_reservation(1, 5) == 'Ready'
    statements = [(args[0], args[1]) for args, kw in cur.execute.call_args_list]
    assert any("COPY_STATUS = 'Reserved'" in sql and params['cid'] == 9 for sql, params in statements)
    assert any('HOLD_EXPIRES_AT' in sql and params['days'] == 3 for sql, params in statements)


def test_approval_without_stock_does_not_promise_collection(monkeypatch):
    cur = mock_transaction(monkeypatch, [(2, 'Pending'), None])
    assert reservation_service.approve_reservation(1, 5) == 'Approved'
    assert not any("COPY_STATUS = 'Reserved'" in args[0] for args, kw in cur.execute.call_args_list)


def test_other_member_cannot_cancel_a_held_copy(monkeypatch):
    cur = mock_transaction(monkeypatch, [(99, 8, 'Ready')])
    with pytest.raises(ValueError, match='does not belong'):
        reservation_service.cancel_reservation(1, 7)
    assert len(cur.execute.call_args_list) == 1


def test_cancelling_ready_reservation_releases_copy(monkeypatch):
    cur = mock_transaction(monkeypatch, [(7, 8, 'Ready')])
    reservation_service.cancel_reservation(1, 7)
    assert any("COPY_STATUS = 'Reserved'" in args[0] and args[1].get('cid') == 8 for args, kw in cur.execute.call_args_list)


def test_database_failures_do_not_expose_internal_errors(ui_app, monkeypatch):
    def fail(*a, **kw):
        raise oracledb.DatabaseError('ORA-00942 private_schema.secret_table')
    monkeypatch.setattr(book_service, 'browse_books', fail)
    client = ui_app.test_client()
    sign_in(client)
    response = client.get('/user/books')
    assert response.status_code == 503
    assert b'private_schema' not in response.data


def test_all_templates_compile(ui_app):
    for name in ui_app.jinja_env.list_templates():
        ui_app.jinja_env.get_template(name)


def populate_library(monkeypatch):
    """Representative data for rendering tests and local visual inspection only."""
    now = datetime.now()
    book = dict(book_id=1, category_id=1, title='Designing Data-Intensive Applications',
                authors='Martin Kleppmann', category_name='Databases & Data Systems', isbn='9781449373320',
                publication_year=2017, available_copies=2, total_copies=3, borrowed_copies=1,
                shelf_location='DB-A2', publisher='O’Reilly Media', description='Explore reliable, scalable data systems.',
                author_ids=[1], copies=[], feedback=[], avg_rating=None, review_count=0, created_at=now)
    reservation = dict(reservation_id=1, user_id=1, book_id=1, book_title=book['title'], authors=book['authors'],
                       reservation_date=now, reservation_status='Ready', return_date=None,
                       due_date=now + timedelta(days=14), queue_position=1, held_accession='ACC-1013-A',
                       held_copy_id=1, hold_expires_at=now + timedelta(days=3), notes=None,
                       user_name='Ayesha Student', user_email='ayesha@example.edu', available_copies=2)
    loan = dict(borrow_id=1, book_id=1, book_title='Clean Code', accession_number='ACC-1001-A',
                copy_id=2, user_id=1, user_name='Ayesha Student', user_email='ayesha@example.edu',
                issue_date=now - timedelta(days=15), due_date=now - timedelta(days=1), return_date=None,
                borrow_status='Active', overdue_days=1, return_requested=0, is_overdue=1,
                days_remaining=-1, estimated_fine=10, fine_amount=None, isbn='9780132350884', category_name='Software Engineering')
    fine = dict(fine_id=1, book_title='Python Crash Course', accession_number='ACC-1014-A',
                amount=30, paid_total=10, remaining_amount=20, fine_status='Unpaid',
                reason='Overdue return by 3 days', assessed_at=now, user_name='Ayesha Student', user_email='ayesha@example.edu')
    payment = dict(payment_id=1, amount=10, payment_date=now, payment_method='Cash',
                   payment_reference='RCPT-001', book_title=fine['book_title'], user_name='Ayesha Student', recorded_by_name='Librarian', fine_id=1)
    monkeypatch.setattr(book_service, 'browse_books', lambda **kw: ([book], 120))
    monkeypatch.setattr(book_service, 'get_book_detail', lambda *a: book)
    monkeypatch.setattr(reservation_service, 'get_user_reservations', lambda *a, **kw: [reservation])
    monkeypatch.setattr(reservation_service, 'get_all_reservations', lambda *a, **kw: [reservation])
    monkeypatch.setattr(borrowing_service, 'get_user_borrowings', lambda *a, **kw: [loan])
    monkeypatch.setattr(borrowing_service, 'get_active_borrows', lambda *a, **kw: [loan])
    monkeypatch.setattr(fine_service, 'calculate_fine_preview', lambda *a: 10)
    monkeypatch.setattr(fine_service, 'get_user_fines', lambda *a: [fine])
    monkeypatch.setattr(fine_service, 'get_all_fines', lambda **kw: [fine])
    monkeypatch.setattr(fine_service, 'get_user_fine_summary', lambda *a: dict(unpaid_amount=20, paid_amount=10, waived_amount=0))
    monkeypatch.setattr(fine_service, 'get_user_estimates', lambda *a: [dict(book_title=loan['book_title'], estimated_amount=10)])
    monkeypatch.setattr(fine_service, 'get_user_payments', lambda *a: [payment])
    monkeypatch.setattr(fine_service, 'get_recent_payments', lambda **kw: [payment])
    return book, reservation, loan


@pytest.mark.parametrize('path', ['/user/dashboard', '/user/books', '/user/search', '/user/books/1', '/user/reservations', '/user/borrowings', '/user/fines', '/user/notifications', '/admin/books', '/admin/reservations', '/admin/circulation', '/admin/fines'])
def test_populated_screens_render(ui_app, monkeypatch, path):
    populate_library(monkeypatch)
    client = ui_app.test_client()
    sign_in(client, 'admin' if path.startswith('/admin') else 'user')
    assert client.get(path).status_code == 200


def test_catalogue_keeps_filters_and_replaces_duplicate_request_button(ui_app, monkeypatch):
    populate_library(monkeypatch)
    client = ui_app.test_client()
    sign_in(client)
    response = client.get('/user/books?q=systems&availability=available&pub_year=2017&category_id=1')
    assert b'Track request' in response.data
    assert b'quick_book_id' not in response.data
    assert b'q=systems' in response.data and b'availability=available' in response.data
    assert b'aria-current="page"' in response.data


def test_borrowing_return_guidance_and_partial_fine_balance(ui_app, monkeypatch):
    populate_library(monkeypatch)
    client = ui_app.test_client()
    sign_in(client)
    response = client.get('/user/fines')
    for text in [b'20.00', b'10.00', b'Estimated charges', b'RCPT-001', b'Your payment history']:
        assert text in response.data
    assert b'bring your copy to the library desk' in client.get('/user/borrowings').data


def test_expiry_releases_held_copy_and_logs_status(monkeypatch):
    cur = mock_transaction(monkeypatch, [])
    cur.fetchall.return_value = [(3, 8, 7)]
    reservation_service.expire_holds()
    statements = [args[0] for args, kw in cur.execute.call_args_list]
    assert any("COPY_STATUS = 'Reserved'" in sql for sql in statements)
    assert any("RESERVATION_STATUS = 'Expired'" in sql for sql in statements)


def test_staff_lookup_does_not_allow_member_to_search_accounts(ui_app):
    client = ui_app.test_client()
    sign_in(client)
    assert client.get('/admin/lookup/users?q=reader').status_code == 403


def test_unknown_report_export_returns_bad_request(ui_app):
    client = ui_app.test_client()
    sign_in(client, 'admin')
    assert client.get('/admin/reports/export?type=unknown').status_code == 400


def test_public_entry_runs_without_oracle_and_data_actions_fail_gracefully(monkeypatch):
    import app.database as db
    class OfflineConfig(Config):
        TESTING = True
        SECRET_KEY = 'offline-test-only'
        WTF_CSRF_ENABLED = False
        ORACLE_USER = ''
        ORACLE_PASSWORD = ''
        ORACLE_DSN = ''
    monkeypatch.setattr(db, '_pool', None)
    client = app_module.create_app(OfflineConfig).test_client()
    for path in ['/', '/auth/login', '/auth/register', '/admin/login']:
        assert client.get(path).status_code == 200
    assert client.get('/user/dashboard').status_code == 302
    response = client.post('/auth/login', data={'email': 'reader@example.edu', 'password': 'Reader1234'})
    assert response.status_code == 503
    assert b'Back to library home' in response.data
    assert b'ORACLE_PASSWORD' not in response.data
