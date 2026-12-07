"""Outbound links for a film: where to read about it and where to find it.

Only search/lookup URLs are built here; nothing is fetched. Every site
below is optional, so a link can be removed by deleting its line.
"""

from urllib.parse import quote_plus


def build_movie_links(
    title,
    year=None,
    tmdb_id=None,
    imdb_id=None,
    hdfilmcehennemi_url="https://www.hdfilmcehennemi.nl",
):
    """Return ``[{"key", "label", "url", "group"}, ...]`` for a film."""
    title = (title or "").strip()

    if not title:
        return []

    query = quote_plus(title)
    query_with_year = quote_plus(f"{title} {year}" if year else title)

    links = []

    # --- Information ---------------------------------------------------
    if imdb_id:
        links.append({
            "key": "imdb",
            "label": "IMDb",
            "group": "info",
            "url": f"https://www.imdb.com/title/{quote_plus(imdb_id)}/",
        })
    else:
        links.append({
            "key": "imdb",
            "label": "IMDb",
            "group": "info",
            "url": f"https://www.imdb.com/find/?q={query_with_year}&s=tt",
        })

    links.append({
        "key": "kinopoisk",
        "label": "Kinopoisk",
        "group": "info",
        "url": f"https://www.kinopoisk.ru/index.php?kp_query={query_with_year}",
    })

    if tmdb_id:
        links.append({
            "key": "letterboxd",
            "label": "Letterboxd",
            "group": "info",
            "url": f"https://letterboxd.com/tmdb/{int(tmdb_id)}/",
        })
        links.append({
            "key": "tmdb",
            "label": "TMDB",
            "group": "info",
            "url": f"https://www.themoviedb.org/movie/{int(tmdb_id)}",
        })

    links.append({
        "key": "rottentomatoes",
        "label": "Rotten Tomatoes",
        "group": "info",
        "url": f"https://www.rottentomatoes.com/search?search={query}",
    })

    # --- Watch ---------------------------------------------------------
    links.append({
        "key": "netflix",
        "label": "Netflix",
        "group": "watch",
        "url": f"https://www.netflix.com/search?q={query}",
    })

    links.append({
        "key": "primevideo",
        "label": "Prime Video",
        "group": "watch",
        "url": f"https://www.primevideo.com/search/?phrase={query}",
    })

    links.append({
        "key": "justwatch",
        "label": "JustWatch",
        "group": "watch",
        "url": f"https://www.justwatch.com/us/search?q={query}",
    })

    if hdfilmcehennemi_url:
        links.append({
            "key": "hdfilmcehennemi",
            "label": "HDFilmCehennemi",
            "group": "watch",
            "url": f"{hdfilmcehennemi_url.rstrip('/')}/?s={query}",
        })

    return links
