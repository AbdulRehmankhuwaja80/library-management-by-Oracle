"""Live, actionable in-app updates derived from the member's library records."""
from datetime import date
from app.services import borrowing_service, reservation_service


def member_updates(user_id, borrowings=None, reservations=None):
    loans = borrowings if borrowings is not None else borrowing_service.get_user_borrowings(user_id)
    requests = reservations if reservations is not None else reservation_service.get_user_reservations(user_id)
    updates = []
    for r in requests:
        status = r['reservation_status']
        if status == 'Ready':
            deadline = r['hold_expires_at'].strftime('%d %b, %H:%M')
            updates.append(dict(title='Ready to collect', message=f"{r['book_title']} is held for you until {deadline}. Visit the library desk.", endpoint='user.reservations', tone='success'))
        elif status == 'Approved':
            updates.append(dict(title='Request approved', message=f"{r['book_title']}: waiting for a copy. Visit after it is marked ready to collect.", endpoint='user.reservations', tone='info'))
    for b in loans:
        if b['return_date'] is not None:
            continue
        days = (b['due_date'].date() - date.today()).days if hasattr(b['due_date'], 'date') else (b['due_date'] - date.today()).days
        if b.get('return_requested'):
            updates.append(dict(title='Bring your copy to the desk', message=f"Return requested for {b['book_title']}. Your loan closes when staff receive it.", endpoint='user.borrowings', tone='info'))
        elif days <= 3:
            label = 'Overdue' if days < 0 else 'Due today' if days == 0 else f"Due in {days} {'day' if days == 1 else 'days'}"
            updates.append(dict(title=label, message=f"{b['book_title']}: return it at the library desk to avoid further charges.", endpoint='user.borrowings', tone='danger' if days < 0 else 'warning'))
    for b in loans:
        if b['return_date'] is not None:
            updates.append(dict(title='Return completed', message=f"{b['book_title']} was received by the library. View your borrowing history and any fine details.", endpoint='user.borrowings', tone='success'))
            break
    return updates
