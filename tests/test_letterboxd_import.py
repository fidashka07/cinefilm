import io
import zipfile
from datetime import date
from types import SimpleNamespace

import pytest
from flask import g

from src.extensions import db
from src.models import Comment, DiaryEntry, Movie, Rating, User, WatchlistEntry
from src.services.letterboxd_import import (
    LetterboxdImportError,
    parse_upload,
    pick_match,
    review_to_comment,
)

DIARY = (
    "Date,Name,Year,Letterboxd URI,Rating,Rewatch,Tags,Watched Date\n"
    "2024-03-02,Inception,2010,https://boxd.it/a,4.5,,,2024-03-01\n"
    "2024-06-10,Inception,2010,https://boxd.it/a,4.5,Yes,,2024-06-09\n"
    "2024-05-01,Café Society,2016,https://boxd.it/b,3,,,2024-04-30\n"
)
RATINGS = (
    "Date,Name,Year,Letterboxd URI,Rating\n"
    "2024-03-02,Inception,2010,https://boxd.it/a,4.5\n"
    "2024-05-01,Café Society,2016,https://boxd.it/b,3\n"
    "2024-05-02,Nowhere Film,2001,https://boxd.it/c,5\n"
)
REVIEWS = (
    "Date,Name,Year,Letterboxd URI,Rating,Rewatch,Review,Tags,Watched Date\n"
    '2024-03-02,Inception,2010,https://boxd.it/a,4.5,,"<p>A dream.<br>Great.</p>",,2024-03-01\n'
)
WATCHLIST = "Date,Name,Year,Letterboxd URI\n2024-01-01,Dune,2021,https://boxd.it/d\n"
WATCHED = (
    "Date,Name,Year,Letterboxd URI\n"
    "2024-01-05,Inception,2010,https://boxd.it/a\n"
    "2024-01-06,Heat,1995,https://boxd.it/e\n"
)


def make_zip(files=None, folder=""):
    files = files or {
        "diary.csv": DIARY,
        "ratings.csv": RATINGS,
        "reviews.csv": REVIEWS,
        "watchlist.csv": WATCHLIST,
        "watched.csv": WATCHED,
    }
    buffer = io.BytesIO()

    with zipfile.ZipFile(buffer, "w") as archive:
        for name, content in files.items():
            archive.writestr(folder + name, content)
        archive.writestr("lists/ignored.csv", "x")
        archive.writestr("likes/films.csv", "x")

    return buffer.getvalue()


# ----------------------------------------------------------------------
# Parsing
# ----------------------------------------------------------------------

def test_parse_merges_every_csv_into_one_record_per_film():
    films, summary = parse_upload([("export.zip", make_zip())])
    by_name = {f["name"]: f for f in films}

    inception = by_name["Inception"]
    assert inception["rating"] == 4.5
    assert [e["date"] for e in inception["diary"]] == ["2024-03-01", "2024-06-09"]
    assert [e["rewatch"] for e in inception["diary"]] == [False, True]
    assert inception["review"].startswith("<p>A dream")
    assert inception["watched_only"] is False

    assert by_name["Dune"]["watchlist"] is True
    assert by_name["Heat"]["watched_only"] is True
    assert by_name["Nowhere Film"]["diary"] == []

    assert summary == {
        "films": 5,
        "diary": 3,
        "ratings": 3,
        "reviews": 1,
        "watchlist": 1,
        "watched_only": 1,
    }


def test_parse_accepts_a_zip_wrapped_in_a_folder_and_loose_csvs():
    films, _ = parse_upload([("a.zip", make_zip(folder="letterboxd-export/"))])
    assert len(films) == 5

    films, summary = parse_upload([("diary.csv", DIARY.encode())])
    assert summary["diary"] == 3


def test_parse_rejects_junk():
    with pytest.raises(LetterboxdImportError):
        parse_upload([("x.zip", b"not a zip")])

    with pytest.raises(LetterboxdImportError):
        parse_upload([("notes.txt", b"hello")])

    with pytest.raises(LetterboxdImportError):
        parse_upload([("diary.csv", b"Date,Name,Year\n")])


