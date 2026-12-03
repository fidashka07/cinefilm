from datetime import datetime, timedelta, timezone

from sqlalchemy import or_

from src.extensions import db
from src.models import Movie
from src.repositories.movie_repository import MovieRepository
from src.services.tmdb_client import TMDBError


class MovieUpdater:
    """Refreshes movie metadata and TMDB ratings automatically."""

    CATEGORIES = (
        "trending",
        "popular",
        "top-rated",
        "upcoming",
    )

    def __init__(self, tmdb_client, max_interacted_movies=25):
        self.tmdb = tmdb_client
        self.max_interacted_movies = max_interacted_movies

    def _get_genre_map(self):
        genres = self.tmdb.get_movie_genres()

        return {
            genre["id"]: MovieRepository.get_or_create_genre(genre)
            for genre in genres
        }

    def _refresh_catalogs(self, genre_map):
        updated = 0

        for category in self.CATEGORIES:
            response = self.tmdb.get_movies(category, page=1)

            for movie_data in response.get("results", []):
                MovieRepository.save_movie(movie_data, genre_map)
                updated += 1

        return updated

    def _get_interacted_movies(self):
        cutoff = datetime.now(timezone.utc) - timedelta(hours=24)

        statement = (
            db.select(Movie)
            .where(
                or_(
                    Movie.ratings.any(),
                    Movie.reviews.any(),
                    Movie.watchlist_entries.any(),
                    Movie.diary_entries.any(),
                ),
                Movie.updated_at <= cutoff,
            )
            .order_by(Movie.updated_at.asc())
            .limit(self.max_interacted_movies)
        )

        return db.session.execute(statement).scalars().all()

    def _refresh_movie_details(self, movies, genre_map):
        updated = 0
        failed = 0

        for movie in movies:
            try:
                data = self.tmdb.get(f"movie/{movie.tmdb_id}")
            except TMDBError:
                failed += 1
                continue

            for genre_data in data.get("genres", []):
                genre = MovieRepository.get_or_create_genre(
                    genre_data
                )
                genre_map[genre.tmdb_id] = genre

            movie_data = {
                **data,
                "genre_ids": [
                    genre["id"]
                    for genre in data.get("genres", [])
                ],
            }

            MovieRepository.save_movie(movie_data, genre_map)
            updated += 1

        return updated, failed

    def update_all(self):
        """Refresh catalogs and frequently used movie details."""

        try:
            genre_map = self._get_genre_map()

            catalog_count = self._refresh_catalogs(genre_map)

            interacted_movies = self._get_interacted_movies()

            details_count, failed_count = (
                self._refresh_movie_details(
                    interacted_movies,
                    genre_map,
                )
            )

            MovieRepository.commit()

            return {
                "catalog_movies_updated": catalog_count,
                "interacted_movies_updated": details_count,
                "interacted_movies_failed": failed_count,
                "completed_at": datetime.now(timezone.utc).isoformat(),
            }

        except Exception:
            MovieRepository.rollback()
            raise