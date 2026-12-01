from urllib.parse import urljoin, urlsplit

from flask import (
    Blueprint,
    current_app,
    flash,
    redirect,
    render_template,
    request,
    url_for,
)
from flask_login import current_user, login_user, logout_user
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer

from src.extensions import db, limiter
from src.forms import (
    ForgotPasswordForm,
    LoginForm,
    RegistrationForm,
    ResetPasswordForm,
)
from src.models import User
from src.services.email_service import email_is_configured, send_email

auth = Blueprint("auth", __name__, url_prefix="/auth")

RESET_TOKEN_MAX_AGE = 30 * 60


def _password_reset_serializer():
    return URLSafeTimedSerializer(current_app.config["SECRET_KEY"])


def is_safe_redirect_url(target):
    if not target:
        return False

    ref_url = urlsplit(request.host_url)
    test_url = urlsplit(urljoin(request.host_url, target))

    return (
        test_url.scheme in {"http", "https"}
        and ref_url.netloc == test_url.netloc
    )


@auth.route("/register", methods=["GET", "POST"])
def register():
    if current_user.is_authenticated:
        return redirect(url_for("index"))

    form = RegistrationForm()

    if form.validate_on_submit():
        user = User(
            username=form.username.data.strip(),
            email=form.email.data.strip().lower(),
        )

        user.set_password(form.password.data)

        db.session.add(user)
        db.session.commit()

        flash("Your account has been created. You can now log in.", "success")

        return redirect(url_for("auth.login"))

    return render_template("auth/register.html", form=form)


@auth.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return redirect(url_for("index"))

    form = LoginForm()

    if form.validate_on_submit():
        email = form.email.data.strip().lower()

        user = User.query.filter_by(email=email).first()

        if user and user.check_password(form.password.data):
            login_user(user, remember=form.remember_me.data)

            next_page = request.args.get("next")

            if is_safe_redirect_url(next_page):
                return redirect(next_page)

            flash("Welcome back!", "success")
            return redirect(url_for("index"))

        flash("Invalid email or password.", "error")

    return render_template("auth/login.html", form=form)


@auth.route("/forgot-password", methods=["GET", "POST"])
@limiter.limit("5 per minute", methods=["POST"])
def forgot_password():
    if current_user.is_authenticated:
        return redirect(url_for("index"))

    form = ForgotPasswordForm()
    if form.validate_on_submit():
        if not email_is_configured():
            flash(
                "Password reset is unavailable because email delivery is not configured on this server.",
                "error",
            )
            return redirect(url_for("auth.login"))

        email = form.email.data.strip().lower()
        user = User.query.filter_by(email=email).first()

        # Use the same response whether the address exists or not.
        if user and user.email:
            token = _password_reset_serializer().dumps(
                {"user_id": user.id, "password_hash": user.password_hash},
                salt="password-reset",
            )
            reset_url = (
                "https://cinefilm-c1ec.onrender.com"
                + url_for("auth.reset_password", token=token)
            )
            send_email(
                user.email,
                "Reset your CINEFILM password",
                "We received a request to reset your CINEFILM password.\n\n"
                f"Use this link within 30 minutes to choose a new password:\n{reset_url}\n\n"
                "If you did not request this, you can ignore this email.",
            )

        flash(
            "If an account exists for that email, a password reset link has been sent.",
            "info",
        )
        return redirect(url_for("auth.login"))

    return render_template("auth/forgot_password.html", form=form)


@auth.route("/reset-password/<token>", methods=["GET", "POST"])
@limiter.limit("10 per minute", methods=["POST"])
def reset_password(token):
    if current_user.is_authenticated:
        return redirect(url_for("index"))

    try:
        token_data = _password_reset_serializer().loads(
            token,
            salt="password-reset",
            max_age=RESET_TOKEN_MAX_AGE,
        )
    except (BadSignature, SignatureExpired):
        flash("This password reset link is invalid or has expired.", "error")
        return redirect(url_for("auth.forgot_password"))

    if not isinstance(token_data, dict):
        flash("This password reset link is invalid or has expired.", "error")
        return redirect(url_for("auth.forgot_password"))

    user = db.session.get(User, token_data.get("user_id"))
    if not user or user.password_hash != token_data.get("password_hash"):
        flash("This password reset link is invalid or has expired.", "error")
        return redirect(url_for("auth.forgot_password"))

    form = ResetPasswordForm()
    if form.validate_on_submit():
        user.set_password(form.password.data)
        db.session.commit()
        flash("Your password has been reset. You can now log in.", "success")
        return redirect(url_for("auth.login"))

    return render_template("auth/reset_password.html", form=form)


@auth.route("/logout", methods=["POST"])
def logout():
    if current_user.is_authenticated:
        logout_user()
        flash("You have been logged out.", "success")

    return redirect(url_for("index"))