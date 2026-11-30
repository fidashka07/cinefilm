"""Database-backed taste comparisons between two CINEFILM members."""

from sqlalchemy.orm import joinedload, selectinload

from src.models import DiaryEntry, Movie, Rating

POSITIVE_RATING_THRESHOLD = 7.0
GENRE_WEIGHT = 0.50
LIKED_MOVIE_WEIGHT = 0.35
RATING_WEIGHT = 0.15
TMDB_IMAGE_BASE = "https://image.tmdb.org/t/p/w500"


def _normalise_genre(value):
    return str(value).strip().casefold()


def _top_movie_key(item):
    """Use titles as a common key so legacy strings match newer TMDB objects."""
    title = item.get("title") if isinstance(item, dict) else item
    return ("title", str(title).strip().casefold()) if title else None


def _top_movie_display(item):
    if isinstance(item, dict):
        return {
            "title": str(item.get("title") or "Untitled movie"),
            "poster_url": (
                TMDB_IMAGE_BASE + item["poster_path"]
                if item.get("poster_path")
                else None
            ),
            "tmdb_id": item.get("tmdb_id"),
        }
    return {"title": str(item), "poster_url": None, "tmdb_id": None}


def _movie_payload(movie):
    return {
        "id": movie.id,
        "title": movie.title,
        "year": movie.release_date.year if movie.release_date else None,
        "poster_url": TMDB_IMAGE_BASE + movie.poster_path
        if movie.poster_path
        else None,
    }


