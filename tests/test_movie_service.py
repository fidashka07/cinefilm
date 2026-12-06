from unittest.mock import Mock

import pytest

from src.extensions import db
from src.models import (
    DiaryEntry,
    Genre,
    Movie,
    Rating,
    User,
    WatchlistEntry,
)
from src.services.movie_service import MovieService


class FakeTMDBClient:
    def get_movies(self, category, page):
        return {
            "page": page,
            "total_pages": 5,
            "total_results": 2,
            "results": [
                {
                    "id": 550,
                    "title": "Fight Club",
                    "release_date": "1999-10-15",
                    "genre_ids": [18],
                    "popularity": 100,
                },
                {
                    "id": 551,
                    "title": "Another Movie",
                    "release_date": "2000-01-01",
                    "genre_ids": [18],
                    "popularity": 80,
                },
            ],
        }

    def get_movie_genres(self):
        return [
            {"id": 18, "name": "Drama"},
        ]


def test_get_movies_returns_movies_and_pagination(app):
    with app.app_context():
        service = MovieService(FakeTMDBClient())

        result = service.get_movies("popular", page=2)

        assert len(result["movies"]) == 2
        assert result["page"] == 2
        assert result["total_pages"] == 5
        assert result["total_results"] == 2

        assert result["movies"][0].title == "Fight Club"
        assert result["movies"][1].title == "Another Movie"


def test_get_movies_saves_movies_to_database(app):
    with app.app_context():
        service = MovieService(FakeTMDBClient())

        service.get_movies("popular")

        saved_movies = db.session.execute(
            db.select(Movie)
        ).scalars().all()

        assert len(saved_movies) == 2
        assert Movie.query.filter_by(tmdb_id=550).first() is not None


def test_get_movies_creates_genres(app):
    with app.app_context():
        service = MovieService(FakeTMDBClient())

        service.get_movies("popular")

        genre = Genre.query.filter_by(tmdb_id=18).first()

        assert genre is not None
        assert genre.name == "Drama"


def test_get_movies_rejects_invalid_page(app):
    with app.app_context():
        client = Mock()
        service = MovieService(client)

        with pytest.raises(
            ValueError,
            match="Page must be greater than zero.",
        ):
            service.get_movies("popular", page=0)

        client.get_movies.assert_not_called()


def test_get_movies_rolls_back_when_genre_retrieval_fails(
    app,
    monkeypatch,
):
    with app.app_context():
        client = Mock()
        client.get_movies.return_value = {"results": []}
        client.get_movie_genres.side_effect = RuntimeError(
            "TMDB unavailable"
        )

        rollback = Mock()
        monkeypatch.setattr(
            "src.services.movie_service.MovieRepository.rollback",
            rollback,
        )

        service = MovieService(client)

        with pytest.raises(RuntimeError, match="TMDB unavailable"):
            service.get_movies("popular")

        rollback.assert_called_once()


def test_get_movies_rolls_back_when_saving_fails(
    app,
    monkeypatch,
):
    with app.app_context():
        client = FakeTMDBClient()

        rollback = Mock()
        monkeypatch.setattr(
            "src.services.movie_service.MovieRepository.rollback",
            rollback,
        )

        monkeypatch.setattr(
            "src.services.movie_service.MovieRepository.save_movie",
            Mock(side_effect=RuntimeError("Database error")),
        )

        service = MovieService(client)

        with pytest.raises(RuntimeError, match="Database error"):
            service.get_movies("popular")

        rollback.assert_called_once()


def test_get_movies_handles_empty_results(app):
    with app.app_context():
        client = Mock()
        client.get_movies.return_value = {
            "page": 1,
            "total_pages": 1,
            "total_results": 0,
            "results": [],
        }
        client.get_movie_genres.return_value = []

        service = MovieService(client)

        result = service.get_movies("popular")

        assert result["movies"] == []
        assert result["total_results"] == 0
