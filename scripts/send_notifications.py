"""Create due release notifications and deliver pending emails.

Run this once a day (or more often) from a scheduler, for example a
Render cron job next to ``scripts/update_movies.py``:

    python -m scripts.send_notifications
"""

import logging
import sys

from src import create_app
from src.services.notification_service import NotificationService

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)

logger = logging.getLogger(__name__)


def main():
    app = create_app()

    with app.app_context():
        try:
            created = NotificationService.generate_due_for_all()
            sent = NotificationService.send_pending_emails()

            logger.info("Notifications created: %s", created)
            logger.info("Emails sent: %s", sent)
            return 0

        except Exception:
            logger.exception("Notification run failed.")
            return 1


if __name__ == "__main__":
    sys.exit(main())