def test_review_html_becomes_plain_text_and_respects_the_limit():
    assert review_to_comment("<p>A dream.<br>Great &amp; bold.</p>") == "A dream.\nGreat & bold."
    assert len(review_to_comment("x" * 5000)) == 1000


def test_pick_match_uses_title_and_year():
    results = [
        {"id": 1, "title": "Dune", "original_title": "Dune", "release_date": "1984-12-14"},
        {"id": 2, "title": "Dune", "original_title": "Dune", "release_date": "2021-09-15"},
    ]
    assert pick_match(results, "Dune", 2021)["id"] == 2
    assert pick_match(results, "Dune", 1984)["id"] == 1
    assert pick_match(results, "Dune", 1999) is None
    # Accents and punctuation don't matter, one year of slack is allowed.
    cafe = [{"id": 3, "title": "Café Society", "release_date": "2016-05-11"}]
    assert pick_match(cafe, "Cafe Society", 2017)["id"] == 3
    # A localised title is accepted only when TMDB's first hit has the exact year.
    local = [{"id": 4, "title": "Das Boot", "original_title": "Das Boot", "release_date": "1981-09-17"}]
    assert pick_match(local, "The Boat", 1981)["id"] == 4
    assert pick_match(local, "The Boat", 1982) is None


# ----------------------------------------------------------------------
# Endpoints
# ----------------------------------------------------------------------

CATALOG = {
    ("Inception", "2010"): {"id": 27205, "title": "Inception", "original_title": "Inception",
                            "release_date": "2010-07-15", "genre_ids": [28], "poster_path": "/i.jpg"},
    ("Café Society", "2016"): {"id": 1, "title": "Café Society", "original_title": "Café Society",
                               "release_date": "2016-05-11", "genre_ids": []},
    ("Dune", "2021"): {"id": 438631, "title": "Dune", "original_title": "Dune",
                       "release_date": "2021-09-15", "genre_ids": [28]},
    ("Heat", "1995"): {"id": 949, "title": "Heat", "original_title": "Heat",
                       "release_date": "1995-12-15", "genre_ids": []},
}


class FakeTMDB:
    def get(self, endpoint, params=None, **_):
        assert endpoint == "search/movie"
        key = (params["query"], str(params.get("year", "")))
        hit = CATALOG.get(key) or next(
            (v for (name, _), v in CATALOG.items() if name == params["query"]), None
        )
        return {"results": [hit] if hit else []}

    def get_movie_genres(self):
        return [{"id": 28, "name": "Action"}]


@pytest.fixture
def lb_client(app, client, monkeypatch):
    monkeypatch.setattr(
        "src.routes.letterboxd_import.get_movie_service",
        lambda: SimpleNamespace(tmdb=FakeTMDB()),
    )

    user = User(username="ann", email="ann@example.com")
    user.set_password("Password123")
    db.session.add(user)
    db.session.commit()

    g.pop("_login_user", None)
    with client.session_transaction() as session:
        session["_user_id"] = str(user.id)
        session["_fresh"] = True

    return client, user


def films_payload():
    films, _ = parse_upload([("export.zip", make_zip())])
    return films


def post_batch(client, films, **options):
    response = client.post(
        "/import/letterboxd/process",
        json={"items": films, "options": options},
    )
    assert response.status_code == 200, response.get_json()
    return response.get_json()["results"]


def test_endpoints_require_login(client):
    assert client.get("/import/letterboxd/").status_code in (302, 401)
    assert client.post("/import/letterboxd/parse").status_code in (302, 401)
    assert client.post("/import/letterboxd/process", json={"items": [{}]}).status_code in (302, 401)


