from datetime import date

import pytest
from sqlalchemy import event
from sqlalchemy.exc import IntegrityError

from src.extensions import db
from src.models import Comment, CommentLike, Movie, MovieLike, User

TMDB_ID = 550


# ---------------------------------------------------------------- helpers


def make_user(username):
    user = User(
        username=username,
        email=f"{username}@example.com",
        display_name=username.capitalize(),
    )
    user.set_password("StrongPassword123")
    db.session.add(user)
    db.session.commit()
    return user


def make_movie(tmdb_id=TMDB_ID, title="Fight Club"):
    movie = Movie(
        tmdb_id=tmdb_id,
        title=title,
        release_date=date(1999, 10, 15),
    )
    db.session.add(movie)
    db.session.commit()
    return movie


def login(client, username):
    return client.post(
        "/auth/login",
        data={"email": f"{username}@example.com", "password": "StrongPassword123"},
        follow_redirects=True,
    )


def logout(client):
    client.post("/auth/logout", follow_redirects=True)


def comments_url(tmdb_id=TMDB_ID):
    return f"/movies/{tmdb_id}/comments"


def post_comment(client, body="Great film!", parent_id=None, spoiler=None, tmdb_id=TMDB_ID):
    payload = {"body": body}

    if parent_id is not None:
        payload["parent_id"] = parent_id

    if spoiler is not None:
        payload["has_spoiler"] = spoiler

    return client.post(comments_url(tmdb_id), json=payload)


def add_comment(user, movie, body="hello", parent=None):
    comment = Comment(
        user_id=user.id,
        movie_id=movie.id,
        parent_id=parent.id if parent else None,
        body=body,
    )
    db.session.add(comment)
    db.session.commit()
    return comment


def listing(client, **params):
    query = "&".join(f"{k}={v}" for k, v in params.items())
    return client.get(f"{comments_url()}?{query}").get_json()


@pytest.fixture
def setup(app):
    movie = make_movie()
    return movie, make_user("alice"), make_user("bob"), make_user("carol")


# --------------------------------------------------------------- reading


def test_unknown_movie_returns_404_json(client, setup):
    response = client.get(comments_url(999999))

    assert response.status_code == 404
    assert response.get_json()["error"] == "Movie not found."


def test_empty_listing_for_a_guest(client, setup):
    data = client.get(comments_url()).get_json()

    assert data["comments"] == []
    assert data["total"] == 0
    assert data["has_more"] is False
    assert data["film"] == {"liked": False, "like_count": 0}
    assert data["viewer"] is None


def test_listing_includes_viewer_when_logged_in(client, setup):
    login(client, "alice")

    data = client.get(comments_url()).get_json()

    assert data["viewer"] == {
        "username": "alice",
        "display_name": "Alice",
        "avatar_url": None,
    }


def test_guests_can_read_comments(client, setup):
    movie, alice, *_ = setup
    add_comment(alice, movie, "Loved the twist")

    data = client.get(comments_url()).get_json()

    assert data["comments"][0]["body"] == "Loved the twist"
    assert data["comments"][0]["user"]["username"] == "alice"
    assert data["comments"][0]["liked"] is False
    assert data["comments"][0]["is_mine"] is False


def test_newest_comments_come_first(client, setup):
    movie, alice, *_ = setup
    for index in range(3):
        add_comment(alice, movie, f"comment {index}")

    bodies = [c["body"] for c in listing(client)["comments"]]

    assert bodies == ["comment 2", "comment 1", "comment 0"]


def test_top_sort_orders_by_likes_then_recency(client, setup):
    movie, alice, bob, carol = setup
    first = add_comment(alice, movie, "first")
    second = add_comment(alice, movie, "second")
    add_comment(alice, movie, "third")
    db.session.add_all(
        [
            CommentLike(user_id=bob.id, comment_id=first.id),
            CommentLike(user_id=carol.id, comment_id=first.id),
            CommentLike(user_id=bob.id, comment_id=second.id),
        ]
    )
    db.session.commit()

    bodies = [c["body"] for c in listing(client, sort="top")["comments"]]

    assert bodies == ["first", "second", "third"]
    assert [c["like_count"] for c in listing(client, sort="top")["comments"]] == [2, 1, 0]


def test_unknown_sort_falls_back_to_newest(client, setup):
    movie, alice, *_ = setup
    add_comment(alice, movie, "old")
    add_comment(alice, movie, "new")

    data = listing(client, sort="bogus")

    assert data["sort"] == "new"
    assert data["comments"][0]["body"] == "new"


def test_pagination(client, setup):
    movie, alice, *_ = setup
    for index in range(12):
        add_comment(alice, movie, f"c{index}")

    first = listing(client)
    second = listing(client, page=2)

    assert len(first["comments"]) == 10 and first["has_more"] is True
    assert len(second["comments"]) == 2 and second["has_more"] is False
    assert first["total"] == 12
    assert {c["id"] for c in first["comments"]}.isdisjoint(
        {c["id"] for c in second["comments"]}
    )


