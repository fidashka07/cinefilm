"""Taste Match: compares two CINEFILM members using data already in the database.

Everything here is derived from real records (ratings, diary entries, favorite
genres and Top 5 lists). Nothing is hardcoded or invented.

How the overall score (0-100) works
-----------------------------------
Three similarity metrics, each normalised to 0..1, are combined with fixed
weights:

* Genre similarity (50%): Jaccard index of the two genre sets, i.e.
  shared genres / all genres either of you likes.
* Shared favorites (35%): Sorensen-Dice coefficient of the sets of movies each
  of you rated positively (7/10 or higher), i.e. 2 * shared / (yours + theirs).
* Rating agreement (15%): how closely you scored the movies you BOTH rated.
  An average gap of 0 points gives 1.0, a gap of 5 points or more gives 0.0.

If one metric cannot be computed (for example you have not rated any of the
same movies, so there is nothing to compare) its weight is shared out among
the remaining metrics instead of silently counting as zero.

No score is shown unless both members have rated at least
``MIN_RATINGS_FOR_SCORE`` movies and at least two metrics are computable, so
two nearly empty profiles can never produce a misleading "100% match".
"""

from __future__ import annotations

from dataclasses import dataclass, field

from sqlalchemy import select
from sqlalchemy.orm import selectinload

from src.extensions import db
from src.models import DiaryEntry, Movie, Rating

POSITIVE_RATING_THRESHOLD = 7.0
MIN_RATINGS_FOR_SCORE = 3
MIN_LIKED_FOR_RATING_GENRES = 3
SIMILAR_OPINION_GAP = 1.0
DIFFERENT_OPINION_GAP = 3.0
RATING_GAP_LIMIT = 5.0
TOP_MOVIES_LIMIT = 5

WEIGHTS = {"genres": 0.50, "movies": 0.35, "ratings": 0.15}

GENRE_ALIASES = {
    "sci-fi": "science fiction",
    "scifi": "science fiction",
    "sci fi": "science fiction",
    "science-fiction": "science fiction",
}

REASON_FEW_RATINGS = "few_ratings"
REASON_FEW_SIGNALS = "few_signals"


# --------------------------------------------------------------------------
# Result objects
# --------------------------------------------------------------------------


@dataclass
class MovieEntry:
    movie_id: int
    tmdb_id: int
    title: str
    year: int | None
    poster_path: str | None
    score_a: float | None = None
    score_b: float | None = None

    @property
    def gap(self) -> float | None:
        if self.score_a is None or self.score_b is None:
            return None
        return abs(self.score_a - self.score_b)

    @property
    def combined(self) -> float:
        return (self.score_a or 0.0) + (self.score_b or 0.0)


@dataclass
class TopMovie:
    title: str
    tmdb_id: int | None
    poster_path: str | None
    position: int
    shared: bool = False


@dataclass
class SharedTopMovie:
    title: str
    poster_path: str | None
    position_a: int
    position_b: int


@dataclass
class GenreComparison:
    shared: list[str] = field(default_factory=list)
    only_a: list[str] = field(default_factory=list)
    only_b: list[str] = field(default_factory=list)
    jaccard: float | None = None

    @property
    def union_count(self) -> int:
        return len(self.shared) + len(self.only_a) + len(self.only_b)

    @property
    def unique_count(self) -> int:
        return len(self.only_a) + len(self.only_b)

    @property
    def percent(self) -> int | None:
        return None if self.jaccard is None else round(self.jaccard * 100)


@dataclass
class RatingComparison:
    average_a: float | None = None
    average_b: float | None = None
    shared_average_a: float | None = None
    shared_average_b: float | None = None
    average_gap: float | None = None
    agreement: float | None = None
    entries: list[MovieEntry] = field(default_factory=list)
    similar_count: int = 0
    different_count: int = 0

    @property
    def percent(self) -> int | None:
        return None if self.agreement is None else round(self.agreement * 100)


