from datetime import datetime, timezone

from src.extensions import db


class Message(db.Model):
    __tablename__ = "messages"

    id = db.Column(db.Integer, primary_key=True)

    sender_id = db.Column(
        db.Integer,
        db.ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    recipient_id = db.Column(
        db.Integer,
        db.ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    body = db.Column(db.Text, nullable=False)
    media_url = db.Column(db.String(500))
    media_type = db.Column(db.String(10))

    # Optional structured movie attachment shared through a conversation.
    movie_tmdb_id = db.Column(db.Integer, nullable=True, index=True)
    movie_title = db.Column(db.String(255), nullable=True)
    movie_poster_path = db.Column(db.String(255), nullable=True)
    movie_release_date = db.Column(db.String(20), nullable=True)

    created_at = db.Column(
        db.DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    read_at = db.Column(db.DateTime(timezone=True))

    sender = db.relationship("User", foreign_keys=[sender_id])
    recipient = db.relationship("User", foreign_keys=[recipient_id])

    __table_args__ = (
        db.CheckConstraint(
            "sender_id != recipient_id",
            name="ck_message_not_to_self",
        ),
    )
