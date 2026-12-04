from datetime import datetime, timedelta, timezone

from src.extensions import db
from src.models import (
    DiaryEntry,
    Movie,
    Rating,
    Review,
    User,
    WatchlistEntry,
)
from src.services.movie_updater import MovieUpdater
from src.services.tmdb_client import TMDBError


class FakeTMDB:
    def __init__(self):
        self.category_calls = []
        self.detail_calls = []
        self.fail_details = False

    def get_movie_genres(self):
        return []

    def get_movies(self, category, page=1):
        self.category_calls.append(category)

        return {
            "results": [
                {
                    "id": 1000 + len(self.category_calls),
                    "title": f"Movie {category}",
                    "vote_average": 8.0,
                    "vote_count": 100,
                    "genre_ids": [],
                }
            ]
        }

    def get(self, endpoint):
        self.detail_calls.append(endpoint)

        if self.fail_details:
            raise TMDBError("TMDB unavailable")

        return {
            "id": 500,
            "title": "Updated Movie",
            "overview": "Updated overview",
            "vote_average": 9.0,
            "vote_count": 500,
            "runtime": 120,
            "genres": [],
        }


def create_old_movie():
    movie = Movie(
        tmdb_id=500,
        title="Old Movie",
        vote_average=7.0,
        vote_count=100,
        updated_at=datetime.now(timezone.utc) - timedelta(days=2),
    )

    db.session.add(movie)
    db.session.commit()

    return movie


def create_user():
    user = User(
        username="testuser",
        email="test@example.com",
        password_hash="test-hash",
    )

    db.session.add(user)
    db.session.commit()

    return user


def test_update_all_refreshes_four_categories(app):
    tmdb = FakeTMDB()
    updater = MovieUpdater(tmdb)

    result = updater.update_all()

    assert tmdb.category_calls == [
        "trending",
        "popular",
        "top-rated",
        "upcoming",
    ]

    assert result["catalog_movies_updated"] == 4
    assert result["interacted_movies_updated"] == 0
    assert result["interacted_movies_failed"] == 0

    assert db.session.query(Movie).count() == 4
    assert result["completed_at"]


def test_update_all_refreshes_interacted_movie_details(app):
    movie = create_old_movie()
    user = create_user()
    db.session.add(
        Rating(user_id=user.id, movie_id=movie.id, score=8.0)
    )
    db.session.commit()

    tmdb = FakeTMDB()
    updater = MovieUpdater(tmdb)

    result = updater.update_all()

    db.session.refresh(movie)

    assert tmdb.detail_calls == ["movie/500"]
    assert movie.title == "Updated Movie"
    assert movie.vote_average == 9.0
    assert movie.vote_count == 500
    assert movie.runtime == 120

    assert result["interacted_movies_updated"] == 1


def test_update_all_preserves_user_data(app):
    movie = create_old_movie()
    user = create_user()

    db.session.add_all([
        Rating(user_id=user.id, movie_id=movie.id, score=9.0),
        Review(
            user_id=user.id,
            movie_id=movie.id,
            content="My favorite movie.",
        ),
        WatchlistEntry(user_id=user.id, movie_id=movie.id),
        DiaryEntry(user_id=user.id, movie_id=movie.id),
    ])
    db.session.commit()

    tmdb = FakeTMDB()
    updater = MovieUpdater(tmdb)

    updater.update_all()

    db.session.expire_all()

    updated_movie = db.session.get(Movie, movie.id)

    assert updated_movie.title == "Updated Movie"
    assert len(updated_movie.ratings) == 1
    assert len(updated_movie.reviews) == 1
    assert len(updated_movie.watchlist_entries) == 1
    assert len(updated_movie.diary_entries) == 1

    assert updated_movie.ratings[0].score == 9.0
    assert updated_movie.reviews[0].content == "My favorite movie."


def test_update_all_handles_tmdb_detail_failure(app):
    movie = create_old_movie()
    user = create_user()

    db.session.add(
        Rating(user_id=user.id, movie_id=movie.id, score=8.0)
    )
    db.session.commit()

    tmdb = FakeTMDB()
    tmdb.fail_details = True

    updater = MovieUpdater(tmdb)

    result = updater.update_all()

    db.session.refresh(movie)

    assert movie.title == "Old Movie"
    assert result["interacted_movies_failed"] == 1
    assert result["interacted_movies_updated"] == 0