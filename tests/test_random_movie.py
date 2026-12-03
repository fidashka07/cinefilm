import random
from datetime import date

import pytest

from src.extensions import db
from src.models import DiaryEntry, Movie, Rating, User, WatchlistEntry
from src.services import random_movie
from src.services.random_movie import (
    NoMovieFound,
    RandomMovieService,
    format_runtime,
    serialize_movie,
)
from src.services.tmdb_client import TMDBError

# ---------------------------------------------------------------- fakes


def tmdb_movie(movie_id, poster=True, overview="A story."):
    return {
        "id": movie_id,
        "title": f"Movie {movie_id}",
        "poster_path": f"/p{movie_id}.jpg" if poster else None,
        "overview": overview,
    }


class FakeTMDB:
    """Stands in for TMDBClient. ``pages`` maps page number -> results."""

    def __init__(self, pages=None, total_pages=None, genres=None):
        self.pages = pages if pages is not None else {
            number: [tmdb_movie(number * 100 + i) for i in range(1, 5)]
            for number in range(1, 31)
        }
        self.total_pages = (
            total_pages if total_pages is not None else max(self.pages, default=0)
        )
        self.genres = genres if genres is not None else [
            {"id": 35, "name": "Comedy"},
            {"id": 18, "name": "Drama"},
            {"id": 27, "name": "Horror"},
        ]
        self.discover_calls = []
        self.detail_calls = []

    def get_movie_genres(self):
        return self.genres

    def discover_movies(self, params):
        self.discover_calls.append(dict(params))
        page = params["page"]

        return {
            "page": page,
            "total_pages": self.total_pages,
            "results": self.pages.get(page, []),
        }

    def get_movie_details(self, tmdb_id):
        self.detail_calls.append(tmdb_id)

        return {
            "id": tmdb_id,
            "title": f"Movie {tmdb_id}",
            "tagline": "A tagline",
            "overview": "A story.",
            "release_date": "2010-07-16",
            "runtime": 148,
            "vote_average": 8.364,
            "vote_count": 35000,
            "original_language": "en",
            "poster_path": f"/p{tmdb_id}.jpg",
            "backdrop_path": f"/b{tmdb_id}.jpg",
            "genres": [{"id": 28, "name": "Action"}],
            "credits": {
                "crew": [
                    {"job": "Director", "name": "Jane Doe"},
                    {"job": "Writer", "name": "Someone Else"},
                ],
                "cast": [
                    {"name": f"Actor {i}", "character": f"Role {i}"}
                    for i in range(12)
                ],
            },
            "videos": {
                "results": [
                    {
                        "site": "YouTube",
                        "type": "Trailer",
                        "key": "abcDEF12345",
                        "official": True,
                    }
                ]
            },
        }


class ScriptedRandom(random.Random):
    """A Random whose first page choice is fixed."""

    def __new__(cls, first_page, seed=1):
        # Python 3.10's Random.__new__ accepts at most one argument.
        return super().__new__(cls, seed)

    def __init__(self, first_page, seed=1):
        super().__init__(seed)
        self.first_page = first_page

    def randint(self, a, b):
        return self.first_page


def service(fake=None, seed=1):
    return RandomMovieService(fake or FakeTMDB(), rng=random.Random(seed))


# ----------------------------------------------------- pure helpers


@pytest.mark.parametrize(
    "minutes, expected",
    [
        (148, "2h 28m"),
        (120, "2h"),
        (45, "45m"),
        (0, None),
        (None, None),
        ("abc", None),
        (-5, None),
    ],
)
def test_format_runtime(minutes, expected):
    assert format_runtime(minutes) == expected


def test_serialize_movie_full_details():
    movie = serialize_movie(FakeTMDB().get_movie_details(27205))

    assert movie["tmdb_id"] == 27205
    assert movie["year"] == 2010
    assert movie["runtime_label"] == "2h 28m"
    assert movie["vote_average"] == 8.4
    assert movie["genres"] == ["Action"]
    assert movie["directors"] == ["Jane Doe"]
    assert len(movie["cast"]) == random_movie.CAST_LIMIT
    assert movie["cast"][0] == {
        "name": "Actor 0",
        "character": "Role 0",
        "profile_path": None,
    }
    assert movie["trailer_key"] == "abcDEF12345"
    assert movie["language"] == "EN"
    assert movie["tmdb_url"] == "https://www.themoviedb.org/movie/27205"


