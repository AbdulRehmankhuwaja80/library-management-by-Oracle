"""User-side routes covering all 6 mandatory user modules."""

import math
from urllib.parse import urlsplit
from flask import jsonify
from app.services import lookup_service, notification_service
from flask import Blueprint, current_app, flash, redirect, render_template, request, session, url_for
from app.auth.decorators import user_login_required
from app.services import (
    book_service,
    borrowing_service,
    fine_service,
    report_service,
    reservation_service,
    user_service,
)
from app.user.forms import ChangePasswordForm, FeedbackForm, ProfileForm, ReservationForm

user_bp = Blueprint("user", __name__, url_prefix="/user")


@user_bp.route("/dashboard")
@user_login_required
def dashboard():
    uid = session["user_id"]
    stats = report_service.get_user_dashboard_stats(uid)
    borrowings = borrowing_service.get_user_borrowings(uid)
    reservations = reservation_service.get_user_reservations(uid)
    updates = notification_service.member_updates(uid, borrowings, reservations)
    return render_template(
        "user/dashboard.html",
        stats=stats,
        recent_borrowings=borrowings[:5],
        recent_reservations=reservations[:5],
        updates=updates,
    )


@user_bp.route("/profile", methods=["GET", "POST"])
@user_login_required
def profile():
    uid = session["user_id"]
    user = user_service.get_user_by_id(uid)
    profile_form = ProfileForm(obj=type("Obj", (), user)())
    password_form = ChangePasswordForm()

    if "submit_profile" in request.form and profile_form.validate_on_submit():
        try:
            user_service.update_user_profile(uid, profile_form.full_name.data, profile_form.phone.data)
            session["user_name"] = profile_form.full_name.data.strip()
            flash("Profile updated successfully.", "success")
            return redirect(url_for("user.profile"))
        except ValueError as exc:
            flash(str(exc), "danger")

    if "submit_password" in request.form and password_form.validate_on_submit():
        try:
            user_service.change_user_password(
                uid,
                password_form.current_password.data,
                password_form.new_password.data,
            )
            flash("Password changed successfully.", "success")
            return redirect(url_for("user.profile"))
        except ValueError as exc:
            flash(str(exc), "danger")

    return render_template(
        "user/profile.html",
        user=user,
        profile_form=profile_form,
        password_form=password_form,
    )


@user_bp.route("/books")
@user_login_required
def browse_books():
    category_id = request.args.get("category_id", type=int)
    query = request.args.get("q", "").strip()
    availability = request.args.get("availability", "").strip()
    pub_year = request.args.get("pub_year", type=int)
    page = max(1, request.args.get("page", 1, type=int))
    per_page = current_app.config.get("BOOKS_PER_PAGE", 12)

    categories = book_service.get_categories()
    books, total = book_service.browse_books(
        search=query, availability=availability, pub_year=pub_year,
        category_id=category_id,
        page=page,
        per_page=per_page,
    )
    total_pages = max(1, math.ceil(total / per_page))

    return render_template(
        "user/browse_books.html",
        query=query, availability=availability, pub_year=pub_year,
        years=book_service.get_publication_years(),
        active_book_ids={r["book_id"] for r in reservation_service.get_user_reservations(session["user_id"]) if r["reservation_status"] in ("Pending", "Approved", "Ready")},
        books=books,
        categories=categories,
        selected_category=category_id,
        page=page,
        total_pages=total_pages,
        total=total,
    )


@user_bp.route("/search")
@user_login_required
def search_books():
    """Keep old search links working with the unified catalogue."""
    return browse_books()


@user_bp.route("/books/<int:book_id>", methods=["GET", "POST"])
@user_login_required
def book_detail(book_id):
    book = book_service.get_book_detail(book_id)
    if not book:
        flash("Book not found.", "warning")
        return redirect(url_for("user.browse_books"))

    uid = session["user_id"]
    feedback_form = FeedbackForm()
    feedback_form.book_id.choices = [(book_id, book["title"])]
    feedback_form.book_id.data = book_id

    if feedback_form.validate_on_submit():
        try:
            user_service.submit_feedback(
                uid,
                book_id,
                feedback_form.rating.data,
                feedback_form.comments.data,
            )
            flash("Thank you! Your rating and feedback have been published.", "success")
            return redirect(url_for("user.book_detail", book_id=book_id))
        except ValueError as exc:
            flash(str(exc), "danger")

    user_reservations = reservation_service.get_user_reservations(uid)
    active_reservation = next(
        (r for r in user_reservations if r["book_id"] == book_id and r["reservation_status"] in ("Pending", "Approved", "Ready")),
        None,
    )

    return render_template(
        "user/book_detail.html",
        book=book,
        feedback_form=feedback_form,
        active_reservation=active_reservation,
    )


