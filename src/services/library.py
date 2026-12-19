"""Data for a member's Films and Diary pages."""

from calendar import month_name

from sqlalchemy import select

from src.extensions import db
from src.models import Comment, DiaryEntry, Rating

FILMS_PER_PAGE = 48
COMMENTS_PER_PAGE = 20

FILM_SORTS = {
    "recent": "Recently added",
    "highest": "Highest rated",
    "lowest": "Lowest rated",
    "year": "Release year",
    "title": "Title A–Z",
}


def _sort_key(sort):
    if sort == "highest":
        return lambda item: (
            item["rating"] is None,
            -(item["rating"] or 0),
            item["movie"].title.casefold(),
        )

    if sort == "lowest":
        return lambda item: (
            item["rating"] is None,
            item["rating"] or 0,
            item["movie"].title.casefold(),
        )

    if sort == "title":
        return lambda item: item["movie"].title.casefold()

    return None


def get_user_films(user, sort="recent", page=1):
    """Films the member has rated or logged in their diary.

    A film counts as *watched* as soon as it is rated or logged.
    """
    if sort not in FILM_SORTS:
        sort = "recent"

    ratings = db.session.scalars(
        select(Rating).where(Rating.user_id == user.id)
    ).all()

    entries = db.session.scalars(
        select(DiaryEntry).where(DiaryEntry.user_id == user.id)
    ).all()

    items = {}

    for rating in ratings:
        items[rating.movie_id] = {
            "movie": rating.movie,
            "rating": rating.score,
            "watch_count": 0,
            "last_watched": None,
            "activity": rating.created_at,
        }

    for entry in entries:
        item = items.get(entry.movie_id)

        if item is None:
            item = items[entry.movie_id] = {
                "movie": entry.movie,
                "rating": None,
                "watch_count": 0,
                "last_watched": None,
                "activity": entry.created_at,
            }

        item["watch_count"] += 1

        if (
            item["last_watched"] is None
            or entry.watched_on > item["last_watched"]
        ):
            item["last_watched"] = entry.watched_on

        if entry.created_at and entry.created_at > item["activity"]:
            item["activity"] = entry.created_at

    films = list(items.values())

    if sort == "recent":
        films.sort(key=lambda item: item["activity"], reverse=True)
    elif sort == "year":
        films.sort(
            key=lambda item: (
                item["movie"].release_date is None,
                -(
                    item["movie"].release_date.toordinal()
                    if item["movie"].release_date
                    else 0
                ),
            )
        )
    else:
        films.sort(key=_sort_key(sort))

    rated_scores = [item["rating"] for item in films if item["rating"]]

    distribution = {step / 2: 0 for step in range(1, 21)}

    for score in rated_scores:
        distribution[score] = distribution.get(score, 0) + 1

    total = len(films)
    pages = max(1, -(-total // FILMS_PER_PAGE))
    page = min(max(page, 1), pages)
    start = (page - 1) * FILMS_PER_PAGE

    return {
        "films": films[start:start + FILMS_PER_PAGE],
        "total": total,
        "rated_count": len(rated_scores),
        "average": (
            round(sum(rated_scores) / len(rated_scores), 1)
            if rated_scores else None
        ),
        "distribution": distribution,
        "distribution_max": max(distribution.values() or [0]),
        "page": page,
        "pages": pages,
        "sort": sort,
    }


def get_user_diary(user, year=None):
    """Diary entries grouped by month, newest first."""
    entries = db.session.scalars(
        select(DiaryEntry)
        .where(DiaryEntry.user_id == user.id)
        .order_by(DiaryEntry.watched_on.desc(), DiaryEntry.id.desc())
    ).all()

    years = sorted({entry.watched_on.year for entry in entries}, reverse=True)

    if year is not None:
        entries = [e for e in entries if e.watched_on.year == year]

    scores = {
        rating.movie_id: rating.score
        for rating in db.session.scalars(
            select(Rating).where(Rating.user_id == user.id)
        ).all()
    }

    months = []

    for entry in entries:
        key = (entry.watched_on.year, entry.watched_on.month)

        if not months or months[-1]["key"] != key:
            months.append({
                "key": key,
                "label": f"{month_name[key[1]]} {key[0]}",
                "entries": [],
            })

        months[-1]["entries"].append(entry)

    return {
        "months": months,
        "years": years,
        "year": year,
        "total": len(entries),
        "rewatches": sum(1 for entry in entries if entry.is_rewatch),
        "scores": scores,
    }


def get_user_comments(user, page=1):
    """Comments (and replies) a member wrote on films, newest first.

    Deleted comments are never listed. Each item also carries the
    member's own rating for that film, so the page reads like a diary.
    """
    base = (
        Comment.user_id == user.id,
        Comment.deleted_at.is_(None),
    )

    total = db.session.scalar(
        select(db.func.count(Comment.id)).where(*base)
    ) or 0

    pages = max(1, -(-total // COMMENTS_PER_PAGE))
    page = min(max(page, 1), pages)

    comments = db.session.scalars(
        select(Comment)
        .where(*base)
        .order_by(Comment.created_at.desc(), Comment.id.desc())
        .limit(COMMENTS_PER_PAGE)
        .offset((page - 1) * COMMENTS_PER_PAGE)
    ).all()

    movie_ids = {comment.movie_id for comment in comments}

    scores = {}

    if movie_ids:
        scores = {
            rating.movie_id: rating.score
            for rating in db.session.scalars(
                select(Rating).where(
                    Rating.user_id == user.id,
                    Rating.movie_id.in_(movie_ids),
                )
            ).all()
        }

    items = [
        {
            "comment": comment,
            "movie": comment.movie,
            "score": scores.get(comment.movie_id),
            "likes": len(comment.likes),
            "replies": sum(
                1 for reply in comment.replies if not reply.is_deleted
            ),
            "reply_to": (
                comment.parent.user
                if comment.parent is not None
                and not comment.parent.is_deleted
                else None
            ),
        }
        for comment in comments
    ]

    return {
        "items": items,
        "total": total,
        "page": page,
        "pages": pages,
    }
