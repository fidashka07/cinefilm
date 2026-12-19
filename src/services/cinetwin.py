"""CineTwin uses the existing all-time Taste Match and distinct diary/rated films."""
from dataclasses import dataclass, field

from sqlalchemy import func, select
from sqlalchemy.orm import selectinload

from src.countries import country_details
from src.extensions import db
from src.models import DiaryEntry, Movie, Rating, User
from src.services.taste_match import (
    MIN_RATINGS_FOR_SCORE,
    _build_components,
    _compare_genres,
    _compare_ratings,
    _liked,
    _load_ratings,
    _overall_score,
    genre_key,
)

MIN_CINETWIN_SCORE = 70
CANDIDATE_BATCH_SIZE = 100
HIGHLIGHT_LIMIT = 3


@dataclass
class Connection:
    kind: str
    label: str
    name: str
    strength: float
    detail: str
    image_path: str | None = None
    icon: str = "film"


@dataclass
class Feature:
    name: str
    movie_ids: set = field(default_factory=set)
    photo: str | None = None


def _safe_tmdb_path(path):
    if isinstance(path, str) and path.startswith("/") and not path.startswith("//"):
        return path
    return None


def _watched_movies(user_ids, rated_ids):
    """Load distinct diary or rated movies, with genres in bulk."""
    member_movies = {uid: set(rated_ids[uid]) for uid in user_ids}
    for uid, movie_id in db.session.execute(
        select(DiaryEntry.user_id, DiaryEntry.movie_id)
        .where(DiaryEntry.user_id.in_(user_ids))
        .distinct()
    ):
        member_movies[uid].add(movie_id)
    movie_ids = set().union(*member_movies.values())
    movies = {
        movie.id: movie
        for movie in db.session.scalars(
            select(Movie)
            .where(Movie.id.in_(movie_ids))
            .options(selectinload(Movie.genres))
        )
    }
    return {
        uid: [movies[mid] for mid in sorted(ids) if mid in movies]
        for uid, ids in member_movies.items()
    }


def _features(movies):
    """Count unique films per feature, not repeated diary entries or credits."""
    features = {"genre": {}, "director": {}, "actor": {}}

    def remember(kind, key, name, movie_id, photo):
        if not key or not name:
            return
        entry = features[kind].setdefault(key, Feature(name=name))
        entry.movie_ids.add(movie_id)
        if entry.photo is None:
            entry.photo = _safe_tmdb_path(photo)

    for movie in movies:
        for genre in movie.genres:
            remember("genre", genre_key(genre.name), genre.name,
                     movie.id, movie.poster_path)

        credits = movie.credits_summary
        if not isinstance(credits, dict):
            continue
        for kind, role in (("director", "directors"), ("actor", "cast")):
            for person in credits.get(role) or []:
                if not isinstance(person, dict):
                    continue
                name = person.get("name")
                if isinstance(name, str) and name.strip():
                    name = name.strip()
                    remember(kind, name.casefold(), name,
                             movie.id, person.get("profile_path"))
    return features


def _best_shared_feature(kind, features_a, features_b, total_a, total_b):
    first, second = features_a[kind], features_b[kind]
    common = first.keys() & second.keys()
    if not common:
        return None

    def rank(key):
        count_a = len(first[key].movie_ids)
        count_b = len(second[key].movie_ids)
        return (
            -min(count_a / max(1, total_a), count_b / max(1, total_b)),
            -min(count_a, count_b),
            -(count_a + count_b),
            key,
        )

    key = min(common, key=rank)
    a, b = first[key], second[key]
    count_a, count_b = len(a.movie_ids), len(b.movie_ids)
    strength = min(count_a / max(1, total_a), count_b / max(1, total_b))
    label, icon = {
        "genre": ("Shared genre", "film"),
        "director": ("Shared director", "clapper"),
        "actor": ("Shared actor", "sparkle"),
    }[kind]
    return Connection(
        kind=kind,
        label=label,
        name=a.name,
        strength=strength,
        detail=f"You: {count_a} {'film' if count_a == 1 else 'films'} · Them: {count_b}",
        image_path=a.photo or b.photo,
        icon=icon,
    )


