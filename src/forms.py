from flask_wtf import FlaskForm
from flask_wtf.file import FileField, FileAllowed
from wtforms import (
    BooleanField,
    PasswordField,
    SelectField,
    StringField,
    SubmitField,
)
from wtforms.validators import (
    DataRequired,
    Email,
    EqualTo,
    Length,
    Regexp,
    ValidationError,
)

from src.countries import COUNTRY_CHOICES
from src.models import User
from wtforms import TextAreaField
from wtforms.validators import Optional

class RegistrationForm(FlaskForm):
    username = StringField(
        "Username",
        validators=[
            DataRequired(),
            Length(min=3, max=30),
            Regexp(r"^\S+$", message="Username cannot contain spaces."),
        ],
    )

    email = StringField(
        "Email",
        validators=[
            DataRequired(),
            Email(),
            Length(max=120),
        ],
    )

    password = PasswordField(
        "Password",
        validators=[
            DataRequired(),
            Length(min=8, max=128),
        ],
    )

    confirm_password = PasswordField(
        "Confirm password",
        validators=[
            DataRequired(),
            EqualTo("password", message="Passwords must match."),
        ],
    )

    submit = SubmitField("Create account")

    def validate_username(self, field):
        if User.query.filter_by(username=field.data.strip()).first():
            raise ValidationError("This username is already taken.")

    def validate_email(self, field):
        if User.query.filter_by(email=field.data.strip().lower()).first():
            raise ValidationError("This email is already registered.")


class ForgotPasswordForm(FlaskForm):
    email = StringField("Email", validators=[DataRequired(), Email()])
    submit = SubmitField("Send reset link")


class ResetPasswordForm(FlaskForm):
    password = PasswordField(
        "New password",
        validators=[DataRequired(), Length(min=8, max=128)],
    )
    confirm_password = PasswordField(
        "Confirm new password",
        validators=[
            DataRequired(),
            EqualTo("password", message="Passwords must match."),
        ],
    )
    submit = SubmitField("Reset password")


class LoginForm(FlaskForm):
    email = StringField(
        "Email",
        validators=[DataRequired(), Email()],
    )

    password = PasswordField(
        "Password",
        validators=[DataRequired()],
    )

    remember_me = BooleanField("Remember me")

    submit = SubmitField("Log in")
    
class ProfileForm(FlaskForm):
    display_name = StringField(
        "Display name",
        validators=[Optional(), Length(max=60)],
    )

    country_code = SelectField(
        "Country", choices=COUNTRY_CHOICES, validators=[Optional()]
    )

    bio = TextAreaField(
        "About me",
        validators=[Optional(), Length(max=500)],
    )

    cover_text = StringField(
        "Cover text",
        validators=[Optional(), Length(max=60)],
    )

    avatar = FileField(
        "Profile picture",
        validators=[
            Optional(),
            FileAllowed(
                ["jpg", "jpeg", "png", "webp"],
                "Only JPG, PNG and WebP images are allowed.",
            ),
        ],
    )

    website_url = StringField(
        "Website",
        validators=[Optional(), Length(max=500)],
    )

    instagram_url = StringField(
        "Instagram URL",
        validators=[Optional(), Length(max=500)],
    )

    # Patron-only. Rendered as radio cards in the template.
    profile_theme = StringField(
        "Profile template",
        validators=[Optional(), Length(max=20)],
    )

    favorite_genres = TextAreaField("Favorite genres")

    top_movies = TextAreaField("Top 5 movies")

    top_actors = TextAreaField("Top 5 actors")

    submit = SubmitField("Save changes")


class MessageForm(FlaskForm):
    body = TextAreaField(
        "Message",
        validators=[Optional(), Length(max=1000)],
    )

    submit = SubmitField("Send")