class FakeRecommendationTMDB:
    def __init__(self):
        self.params = None

    def get_movie_genres(self):
        return [
            {"id": 18, "name": "Drama"},
            {"id": 35, "name": "Comedy"},
            {"id": 28, "name": "Action"},
        ]

    def discover_movies(self, params):
        self.params = params

        return {
            "page": params["page"],
            "total_pages": 3,
            "total_results": 4,
            "results": [
                {"id": 100, "title": "Already Rated"},
                {"id": 200, "title": "Already Watchlisted"},
                {"id": 300, "title": "Recommended One"},
                {"id": 400, "title": "Recommended Two"},
            ],
        }
        
    def search_movies(self, query):
        return {
            "results": [
                {"id": 999, "title": query}
            ]
        }

    def get_movie_recommendations(self, tmdb_id, page=1):
        return {
            "page": page,
            "results": [
                {"id": 500, "title": "Top Movie Recommendation"},
                {"id": 300, "title": "Recommended One"},
            ],
        }


def create_recommendation_user():
    user = User(
        username="recommendation_user",
        email="recommendations@example.com",
        password_hash="test-password",
        favorite_genres=["Comedy"],
    )

    rated_movie = Movie(
        tmdb_id=100,
        title="Already Rated",
        original_title="Already Rated",
    )

    rated_movie.genres.append(
        Genre(tmdb_id=18, name="Drama")
    )

    watchlist_movie = Movie(
        tmdb_id=200,
        title="Already Watchlisted",
        original_title="Already Watchlisted",
    )

    db.session.add_all([
        user,
        rated_movie,
        watchlist_movie,
    ])
    db.session.flush()

    db.session.add_all([
        Rating(
            user_id=user.id,
            movie_id=rated_movie.id,
            score=9.0,
        ),
        WatchlistEntry(
            user_id=user.id,
            movie_id=watchlist_movie.id,
        ),
    ])

    db.session.commit()

    return user


def test_get_movies_for_user_uses_favorite_and_highly_rated_genres(app):
    with app.app_context():
        user = create_recommendation_user()
        client = FakeRecommendationTMDB()
        service = MovieService(client)

        result = service.get_movies_for_user(user)

        assert client.params["with_genres"] == "35|18"
        assert client.params["sort_by"] == "popularity.desc"
        assert client.params["include_adult"] is False
        assert client.params["vote_count.gte"] == 50

        assert result["page"] == 1
        assert result["total_pages"] == 3


def test_get_movies_for_user_excludes_rated_and_watchlisted_movies(app):
    with app.app_context():
        user = create_recommendation_user()
        service = MovieService(FakeRecommendationTMDB())

        result = service.get_movies_for_user(user)

        recommended_ids = [
            movie["id"]
            for movie in result["results"]
        ]

        # 100 was rated and 200 is on the watchlist: never suggested.
        assert 100 not in recommended_ids
        assert 200 not in recommended_ids
        assert {300, 400}.issubset(recommended_ids)
        assert len(recommended_ids) == len(set(recommended_ids))


def test_get_movies_for_user_uses_popular_fallback_without_preferences(app):
    with app.app_context():
        user = User(
            username="new_user",
            email="newuser@example.com",
            password_hash="test-password",
        )

        db.session.add(user)
        db.session.commit()

        client = FakeRecommendationTMDB()
        service = MovieService(client)

        service.get_movies_for_user(user)

        assert "with_genres" not in client.params
        assert client.params["sort_by"] == "popularity.desc"


def test_get_movies_for_user_supports_pagination(app):
    with app.app_context():
        user = User(
            username="pagination_user",
            email="pagination@example.com",
            password_hash="test-password",
        )

        db.session.add(user)
        db.session.commit()

        client = FakeRecommendationTMDB()
        service = MovieService(client)

        result = service.get_movies_for_user(user, page=2)

        assert client.params["page"] == 2
        assert result["page"] == 2


def test_get_movies_for_user_rejects_invalid_page(app):
    with app.app_context():
        client = FakeRecommendationTMDB()
        service = MovieService(client)

        user = User(
            username="invalid_page_user",
            email="invalidpage@example.com",
            password_hash="test-password",
        )

        with pytest.raises(
            ValueError,
            match="Page must be greater than zero.",
        ):
            service.get_movies_for_user(user, page=0)

        assert client.params is None
