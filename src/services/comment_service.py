"""Comments, replies and popcorn likes for movies.

Rules
-----
* A comment is 1-1000 characters. Replies are one level deep: replying to a
  reply attaches the new reply to the same top-level comment (the author
  usually starts it with an ``@name`` mention).
* Deleting a comment that has replies keeps a "deleted" placeholder so the
  conversation under it is not lost; otherwise the comment is removed. If the
  last reply of a placeholder is deleted, the placeholder goes too.
* Likes are idempotent: liking twice, or unliking something not liked, is not
  an error.
* Everything is loaded with a fixed number of queries per page (counts and
  "liked by me" flags are fetched in bulk), so there is no N+1 problem.
"""

from __future__ import annotations

import re
from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import joinedload

from src.extensions import db
from src.models import Comment, CommentLike, Movie, MovieLike

MAX_BODY_LENGTH = 1000
PAGE_SIZE = 10
MAX_PAGE = 1000

SORT_NEW = "new"
SORT_TOP = "top"


class CommentError(Exception):
    """A problem the user can understand, with the HTTP status to return."""

    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.message = message
        self.status = status


# --------------------------------------------------------------------------
# Helpers
# --------------------------------------------------------------------------


def find_movie(tmdb_id: int) -> Movie | None:
    return db.session.scalar(select(Movie).where(Movie.tmdb_id == tmdb_id))


def clean_body(raw) -> str:
    if not isinstance(raw, str):
        raise CommentError("Write something first.")

    text = raw.replace("\r\n", "\n").replace("\r", "\n").strip()
    text = re.sub(r"\n{3,}", "\n\n", text)

    if not text:
        raise CommentError("Write something first.")

    if len(text) > MAX_BODY_LENGTH:
        raise CommentError(
            f"Comments can be up to {MAX_BODY_LENGTH} characters long."
        )

    return text


def _iso(moment: datetime | None) -> str | None:
    if moment is None:
        return None

    if moment.tzinfo is None:       # SQLite hands back naive UTC values
        moment = moment.replace(tzinfo=UTC)

    return moment.astimezone(UTC).isoformat().replace("+00:00", "Z")


def serialize_user(user) -> dict:
    return {
        "username": user.username,
        "display_name": user.display_name or user.username,
        "avatar_url": user.avatar_url or None,
    }


def serialize_comments(comments: list[Comment], viewer_id: int | None) -> list[dict]:
    """Turns comments into JSON-ready dicts using three bulk queries."""
    ids = [comment.id for comment in comments]

    if not ids:
        return []

    like_counts = dict(
        db.session.execute(
            select(CommentLike.comment_id, func.count(CommentLike.id))
            .where(CommentLike.comment_id.in_(ids))
            .group_by(CommentLike.comment_id)
        ).all()
    )

    reply_counts = dict(
        db.session.execute(
            select(Comment.parent_id, func.count(Comment.id))
            .where(Comment.parent_id.in_(ids))
            .group_by(Comment.parent_id)
        ).all()
    )

    liked_by_viewer = set()

    if viewer_id is not None:
        liked_by_viewer = set(
            db.session.scalars(
                select(CommentLike.comment_id).where(
                    CommentLike.user_id == viewer_id,
                    CommentLike.comment_id.in_(ids),
                )
            )
        )

    result = []

    for comment in comments:
        deleted = comment.is_deleted

        result.append(
            {
                "id": comment.id,
                "parent_id": comment.parent_id,
                "deleted": deleted,
                "body": None if deleted else comment.body,
                "media_url": None if deleted else comment.media_url,
                "media_type": None if deleted else comment.media_type,
                "has_spoiler": False if deleted else comment.has_spoiler,
                "created_at": _iso(comment.created_at),
                "user": None if deleted else serialize_user(comment.user),
                "like_count": 0 if deleted else like_counts.get(comment.id, 0),
                "liked": False if deleted else comment.id in liked_by_viewer,
                "reply_count": reply_counts.get(comment.id, 0),
                "is_mine": (
                    not deleted
                    and viewer_id is not None
                    and comment.user_id == viewer_id
                ),
            }
        )

    return result


# --------------------------------------------------------------------------
# Reading
# --------------------------------------------------------------------------


def list_comments(
    movie: Movie,
    viewer_id: int | None,
    sort: str = SORT_NEW,
    page: int = 1,
) -> dict:
    page = min(max(1, page), MAX_PAGE)

    query = (
        select(Comment)
        .where(Comment.movie_id == movie.id, Comment.parent_id.is_(None))
        .options(joinedload(Comment.user))
    )

    if sort == SORT_TOP:
        like_count = (
            select(func.count(CommentLike.id))
            .where(CommentLike.comment_id == Comment.id)
            .correlate(Comment)
            .scalar_subquery()
        )
        query = query.order_by(
            like_count.desc(), Comment.created_at.desc(), Comment.id.desc()
        )
    else:
        sort = SORT_NEW
        query = query.order_by(Comment.created_at.desc(), Comment.id.desc())

    rows = (
        db.session.scalars(
            query.offset((page - 1) * PAGE_SIZE).limit(PAGE_SIZE + 1)
        )
        .unique()
        .all()
    )

    total = db.session.scalar(
        select(func.count(Comment.id)).where(
            Comment.movie_id == movie.id,
            Comment.deleted_at.is_(None),
        )
    )

    return {
        "comments": serialize_comments(rows[:PAGE_SIZE], viewer_id),
        "total": total or 0,
        "page": page,
        "sort": sort,
        "has_more": len(rows) > PAGE_SIZE,
    }


