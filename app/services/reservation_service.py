"""Reservation queues and physical-copy collection holds."""
import oracledb
from app.database import fetch_all, get_db_connection, extract_oracle_error

MAX_ACTIVE_RESERVATIONS_PER_USER = 5
HOLD_DAYS = 3
ACTIVE = "('Pending', 'Approved', 'Ready')"


def _log(cur, rid, action, details, admin_id=None, user_id=None):
    cur.execute("""INSERT INTO AUDIT_LOGS (ADMIN_ID, USER_ID, ACTION, ENTITY_TYPE, ENTITY_ID, DETAILS)
        VALUES (:aid, :member_id, :action, 'RESERVATION', :rid, :details)""",
        dict(aid=admin_id, member_id=user_id, action=action, rid=rid, details=details))


def _release_copy(cur, copy_id):
    if copy_id:
        cur.execute("""UPDATE BOOK_COPIES SET COPY_STATUS = CASE
            WHEN CONDITION_STATUS IN ('Damaged', 'Lost') THEN CONDITION_STATUS ELSE 'Available' END
            WHERE COPY_ID = :cid AND COPY_STATUS = 'Reserved'""", {"cid": copy_id})


def expire_holds():
    """Release expired holds on requests; no scheduler is required."""
    with get_db_connection(commit=True) as conn:
        with conn.cursor() as cur:
            cur.execute("""SELECT RESERVATION_ID, HELD_COPY_ID, USER_ID FROM RESERVATIONS
                WHERE RESERVATION_STATUS = 'Ready' AND HOLD_EXPIRES_AT <= LOCALTIMESTAMP
                FOR UPDATE SKIP LOCKED""")
            for rid, cid, uid in cur.fetchall():
                _release_copy(cur, cid)
                cur.execute("UPDATE RESERVATIONS SET RESERVATION_STATUS = 'Expired' WHERE RESERVATION_ID = :rid", {"rid": rid})
                _log(cur, rid, 'HOLD_EXPIRED', 'Collection window ended; the copy is available again.', user_id=uid)


def create_reservation(user_id, book_id, notes=None):
    if len(notes or '') > 500:
        raise ValueError('Please keep your note within 500 characters.')
    try:
        with get_db_connection(commit=True) as conn:
            with conn.cursor() as cur:
                cur.execute('SELECT ACCOUNT_STATUS FROM USERS WHERE USER_ID = :member_id FOR UPDATE', {'member_id': int(user_id)})
                user = cur.fetchone()
                if not user or user[0] != 'Active':
                    raise ValueError('Only active members can reserve books.')
                cur.execute('SELECT TITLE FROM BOOKS WHERE BOOK_ID = :bid FOR UPDATE', {'bid': int(book_id)})
                book = cur.fetchone()
                if not book:
                    raise ValueError('This book is no longer in the catalogue.')
                cur.execute(f'SELECT COUNT(*) FROM RESERVATIONS WHERE USER_ID = :member_id AND BOOK_ID = :bid AND RESERVATION_STATUS IN {ACTIVE}', {'member_id': int(user_id), 'bid': int(book_id)})
                if cur.fetchone()[0]:
                    raise ValueError('You already have an active reservation for this book. Open My Reservations to track it.')
                cur.execute(f'SELECT COUNT(*) FROM RESERVATIONS WHERE USER_ID = :member_id AND RESERVATION_STATUS IN {ACTIVE}', {'member_id': int(user_id)})
                if cur.fetchone()[0] >= MAX_ACTIVE_RESERVATIONS_PER_USER:
                    raise ValueError('You can have up to 5 active reservations. Cancel one before requesting another.')
                cur.execute('SELECT COUNT(*) FROM BOOK_COPIES WHERE BOOK_ID = :bid', {'bid': int(book_id)})
                capacity = max(cur.fetchone()[0], 1) * 3
                cur.execute(f'SELECT COUNT(*) FROM RESERVATIONS WHERE BOOK_ID = :bid AND RESERVATION_STATUS IN {ACTIVE}', {'bid': int(book_id)})
                if cur.fetchone()[0] >= capacity:
                    raise ValueError('This reservation queue is full. Please try another title or check back later.')
                rid = cur.var(oracledb.NUMBER)
                cur.execute("""INSERT INTO RESERVATIONS (USER_ID, BOOK_ID, NOTES)
                    VALUES (:member_id, :bid, :notes) RETURNING RESERVATION_ID INTO :rid""",
                    dict(member_id=int(user_id), bid=int(book_id), notes=(notes or '').strip() or None, rid=rid))
                result = int(rid.getvalue()[0])
                _log(cur, result, 'RESERVATION_CREATED', f'Requested {book[0]}', user_id=int(user_id))
                return result
    except oracledb.Error as exc:
        raise ValueError(extract_oracle_error(exc)) from exc


