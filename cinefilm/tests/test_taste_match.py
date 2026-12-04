from datetime import date
from itertools import count

import pytest
from sqlalchemy import event

from src.extensions import db
from src.models import (
    DiaryEntry,
    Genre,
    Movie,
    Rating,
    User,
    WatchlistEntry,
)
from src.services import taste_match
from src.services.taste_match import compare_users

_tmdb_ids = count(1000)


# ---------------------------------------------------------------- helpers


def make_user(username, favorite_genres=None, top_movies=None):
    user = User(
        username=username,
        email=f"{username}@example.com",
        display_name=username.capitalize(),
        favorite_genres=favorite_genres or [],
        top_movies=top_movies or [],
    )
    user.set_password("StrongPassword123")
    db.session.add(user)
    db.session.commit()
    return user


def get_genre(name):
    genre = Genre.query.filter_by(name=name).first()

    if genre is None:
        genre = Genre(tmdb_id=next(_tmdb_ids), name=name)
        db.session.add(genre)
        db.session.commit()

    return genre


def make_movie(title, genres=(), poster="/poster.jpg", tmdb_id=None):
    movie = Movie(
        tmdb_id=tmdb_id or next(_tmdb_ids),
        title=title,
        poster_path=poster,
        release_date=date(2010, 7, 16),
        genres=[get_genre(name) for name in genres],
    )
    db.session.add(movie)
    db.session.commit()
    return movie


def rate(user, movie, score):
    db.session.add(Rating(user_id=user.id, movie_id=movie.id, score=score))
    db.session.commit()


def watch(user, movie):
    db.session.add(DiaryEntry(user_id=user.id, movie_id=movie.id))
    db.session.commit()


def login(client, username):
    return client.post(
        "/auth/login",
        data={"email": f"{username}@example.com", "password": "StrongPassword123"},
        follow_redirects=True,
    )


def component(match, key):
    return next(c for c in match.components if c.key == key)


@pytest.fixture
def users(app):
    return make_user("alice"), make_user("bob")


# ------------------------------------------------------------ pure helpers


def test_jaccard_and_dice_handle_empty_sets():
    assert taste_match.jaccard(set(), set()) is None
    assert taste_match.dice(set(), set()) is None
    assert taste_match.jaccard({1, 2, 3}, {2, 3, 4}) == pytest.approx(0.5)
    assert taste_match.dice({1, 2}, {2, 3}) == pytest.approx(0.5)


def test_genre_aliases_are_merged():
    assert taste_match.genre_key("Sci-Fi") == "science fiction"
    assert taste_match.genre_key("  science   FICTION ") == "science fiction"


# ------------------------------------------------------------------ scoring


def test_identical_preferences_score_100(app, users):
    alice, bob = users
    movies = [
        make_movie("Heat", ["Crime", "Thriller"]),
        make_movie("Se7en", ["Crime", "Mystery"]),
        make_movie("Arrival", ["Science Fiction", "Drama"]),
        make_movie("Whiplash", ["Drama", "Music"]),
    ]
    for movie in movies:
        rate(alice, movie, 9.0)
        rate(bob, movie, 9.0)

    match = compare_users(alice, bob)

    assert match.score == 100
    assert component(match, "genres").similarity == 1.0
    assert component(match, "movies").similarity == 1.0
    assert component(match, "ratings").similarity == 1.0
    assert len(match.shared_liked) == 4
    assert match.genres.only_a == [] and match.genres.only_b == []


def test_completely_different_preferences_score_0(app, users):
    alice, bob = users
    for title, genre in (("A1", "Drama"), ("A2", "Romance"), ("A3", "Music")):
        rate(alice, make_movie(title, [genre]), 9.0)
    for title, genre in (("B1", "Horror"), ("B2", "War"), ("B3", "Western")):
        rate(bob, make_movie(title, [genre]), 9.0)

    match = compare_users(alice, bob)

    assert match.score == 0
    assert match.shared_liked == []
    assert match.genres.shared == []
    assert match.genres.jaccard == 0.0
    # Nothing was rated by both, so rating agreement cannot be computed.
    assert component(match, "ratings").similarity is None


