from datetime import date

import pytest
from flask import g

from src.extensions import db
from src.models import Comment, DiaryEntry, Genre, Movie, Rating, User
from src.services import wrapped as svc
from src.services.credits import summarize_credits


def make_user(name="w1"):
    user = User(username=name, email=f"{name}@example.com")
    user.set_password("Password123")
    db.session.add(user)
    db.session.commit()
    return user


def make_movie(tmdb_id, title, runtime=100, genres=(), credits=None,
               release=date(2010, 1, 1)):
    movie = Movie(
        tmdb_id=tmdb_id,
        title=title,
        runtime=runtime,
        release_date=release,
        credits_summary=credits,
    )
    for name in genres:
        genre = Genre.query.filter_by(name=name).first()
        if genre is None:
            genre = Genre(tmdb_id=1000 + len(name) + hash(name) % 500, name=name)
            db.session.add(genre)
        movie.genres.append(genre)
    db.session.add(movie)
    db.session.commit()
    return movie


def watch(user, movie, day, rewatch=False):
    db.session.add(
        DiaryEntry(user_id=user.id, movie_id=movie.id, watched_on=day,
                   is_rewatch=rewatch)
    )
    db.session.commit()


def rate(user, movie, score):
    db.session.add(Rating(user_id=user.id, movie_id=movie.id, score=score))
    db.session.commit()


def login(client, user):
    g.pop("_login_user", None)
    with client.session_transaction() as session:
        session["_user_id"] = str(user.id)
        session["_fresh"] = True


CREDITS_NOLAN = {
    "directors": [{"name": "Christopher Nolan", "profile_path": "/n.jpg"}],
    "cast": [{"name": "Cillian Murphy", "profile_path": None}],
}


def test_summarize_credits_picks_directors_and_cast():
    raw = {
        "crew": [
            {"job": "Director", "name": "A", "profile_path": "/a"},
            {"job": "Writer", "name": "B"},
        ],
        "cast": [{"name": f"Actor {i}"} for i in range(10)],
    }
    out = summarize_credits(raw)
    assert [d["name"] for d in out["directors"]] == ["A"]
    assert len(out["cast"]) == 6
    assert summarize_credits(None) is None
    assert summarize_credits({}) == {"directors": [], "cast": []}


def test_totals_time_and_year_filter(app):
    user = make_user()
    a = make_movie(1, "A", runtime=120)
    b = make_movie(2, "B", runtime=60)
    old = make_movie(3, "Old", runtime=500)
    watch(user, a, date(2026, 1, 5))
    watch(user, a, date(2026, 3, 1), rewatch=True)
    watch(user, b, date(2026, 3, 2))
    watch(user, old, date(2025, 12, 31))

    data = svc.build_wrapped(user, 2026)

    assert data["films"] == 2
    assert data["watches"] == 3
    assert data["rewatches"] == 1
    assert data["time"]["minutes"] == 120 + 120 + 60
    assert data["time"]["hours"] == 5.0
    assert data["time"]["days_whole"] == 0
    assert data["time"]["hours_rest"] == 5
    assert svc.available_years(user) == [2026, 2025]
    assert svc.build_wrapped(user, 2024) is None


def test_rated_but_unlogged_film_counts_once(app):
    user = make_user()
    movie = make_movie(1, "Only rated", runtime=90)
    rate(user, movie, 8.0)

    year = date.today().year
    data = svc.build_wrapped(user, year)

    assert data["films"] == 1
    assert data["time"]["minutes"] == 90


def test_missing_runtime_is_estimated_from_average(app):
    user = make_user()
    watch(user, make_movie(1, "Known", runtime=100), date(2026, 2, 1))
    watch(user, make_movie(2, "Unknown", runtime=None), date(2026, 2, 2))

    data = svc.build_wrapped(user, 2026)

    assert data["time"]["minutes"] == 200
    assert data["time"]["estimated_watches"] == 1


def test_genres_top_films_and_comments(app):
    user = make_user()
    films = [
        make_movie(i, f"Film {i}", genres=("Romance",) if i < 4 else ("Drama",))
        for i in range(1, 6)
    ]
    for i, film in enumerate(films):
        watch(user, film, date(2026, 5, i + 1))
        rate(user, film, [10, 9, 9, 7, 5][i])

    db.session.add(Comment(user_id=user.id, movie_id=films[0].id, body="great"))
    db.session.commit()

    data = svc.build_wrapped(user, 2026)

    assert data["genres"][0] == {
        "name": "Romance", "films": 3, "percent": 60, "poster": None,
    }
    assert [f["title"] for f in data["top_films"]][:3] == [
        "Film 1", "Film 2", "Film 3",
    ]
    assert data["personality"]["key"] == "romantic"
    assert data["rhythm"]["streak"] == 5


