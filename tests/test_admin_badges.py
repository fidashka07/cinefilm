from src.extensions import db
from src.models import User


def make_user(username, email, **flags):
    user = User(username=username, email=email, **flags)
    user.set_password("Password123!")
    db.session.add(user)
    db.session.commit()
    return user


def login(client, email):
    return client.post(
        "/auth/login",
        data={"email": email, "password": "Password123!"},
        follow_redirects=True,
    )


def test_profile_shows_badges(client, app):
    make_user("pat", "pat@example.com", is_patron=True)
    make_user("boss", "boss@example.com", has_admin_badge=True)
    make_user("plain", "plain@example.com")

    assert b"cf-pat" in client.get("/u/pat").data
    assert b"cf-adm" not in client.get("/u/pat").data
    assert b"cf-adm" in client.get("/u/boss").data

    page = client.get("/u/plain").data
    assert b"cf-pat" not in page and b"cf-adm" not in page


def test_badge_does_not_grant_admin_access(client, app):
    app.config["ADMIN_EMAILS"] = {"boss@example.com"}

    make_user("boss", "boss@example.com")
    make_user("badge", "badge@example.com", has_admin_badge=True)

    login(client, "badge@example.com")
    assert client.get("/admin/").status_code == 403

    client.post("/auth/logout")
    login(client, "boss@example.com")
    assert client.get("/admin/").status_code == 200


def test_admin_can_toggle_badge_and_patron(client, app):
    app.config["ADMIN_EMAILS"] = {"boss@example.com"}

    make_user("boss", "boss@example.com")
    target = make_user("plain", "plain@example.com")

    login(client, "boss@example.com")

    client.post(f"/admin/users/{target.id}/admin")
    db.session.refresh(target)
    assert target.has_admin_badge is True

    client.post(f"/admin/users/{target.id}/admin")
    db.session.refresh(target)
    assert target.has_admin_badge is False

    client.post(f"/admin/users/{target.id}/patron")
    db.session.refresh(target)
    assert target.is_patron is True
