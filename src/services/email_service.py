import logging
import requests

from flask import current_app

logger = logging.getLogger(__name__)


def email_is_configured():
    config = current_app.config
    return bool(
        config.get("BREVO_API_KEY")
        and config.get("MAIL_DEFAULT_SENDER")
    )


def send_email(recipient, subject, body, html=None):
    """Send transactional email through the Brevo HTTP API.

    ``body`` is always sent as the plain-text part; ``html`` is an
    optional rich version shown by modern mail clients.
    """
    config = current_app.config

    if not email_is_configured() or not recipient:
        logger.info("Email not sent: Brevo settings or recipient are missing.")
        return False

    payload = {
        "sender": {
            "name": config.get("MAIL_DEFAULT_NAME", "CINEFILM"),
            "email": config["MAIL_DEFAULT_SENDER"],
        },
        "to": [{"email": recipient}],
        "subject": subject,
        "textContent": body,
    }

    if html:
        payload["htmlContent"] = html

    headers = {
        "accept": "application/json",
        "api-key": config["BREVO_API_KEY"],
        "content-type": "application/json",
    }

    try:
        response = requests.post(
            "https://api.brevo.com/v3/smtp/email",
            json=payload,
            headers=headers,
            timeout=15,
        )
        response.raise_for_status()
        return True

    except requests.HTTPError as error:
        logger.error(
            "Brevo HTTP error %s: %s",
            error.response.status_code,
            error.response.text[:500],
        )
        return False

    except requests.RequestException:
        logger.exception("Could not connect to Brevo API.")
        return False