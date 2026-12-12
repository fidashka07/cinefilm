"""Transactional email behind an Adapter.

The app talks to ``EmailGateway`` (our own interface). ``BrevoGateway``
is an *Adapter* that translates that interface into Brevo's HTTP API, so
swapping providers never touches routes or notification code.
"""
import logging
from abc import ABC, abstractmethod

import requests
from flask import current_app

logger = logging.getLogger(__name__)

BREVO_URL = "https://api.brevo.com/v3/smtp/email"


class EmailGateway(ABC):
    """Target interface the rest of the app depends on."""

    @abstractmethod
    def is_configured(self) -> bool: ...

    @abstractmethod
    def send(self, recipient, subject, body, html=None) -> bool: ...


class BrevoGateway(EmailGateway):
    """Adapter: our interface -> Brevo's HTTP API."""

    def __init__(self, config):
        self.config = config

    def is_configured(self):
        return bool(
            self.config.get("BREVO_API_KEY")
            and self.config.get("MAIL_DEFAULT_SENDER")
        )

    def send(self, recipient, subject, body, html=None):
        if not self.is_configured() or not recipient:
            logger.info("Email not sent: Brevo settings or recipient are missing.")
            return False

        payload = {
            "sender": {
                "name": self.config.get("MAIL_DEFAULT_NAME", "CINEFILM"),
                "email": self.config["MAIL_DEFAULT_SENDER"],
            },
            "to": [{"email": recipient}],
            "subject": subject,
            "textContent": body,
        }
        if html:
            payload["htmlContent"] = html

        headers = {
            "accept": "application/json",
            "api-key": self.config["BREVO_API_KEY"],
            "content-type": "application/json",
        }

        try:
            response = requests.post(
                BREVO_URL, json=payload, headers=headers, timeout=15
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


class ConsoleGateway(EmailGateway):
    """Development gateway: logs emails instead of sending them."""

    def is_configured(self):
        return True

    def send(self, recipient, subject, body, html=None):
        if not recipient:
            return False
        logger.info("[console email] to=%s subject=%s\n%s", recipient, subject, body)
        return True


def get_email_gateway() -> EmailGateway:
    """Factory: choose the gateway from ``EMAIL_BACKEND`` config."""
    config = current_app.config
    backend = config.get("EMAIL_BACKEND", "brevo")

    if backend == "brevo":
        return BrevoGateway(config)
    if backend == "console":
        return ConsoleGateway()
    raise RuntimeError(f"Unknown EMAIL_BACKEND: {backend!r}")


# Public functions kept so existing callers and tests are unchanged.
def email_is_configured():
    return get_email_gateway().is_configured()


def send_email(recipient, subject, body, html=None):
    """Send a transactional email; ``body`` is the plain-text part."""
    return get_email_gateway().send(recipient, subject, body, html=html)
