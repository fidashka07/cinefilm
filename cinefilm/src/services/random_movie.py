"""Random movie picker ("Movie Roulette").

How a pick works
----------------
TMDB's ``discover`` endpoint is asked for movies (optionally inside one genre)
that are popular enough to be worth recommending: at least ``MIN_VOTE_COUNT``
votes and an average of ``MIN_VOTE_AVERAGE`` or better. That gives a pool of
up to ``POOL_MAX_PAGES`` pages (20 movies each). A random page is requested,
one random movie is chosen from it, and the full details (cast, trailer, ...)
are loaded for that movie.

A pick is never made from a movie without a poster or description, and movies
in ``exclude_ids`` (already shown, or already rated/saved by the user) are
skipped. If a page has nothing usable left, other pages are tried.

Only the TMDB client is needed, so everything is easy to test with a fake one.
"""

from __future__ import annotations

import random
import re
from dataclasses import dataclass, field

POOL_MAX_PAGES = 30
MAX_ATTEMPTS = 4
MIN_VOTE_COUNT = 300
MIN_VOTE_AVERAGE = 6.0
REEL_SIZE = 14
CAST_LIMIT = 8

_YOUTUBE_KEY = re.compile(r"^[A-Za-z0-9_-]{6,20}$")


class NoMovieFound(Exception):
    """Raised when no suitable movie exists for the requested filters."""


@dataclass
class RandomPick:
    movie: dict
    reel: list[str] = field(default_factory=list)


def format_runtime(minutes) -> str | None:
    try:
        minutes = int(minutes)
    except (TypeError, ValueError):
        return None

    if minutes <= 0:
        return None

    hours, rest = divmod(minutes, 60)

    if hours and rest:
        return f"{hours}h {rest}m"

    if hours:
        return f"{hours}h"

    return f"{rest}m"


def _pick_trailer(videos) -> str | None:
    """Prefers an official YouTube trailer, then any YouTube trailer."""
    youtube_trailers = [
        video
        for video in videos
        if video.get("site") == "YouTube"
        and video.get("type") == "Trailer"
        and _YOUTUBE_KEY.match(str(video.get("key") or ""))
    ]

    youtube_trailers.sort(key=lambda video: not video.get("official"))

    return youtube_trailers[0]["key"] if youtube_trailers else None


def serialize_movie(details: dict) -> dict:
    """Turns a raw TMDB details response into the page's JSON structure."""
    credits = details.get("credits") or {}
    videos = (details.get("videos") or {}).get("results") or []

    directors = [
        person["name"]
        for person in credits.get("crew") or []
        if person.get("job") == "Director" and person.get("name")
    ]

    cast = [
        {
            "name": person["name"],
            "character": person.get("character") or None,
            "profile_path": person.get("profile_path"),
        }
        for person in (credits.get("cast") or [])[:CAST_LIMIT]
        if person.get("name")
    ]

    release_date = details.get("release_date") or None
    year = None

    if release_date and release_date[:4].isdigit():
        year = int(release_date[:4])

    vote_average = details.get("vote_average")

    return {
        "tmdb_id": details["id"],
        "title": details.get("title") or "Untitled",
        "tagline": (details.get("tagline") or "").strip() or None,
        "overview": (details.get("overview") or "").strip() or None,
        "release_date": release_date,
        "year": year,
        "runtime": details.get("runtime") or None,
        "runtime_label": format_runtime(details.get("runtime")),
        "vote_average": (
            round(vote_average, 1)
            if isinstance(vote_average, (int, float)) else None
        ),
        "vote_count": details.get("vote_count") or 0,
        "genres": [
            genre["name"]
            for genre in details.get("genres") or []
            if genre.get("name")
        ],
        "language": (details.get("original_language") or "").upper() or None,
        "poster_path": details.get("poster_path"),
        "backdrop_path": details.get("backdrop_path"),
        "directors": directors,
        "cast": cast,
        "trailer_key": _pick_trailer(videos),
        "tmdb_url": f"https://www.themoviedb.org/movie/{details['id']}",
    }


class RandomMovieService:
    def __init__(self, tmdb_client, rng: random.Random | None = None):
        self.tmdb = tmdb_client
        self.rng = rng or random.Random()

    def get_genres(self) -> list[dict]:
        genres = self.tmdb.get_movie_genres()

        return sorted(
            (genre for genre in genres if genre.get("name")),
            key=lambda genre: genre["name"].casefold(),
        )

    @staticmethod
    def _is_usable(movie: dict) -> bool:
        return bool(
            movie.get("id")
            and movie.get("poster_path")
            and (movie.get("overview") or "").strip()
        )

    def _discover_params(self, genre_id, page) -> dict:
        params = {
            "sort_by": "popularity.desc",
            "include_adult": False,
            "vote_count.gte": MIN_VOTE_COUNT,
            "vote_average.gte": MIN_VOTE_AVERAGE,
            "page": page,
        }

        if genre_id is not None:
            params["with_genres"] = str(genre_id)

        return params

    def pick(self, genre_id: int | None = None, exclude_ids=()) -> RandomPick:
        excluded = {int(movie_id) for movie_id in exclude_ids}

        page = self.rng.randint(1, POOL_MAX_PAGES)
        tried_pages: set[int] = set()
        pool: list[dict] = []
        choice = None

        for _attempt in range(MAX_ATTEMPTS):
            tried_pages.add(page)

            data = self.tmdb.discover_movies(
                self._discover_params(genre_id, page)
            )

            usable = [
                movie
                for movie in data.get("results") or []
                if self._is_usable(movie)
            ]
            pool.extend(usable)

            fresh = [movie for movie in usable if movie["id"] not in excluded]

            if fresh:
                choice = self.rng.choice(fresh)
                break

            # Nothing usable here: try another page that really exists.
            last_page = min(data.get("total_pages") or 0, POOL_MAX_PAGES)
            remaining = [
                number
                for number in range(1, last_page + 1)
                if number not in tried_pages
            ]

            if not remaining:
                break

            page = self.rng.choice(remaining)

        if choice is None:
            raise NoMovieFound("No movie matches these filters.")

        details = self.tmdb.get_movie_details(choice["id"])

        return RandomPick(
            movie=serialize_movie(details),
            reel=self._build_reel(pool, choice["id"]),
        )

    def _build_reel(self, pool: list[dict], chosen_id: int) -> list[str]:
        """Real posters from the same pool, used by the spinning animation."""
        posters = []
        seen = set()

        for movie in pool:
            path = movie.get("poster_path")

            if movie["id"] == chosen_id or path in seen:
                continue

            seen.add(path)
            posters.append(path)

        self.rng.shuffle(posters)

        return posters[:REEL_SIZE]
