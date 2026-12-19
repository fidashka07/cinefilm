from datetime import date

from flask import g

from src.countries import country_details
from src.extensions import db
from src.models import DiaryEntry, Genre, Movie, Rating, User
from src.services.cinetwin import find_cinetwin
from src.services.taste_match import compare_users


def make_user(name, country=None):
    user = User(
        username=name,
        email=f"{name}@example.com",
        country_code=country,
    )
    user.set_password("StrongPassword123")
    db.session.add(user)
    db.session.commit()
    return user


def make_films(credits=True):
    genre = Genre(tmdb_id=99901, name="Drama")
    db.session.add(genre)
    films = []
    for index in range(6):
        summary = (
            {
                "directors": [{"name": "Shared Director", "profile_path": "/director.jpg"}],
                "cast": [{"name": "Shared Actor", "profile_path": "/actor.jpg"}],
            }
            if credits else {}
        )
        film = Movie(
            tmdb_id=99910 + index,
            title=f"Film {index}",
            runtime=100,
            credits_summary=summary,
            poster_path=f"/film{index}.jpg",
            genres=[genre],
        )
        films.append(film)
    db.session.add_all(films)
    db.session.commit()
    return films


def rate(user, films, score=9):
    db.session.add_all(
        [Rating(user_id=user.id, movie_id=movie.id, score=score) for movie in films]
    )
    db.session.commit()


def login(client, user):
    g.pop("_login_user", None)
    with client.session_transaction() as session:
        session["_user_id"] = str(user.id)
        session["_fresh"] = True


def test_selects_best_match_using_existing_algorithm(app):
    viewer, near, best = make_user("viewer"), make_user("near"), make_user("best", "AZ")
    films = make_films()
    rate(viewer, films[:3])
    rate(near, films[:3], 8)
    rate(best, films[:3])
    twin = find_cinetwin(viewer)
    assert twin["username"] == "best"
    assert twin["score"] == compare_users(viewer, best).score == 100
    assert twin["country"]["name"] == "Azerbaijan"
    assert "email" not in twin
    assert len(twin["connections"]) == 3
    assert {item.kind for item in twin["connections"]} == {"genre", "director", "actor"}
    assert {item.name for item in twin["connections"]} == {
        "Drama", "Shared Director", "Shared Actor"
    }


def test_shared_connections_use_distinct_movies_and_no_fake_credits(app):
    a, b = make_user("viewer"), make_user("other")
    films = make_films(credits=False)
    rate(a, films[:3])
    rate(b, films[:3])
    db.session.add_all([
        DiaryEntry(user_id=a.id, movie_id=films[0].id),
        DiaryEntry(user_id=a.id, movie_id=films[0].id, is_rewatch=True),
    ])
    db.session.commit()
    twin = find_cinetwin(a)
    assert twin["country"] is None
    by_kind = {item.kind: item for item in twin["connections"]}
    assert "director" not in by_kind and "actor" not in by_kind
    assert by_kind["genre"].detail == "You: 3 films · Them: 3"
    assert by_kind["movie"].name == "Film 0"
    assert by_kind["movie"].image_path == "/film0.jpg"
    assert "agreement" in by_kind


def test_no_match_without_enough_ratings_or_overlap(app):
    viewer, other = make_user("viewer"), make_user("other")
    films = make_films()
    rate(viewer, films[:2])
    assert find_cinetwin(viewer) is None
    rate(viewer, films[2:3])
    assert find_cinetwin(viewer) is None
    rate(other, films[3:])
    assert find_cinetwin(viewer) is None


def test_low_score_is_not_presented_as_a_twin(app):
    viewer, other = make_user("viewer"), make_user("other")
    films = make_films()
    rate(viewer, films[:3], 10)
    rate(other, films[:3], 1)
    assert compare_users(viewer, other).score < 70
    assert find_cinetwin(viewer) is None


def test_final_story_has_real_username_country_connections_and_profile_link(client, app):
    app.config["TMDB_READ_ACCESS_TOKEN"] = None
    viewer, best = make_user("viewer"), make_user("best", "AZ")
    films = make_films()
    rate(viewer, films[:3])
    rate(best, films[:3])
    login(client, viewer)
    response = client.get(f"/wrapped/{date.today().year}")
    assert response.status_code == 200
    body = response.get_data(as_text=True)
    assert body.index("ADMIT ONE") < body.index("Meet your CineTwin.")
    assert 'class="w-slide w-cinetwin-slide" data-theme="violet" data-last' in body
    assert "@best" in body and "Azerbaijan" in body
    assert "What brings you together?" in body and "Shared Director" in body
    assert 'href="/u/best">View Profile' in body
    assert "best@example.com" not in body


def test_country_hidden_when_not_selected(client, app):
    app.config["TMDB_READ_ACCESS_TOKEN"] = None
    viewer, best = make_user("viewer"), make_user("best")
    films = make_films()
    rate(viewer, films[:3])
    rate(best, films[:3])
    login(client, viewer)
    body = client.get(f"/wrapped/{date.today().year}").get_data(as_text=True)
    assert "@best" in body
    assert 'class="w-cinetwin-country"' not in body


def test_no_match_story_never_identifies_fake_member(client, app):
    app.config["TMDB_READ_ACCESS_TOKEN"] = None
    viewer = make_user("viewer")
    rate(viewer, make_films()[:3])
    login(client, viewer)
    body = client.get(f"/wrapped/{date.today().year}").get_data(as_text=True)
    assert "No strong match yet." in body
    assert 'class="w-name w-cinetwin-username"' not in body


def test_profile_country_can_be_set_and_cleared(client, app):
    viewer = make_user("viewer")
    login(client, viewer)
    response = client.post("/profile/edit", data={"country_code": "AZ"})
    assert response.status_code == 302
    db.session.refresh(viewer)
    assert viewer.country_code == "AZ"
    response = client.post("/profile/edit", data={"country_code": "ZZ"})
    assert response.status_code == 200
    db.session.refresh(viewer)
    assert viewer.country_code == "AZ"
    response = client.post("/profile/edit", data={"country_code": ""})
    assert response.status_code == 302
    db.session.refresh(viewer)
    assert viewer.country_code is None
    assert country_details(None) is None and country_details("ZZ") is None
