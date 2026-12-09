from datetime import date, timedelta
from unittest import result

from flask import Blueprint, current_app, jsonify, request
from flask_login import current_user, login_required
from sqlalchemy import select

from src.extensions import db
from src.models import DiaryEntry, Movie, NotInterestedMovie, Rating, WatchlistEntry
from src.repositories.movie_repository import MovieRepository
from src.services.notification_service import NotificationService
from src.services.movie_links import build_movie_links
from src.services.movie_service import MovieService
from src.services.tmdb_client import TMDBClient, TMDBError


movies = Blueprint(
    "movies",
    __name__,
    url_prefix="/movies",
)


def get_movie_service():
    client = TMDBClient(
        token=current_app.config["TMDB_READ_ACCESS_TOKEN"],
        base_url=current_app.config["TMDB_BASE_URL"],
    )

    return MovieService(client)

def _not_interested_ids(user_id=None):
    """Return TMDB IDs hidden by this member (empty for guests)."""
    if user_id is None:
        return set()
    return set(db.session.scalars(
        select(NotInterestedMovie.tmdb_id).where(
            NotInterestedMovie.user_id == user_id
        )
    ).all())


def _filter_hidden_movies(items, user_id=None):
    hidden = _not_interested_ids(user_id)
    return [item for item in items if item.get("id", item.get("tmdb_id")) not in hidden]


@movies.post("/not-interested/<int:tmdb_id>")
@login_required
def mark_not_interested(tmdb_id):
    existing = db.session.scalar(
        select(NotInterestedMovie).where(
            NotInterestedMovie.user_id == current_user.id,
            NotInterestedMovie.tmdb_id == tmdb_id,
        )
    )
    if existing is None:
        db.session.add(NotInterestedMovie(
            user_id=current_user.id,
            tmdb_id=tmdb_id,
        ))
        db.session.commit()
    return jsonify({"message": "This movie will no longer be recommended."}), 201


@movies.get("/search")
def search_movies():
    query = request.args.get("q", "").strip()
    page = request.args.get("page", 1, type=int)

    if not query:
        return jsonify({"error": "Search query is required."}), 400

    if page < 1 or page > 500:
        return jsonify({"error": "Invalid page number."}), 400

    try:
        result = get_movie_service().search_movies(query, page)
        movie_results = _filter_hidden_movies(
            result.get("results", []),
            current_user.id if current_user.is_authenticated else None,
        )

        return jsonify({
            "page": result.get("page", page),
            "total_pages": result.get("total_pages", 1),
            "total_results": result.get("total_results", 0),
            "movies": [
                {
                    "tmdb_id": movie["id"],
                    "title": movie.get("title"),
                    "overview": movie.get("overview"),
                    "release_date": movie.get("release_date"),
                    "poster_path": movie.get("poster_path"),
                    "backdrop_path": movie.get("backdrop_path"),
                    "vote_average": movie.get("vote_average"),
                    "genres": movie.get("genre_ids", []),
                }
                for movie in movie_results
            ],
        })

    except TMDBError:
        current_app.logger.exception("TMDB movie search failed.")

        return jsonify({
            "error": "Movie search is temporarily unavailable."
        }), 502

def _links_for(title, year, tmdb_id=None, imdb_id=None):
    return build_movie_links(
        title,
        year=year,
        tmdb_id=tmdb_id,
        imdb_id=imdb_id,
        hdfilmcehennemi_url=current_app.config.get(
            "HDFILMCEHENNEMI_URL", ""
        ),
    )


@movies.get("/links")
def get_movie_links():
    """Outbound links for a title that has no TMDB movie page
    (for example the featured series on the home page)."""
    title = request.args.get("title", "").strip()[:200]
    year = request.args.get("year", "").strip()[:4]

    if not title:
        return jsonify({"error": "A title is required."}), 400

    return jsonify({
        "links": _links_for(title, year if year.isdigit() else None),
    })


@movies.get("/<category>")
def get_movies(category):
    allowed_categories = {
        "trending",
        "popular",
        "top-rated",
        "upcoming",
    }

    if category not in allowed_categories:
        return jsonify({"error": "Invalid movie category."}), 404

    try:
        page = request.args.get("page", 1, type=int)

        if page < 1:
            return jsonify({"error": "Invalid page number."}), 400

        result = get_movie_service().get_movies(category, page)
        hidden_ids = _not_interested_ids(
            current_user.id if current_user.is_authenticated else None
        )
        visible_movies = []

        for movie in result["movies"]:
            attached_movie = db.session.merge(movie)

            if attached_movie.tmdb_id not in hidden_ids:
                visible_movies.append(attached_movie)
                

        return jsonify({
            "page": result["page"],
            "total_pages": result["total_pages"],
            "total_results": result["total_results"],
            "movies": [
                {
                    "id": movie.id,
                    "tmdb_id": movie.tmdb_id,
                    "title": movie.title,
                    "overview": movie.overview,
                    "release_date": (
                        movie.release_date.isoformat()
                        if movie.release_date else None
                    ),
                    "poster_path": movie.poster_path,
                    "backdrop_path": movie.backdrop_path,
                    "vote_average": movie.vote_average,
                    "popularity": movie.popularity,
                    "genres": [genre.name for genre in movie.genres],
                }
                for movie in visible_movies
            ],
        })

    except TMDBError:
        current_app.logger.exception("TMDB request failed.")
        return jsonify({
            "error": "Movie service is temporarily unavailable."
        }), 502