@dataclass
class ScoreComponent:
    key: str
    label: str
    explanation: str
    weight: float
    similarity: float | None = None
    effective_weight: float = 0.0

    @property
    def percent(self) -> int | None:
        return None if self.similarity is None else round(self.similarity * 100)

    @property
    def nominal_weight_percent(self) -> int:
        return round(self.weight * 100)

    @property
    def effective_weight_percent(self) -> int:
        return round(self.effective_weight * 100)


@dataclass
class TasteMatch:
    user_a: object
    user_b: object

    score: int | None = None
    insufficient_reason: str | None = None
    components: list[ScoreComponent] = field(default_factory=list)

    ratings_count_a: int = 0
    ratings_count_b: int = 0
    watched_count_a: int = 0
    watched_count_b: int = 0

    shared_liked: list[MovieEntry] = field(default_factory=list)
    liked_only_a: list[MovieEntry] = field(default_factory=list)
    liked_only_b: list[MovieEntry] = field(default_factory=list)

    shared_watched: list[MovieEntry] = field(default_factory=list)
    watched_only_a: list[MovieEntry] = field(default_factory=list)
    watched_only_b: list[MovieEntry] = field(default_factory=list)

    genres: GenreComparison = field(default_factory=GenreComparison)
    ratings: RatingComparison = field(default_factory=RatingComparison)

    top_a: list[TopMovie] = field(default_factory=list)
    top_b: list[TopMovie] = field(default_factory=list)
    shared_top: list[SharedTopMovie] = field(default_factory=list)

    summary: str = ""
    details: list[str] = field(default_factory=list)

    @property
    def has_score(self) -> bool:
        return self.score is not None

    @property
    def redistributed(self) -> bool:
        """True when a metric was unavailable and its weight was shared out."""
        return self.has_score and any(
            c.similarity is None for c in self.components
        )


# --------------------------------------------------------------------------
# Small pure helpers (easy to unit test)
# --------------------------------------------------------------------------


def jaccard(first: set, second: set) -> float | None:
    union = first | second

    if not union:
        return None

    return len(first & second) / len(union)


def dice(first: set, second: set) -> float | None:
    total = len(first) + len(second)

    if total == 0:
        return None

    return 2 * len(first & second) / total


def genre_key(name: str) -> str:
    key = " ".join(str(name).replace("_", " ").casefold().split())
    return GENRE_ALIASES.get(key, key)


def _title_key(title: str) -> str:
    return " ".join(str(title).casefold().split())


def _human_join(items) -> str:
    items = list(items)

    if not items:
        return ""

    if len(items) == 1:
        return items[0]

    return ", ".join(items[:-1]) + " and " + items[-1]


def _mean(values) -> float | None:
    values = list(values)
    return sum(values) / len(values) if values else None


def normalize_top_movies(raw) -> list[TopMovie]:
    """Reads both stored formats: plain title strings and
    ``{"tmdb_id", "title", "poster_path"}`` dictionaries."""
    entries: list[TopMovie] = []

    if not isinstance(raw, list):
        return entries

    for item in raw:
        if len(entries) == TOP_MOVIES_LIMIT:
            break

        if isinstance(item, str):
            title = item.strip()

            if title:
                entries.append(
                    TopMovie(
                        title=title,
                        tmdb_id=None,
                        poster_path=None,
                        position=len(entries) + 1,
                    )
                )

        elif isinstance(item, dict):
            title = str(item.get("title") or "").strip()

            if not title:
                continue

            try:
                tmdb_id = int(item.get("tmdb_id"))
            except (TypeError, ValueError):
                tmdb_id = None

            poster = item.get("poster_path")

            if not isinstance(poster, str) or not poster.startswith("/"):
                poster = None

            entries.append(
                TopMovie(
                    title=title,
                    tmdb_id=tmdb_id,
                    poster_path=poster,
                    position=len(entries) + 1,
                )
            )

    return entries


def _same_top_movie(first: TopMovie, second: TopMovie) -> bool:
    if first.tmdb_id is not None and second.tmdb_id is not None:
        return first.tmdb_id == second.tmdb_id

    return _title_key(first.title) == _title_key(second.title)