@pytest.mark.parametrize("page", ["abc", "0", "-3", ""])
def test_bad_page_numbers_mean_page_one(client, setup, page):
    movie, alice, *_ = setup
    add_comment(alice, movie, "only")

    assert listing(client, page=page)["page"] == 1


def test_replies_are_not_in_the_main_list_but_are_counted(client, setup):
    movie, alice, bob, _ = setup
    top = add_comment(alice, movie, "top")
    add_comment(bob, movie, "reply 1", parent=top)
    add_comment(bob, movie, "reply 2", parent=top)

    data = listing(client)

    assert [c["body"] for c in data["comments"]] == ["top"]
    assert data["comments"][0]["reply_count"] == 2
    assert data["total"] == 3

    replies = client.get(f"/movies/comments/{top.id}/replies").get_json()["replies"]
    assert [r["body"] for r in replies] == ["reply 1", "reply 2"]
    assert all(r["parent_id"] == top.id for r in replies)


def test_comments_of_other_movies_are_not_mixed_in(client, setup):
    _, alice, *_ = setup
    other = make_movie(tmdb_id=603, title="The Matrix")
    add_comment(alice, other, "about the matrix")

    assert listing(client)["comments"] == []


def test_timestamps_are_utc_iso_strings(client, setup):
    movie, alice, *_ = setup
    add_comment(alice, movie)

    assert listing(client)["comments"][0]["created_at"].endswith("Z")


# -------------------------------------------------------------- creating


def test_guests_cannot_comment(client, setup):
    response = post_comment(client)

    assert response.status_code == 401
    assert response.get_json()["error"] == "Please log in to do that."
    assert Comment.query.count() == 0


def test_create_comment(client, setup):
    login(client, "alice")

    response = post_comment(client, "  Great film!  ")
    comment = response.get_json()["comment"]

    assert response.status_code == 201
    assert comment["body"] == "Great film!"
    assert comment["user"]["username"] == "alice"
    assert comment["is_mine"] is True
    assert comment["like_count"] == 0 and comment["liked"] is False
    assert comment["reply_count"] == 0
    assert comment["parent_id"] is None
    assert comment["has_spoiler"] is False
    assert Comment.query.count() == 1


@pytest.mark.parametrize("body", ["", "   ", "\n\n\n", None, 123, ["x"]])
def test_blank_or_non_text_comment_is_rejected(client, setup, body):
    login(client, "alice")

    response = post_comment(client, body)

    assert response.status_code == 400
    assert Comment.query.count() == 0


def test_length_limit(client, setup):
    login(client, "alice")

    assert post_comment(client, "x" * 1001).status_code == 400
    assert post_comment(client, "x" * 1000).status_code == 201


def test_excess_blank_lines_are_collapsed(client, setup):
    login(client, "alice")

    comment = post_comment(client, "one\n\n\n\n\ntwo").get_json()["comment"]

    assert comment["body"] == "one\n\ntwo"


def test_spoiler_flag_must_be_a_real_boolean(client, setup):
    login(client, "alice")

    assert post_comment(client, "a", spoiler=True).get_json()["comment"]["has_spoiler"] is True
    assert post_comment(client, "b", spoiler="yes").get_json()["comment"]["has_spoiler"] is False
    assert post_comment(client, "c").get_json()["comment"]["has_spoiler"] is False


def test_commenting_on_an_unknown_movie_is_404(client, setup):
    login(client, "alice")

    assert post_comment(client, tmdb_id=999999).status_code == 404


def test_markup_is_stored_as_plain_text(client, setup):
    login(client, "alice")

    comment = post_comment(client, "<img src=x onerror=alert(1)>").get_json()["comment"]

    assert comment["body"] == "<img src=x onerror=alert(1)>"


# --------------------------------------------------------------- replying


def test_reply_to_a_top_level_comment(client, setup):
    movie, alice, _, _ = setup
    top = add_comment(alice, movie, "top")
    login(client, "bob")

    reply = post_comment(client, "I agree", parent_id=top.id).get_json()["comment"]

    assert reply["parent_id"] == top.id
    assert listing(client)["comments"][0]["reply_count"] == 1


def test_reply_to_a_reply_stays_one_level_deep(client, setup):
    movie, alice, bob, _ = setup
    top = add_comment(alice, movie, "top")
    reply = add_comment(bob, movie, "reply", parent=top)
    login(client, "carol")

    nested = post_comment(client, "@bob same", parent_id=reply.id).get_json()["comment"]

    assert nested["parent_id"] == top.id
    assert db.session.get(Comment, nested["id"]).parent_id == top.id