def test_partially_overlapping_genres(app):
    alice = make_user(
        "alice", favorite_genres=["Drama", "Thriller", "Sci-Fi", "Mystery"]
    )
    bob = make_user(
        "bob", favorite_genres=["Thriller", "Drama", "Comedy", "Mystery"]
    )
    # Genre-less movies so that only the favorite genres are in play.
    for index in range(3):
        rate(alice, make_movie(f"A{index}"), 8.0)
        rate(bob, make_movie(f"B{index}"), 8.0)

    match = compare_users(alice, bob)

    assert match.genres.shared == ["Drama", "Mystery", "Thriller"]
    assert match.genres.only_a == ["Science Fiction"]
    assert match.genres.only_b == ["Comedy"]
    assert match.genres.union_count == 5
    assert match.genres.jaccard == pytest.approx(3 / 5)
    assert match.genres.percent == 60


def test_genres_come_from_positively_rated_movies_when_enough_data(app, users):
    alice, bob = users
    for index in range(3):
        rate(alice, make_movie(f"A{index}", ["Horror"]), 8.0)
        rate(bob, make_movie(f"B{index}", ["Horror"]), 8.0)
    # Low ratings must not contribute genres.
    rate(alice, make_movie("Meh", ["Comedy"]), 4.0)

    match = compare_users(alice, bob)

    assert match.genres.shared == ["Horror"]
    assert "Comedy" not in match.genres.only_a


def test_favorite_genres_are_the_fallback_with_little_rating_data(app):
    alice = make_user("alice", favorite_genres=["Drama"])
    bob = make_user("bob", favorite_genres=["Drama", "Comedy"])
    rate(alice, make_movie("One", ["Horror"]), 8.0)  # only 1 liked movie

    match = compare_users(alice, bob)

    assert match.genres.shared == ["Drama"]
    assert "Horror" not in match.genres.only_a


def test_empty_favorite_genres_and_no_ratings_do_not_crash(app, users):
    alice, bob = users

    match = compare_users(alice, bob)

    assert match.genres.jaccard is None
    assert match.genres.percent is None
    assert match.genres.union_count == 0


def test_weight_is_redistributed_when_a_metric_is_unavailable(app):
    alice = make_user("alice", favorite_genres=["Drama", "Thriller"])
    bob = make_user("bob", favorite_genres=["Drama", "Thriller"])
    for index in range(3):
        rate(alice, make_movie(f"A{index}"), 8.0)
        rate(bob, make_movie(f"B{index}"), 8.0)

    match = compare_users(alice, bob)

    # genres = 1.0 (50%), movies = 0.0 (35%), ratings unavailable (15%)
    assert component(match, "ratings").similarity is None
    assert match.score == round(0.50 / 0.85 * 100)
    assert match.redistributed is True


# ---------------------------------------------------------- insufficient data


def test_no_activity_gives_no_score(app, users):
    alice, bob = users

    match = compare_users(alice, bob)

    assert match.score is None
    assert match.has_score is False
    assert match.insufficient_reason == "few_ratings"


def test_identical_but_tiny_profiles_never_show_100(app):
    alice = make_user("alice", favorite_genres=["Drama"], top_movies=["Heat"])
    bob = make_user("bob", favorite_genres=["Drama"], top_movies=["Heat"])
    movie = make_movie("Heat", ["Drama"])
    rate(alice, movie, 10.0)
    rate(bob, movie, 10.0)

    match = compare_users(alice, bob)

    assert match.score is None
    assert match.insufficient_reason == "few_ratings"


def test_enough_ratings_but_nothing_comparable(app, users):
    alice, bob = users
    for index in range(3):
        rate(alice, make_movie(f"A{index}"), 3.0)
        rate(bob, make_movie(f"B{index}"), 3.0)

    match = compare_users(alice, bob)

    assert match.score is None
    assert match.insufficient_reason == "few_signals"


def test_cannot_compare_a_user_with_themselves(app, users):
    alice, _ = users

    with pytest.raises(ValueError):
        compare_users(alice, alice)


# ------------------------------------------------------------ shared movies


