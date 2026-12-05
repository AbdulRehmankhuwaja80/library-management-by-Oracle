"""WTForms for user profile, password change, reservations, and feedback."""

from flask_wtf import FlaskForm
from wtforms import PasswordField, SelectField, StringField, SubmitField, TextAreaField
from wtforms.validators import DataRequired, EqualTo, Length
from app.auth.forms import validate_password_strength


class ProfileForm(FlaskForm):
    full_name = StringField("Full Name", validators=[DataRequired(), Length(min=2, max=120)])
    phone = StringField("Phone Number", validators=[Length(max=30)])
    submit_profile = SubmitField("Update Profile")


class ChangePasswordForm(FlaskForm):
    current_password = PasswordField("Current Password", validators=[DataRequired()])
    new_password = PasswordField("New Password", validators=[DataRequired(), validate_password_strength])
    confirm_password = PasswordField(
        "Confirm New Password",
        validators=[DataRequired(), EqualTo("new_password", message="New passwords must match.")],
    )
    submit_password = SubmitField("Change Password")


class ReservationForm(FlaskForm):
    book_id = SelectField("Select Book", coerce=int, validators=[DataRequired()])
    notes = TextAreaField("Request Notes (Optional)", validators=[Length(max=500)])
    submit = SubmitField("Submit Reservation")


class FeedbackForm(FlaskForm):
    book_id = SelectField("Book", coerce=int, validators=[DataRequired()])
    rating = SelectField(
        "Rating",
        coerce=int,
        choices=[(5, "5 - Excellent"), (4, "4 - Very Good"), (3, "3 - Good"), (2, "2 - Fair"), (1, "1 - Poor")],
        validators=[DataRequired()],
    )
    comments = TextAreaField("Review / Comments", validators=[DataRequired(), Length(min=3, max=1000)])
    submit = SubmitField("Submit Feedback")
