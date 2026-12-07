import random
from concurrent.futures import ThreadPoolExecutor
from datetime import date

from src.repositories.movie_repository import MovieRepository
from src.services.tmdb_client import TMDBError


MOOD_GENRES = {
    "happy": "35",
    "heartbroken": "18",
    "romantic": "10749",
    "mind-blown": "9648|53",
    "melancholic": "18|14",
    "motivated": "18|12",
    "thrilled": "53|27",
    "adventurous": "12|14",
}

# ----------------------------------------------------------------------
# "Made for your taste" tuning
# ----------------------------------------------------------------------

# A rating at or above this counts as "the member liked it".
LIKED_SCORE = 7.0

# How many highly rated films seed recommendations per request.
MAX_RATED_SEEDS = 6

# How many of the member's Top 5 films may seed recommendations.
# Kept small on purpose: the Top 5 must not dominate the feed.
MAX_TOP_SEEDS = 2

# Maximum films a single seed may contribute to one page, so that one
# favourite (for example an anime) cannot fill the whole feed.
RATED_SEED_CAP = 4
TOP_SEED_CAP = 2
DISCOVER_CAP = 8

MAX_GENRES = 4
RESULTS_PER_PAGE = 20


class MovieService:
    """Coordinates TMDB data retrieval and database persistence."""

    def __init__(self, tmdb_client):
        self.tmdb = tmdb_client
        
    def search_movies(self, query, page=1):
        query = query.strip()

        if not query:
            raise ValueError("Search query cannot be empty.")

        if page < 1:
            raise ValueError("Page must be greater than zero.")

        return self.tmdb.search_movies(query, page)
    
    def get_movie_details(self, tmdb_id):
        try:
            data = self.tmdb.get_movie_details(tmdb_id)

            genre_map = {}

            for genre_data in data.get("genres", []):
                genre = MovieRepository.get_or_create_genre(genre_data)
                genre_map[genre.tmdb_id] = genre

            movie_data = {
                **data,
                "genre_ids": [
                    genre["id"] for genre in data.get("genres", [])
                ],
            }

            movie = MovieRepository.save_movie(movie_data, genre_map)

            MovieRepository.commit()

            return {
                "movie": movie,
                "credits": data.get("credits", {}),
                "videos": data.get("videos", {}),
                "recommendations": data.get("recommendations", {}),
                "imdb_id": data.get("imdb_id"),
            }

        except Exception:
            MovieRepository.rollback()
            raise

    def get_movies(self, category, page=1):
        if page < 1:
            raise ValueError("Page must be greater than zero.")

        response = self.tmdb.get_movies(category, page)

        try:
            genres = self.tmdb.get_movie_genres()

            genre_map = {}

            for genre_data in genres:
                genre = MovieRepository.get_or_create_genre(
                    genre_data
                )
                genre_map[genre.tmdb_id] = genre

            movies = [
                MovieRepository.save_movie(movie, genre_map)
                for movie in response.get("results", [])
            ]

            MovieRepository.commit()

            return {
                "movies": movies,
                "page": response.get("page", page),
                "total_pages": response.get("total_pages", 1),
                "total_results": response.get("total_results", 0),
            }

        except Exception:
            MovieRepository.rollback()
            raise

    def get_movies_by_mood(self, mood, page=1):
        if mood not in MOOD_GENRES:
            raise ValueError("Invalid mood.")

        if page < 1:
            raise ValueError("Page must be greater than zero.")

        return self.tmdb.discover_movies({
            "with_genres": MOOD_GENRES[mood],
            "sort_by": "popularity.desc",
            "include_adult": False,
            "vote_count.gte": 50,
            "page": page,
        })

    # ------------------------------------------------------------------
    # Personalised recommendations
    # ------------------------------------------------------------------

    @staticmethod
    def _rank_genres(user):
        """Genres ordered by how much the member likes them.

        Explicit favourite genres count fully. Every rating adds or
        removes weight depending on the score, so a 10/10 pushes its
        genres up and a 3/10 pushes them down. The Top 5 list is
        deliberately *not* used to infer genres.
        """
        weights = {}

        for name in (user.favorite_genres or []):
            key = name.strip().casefold()

            if key:
                weights[key] = weights.get(key, 0.0) + 1.0

        for rating in user.ratings:
            if not rating.movie:
                continue

            weight = (rating.score - 6.0) / 4.0

            for genre in rating.movie.genres:
                key = genre.name.strip().casefold()

                if key:
                    weights[key] = weights.get(key, 0.0) + weight

        return [
            name
            for name, weight in sorted(
                weights.items(),
                key=lambda pair: -pair[1],
            )
            if weight > 0
        ]

    @staticmethod
    def _top_movie_tmdb_ids(user):
        """TMDB ids stored in the member's Top 5 (titles are skipped)."""
        ids = []

        for movie in (user.top_movies or [])[:5]:
            if isinstance(movie, dict):
                try:
                    ids.append(int(movie.get("tmdb_id")))
                except (TypeError, ValueError):
                    continue

        return ids

    @staticmethod
    def _excluded_tmdb_ids(user):
        """Films the member has already rated, saved, logged or listed."""
        excluded = {
            rating.movie.tmdb_id
            for rating in user.ratings
            if rating.movie
        }

        excluded.update(
            entry.movie.tmdb_id
            for entry in user.watchlist_entries
            if entry.movie
        )

        excluded.update(
            entry.movie.tmdb_id
            for entry in user.diary_entries
            if entry.movie
        )

        excluded.update(MovieService._top_movie_tmdb_ids(user))

        return excluded

    @staticmethod
    def _pick_rated_seeds(user, rng):
        """Highly rated films to base recommendations on.

        The best rated films are preferred, but a different handful of
        them is chosen each day so the feed does not look identical
        every time the member visits.
        """
        liked = sorted(
            (
                rating
                for rating in user.ratings
                if rating.movie and rating.score >= LIKED_SCORE
            ),
            key=lambda rating: -rating.score,
        )

        pool = liked[:MAX_RATED_SEEDS * 2]
        chosen = rng.sample(pool, min(MAX_RATED_SEEDS, len(pool)))
        chosen.sort(key=lambda rating: -rating.score)

        return [rating.movie.tmdb_id for rating in chosen]

    def _pick_top_seeds(self, user, rng):
        """A couple of Top 5 films (never all of them)."""
        candidates = []

        for movie in (user.top_movies or [])[:5]:
            if isinstance(movie, dict):
                try:
                    candidates.append(int(movie.get("tmdb_id")))
                except (TypeError, ValueError):
                    continue

            elif isinstance(movie, str) and movie.strip():
                candidates.append(movie.strip())

        picked = rng.sample(
            candidates,
            min(MAX_TOP_SEEDS, len(candidates)),
        )

        seeds = []

        for candidate in picked:
            if isinstance(candidate, str):
                try:
                    found = self.tmdb.search_movies(candidate).get(
                        "results", []
                    )
                except TMDBError:
                    continue

                if not found:
                    continue

                candidate = found[0]["id"]

            seeds.append(candidate)

        return seeds

    def _recommendations_for(self, tmdb_ids, page):
        """Fetch TMDB recommendations for several films at once."""
        tmdb_ids = list(dict.fromkeys(tmdb_ids))

        if not tmdb_ids:
            return {}

        def fetch(tmdb_id):
            try:
                return tmdb_id, self.tmdb.get_movie_recommendations(
                    tmdb_id,
                    page=page,
                ).get("results", [])
            except TMDBError:
                return tmdb_id, []

        with ThreadPoolExecutor(max_workers=len(tmdb_ids)) as pool:
            return dict(pool.map(fetch, tmdb_ids))

    def get_movies_for_user(self, user, page=1):
        """Personalised feed for the "Made for your taste" section.

        The feed is built from several independent streams that are
        interleaved round-robin, each with a cap:

        * recommendations seeded by the films the member rated highest,
        * a TMDB discover query using the genres they like most,
        * a small share seeded by their Top 5.

        Interleaving plus caps means no single film or genre can take
        over the feed, and already seen films are always removed.
        """
        if page < 1:
            raise ValueError("Page must be greater than zero.")

        genres = self.tmdb.get_movie_genres()

        genre_ids = {
            genre["name"].strip().casefold(): genre["id"]
            for genre in genres
        }

        ranked_genres = [
            name for name in self._rank_genres(user) if name in genre_ids
        ]
        selected_ids = [genre_ids[name] for name in ranked_genres][:MAX_GENRES]

        params = {
            "sort_by": "popularity.desc",
            "include_adult": False,
            "vote_count.gte": 50,
            "page": page,
        }

        if selected_ids:
            params["with_genres"] = "|".join(
                str(genre_id) for genre_id in selected_ids
            )

        response = self.tmdb.discover_movies(params)

        # One shuffle per member per day keeps pages consistent while
        # the selection still rotates from day to day.
        rng = random.Random(
            f"{getattr(user, 'id', 0)}:{date.today().isoformat()}"
        )

        rated_seeds = self._pick_rated_seeds(user, rng)
        top_seeds = self._pick_top_seeds(user, rng)

        recommendations = self._recommendations_for(
            rated_seeds + top_seeds,
            page,
        )

        streams = [
            (recommendations.get(seed, []), RATED_SEED_CAP)
            for seed in rated_seeds
        ]

        streams.append((response.get("results", []), DISCOVER_CAP))

        streams.extend(
            (recommendations.get(seed, []), TOP_SEED_CAP)
            for seed in top_seeds
        )

        # Why each stream suggests its films, shown on the card.
        scores = {
            rating.movie.tmdb_id: (rating.movie.title, rating.score)
            for rating in user.ratings
            if rating.movie
        }

        def rated_reason(seed):
            title, score = scores[seed]
            verb = "loved" if score >= 8.5 else "liked"
            return f"Because you {verb} {title}"

        reasons = [rated_reason(seed) for seed in rated_seeds]
        reasons.append(
            f"Matches your taste in {ranked_genres[0].title()}"
            if ranked_genres
            else "Popular with CINEFILM members"
        )
        reasons.extend("Inspired by your Top 5" for _ in top_seeds)

        excluded_ids = self._excluded_tmdb_ids(user)
        seen_ids = set()
        combined = []

        queues = [
            [movie for movie in movies if movie["id"] not in excluded_ids]
            for movies, _ in streams
        ]
        caps = [cap for _, cap in streams]
        taken = [0] * len(streams)

        progress = True

        while progress and len(combined) < RESULTS_PER_PAGE:
            progress = False

            for index, queue in enumerate(queues):
                if taken[index] >= caps[index]:
                    continue

                while queue:
                    movie = queue.pop(0)

                    if movie["id"] in seen_ids:
                        continue

                    seen_ids.add(movie["id"])
                    combined.append({**movie, "reason": reasons[index]})
                    taken[index] += 1
                    progress = True
                    break

                if len(combined) >= RESULTS_PER_PAGE:
                    break

        response["results"] = combined

        return response