def test_positive_rating_threshold_is_seven(app, users):
    alice, bob = users
    liked = make_movie("Exactly Seven")
    almost = make_movie("Almost")
    rate(alice, liked, 7.0)
    rate(bob, liked, 7.5)
    rate(alice, almost, 6.5)
    rate(bob, almost, 9.0)

    match = compare_users(alice, bob)

    assert [m.title for m in match.shared_liked] == ["Exactly Seven"]
    assert match.shared_liked[0].score_a == 7.0
    assert match.shared_liked[0].score_b == 7.5
    # "Almost" is liked by bob only, and alice's lower score is still shown.
    assert [m.title for m in match.liked_only_b] == ["Almost"]
    assert match.liked_only_b[0].score_a == 6.5


def test_watchlist_is_not_treated_as_liked(app, users):
    alice, bob = users
    movie = make_movie("Wishlist")
    for user in (alice, bob):
        db.session.add(WatchlistEntry(user_id=user.id, movie_id=movie.id))
    db.session.commit()

    match = compare_users(alice, bob)

    assert match.shared_liked == []
    assert match.shared_watched == []


def test_different_ratings_for_the_same_movies(app, users):
    alice, bob = users
    same = make_movie("Same")
    close = make_movie("Close")
    far = make_movie("Far")
    for movie, a_score, b_score in (
        (same, 8.0, 8.0),
        (close, 9.0, 8.0),
        (far, 9.0, 5.0),
    ):
        rate(alice, movie, a_score)
        rate(bob, movie, b_score)

    match = compare_users(alice, bob)
    ratings = match.ratings

    assert [e.title for e in ratings.entries] == ["Same", "Close", "Far"]
    assert ratings.average_gap == pytest.approx((0 + 1 + 4) / 3)
    assert ratings.agreement == pytest.approx(1 - (5 / 3) / 5)
    assert ratings.similar_count == 2
    assert ratings.different_count == 1
    assert ratings.average_a == pytest.approx(26 / 3)
    assert ratings.average_b == pytest.approx(21 / 3)


def test_rating_agreement_never_goes_below_zero(app, users):
    alice, bob = users
    movie = make_movie("Divisive")
    rate(alice, movie, 10.0)
    rate(bob, movie, 0.5)

    match = compare_users(alice, bob)

    assert match.ratings.agreement == 0.0


# ---------------------------------------------------------------- watched


def test_shared_and_unique_watched_movies(app, users):
    alice, bob = users
    both = make_movie("Both")
    only_alice = make_movie("Only Alice")
    only_bob = make_movie("Only Bob")
    watch(alice, both)
    watch(bob, both)
    watch(alice, only_alice)
    watch(bob, only_bob)

    match = compare_users(alice, bob)

    assert [m.title for m in match.shared_watched] == ["Both"]
    assert [m.title for m in match.watched_only_a] == ["Only Alice"]
    assert [m.title for m in match.watched_only_b] == ["Only Bob"]


def test_duplicate_diary_entries_count_once(app, users):
    alice, bob = users
    movie = make_movie("Rewatched")
    for _ in range(3):
        watch(alice, movie)
    watch(bob, movie)

    match = compare_users(alice, bob)

    assert match.watched_count_a == 1
    assert len(match.shared_watched) == 1


# ------------------------------------------------------------------- top 5


def test_top_movies_in_both_formats(app):
    alice = make_user(
        "alice",
        top_movies=[
            {"tmdb_id": "oops", "title": ""},   # malformed, skipped
            42,                                  # malformed, skipped
            {"tmdb_id": 27205, "title": "Inception", "poster_path": "/i.jpg"},
            {"tmdb_id": 155, "title": "The Dark Knight", "poster_path": "/d.jpg"},
            "Heat",
            {"title": "No Id Movie"},
            {"tmdb_id": 1, "title": "Dune"},
        ],
    )
    bob = make_user(
        "bob",
        top_movies=[
            "  inception ",                      # title match against a dict
            {"tmdb_id": 155, "title": "Dark Knight, The", "poster_path": None},
            {"tmdb_id": 999, "title": "Heat"},   # id only on one side: title match
            "No Id Movie",
            {"tmdb_id": 2, "title": "Dune"},     # different ids: a different movie
        ],
    )

    match = compare_users(alice, bob)

    shared = {entry.title: entry for entry in match.shared_top}
    assert set(shared) == {"Inception", "The Dark Knight", "Heat", "No Id Movie"}
    assert shared["Inception"].poster_path == "/i.jpg"
    assert shared["Inception"].position_a == 1
    assert shared["Inception"].position_b == 1
    assert shared["The Dark Knight"].position_b == 2
    assert len(match.top_a) == 5
    assert [m.shared for m in match.top_a] == [True, True, True, True, False]
    assert [m.shared for m in match.top_b] == [True, True, True, True, False]