def test_director_and_actor_ranked_by_films(app):
    user = make_user()
    credits = CREDITS_NOLAN
    watch(user, make_movie(1, "One", runtime=120, credits=credits), date(2026, 1, 1))
    watch(user, make_movie(2, "Two", runtime=180, credits=credits), date(2026, 1, 9))
    watch(user, make_movie(3, "Three", runtime=90, credits={"directors": [], "cast": []}),
          date(2026, 1, 20))

    data = svc.build_wrapped(user, 2026)

    assert data["director"]["name"] == "Christopher Nolan"
    assert data["director"]["films"] == 2
    assert data["director"]["hours"] == 5.0
    assert data["actor"]["name"] == "Cillian Murphy"


def test_no_credits_means_no_director_slide(app):
    user = make_user()
    watch(user, make_movie(1, "Bare"), date(2026, 1, 1))

    data = svc.build_wrapped(user, 2026)

    assert data["director"] is None and data["actor"] is None


def test_personality_rules():
    pick = svc.pick_personality
    assert pick({}, 10, 10, 5, 8, 5) == "rewatcher"
    assert pick({}, 20, 20, 0, 4.0, 10) == "critic"
    assert pick({}, 150, 150, 0, 8, 10) == "marathoner"
    assert pick({"Horror": 5, "Comedy": 1}, 6, 6, 0, 7, 6) == "night_owl"
    assert pick({"Horror": 1, "Comedy": 1, "Drama": 1, "Action": 1}, 4, 4, 0, 7, 4) == "wanderer"


def test_enrich_fills_runtime_and_credits_once(app):
    movie = make_movie(7, "Needs data", runtime=None, credits=None)
    calls = []

    def fetch(tmdb_id):
        calls.append(tmdb_id)
        return {
            "runtime": 133,
            "credits": {"crew": [{"job": "Director", "name": "D"}], "cast": []},
        }

    assert svc.enrich_movies([movie], fetch) == 1
    assert movie.runtime == 133
    assert movie.credits_summary["directors"][0]["name"] == "D"

    assert svc.enrich_movies([movie], fetch) == 0
    assert calls == [7]


def test_enrich_survives_tmdb_failure(app):
    movie = make_movie(8, "Offline", runtime=None, credits=None)

    def fetch(_):
        raise RuntimeError("down")

    assert svc.enrich_movies([movie], fetch) == 0
    assert movie.credits_summary is None


# ---------------- routes ----------------

def test_wrapped_requires_login(client):
    assert client.get("/wrapped/").status_code == 302
    assert client.get("/wrapped/2026").status_code == 302


def test_wrapped_story_renders_for_member(client, app):
    user = make_user("viewer")
    watch(user, make_movie(1, "Heat", runtime=170, genres=("Crime",),
                           credits=CREDITS_NOLAN), date(2026, 4, 4))
    login(client, user)

    page = client.get("/wrapped/2026")

    assert page.status_code == 200
    body = page.get_data(as_text=True)
    assert "Your Year in Cinema" in body
    assert "Christopher Nolan" in body
    assert "was a <em>cinematic</em> year for you." in body


def test_wrapped_empty_year_has_friendly_page(client, app):
    user = make_user("empty")
    login(client, user)

    page = client.get(f"/wrapped/{date.today().year}")

    assert page.status_code == 200
    assert "Nothing on the reel yet." in page.get_data(as_text=True)


def test_wrapped_rejects_future_and_absurd_years(client, app):
    user = make_user("yr")
    login(client, user)

    assert client.get(f"/wrapped/{date.today().year + 1}").status_code == 404
    assert client.get("/wrapped/1800").status_code == 404


def test_wrapped_index_redirects_to_latest_year_with_data(client, app):
    user = make_user("idx")
    watch(user, make_movie(1, "Old", runtime=90), date(2019, 6, 1))
    login(client, user)

    response = client.get("/wrapped/")

    assert response.status_code == 302
    assert response.headers["Location"].endswith("/wrapped/2019") or \
        response.headers["Location"].endswith(f"/wrapped/{date.today().year}")


def test_payload_carries_film_images(app):
    user = make_user("img")
    a = make_movie(1, "A", runtime=100, genres=("Drama",), credits=CREDITS_NOLAN)
    b = make_movie(2, "B", runtime=200, genres=("Drama",), credits=CREDITS_NOLAN)
    a.poster_path, b.poster_path = "/a.jpg", "/b.jpg"
    b.backdrop_path = "/bb.jpg"
    db.session.commit()
    watch(user, a, date(2026, 6, 1))
    watch(user, b, date(2026, 6, 2))
    rate(user, a, 6)
    rate(user, b, 9)

    data = svc.build_wrapped(user, 2026)

    assert data["collage"] == ["/b.jpg", "/a.jpg"]
    assert data["genres"][0]["poster"] == "/b.jpg"
    assert data["top_films"][0]["backdrop"] == "/bb.jpg"
    assert data["longest"]["title"] == "B"
    assert data["longest"]["label"] == "3h 20m"
    assert [m["poster"] for m in data["director"]["movies"]] == ["/b.jpg", "/a.jpg"]
    assert data["rhythm"]["posters"] == ["/b.jpg", "/a.jpg"]