def test_serialize_movie_survives_missing_data():
    movie = serialize_movie({"id": 1})

    assert movie["title"] == "Untitled"
    assert movie["tagline"] is None
    assert movie["overview"] is None
    assert movie["year"] is None
    assert movie["runtime_label"] is None
    assert movie["vote_average"] is None
    assert movie["genres"] == []
    assert movie["directors"] == []
    assert movie["cast"] == []
    assert movie["trailer_key"] is None


def test_trailer_prefers_official_and_ignores_unsafe_keys():
    details = {
        "id": 1,
        "videos": {
            "results": [
                {"site": "YouTube", "type": "Trailer", "key": "bad key!!"},
                {"site": "Vimeo", "type": "Trailer", "key": "vimeoKEY123"},
                {"site": "YouTube", "type": "Teaser", "key": "teaserKEY123"},
                {"site": "YouTube", "type": "Trailer", "key": "fanMadeKEY1"},
                {
                    "site": "YouTube",
                    "type": "Trailer",
                    "key": "officialKEY",
                    "official": True,
                },
            ]
        },
    }

    assert serialize_movie(details)["trailer_key"] == "officialKEY"


# ------------------------------------------------------- picking


def test_pick_uses_quality_filters_and_returns_details():
    fake = FakeTMDB()

    pick = service(fake).pick()

    params = fake.discover_calls[0]
    assert params["sort_by"] == "popularity.desc"
    assert params["vote_count.gte"] == random_movie.MIN_VOTE_COUNT
    assert params["vote_average.gte"] == random_movie.MIN_VOTE_AVERAGE
    assert params["include_adult"] is False
    assert "with_genres" not in params

    assert pick.movie["tmdb_id"] == fake.detail_calls[0]
    assert pick.movie["title"] == f"Movie {pick.movie['tmdb_id']}"


def test_pick_filters_by_genre():
    fake = FakeTMDB()

    service(fake).pick(genre_id=35)

    assert fake.discover_calls[0]["with_genres"] == "35"


def test_first_page_is_inside_the_pool():
    for seed in range(40):
        fake = FakeTMDB()
        service(fake, seed).pick()

        assert 1 <= fake.discover_calls[0]["page"] <= random_movie.POOL_MAX_PAGES


def test_movies_without_poster_or_overview_are_never_picked():
    pages = {
        1: [
            tmdb_movie(1, poster=False),
            tmdb_movie(2, overview=""),
            tmdb_movie(3, overview="   "),
            tmdb_movie(4),
        ]
    }

    for seed in range(25):
        fake = FakeTMDB(pages=pages)
        pick = RandomMovieService(
            fake, rng=ScriptedRandom(1, seed)
        ).pick()

        assert pick.movie["tmdb_id"] == 4


def test_excluded_movies_are_skipped():
    fake = FakeTMDB(pages={1: [tmdb_movie(1), tmdb_movie(2), tmdb_movie(3)]})

    for seed in range(25):
        pick = RandomMovieService(
            fake, rng=ScriptedRandom(1, seed)
        ).pick(exclude_ids={1, 3})

        assert pick.movie["tmdb_id"] == 2


def test_other_pages_are_tried_when_everything_is_excluded():
    fake = FakeTMDB(
        pages={1: [tmdb_movie(1)], 2: [tmdb_movie(2)], 3: [tmdb_movie(3)]},
    )

    pick = RandomMovieService(fake, rng=ScriptedRandom(1)).pick(
        exclude_ids={1, 2}
    )

    assert pick.movie["tmdb_id"] == 3
    assert len(fake.discover_calls) <= random_movie.MAX_ATTEMPTS


def test_no_movie_found_when_everything_is_excluded():
    fake = FakeTMDB(pages={1: [tmdb_movie(1)], 2: [tmdb_movie(2)]})

    with pytest.raises(NoMovieFound):
        RandomMovieService(fake, rng=ScriptedRandom(1)).pick(
            exclude_ids={1, 2}
        )

    assert len(fake.discover_calls) <= 2
    assert fake.detail_calls == []


