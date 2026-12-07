from datetime import date, datetime, timedelta, timezone

from src.extensions import db
from src.models import (
    Comment,
    DiaryEntry,
    Movie,
    MovieLike,
    Notification,
    Rating,
    User,
)
from src.services.activity_service import get_feed, time_ago
from src.services.movie_links import build_movie_links
from src.services.notification_service import NotificationService
from src.services.profile_themes import (
    DEFAULT_THEME,
    PROFILE_THEMES,
    theme_for,
)


def make_user(username, patron=False):
    user = User(username=username, email=f"{username}@example.com", is_patron=patron)
    user.set_password("Password123")
    db.session.add(user)
    db.session.commit()
    return user


def make_movie(tmdb_id, title="Movie"):
    movie = Movie(tmdb_id=tmdb_id, title=title, release_date=date(2020, 1, 1))
    db.session.add(movie)
    db.session.commit()
    return movie


def login(client, user):
    with client.session_transaction() as session:
        session["_user_id"] = str(user.id)
        session["_fresh"] = True


def profile_form(**overrides):
    data = {
        "display_name": "",
        "bio": "",
        "cover_text": "",
        "website_url": "",
        "instagram_url": "",
        "favorite_genres": "",
        "top_movies": "[]",
        "top_actors": "",
    }
    data.update(overrides)
    return data


# ---------------------------------------------------------------- templates


def test_there_are_many_templates_and_each_has_an_effect():
    assert len(PROFILE_THEMES) >= 12
    assert DEFAULT_THEME in PROFILE_THEMES

    js = open("src/static/js/profile_fx.js", encoding="utf-8").read()

    for key, theme in PROFILE_THEMES.items():
        assert theme["interaction"], key
        assert f"{key}:" in js, f"{key} has no effect in profile_fx.js"

    css = open("src/static/css/profile.css", encoding="utf-8").read()

    for key in PROFILE_THEMES:
        if key != DEFAULT_THEME:
            assert f'[data-theme="{key}"]' in css, f"{key} has no colours"


def test_theme_for_ignores_non_patrons_and_unknown_keys(app):
    free = make_user("free")
    free.profile_theme = "neon"
    patron = make_user("pat", patron=True)

    assert theme_for(free) is None
    assert theme_for(patron) == DEFAULT_THEME

    patron.profile_theme = "not-a-theme"
    assert theme_for(patron) == DEFAULT_THEME

    patron.profile_theme = "rain"
    assert theme_for(patron) == "rain"


def test_patron_can_save_every_template(app, client):
    patron = make_user("pat", patron=True)
    login(client, patron)

    for key in PROFILE_THEMES:
        response = client.post(
            "/profile/edit", data=profile_form(profile_theme=key)
        )
        assert response.status_code == 302, key

        db.session.refresh(patron)
        expected = None if key == DEFAULT_THEME else key
        assert patron.profile_theme == expected

    client.post("/profile/edit", data=profile_form(profile_theme="rain"))
    page = client.get("/u/pat").get_data(as_text=True)

    assert 'data-theme="rain"' in page
    assert "profile_fx.js" in page


def test_non_patron_cannot_save_a_template(app, client):
    free = make_user("free")
    login(client, free)

    client.post("/profile/edit", data=profile_form(profile_theme="neon"))
    db.session.refresh(free)

    assert free.profile_theme is None

    page = client.get("/u/free").get_data(as_text=True)

    assert "data-theme=" not in page
    assert "profile_fx.js" not in page


def test_invalid_template_is_ignored_for_patrons(app, client):
    patron = make_user("pat", patron=True)
    patron.profile_theme = "gold"
    db.session.commit()
    login(client, patron)

    client.post("/profile/edit", data=profile_form(profile_theme="<script>"))
    db.session.refresh(patron)

    assert patron.profile_theme == "gold"


def test_edit_page_shows_picker_and_preview_for_everyone(app, client):
    free = make_user("free")
    login(client, free)

    page = client.get("/u/free/templates").get_data(as_text=True)

    assert "theme-picker" in page
    assert 'id="theme-preview"' in page
    assert "Preview only" in page
    assert 'data-patron="false"' in page
    assert page.count('name="profile_theme"') == len(PROFILE_THEMES)
    assert page.count("disabled") >= len(PROFILE_THEMES)


def test_patron_edit_page_has_enabled_radios(app, client):
    patron = make_user("pat", patron=True)
    patron.profile_theme = "stars"
    db.session.commit()
    login(client, patron)

    page = client.get("/u/pat/templates").get_data(as_text=True)

    assert 'data-patron="true"' in page
    assert "Preview only" not in page
    assert 'value="stars"\n                           checked' in page


# ----------------------------------------------------------------- mute


