"""Authentication routes for member registration, login, and logout."""

from flask import Blueprint, flash, redirect, render_template, session, url_for
from app.auth.forms import LoginForm, RegisterForm
from app.services import user_service

auth_bp = Blueprint("auth", __name__, url_prefix="/auth")


@auth_bp.route("/register", methods=["GET", "POST"])
def register():
    if session.get("role") == "user" and session.get("user_id"):
        return redirect(url_for("user.dashboard"))

    form = RegisterForm()
    if form.validate_on_submit():
        try:
            user_service.register_user(
                full_name=form.full_name.data,
                email=form.email.data,
                phone=form.phone.data,
                password=form.password.data,
            )
            flash("Registration successful! You can now sign in to your account.", "success")
            return redirect(url_for("auth.login"))
        except ValueError as exc:
            flash(str(exc), "danger")

    return render_template("auth/register.html", form=form)


@auth_bp.route("/login", methods=["GET", "POST"])
def login():
    if session.get("role") == "user" and session.get("user_id"):
        return redirect(url_for("user.dashboard"))
    if session.get("role") == "admin" and session.get("admin_id"):
        return redirect(url_for("admin.dashboard"))

    form = LoginForm()
    if form.validate_on_submit():
        user, error = user_service.authenticate_user(form.email.data, form.password.data)
        if error:
            flash(error, "danger")
        else:
            session.clear()
            session.permanent = True
            session["role"] = "user"
            session["user_id"] = int(user["user_id"])
            session["user_name"] = user["full_name"]
            session["user_email"] = user["email"]
            flash(f"Welcome back, {user['full_name']}!", "success")
            return redirect(url_for("user.dashboard"))

    return render_template("auth/login.html", form=form)


@auth_bp.route("/logout")
def logout():
    was_admin = session.get("role") == "admin"
    session.clear()
    flash("You have been signed out successfully.", "info")
    return redirect(url_for("admin.login" if was_admin else "auth.login"))
