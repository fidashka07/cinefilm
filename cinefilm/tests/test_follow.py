import pytest

from src.extensions import db
from src.models import User


def make_user(username, display_name=None):
    user = User(
        username=username,
        email=f"{username}@example.com",
        display_name=display_name,
    )
    user.set_password("StrongPassword123")
    db.session.add(user)
    db.session.commit()
    return user


def login(client, username):
    return client.post(
        "/auth/login",
        data={"email": f"{username}@example.com", "password": "StrongPassword123"},
        follow_redirects=True,
    )


@pytest.fixture
def two_users(app):
    return make_user("alice", "Alice A"), make_user("bob", "Bob B")


def test_follow_and_unfollow(client, two_users):
    alice, bob = two_users
    login(client, "alice")

    response = client.post("/u/bob/follow")
    assert response.status_code == 302
    assert alice.is_following(bob)
    assert bob.followers_count == 1
    assert alice.following_count == 1

    client.post("/u/bob/unfollow")
    assert not alice.is_following(bob)
    assert bob.followers_count == 0


def test_follow_twice_does_not_duplicate(client, two_users):
    alice, bob = two_users
    login(client, "alice")

    client.post("/u/bob/follow")
    client.post("/u/bob/follow")

    assert bob.followers_count == 1


def test_cannot_follow_yourself(client, two_users):
    alice, _ = two_users
    login(client, "alice")

    client.post("/u/alice/follow")

    assert alice.following_count == 0


def test_follow_requires_login(client, two_users):
    _, bob = two_users

    response = client.post("/u/bob/follow")

    assert response.status_code == 302
    assert "/auth/login" in response.headers["Location"]
    assert bob.followers_count == 0


def test_follow_unknown_user_returns_404(client, two_users):
    login(client, "alice")

    assert client.post("/u/nobody/follow").status_code == 404


def test_follow_redirects_back_to_safe_next(client, two_users):
    login(client, "alice")

    response = client.post("/u/bob/follow", data={"next": "/people?q=bo"})

    assert response.status_code == 302
    assert response.headers["Location"].endswith("/people?q=bo")


def test_follow_ignores_unsafe_next(client, two_users):
    login(client, "alice")

    response = client.post("/u/bob/follow", data={"next": "https://evil.example/"})

    assert response.headers["Location"].endswith("/u/bob")


def test_followers_and_following_pages(client, two_users):
    login(client, "alice")
    client.post("/u/bob/follow")

    assert b"@alice" in client.get("/u/bob/followers").data
    assert b"@bob" in client.get("/u/alice/following").data


def test_people_lists_everyone_but_me(client, two_users):
    login(client, "alice")

    response = client.get("/people")

    assert response.status_code == 200
    assert b"@bob" in response.data
    assert b"@alice" not in response.data
    assert b"+ Follow" in response.data


def test_people_shows_following_state(client, two_users):
    login(client, "alice")
    client.post("/u/bob/follow")

    response = client.get("/people")

    assert b"Following" in response.data
    assert b"+ Follow" not in response.data


def test_people_search_by_username_and_display_name(client, two_users):
    login(client, "alice")
    make_user("carol", "Carol C")

    by_username = client.get("/people?q=bo")
    assert b"@bob" in by_username.data
    assert b"@carol" not in by_username.data

    by_name = client.get("/people?q=carol c")
    assert b"@carol" in by_name.data
    assert b"@bob" not in by_name.data


def test_people_search_treats_wildcards_literally(client, two_users):
    login(client, "alice")

    response = client.get("/people?q=%25")

    assert b"@bob" not in response.data
    assert b"No one found" in response.data


def test_people_is_public_and_asks_guests_to_log_in(client, two_users):
    response = client.get("/people")

    assert response.status_code == 200
    assert b"Log in to follow" in response.data
    assert b"@alice" in response.data and b"@bob" in response.data