def test_get_movie_details_saves_movie_and_returns_details(app):
    with app.app_context():
        client = Mock()
        client.get_movie_details.return_value = {
            "id": 550,
            "title": "Fight Club",
            "original_title": "Fight Club",
            "overview": "An ordinary man...",
            "release_date": "1999-10-15",
            "runtime": 139,
            "genres": [{"id": 18, "name": "Drama"}],
            "credits": {"cast": [], "crew": []},
            "videos": {"results": []},
            "recommendations": {"results": []},
        }

        service = MovieService(client)
        result = service.get_movie_details(550)

        assert result["movie"].title == "Fight Club"
        assert result["movie"].tmdb_id == 550
        assert result["movie"].runtime == 139
        assert [genre.name for genre in result["movie"].genres] == [
            "Drama"
        ]
        assert result["credits"] == {"cast": [], "crew": []}

        assert Movie.query.filter_by(tmdb_id=550).first() is not None


def test_get_movie_details_updates_existing_movie(app):
    with app.app_context():
        client = Mock()
        client.get_movie_details.return_value = {
            "id": 550,
            "title": "Fight Club Updated",
            "genres": [],
            "credits": {},
            "videos": {},
            "recommendations": {},
        }

        service = MovieService(client)
        service.get_movie_details(550)

        client.get_movie_details.return_value["overview"] = "Updated overview"

        result = service.get_movie_details(550)

        assert result["movie"].title == "Fight Club Updated"
        assert result["movie"].overview == "Updated overview"

        assert Movie.query.filter_by(tmdb_id=550).count() == 1

def test_get_movies_for_user_includes_top_movie_recommendations(app):
    with app.app_context():
        user = create_recommendation_user()
        user.top_movies = ["Inception"]
        db.session.commit()

        client = FakeRecommendationTMDB()
        service = MovieService(client)

        result = service.get_movies_for_user(user)

        recommended_ids = [
            movie["id"]
            for movie in result["results"]
        ]

        # Top 5 suggestions still appear, without duplicates.
        assert {500, 300, 400}.issubset(recommended_ids)
        assert len(recommended_ids) == len(set(recommended_ids))
        
def test_get_movies_for_user_does_not_infer_genres_from_top_movies(app):
    with app.app_context():
        user = create_recommendation_user()
        user.top_movies = ["Attack on Titan"]
        db.session.commit()

        client = FakeRecommendationTMDB()
        service = MovieService(client)

        service.get_movies_for_user(user)

        # Top 5 movies must not automatically become genre preferences.
        assert client.params["with_genres"] == "35|18"
        assert "16" not in client.params["with_genres"].split("|")


# ----------------------------------------------------------------------
# "Made for your taste": ratings drive the feed, Top 5 only adds variety
# ----------------------------------------------------------------------

class ConfigurableTMDB:
    """Fake TMDB with per-film recommendations."""

    def __init__(self, recommendations=None, discover=None):
        self.recommendations = recommendations or {}
        self.discover = discover or []
        self.params = None

    def get_movie_genres(self):
        return [
            {"id": 18, "name": "Drama"},
            {"id": 35, "name": "Comedy"},
            {"id": 16, "name": "Animation"},
        ]

    def discover_movies(self, params):
        self.params = params

        return {
            "page": params["page"],
            "total_pages": 3,
            "total_results": len(self.discover),
            "results": list(self.discover),
        }

    def search_movies(self, query, page=1):
        return {"results": []}

    def get_movie_recommendations(self, tmdb_id, page=1):
        return {
            "page": page,
            "results": list(self.recommendations.get(tmdb_id, [])),
        }


def films(start, count):
    return [{"id": number, "title": f"Film {number}"}
            for number in range(start, start + count)]


def make_user(name, **extra):
    user = User(
        username=name,
        email=f"{name}@example.com",
        password_hash="test-password",
        **extra,
    )
    db.session.add(user)
    db.session.flush()
    return user


def rate(user, tmdb_id, score, genre=None):
    movie = Movie(tmdb_id=tmdb_id, title=f"Rated {tmdb_id}")

    if genre:
        movie.genres.append(genre)

    db.session.add(movie)
    db.session.flush()
    db.session.add(
        Rating(user_id=user.id, movie_id=movie.id, score=score)
    )
    db.session.flush()
    return movie


def test_highly_rated_films_seed_recommendations(app):
    with app.app_context():
        user = make_user("seeded")
        rate(user, 1, 9.5)
        db.session.commit()

        tmdb = ConfigurableTMDB(recommendations={1: films(1000, 3)})
        result = MovieService(tmdb).get_movies_for_user(user)

        ids = [movie["id"] for movie in result["results"]]

        assert {1000, 1001, 1002}.issubset(ids)


