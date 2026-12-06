from datetime import date, timedelta

import pytest
from flask import g

from src.extensions import db
from src.models import DiaryEntry, Movie, Notification, Rating, User, WatchlistEntry
from src.services import notification_service as svc
from src.services.notification_service import NotificationService


def make_user(name):
    user = User(username=name, email=f"{name}@example.com")
    user.set_password("Password123")
    db.session.add(user)
    db.session.commit()
    return user


def make_movie(tmdb_id, title="Film", release=None):
    movie = Movie(tmdb_id=tmdb_id, title=title, release_date=release)
    db.session.add(movie)
    db.session.commit()
    return movie


def login(client, user):
    # Flask-Login caches the user on ``g``; the fixtures share one app
    # context, so forget whoever was loaded before.
    g.pop("_login_user", None)

    with client.session_transaction() as session:
        session["_user_id"] = str(user.id)
        session["_fresh"] = True


@pytest.fixture
def mailbox(app, monkeypatch):
    """Configure email and capture what would be sent."""
    app.config.update(BREVO_API_KEY="key", MAIL_DEFAULT_SENDER="a@b.c")
    sent = []

    def fake(recipient, subject, body, html=None):
        sent.append({"to": recipient, "subject": subject, "html": html})
        return True

    monkeypatch.setattr(svc, "send_email", fake)
    return sent


# ---------------- diary ----------------

def test_diary_entry_defaults_to_today_and_first_watch(client, app):
    user, movie = make_user("d1"), make_movie(1)
    login(client, user)

    response = client.post("/movies/1/diary", json={})

    assert response.status_code == 201
    entry = DiaryEntry.query.one()
    assert entry.watched_on == date.today()
    assert entry.is_rewatch is False


def test_second_watch_is_marked_as_rewatch_automatically(client, app):
    user, movie = make_user("d2"), make_movie(2)
    login(client, user)

    client.post("/movies/2/diary", json={"watched_on": "2024-01-01"})
    response = client.post("/movies/2/diary", json={"watched_on": "2025-06-01"})

    assert response.get_json()["diary"]["count"] == 2
    entries = DiaryEntry.query.order_by(DiaryEntry.watched_on).all()
    assert [e.is_rewatch for e in entries] == [False, True]


def test_explicit_rewatch_flag_is_respected(client, app):
    user, movie = make_user("d3"), make_movie(3)
    login(client, user)

    client.post("/movies/3/diary", json={"is_rewatch": True})

    assert DiaryEntry.query.one().is_rewatch is True


def test_diary_rejects_future_and_invalid_dates_and_duplicates(client, app):
    user, movie = make_user("d4"), make_movie(4)
    login(client, user)

    future = (date.today() + timedelta(days=30)).isoformat()
    assert client.post("/movies/4/diary", json={"watched_on": future}).status_code == 400
    assert client.post("/movies/4/diary", json={"watched_on": "nope"}).status_code == 400
    assert client.post("/movies/4/diary", json={"watched_on": "2024-02-02"}).status_code == 201
    assert client.post("/movies/4/diary", json={"watched_on": "2024-02-02"}).status_code == 409


def test_diary_requires_login_and_known_movie(client, app):
    assert client.post("/movies/5/diary", json={}).status_code in (302, 401)

    login(client, make_user("d5"))
    assert client.post("/movies/999/diary", json={}).status_code == 404


def test_user_can_only_delete_own_diary_entries(client, app):
    owner, other = make_user("own"), make_user("oth")
    movie = make_movie(6)
    entry = DiaryEntry(user_id=owner.id, movie_id=movie.id)
    db.session.add(entry)
    db.session.commit()

    login(client, other)
    assert client.delete(f"/movies/diary/{entry.id}").status_code == 404

    login(client, owner)
    assert client.delete(f"/movies/diary/{entry.id}").status_code == 200
    assert DiaryEntry.query.count() == 0


# ---------------- films & diary pages ----------------

def test_films_page_lists_rated_and_logged_films(client, app):
    user = make_user("cinephile")
    rated, logged = make_movie(10, "Rated Film"), make_movie(11, "Logged Film")
    db.session.add_all([
        Rating(user_id=user.id, movie_id=rated.id, score=8.5),
        DiaryEntry(user_id=user.id, movie_id=logged.id),
        DiaryEntry(user_id=user.id, movie_id=logged.id, watched_on=date(2020, 1, 1), is_rewatch=True),
    ])
    db.session.commit()

    page = client.get("/u/cinephile/films").get_data(as_text=True)

    assert "Rated Film" in page and "Logged Film" in page
    assert "8.5" in page
    assert "↻ 2" in page


def test_films_sorting_and_unknown_sort_fallback(client, app):
    user = make_user("sorter")
    for n, score in ((20, 3.0), (21, 9.0)):
        movie = make_movie(n, f"Movie{n}")
        db.session.add(Rating(user_id=user.id, movie_id=movie.id, score=score))
    db.session.commit()

    page = client.get("/u/sorter/films?sort=highest").get_data(as_text=True)
    assert page.index("Movie21") < page.index("Movie20")
    assert client.get("/u/sorter/films?sort=bogus").status_code == 200


def test_diary_page_groups_by_month_and_shows_rewatch(client, app):
    user = make_user("diarist")
    movie = make_movie(30, "Diary Film")
    db.session.add_all([
        DiaryEntry(user_id=user.id, movie_id=movie.id, watched_on=date(2025, 3, 5)),
        DiaryEntry(user_id=user.id, movie_id=movie.id, watched_on=date(2026, 7, 9), is_rewatch=True),
    ])
    db.session.commit()

    page = client.get("/u/diarist/diary").get_data(as_text=True)

    assert "July 2026" in page and "March 2025" in page
    assert "REWATCH" in page
    assert "March 2025" not in client.get("/u/diarist/diary?year=2026").get_data(as_text=True)


