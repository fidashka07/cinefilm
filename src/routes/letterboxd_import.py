"""Import a Letterboxd export (films, ratings, diary dates...) into CINEFILM.

The browser uploads the zip once (``/parse``), then sends the films back in
small batches (``/process``) so a big library shows live progress and never
hits a request timeout.
"""

from concurrent.futures import ThreadPoolExecutor
from datetime import date

from flask import Blueprint, current_app, jsonify, render_template, request
from flask_login import current_user, login_required
from sqlalchemy import func, or_, select

from src.extensions import db
from src.models import Comment, DiaryEntry, Movie, Rating, WatchlistEntry
from src.repositories.movie_repository import MovieRepository
from src.routes.movies import get_movie_service
from src.services.letterboxd_import import (
    LetterboxdImportError,
    clean_item,
    parse_upload,
    review_to_comment,
    search_tmdb,
    to_utc_datetime,
)
from src.services.tmdb_client import TMDBError

letterboxd = Blueprint(
    "letterboxd",
    __name__,
    url_prefix="/import/letterboxd",
)

BATCH_LIMIT = 12
LOOKUP_THREADS = 6


@letterboxd.get("/")
@login_required
def import_page():
    return render_template("profiles/import_letterboxd.html")


@letterboxd.post("/parse")
@login_required
def parse_export():
    uploads = [
        (storage.filename, storage.read())
        for storage in request.files.getlist("files")
        if storage and storage.filename
    ]

    if not uploads:
        return jsonify({"error": "Choose your Letterboxd export first."}), 400

    try:
        films, summary = parse_upload(uploads)
    except LetterboxdImportError as error:
        return jsonify({"error": str(error)}), 400

    return jsonify({"films": films, "summary": summary})


# ----------------------------------------------------------------------
# Batch import
# ----------------------------------------------------------------------

def _local_movie(name, year):
    """A film we already store that matches by title and release year."""
    lowered = name.lower()

    candidates = db.session.scalars(
        select(Movie).where(
            or_(
                func.lower(Movie.title) == lowered,
                func.lower(Movie.original_title) == lowered,
            )
        )
    ).all()

    for movie in candidates:
        if year is None or (movie.release_date and movie.release_date.year == year):
            return movie

    return None


def _genre_map(tmdb):
    return {
        genre["id"]: MovieRepository.get_or_create_genre(genre)
        for genre in tmdb.get_movie_genres()
    }


def _import_item(item, movie, options):
    """Write one film's rating / diary / review / watchlist for the member."""
    user_id = current_user.id
    added = {"rating": False, "diary": 0, "review": False, "watchlist": False}
    notes = []

    rating = db.session.scalar(
        select(Rating).where(Rating.user_id == user_id, Rating.movie_id == movie.id)
    )

    if item["rating"] is not None:
        score = item["rating"] * 2  # Letterboxd 0.5–5  ->  CINEFILM 1–10

        if rating is None:
            db.session.add(Rating(user_id=user_id, movie_id=movie.id, score=score))
            added["rating"] = True
        elif options["overwrite_ratings"] and rating.score != score:
            rating.score = score
            added["rating"] = True
        elif rating.score != score:
            notes.append("kept your existing rating")

    existing_dates = set(
        db.session.scalars(
            select(DiaryEntry.watched_on).where(
                DiaryEntry.user_id == user_id,
                DiaryEntry.movie_id == movie.id,
            )
        )
    )

    for entry in item["diary"]:
        if entry["date"] in existing_dates:
            continue

        existing_dates.add(entry["date"])
        db.session.add(
            DiaryEntry(
                user_id=user_id,
                movie_id=movie.id,
                watched_on=entry["date"],
                is_rewatch=entry["rewatch"],
            )
        )
        added["diary"] += 1

    # Marked "watched" on Letterboxd but never logged or rated there.
    if (
        options["import_watched"]
        and item["watched_only"]
        and not existing_dates
        and rating is None
        and item["rating"] is None
    ):
        db.session.add(
            DiaryEntry(
                user_id=user_id,
                movie_id=movie.id,
                watched_on=item["watched_date"] or date.today(),
            )
        )
        added["diary"] += 1

    if options["import_reviews"] and item["review"]:
        body = review_to_comment(item["review"])

        already = db.session.scalar(
            select(Comment.id).where(
                Comment.user_id == user_id,
                Comment.movie_id == movie.id,
                Comment.parent_id.is_(None),
                Comment.deleted_at.is_(None),
                Comment.body == body,
            )
        )

        if body and not already:
            comment = Comment(user_id=user_id, movie_id=movie.id, body=body)

            if item["review_date"]:
                comment.created_at = to_utc_datetime(item["review_date"])

            db.session.add(comment)
            added["review"] = True

    if item["watchlist"]:
        on_list = db.session.scalar(
            select(WatchlistEntry.id).where(
                WatchlistEntry.user_id == user_id,
                WatchlistEntry.movie_id == movie.id,
            )
        )

        if on_list is None:
            db.session.add(WatchlistEntry(user_id=user_id, movie_id=movie.id))
            added["watchlist"] = True

    return added, notes