def test_low_rated_films_do_not_seed_recommendations(app):
    with app.app_context():
        user = make_user("grumpy")
        rate(user, 2, 3.0)
        db.session.commit()

        tmdb = ConfigurableTMDB(recommendations={2: films(2000, 5)})
        result = MovieService(tmdb).get_movies_for_user(user)

        assert result["results"] == []


def test_top_five_cannot_dominate_the_feed(app):
    with app.app_context():
        user = make_user(
            "anime_fan",
            top_movies=[
                {"tmdb_id": 10 + n, "title": f"Anime {n}"}
                for n in range(5)
            ],
        )

        # Every Top 5 film has many (anime) recommendations...
        recommendations = {
            10 + n: films(5000 + n * 100, 20) for n in range(5)
        }

        # ...but the member also rated other films highly.
        for tmdb_id, score in ((31, 9.0), (32, 8.5), (33, 8.0)):
            rate(user, tmdb_id, score)
            recommendations[tmdb_id] = films(tmdb_id * 100, 6)

        db.session.commit()

        tmdb = ConfigurableTMDB(
            recommendations=recommendations,
            discover=films(9000, 20),
        )
        result = MovieService(tmdb).get_movies_for_user(user)
        ids = [movie["id"] for movie in result["results"]]

        from_top_five = [i for i in ids if 5000 <= i < 5600]
        from_ratings = [i for i in ids if 3100 <= i < 3400]

        assert len(ids) == 20
        assert len(from_top_five) <= 4
        assert len(from_ratings) >= 8


def test_one_seed_cannot_fill_the_feed(app):
    with app.app_context():
        user = make_user("single_seed")
        rate(user, 40, 10.0)
        db.session.commit()

        tmdb = ConfigurableTMDB(
            recommendations={40: films(4000, 20)},
            discover=films(9000, 20),
        )
        result = MovieService(tmdb).get_movies_for_user(user)
        ids = [movie["id"] for movie in result["results"]]

        assert len([i for i in ids if 4000 <= i < 4020]) <= 4


def test_feed_never_repeats_seen_films(app):
    with app.app_context():
        user = make_user(
            "seen_it",
            top_movies=[{"tmdb_id": 50, "title": "Top One"}],
        )
        rate(user, 51, 9.0)

        diary_movie = Movie(tmdb_id=52, title="Logged")
        db.session.add(diary_movie)
        db.session.flush()
        db.session.add(
            DiaryEntry(user_id=user.id, movie_id=diary_movie.id)
        )
        db.session.commit()

        tmdb = ConfigurableTMDB(
            recommendations={
                50: [{"id": 51}, {"id": 52}, {"id": 50}, {"id": 600}],
                51: [{"id": 51}, {"id": 52}, {"id": 50}, {"id": 601}],
            },
            discover=[{"id": 52}, {"id": 602}],
        )
        result = MovieService(tmdb).get_movies_for_user(user)
        ids = [movie["id"] for movie in result["results"]]

        # Rated (51), logged in the diary (52) and Top 5 (50) are hidden.
        assert not {50, 51, 52} & set(ids)
        assert {600, 601, 602}.issubset(ids)


def test_ratings_rank_genres_for_discovery(app):
    with app.app_context():
        user = make_user("genre_rank")
        rate(user, 60, 10.0, Genre(tmdb_id=16, name="Animation"))
        rate(user, 61, 9.0, Genre(tmdb_id=35, name="Comedy"))
        rate(user, 62, 2.0, Genre(tmdb_id=18, name="Drama"))
        db.session.commit()

        tmdb = ConfigurableTMDB()
        MovieService(tmdb).get_movies_for_user(user)

        # Best rated genre first, and a disliked genre is left out.
        assert tmdb.params["with_genres"] == "16|35"


def test_each_suggestion_explains_why_it_was_picked(app):
    with app.app_context():
        user = make_user("explained")
        rate(user, 80, 9.5, Genre(tmdb_id=35, name="Comedy"))
        db.session.commit()

        tmdb = ConfigurableTMDB(
            recommendations={80: films(8000, 2)},
            discover=films(9000, 2),
        )
        result = MovieService(tmdb).get_movies_for_user(user)
        reasons = {m["id"]: m["reason"] for m in result["results"]}

        assert reasons[8000] == "Because you loved Rated 80"
        assert reasons[9000] == "Matches your taste in Comedy"
