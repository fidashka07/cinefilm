from datetime import date

from flask import Blueprint, current_app, jsonify, request
from flask_login import current_user, login_required
from sqlalchemy import select

from src.extensions import db
from src.models import Comment, CommentLike, Movie, MovieLike, Rating, WatchlistEntry
from src.repositories.movie_repository import MovieRepository
from src.services.notification_service import NotificationService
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
                for movie in result.get("results", [])
            ],
        })

    except TMDBError:
        current_app.logger.exception("TMDB movie search failed.")

        return jsonify({
            "error": "Movie search is temporarily unavailable."
        }), 502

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
                for movie in result["movies"]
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
                for movie in result.get("results", [])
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
                for movie in result.get("results", [])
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

        recommended_movies = [
            {
                "tmdb_id": item["id"],
                "title": item["title"],
                "poster_path": item.get("poster_path"),
                "vote_average": item.get("vote_average"),
                "release_date": item.get("release_date"),
            }
            for item in recommendations.get("results", [])[:12]
        ]

        user_rating = None

        if current_user.is_authenticated:
            rating = db.session.scalar(
                select(Rating).where(
                    Rating.user_id == current_user.id,
                    Rating.movie_id == movie.id,
                )
            )

            if rating:
                user_rating = rating.score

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
            "user_rating": user_rating,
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

def _get_or_create_movie(tmdb_id):
    """Return the local movie row, importing it from TMDB when necessary."""
    movie = db.session.scalar(select(Movie).where(Movie.tmdb_id == tmdb_id))
    if movie is not None:
        return movie

    service = get_movie_service()
    details = service.tmdb.get_movie_details(tmdb_id)
    genres = service.tmdb.get_movie_genres()
    genre_map = {
        genre["id"]: MovieRepository.get_or_create_genre(genre)
        for genre in genres
    }
    movie_data = dict(details)
    movie_data["genre_ids"] = [genre["id"] for genre in details.get("genres", [])]
    movie = MovieRepository.save_movie(movie_data, genre_map)
    db.session.flush()
    return movie


@movies.get("/<int:tmdb_id>/comments")
def get_movie_comments(tmdb_id):
    movie = db.session.scalar(select(Movie).where(Movie.tmdb_id == tmdb_id))
    if movie is None:
        return jsonify({"comments": [], "movie_like_count": 0, "movie_liked": False})

    comments = db.session.scalars(
        select(Comment)
        .where(Comment.movie_id == movie.id, Comment.parent_id.is_(None))
        .order_by(Comment.created_at.desc())
        .limit(100)
    ).all()

    def serialize(comment):
        liked = False
        if current_user.is_authenticated:
            liked = db.session.scalar(select(CommentLike.id).where(
                CommentLike.comment_id == comment.id,
                CommentLike.user_id == current_user.id,
            )) is not None
        return {
            "id": comment.id,
            "content": comment.content,
            "created_at": comment.created_at.isoformat(),
            "username": comment.user.username,
            "display_name": comment.user.display_name or comment.user.username,
            "avatar_url": comment.user.avatar_url,
            "like_count": len(comment.likes),
            "liked": liked,
            "replies": [serialize(reply) for reply in sorted(comment.replies, key=lambda item: item.created_at)],
        }

    movie_like_count = db.session.scalar(
        select(db.func.count(MovieLike.id)).where(MovieLike.movie_id == movie.id)
    ) or 0
    movie_liked = False
    if current_user.is_authenticated:
        movie_liked = db.session.scalar(select(MovieLike.id).where(
            MovieLike.movie_id == movie.id,
            MovieLike.user_id == current_user.id,
        )) is not None

    return jsonify({
        "comments": [serialize(comment) for comment in comments],
        "movie_like_count": movie_like_count,
        "movie_liked": movie_liked,
        "can_comment": current_user.is_authenticated,
    })


@movies.post("/<int:tmdb_id>/comments")
@login_required
def add_movie_comment(tmdb_id):
    data = request.get_json(silent=True) or {}
    content = (data.get("content") or "").strip()
    parent_id = data.get("parent_id")
    if not content or len(content) > 1000:
        return jsonify({"error": "Comments must contain between 1 and 1000 characters."}), 400

    try:
        movie = _get_or_create_movie(tmdb_id)
        parent = None
        if parent_id is not None:
            parent = db.session.get(Comment, parent_id)
            if parent is None or parent.movie_id != movie.id or parent.parent_id is not None:
                db.session.rollback()
                return jsonify({"error": "This reply target is not valid."}), 400

        comment = Comment(user_id=current_user.id, movie_id=movie.id, parent_id=parent.id if parent else None, content=content)
        db.session.add(comment)
        db.session.commit()
        return jsonify({
            "message": "Your comment is live!",
            "comment": {
                "id": comment.id, "content": comment.content,
                "created_at": comment.created_at.isoformat(),
                "username": current_user.username,
                "display_name": current_user.display_name or current_user.username,
                "avatar_url": current_user.avatar_url,
                "like_count": 0, "liked": False, "replies": [],
            },
        }), 201
    except TMDBError:
        db.session.rollback()
        return jsonify({"error": "Movie details are temporarily unavailable. Please try again."}), 502
    except Exception:
        db.session.rollback()
        current_app.logger.exception("Unable to add movie comment.")
        return jsonify({"error": "Unable to post your comment right now."}), 500


@movies.post("/comments/<int:comment_id>/like")
@login_required
def toggle_comment_like(comment_id):
    comment = db.session.get(Comment, comment_id)
    if comment is None:
        return jsonify({"error": "Comment not found."}), 404
    existing = db.session.scalar(select(CommentLike).where(
        CommentLike.comment_id == comment.id, CommentLike.user_id == current_user.id
    ))
    if existing:
        db.session.delete(existing)
        liked = False
    else:
        db.session.add(CommentLike(comment_id=comment.id, user_id=current_user.id))
        liked = True
    db.session.commit()
    count = db.session.scalar(select(db.func.count(CommentLike.id)).where(
        CommentLike.comment_id == comment.id
    )) or 0
    return jsonify({"liked": liked, "like_count": count})


@movies.post("/<int:tmdb_id>/like")
@login_required
def toggle_movie_like(tmdb_id):
    try:
        movie = _get_or_create_movie(tmdb_id)
        existing = db.session.scalar(select(MovieLike).where(
            MovieLike.movie_id == movie.id, MovieLike.user_id == current_user.id
        ))
        if existing:
            db.session.delete(existing)
            liked = False
        else:
            db.session.add(MovieLike(movie_id=movie.id, user_id=current_user.id))
            liked = True
        db.session.commit()
        count = db.session.scalar(select(db.func.count(MovieLike.id)).where(
            MovieLike.movie_id == movie.id
        )) or 0
        return jsonify({"liked": liked, "like_count": count})
    except TMDBError:
        db.session.rollback()
        return jsonify({"error": "Movie details are temporarily unavailable."}), 502
    except Exception:
        db.session.rollback()
        current_app.logger.exception("Unable to like movie.")
        return jsonify({"error": "Unable to update your like right now."}), 500
