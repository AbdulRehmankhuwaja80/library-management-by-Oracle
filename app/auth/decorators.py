"""Role-based authentication and authorization decorators."""

from functools import wraps
from flask import session, redirect, url_for, flash, abort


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
        return view_func(*args, **kwargs)
    return wrapped
