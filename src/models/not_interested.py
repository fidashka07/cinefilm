from datetime import datetime, timezone

from src.extensions import db


class NotInterestedMovie(db.Model):
    """A movie a member has asked Cinefilm not to recommend again."""

    __tablename__ = "not_interested_movies"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(
        db.Integer,
        db.ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    tmdb_id = db.Column(db.Integer, nullable=False, index=True)
    created_at = db.Column(
        db.DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    __table_args__ = (
        db.UniqueConstraint(
            "user_id", "tmdb_id", name="unique_user_not_interested_movie"
        ),
    )
