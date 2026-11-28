import logging
import sys

from src import create_app
from src.services.movie_updater import MovieUpdater
from src.services.tmdb_client import TMDBClient


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)

logger = logging.getLogger(__name__)


def main():
    app = create_app()

    with app.app_context():
        token = app.config.get("TMDB_READ_ACCESS_TOKEN")
        base_url = app.config.get("TMDB_BASE_URL")

        if not token:
            logger.error("TMDB_READ_ACCESS_TOKEN is missing.")
            return 1

        try:
            tmdb = TMDBClient(
                token=token,
                base_url=base_url,
            )

            updater = MovieUpdater(tmdb)
            result = updater.update_all()

            logger.info("Movie update completed successfully.")

            for key, value in result.items():
                logger.info("%s: %s", key, value)

            return 0

        except Exception:
            logger.exception("Movie update failed.")
            return 1


if __name__ == "__main__":
    sys.exit(main())