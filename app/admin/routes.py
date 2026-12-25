"""Administrative routes covering all 6 mandatory admin modules."""

from datetime import date, datetime, timedelta
from flask import jsonify, abort
from app.services import lookup_service
from app.database import fetch_one, extract_oracle_error
from flask import (
    Blueprint,
    Response,
    current_app,
    flash,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from app.admin.forms import (
    AdminCreateUserForm,
    AdminEditUserForm,
    AdminLoginForm,
    AuthorForm,
    BookCopyForm,
    BookForm,
    CategoryForm,
    FinePaymentForm,
    IssueBookForm,
)
from app.auth.decorators import admin_login_required, staff_can
from app.services import (
    book_service,
    borrowing_service,
    fine_service,
    report_service,
    reservation_service,
    user_service,
)

admin_bp = Blueprint("admin", __name__, url_prefix="/admin")


@admin_bp.route("/login", methods=["GET", "POST"])
def login():
    if session.get("role") == "admin" and session.get("admin_id"):
        return redirect(url_for("admin.dashboard"))

    form = AdminLoginForm()
    if form.validate_on_submit():
        admin, error = user_service.authenticate_admin(form.email.data, form.password.data)
        if error:
            flash(error, "danger")
        else:
            session.clear()
            session.permanent = True
            session["role"] = "admin"
            session["admin_id"] = int(admin["admin_id"])
            session["admin_name"] = admin["full_name"]
            session["admin_email"] = admin["email"]
            session["admin_role"] = admin["admin_role"]
            flash(f"Welcome, {admin['full_name']} ({admin['admin_role']}).", "success")
            return redirect(url_for("admin.dashboard"))

    return render_template("admin/login.html", form=form)


@admin_bp.route("/logout")
def logout():
    session.clear()
    flash("Administrator signed out.", "info")
    return redirect(url_for("index"))


# ----------------------------
# MODULE 1: ADMIN DASHBOARD
# ----------------------------
@admin_bp.route("/dashboard")
@admin_login_required
def dashboard():
    stats = report_service.get_admin_dashboard_stats()
    charts = report_service.get_dashboard_charts()
    recent_borrows = borrowing_service.get_recent_borrows(limit=8)
    recent_users = report_service.get_recent_user_registrations(limit=6) if staff_can('admin.users') else []
    recent_logs = report_service.get_audit_logs(limit=8) if staff_can('admin.audit_logs') else []
    return render_template(
        "admin/dashboard.html",
        stats=stats,
        charts=charts,
        recent_borrows=recent_borrows,
        recent_users=recent_users,
        recent_logs=recent_logs,
    )


# ----------------------------
# MODULE 2: USER MANAGEMENT
# ----------------------------
@admin_bp.route("/users", methods=["GET", "POST"])
@admin_login_required
def users():
    search = request.args.get("q", "").strip()
    status = request.args.get("status", "").strip()
    create_form = AdminCreateUserForm()

    if create_form.validate_on_submit():
        try:
            user_service.register_user(
                create_form.full_name.data,
                create_form.email.data,
                create_form.phone.data,
                create_form.password.data,
            )
            flash(f"Member '{create_form.email.data.strip().lower()}' created successfully.", "success")
            return redirect(url_for("admin.users"))
        except ValueError as exc:
            flash(str(exc), "danger")

    user_list = user_service.get_all_users(search=search, status=status)
    return render_template(
        "admin/users.html",
        users=user_list,
        search=search,
        status_filter=status,
        create_form=create_form,
    )


@admin_bp.route("/users/<int:user_id>", methods=["GET", "POST"])
@admin_login_required
def user_detail(user_id):
    user = user_service.get_user_by_id(user_id)
    if not user:
        flash("User not found.", "warning")
        return redirect(url_for("admin.users"))

    form = AdminEditUserForm(obj=type("Obj", (), user)())
    if form.validate_on_submit():
        try:
            user_service.admin_update_user(
                user_id,
                form.full_name.data,
                form.phone.data,
                form.account_status.data,
                session["admin_id"],
            )
            flash("User account updated.", "success")
            return redirect(url_for("admin.user_detail", user_id=user_id))
        except ValueError as exc:
            flash(str(exc), "danger")

    borrowings = borrowing_service.get_user_borrowings(user_id)
    fines = fine_service.get_user_fines(user_id)
    fine_summary = fine_service.get_user_fine_summary(user_id)
    return render_template(
        "admin/user_detail.html",
        user=user,
        form=form,
        borrowings=borrowings,
        fines=fines,
        fine_summary=fine_summary,
    )


@admin_bp.route("/users/<int:user_id>/toggle-status", methods=["POST"])
@admin_login_required
def toggle_user_status(user_id):
    try:
        new_status = user_service.toggle_user_status(user_id, session["admin_id"])
        flash(f"User account status updated to {new_status}.", "success")
    except ValueError as exc:
        flash(str(exc), "danger")
    return redirect(request.referrer or url_for("admin.users"))


# ----------------------------
# MODULE 3: BOOK CATALOGUE, CATEGORIES & AUTHORS
# ----------------------------
@admin_bp.route("/books")
@admin_login_required
def books():
    search = request.args.get("q", "").strip()
    category_id = request.args.get("category_id", type=int)
    page = max(1, request.args.get("page", 1, type=int))
    book_list, total = book_service.browse_books(search=search, category_id=category_id, page=page, per_page=20)
    categories = book_service.get_categories()
    return render_template(
        "admin/books.html",
        page=page, total_pages=max(1, (total + 19) // 20),
        books=book_list,
        total=total,
        categories=categories,
        search=search,
        selected_category=category_id,
    )


def _populate_book_form_choices(form):
    form.category_id.choices = [(c["category_id"], c["category_name"]) for c in book_service.get_categories()]
    form.author_ids.choices = [(a["author_id"], a["author_name"]) for a in book_service.get_authors()]


@admin_bp.route("/books/add", methods=["GET", "POST"])
@admin_login_required
def add_book():
    form = BookForm()
    _populate_book_form_choices(form)

    if form.validate_on_submit():
        try:
            book_id = book_service.create_book(
                isbn=form.isbn.data,
                title=form.title.data,
                category_id=form.category_id.data,
                author_ids=form.author_ids.data,
                publisher=form.publisher.data,
                pub_year=form.publication_year.data,
                description=form.description.data,
                shelf_location=form.shelf_location.data,
                admin_id=session["admin_id"],
            )
            flash("Book added to catalogue successfully. Now you can register physical copies.", "success")
            return redirect(url_for("admin.inventory", book_id=book_id))
        except ValueError as exc:
            flash(str(exc), "danger")

    return render_template("admin/book_form.html", form=form, is_edit=False)


@admin_bp.route("/books/<int:book_id>/edit", methods=["GET", "POST"])
@admin_login_required
def edit_book(book_id):
    book = book_service.get_book_detail(book_id)
    if not book:
        flash("Book not found.", "warning")
        return redirect(url_for("admin.books"))

    form = BookForm()
    _populate_book_form_choices(form)

    if request.method == "GET":
        form.isbn.data = book["isbn"]
        form.title.data = book["title"]
        form.category_id.data = book["category_id"]
        form.author_ids.data = book["author_ids"]
        form.publisher.data = book["publisher"]
        form.publication_year.data = book["publication_year"]
        form.shelf_location.data = book["shelf_location"]
        form.description.data = book["description"]

    if form.validate_on_submit():
        try:
            book_service.update_book(
                book_id=book_id,
                isbn=form.isbn.data,
                title=form.title.data,
                category_id=form.category_id.data,
                author_ids=form.author_ids.data,
                publisher=form.publisher.data,
                pub_year=form.publication_year.data,
                description=form.description.data,
                shelf_location=form.shelf_location.data,
                admin_id=session["admin_id"],
            )
            flash("Book details updated successfully.", "success")
            return redirect(url_for("admin.books"))
        except ValueError as exc:
            flash(str(exc), "danger")

    return render_template("admin/book_form.html", form=form, is_edit=True, book=book)


@admin_bp.route("/books/<int:book_id>/delete", methods=["POST"])
@admin_login_required
def delete_book(book_id):
    try:
        book_service.delete_book(book_id, session["admin_id"])
        flash("Book deleted from catalogue.", "info")
    except ValueError as exc:
        flash(str(exc), "danger")
    return redirect(url_for("admin.books"))


@admin_bp.route("/categories", methods=["GET", "POST"])
@admin_login_required
def categories():
    form = CategoryForm()
    if form.validate_on_submit():
        edit_id = request.form.get("edit_category_id", type=int)
        try:
            if edit_id:
                book_service.update_category(edit_id, form.category_name.data, form.description.data, session["admin_id"])
                flash("Category updated.", "success")
            else:
                book_service.create_category(form.category_name.data, form.description.data, session["admin_id"])
                flash("Category created.", "success")
            return redirect(url_for("admin.categories"))
        except Exception as exc:
            flash(extract_oracle_error(exc), "danger")

    cat_list = book_service.get_categories()
    return render_template("admin/categories.html", categories=cat_list, form=form)


@admin_bp.route("/categories/<int:category_id>/delete", methods=["POST"])
@admin_login_required
def delete_category(category_id):
    try:
        book_service.delete_category(category_id, session["admin_id"])
        flash("Category deleted.", "info")
    except ValueError as exc:
        flash(str(exc), "danger")
    return redirect(url_for("admin.categories"))


@admin_bp.route("/authors", methods=["GET", "POST"])
@admin_login_required
def authors():
    form = AuthorForm()
    if form.validate_on_submit():
        edit_id = request.form.get("edit_author_id", type=int)
        try:
            if edit_id:
                book_service.update_author(edit_id, form.author_name.data, form.biography.data, session["admin_id"])
                flash("Author updated.", "success")
            else:
                book_service.create_author(form.author_name.data, form.biography.data, session["admin_id"])
                flash("Author created.", "success")
            return redirect(url_for("admin.authors"))
        except Exception as exc:
            flash(extract_oracle_error(exc), "danger")

    author_list = book_service.get_authors()
    return render_template("admin/authors.html", authors=author_list, form=form)


@admin_bp.route("/authors/<int:author_id>/delete", methods=["POST"])
@admin_login_required
def delete_author(author_id):
    try:
        book_service.delete_author(author_id, session["admin_id"])
        flash("Author deleted.", "info")
    except ValueError as exc:
        flash(str(exc), "danger")
    return redirect(url_for("admin.authors"))


# ----------------------------
# MODULE 4: INVENTORY & BOOK COPY MANAGEMENT
# ----------------------------
@admin_bp.route("/inventory", methods=["GET", "POST"])
@admin_login_required
def inventory():
    book_id = request.args.get("book_id", type=int)
    status = request.args.get("status", "").strip()
    search = request.args.get("q", "").strip()

    form = BookCopyForm()
    form.book_id.choices = lookup_service.choices("books", request.form.get("book_id", type=int) or book_id)
    all_books = [{"book_id": value, "title": label} for value, label in form.book_id.choices if value]
    if book_id and request.method == "GET":
        form.book_id.data = book_id

    if form.validate_on_submit():
        try:
            book_service.add_book_copy(
                form.book_id.data,
                form.accession_number.data,
                form.condition_status.data,
                session["admin_id"],
            )
            flash("Physical copy registered successfully.", "success")
            return redirect(url_for("admin.inventory", book_id=form.book_id.data))
        except ValueError as exc:
            flash(str(exc), "danger")

    copies = book_service.get_inventory(book_id=book_id, status=status, search=search)
    return render_template(
        "admin/inventory.html",
        copies=copies,
        books=all_books,
        form=form,
        selected_book=book_id,
        status_filter=status,
        search=search,
    )


@admin_bp.route("/inventory/<int:copy_id>/update", methods=["POST"])
@admin_login_required
def update_copy(copy_id):
    copy_status = request.form.get("copy_status", "Available")
    condition_status = request.form.get("condition_status", "Good")
    try:
        book_service.update_book_copy(copy_id, copy_status, condition_status, session["admin_id"])
        flash("Copy status and condition updated.", "success")
    except ValueError as exc:
        flash(str(exc), "danger")
    return redirect(request.referrer or url_for("admin.inventory"))


# ----------------------------
# MODULE 5: CIRCULATION, RESERVATION & FINE MANAGEMENT
# ----------------------------
@admin_bp.route("/circulation", methods=["GET", "POST"])
@admin_login_required
def circulation():
    form = IssueBookForm()
    member_id = request.form.get("user_id", type=int) or request.args.get("user_id", type=int)
    res_id = request.form.get("reservation_id", type=int) or request.args.get("reservation_id", type=int)
    held = fetch_one("SELECT HELD_COPY_ID, USER_ID FROM RESERVATIONS WHERE RESERVATION_ID = :rid AND RESERVATION_STATUS = 'Ready'", {"rid": res_id}) if res_id else None
    if held and not member_id:
        member_id = held["user_id"]
    selected_copy = request.form.get("copy_id", type=int) or (held["held_copy_id"] if held else None)
    form.user_id.choices = lookup_service.choices("users", member_id)
    form.copy_id.choices = lookup_service.choices("copies", selected_copy, member_id)
    if request.method == "GET":
        form.user_id.data = member_id
        form.copy_id.data = selected_copy
    available_copies = form.copy_id.choices

    if request.method == "GET":
        prefill_user = request.args.get("user_id", type=int)
        prefill_res = request.args.get("reservation_id", type=int)
        if prefill_user:
            form.user_id.data = prefill_user
        if prefill_res:
            form.reservation_id.data = prefill_res
        default_days = current_app.config.get("DEFAULT_BORROW_DAYS", 14)
        form.due_date.data = date.today() + timedelta(days=default_days)

    if form.validate_on_submit():
        try:
            borrow_id = borrowing_service.issue_book(
                user_id=form.user_id.data,
                copy_id=form.copy_id.data,
                admin_id=session["admin_id"],
                due_date=form.due_date.data,
                reservation_id=form.reservation_id.data,
                notes=form.notes.data,
            )
            flash(f"Book copy issued successfully (Borrow ID #{borrow_id}).", "success")
            return redirect(url_for("admin.circulation"))
        except ValueError as exc:
            flash(str(exc), "danger")

    search = request.args.get("q", "").strip()
    daily_rate = current_app.config.get("FINE_PER_DAY", 10)
    grace_days = current_app.config.get("FINE_GRACE_DAYS", 0)
    active_borrows = borrowing_service.get_active_borrows(search=search, daily_rate=daily_rate, grace_days=grace_days)

    return render_template(
        "admin/circulation.html",
        form=form,
        active_borrows=active_borrows,
        search=search,
        available_count=max(0, len(available_copies) - 1),
    )


@admin_bp.route("/circulation/return/<int:borrow_id>", methods=["POST"])
@admin_login_required
def return_book(borrow_id):
    condition_status = request.form.get("condition_status") or None
    daily_rate = current_app.config.get("FINE_PER_DAY", 10)
    grace_days = current_app.config.get("FINE_GRACE_DAYS", 0)
    try:
        fine_amount = borrowing_service.return_book(
            borrow_id=borrow_id,
            admin_id=session["admin_id"],
            daily_rate=daily_rate,
            grace_days=grace_days,
            condition_status=condition_status,
        )
        if fine_amount > 0:
            flash(f"Book returned. Overdue fine of {fine_amount:.2f} assessed.", "warning")
        else:
            flash("Book returned successfully with no overdue fine.", "success")
    except ValueError as exc:
        flash(str(exc), "danger")
    return redirect(url_for("admin.circulation"))


@admin_bp.route("/reservations")
@admin_login_required
def reservations():
    status = request.args.get("status", "").strip()
    search = request.args.get("q", "").strip()
    res_list = reservation_service.get_all_reservations(status=status, search=search)
    return render_template(
        "admin/reservations.html",
        reservations=res_list,
        status_filter=status,
        search=search,
    )


@admin_bp.route("/reservations/<int:reservation_id>/approve", methods=["POST"])
@admin_login_required
def approve_reservation(reservation_id):
    try:
        status = reservation_service.approve_reservation(reservation_id, session["admin_id"])
        flash("Copy held for 3 days. The member can now collect it." if status == "Ready" else "Request approved. No copy is available yet; prepare it when stock returns.", "success")
    except ValueError as exc:
        flash(str(exc), "danger")
    return redirect(request.referrer or url_for("admin.reservations"))


@admin_bp.route("/reservations/<int:reservation_id>/reject", methods=["POST"])
@admin_login_required
def reject_reservation(reservation_id):
    reason = request.form.get("reason", "").strip()
    try:
        reservation_service.reject_reservation(reservation_id, session["admin_id"], reason=reason)
        flash("Reservation rejected.", "info")
    except ValueError as exc:
        flash(str(exc), "danger")
    return redirect(request.referrer or url_for("admin.reservations"))


@admin_bp.route("/reservations/<int:reservation_id>/cancel", methods=["POST"])
@admin_login_required
def cancel_reservation(reservation_id):
    try:
        reservation_service.admin_cancel_reservation(reservation_id, session["admin_id"])
        flash("Reservation cancelled.", "info")
    except ValueError as exc:
        flash(str(exc), "danger")
    return redirect(request.referrer or url_for("admin.reservations"))


@admin_bp.route("/fines")
@admin_login_required
def fines():
    status = request.args.get("status", "").strip()
    search = request.args.get("q", "").strip()
    fine_list = fine_service.get_all_fines(status=status, search=search)
    payments = fine_service.get_recent_payments(limit=20)
    payment_form = FinePaymentForm()
    return render_template(
        "admin/fines.html",
        fines=fine_list,
        payments=payments,
        payment_form=payment_form,
        status_filter=status,
        search=search,
    )


@admin_bp.route("/fines/<int:fine_id>/pay", methods=["POST"])
@admin_login_required
def pay_fine(fine_id):
    form = FinePaymentForm()
    if form.validate_on_submit():
        try:
            fine_service.record_payment(
                fine_id=fine_id,
                amount=form.amount.data,
                payment_method=form.payment_method.data,
                payment_reference=form.payment_reference.data,
                admin_id=session["admin_id"],
            )
            flash("Payment recorded successfully.", "success")
        except ValueError as exc:
            flash(str(exc), "danger")
    else:
        flash("Invalid payment details provided.", "danger")
    return redirect(request.referrer or url_for("admin.fines"))


@admin_bp.route("/fines/<int:fine_id>/waive", methods=["POST"])
@admin_login_required
def waive_fine(fine_id):
    try:
        fine_service.waive_fine(fine_id, session["admin_id"])
        flash("Fine waived.", "info")
    except ValueError as exc:
        flash(str(exc), "danger")
    return redirect(request.referrer or url_for("admin.fines"))


# ----------------------------
# MODULE 6: REPORTS, ANALYTICS & AUDIT LOGS
# ----------------------------
REPORT_OPTIONS = [
    ("total_books", "Total Books"),
    ("available_books", "Available Books"),
    ("issued_books", "Issued Books"),
    ("overdue_books", "Overdue Books"),
    ("user_borrowing", "User Borrowing"),
    ("fine_collection", "Fine Collection"),
    ("category_books", "Category-Wise Books"),
    ("monthly_borrowing", "Monthly Borrowing"),
    ("reservations", "Reservations"),
    ("most_borrowed", "Most Borrowed Books"),
]


def _parse_date(val):
    if not val:
        return None
    try:
        return datetime.strptime(val, "%Y-%m-%d").date()
    except ValueError:
        return None


@admin_bp.route("/reports")
@admin_login_required
def reports():
    report_type = request.args.get("type", "total_books")
    start_str = request.args.get("start_date", "").strip()
    end_str = request.args.get("end_date", "").strip()
    start_date = _parse_date(start_str)
    end_date = _parse_date(end_str)

    valid_types = {k for k, _ in REPORT_OPTIONS}
    if report_type not in valid_types:
        report_type = "total_books"

    report_data = report_service.generate_report(report_type, start_date=start_date, end_date=end_date)
    charts = report_service.get_dashboard_charts()

    return render_template(
        "admin/reports.html",
        report_options=REPORT_OPTIONS,
        report_type=report_type,
        report_data=report_data,
        start_date=start_str,
        end_date=end_str,
        charts=charts,
    )


@admin_bp.route("/reports/export")
@admin_login_required
def export_report():
    report_type = request.args.get("type", "total_books")
    start_date = _parse_date(request.args.get("start_date", "").strip())
    end_date = _parse_date(request.args.get("end_date", "").strip())

    if report_type not in {key for key, _ in REPORT_OPTIONS}:
        abort(400)
    report_data = report_service.generate_report(report_type, start_date=start_date, end_date=end_date)
    csv_content = report_service.export_report_csv(report_data)

    return Response(
        csv_content,
        mimetype="text/csv",
        headers={"Content-Disposition": f"attachment; filename={report_type}_report.csv"},
    )


@admin_bp.route("/audit-logs")
@admin_login_required
def audit_logs():
    action = request.args.get("action", "").strip()
    entity_type = request.args.get("entity_type", "").strip()
    logs = report_service.get_audit_logs(action=action, entity_type=entity_type, limit=150)
    return render_template(
        "admin/audit_logs.html",
        logs=logs,
        action_filter=action,
        entity_filter=entity_type,
    )


@admin_bp.route("/lookup/<kind>")
@admin_login_required
def lookup(kind):
    if kind not in ("books", "users", "copies"):
        abort(404)
    return jsonify(lookup_service.lookup(kind, request.args.get("q", ""), request.args.get("page", 1, type=int), user_id=request.args.get("user_id", type=int)))