class TasteMatchService:
    """Build a complete comparison without adding or changing database records."""

    @classmethod
    def compare(cls, first_user, second_user):
        first_ratings = cls._ratings_for(first_user.id)
        second_ratings = cls._ratings_for(second_user.id)
        first_by_movie = {rating.movie_id: rating for rating in first_ratings}
        second_by_movie = {rating.movie_id: rating for rating in second_ratings}

        first_liked = {
            movie_id: rating
            for movie_id, rating in first_by_movie.items()
            if rating.score >= POSITIVE_RATING_THRESHOLD
        }
        second_liked = {
            movie_id: rating
            for movie_id, rating in second_by_movie.items()
            if rating.score >= POSITIVE_RATING_THRESHOLD
        }

        shared_liked_ids = first_liked.keys() & second_liked.keys()
        first_only_liked_ids = first_liked.keys() - second_liked.keys()
        second_only_liked_ids = second_liked.keys() - first_liked.keys()

        all_shared_ids = first_by_movie.keys() & second_by_movie.keys()
        movies_by_id = {
            rating.movie_id: rating.movie
            for rating in first_ratings + second_ratings
            if rating.movie is not None
        }

        shared_liked = [
            {
                **_movie_payload(movies_by_id[movie_id]),
                "first_rating": first_liked[movie_id].score,
                "second_rating": second_liked[movie_id].score,
                "rating_difference": abs(
                    first_liked[movie_id].score - second_liked[movie_id].score
                ),
            }
            for movie_id in sorted(
                shared_liked_ids, key=lambda mid: movies_by_id[mid].title.casefold()
            )
            if movie_id in movies_by_id
        ]

        first_only_liked = cls._liked_payload(
            first_only_liked_ids, first_liked, movies_by_id
        )
        second_only_liked = cls._liked_payload(
            second_only_liked_ids, second_liked, movies_by_id
        )

        first_diary = cls._diary_movie_ids(first_user.id)
        second_diary = cls._diary_movie_ids(second_user.id)
        shared_watched_ids = first_diary & second_diary
        first_only_watched_ids = first_diary - second_diary
        second_only_watched_ids = second_diary - first_diary
        diary_movie_ids = first_diary | second_diary
        diary_movies = (
            {
                movie.id: movie
                for movie in Movie.query.options(selectinload(Movie.genres))
                .filter(Movie.id.in_(diary_movie_ids))
                .all()
            }
            if diary_movie_ids
            else {}
        )

        shared_watched = cls._movie_list(shared_watched_ids, diary_movies)
        first_only_watched = cls._movie_list(first_only_watched_ids, diary_movies)
        second_only_watched = cls._movie_list(second_only_watched_ids, diary_movies)

        first_genres, first_genre_source = cls._genres_for(
            first_user, first_liked.values()
        )
        second_genres, second_genre_source = cls._genres_for(
            second_user, second_liked.values()
        )
        shared_genres = sorted(first_genres & second_genres)
        first_only_genres = sorted(first_genres - second_genres)
        second_only_genres = sorted(second_genres - first_genres)
        genre_union = first_genres | second_genres
        genre_similarity = (
            len(first_genres & second_genres) / len(genre_union) * 100
            if genre_union
            else None
        )
        genre_labels = cls._genre_labels(
            first_user, second_user, first_liked, second_liked
        )

        shared_ratings = [
            (first_by_movie[mid].score, second_by_movie[mid].score, mid)
            for mid in all_shared_ids
        ]
        first_average = cls._average(r.score for r in first_ratings)
        second_average = cls._average(r.score for r in second_ratings)
        average_difference = cls._average(abs(a - b) for a, b, _ in shared_ratings)
        rating_similarity = (
            max(0.0, 1.0 - average_difference / 10.0) * 100
            if average_difference is not None
            else None
        )
        similar_opinions = []
        different_opinions = []
        for first_score, second_score, movie_id in shared_ratings:
            movie = movies_by_id.get(movie_id)
            if not movie:
                continue
            item = {
                **_movie_payload(movie),
                "first_rating": first_score,
                "second_rating": second_score,
                "rating_difference": abs(first_score - second_score),
            }
            (
                similar_opinions
                if item["rating_difference"] <= 1.0
                else different_opinions
            ).append(item)
        similar_opinions.sort(
            key=lambda item: (item["rating_difference"], item["title"].casefold())
        )
        different_opinions.sort(
            key=lambda item: (-item["rating_difference"], item["title"].casefold())
        )

        first_top, second_top = (
            cls._top_movies(first_user.top_movies),
            cls._top_movies(second_user.top_movies),
        )
        shared_top_keys = first_top.keys() & second_top.keys()
        shared_top = [
            {
                "title": first_top[key]["title"],
                "first": first_top[key],
                "second": second_top[key],
            }
            for key in shared_top_keys
        ]
        shared_top.sort(key=lambda item: item["title"].casefold())

        # Each metric contributes only when it can be computed from both users' data.
        components = []
        liked_similarity = None
        if genre_similarity is not None:
            components.append((GENRE_WEIGHT, genre_similarity))
        if first_liked and second_liked:
            liked_union = first_liked.keys() | second_liked.keys()
            liked_similarity = (
                len(shared_liked_ids) / len(liked_union) * 100 if liked_union else None
            )
            if liked_similarity is not None:
                components.append((LIKED_MOVIE_WEIGHT, liked_similarity))
        if rating_similarity is not None:
            components.append((RATING_WEIGHT, rating_similarity))

        available_weight = sum(weight for weight, _ in components)
        score = (
            round(
                sum(weight * value for weight, value in components) / available_weight
            )
            if available_weight
            else None
        )
        # Profile-only genre selections are not enough to publish a percentage:
        # each member needs at least two distinct movies in ratings or diary history.
        first_movie_activity = len(first_by_movie.keys() | first_diary)
        second_movie_activity = len(second_by_movie.keys() | second_diary)
        sufficiently_active = (
            first_movie_activity >= 2
            and second_movie_activity >= 2
            and score is not None
        )
        if not sufficiently_active:
            score = None

        return {
            "first_user": first_user,
            "second_user": second_user,
            "match_score": score,
            "score_available": sufficiently_active,
            "score_components": {
                "genre_similarity": round(genre_similarity)
                if genre_similarity is not None
                else None,
                "liked_movie_similarity": round(liked_similarity)
                if first_liked and second_liked
                else None,
                "rating_similarity": round(rating_similarity)
                if rating_similarity is not None
                else None,
                "weights": {"genres": 50, "liked_movies": 35, "ratings": 15},
            },
            "description": cls._description(score, shared_genres, shared_liked),
            "shared_liked": shared_liked,
            "shared_liked_count": len(shared_liked),
            "first_only_liked": first_only_liked,
            "second_only_liked": second_only_liked,
            "shared_watched": shared_watched,
            "shared_watched_count": len(shared_watched),
            "first_only_watched": first_only_watched,
            "second_only_watched": second_only_watched,
            "shared_genres": [genre_labels.get(g, g.title()) for g in shared_genres],
            "first_only_genres": [
                genre_labels.get(g, g.title()) for g in first_only_genres
            ],
            "second_only_genres": [
                genre_labels.get(g, g.title()) for g in second_only_genres
            ],
            "genre_similarity": round(genre_similarity)
            if genre_similarity is not None
            else None,
            "genre_sources": (first_genre_source, second_genre_source),
            "first_average_rating": first_average,
            "second_average_rating": second_average,
            "average_rating_difference": round(average_difference, 2)
            if average_difference is not None
            else None,
            "similar_opinions": similar_opinions,
            "different_opinions": different_opinions,
            "shared_top_movies": shared_top,
            "first_top_movies": list(first_top.values()),
            "second_top_movies": list(second_top.values()),
        }

    @staticmethod
    def _ratings_for(user_id):
        return (
            Rating.query.options(joinedload(Rating.movie).selectinload(Movie.genres))
            .filter_by(user_id=user_id)
            .all()
        )

    @staticmethod
    def _diary_movie_ids(user_id):
        # A set deliberately collapses rewatch/duplicate diary rows per movie.
        return {
            movie_id
            for (movie_id,) in DiaryEntry.query.with_entities(DiaryEntry.movie_id)
            .filter_by(user_id=user_id)
            .distinct()
            .all()
        }

    @staticmethod
    def _liked_payload(movie_ids, ratings, movies_by_id):
        result = []
        for movie_id in sorted(
            movie_ids,
            key=lambda mid: (
                movies_by_id[mid].title.casefold() if mid in movies_by_id else ""
            ),
        ):
            movie = movies_by_id.get(movie_id)
            if movie:
                result.append(
                    {**_movie_payload(movie), "rating": ratings[movie_id].score}
                )
        return result

    @staticmethod
    def _movie_list(movie_ids, movies):
        return [
            _movie_payload(movies[mid])
            for mid in sorted(movie_ids, key=lambda mid: movies[mid].title.casefold())
            if mid in movies
        ]

    @staticmethod
    def _genres_for(user, positive_ratings):
        positive_ratings = list(positive_ratings)
        activity_genres = {
            _normalise_genre(genre.name)
            for rating in positive_ratings
            if rating.movie
            for genre in rating.movie.genres
        }
        manual_genres = {
            _normalise_genre(genre)
            for genre in (user.favorite_genres or [])
            if str(genre).strip()
        }
        if len(positive_ratings) >= 2 and activity_genres:
            return activity_genres, "rated_movies"
        if manual_genres:
            return manual_genres, "profile"
        return set(), "insufficient_activity"

    @staticmethod
    def _genre_labels(first_user, second_user, first_liked, second_liked):
        labels = {}
        for user in (first_user, second_user):
            for genre in user.favorite_genres or []:
                if str(genre).strip():
                    labels.setdefault(_normalise_genre(genre), str(genre).strip())
        for rating in list(first_liked.values()) + list(second_liked.values()):
            if rating.movie:
                for genre in rating.movie.genres:
                    labels.setdefault(_normalise_genre(genre.name), genre.name)
        return labels

    @staticmethod
    def _top_movies(items):
        result = {}
        for item in (items or [])[:5]:
            key = _top_movie_key(item)
            if key and key not in result:
                result[key] = _top_movie_display(item)
        return result

    @staticmethod
    def _average(values):
        values = list(values)
        return round(sum(values) / len(values), 2) if values else None

    @staticmethod
    def _description(score, shared_genres, shared_liked):
        if score is None:
            return "Rate a few films or add favorite genres to discover your cinematic chemistry."
        if shared_genres:
            genre_phrase = ", ".join(
                genre.title() for genre in sorted(shared_genres)[:3]
            )
            if score >= 80:
                return f"Your movie tastes are remarkably aligned, especially around {genre_phrase}."
            if score >= 60:
                return f"You share a taste for {genre_phrase}, with plenty of films to discover together."
            return f"You have different cinematic instincts, but {genre_phrase} gives you common ground."
        if shared_liked:
            return "You have some favorite films in common, even if your genre preferences differ."
        return "Your cinematic tastes take different paths — a great chance to recommend something new."