@movies.get("/mood/<mood>")
def get_movies_by_mood(mood):
    allowed_moods = {
        "happy",
        "heartbroken",
        "romantic",
        "mind-blown",
        "melancholic",
        "motivated",
        "thrilled",
        "adventurous",
    }

    if mood not in allowed_moods:
        return jsonify({"error": "Invalid mood."}), 404

    page = request.args.get("page", 1, type=int)

    if page < 1:
        return jsonify({"error": "Invalid page number."}), 400

    try:
        result = get_movie_service().get_movies_by_mood(mood, page)
        visible_movies = _filter_hidden_movies(
            result.get("results", []),
            current_user.id if current_user.is_authenticated else None,
        )

        return jsonify({
            "page": result.get("page", page),
            "total_pages": result.get("total_pages", 1),
            "total_results": result.get("total_results", 0),
            "movies": [
                {
                    "tmdb_id": movie["id"],
                    "title": movie.get("title"),
                    "overview": movie.get("overview"),
                    "release_date": movie.get("release_date"),
                    "poster_path": movie.get("poster_path"),
                    "backdrop_path": movie.get("backdrop_path"),
                    "vote_average": movie.get("vote_average"),
                    "genres": movie.get("genre_ids", []),
                }
                for movie in visible_movies
            ],
        })

    except TMDBError:
        current_app.logger.exception(
            "TMDB mood recommendation request failed."
        )
        return jsonify({
            "error": "Mood recommendations are temporarily unavailable."
        }), 502


@movies.get("/for-you")
@login_required
def get_movies_for_user():
    page = request.args.get("page", 1, type=int)

    if page < 1:
        return jsonify({"error": "Invalid page number."}), 400

    try:
        result = get_movie_service().get_movies_for_user(
            current_user,
            page,
        )
        visible_movies = _filter_hidden_movies(
            result.get("results", []), current_user.id
        )

        return jsonify({
            "page": result.get("page", page),
            "total_pages": result.get("total_pages", 1),
            "total_results": result.get("total_results", 0),
            "movies": [
                {
                    "tmdb_id": movie["id"],
                    "title": movie.get("title"),
                    "overview": movie.get("overview"),
                    "release_date": movie.get("release_date"),
                    "poster_path": movie.get("poster_path"),
                    "backdrop_path": movie.get("backdrop_path"),
                    "vote_average": movie.get("vote_average"),
                    "genres": movie.get("genre_ids", []),
                    "reason": movie.get("reason"),
                }
                for movie in visible_movies
            ],
        })

    except TMDBError:
        current_app.logger.exception(
            "Personalized recommendations request failed."
        )
        return jsonify({
            "error": "Personalized recommendations are temporarily unavailable."
        }), 502


@movies.get("/details/<int:tmdb_id>")
def get_movie_details(tmdb_id):
    try:
        result = get_movie_service().get_movie_details(tmdb_id)

        movie = result["movie"]
        credits = result["credits"]
        videos = result["videos"]
        recommendations = result["recommendations"]

        directors = [
            person["name"]
            for person in credits.get("crew", [])
            if person.get("job") == "Director"
        ]

        cast = [
            {
                "name": person["name"],
                "character": person.get("character"),
                "profile_path": person.get("profile_path"),
            }
            for person in credits.get("cast", [])[:12]
        ]

        trailers = [
            {
                "name": video["name"],
                "key": video["key"],
                "site": video["site"],
            }
            for video in videos.get("results", [])
            if video.get("site") == "YouTube"
            and video.get("type") == "Trailer"
        ]

        hidden_ids = _not_interested_ids(
            current_user.id if current_user.is_authenticated else None
        )
        recommended_movies = [
            {
                "tmdb_id": item["id"],
                "title": item["title"],
                "poster_path": item.get("poster_path"),
                "vote_average": item.get("vote_average"),
                "release_date": item.get("release_date"),
            }
            for item in recommendations.get("results", [])
            if item.get("id") not in hidden_ids
        ][:12]

        user_rating = None
        diary_summary = None

        if current_user.is_authenticated:
            rating = db.session.scalar(
                select(Rating).where(
                    Rating.user_id == current_user.id,
                    Rating.movie_id == movie.id,
                )
            )

            if rating:
                user_rating = rating.score

            diary_summary = _diary_summary(current_user.id, movie.id)

        return jsonify({
            "movie": {
                "id": movie.id,
                "tmdb_id": movie.tmdb_id,
                "title": movie.title,
                "original_title": movie.original_title,
                "overview": movie.overview,
                "release_date": (
                    movie.release_date.isoformat()
                    if movie.release_date else None
                ),
                "runtime": movie.runtime,
                "poster_path": movie.poster_path,
                "backdrop_path": movie.backdrop_path,
                "original_language": movie.original_language,
                "vote_average": movie.vote_average,
                "vote_count": movie.vote_count,
                "genres": [genre.name for genre in movie.genres],
            },
            "directors": directors,
            "cast": cast,
            "trailers": trailers,
            "recommendations": recommended_movies,
            "links": _links_for(
                movie.title,
                movie.release_date.year if movie.release_date else None,
                tmdb_id=movie.tmdb_id,
                imdb_id=result.get("imdb_id"),
            ),
            "user_rating": user_rating,
            "diary": diary_summary,
            "can_rate": current_user.is_authenticated,
        })

    except TMDBError:
        current_app.logger.exception(
            "TMDB movie details request failed."
        )
        return jsonify({
            "error": "Movie details are temporarily unavailable."
        }), 502


