from datetime import datetime, timezone

from src.extensions import db


class Notification(db.Model):
    __tablename__ = "notifications"

    id = db.Column(db.Integer, primary_key=True)

    user_id = db.Column(
        db.Integer,
        db.ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    # Movie-based notifications reference a movie; social ones
    # (for example a new follower) do not.
    movie_id = db.Column(
        db.Integer,
        db.ForeignKey("movies.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )

    # The user who triggered the notification (for example the follower).
    actor_id = db.Column(
        db.Integer,
        db.ForeignKey("users.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )

    notification_type = db.Column(db.String(30), nullable=False)
    message = db.Column(db.String(255), nullable=False)

    created_at = db.Column(
        db.DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    read_at = db.Column(db.DateTime(timezone=True))

    # Set once the notification has been delivered by email.
    email_sent_at = db.Column(db.DateTime(timezone=True))

    user = db.relationship(
        "User",
        back_populates="notifications",
        foreign_keys=[user_id],
    )
    movie = db.relationship("Movie", back_populates="notifications")
    actor = db.relationship("User", foreign_keys=[actor_id])

    __table_args__ = (
        db.UniqueConstraint(
            "user_id",
            "movie_id",
            "notification_type",
            name="uq_notification_user_movie_type",
        ),
    )