def approve_reservation(reservation_id, admin_id):
    """Approve a request and hold one actual copy when stock permits."""
    with get_db_connection(commit=True) as conn:
        with conn.cursor() as cur:
            cur.execute('SELECT BOOK_ID, RESERVATION_STATUS FROM RESERVATIONS WHERE RESERVATION_ID = :rid FOR UPDATE', {'rid': int(reservation_id)})
            row = cur.fetchone()
            if not row or row[1] not in ('Pending', 'Approved'):
                raise ValueError('Only pending or approved requests can be prepared.')
            cur.execute("""SELECT COPY_ID FROM BOOK_COPIES WHERE BOOK_ID = :bid
                AND COPY_STATUS = 'Available' AND CONDITION_STATUS NOT IN ('Damaged', 'Lost')
                ORDER BY COPY_ID FOR UPDATE SKIP LOCKED""", {'bid': row[0]})
            copy = cur.fetchone()
            status = 'Ready' if copy else 'Approved'
            if copy:
                cur.execute("UPDATE BOOK_COPIES SET COPY_STATUS = 'Reserved' WHERE COPY_ID = :cid", {'cid': copy[0]})
                cur.execute("""UPDATE RESERVATIONS SET RESERVATION_STATUS = 'Ready', APPROVED_BY = :aid,
                    HELD_COPY_ID = :cid, READY_AT = LOCALTIMESTAMP,
                    HOLD_EXPIRES_AT = LOCALTIMESTAMP + NUMTODSINTERVAL(:days, 'DAY')
                    WHERE RESERVATION_ID = :rid""", dict(aid=int(admin_id), cid=copy[0], days=HOLD_DAYS, rid=int(reservation_id)))
            else:
                cur.execute("UPDATE RESERVATIONS SET RESERVATION_STATUS = 'Approved', APPROVED_BY = :aid WHERE RESERVATION_ID = :rid", dict(aid=int(admin_id), rid=int(reservation_id)))
            _log(cur, int(reservation_id), 'RESERVATION_' + status.upper(),
                 'Copy held for 3 days.' if copy else 'Approved; waiting for an available copy.', admin_id=int(admin_id))
            return status


def _close_reservation(reservation_id, status, admin_id=None, user_id=None, reason=None):
    if len(reason or '') > 500:
        raise ValueError('Please keep the reason within 500 characters.')
    with get_db_connection(commit=True) as conn:
        with conn.cursor() as cur:
            cur.execute('SELECT USER_ID, HELD_COPY_ID, RESERVATION_STATUS FROM RESERVATIONS WHERE RESERVATION_ID = :rid FOR UPDATE', {'rid': int(reservation_id)})
            row = cur.fetchone()
            if not row or row[2] not in ('Pending', 'Approved', 'Ready') or (user_id is not None and int(row[0]) != int(user_id)):
                raise ValueError('This reservation is no longer active or does not belong to you.')
            _release_copy(cur, row[1])
            cur.execute('UPDATE RESERVATIONS SET RESERVATION_STATUS = :status, NOTES = COALESCE(:reason, NOTES) WHERE RESERVATION_ID = :rid',
                        dict(status=status, reason=(reason or '').strip() or None, rid=int(reservation_id)))
            _log(cur, int(reservation_id), 'RESERVATION_' + status.upper(), reason or status,
                 admin_id=admin_id, user_id=user_id)


def cancel_reservation(reservation_id, user_id):
    _close_reservation(reservation_id, 'Cancelled', user_id=int(user_id))


def reject_reservation(reservation_id, admin_id, reason=None):
    _close_reservation(reservation_id, 'Rejected', admin_id=int(admin_id), reason=reason)


def admin_cancel_reservation(reservation_id, admin_id):
    _close_reservation(reservation_id, 'Cancelled', admin_id=int(admin_id))


def _list(user_id=None, status='', search=''):
    clauses, params = ['1 = 1'], {}
    if user_id is not None:
        clauses.append('r.USER_ID = :member_id')
        params['member_id'] = int(user_id)
    if status:
        clauses.append('r.RESERVATION_STATUS = :status')
        params['status'] = status
    if search.strip():
        clauses.append('(UPPER(u.FULL_NAME) LIKE :q OR UPPER(u.EMAIL) LIKE :q OR UPPER(vb.TITLE) LIKE :q)')
        params['q'] = '%' + search.strip().upper() + '%'
    return fetch_all(f"""SELECT r.*, vb.TITLE AS BOOK_TITLE, vb.ISBN, vb.AUTHORS, vb.CATEGORY_NAME,
        vb.AVAILABLE_COPIES, u.FULL_NAME AS USER_NAME, u.EMAIL AS USER_EMAIL,
        adm.FULL_NAME AS APPROVED_BY_NAME, bc.ACCESSION_NUMBER AS HELD_ACCESSION,
        br.RETURN_DATE, br.DUE_DATE,
        (SELECT COUNT(*) FROM RESERVATIONS ahead WHERE ahead.BOOK_ID = r.BOOK_ID
         AND ahead.RESERVATION_STATUS IN ('Pending', 'Approved')
         AND (ahead.RESERVATION_DATE < r.RESERVATION_DATE OR
              (ahead.RESERVATION_DATE = r.RESERVATION_DATE AND ahead.RESERVATION_ID < r.RESERVATION_ID))) + 1 AS QUEUE_POSITION
        FROM RESERVATIONS r JOIN VW_AVAILABLE_BOOKS vb ON vb.BOOK_ID = r.BOOK_ID
        JOIN USERS u ON u.USER_ID = r.USER_ID LEFT JOIN ADMINS adm ON adm.ADMIN_ID = r.APPROVED_BY
        LEFT JOIN BOOK_COPIES bc ON bc.COPY_ID = r.HELD_COPY_ID
        LEFT JOIN BORROW_RECORDS br ON br.BORROW_ID = r.BORROW_ID
        WHERE {' AND '.join(clauses)}
        ORDER BY CASE r.RESERVATION_STATUS WHEN 'Ready' THEN 0 WHEN 'Pending' THEN 1 WHEN 'Approved' THEN 2 ELSE 3 END,
        r.RESERVATION_DATE DESC""", params)


def get_user_reservations(user_id, status=''):
    return _list(user_id=user_id, status=status)


def get_all_reservations(status='', search=''):
    return _list(status=status, search=search)