def test_muted_user_gets_no_new_notifications(app):
    user = make_user("quiet")
    movie = make_movie(1, "Quiet Film")

    user.notifications_muted = True
    db.session.commit()

    assert NotificationService.create(user.id, movie, "released", "Hi") is None

    user.notifications_muted = False
    db.session.commit()

    assert NotificationService.create(user.id, movie, "released", "Hi") is not None


def test_mute_hides_unread_count_and_blocks_follow_alerts(app):
    user = make_user("quiet")
    other = make_user("other")
    movie = make_movie(2, "Film")

    db.session.add(Notification(
        user_id=user.id, movie_id=movie.id,
        notification_type="released", message="x",
    ))
    db.session.commit()

    assert NotificationService.unread_count(user.id) == 1

    user.notifications_muted = True
    db.session.commit()

    assert NotificationService.unread_count(user.id) == 0
    assert NotificationService.notify_follow(other, user) is None


def test_mute_endpoint_toggles_and_validates(app, client):
    user = make_user("quiet")
    login(client, user)

    assert client.post("/notifications/mute", json={"muted": "yes"}).status_code == 400

    response = client.post("/notifications/mute", json={"muted": True})
    assert response.status_code == 200
    assert response.get_json()["muted"] is True

    db.session.refresh(user)
    assert user.notifications_muted is True

    page = client.get("/notifications/").get_data(as_text=True)
    assert "Notifications muted" in page

    client.post("/notifications/mute", json={"muted": False})
    db.session.refresh(user)
    assert user.notifications_muted is False


def test_mute_requires_login(client):
    assert client.post("/notifications/mute", json={"muted": True}).status_code == 302


# ------------------------------------------------------------- activity


def test_activity_feed_shows_followed_users_only(app, client):
    me = make_user("me")
    friend = make_user("friend")
    stranger = make_user("stranger")
    movie = make_movie(10, "Friendly Film")
    other = make_movie(11, "Stranger Film")

    me.following.append(friend)
    db.session.add_all([
        Rating(user_id=friend.id, movie_id=movie.id, score=8.5),
        Rating(user_id=stranger.id, movie_id=other.id, score=3.0),
    ])
    db.session.commit()
    login(client, me)

    page = client.get("/activity/").get_data(as_text=True)

    assert "Friendly Film" in page
    assert "Stranger Film" not in page

    everyone = client.get("/activity/?scope=everyone").get_data(as_text=True)

    assert "Friendly Film" in everyone and "Stranger Film" in everyone


def test_activity_feed_covers_every_kind_and_skips_deleted(app):
    me = make_user("me")
    friend = make_user("friend")
    movie = make_movie(20, "Mixed Film")

    me.following.append(friend)
    db.session.add_all([
        Rating(user_id=friend.id, movie_id=movie.id, score=7.0),
        DiaryEntry(user_id=friend.id, movie_id=movie.id, watched_on=date.today()),
        Comment(user_id=friend.id, movie_id=movie.id, body="visible"),
        Comment(
            user_id=friend.id, movie_id=movie.id, body="gone",
            deleted_at=datetime.now(timezone.utc),
        ),
        MovieLike(user_id=friend.id, movie_id=movie.id),
    ])
    db.session.commit()

    kinds = {e["kind"] for e in get_feed(me)["events"]}
    bodies = [e.get("body") for e in get_feed(me)["events"]]

    assert kinds == {"rating", "diary", "comment", "like"}
    assert "gone" not in bodies


def test_activity_feed_paginates_and_handles_empty(app, client):
    me = make_user("me")
    friend = make_user("friend")
    me.following.append(friend)
    db.session.commit()

    assert get_feed(me)["events"] == []
    assert get_feed(make_user("lonely"))["following"] == 0

    for i in range(25):
        movie = make_movie(100 + i, f"Film {i}")
        db.session.add(Rating(user_id=friend.id, movie_id=movie.id, score=5.0))
    db.session.commit()

    first = get_feed(me, page=1)
    second = get_feed(me, page=2)

    assert len(first["events"]) == 20 and first["has_more"]
    assert len(second["events"]) == 5 and not second["has_more"]


def test_activity_requires_login_and_escapes_text(app, client):
    assert client.get("/activity/").status_code == 302

    me = make_user("me")
    friend = make_user("friend")
    movie = make_movie(30, "Safe")
    me.following.append(friend)
    db.session.add(Comment(
        user_id=friend.id, movie_id=movie.id, body="<script>alert(1)</script>"
    ))
    db.session.commit()
    login(client, me)

    page = client.get("/activity/").get_data(as_text=True)

    assert "<script>alert(1)</script>" not in page


