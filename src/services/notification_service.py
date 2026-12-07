import logging
from datetime import date, datetime, timedelta, timezone

from flask import current_app
from sqlalchemy import select

from src.extensions import db
from src.models import Notification, User, WatchlistEntry
from src.services.email_service import email_is_configured, send_email
from src.services.email_templates import render_email

logger = logging.getLogger(__name__)

TMDB_IMAGE_BASE = "https://image.tmdb.org/t/p/w342"

# Notification types that are also delivered by email.
EMAIL_TYPES = {
    "new_follower",
    "release_reminder",
    "release_day",
    "released",
}

# How long after release a missed "it's out" alert is still useful.
RELEASED_WINDOW_DAYS = 14

# Emails older than this are never sent late.
EMAIL_MAX_AGE_DAYS = 3


class NotificationService:

    # ------------------------------------------------------------------
    # Creation
    # ------------------------------------------------------------------

    @staticmethod
    def create(user_id, movie, notification_type, message, actor=None):
        """Create a notification unless an equivalent one already exists.

        ``movie`` may be ``None`` for social notifications.
        """
        movie_id = movie.id if movie is not None else None
        actor_id = actor.id if actor is not None else None

        recipient = db.session.get(User, user_id)

        if recipient is not None and recipient.notifications_muted:
            return None

        conditions = [
            Notification.user_id == user_id,
            Notification.notification_type == notification_type,
        ]

        if movie_id is not None:
            conditions.append(Notification.movie_id == movie_id)

        if actor_id is not None:
            conditions.append(Notification.actor_id == actor_id)

        existing = db.session.scalar(
            select(Notification.id).where(*conditions)
        )

        if existing:
            return None

        notification = Notification(
            user_id=user_id,
            movie_id=movie_id,
            actor_id=actor_id,
            notification_type=notification_type,
            message=message,
        )

        db.session.add(notification)
        return notification

    @classmethod
    def notify_follow(cls, follower, followed):
        """Tell ``followed`` that ``follower`` started following them.

        A person is only announced once, even if they unfollow and
        follow again, so nobody can spam someone else's inbox.
        """
        if follower.id == followed.id:
            return None

        name = follower.display_name or follower.username

        notification = cls.create(
            followed.id,
            None,
            "new_follower",
            f"{name} started following you.",
            actor=follower,
        )

        if notification is None:
            return None

        db.session.commit()
        cls.deliver_email(notification)

        return notification

    @classmethod
    def generate_due(cls, user):
        """Create reminders for the user's upcoming and released films."""
        today = date.today()

        entries = db.session.scalars(
            select(WatchlistEntry).where(
                WatchlistEntry.user_id == user.id
            )
        ).all()

        created = []

        for entry in entries:
            movie = entry.movie
            release = movie.release_date

            if release is None:
                continue

            if release == today:
                notification_type = "release_day"
                message = (
                    f"{movie.title} is out today! "
                    "It's time to watch."
                )

            elif today < release <= today + timedelta(days=7):
                days = (release - today).days

                notification_type = "release_reminder"
                message = (
                    f"{movie.title} releases in "
                    f"{days} day{'s' if days != 1 else ''}."
                )

            elif cls._was_missed_release(entry, release, today):
                if cls._has_notification(
                    user.id, movie.id, "release_day"
                ):
                    continue

                notification_type = "released"
                message = f"{movie.title} is out now! Your wait is over."

            else:
                continue

            notification = cls.create(
                user.id,
                movie,
                notification_type,
                message,
            )

            if notification:
                created.append(notification)

        if created:
            db.session.commit()

            for notification in created:
                cls.deliver_email(notification)

        return created

    @staticmethod
    def _has_notification(user_id, movie_id, notification_type):
        return db.session.scalar(
            select(Notification.id).where(
                Notification.user_id == user_id,
                Notification.movie_id == movie_id,
                Notification.notification_type == notification_type,
            )
        ) is not None

    @staticmethod
    def _was_missed_release(entry, release, today):
        """True for a film saved *before* release that is now out."""
        if not (
            today - timedelta(days=RELEASED_WINDOW_DAYS)
            <= release
            < today
        ):
            return False

        added_at = entry.added_at

        return added_at is not None and added_at.date() <= release

    @classmethod
    def generate_due_for_all(cls):
        """Run ``generate_due`` for every user with a watchlist."""
        user_ids = db.session.scalars(
            select(WatchlistEntry.user_id).distinct()
        ).all()

        created = 0

        for user_id in user_ids:
            user = db.session.get(User, user_id)

            if user is not None:
                created += len(cls.generate_due(user))

        return created

    # ------------------------------------------------------------------
    # Email delivery
    # ------------------------------------------------------------------

    @staticmethod
    def _absolute(path):
        return current_app.config.get("SITE_URL", "").rstrip("/") + path

    @classmethod
    def build_email(cls, notification):
        """Return ``(subject, text, html)`` for a notification."""
        kind = notification.notification_type
        movie = notification.movie
        actor = notification.actor

        if kind == "new_follower" and actor is not None:
            name = actor.display_name or actor.username
            link = cls._absolute(f"/u/{actor.username}")

            subject = f"{name} started following you on CINEFILM"
            heading = f"{name} is now following you"
            eyebrow = "NEW FOLLOWER"
            cta_label = "View profile"
            image_url = actor.avatar_url or None
            message = (
                f"@{actor.username} just followed you. Take a look at "
                "their profile and see what they have been watching."
            )

        else:
            link = cls._absolute("/notifications/watchlist")
            title = movie.title if movie is not None else "Your film"
            image_url = (
                TMDB_IMAGE_BASE + movie.poster_path
                if movie is not None and movie.poster_path
                else None
            )
            cta_label = "Open my watchlist"
            message = notification.message

            if kind == "release_reminder":
                subject = f"Coming soon: {title}"
                eyebrow = "COMING SOON"
                heading = notification.message
                message = (
                    "A film on your watchlist is almost here. "
                    "Get the popcorn ready."
                )
            elif kind == "release_day":
                subject = f"{title} is out today"
                eyebrow = "OUT TODAY"
                heading = f"{title} is out today"
                message = "It is time to watch. Enjoy the show."
            else:
                subject = f"{title} is out now"
                eyebrow = "NOW SHOWING"
                heading = f"{title} is out now"
                message = (
                    "A film from your watchlist has been released. "
                    "Your wait is over."
                )

        text = f"{notification.message}\n\n{link}\n\n-- CINEFILM"

        html = render_email(
            preheader=notification.message,
            eyebrow=eyebrow,
            heading=heading,
            message=message,
            cta_label=cta_label,
            cta_url=link,
            image_url=image_url,
        )

        return subject, text, html

    @classmethod
    def deliver_email(cls, notification):
        """Email a notification once. Never raises."""
        if (
            notification.email_sent_at is not None
            or notification.notification_type not in EMAIL_TYPES
        ):
            return False

        user = notification.user

        if user is None or not user.email or not email_is_configured():
            return False

        if user.notifications_muted:
            return False

        try:
            subject, text, html = cls.build_email(notification)
            sent = send_email(user.email, subject, text, html=html)

            if sent:
                notification.email_sent_at = datetime.now(timezone.utc)
                db.session.commit()

            return bool(sent)

        except Exception:
            db.session.rollback()
            logger.exception("Could not deliver notification email.")
            return False

    @classmethod
    def send_pending_emails(cls, limit=200):
        """Send emails that could not be delivered earlier."""
        cutoff = datetime.now(timezone.utc) - timedelta(
            days=EMAIL_MAX_AGE_DAYS
        )

        pending = db.session.scalars(
            select(Notification)
            .where(
                Notification.email_sent_at.is_(None),
                Notification.notification_type.in_(EMAIL_TYPES),
                Notification.created_at >= cutoff,
            )
            .order_by(Notification.created_at)
            .limit(limit)
        ).all()

        return sum(1 for item in pending if cls.deliver_email(item))

    # ------------------------------------------------------------------
    # Counters
    # ------------------------------------------------------------------

    @staticmethod
    def unread_count(user_id):
        user = db.session.get(User, user_id)

        if user is not None and user.notifications_muted:
            return 0

        return db.session.scalar(
            select(db.func.count(Notification.id)).where(
                Notification.user_id == user_id,
                Notification.read_at.is_(None),
            )
        ) or 0