def list_replies(comment: Comment, viewer_id: int | None) -> list[dict]:
    replies = (
        db.session.scalars(
            select(Comment)
            .where(Comment.parent_id == comment.id)
            .options(joinedload(Comment.user))
            .order_by(Comment.created_at, Comment.id)
        )
        .unique()
        .all()
    )

    return serialize_comments(replies, viewer_id)


# --------------------------------------------------------------------------
# Writing
# --------------------------------------------------------------------------


def create_comment(
    user,
    movie: Movie,
    body,
    parent_id=None,
    has_spoiler=False,
    media_url=None,
    media_type=None,
) -> Comment:
    if body is not None and not isinstance(body, str):
        raise CommentError("Comment must be text.")

    text = (body or "").strip()
    if text:
        text = clean_body(text)
    elif not media_url:
        raise CommentError("Write something or attach an image/GIF.")
    parent = None

    if parent_id is not None:
        if isinstance(parent_id, bool) or not isinstance(parent_id, int):
            raise CommentError("Invalid comment to reply to.")

        target = db.session.get(Comment, parent_id)

        if target is None or target.movie_id != movie.id:
            raise CommentError("That comment no longer exists.", 404)

        if target.is_deleted:
            raise CommentError("That comment was deleted.", 404)

        parent = target.parent or target       # keep replies one level deep

    comment = Comment(
        user_id=user.id,
        movie_id=movie.id,
        parent_id=parent.id if parent else None,
        body=text,
        media_url=media_url,
        media_type=media_type,
        has_spoiler=has_spoiler is True,
    )

    db.session.add(comment)
    db.session.commit()

    return comment


def delete_comment(user, comment: Comment) -> bool:
    """Deletes the user's own comment. Returns True if it became a placeholder."""
    if comment.is_deleted:
        raise CommentError("That comment was already deleted.", 404)

    if comment.user_id != user.id:
        raise CommentError("You can only delete your own comments.", 403)

    has_replies = comment.parent_id is None and (
        db.session.scalar(
            select(func.count(Comment.id)).where(Comment.parent_id == comment.id)
        )
        > 0
    )

    if has_replies:
        comment.deleted_at = datetime.now(UTC)
        comment.body = ""
        comment.has_spoiler = False
        comment.likes.clear()
        db.session.commit()
        return True

    parent = comment.parent

    if parent is not None and parent.is_deleted:
        siblings = db.session.scalar(
            select(func.count(Comment.id)).where(
                Comment.parent_id == parent.id,
                Comment.id != comment.id,
            )
        )

        if siblings == 0:
            comment = parent        # last reply gone: drop the placeholder too

    db.session.delete(comment)
    db.session.commit()

    return False


# --------------------------------------------------------------------------
# Likes (popcorn)
# --------------------------------------------------------------------------


def _count(model, column, value) -> int:
    return db.session.scalar(
        select(func.count(model.id)).where(column == value)
    ) or 0


def set_comment_like(user, comment: Comment, liked: bool) -> dict:
    if comment.is_deleted:
        raise CommentError("That comment was deleted.", 404)

    existing = db.session.scalar(
        select(CommentLike).where(
            CommentLike.user_id == user.id,
            CommentLike.comment_id == comment.id,
        )
    )

    try:
        if liked and existing is None:
            db.session.add(CommentLike(user_id=user.id, comment_id=comment.id))
            db.session.commit()
        elif not liked and existing is not None:
            db.session.delete(existing)
            db.session.commit()
    except IntegrityError:
        db.session.rollback()           # a double click raced us: already liked

    return {
        "liked": liked,
        "like_count": _count(CommentLike, CommentLike.comment_id, comment.id),
    }


def movie_like_state(movie: Movie, viewer_id: int | None) -> dict:
    liked = False

    if viewer_id is not None:
        liked = (
            db.session.scalar(
                select(MovieLike.id).where(
                    MovieLike.user_id == viewer_id,
                    MovieLike.movie_id == movie.id,
                )
            )
            is not None
        )

    return {
        "liked": liked,
        "like_count": _count(MovieLike, MovieLike.movie_id, movie.id),
    }


def set_movie_like(user, movie: Movie, liked: bool) -> dict:
    existing = db.session.scalar(
        select(MovieLike).where(
            MovieLike.user_id == user.id,
            MovieLike.movie_id == movie.id,
        )
    )

    try:
        if liked and existing is None:
            db.session.add(MovieLike(user_id=user.id, movie_id=movie.id))
            db.session.commit()
        elif not liked and existing is not None:
            db.session.delete(existing)
            db.session.commit()
    except IntegrityError:
        db.session.rollback()

    return {
        "liked": liked,
        "like_count": _count(MovieLike, MovieLike.movie_id, movie.id),
    }