def test_no_movie_found_for_an_empty_genre():
    fake = FakeTMDB(pages={}, total_pages=0)

    with pytest.raises(NoMovieFound):
        service(fake).pick(genre_id=99)

    assert len(fake.discover_calls) == 1


def test_falls_back_to_a_real_page_when_the_random_page_is_out_of_range():
    fake = FakeTMDB(
        pages={1: [tmdb_movie(1)], 2: [tmdb_movie(2)]},
        total_pages=2,
    )

    pick = RandomMovieService(fake, rng=ScriptedRandom(25)).pick()

    assert fake.discover_calls[0]["page"] == 25
    assert fake.discover_calls[1]["page"] in (1, 2)
    assert pick.movie["tmdb_id"] in (1, 2)


def test_reel_has_real_unique_posters_without_the_winner():
    fake = FakeTMDB()

    pick = service(fake).pick()

    winner_poster = f"/p{pick.movie['tmdb_id']}.jpg"
    assert winner_poster not in pick.reel
    assert len(pick.reel) == len(set(pick.reel))
    assert 0 < len(pick.reel) <= random_movie.REEL_SIZE
    assert all(path.startswith("/p") for path in pick.reel)


def test_get_genres_is_sorted_by_name():
    fake = FakeTMDB(
        genres=[
            {"id": 2, "name": "war"},
            {"id": 1, "name": "Action"},
            {"id": 3, "name": ""},
        ]
    )

    assert [g["name"] for g in service(fake).get_genres()] == ["Action", "war"]


# --------------------------------------------------------- routes


@pytest.fixture
def fake_tmdb(monkeypatch):
    fake = FakeTMDB()
    rng = random.Random(3)

    monkeypatch.setattr(
        "src.routes.discover.get_random_service",
        lambda: RandomMovieService(fake, rng=rng),
    )

    return fake


def make_user(username="alice"):
    user = User(username=username, email=f"{username}@example.com")
    user.set_password("StrongPassword123")
    db.session.add(user)
    db.session.commit()
    return user


def login(client, username="alice"):
    return client.post(
        "/auth/login",
        data={"email": f"{username}@example.com", "password": "StrongPassword123"},
        follow_redirects=True,
    )


def make_movie(tmdb_id):
    movie = Movie(
        tmdb_id=tmdb_id,
        title=f"Movie {tmdb_id}",
        release_date=date(2010, 1, 1),
    )
    db.session.add(movie)
    db.session.commit()
    return movie


def test_page_lists_genres_with_icons(client, fake_tmdb):
    response = client.get("/random")
    page = response.data.decode()

    assert response.status_code == 200
    assert "Any genre" in page
    assert 'data-genre="35"' in page and "Comedy" in page
    assert "😂" in page
    assert 'id="rr-skip"' not in page          # guests have no filter toggle
    assert 'data-auth="0"' in page


def test_page_shows_skip_toggle_to_logged_in_users(client, fake_tmdb):
    make_user()
    login(client)

    page = client.get("/random").data.decode()

    assert 'id="rr-skip"' in page
    assert 'data-auth="1"' in page


def test_genre_names_are_escaped(client, monkeypatch):
    fake = FakeTMDB(genres=[{"id": 1, "name": "<b>Evil</b>"}])
    monkeypatch.setattr(
        "src.routes.discover.get_random_service",
        lambda: RandomMovieService(fake),
    )

    page = client.get("/random").data.decode()

    assert "<b>Evil</b>" not in page
    assert "&lt;b&gt;Evil&lt;/b&gt;" in page


@pytest.mark.parametrize("error", [TMDBError("down"), ValueError("no token")])
def test_page_still_renders_when_genres_fail(client, monkeypatch, error):
    class Broken:
        def get_genres(self):
            raise error

    monkeypatch.setattr(
        "src.routes.discover.get_random_service", lambda: Broken()
    )

    response = client.get("/random")

    assert response.status_code == 200
    assert b"genre list couldn" in response.data
    assert b"Any genre" in response.data


def test_navbar_links_to_the_random_page(client, fake_tmdb):
    assert b'href="/random"' in client.get("/").data


def test_pick_returns_movie_and_reel(client, fake_tmdb):
    response = client.get("/random/pick")
    body = response.get_json()

    assert response.status_code == 200
    assert body["movie"]["title"].startswith("Movie ")
    assert body["movie"]["directors"] == ["Jane Doe"]
    assert body["movie"]["in_watchlist"] is False
    assert isinstance(body["reel"], list) and body["reel"]