def match_top_movies(
    top_a: list[TopMovie],
    top_b: list[TopMovie],
) -> list[SharedTopMovie]:
    shared: list[SharedTopMovie] = []
    used_b: set[int] = set()

    for first in top_a:
        for index, second in enumerate(top_b):
            if index in used_b or not _same_top_movie(first, second):
                continue

            used_b.add(index)
            first.shared = True
            second.shared = True

            shared.append(
                SharedTopMovie(
                    title=first.title,
                    poster_path=first.poster_path or second.poster_path,
                    position_a=first.position,
                    position_b=second.position,
                )
            )
            break

    return shared


# --------------------------------------------------------------------------
# Database access (a fixed, small number of queries regardless of data size)
# --------------------------------------------------------------------------


def _load_ratings(user_ids):
    """One query (+ one for genres): {user_id: {movie_id: (score, Movie)}}"""
    rows = db.session.scalars(
        select(Rating)
        .where(Rating.user_id.in_(user_ids))
        .options(selectinload(Rating.movie).selectinload(Movie.genres))
    ).all()

    result = {user_id: {} for user_id in user_ids}

    for rating in rows:
        result[rating.user_id][rating.movie_id] = (rating.score, rating.movie)

    return result


def _load_watched(user_ids):
    """Distinct watched movies per user: {user_id: {movie_id: Movie}}.

    Several diary entries for the same movie (rewatches) count once.
    """
    pairs = db.session.execute(
        select(DiaryEntry.user_id, DiaryEntry.movie_id)
        .where(DiaryEntry.user_id.in_(user_ids))
        .distinct()
    ).all()

    result = {user_id: {} for user_id in user_ids}

    movie_ids = {movie_id for _user_id, movie_id in pairs}

    if not movie_ids:
        return result

    movies = {
        movie.id: movie
        for movie in db.session.scalars(
            select(Movie).where(Movie.id.in_(movie_ids))
        )
    }

    for user_id, movie_id in pairs:
        result[user_id][movie_id] = movies[movie_id]

    return result


# --------------------------------------------------------------------------
# Building blocks
# --------------------------------------------------------------------------


def _entry(movie, score_a=None, score_b=None) -> MovieEntry:
    return MovieEntry(
        movie_id=movie.id,
        tmdb_id=movie.tmdb_id,
        title=movie.title,
        year=movie.release_date.year if movie.release_date else None,
        poster_path=movie.poster_path,
        score_a=score_a,
        score_b=score_b,
    )


def _liked(ratings: dict) -> dict:
    return {
        movie_id: (score, movie)
        for movie_id, (score, movie) in ratings.items()
        if score >= POSITIVE_RATING_THRESHOLD
    }


def _genre_keys(liked: dict, display: dict) -> set[str]:
    keys = set()

    for _score, movie in liked.values():
        for genre in movie.genres:
            key = genre_key(genre.name)
            keys.add(key)
            display.setdefault(key, genre.name)

    return keys


def _favorite_keys(user, favorites_display: dict) -> set[str]:
    keys = set()

    for name in user.favorite_genres or []:
        if isinstance(name, str) and name.strip():
            key = genre_key(name)
            keys.add(key)
            favorites_display.setdefault(key, key.title())

    return keys


def _choose_genres(liked_keys, favorite_keys, liked_count) -> set[str]:
    """Genres from positively rated movies when there is enough data
    (favorite genres then add to them); otherwise favorites are the fallback."""
    if liked_count >= MIN_LIKED_FOR_RATING_GENRES:
        return liked_keys | favorite_keys

    if favorite_keys:
        return set(favorite_keys)

    return set(liked_keys)