def test_time_ago():
    now = datetime(2026, 1, 10, tzinfo=timezone.utc)

    assert time_ago(now - timedelta(seconds=5), now) == "just now"
    assert time_ago(now - timedelta(minutes=5), now) == "5m ago"
    assert time_ago(now - timedelta(hours=3), now) == "3h ago"
    assert time_ago(now - timedelta(days=2), now) == "2d ago"
    assert time_ago(now - timedelta(days=30), now) == "11 Dec 2025"


# ------------------------------------------------------ profile comments


def test_comments_tab_lists_only_own_visible_comments(app, client):
    author = make_user("author")
    other = make_user("other")
    movie = make_movie(40, "Talked About")

    db.session.add_all([
        Rating(user_id=author.id, movie_id=movie.id, score=9.0),
        Comment(user_id=author.id, movie_id=movie.id, body="my take"),
        Comment(user_id=other.id, movie_id=movie.id, body="not mine"),
        Comment(
            user_id=author.id, movie_id=movie.id, body="deleted one",
            deleted_at=datetime.now(timezone.utc),
        ),
        Comment(
            user_id=author.id, movie_id=movie.id, body="big spoiler",
            has_spoiler=True,
        ),
    ])
    db.session.commit()

    page = client.get("/u/author/comments").get_data(as_text=True)

    assert "my take" in page
    assert "not mine" not in page
    assert "deleted one" not in page
    assert "Talked About" in page
    assert "★ 9.0" in page
    assert "Contains spoilers" in page
    assert "Comments</a>" in page


def test_comments_tab_empty_state_and_404(app, client):
    make_user("quiet")

    page = client.get("/u/quiet/comments").get_data(as_text=True)

    assert "No comments yet" in page
    assert client.get("/u/nobody/comments").status_code == 404


def test_comments_tab_shows_reply_context(app, client):
    a = make_user("alice")
    b = make_user("bob")
    movie = make_movie(41, "Thread")
    parent = Comment(user_id=a.id, movie_id=movie.id, body="root")
    db.session.add(parent)
    db.session.commit()
    db.session.add(Comment(
        user_id=b.id, movie_id=movie.id, body="answer", parent_id=parent.id
    ))
    db.session.commit()

    page = client.get("/u/bob/comments").get_data(as_text=True)

    assert "Replying to" in page and "@alice" in page


def test_comments_tab_paginates(app, client):
    user = make_user("chatty")
    movie = make_movie(42, "Many")

    for i in range(23):
        db.session.add(Comment(user_id=user.id, movie_id=movie.id, body=f"c{i}"))
    db.session.commit()

    assert "Page 1 of 2" in client.get("/u/chatty/comments").get_data(as_text=True)
    assert "Page 2 of 2" in client.get("/u/chatty/comments?page=2").get_data(as_text=True)


# --------------------------------------------------------- top 5 + links


def test_top5_cards_open_the_movie_modal(app, client):
    user = make_user("fan")
    user.top_movies = [
        {"tmdb_id": 550, "title": "Fight Club", "poster_path": "/a.jpg"},
        "Old Text Entry",
    ]
    db.session.commit()

    page = client.get("/u/fan").get_data(as_text=True)

    assert 'data-movie-id="550"' in page
    assert "data-open-movie" in page
    # text-only legacy entries have nothing to open
    assert page.count("data-open-movie") == 1


def test_movie_links_cover_the_requested_sites():
    links = build_movie_links(
        "Fight Club", year=1999, tmdb_id=550, imdb_id="tt0137523",
        hdfilmcehennemi_url="https://hd.example",
    )
    by_key = {link["key"]: link["url"] for link in links}

    assert by_key["imdb"] == "https://www.imdb.com/title/tt0137523/"
    assert "kinopoisk.ru" in by_key["kinopoisk"]
    assert "netflix.com/search?q=Fight+Club" in by_key["netflix"]
    assert by_key["hdfilmcehennemi"] == "https://hd.example/?s=Fight+Club"
    assert "letterboxd.com/tmdb/550" in by_key["letterboxd"]


def test_movie_links_fallbacks_and_escaping():
    links = build_movie_links("A & B <x>", hdfilmcehennemi_url="")
    keys = {link["key"] for link in links}
    by_key = {link["key"]: link["url"] for link in links}

    assert "hdfilmcehennemi" not in keys
    assert "imdb.com/find" in by_key["imdb"]
    assert "<" not in by_key["netflix"] and " " not in by_key["netflix"]
    assert build_movie_links("   ") == []


def test_links_endpoint(client):
    ok = client.get("/movies/links?title=Attack+on+Titan&year=2013")

    assert ok.status_code == 200
    keys = {link["key"] for link in ok.get_json()["links"]}
    assert {"imdb", "kinopoisk", "netflix", "hdfilmcehennemi"} <= keys

    assert client.get("/movies/links").status_code == 400


def test_home_page_has_clickable_hero_button(client):
    page = client.get("/").get_data(as_text=True)

    assert 'id="hero-details-btn"' in page