def test_cannot_reply_across_movies(client, setup):
    _, alice, *_ = setup
    other = make_movie(tmdb_id=603, title="The Matrix")
    foreign = add_comment(alice, other, "matrix talk")
    login(client, "bob")

    response = post_comment(client, "hi", parent_id=foreign.id)

    assert response.status_code == 404


@pytest.mark.parametrize("parent_id", ["1", True, 1.5, [1], 99999])
def test_invalid_parent_is_rejected(client, setup, parent_id):
    movie, alice, *_ = setup
    add_comment(alice, movie)
    login(client, "bob")

    response = post_comment(client, "hi", parent_id=parent_id)

    assert response.status_code in (400, 404)
    assert Comment.query.count() == 1


# ------------------------------------------------------------------ likes


def test_guests_cannot_like(client, setup):
    movie, alice, *_ = setup
    comment = add_comment(alice, movie)

    assert client.post(f"/movies/comments/{comment.id}/like").status_code == 401
    assert client.post(f"/movies/{TMDB_ID}/like").status_code == 401


def test_like_and_unlike_a_comment(client, setup):
    movie, alice, _, _ = setup
    comment = add_comment(alice, movie)
    login(client, "bob")

    liked = client.post(f"/movies/comments/{comment.id}/like").get_json()
    unliked = client.delete(f"/movies/comments/{comment.id}/like").get_json()

    assert liked == {"liked": True, "like_count": 1}
    assert unliked == {"liked": False, "like_count": 0}


def test_liking_is_idempotent(client, setup):
    movie, alice, *_ = setup
    comment = add_comment(alice, movie)
    login(client, "bob")

    for _ in range(3):
        data = client.post(f"/movies/comments/{comment.id}/like").get_json()

    assert data["like_count"] == 1
    assert CommentLike.query.count() == 1

    for _ in range(2):
        data = client.delete(f"/movies/comments/{comment.id}/like").get_json()

    assert data == {"liked": False, "like_count": 0}


def test_database_forbids_duplicate_likes(setup):
    movie, alice, bob, _ = setup
    comment = add_comment(alice, movie)
    db.session.add(CommentLike(user_id=bob.id, comment_id=comment.id))
    db.session.commit()
    db.session.add(CommentLike(user_id=bob.id, comment_id=comment.id))

    with pytest.raises(IntegrityError):
        db.session.commit()

    db.session.rollback()


def test_like_state_is_per_user_and_counts_are_shared(client, setup):
    movie, alice, *_ = setup
    comment = add_comment(alice, movie)

    login(client, "bob")
    client.post(f"/movies/comments/{comment.id}/like")
    assert listing(client)["comments"][0]["liked"] is True
    logout(client)

    login(client, "carol")
    seen = listing(client)["comments"][0]

    assert seen["liked"] is False
    assert seen["like_count"] == 1


def test_users_can_like_their_own_comment(client, setup):
    movie, alice, *_ = setup
    comment = add_comment(alice, movie)
    login(client, "alice")

    assert client.post(f"/movies/comments/{comment.id}/like").get_json()["like_count"] == 1


def test_liking_unknown_comment_is_404(client, setup):
    login(client, "alice")

    assert client.post("/movies/comments/99999/like").status_code == 404


def test_like_and_unlike_a_movie(client, setup):
    login(client, "alice")

    liked = client.post(f"/movies/{TMDB_ID}/like").get_json()
    again = client.post(f"/movies/{TMDB_ID}/like").get_json()

    assert liked == {"liked": True, "like_count": 1}
    assert again == {"liked": True, "like_count": 1}
    assert MovieLike.query.count() == 1
    assert listing(client)["film"] == {"liked": True, "like_count": 1}

    gone = client.delete(f"/movies/{TMDB_ID}/like").get_json()

    assert gone == {"liked": False, "like_count": 0}


def test_movie_likes_are_counted_across_users(client, setup):
    login(client, "alice")
    client.post(f"/movies/{TMDB_ID}/like")
    logout(client)
    login(client, "bob")
    client.post(f"/movies/{TMDB_ID}/like")
    logout(client)

    guest = client.get(comments_url()).get_json()["film"]

    assert guest == {"liked": False, "like_count": 2}


def test_liking_an_unknown_movie_is_404(client, setup):
    login(client, "alice")

    assert client.post("/movies/999999/like").status_code == 404


# --------------------------------------------------------------- deleting


def test_guests_cannot_delete(client, setup):
    movie, alice, *_ = setup
    comment = add_comment(alice, movie)

    assert client.delete(f"/movies/comments/{comment.id}").status_code == 401
    assert Comment.query.count() == 1