def _compare_genres(user_a, user_b, liked_a, liked_b) -> GenreComparison:
    display: dict[str, str] = {}

    liked_keys_a = _genre_keys(liked_a, display)
    liked_keys_b = _genre_keys(liked_b, display)

    favorites_display: dict[str, str] = {}
    favorite_keys_a = _favorite_keys(user_a, favorites_display)
    favorite_keys_b = _favorite_keys(user_b, favorites_display)

    for key, name in favorites_display.items():
        display.setdefault(key, name)

    genres_a = _choose_genres(liked_keys_a, favorite_keys_a, len(liked_a))
    genres_b = _choose_genres(liked_keys_b, favorite_keys_b, len(liked_b))

    def names(keys):
        return sorted((display[key] for key in keys), key=str.casefold)

    return GenreComparison(
        shared=names(genres_a & genres_b),
        only_a=names(genres_a - genres_b),
        only_b=names(genres_b - genres_a),
        jaccard=jaccard(genres_a, genres_b),
    )


def _compare_ratings(ratings_a: dict, ratings_b: dict) -> RatingComparison:
    comparison = RatingComparison(
        average_a=_mean(score for score, _ in ratings_a.values()),
        average_b=_mean(score for score, _ in ratings_b.values()),
    )

    shared_ids = ratings_a.keys() & ratings_b.keys()

    if not shared_ids:
        return comparison

    entries = [
        _entry(ratings_a[movie_id][1], ratings_a[movie_id][0], ratings_b[movie_id][0])
        for movie_id in shared_ids
    ]
    entries.sort(key=lambda entry: (entry.gap, entry.title.casefold()))

    comparison.entries = entries
    comparison.shared_average_a = _mean(entry.score_a for entry in entries)
    comparison.shared_average_b = _mean(entry.score_b for entry in entries)
    comparison.average_gap = _mean(entry.gap for entry in entries)
    comparison.agreement = max(
        0.0, 1.0 - comparison.average_gap / RATING_GAP_LIMIT
    )
    comparison.similar_count = sum(
        1 for entry in entries if entry.gap <= SIMILAR_OPINION_GAP
    )
    comparison.different_count = sum(
        1 for entry in entries if entry.gap >= DIFFERENT_OPINION_GAP
    )

    return comparison


def _build_components(genres, liked_a, liked_b, ratings) -> list[ScoreComponent]:
    return [
        ScoreComponent(
            key="genres",
            label="Genre similarity",
            explanation=(
                "Genres you both like, out of all the genres either of you likes."
            ),
            weight=WEIGHTS["genres"],
            similarity=genres.jaccard,
        ),
        ScoreComponent(
            key="movies",
            label="Shared favorites",
            explanation=(
                "How much your lists of movies rated "
                f"{POSITIVE_RATING_THRESHOLD:g}/10 or higher overlap."
            ),
            weight=WEIGHTS["movies"],
            similarity=dice(set(liked_a), set(liked_b)),
        ),
        ScoreComponent(
            key="ratings",
            label="Rating agreement",
            explanation=(
                "How closely you score the movies you both rated "
                f"(a {RATING_GAP_LIMIT:g}-point average gap counts as no agreement)."
            ),
            weight=WEIGHTS["ratings"],
            similarity=ratings.agreement,
        ),
    ]


def _overall_score(components, count_a, count_b):
    """Returns (score or None, reason or None). Mutates effective weights."""
    if count_a < MIN_RATINGS_FOR_SCORE or count_b < MIN_RATINGS_FOR_SCORE:
        return None, REASON_FEW_RATINGS

    available = [c for c in components if c.similarity is not None]

    if len(available) < 2:
        return None, REASON_FEW_SIGNALS

    total_weight = sum(c.weight for c in available)

    for component in available:
        component.effective_weight = component.weight / total_weight

    score = sum(c.effective_weight * c.similarity for c in available) * 100

    return max(0, min(100, round(score))), None