def test_top_movies_handles_empty_and_corrupt_values(app):
    alice = make_user("alice")
    bob = make_user("bob")
    bob.top_movies = "not a list"
    db.session.commit()

    match = compare_users(alice, bob)

    assert match.top_a == [] and match.top_b == []
    assert match.shared_top == []


def test_top_movies_are_limited_to_five(app):
    titles = [f"Movie {i}" for i in range(8)]
    alice = make_user("alice", top_movies=titles)
    bob = make_user("bob", top_movies=titles)

    match = compare_users(alice, bob)

    assert len(match.top_a) == 5
    assert len(match.shared_top) == 5


# --------------------------------------------------------------- efficiency


def test_number_of_queries_does_not_grow_with_data(app, users):
    alice, bob = users
    for index in range(25):
        movie = make_movie(f"Movie {index}", ["Drama", "Thriller", f"G{index}"])
        rate(alice, movie, 8.0)
        rate(bob, movie, 7.0 + (index % 3))
        watch(alice, movie)
        watch(bob, movie)

    # Load the users' own columns first so only the comparison is measured.
    for user in (alice, bob):
        _ = (user.id, user.favorite_genres, user.top_movies)

    statements = []

    def record(conn, cursor, statement, *args):
        statements.append(statement)

    event.listen(db.engine, "before_cursor_execute", record)
    try:
        match = compare_users(alice, bob)
    finally:
        event.remove(db.engine, "before_cursor_execute", record)

    assert len(match.shared_liked) == 25
    assert len(statements) <= 6


# ------------------------------------------------------------------- routes


def test_taste_match_requires_login(client, users):
    response = client.get("/u/bob/taste-match")

    assert response.status_code == 302
    assert "/auth/login" in response.headers["Location"]


def test_unknown_user_returns_404(client, users):
    login(client, "alice")

    assert client.get("/u/nobody/taste-match").status_code == 404


def test_self_comparison_redirects_to_own_profile(client, users):
    login(client, "alice")

    response = client.get("/u/alice/taste-match")

    assert response.status_code == 302
    assert response.headers["Location"].endswith("/u/alice")


def test_page_renders_real_results(client, users):
    alice, bob = users
    shared = [
        make_movie("Heat", ["Crime"]),
        make_movie("Se7en", ["Crime", "Mystery"]),
        make_movie("Alien", ["Horror"]),
    ]
    for movie in shared:
        rate(alice, movie, 9.0)
        rate(bob, movie, 8.0)
    rate(alice, make_movie("Only Alice Loves This", ["Drama"]), 9.5)
    watch(alice, shared[0])
    watch(bob, shared[0])
    login(client, "alice")

    response = client.get("/u/bob/taste-match")
    page = response.data.decode()

    assert response.status_code == 200
    assert "Your cinematic" in page
    assert "@bob" in page and "@alice" in page
    assert "Heat" in page and "Se7en" in page
    assert "Both liked" in page
    assert "Only Alice Loves This" in page
    assert 'data-score="' in page
    assert "Rate a few more movies" not in page


def test_page_shows_encouragement_when_there_is_not_enough_activity(client, users):
    login(client, "alice")

    page = client.get("/u/bob/taste-match").data.decode()

    assert "Rate a few more movies" in page
    assert 'data-score="' not in page
    assert "<small>%</small>" not in page


def test_page_escapes_movie_titles(client, users):
    alice, bob = users
    movie = make_movie("<script>alert(1)</script>")
    rate(alice, movie, 9.0)
    rate(bob, movie, 9.0)
    login(client, "alice")

    page = client.get("/u/bob/taste-match").data.decode()

    assert "<script>alert(1)</script>" not in page
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in page


def test_profile_shows_button_only_to_logged_in_visitors_of_others(client, users):
    assert b"/u/bob/taste-match" not in client.get("/u/bob").data

    login(client, "alice")

    assert b"/u/bob/taste-match" in client.get("/u/bob").data
    assert b"/u/alice/taste-match" not in client.get("/u/alice").data