@movies.post("/watchlist/<int:tmdb_id>")
@login_required
def add_to_watchlist(tmdb_id):
    service = get_movie_service()

    try:
        existing_movie = db.session.scalar(
            select(Movie).where(Movie.tmdb_id == tmdb_id)
        )

        if existing_movie is None:
            details = service.tmdb.get_movie_details(tmdb_id)
            genres = service.tmdb.get_movie_genres()

            genre_map = {
                genre["id"]: MovieRepository.get_or_create_genre(genre)
                for genre in genres
            }

            movie_data = dict(details)
            movie_data["genre_ids"] = [
                genre["id"] for genre in details.get("genres", [])
            ]

            movie = MovieRepository.save_movie(movie_data, genre_map)
            db.session.flush()
        else:
            movie = existing_movie

        existing_entry = db.session.scalar(
            select(WatchlistEntry).where(
                WatchlistEntry.user_id == current_user.id,
                WatchlistEntry.movie_id == movie.id,
            )
        )

        if existing_entry:
            db.session.rollback()
            return jsonify({
                "message": "Movie is already in your watchlist."
            }), 409

        entry = WatchlistEntry(
            user_id=current_user.id,
            movie_id=movie.id,
        )

        db.session.add(entry)

        if movie.release_date and movie.release_date > date.today():
            NotificationService.create(
                current_user.id,
                movie,
                "added_to_watchlist",
                f"{movie.title} was added to your upcoming watchlist.",
            )

        db.session.commit()

        return jsonify({
            "message": "Movie added to your watchlist."
        }), 201

    except TMDBError:
        db.session.rollback()
        current_app.logger.exception(
            "Unable to add movie to watchlist."
        )
        return jsonify({
            "error": "Movie service is temporarily unavailable."
        }), 502

    except Exception:
        db.session.rollback()
        current_app.logger.exception(
            "Watchlist operation failed."
        )
        return jsonify({
            "error": "Unable to update your watchlist."
        }), 500


@movies.delete("/watchlist/<int:tmdb_id>")
@login_required
def remove_from_watchlist(tmdb_id):
    movie = db.session.scalar(
        select(Movie).where(Movie.tmdb_id == tmdb_id)
    )

    if movie is None:
        return jsonify({"error": "Movie not found."}), 404

    entry = db.session.scalar(
        select(WatchlistEntry).where(
            WatchlistEntry.user_id == current_user.id,
            WatchlistEntry.movie_id == movie.id,
        )
    )

    if entry is None:
        return jsonify({
            "error": "Movie is not in your watchlist."
        }), 404

    db.session.delete(entry)
    db.session.commit()

    return jsonify({
        "message": "Movie removed from your watchlist."
    })


@movies.delete("/<int:tmdb_id>/rating")
@login_required
def remove_rating(tmdb_id):
    movie = db.session.scalar(
        select(Movie).where(Movie.tmdb_id == tmdb_id)
    )

    rating = None

    if movie is not None:
        rating = db.session.scalar(
            select(Rating).where(
                Rating.user_id == current_user.id,
                Rating.movie_id == movie.id,
            )
        )

    if rating is None:
        return jsonify({"error": "You have not rated this movie."}), 404

    db.session.delete(rating)
    db.session.commit()

    return jsonify({"message": "Rating removed."})


