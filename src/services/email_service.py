import logging
import smtplib
from email.message import EmailMessage

from flask import current_app

logger = logging.getLogger(__name__)


def email_is_configured():
    config = current_app.config
    return all(
        (
            config.get("MAIL_SERVER"),
            config.get("MAIL_PORT"),
            config.get("MAIL_USERNAME"),
            config.get("MAIL_PASSWORD"),
            config.get("MAIL_DEFAULT_SENDER"),
        )
    )


def send_email(recipient, subject, body):
    """Send an email using configured SMTP credentials; fail safely if absent."""
    config = current_app.config
    if not email_is_configured() or not recipient:
        logger.info("Email not sent: SMTP settings or recipient email are missing.")
        return False

    message = EmailMessage()
    message["Subject"] = subject
    message["From"] = config["MAIL_DEFAULT_SENDER"]
    message["To"] = recipient
    message.set_content(body)

    try:
        with smtplib.SMTP(config["MAIL_SERVER"], config["MAIL_PORT"], timeout=15) as smtp:
            if config.get("MAIL_USE_TLS", True):
                smtp.starttls()
            smtp.login(config["MAIL_USERNAME"], config["MAIL_PASSWORD"])
            smtp.send_message(message)
        return True
    except (OSError, smtplib.SMTPException):
        logger.exception("Could not send CINEFILM email.")
        return False