def test_pick_forwards_the_genre(client, fake_tmdb):
    client.get("/random/pick?genre=35")

    assert fake_tmdb.discover_calls[0]["with_genres"] == "35"


@pytest.mark.parametrize("genre", ["abc", "35;drop", "1234567", "-1", "3.5"])
def test_invalid_genre_is_rejected(client, fake_tmdb, genre):
    response = client.get(f"/random/pick?genre={genre}")

    assert response.status_code == 400
    assert fake_tmdb.discover_calls == []


def test_any_genre_means_no_filter(client, fake_tmdb):
    client.get("/random/pick?genre=any")

    assert "with_genres" not in fake_tmdb.discover_calls[0]


def test_exclude_list_is_respected_and_sanitised(client, monkeypatch):
    fake = FakeTMDB(pages={1: [tmdb_movie(7)]})
    monkeypatch.setattr(
        "src.routes.discover.get_random_service",
        lambda: RandomMovieService(fake, rng=ScriptedRandom(1)),
    )

    response = client.get("/random/pick?exclude=7,abc,,-3")

    assert response.status_code == 404
    assert "couldn't find a new movie" in response.get_json()["error"]


def test_tmdb_failure_returns_502(client, monkeypatch):
    class Broken:
        def pick(self, *args, **kwargs):
            raise TMDBError("down")

    monkeypatch.setattr(
        "src.routes.discover.get_random_service", lambda: Broken()
    )

    response = client.get("/random/pick")

    assert response.status_code == 502
    assert "temporarily unavailable" in response.get_json()["error"]


def test_missing_token_returns_502_not_a_crash(client, monkeypatch):
    def no_token():
        raise ValueError("TMDB Read Access Token is missing.")

    monkeypatch.setattr("src.routes.discover.get_random_service", no_token)

    assert client.get("/random/pick").status_code == 502


def test_skip_mine_hides_rated_saved_and_logged_movies(client, monkeypatch):
    fake = FakeTMDB(pages={1: [tmdb_movie(i) for i in (1, 2, 3, 4)]})
    rng = random.Random(5)
    monkeypatch.setattr(
        "src.routes.discover.get_random_service",
        lambda: RandomMovieService(fake, rng=rng),
    )

    user = make_user()
    rated, saved, watched = make_movie(1), make_movie(2), make_movie(3)
    db.session.add_all(
        [
            Rating(user_id=user.id, movie_id=rated.id, score=8.0),
            WatchlistEntry(user_id=user.id, movie_id=saved.id),
            DiaryEntry(user_id=user.id, movie_id=watched.id),
        ]
    )
    db.session.commit()
    login(client)

    picks_with_skip = {
        client.get("/random/pick?skip_mine=1").get_json()["movie"]["tmdb_id"]
        for _ in range(12)
    }
    picks_without_skip = {
        client.get("/random/pick").get_json()["movie"]["tmdb_id"]
        for _ in range(40)
    }

    assert picks_with_skip == {4}
    assert picks_without_skip == {1, 2, 3, 4}


def test_skip_mine_is_ignored_for_guests(client, fake_tmdb):
    assert client.get("/random/pick?skip_mine=1").status_code == 200


def test_pick_reports_when_the_movie_is_already_in_the_watchlist(
    client, monkeypatch
):
    fake = FakeTMDB(pages={1: [tmdb_movie(9)]})
    monkeypatch.setattr(
        "src.routes.discover.get_random_service",
        lambda: RandomMovieService(fake, rng=ScriptedRandom(1)),
    )
    user = make_user()
    movie = make_movie(9)
    db.session.add(WatchlistEntry(user_id=user.id, movie_id=movie.id))
    db.session.commit()
    login(client)

    body = client.get("/random/pick").get_json()

    assert body["movie"]["tmdb_id"] == 9
    assert body["movie"]["in_watchlist"] is True


def test_number_of_tmdb_calls_per_pick_is_small(client, fake_tmdb):
    client.get("/random/pick")

    assert len(fake_tmdb.discover_calls) == 1
    assert len(fake_tmdb.detail_calls) == 1
