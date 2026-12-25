"""Run against a configured, upgraded Oracle schema using the shared app fixture."""
from datetime import date, timedelta
import pytest
from app.database import fetch_one, get_db_connection
from app.services import book_service, borrowing_service, reservation_service, user_service, fine_service


def test_held_copy_cancellation_expiry_ownership_and_issue(app, test_admin, unique_suffix):
    with app.app_context():
        uid = other_uid = bid = cid = borrow_id = None
        try:
            category = fetch_one('SELECT CATEGORY_ID FROM CATEGORIES FETCH FIRST 1 ROWS ONLY')['category_id']
            author = fetch_one('SELECT AUTHOR_ID FROM AUTHORS FETCH FIRST 1 ROWS ONLY')['author_id']
            uid = user_service.register_user('Hold Reader', f'hold_{unique_suffix}@example.edu', '', 'Reader1234')
            other_uid = user_service.register_user('Other Reader', f'other_{unique_suffix}@example.edu', '', 'Reader1234')
            bid = book_service.create_book(f'HOLD-{unique_suffix}', 'Hold test title', category, [author], '', 2025, '', 'T-1', test_admin['admin_id'])
            cid = book_service.add_book_copy(bid, f'HOLD-{unique_suffix}', 'Good', test_admin['admin_id'])

            rid = reservation_service.create_reservation(uid, bid)
            assert reservation_service.approve_reservation(rid, test_admin['admin_id']) == 'Ready'
            copy = fetch_one('SELECT COPY_STATUS FROM BOOK_COPIES WHERE COPY_ID = :cid', {'cid': cid})
            assert copy['copy_status'] == 'Reserved'
            with pytest.raises(ValueError):
                borrowing_service.issue_book(other_uid, cid, test_admin['admin_id'], date.today() + timedelta(days=14))
            reservation_service.cancel_reservation(rid, uid)
            assert fetch_one('SELECT COPY_STATUS FROM BOOK_COPIES WHERE COPY_ID = :cid', {'cid': cid})['copy_status'] == 'Available'

            rid = reservation_service.create_reservation(uid, bid)
            reservation_service.approve_reservation(rid, test_admin['admin_id'])
            with get_db_connection(commit=True) as conn:
                with conn.cursor() as cur:
                    cur.execute("UPDATE RESERVATIONS SET HOLD_EXPIRES_AT = LOCALTIMESTAMP - INTERVAL '1' MINUTE WHERE RESERVATION_ID = :rid", {'rid': rid})
            reservation_service.expire_holds()
            assert fetch_one('SELECT RESERVATION_STATUS FROM RESERVATIONS WHERE RESERVATION_ID = :rid', {'rid': rid})['reservation_status'] == 'Expired'
            assert fetch_one('SELECT COPY_STATUS FROM BOOK_COPIES WHERE COPY_ID = :cid', {'cid': cid})['copy_status'] == 'Available'

            rid = reservation_service.create_reservation(uid, bid)
            reservation_service.approve_reservation(rid, test_admin['admin_id'])
            # No manual reservation ID: the procedure links the matching hold.
            borrow_id = borrowing_service.issue_book(uid, cid, test_admin['admin_id'], date.today() + timedelta(days=14))
            reservation = fetch_one('SELECT RESERVATION_STATUS, BORROW_ID FROM RESERVATIONS WHERE RESERVATION_ID = :rid', {'rid': rid})
            assert reservation['reservation_status'] == 'Fulfilled'
            assert reservation['borrow_id'] == borrow_id
            borrowing_service.return_book(borrow_id, test_admin['admin_id'], condition_status='Good')

            # Backdate and reassess on a separate loan to exercise partial waiver totals.
            second_borrow = borrowing_service.issue_book(uid, cid, test_admin['admin_id'], date.today() + timedelta(days=14))
            with get_db_connection(commit=True) as conn:
                with conn.cursor() as cur:
                    cur.execute('UPDATE BORROW_RECORDS SET ISSUE_DATE = TRUNC(SYSDATE)-10, DUE_DATE = TRUNC(SYSDATE)-3 WHERE BORROW_ID = :bid', {'bid': second_borrow})
            assert borrowing_service.return_book(second_borrow, test_admin['admin_id'], daily_rate=10, condition_status='Good') == 30
            fid = fetch_one('SELECT FINE_ID FROM FINES WHERE BORROW_ID = :bid', {'bid': second_borrow})['fine_id']
            fine_service.record_payment(fid, 10, 'Cash', 'PARTIAL', test_admin['admin_id'])
            fine_service.waive_fine(fid, test_admin['admin_id'])
            summary = fine_service.get_user_fine_summary(uid)
            assert float(summary['unpaid_amount']) == 0
            assert float(summary['paid_amount']) == 10
            assert float(summary['waived_amount']) == 20
            assert float(fine_service.get_user_fines(uid)[0]['remaining_amount']) == 0
        finally:
            with get_db_connection(commit=True) as conn:
                with conn.cursor() as cur:
                    if bid:
                        cur.execute('DELETE FROM RESERVATIONS WHERE BOOK_ID = :bid', {'bid': bid})
                    if uid:
                        cur.execute('DELETE FROM PAYMENTS WHERE FINE_ID IN (SELECT f.FINE_ID FROM FINES f JOIN BORROW_RECORDS br ON br.BORROW_ID = f.BORROW_ID WHERE br.USER_ID = :member_id)', {'member_id': uid})
                        cur.execute('DELETE FROM FINES WHERE BORROW_ID IN (SELECT BORROW_ID FROM BORROW_RECORDS WHERE USER_ID = :member_id)', {'member_id': uid})
                        cur.execute('DELETE FROM BORROW_RECORDS WHERE USER_ID = :member_id', {'member_id': uid})
                    if bid:
                        cur.execute('DELETE FROM BOOK_COPIES WHERE BOOK_ID = :bid', {'bid': bid})
                        cur.execute('DELETE FROM BOOKS WHERE BOOK_ID = :bid', {'bid': bid})
                    for member_id in (uid, other_uid):
                        if member_id:
                            cur.execute('DELETE FROM AUDIT_LOGS WHERE USER_ID = :member_id', {'member_id': member_id})
                            cur.execute('DELETE FROM USERS WHERE USER_ID = :member_id', {'member_id': member_id})
