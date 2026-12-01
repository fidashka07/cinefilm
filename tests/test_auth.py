from src.models import User


def test_registration(client):
    response = client.post(
        "/auth/register",
        data={
            "username": "cinema_fan",
            "email": "fan@example.com",
            "password": "StrongPassword123",
            "confirm_password": "StrongPassword123",
        },
        follow_redirects=True,
    )

    assert response.status_code == 200

    user = User.query.filter_by(username="cinema_fan").first()

    assert user is not None
    assert user.email == "fan@example.com"
    assert user.check_password("StrongPassword123")


def test_duplicate_registration(client):
    client.post(
        "/auth/register",
        data={
            "username": "cinema_fan",
            "email": "fan@example.com",
            "password": "StrongPassword123",
            "confirm_password": "StrongPassword123",
        },
    )

    response = client.post(
        "/auth/register",
        data={
            "username": "cinema_fan",
            "email": "another@example.com",
            "password": "StrongPassword123",
            "confirm_password": "StrongPassword123",
        },
    )

    assert response.status_code == 200
    assert b"username is already taken" in response.data


def test_login_and_logout(client):
    client.post(
        "/auth/register",
        data={
            "username": "cinema_fan",
            "email": "fan@example.com",
            "password": "StrongPassword123",
            "confirm_password": "StrongPassword123",
        },
    )

    response = client.post(
        "/auth/login",
        data={
            "email": "fan@example.com",
            "password": "StrongPassword123",
        },
        follow_redirects=True,
    )

    assert response.status_code == 200

    response = client.post("/auth/logout", follow_redirects=True)

    assert response.status_code == 200


def test_invalid_login(client):
    response = client.post(
        "/auth/login",
        data={
            "email": "unknown@example.com",
            "password": "WrongPassword123",
        },
    )

    assert response.status_code == 200
    assert b"Invalid email or password" in response.data


def test_registration_rejects_username_with_spaces(client):
    response = client.post(
        "/auth/register",
        data={
            "username": "cinema fan",
            "email": "space@example.com",
            "password": "StrongPassword123",
            "confirm_password": "StrongPassword123",
        },
    )
    assert response.status_code == 200
    assert b"Username cannot contain spaces" in response.data
    assert User.query.filter_by(email="space@example.com").first() is None


def test_forgot_password_sends_reset_email(app, client, monkeypatch):
    from src.routes import auth as auth_routes

    app.config.update(
        MAIL_SERVER="smtp.example.com",
        MAIL_PORT=587,
        MAIL_USERNAME="test-user",
        MAIL_PASSWORD="test-password",
        MAIL_DEFAULT_SENDER="noreply@example.com",
    )

    client.post(
        "/auth/register",
        data={
            "username": "resetfan",
            "email": "reset@example.com",
            "password": "OldPassword123",
            "confirm_password": "OldPassword123",
        },
    )
    sent = {}

    def fake_send_email(recipient, subject, body):
        sent.update(recipient=recipient, subject=subject, body=body)
        return True

    monkeypatch.setattr(auth_routes, "send_email", fake_send_email)
    response = client.post(
        "/auth/forgot-password",
        data={"email": "reset@example.com"},
        follow_redirects=True,
    )

    assert response.status_code == 200
    assert sent["recipient"] == "reset@example.com"
    assert "/auth/reset-password/" in sent["body"]


def test_password_reset_changes_password(client):
    client.post(
        "/auth/register",
        data={
            "username": "resetfan",
            "email": "reset@example.com",
            "password": "OldPassword123",
            "confirm_password": "OldPassword123",
        },
    )
    from flask import current_app
    from itsdangerous import URLSafeTimedSerializer

    with client.application.app_context():
        user = User.query.filter_by(username="resetfan").first()
        token = URLSafeTimedSerializer(current_app.config["SECRET_KEY"]).dumps(
            {"user_id": user.id, "password_hash": user.password_hash},
            salt="password-reset",
        )

    response = client.post(
        f"/auth/reset-password/{token}",
        data={
            "password": "NewPassword123",
            "confirm_password": "NewPassword123",
        },
        follow_redirects=True,
    )
    assert response.status_code == 200
    user = User.query.filter_by(username="resetfan").first()
    assert user.check_password("NewPassword123")
