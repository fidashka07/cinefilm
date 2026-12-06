from datetime import UTC, datetime

from src.extensions import db


class Comment(db.Model):
    """A comment on a movie. Replies point to their top-level comment."""

    __tablename__ = "comments"

    id = db.Column(db.Integer, primary_key=True)

    user_id = db.Column(
        db.Integer,
        db.ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    movie_id = db.Column(
        db.Integer,
        db.ForeignKey("movies.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    parent_id = db.Column(
        db.Integer,
        db.ForeignKey("comments.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )

    body = db.Column(db.Text, nullable=False)
    media_url = db.Column(db.String(500))
    media_type = db.Column(db.String(10))

    has_spoiler = db.Column(
        db.Boolean,
        nullable=False,
        default=False,
        server_default=db.false(),
    )

    created_at = db.Column(
        db.DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        nullable=False,
    )

    # Set instead of removing the row when the comment still has replies.
    deleted_at = db.Column(db.DateTime(timezone=True))

    user = db.relationship("User")
    movie = db.relationship("Movie")

    parent = db.relationship(
        "Comment",
        remote_side=[id],
        back_populates="replies",
    )

    replies = db.relationship(
        "Comment",
        back_populates="parent",
        cascade="all, delete-orphan",
        order_by="Comment.created_at, Comment.id",
    )

    likes = db.relationship(
        "CommentLike",
        back_populates="comment",
        cascade="all, delete-orphan",
    )

    @property
    def is_deleted(self) -> bool:
        return self.deleted_at is not None


class CommentLike(db.Model):
    __tablename__ = "comment_likes"

    id = db.Column(db.Integer, primary_key=True)

    user_id = db.Column(
        db.Integer,
        db.ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    comment_id = db.Column(
        db.Integer,
        db.ForeignKey("comments.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    created_at = db.Column(
        db.DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        nullable=False,
    )

    comment = db.relationship("Comment", back_populates="likes")

    __table_args__ = (
        db.UniqueConstraint(
            "user_id",
            "comment_id",
            name="unique_user_comment_like",
        ),
    )