@movies.post("/<int:tmdb_id>/rating")
@login_required
def rate_movie(tmdb_id):
    data = request.get_json(silent=True) or {}
    score = data.get("score")

    if isinstance(score, bool) or not isinstance(score, (int, float)):
        return jsonify({
            "error": "A valid rating is required."
        }), 400

    score = float(score)

    if not 0.5 <= score <= 10.0 or not (score * 2).is_integer():
        return jsonify({
            "error": (
                "Rating must be between 0.5 and 10 "
                "in half-star increments."
            )
        }), 400

    movie = db.session.scalar(
        select(Movie).where(Movie.tmdb_id == tmdb_id)
    )

    if movie is None:
        return jsonify({
            "error": "Movie not found."
        }), 404

    rating = db.session.scalar(
        select(Rating).where(
            Rating.user_id == current_user.id,
            Rating.movie_id == movie.id,
        )
    )

    if rating:
        rating.score = score
    else:
        rating = Rating(
            user_id=current_user.id,
            movie_id=movie.id,
            score=score,
        )
        db.session.add(rating)

    try:
        db.session.commit()
    except Exception as error:
        db.session.rollback()
        current_app.logger.exception(
            "Failed to save movie rating."
        )
        return jsonify({
            "error": str(error)
        }), 500

    return jsonify({
        "message": "Rating saved successfully.",
        "score": rating.score,
    }), 200


# ----------------------------------------------------------------------
# Diary
# ----------------------------------------------------------------------

def _diary_summary(user_id, movie_id):
    """How often (and when last) the user has logged a film."""
    entries = db.session.scalars(
        select(DiaryEntry)
        .where(
            DiaryEntry.user_id == user_id,
            DiaryEntry.movie_id == movie_id,
        )
        .order_by(DiaryEntry.watched_on.desc())
    ).all()

    return {
        "count": len(entries),
        "last_watched_on": (
            entries[0].watched_on.isoformat() if entries else None
        ),
    }


@movies.post("/<int:tmdb_id>/diary")
@login_required
def add_diary_entry(tmdb_id):
    data = request.get_json(silent=True) or {}

    raw_date = data.get("watched_on")

    if raw_date in (None, ""):
        watched_on = date.today()
    else:
        try:
            watched_on = date.fromisoformat(str(raw_date))
        except ValueError:
            return jsonify({
                "error": "Please choose a valid date."
            }), 400

    # One day of tolerance covers members whose local date is ahead
    # of the server's.
    if watched_on > date.today() + timedelta(days=1):
        return jsonify({
            "error": "You can't log a film on a future date."
        }), 400

    if watched_on.year < 1888:
        return jsonify({
            "error": "Please choose a valid date."
        }), 400

    explicit_rewatch = data.get("is_rewatch")

    if explicit_rewatch is not None and not isinstance(
        explicit_rewatch, bool
    ):
        return jsonify({
            "error": "Invalid rewatch value."
        }), 400

    notes = data.get("notes")

    if notes is not None:
        notes = str(notes).strip()[:1000] or None

    movie = db.session.scalar(
        select(Movie).where(Movie.tmdb_id == tmdb_id)
    )

    if movie is None:
        return jsonify({"error": "Movie not found."}), 404

    existing = db.session.scalars(
        select(DiaryEntry).where(
            DiaryEntry.user_id == current_user.id,
            DiaryEntry.movie_id == movie.id,
        )
    ).all()

    if any(entry.watched_on == watched_on for entry in existing):
        return jsonify({
            "error": "This film is already in your diary for that date."
        }), 409

    # Unless told otherwise, a film seen before is a rewatch.
    if explicit_rewatch is None:
        is_rewatch = any(
            entry.watched_on <= watched_on for entry in existing
        )
    else:
        is_rewatch = explicit_rewatch

    entry = DiaryEntry(
        user_id=current_user.id,
        movie_id=movie.id,
        watched_on=watched_on,
        is_rewatch=is_rewatch,
        notes=notes,
    )

    db.session.add(entry)

    try:
        db.session.commit()
    except Exception:
        db.session.rollback()
        current_app.logger.exception("Failed to save diary entry.")
        return jsonify({
            "error": "Unable to save your diary entry."
        }), 500

    return jsonify({
        "message": "Added to your diary.",
        "entry": {
            "id": entry.id,
            "watched_on": entry.watched_on.isoformat(),
            "is_rewatch": entry.is_rewatch,
        },
        "diary": _diary_summary(current_user.id, movie.id),
    }), 201


@movies.delete("/diary/<int:entry_id>")
@login_required
def delete_diary_entry(entry_id):
    entry = db.session.scalar(
        select(DiaryEntry).where(
            DiaryEntry.id == entry_id,
            DiaryEntry.user_id == current_user.id,
        )
    )

    if entry is None:
        return jsonify({"error": "Diary entry not found."}), 404

    db.session.delete(entry)
    db.session.commit()

    return jsonify({"message": "Diary entry removed."})
