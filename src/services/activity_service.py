"""A simple activity feed built from what members already did.

There is no separate events table: ratings, diary entries, comments
and popcorn likes already carry a timestamp, so the feed is assembled
from them on request.
"""

from datetime import datetime, timezone

from sqlalchemy import select

from src.extensions import db
from src.models import Comment, DiaryEntry, Movie, MovieLike, Rating, User
from src.models.associations import user_follows

PER_PAGE = 20

SCOPE_FOLLOWING = "following"
SCOPE_EVERYONE = "everyone"
SCOPES = (SCOPE_FOLLOWING, SCOPE_EVERYONE)


def time_ago(moment, now=None):
    """'just now', '5m ago', '3h ago', '2d ago', or a short date."""
    if moment is None:
        return ""

    now = now or datetime.now(timezone.utc)

    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)

    seconds = int((now - moment).total_seconds())

    if seconds < 45:
        return "just now"
    if seconds < 3600:
        return f"{max(1, seconds // 60)}m ago"
    if seconds < 86400:
        return f"{seconds // 3600}h ago"
    if seconds < 7 * 86400:
        return f"{seconds // 86400}d ago"

    return moment.strftime("%d %b %Y")


def _following_ids(viewer):
    return set(
        db.session.scalars(
            select(user_follows.c.followed_id).where(
                user_follows.c.follower_id == viewer.id
            )
        ).all()
    )


def _author_filter(column, user_ids):
    return column.in_(user_ids) if user_ids is not None else column.isnot(None)


def get_feed(viewer, scope=SCOPE_FOLLOWING, page=1, per_page=PER_PAGE):
    """Return ``{"events", "has_more", "page", "scope", "following"}``."""
    if scope not in SCOPES:
        scope = SCOPE_FOLLOWING

    page = max(page, 1)
    following = _following_ids(viewer)

    if scope == SCOPE_FOLLOWING:
        user_ids = following

        if not user_ids:
            return {
                "events": [],
                "has_more": False,
                "page": page,
                "scope": scope,
                "following": 0,
            }
    else:
        user_ids = None

    # Each source is capped, so a busy feed never loads everything.
    window = page * per_page + 1
    events = []

    for rating in db.session.scalars(
        select(Rating)
        .where(_author_filter(Rating.user_id, user_ids))
        .order_by(Rating.created_at.desc())
        .limit(window)
    ).all():
        events.append({
            "kind": "rating",
            "at": rating.created_at,
            "user": rating.user,
            "movie": rating.movie,
            "score": rating.score,
        })

    for entry in db.session.scalars(
        select(DiaryEntry)
        .where(_author_filter(DiaryEntry.user_id, user_ids))
        .order_by(DiaryEntry.created_at.desc())
        .limit(window)
    ).all():
        events.append({
            "kind": "rewatch" if entry.is_rewatch else "diary",
            "at": entry.created_at,
            "user": entry.user,
            "movie": entry.movie,
            "watched_on": entry.watched_on,
            "notes": entry.notes,
        })

    for comment in db.session.scalars(
        select(Comment)
        .where(
            _author_filter(Comment.user_id, user_ids),
            Comment.deleted_at.is_(None),
        )
        .order_by(Comment.created_at.desc())
        .limit(window)
    ).all():
        events.append({
            "kind": "reply" if comment.parent_id else "comment",
            "at": comment.created_at,
            "user": comment.user,
            "movie": comment.movie,
            "body": comment.body,
            "has_spoiler": comment.has_spoiler,
        })

    for like in db.session.scalars(
        select(MovieLike)
        .where(_author_filter(MovieLike.user_id, user_ids))
        .order_by(MovieLike.created_at.desc())
        .limit(window)
    ).all():
        user = db.session.get(User, like.user_id)
        movie = db.session.get(Movie, like.movie_id)

        if user is not None and movie is not None:
            events.append({
                "kind": "like",
                "at": like.created_at,
                "user": user,
                "movie": movie,
            })

    def sort_key(event):
        moment = event["at"]

        if moment is not None and moment.tzinfo is None:
            moment = moment.replace(tzinfo=timezone.utc)

        return moment or datetime.min.replace(tzinfo=timezone.utc)

    events = [e for e in events if e["movie"] is not None]
    events.sort(key=sort_key, reverse=True)

    start = (page - 1) * per_page
    chunk = events[start:start + per_page]

    for event in chunk:
        event["ago"] = time_ago(event["at"])

    return {
        "events": chunk,
        "has_more": len(events) > start + per_page,
        "page": page,
        "scope": scope,
        "following": len(following),
    }