@letterboxd.post("/process")
@login_required
def process_batch():
    data = request.get_json(silent=True) or {}
    raw_items = data.get("items")

    if not isinstance(raw_items, list) or not raw_items:
        return jsonify({"error": "Nothing to import."}), 400

    if len(raw_items) > BATCH_LIMIT:
        return jsonify({"error": "Too many films in one request."}), 400

    raw_options = data.get("options") if isinstance(data.get("options"), dict) else {}
    options = {
        "overwrite_ratings": raw_options.get("overwrite_ratings") is True,
        "import_watched": raw_options.get("import_watched") is True,
        "import_reviews": raw_options.get("import_reviews") is True,
    }

    items = [clean_item(raw) for raw in raw_items]
    tmdb = get_movie_service().tmdb

    # 1) Films we already know need no network call.
    movies_by_index = {}
    to_search = {}

    for index, item in enumerate(items):
        if item is None:
            continue

        local = _local_movie(item["name"], item["year"])

        if local is not None:
            movies_by_index[index] = local
        else:
            to_search[index] = item

    # 2) The rest are looked up on TMDB in parallel.
    matches = {}
    lookup_errors = set()

    if to_search:
        with ThreadPoolExecutor(max_workers=LOOKUP_THREADS) as pool:
            futures = {
                index: pool.submit(search_tmdb, tmdb, item["name"], item["year"])
                for index, item in to_search.items()
            }

        for index, future in futures.items():
            try:
                matches[index] = future.result()
            except TMDBError:
                lookup_errors.add(index)
            except Exception:
                current_app.logger.exception("Letterboxd lookup failed.")
                lookup_errors.add(index)

    # 3) Save, one film at a time, so one bad row never loses the others.
    results = []
    genre_map = None

    for index, raw in enumerate(raw_items):
        item = items[index]
        label = {
            "name": (raw.get("name") if isinstance(raw, dict) else None) or "Unknown",
            "year": raw.get("year") if isinstance(raw, dict) else None,
        }

        if item is None:
            results.append({**label, "status": "skipped"})
            continue

        if index in lookup_errors:
            results.append({**label, "status": "error"})
            continue

        try:
            movie = movies_by_index.get(index)

            if movie is None:
                match = matches.get(index)

                if match is None:
                    results.append({**label, "status": "unmatched"})
                    continue

                movie = MovieRepository.get_by_tmdb_id(match["id"])

                if movie is None:
                    if genre_map is None:
                        genre_map = _genre_map(tmdb)

                    movie = MovieRepository.save_movie(
                        dict(match, genre_ids=match.get("genre_ids", [])),
                        genre_map,
                    )
                    db.session.flush()

            added, notes = _import_item(item, movie, options)
            db.session.commit()

            results.append({
                **label,
                "status": "imported",
                "title": movie.title,
                "tmdb_id": movie.tmdb_id,
                "added": added,
                "notes": notes,
            })

        except Exception:
            db.session.rollback()
            current_app.logger.exception("Letterboxd import failed for one film.")
            results.append({**label, "status": "error"})

    return jsonify({"results": results})