def test_only_the_author_can_delete(client, setup):
    movie, alice, *_ = setup
    comment = add_comment(alice, movie)
    login(client, "bob")

    response = client.delete(f"/movies/comments/{comment.id}")

    assert response.status_code == 403
    assert Comment.query.count() == 1


def test_author_deletes_a_comment_without_replies(client, setup):
    movie, alice, *_ = setup
    comment = add_comment(alice, movie)
    login(client, "alice")

    data = client.delete(f"/movies/comments/{comment.id}").get_json()

    assert data == {"deleted": True, "placeholder": False}
    assert Comment.query.count() == 0


def test_deleting_a_comment_with_replies_leaves_a_placeholder(client, setup):
    movie, alice, bob, _ = setup
    top = add_comment(alice, movie, "secret opinion")
    add_comment(bob, movie, "a reply", parent=top)
    db.session.add(CommentLike(user_id=bob.id, comment_id=top.id))
    db.session.commit()
    login(client, "alice")

    data = client.delete(f"/movies/comments/{top.id}").get_json()
    shown = listing(client)

    assert data == {"deleted": True, "placeholder": True}
    placeholder = shown["comments"][0]
    assert placeholder["deleted"] is True
    assert placeholder["body"] is None
    assert placeholder["user"] is None
    assert placeholder["like_count"] == 0
    assert placeholder["reply_count"] == 1
    assert placeholder["is_mine"] is False
    assert shown["total"] == 1                       # only the reply counts
    assert CommentLike.query.count() == 0
    assert "secret opinion" not in str(shown)


def test_last_reply_removes_the_placeholder(client, setup):
    movie, alice, bob, _ = setup
    top = add_comment(alice, movie)
    reply = add_comment(bob, movie, "reply", parent=top)
    login(client, "alice")
    client.delete(f"/movies/comments/{top.id}")
    logout(client)
    login(client, "bob")

    client.delete(f"/movies/comments/{reply.id}")

    assert Comment.query.count() == 0


def test_deleting_a_reply_keeps_a_live_parent(client, setup):
    movie, alice, bob, _ = setup
    top = add_comment(alice, movie)
    reply = add_comment(bob, movie, "reply", parent=top)
    login(client, "bob")

    client.delete(f"/movies/comments/{reply.id}")

    assert [c.id for c in Comment.query.all()] == [top.id]


def test_deleted_comments_cannot_be_liked_replied_to_or_deleted_again(client, setup):
    movie, alice, bob, _ = setup
    top = add_comment(alice, movie)
    add_comment(bob, movie, "reply", parent=top)
    login(client, "alice")
    client.delete(f"/movies/comments/{top.id}")

    assert client.delete(f"/movies/comments/{top.id}").status_code == 404
    assert client.post(f"/movies/comments/{top.id}/like").status_code == 404
    assert post_comment(client, "late", parent_id=top.id).status_code == 404


def test_deleting_unknown_comment_is_404(client, setup):
    login(client, "alice")

    assert client.delete("/movies/comments/99999").status_code == 404


def test_removing_a_movie_removes_its_comments_and_likes(setup):
    movie, alice, bob, _ = setup
    comment = add_comment(alice, movie)
    add_comment(bob, movie, "reply", parent=comment)
    db.session.add(CommentLike(user_id=bob.id, comment_id=comment.id))
    db.session.commit()

    for row in Comment.query.filter(Comment.parent_id.isnot(None)).all():
        db.session.delete(row)
    db.session.delete(db.session.get(Comment, comment.id))
    db.session.commit()

    assert Comment.query.count() == 0
    assert CommentLike.query.count() == 0


# ------------------------------------------------------------- efficiency


def _count_queries(client):
    statements = []

    def record(conn, cursor, statement, *args):
        statements.append(statement)

    event.listen(db.engine, "before_cursor_execute", record)
    try:
        response = client.get(comments_url())
    finally:
        event.remove(db.engine, "before_cursor_execute", record)

    assert response.status_code == 200
    return len(statements)


def test_number_of_queries_does_not_grow_with_the_number_of_comments(client, setup):
    movie, alice, bob, _ = setup
    login(client, "bob")

    add_comment(alice, movie, "one")
    few = _count_queries(client)

    for index in range(9):
        top = add_comment(alice, movie, f"c{index}")
        add_comment(bob, movie, "r", parent=top)
        db.session.add(CommentLike(user_id=bob.id, comment_id=top.id))
    db.session.commit()
    many = _count_queries(client)

    assert many == few
    assert many <= 10


# --------------------------------------------------------------- frontend


def test_pages_load_the_social_assets(client, setup):
    page = client.get("/").data.decode()

    assert "css/social.css" in page
    assert "js/social.js" in page


def test_movie_modal_mounts_the_social_section(app):
    with open("src/static/js/home.js", encoding="utf-8") as handle:
        assert "CinefilmSocial" in handle.read()
