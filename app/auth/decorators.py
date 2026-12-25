"""Role-based authentication and authorization decorators."""

from functools import wraps
from flask import session, redirect, url_for, flash, abort, request


ASSISTANT_ENDPOINTS = {
    "admin.dashboard", "admin.circulation", "admin.return_book", "admin.reservations",
    "admin.approve_reservation", "admin.reject_reservation", "admin.cancel_reservation",
    "admin.fines", "admin.pay_fine", "admin.lookup",
}


def staff_can(endpoint):
    role = session.get("admin_role")
    if role == "SuperAdmin":
        return True
    if role == "Librarian":
        return endpoint != "admin.audit_logs"
    return role == "Assistant" and endpoint in ASSISTANT_ENDPOINTS


def user_login_required(view_func):
    """Ensure the visitor is authenticated as a library member."""
    @wraps(view_func)
    def wrapped(*args, **kwargs):
        if session.get("role") == "admin":
            flash("Please sign in with a member account to access user pages.", "warning")
            return redirect(url_for("admin.dashboard"))
        if session.get("role") != "user" or not session.get("user_id"):
            flash("Please sign in to continue.", "info")
            return redirect(url_for("auth.login"))
        return view_func(*args, **kwargs)
    return wrapped


def admin_login_required(view_func):
    """Ensure the visitor is authenticated as an active administrator."""
    @wraps(view_func)
    def wrapped(*args, **kwargs):
        if session.get("role") == "user":
            abort(403)
        if session.get("role") != "admin" or not session.get("admin_id"):
            flash("Administrator authentication required.", "warning")
            return redirect(url_for("admin.login"))
        if not staff_can(request.endpoint):
            abort(403)
        return view_func(*args, **kwargs)
    return wrapped
