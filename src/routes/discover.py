from flask import (
    Blueprint,
    current_app,
    jsonify,
    render_template,
    request,
)
from flask_login import current_user
from sqlalchemy import select

from src.extensions import db, limiter
from src.models import DiaryEntry, Movie, NotInterestedMovie, Rating, WatchlistEntry
from src.services.random_movie import NoMovieFound, RandomMovieService
from src.services.tmdb_client import TMDBClient, TMDBError

discover = Blueprint("discover", __name__)

MAX_EXCLUDED_IDS = 60

# Fun icons for the genre chips (TMDB genre ids are stable).
GENRE_EMOJI = {
    28: "💥",     # Action
    12: "🧭",     # Adventure
    16: "🎨",     # Animation
    35: "😂",     # Comedy
    80: "🕵️",     # Crime
    99: "🎥",     # Documentary
    18: "🎭",     # Drama
    10751: "👨‍👩‍👧",  # Family
    14: "🧙",     # Fantasy
    36: "🏛️",     # History
    27: "👻",     # Horror
    10402: "🎵",  # Music
    9648: "🔍",   # Mystery
    10749: "💘",  # Romance
    878: "🚀",    # Science Fiction
    10770: "📺",  # TV Movie
    53: "😰",     # Thriller
    10752: "⚔️",  # War
    37: "🤠",     # Western
}


def get_random_service():
    client = TMDBClient(
        token=current_app.config["TMDB_READ_ACCESS_TOKEN"],
        base_url=current_app.config["TMDB_BASE_URL"],
    )

    return RandomMovieService(client)


def _parse_id_list(raw: str) -> set[int]:
    ids = set()

    for part in (raw or "").split(","):
        part = part.strip()

        if part.isdigit() and len(part) <= 9:
            ids.add(int(part))

        if len(ids) >= MAX_EXCLUDED_IDS:
            break

    return ids


def _movies_user_already_knows(user_id: int) -> set[int]:
    """TMDB ids of movies the user rated, saved to the watchlist or logged."""
    queries = (
        select(Movie.tmdb_id)
        .join(Rating, Rating.movie_id == Movie.id)
        .where(Rating.user_id == user_id),
        select(Movie.tmdb_id)
        .join(WatchlistEntry, WatchlistEntry.movie_id == Movie.id)
        .where(WatchlistEntry.user_id == user_id),
        select(Movie.tmdb_id)
        .join(DiaryEntry, DiaryEntry.movie_id == Movie.id)
        .where(DiaryEntry.user_id == user_id),
    )

    known = set()

    for query in queries:
        known.update(db.session.scalars(query))

    return known


def _is_in_watchlist(user_id: int, tmdb_id: int) -> bool:
    return (
        db.session.scalar(
            select(WatchlistEntry.id)
            .join(Movie, WatchlistEntry.movie_id == Movie.id)
            .where(
                WatchlistEntry.user_id == user_id,
                Movie.tmdb_id == tmdb_id,
            )
        )
        is not None
    )


@discover.get("/random")
def random_page():
    genres = []
    genres_error = False

    try:
        genres = get_random_service().get_genres()
    except (TMDBError, ValueError):
        current_app.logger.exception("Unable to load genres for /random.")
        genres_error = True

    return render_template(
        "discover/random.html",
        genres=genres,
        genres_error=genres_error,
        genre_emoji=GENRE_EMOJI,
    )


@discover.get("/random/pick")
@limiter.limit("30 per minute")
def pick_random_movie():
    genre = request.args.get("genre", "any").strip().lower()
    genre_id = None

    if genre not in ("", "any"):
        if not genre.isdigit() or len(genre) > 6:
            return jsonify({"error": "Invalid genre."}), 400

        genre_id = int(genre)

    excluded = _parse_id_list(request.args.get("exclude", ""))

    if current_user.is_authenticated:
        excluded |= set(db.session.scalars(
            select(NotInterestedMovie.tmdb_id).where(
                NotInterestedMovie.user_id == current_user.id
            )
        ))

    if current_user.is_authenticated and request.args.get("skip_mine") == "1":
        excluded |= _movies_user_already_knows(current_user.id)

    try:
        pick = get_random_service().pick(genre_id, excluded)

    except NoMovieFound:
        return jsonify({
            "error": (
                "We couldn't find a new movie for that genre. "
                "Try another genre or turn off the filters."
            )
        }), 404

    except (TMDBError, ValueError):
        current_app.logger.exception("Random movie request failed.")

        return jsonify({
            "error": "Movie roulette is temporarily unavailable."
        }), 502

    movie = pick.movie
    movie["in_watchlist"] = (
        current_user.is_authenticated
        and _is_in_watchlist(current_user.id, movie["tmdb_id"])
    )

    return jsonify({"movie": movie, "reel": pick.reel})