def test_empty_library_pages_render(client, app):
    make_user("newbie")
    assert client.get("/u/newbie/films").status_code == 200
    assert client.get("/u/newbie/diary").status_code == 200
    assert client.get("/u/ghost/films").status_code == 404


# ---------------- follow alerts ----------------

def test_follow_creates_notification_and_email(client, app, mailbox):
    fan, star = make_user("fan"), make_user("star")
    login(client, fan)

    client.post("/u/star/follow")

    note = Notification.query.one()
    assert note.user_id == star.id and note.actor_id == fan.id
    assert note.movie_id is None
    assert "fan started following you" in note.message
    assert note.email_sent_at is not None
    assert mailbox[0]["to"] == "star@example.com"
    assert "fan" in mailbox[0]["html"]


def test_refollowing_does_not_notify_twice(client, app, mailbox):
    fan, _ = make_user("fan2"), make_user("star2")
    login(client, fan)

    client.post("/u/star2/follow")
    client.post("/u/star2/unfollow")
    client.post("/u/star2/follow")

    assert Notification.query.count() == 1
    assert len(mailbox) == 1


def test_follower_notification_shows_on_notifications_page(client, app):
    fan, star = make_user("fan3"), make_user("star3")
    NotificationService.notify_follow(fan, star)

    login(client, star)
    page = client.get("/notifications/").get_data(as_text=True)

    assert "New follower" in page and "/u/fan3" in page


def test_email_failure_never_breaks_follow(client, app, monkeypatch):
    app.config.update(BREVO_API_KEY="key", MAIL_DEFAULT_SENDER="a@b.c")
    monkeypatch.setattr(svc, "send_email", lambda *a, **k: 1 / 0)

    fan, star = make_user("fan4"), make_user("star4")
    login(client, fan)

    response = client.post("/u/star4/follow")

    assert response.status_code == 302
    assert fan.is_following(star)
    assert Notification.query.one().email_sent_at is None


def test_deleting_account_removes_notifications_it_triggered(client, app):
    fan, star = make_user("leaver"), make_user("stays")
    NotificationService.notify_follow(fan, star)

    login(client, fan)
    client.post("/profile/delete", data={"confirm_username": "leaver"})

    assert Notification.query.count() == 0


# ---------------- release alerts ----------------

class FixedDate(date):
    @classmethod
    def today(cls):
        return cls(2026, 12, 20)


def watchlist(user, movie, added):
    entry = WatchlistEntry(user_id=user.id, movie_id=movie.id, added_at=added)
    db.session.add(entry)
    db.session.commit()


def test_missed_release_creates_released_alert_and_email(app, monkeypatch, mailbox):
    from datetime import datetime
    monkeypatch.setattr(svc, "date", FixedDate)

    user = make_user("waiter")
    movie = make_movie(40, "Long Awaited", date(2026, 12, 15))
    watchlist(user, movie, datetime(2026, 11, 1))

    NotificationService.generate_due(user)

    note = Notification.query.one()
    assert note.notification_type == "released"
    assert "is out now" in note.message
    assert mailbox[0]["subject"] == "Long Awaited is out now"


def test_released_alert_skipped_for_films_saved_after_release(app, monkeypatch):
    from datetime import datetime
    monkeypatch.setattr(svc, "date", FixedDate)

    user = make_user("late")
    movie = make_movie(41, "Already Out", date(2026, 12, 15))
    watchlist(user, movie, datetime(2026, 12, 18))

    NotificationService.generate_due(user)

    assert Notification.query.count() == 0


def test_pending_emails_are_sent_once(app, mailbox):
    fan, star = make_user("p1"), make_user("p2")
    app.config.update(BREVO_API_KEY=None)  # email down when it happens
    NotificationService.notify_follow(fan, star)
    assert Notification.query.one().email_sent_at is None

    app.config.update(BREVO_API_KEY="key")
    assert NotificationService.send_pending_emails() == 1
    assert NotificationService.send_pending_emails() == 0
    assert len(mailbox) == 1


def test_email_html_escapes_user_content(app):
    from src.services.email_templates import render_email

    html = render_email(
        preheader="x", eyebrow="e", heading="<script>alert(1)</script>",
        message="m", cta_label="Go", cta_url="https://x.test/?a=1&b=2",
    )

    assert "<script>" not in html
    assert "&lt;script&gt;" in html


# ---------------- removing a rating ----------------

def test_member_can_remove_a_rating_given_by_mistake(client, app):
    user, movie = make_user("oops"), make_movie(70)
    db.session.add(Rating(user_id=user.id, movie_id=movie.id, score=2.0))
    db.session.commit()
    login(client, user)

    assert client.delete("/movies/70/rating").status_code == 200
    assert Rating.query.count() == 0
    assert client.delete("/movies/70/rating").status_code == 404


def test_removing_a_rating_never_touches_other_members(client, app):
    mine, theirs = make_user("me1"), make_user("them1")
    movie = make_movie(71)
    db.session.add(Rating(user_id=theirs.id, movie_id=movie.id, score=9.0))
    db.session.commit()
    login(client, mine)

    assert client.delete("/movies/71/rating").status_code == 404
    assert Rating.query.count() == 1
