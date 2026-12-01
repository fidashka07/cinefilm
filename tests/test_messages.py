import pytest

from src.extensions import db
from src.models import Message, User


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


def logout(client):
    client.post("/auth/logout", follow_redirects=True)


@pytest.fixture
def users(app):
    return make_user("alice", "Alice A"), make_user("bob", "Bob B")


def test_messages_require_login(client, users):
    for url in ("/messages/", "/messages/bob"):
        response = client.get(url)
        assert response.status_code == 302
        assert "/auth/login" in response.headers["Location"]

    assert client.post("/messages/bob", data={"body": "hi"}).status_code == 302
    assert Message.query.count() == 0


def test_send_message(client, users):
    alice, bob = users
    login(client, "alice")

    response = client.post("/messages/bob", data={"body": "  Hello Bob!  "})

    assert response.status_code == 302
    message = Message.query.one()
    assert message.sender_id == alice.id
    assert message.recipient_id == bob.id
    assert message.body == "Hello Bob!"
    assert message.read_at is None


def test_conversation_shows_both_sides(client, users):
    alice, bob = users
    db.session.add_all(
        [
            Message(sender_id=alice.id, recipient_id=bob.id, body="Hi from Alice"),
            Message(sender_id=bob.id, recipient_id=alice.id, body="Hi from Bob"),
        ]
    )
    db.session.commit()
    login(client, "alice")

    page = client.get("/messages/bob").data

    assert b"Hi from Alice" in page
    assert b"Hi from Bob" in page


def test_opening_conversation_marks_incoming_as_read(client, users):
    alice, bob = users
    db.session.add(Message(sender_id=bob.id, recipient_id=alice.id, body="ping"))
    db.session.commit()
    login(client, "alice")

    client.get("/messages/bob")

    assert Message.query.one().read_at is not None


def test_sender_does_not_mark_own_messages_as_read(client, users):
    alice, bob = users
    db.session.add(Message(sender_id=alice.id, recipient_id=bob.id, body="ping"))
    db.session.commit()
    login(client, "alice")

    client.get("/messages/bob")

    assert Message.query.one().read_at is None


def test_unread_badge_in_navbar(client, users):
    alice, bob = users
    db.session.add_all(
        [
            Message(sender_id=bob.id, recipient_id=alice.id, body="one"),
            Message(sender_id=bob.id, recipient_id=alice.id, body="two"),
        ]
    )
    db.session.commit()
    login(client, "alice")

    page = client.get("/messages/").data

    assert b'<span class="notification-count">2</span>' in page

    client.get("/messages/bob")
    page = client.get("/messages/").data

    assert b'<span class="notification-count">' not in page


def test_inbox_lists_conversations_newest_first_with_unread(client, users):
    alice, bob = users
    carol = make_user("carol")
    db.session.add_all(
        [
            Message(sender_id=bob.id, recipient_id=alice.id, body="old from bob"),
            Message(sender_id=alice.id, recipient_id=carol.id, body="hello carol"),
            Message(sender_id=bob.id, recipient_id=alice.id, body="newest from bob"),
        ]
    )
    db.session.commit()
    login(client, "alice")

    page = client.get("/messages/").data.decode()

    assert "newest from bob" in page
    assert "old from bob" not in page
    assert "You: hello carol" in page
    assert page.index("newest from bob") < page.index("hello carol")


def test_empty_inbox(client, users):
    login(client, "alice")

    page = client.get("/messages/").data

    assert b"No messages yet" in page


def test_cannot_message_yourself(client, users):
    login(client, "alice")

    response = client.post("/messages/alice", data={"body": "note to self"})

    assert response.status_code == 302
    assert Message.query.count() == 0


def test_unknown_user_returns_404(client, users):
    login(client, "alice")

    assert client.get("/messages/nobody").status_code == 404
    assert client.post("/messages/nobody", data={"body": "hi"}).status_code == 404


@pytest.mark.parametrize("body", ["", "   ", "\n\n"])
def test_blank_message_is_rejected(client, users, body):
    login(client, "alice")

    response = client.post("/messages/bob", data={"body": body})

    assert response.status_code == 200
    assert Message.query.count() == 0


def test_too_long_message_is_rejected(client, users):
    login(client, "alice")

    client.post("/messages/bob", data={"body": "x" * 1001})
    assert Message.query.count() == 0

    client.post("/messages/bob", data={"body": "x" * 1000})
    assert Message.query.count() == 1


def test_message_html_is_escaped(client, users):
    alice, bob = users
    db.session.add(
        Message(
            sender_id=bob.id,
            recipient_id=alice.id,
            body="<script>alert(1)</script>",
        )
    )
    db.session.commit()
    login(client, "alice")

    page = client.get("/messages/bob").data

    assert b"<script>alert(1)</script>" not in page
    assert b"&lt;script&gt;" in page


def test_third_user_cannot_see_conversation(client, users):
    alice, bob = users
    make_user("carol")
    db.session.add(
        Message(sender_id=alice.id, recipient_id=bob.id, body="private text")
    )
    db.session.commit()
    login(client, "carol")

    assert b"private text" not in client.get("/messages/alice").data
    assert b"private text" not in client.get("/messages/bob").data
    assert b"private text" not in client.get("/messages/").data


def test_profile_shows_message_button_only_for_others(client, users):
    login(client, "alice")

    assert b"/messages/bob" in client.get("/u/bob").data
    assert b"/messages/alice" not in client.get("/u/alice").data


def test_round_trip_between_two_accounts(client, users):
    login(client, "alice")
    client.post("/messages/bob", data={"body": "ping"})
    logout(client)

    login(client, "bob")
    inbox = client.get("/messages/").data
    assert b"ping" in inbox
    assert b'<span class="notification-count">1</span>' in inbox

    client.get("/messages/alice")
    client.post("/messages/alice", data={"body": "pong"})
    logout(client)

    login(client, "alice")
    page = client.get("/messages/bob").data
    assert b"pong" in page
    assert b"Seen" in page



def test_sending_message_triggers_email_notification(client, users, monkeypatch):
    from src.routes import messages as message_routes

    sent = {}

    def fake_send_email(recipient, subject, body):
        sent.update(recipient=recipient, subject=subject, body=body)
        return True

    monkeypatch.setattr(message_routes, "send_email", fake_send_email)
    login(client, "alice")
    client.post("/messages/bob", data={"body": "Hello from Alice"})

    assert sent["recipient"] == "bob@example.com"
    assert "New message from Alice A" in sent["subject"]
    assert "Hello from Alice" in sent["body"]