def test_import_page_and_parse_endpoint(lb_client):
    client, _ = lb_client

    page = client.get("/import/letterboxd/")
    assert page.status_code == 200
    assert b"Export your data" in page.data

    response = client.post(
        "/import/letterboxd/parse",
        data={"files": (io.BytesIO(make_zip()), "letterboxd.zip")},
        content_type="multipart/form-data",
    )
    assert response.status_code == 200
    assert response.get_json()["summary"]["films"] == 5

    empty = client.post("/import/letterboxd/parse", data={}, content_type="multipart/form-data")
    assert empty.status_code == 400


def test_import_creates_ratings_diary_and_watchlist(app, lb_client):
    client, user = lb_client
    films = [f for f in films_payload() if f["name"] in {"Inception", "Dune", "Café Society", "Nowhere Film"}]

    results = {r["name"]: r for r in post_batch(client, films)}

    assert results["Inception"]["status"] == "imported"
    assert results["Nowhere Film"]["status"] == "unmatched"

    inception = Movie.query.filter_by(tmdb_id=27205).one()
    assert Rating.query.filter_by(user_id=user.id, movie_id=inception.id).one().score == 9.0

    dates = sorted(
        (e.watched_on, e.is_rewatch)
        for e in DiaryEntry.query.filter_by(user_id=user.id, movie_id=inception.id)
    )
    assert dates == [(date(2024, 3, 1), False), (date(2024, 6, 9), True)]

    cafe = Movie.query.filter_by(tmdb_id=1).one()
    assert Rating.query.filter_by(user_id=user.id, movie_id=cafe.id).one().score == 6.0

    dune = Movie.query.filter_by(tmdb_id=438631).one()
    assert WatchlistEntry.query.filter_by(user_id=user.id, movie_id=dune.id).count() == 1
    assert [g.name for g in inception.genres] == ["Action"]

    # Reviews and watched-only films are opt-in.
    assert Comment.query.count() == 0
    assert Movie.query.filter_by(tmdb_id=949).count() == 0


def test_importing_twice_never_duplicates_and_keeps_existing_ratings(app, lb_client):
    client, user = lb_client
    films = [f for f in films_payload() if f["name"] == "Inception"]

    post_batch(client, films)
    second = post_batch(client, films)

    inception = Movie.query.filter_by(tmdb_id=27205).one()
    assert DiaryEntry.query.filter_by(user_id=user.id, movie_id=inception.id).count() == 2
    assert Rating.query.filter_by(user_id=user.id, movie_id=inception.id).count() == 1
    assert second[0]["added"] == {"rating": False, "diary": 0, "review": False, "watchlist": False}

    rating = Rating.query.filter_by(user_id=user.id, movie_id=inception.id).one()
    rating.score = 3.0
    db.session.commit()

    kept = post_batch(client, films)
    assert kept[0]["notes"] == ["kept your existing rating"]
    assert db.session.get(Rating, rating.id).score == 3.0

    replaced = post_batch(client, films, overwrite_ratings=True)
    assert replaced[0]["added"]["rating"] is True
    assert db.session.get(Rating, rating.id).score == 9.0


def test_optional_reviews_and_watched_only(app, lb_client):
    client, user = lb_client
    films = [f for f in films_payload() if f["name"] in {"Inception", "Heat"}]

    post_batch(client, films, import_reviews=True, import_watched=True)

    comment = Comment.query.one()
    assert comment.body == "A dream.\nGreat."
    assert comment.user_id == user.id
    assert comment.created_at.date() == date(2024, 3, 2)

    heat = Movie.query.filter_by(tmdb_id=949).one()
    entry = DiaryEntry.query.filter_by(user_id=user.id, movie_id=heat.id).one()
    assert entry.watched_on == date(2024, 1, 6)

    post_batch(client, films, import_reviews=True, import_watched=True)
    assert Comment.query.count() == 1
    assert DiaryEntry.query.filter_by(user_id=user.id, movie_id=heat.id).count() == 1


