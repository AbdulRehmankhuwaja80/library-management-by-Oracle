"""Small, paged selections instead of loading an entire catalogue into a form."""
from app.database import fetch_all


def lookup(kind, query='', page=1, selected=None, user_id=None):
    params = {'q': '%' + query.strip().upper()[:150] + '%'}
    if kind == 'books':
        table = 'VW_AVAILABLE_BOOKS'
        fields = "BOOK_ID AS ID, TITLE || ' — ' || ISBN AS LABEL"
        match = '(UPPER(TITLE) LIKE :q OR UPPER(AUTHORS) LIKE :q OR UPPER(ISBN) LIKE :q)'
        key, order = 'BOOK_ID', 'TITLE, BOOK_ID'
    elif kind == 'users':
        table = 'USERS'
        fields = "USER_ID AS ID, FULL_NAME || ' — ' || EMAIL AS LABEL"
        match = "ACCOUNT_STATUS = 'Active' AND (UPPER(FULL_NAME) LIKE :q OR UPPER(EMAIL) LIKE :q OR TO_CHAR(USER_ID) LIKE :q)"
        key, order = 'USER_ID', 'FULL_NAME, USER_ID'
    elif kind == 'copies':
        table = 'BOOK_COPIES bc JOIN BOOKS b ON b.BOOK_ID = bc.BOOK_ID'
        fields = "bc.COPY_ID AS ID, bc.ACCESSION_NUMBER || ' — ' || b.TITLE || ' (' || bc.COPY_STATUS || ')' AS LABEL"
        match = """(bc.COPY_STATUS = 'Available' OR (bc.COPY_STATUS = 'Reserved' AND EXISTS
            (SELECT 1 FROM RESERVATIONS r WHERE r.HELD_COPY_ID = bc.COPY_ID AND r.USER_ID = :member_id
             AND r.RESERVATION_STATUS = 'Ready' AND r.HOLD_EXPIRES_AT > LOCALTIMESTAMP)))
            AND (UPPER(b.TITLE) LIKE :q OR UPPER(b.ISBN) LIKE :q OR UPPER(bc.ACCESSION_NUMBER) LIKE :q)"""
        params['member_id'] = user_id
        key, order = 'bc.COPY_ID', 'b.TITLE, bc.COPY_ID'
    else:
        raise ValueError('Unknown selection type.')
    if selected:
        match = f'({match}) AND {key} = :selected'
        params['selected'] = int(selected)
    params.update(offset=(max(1, int(page)) - 1) * 20, lim=21)
    rows = fetch_all(f'SELECT {fields} FROM {table} WHERE {match} ORDER BY {order} OFFSET :offset ROWS FETCH NEXT :lim ROWS ONLY', params)
    return {'items': rows[:20], 'has_more': len(rows) > 20}


def choices(kind, selected=None, user_id=None):
    rows = lookup(kind, selected=selected, user_id=user_id)['items']
    return [(0, 'Choose a result…')] + [(int(r['id']), r['label']) for r in rows]