def _describe(match: TasteMatch) -> None:
    """Writes the summary/details from the actual comparison results."""
    if match.score is None:
        if match.insufficient_reason == REASON_FEW_RATINGS:
            match.summary = (
                "We need a little more movie activity to calculate your match."
            )
        else:
            match.summary = (
                "You haven't got enough in common on record to compare yet."
            )
    elif match.score >= 85:
        match.summary = "Your movie tastes are remarkably similar!"
    elif match.score >= 70:
        match.summary = "You clearly speak the same cinematic language."
    elif match.score >= 50:
        match.summary = (
            "You have plenty in common, with room to surprise each other."
        )
    elif match.score >= 30:
        match.summary = (
            "Your tastes differ in interesting ways, which is great for "
            "discovering new films."
        )
    else:
        match.summary = (
            "You are opposites on screen, so each other's picks could be "
            "a real discovery."
        )

    if match.genres.shared:
        match.details.append(
            "You share a love for "
            f"{_human_join(match.genres.shared[:3])}."
        )

    if match.shared_liked:
        titles = [entry.title for entry in match.shared_liked[:2]]
        match.details.append(f"You both rated {_human_join(titles)} highly.")

    if match.shared_top:
        titles = [entry.title for entry in match.shared_top[:2]]
        match.details.append(
            f"{_human_join(titles)} made both of your Top 5 lists."
        )


# --------------------------------------------------------------------------
# Public API
# --------------------------------------------------------------------------


def compare_users(user_a, user_b) -> TasteMatch:
    if user_a.id == user_b.id:
        raise ValueError("Taste Match compares two different users.")

    ids = [user_a.id, user_b.id]

    ratings = _load_ratings(ids)
    watched = _load_watched(ids)

    ratings_a, ratings_b = ratings[user_a.id], ratings[user_b.id]
    watched_a, watched_b = watched[user_a.id], watched[user_b.id]

    liked_a, liked_b = _liked(ratings_a), _liked(ratings_b)

    match = TasteMatch(
        user_a=user_a,
        user_b=user_b,
        ratings_count_a=len(ratings_a),
        ratings_count_b=len(ratings_b),
        watched_count_a=len(watched_a),
        watched_count_b=len(watched_b),
    )

    # Positively rated movies ("favorites" in the activity sense).
    both = liked_a.keys() & liked_b.keys()
    match.shared_liked = sorted(
        (_entry(liked_a[i][1], liked_a[i][0], liked_b[i][0]) for i in both),
        key=lambda entry: (-entry.combined, entry.title.casefold()),
    )
    match.liked_only_a = sorted(
        (
            _entry(
                liked_a[i][1],
                liked_a[i][0],
                ratings_b[i][0] if i in ratings_b else None,
            )
            for i in liked_a.keys() - liked_b.keys()
        ),
        key=lambda entry: (-entry.score_a, entry.title.casefold()),
    )
    match.liked_only_b = sorted(
        (
            _entry(
                liked_b[i][1],
                ratings_a[i][0] if i in ratings_a else None,
                liked_b[i][0],
            )
            for i in liked_b.keys() - liked_a.keys()
        ),
        key=lambda entry: (-entry.score_b, entry.title.casefold()),
    )

    # Watched movies (distinct diary records).
    def by_title(movies):
        return sorted(
            (_entry(movie) for movie in movies),
            key=lambda entry: entry.title.casefold(),
        )

    match.shared_watched = by_title(
        watched_a[i] for i in watched_a.keys() & watched_b.keys()
    )
    match.watched_only_a = by_title(
        watched_a[i] for i in watched_a.keys() - watched_b.keys()
    )
    match.watched_only_b = by_title(
        watched_b[i] for i in watched_b.keys() - watched_a.keys()
    )

    match.genres = _compare_genres(user_a, user_b, liked_a, liked_b)
    match.ratings = _compare_ratings(ratings_a, ratings_b)

    match.top_a = normalize_top_movies(user_a.top_movies)
    match.top_b = normalize_top_movies(user_b.top_movies)
    match.shared_top = match_top_movies(match.top_a, match.top_b)

    match.components = _build_components(
        match.genres, liked_a, liked_b, match.ratings
    )
    match.score, match.insufficient_reason = _overall_score(
        match.components, len(ratings_a), len(ratings_b)
    )

    _describe(match)

    return match