def shared_connections(movies_a, movies_b, ratings_a, ratings_b, genres, agreement):
    """Choose up to three authentic overlaps of different kinds."""
    features_a, features_b = _features(movies_a), _features(movies_b)
    choices = []
    for kind in ("genre", "director", "actor"):
        connection = _best_shared_feature(
            kind, features_a, features_b, len(movies_a), len(movies_b)
        )
        if connection:
            choices.append(connection)

    liked_a, liked_b = _liked(ratings_a), _liked(ratings_b)
    shared_ids = liked_a.keys() & liked_b.keys()
    if shared_ids:
        best_id = min(
            shared_ids,
            key=lambda mid: (
                -min(liked_a[mid][0], liked_b[mid][0]),
                -(liked_a[mid][0] + liked_b[mid][0]),
                liked_a[mid][1].title.casefold(),
                mid,
            ),
        )
        score_a, movie = liked_a[best_id]
        score_b = liked_b[best_id][0]
        choices.append(Connection(
            kind="movie",
            label="A film you both love",
            name=movie.title,
            strength=min(score_a, score_b) / 10,
            detail=f"You: {score_a:g}/10 · Them: {score_b:g}/10",
            image_path=_safe_tmdb_path(movie.poster_path),
            icon="heart",
        ))

    # Profile genre preferences are a fallback when movie genre data is absent.
    if not any(item.kind == "genre" for item in choices) and genres.shared:
        choices.append(Connection(
            kind="genre",
            label="Shared preferred genre",
            name=genres.shared[0],
            strength=genres.jaccard or 0,
            detail="From your shared genre preferences",
            icon="film",
        ))

    # Rating agreement is a useful real fallback when credits are incomplete.
    if len(choices) < HIGHLIGHT_LIMIT and agreement.agreement is not None:
        count = len(agreement.entries)
        choices.append(Connection(
            kind="agreement",
            label="Rating agreement",
            name=f"{round(agreement.agreement * 100)}% similar",
            strength=agreement.agreement,
            detail=f"Across {count} {'film' if count == 1 else 'films'} you both rated",
            icon="sparkle",
        ))

    # Prefer specific creative connections over the generic fallback. Rank
    # other kinds by weaker-member viewing frequency or lower shared rating.
    kind_order = {"genre": 0, "director": 1, "actor": 2, "movie": 3, "agreement": 4}
    choices.sort(
        key=lambda item: (item.kind == "agreement", -item.strength,
                          kind_order[item.kind], item.name.casefold())
    )
    return choices[:HIGHLIGHT_LIMIT]


def find_cinetwin(user):
    """Find the highest qualifying Taste Match, never a guessed or self match."""
    own = _load_ratings([user.id])[user.id]
    if len(own) < MIN_RATINGS_FOR_SCORE:
        return None
    own_liked = _liked(own)

    rated_movie_ids = select(Rating.movie_id).where(Rating.user_id == user.id)
    overlapping_users = (
        select(Rating.user_id)
        .where(Rating.user_id != user.id, Rating.movie_id.in_(rated_movie_ids))
        .distinct()
    )
    eligible_users = (
        select(Rating.user_id)
        .where(Rating.user_id.in_(overlapping_users))
        .group_by(Rating.user_id)
        .having(func.count(Rating.id) >= MIN_RATINGS_FOR_SCORE)
    )

    best = None
    best_key = None
    last_id = 0
    while True:
        members = db.session.scalars(
            select(User)
            .where(User.id.in_(eligible_users), User.id > last_id)
            .order_by(User.id)
            .limit(CANDIDATE_BATCH_SIZE)
        ).all()
        if not members:
            break
        last_id = members[-1].id
        ratings = _load_ratings([member.id for member in members])
        for member in members:
            theirs = ratings[member.id]
            shared = own.keys() & theirs.keys()
            if not shared:
                continue
            their_liked = _liked(theirs)
            genres = _compare_genres(user, member, own_liked, their_liked)
            agreement = _compare_ratings(own, theirs)
            components = _build_components(genres, own_liked, their_liked, agreement)
            score, _reason = _overall_score(components, len(own), len(theirs))
            if score is None or score < MIN_CINETWIN_SCORE:
                continue
            key = (score, len(own_liked.keys() & their_liked.keys()),
                   len(shared), -member.id)
            if best_key is None or key > best_key:
                best_key = key
                best = (member, score, theirs, genres, agreement)

    if best is None:
        return None
    member, score, theirs, genres, agreement = best
    watched = _watched_movies(
        [user.id, member.id],
        {user.id: own.keys(), member.id: theirs.keys()},
    )
    return {
        "username": member.username,
        "avatar_url": member.avatar_url,
        "country": country_details(member.country_code),
        "score": score,
        "connections": shared_connections(
            watched[user.id], watched[member.id], own, theirs, genres, agreement
        ),
    }