def test_process_validates_the_request(lb_client):
    client, _ = lb_client

    assert client.post("/import/letterboxd/process", json={}).status_code == 400
    assert client.post("/import/letterboxd/process", json={"items": []}).status_code == 400
    too_many = {"items": [{"name": f"f{i}"} for i in range(13)]}
    assert client.post("/import/letterboxd/process", json=too_many).status_code == 400

    junk = client.post(
        "/import/letterboxd/process",
        json={"items": ["nope", {"name": ""}, {"name": "Inception", "year": 2010, "rating": 99,
                                               "diary": [{"date": "2999-01-01"}, {"date": "bad"}]}]},
    )
    statuses = [r["status"] for r in junk.get_json()["results"]]
    assert statuses == ["skipped", "skipped", "imported"]


# ----------------------------------------------------------------------
# Actor page
# ----------------------------------------------------------------------

def test_actor_page_renders_the_new_design(app, client, monkeypatch):
    person = {
        "id": 6193,
        "name": "Leonardo DiCaprio",
        "known_for_department": "Acting",
        "birthday": "1974-11-11",
        "place_of_birth": "Los Angeles, California, USA",
        "biography": "First paragraph.\n\nSecond paragraph.",
        "also_known_as": ["Leo"],
        "imdb_id": "nm0000138",
        "profile_path": "/leo.jpg",
        "movie_credits": {"cast": [
            {"id": 27205, "title": "Inception", "release_date": "2010-07-15", "character": "Cobb",
             "poster_path": "/i.jpg", "backdrop_path": "/ib.jpg", "popularity": 90,
             "vote_average": 8.4, "vote_count": 30000, "genre_ids": [28]},
            {"id": 77, "title": "Some Talk Show", "release_date": "2012-01-01", "character": "Himself",
             "poster_path": "/t.jpg", "popularity": 5, "vote_average": 6, "vote_count": 10, "genre_ids": [10767]},
            {"id": 78, "title": "A Documentary", "release_date": "2014-01-01", "character": "Narrator",
             "poster_path": "/d.jpg", "popularity": 4, "vote_average": 7, "vote_count": 100, "genre_ids": [99]},
        ]},
    }
    tmdb = SimpleNamespace(get_person_details=lambda person_id: person)
    monkeypatch.setattr("src.routes.movies.get_movie_service", lambda: SimpleNamespace(tmdb=tmdb))

    response = client.get("/movies/people/6193")
    html = response.get_data(as_text=True)

    assert response.status_code == 200
    assert "Leonardo DiCaprio" in html
    assert "pf-hero" in html and "Known for" in html
    assert "https://image.tmdb.org/t/p/w1280/ib.jpg" in html
    assert 'data-movie-id="27205"' in html
    assert "nm0000138" in html
    assert "Acting roles only" in html  # there are self/documentary appearances
    # Self and documentary credits are flagged, not removed.
    assert 'data-self="1"' in html
    assert "Seen by me" not in html  # guests don't get member filters


def test_actor_page_shows_what_the_member_has_seen(app, lb_client, monkeypatch):
    client, user = lb_client
    movie = Movie(tmdb_id=27205, title="Inception", release_date=date(2010, 7, 15))
    db.session.add(movie)
    db.session.commit()
    db.session.add(Rating(user_id=user.id, movie_id=movie.id, score=9.0))
    db.session.commit()

    person = {
        "id": 1, "name": "Some Actor", "known_for_department": "Acting",
        "movie_credits": {"cast": [
            {"id": 27205, "title": "Inception", "release_date": "2010-07-15", "popularity": 9,
             "vote_average": 8, "vote_count": 100},
            {"id": 5, "title": "Other", "release_date": "2011-01-01", "popularity": 8,
             "vote_average": 7, "vote_count": 100},
        ]},
    }
    tmdb = SimpleNamespace(get_person_details=lambda person_id: person)
    monkeypatch.setattr("src.routes.movies.get_movie_service", lambda: SimpleNamespace(tmdb=tmdb))

    html = client.get("/movies/people/1").get_data(as_text=True)

    assert "You've seen" in html
    assert "★ 9" in html
    assert "Seen by me" in html
