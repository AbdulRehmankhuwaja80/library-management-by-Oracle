"""WTForms for administrative login, user, catalogue, inventory, circulation, and fine management."""

from datetime import date, timedelta
from flask_wtf import FlaskForm
from wtforms import (
    DateField,
    DecimalField,
    IntegerField,
    PasswordField,
    SelectField,
    SelectMultipleField,
    StringField,
    SubmitField,
    TextAreaField,
)
from wtforms.validators import DataRequired, Email, Length, NumberRange, Optional
from app.auth.forms import validate_password_strength


class AdminLoginForm(FlaskForm):
    email = StringField("Administrator Email", validators=[DataRequired(), Email()])
    password = PasswordField("Password", validators=[DataRequired()])
    submit = SubmitField("Sign In as Admin")


class AdminCreateUserForm(FlaskForm):
    full_name = StringField("Full Name", validators=[DataRequired(), Length(min=2, max=120)])
    email = StringField("Email Address", validators=[DataRequired(), Email(), Length(max=150)])
    phone = StringField("Phone Number", validators=[Optional(), Length(max=30)])
    password = PasswordField("Initial Password", validators=[DataRequired(), validate_password_strength])
    submit = SubmitField("Create Member")


class AdminEditUserForm(FlaskForm):
    full_name = StringField("Full Name", validators=[DataRequired(), Length(min=2, max=120)])
    phone = StringField("Phone Number", validators=[Optional(), Length(max=30)])
    account_status = SelectField(
        "Account Status",
        choices=[("Active", "Active"), ("Inactive", "Inactive")],
        validators=[DataRequired()],
    )
    submit = SubmitField("Save Changes")


class BookForm(FlaskForm):
    isbn = StringField("ISBN", validators=[DataRequired(), Length(min=5, max=20)])
    title = StringField("Book Title", validators=[DataRequired(), Length(min=1, max=255)])
    category_id = SelectField("Category", coerce=int, validators=[DataRequired()])
    author_ids = SelectMultipleField("Authors (Ctrl/Cmd + click for multiple)", coerce=int, validators=[DataRequired()])
    publisher = StringField("Publisher", validators=[Optional(), Length(max=150)])
    publication_year = IntegerField("Publication Year", validators=[Optional(), NumberRange(min=1450, max=2100)])
    shelf_location = StringField("Shelf Location", validators=[Optional(), Length(max=50)])
    description = TextAreaField("Description", validators=[Optional(), Length(max=2000)])
    submit = SubmitField("Save Book")


class CategoryForm(FlaskForm):
    category_name = StringField("Category Name", validators=[DataRequired(), Length(min=2, max=100)])
    description = TextAreaField("Description", validators=[Optional(), Length(max=500)])
    submit = SubmitField("Save Category")


class AuthorForm(FlaskForm):
    author_name = StringField("Author Name", validators=[DataRequired(), Length(min=2, max=150)])
    biography = TextAreaField("Biography", validators=[Optional(), Length(max=1000)])
    submit = SubmitField("Save Author")


class BookCopyForm(FlaskForm):
    book_id = SelectField("Book", coerce=int, validators=[DataRequired()])
    accession_number = StringField("Accession Number", validators=[DataRequired(), Length(min=2, max=50)])
    condition_status = SelectField(
        "Condition",
        choices=[("New", "New"), ("Good", "Good"), ("Fair", "Fair"), ("Damaged", "Damaged"), ("Lost", "Lost")],
        default="Good",
        validators=[DataRequired()],
    )
    submit = SubmitField("Register Copy")


class IssueBookForm(FlaskForm):
    user_id = SelectField("Member", coerce=int, validators=[DataRequired()])
    copy_id = SelectField("Available Physical Copy", coerce=int, validators=[DataRequired()])
    due_date = DateField(
        "Due Date",
        default=lambda: date.today() + timedelta(days=14),
        validators=[DataRequired()],
    )
    reservation_id = IntegerField("Reservation ID (Optional)", validators=[Optional()])
    notes = StringField("Circulation Notes (Optional)", validators=[Optional(), Length(max=500)])
    submit = SubmitField("Issue Book Copy")


class FinePaymentForm(FlaskForm):
    amount = DecimalField("Payment Amount", places=2, validators=[DataRequired(), NumberRange(min=0.01)])
    payment_method = SelectField(
        "Payment Method",
        choices=[("Cash", "Cash"), ("Card", "Card"), ("Bank Transfer", "Bank Transfer"), ("Online", "Online")],
        validators=[DataRequired()],
    )
    payment_reference = StringField("Reference / Receipt #", validators=[Optional(), Length(max=100)])
    submit = SubmitField("Record Payment")