@user_bp.route("/reservations", methods=["GET", "POST"])
@user_login_required
def reservations():
    uid = session["user_id"]
    status_filter = request.args.get("status", "").strip()
    form = ReservationForm()
    form.book_id.choices = lookup_service.choices("books", request.form.get("book_id", type=int))

    if request.method == "POST":
        # Support both quick reserve POST from book detail/catalogue and full ReservationForm
        quick_book_id = request.form.get("quick_book_id", type=int)
        if quick_book_id:
            try:
                reservation_service.create_reservation(uid, quick_book_id, request.form.get("notes"))
                flash("Book reservation request submitted successfully! An administrator will review it.", "success")
            except ValueError as exc:
                flash(str(exc), "danger")
            next_url = request.form.get("next") or url_for("user.reservations")
            target = urlsplit(next_url)
            if target.scheme or target.netloc or not next_url.startswith("/") or next_url.startswith("//") or "\\" in next_url:
                next_url = url_for("user.reservations")
            return redirect(next_url)

        if form.validate_on_submit():
            try:
                reservation_service.create_reservation(uid, form.book_id.data, form.notes.data)
                flash("Reservation request submitted successfully!", "success")
                return redirect(url_for("user.reservations"))
            except ValueError as exc:
                flash(str(exc), "danger")

    res_list = reservation_service.get_user_reservations(uid, status=status_filter)
    return render_template(
        "user/reservations.html",
        reservations=res_list,
        form=form,
        status_filter=status_filter,
    )


@user_bp.route("/reservations/<int:reservation_id>/cancel", methods=["POST"])
@user_login_required
def cancel_reservation(reservation_id):
    try:
        reservation_service.cancel_reservation(reservation_id, session["user_id"])
        flash("Reservation cancelled.", "info")
    except ValueError as exc:
        flash(str(exc), "danger")
    return redirect(url_for("user.reservations"))


@user_bp.route("/borrowings")
@user_login_required
def borrowings():
    uid = session["user_id"]
    records = borrowing_service.get_user_borrowings(uid)
    active_borrows = [r for r in records if r["return_date"] is None]
    past_borrows = [r for r in records if r["return_date"] is not None]
    return render_template(
        "user/borrowings.html",
        active_borrows=active_borrows,
        past_borrows=past_borrows,
    )


@user_bp.route("/borrowings/<int:borrow_id>/request-return", methods=["POST"])
@user_login_required
def request_return(borrow_id):
    try:
        borrowing_service.request_return(borrow_id, session["user_id"])
        flash("Return request submitted. Please bring the copy to the circulation desk.", "success")
    except ValueError as exc:
        flash(str(exc), "danger")
    return redirect(url_for("user.borrowings"))


@user_bp.route("/fines")
@user_login_required
def fines():
    uid = session["user_id"]
    summary = fine_service.get_user_fine_summary(uid)
    fine_list = fine_service.get_user_fines(uid)
    return render_template(
        "user/fines.html",
        summary=summary,
        fines=fine_list,
        estimates=fine_service.get_user_estimates(uid),
        payments=fine_service.get_user_payments(uid),
        daily_rate=current_app.config["FINE_PER_DAY"], grace_days=current_app.config["FINE_GRACE_DAYS"],
    )


@user_bp.route("/feedback", methods=["GET", "POST"])
@user_login_required
def feedback():
    uid = session["user_id"]
    form = FeedbackForm()
    form.book_id.choices = lookup_service.choices("books", request.form.get("book_id", type=int))

    if form.validate_on_submit():
        try:
            user_service.submit_feedback(uid, form.book_id.data, form.rating.data, form.comments.data)
            flash("Feedback submitted successfully!", "success")
            return redirect(url_for("user.feedback"))
        except ValueError as exc:
            flash(str(exc), "danger")

    my_feedback = user_service.get_user_feedback(uid)
    return render_template(
        "user/feedback.html",
        form=form,
        feedback_list=my_feedback,
    )


@user_bp.route("/feedback/<int:feedback_id>/delete", methods=["POST"])
@user_login_required
def delete_feedback(feedback_id):
    try:
        user_service.delete_user_feedback(feedback_id, session["user_id"])
        flash("Feedback deleted.", "info")
    except ValueError as exc:
        flash(str(exc), "danger")
    return redirect(url_for("user.feedback"))


@user_bp.route("/lookup/books")
@user_login_required
def lookup_books():
    return jsonify(lookup_service.lookup("books", request.args.get("q", ""), request.args.get("page", 1, type=int)))


@user_bp.route("/notifications")
@user_login_required
def notifications():
    return render_template("user/notifications.html", updates=notification_service.member_updates(session["user_id"]))
