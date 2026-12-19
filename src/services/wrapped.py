"""CINEFILM Wrapped: a member's year in cinema.

A film counts as watched in a year when the member logged it in their
diary that year. A film that was rated that year but never logged in the
diary counts once, on the day it was rated (the same "rated or logged"
rule the Films page uses).
"""

from calendar import day_name, month_name
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta

from sqlalchemy import select

from src.extensions import db
from src.models import Comment, DiaryEntry, Rating
from src.services.credits import summarize_credits

# Used when TMDB gave no runtime for a film and the member has no
# other runtimes to average.
DEFAULT_RUNTIME_MINUTES = 105
ENRICH_LIMIT = 40
ENRICH_WORKERS = 8


# ---------------------------------------------------------------- years

def _rating_only_events(user_id):
    """Ratings of films that never appear in the member's diary."""
    logged = set(
        db.session.scalars(
            select(DiaryEntry.movie_id).where(DiaryEntry.user_id == user_id)
        ).all()
    )

    return [
        rating
        for rating in db.session.scalars(
            select(Rating).where(Rating.user_id == user_id)
        ).all()
        if rating.movie_id not in logged
    ]


def collect_events(user):
    """Every watch as ``{"movie", "date", "rewatch"}``, any year."""
    events = [
        {
            "movie": entry.movie,
            "date": entry.watched_on,
            "rewatch": bool(entry.is_rewatch),
        }
        for entry in db.session.scalars(
            select(DiaryEntry).where(DiaryEntry.user_id == user.id)
        ).all()
    ]

    events.extend(
        {
            "movie": rating.movie,
            "date": rating.created_at.date(),
            "rewatch": False,
        }
        for rating in _rating_only_events(user.id)
    )

    return events


def available_years(user, events=None):
    events = collect_events(user) if events is None else events
    return sorted({event["date"].year for event in events}, reverse=True)


# ----------------------------------------------------------- enrichment

def enrich_movies(movies, fetch, limit=ENRICH_LIMIT, workers=ENRICH_WORKERS):
    """Fill in missing runtimes and credits from TMDB, once per film.

    ``fetch(tmdb_id)`` returns TMDB's movie-details payload (with
    ``credits`` appended). Failures are skipped, so Wrapped still works
    when TMDB is unreachable; the film is simply retried next time.
    Network calls run in threads, database writes stay on this thread.
    """
    pending = []
    seen = set()

    for movie in movies:
        if movie.id in seen:
            continue
        seen.add(movie.id)

        if movie.runtime is None or movie.credits_summary is None:
            pending.append(movie)

    pending = pending[:limit]

    if not pending or fetch is None:
        return 0

    def safe_fetch(tmdb_id):
        try:
            return fetch(tmdb_id)
        except Exception:
            return None

    with ThreadPoolExecutor(max_workers=workers) as pool:
        results = list(pool.map(safe_fetch, [m.tmdb_id for m in pending]))

    updated = 0

    for movie, data in zip(pending, results):
        if not isinstance(data, dict):
            continue

        if data.get("runtime"):
            movie.runtime = data["runtime"]

        summary = summarize_credits(data.get("credits"))

        if summary is not None:
            movie.credits_summary = summary

        updated += 1

    if updated:
        db.session.commit()

    return updated


# ---------------------------------------------------------- personality

PERSONALITIES = {
    "romantic": {
        "title": "The Hopeless Romantic",
        "tagline": "You believe every story deserves a love scene "
                   "and a rainy-window moment.",
        "traits": ["Big feelings", "Slow-burn lover", "Credits-roll crier"],
    },
    "mastermind": {
        "title": "The Mastermind",
        "tagline": "You solved the twist before the second act "
                   "and you're not telling anyone.",
        "traits": ["Plot-hole radar", "Clue collector", "Never spoiled"],
    },
    "night_owl": {
        "title": "The Midnight Screamer",
        "tagline": "Lights off, volume up. Fear is your "
                   "favourite genre.",
        "traits": ["Jump-scare veteran", "Lights off", "Never checks the basement"],
    },
    "adrenaline": {
        "title": "The Adrenaline Chaser",
        "tagline": "If nothing exploded, was it even a movie night?",
        "traits": ["Edge of the seat", "Stunt appreciator", "Big-screen believer"],
    },
    "feel_good": {
        "title": "The Feel-Good Spirit",
        "tagline": "You came here to laugh, and you made "
                   "everyone around you laugh too.",
        "traits": ["Quote machine", "Good-mood curator", "Happy-ending fan"],
    },
    "deep_feeler": {
        "title": "The Deep Feeler",
        "tagline": "You watch films the way others read novels: "
                   "slowly, and all the way in.",
        "traits": ["Character-first", "Thoughtful", "Stays for the credits"],
    },
    "dreamer": {
        "title": "The Cosmic Dreamer",
        "tagline": "Other worlds, impossible creatures, "
                   "limitless ideas. Reality is optional.",
        "traits": ["World-builder", "Lore keeper", "Always imagining"],
    },
    "rewatcher": {
        "title": "The Comfort Rewatcher",
        "tagline": "Why gamble on something new when you "
                   "know exactly which scene makes you smile?",
        "traits": ["Knows every line", "Loyal fan", "Comfort over novelty"],
    },
    "critic": {
        "title": "The Sharp Critic",
        "tagline": "Five stars are earned, never given. "
                   "Your taste is a locked vault.",
        "traits": ["Hard to impress", "Honest ratings", "Director's-cut purist"],
    },
    "marathoner": {
        "title": "The Marathon Runner",
        "tagline": "Your couch has a permanent dent and a "
                   "season pass to everything.",
        "traits": ["Always one more", "Unstoppable", "Sleep is optional"],
    },
    "wanderer": {
        "title": "The Genre Wanderer",
        "tagline": "No label fits you. One night a musical, "
                   "the next a war epic, and you love it all.",
        "traits": ["Open-minded", "Impossible to predict", "Curious"],
    },
}

GENRE_GROUPS = {
    "romantic": {"Romance"},
    "mastermind": {"Thriller", "Mystery", "Crime"},
    "night_owl": {"Horror"},
    "adrenaline": {"Action", "Adventure", "War", "Western"},
    "feel_good": {"Comedy", "Family"},
    "deep_feeler": {"Drama", "History", "Documentary", "Music"},
    "dreamer": {"Science Fiction", "Fantasy", "Animation"},
}


def pick_personality(genre_counts, films, watches, rewatches, avg_rating,
                     rated_count):
    """Choose a persona. Strong behaviours win, otherwise top genre."""
    if rewatches >= 3 and watches and rewatches / watches >= 0.35:
        return "rewatcher"

    if rated_count >= 8 and avg_rating is not None and avg_rating <= 5.5:
        return "critic"

    if films >= 120:
        return "marathoner"

    group_scores = {
        key: sum(genre_counts.get(name, 0) for name in names)
        for key, names in GENRE_GROUPS.items()
    }
    total_tags = sum(genre_counts.values())

    if total_tags:
        best = max(group_scores.values())

        if best / total_tags >= 0.3:
            # dict order is the tie-break order.
            for key, score in group_scores.items():
                if score == best:
                    return key

    return "wanderer"


# ---------------------------------------------------------- statistics

def _longest_streak(days):
    best = run = 0
    previous = None

    for day in sorted(set(days)):
        run = run + 1 if previous and day - previous == timedelta(1) else 1
        best = max(best, run)
        previous = day

    return best


def _rank_people(films_by_person, minutes_by_person):
    return sorted(
        films_by_person,
        key=lambda person: (
            -len(films_by_person[person]),
            -minutes_by_person[person],
            person.casefold(),
        ),
    )


def _people_stats(events, runtime_of, role):
    """Directors (``role="directors"``) or actors (``"cast"``) by films seen."""
    films = defaultdict(dict)
    minutes = Counter()
    photos = {}

    for event in events:
        movie = event["movie"]
        credits = movie.credits_summary or {}

        for person in credits.get(role) or []:
            name = person["name"]
            films[name][movie.id] = movie
            minutes[name] += runtime_of(movie)

            if person.get("profile_path") and name not in photos:
                photos[name] = person["profile_path"]

    return films, minutes, photos


def _person_payload(name, films, minutes, photos, ratings):
    ordered = sorted(
        films[name].values(),
        key=lambda m: (-(ratings.get(m.id) or 0), m.title.casefold()),
    )

    return {
        "name": name,
        "photo": photos.get(name),
        "films": len(films[name]),
        "hours": round(minutes[name] / 60, 1),
        "titles": [m.title for m in ordered[:4]],
        "movies": [
            {"title": m.title, "poster": m.poster_path}
            for m in ordered[:4]
        ],
    }


def build_wrapped(user, year, fetch=None, events=None):
    """Everything the Wrapped story needs for ``year``, or ``None``."""
    all_events = collect_events(user) if events is None else events
    events = [event for event in all_events if event["date"].year == year]

    if not events:
        return None

    enrich_movies([event["movie"] for event in events], fetch)

    # ----- totals
    movie_ids = {event["movie"].id for event in events}
    movies = {event["movie"].id: event["movie"] for event in events}
    watches = len(events)
    films = len(movie_ids)
    rewatches = sum(1 for event in events if event["rewatch"])

    known = [m.runtime for m in movies.values() if m.runtime]
    fallback = round(sum(known) / len(known)) if known else (
        DEFAULT_RUNTIME_MINUTES
    )

    def runtime_of(movie):
        return movie.runtime or fallback

    minutes = sum(runtime_of(event["movie"]) for event in events)
    estimated = sum(1 for e in events if not e["movie"].runtime)

    days_in_year = 366 if (
        year % 4 == 0 and (year % 100 != 0 or year % 400 == 0)
    ) else 365

    whole_days, rest = divmod(minutes, 1440)

    time = {
        "minutes": minutes,
        "hours": round(minutes / 60, 1),
        "hours_whole": round(minutes / 60),
        "days": round(minutes / 1440, 1),
        "months": round(minutes / 1440 / 30.44, 1),
        "days_whole": whole_days,
        "hours_rest": rest // 60,
        "percent_of_year": round(minutes / (days_in_year * 1440) * 100, 1),
        "workweeks": round(minutes / 60 / 40, 1),
        "estimated_watches": estimated,
    }

    # ----- ratings and comments
    ratings = {
        rating.movie_id: rating.score
        for rating in db.session.scalars(
            select(Rating).where(Rating.user_id == user.id)
        ).all()
    }

    year_scores = [ratings[i] for i in movie_ids if i in ratings]
    average = (
        round(sum(year_scores) / len(year_scores), 1) if year_scores else None
    )

    comments = sum(
        1
        for comment in db.session.scalars(
            select(Comment).where(
                Comment.user_id == user.id,
                Comment.deleted_at.is_(None),
            )
        ).all()
        if comment.created_at.year == year
    )

    # ----- genres (per distinct film, so rewatches don't skew taste)
    genre_counts = Counter(
        genre.name for movie in movies.values() for genre in movie.genres
    )
    tags = sum(genre_counts.values())

    watches_of = Counter(event["movie"].id for event in events)

    def best_first(candidates):
        return sorted(
            candidates,
            key=lambda m: (
                -(ratings.get(m.id) or 0),
                -watches_of[m.id],
                -(m.vote_average or 0),
                m.title.casefold(),
            ),
        )

    def genre_poster(name):
        pool = [
            m for m in movies.values()
            if m.poster_path and any(g.name == name for g in m.genres)
        ]
        return best_first(pool)[0].poster_path if pool else None

    genres = [
        {
            "name": name,
            "films": count,
            "percent": round(count / tags * 100),
            "poster": genre_poster(name),
        }
        for name, count in sorted(
            genre_counts.items(), key=lambda kv: (-kv[1], kv[0])
        )[:5]
    ]

    collage = [
        m.poster_path
        for m in best_first([m for m in movies.values() if m.poster_path])
    ][:12]

    runtimes = [m for m in movies.values() if m.runtime]
    longest = None

    if runtimes:
        film = max(runtimes, key=lambda m: (m.runtime, m.title.casefold()))
        longest = {
            "title": film.title,
            "poster": film.poster_path,
            "minutes": film.runtime,
            "label": f"{film.runtime // 60}h {film.runtime % 60:02d}m",
        }

    # ----- top films

    ranked = sorted(
        (movies[i] for i in movie_ids if i in ratings),
        key=lambda m: (
            -ratings[m.id],
            -watches_of[m.id],
            -(m.vote_average or 0),
            m.title.casefold(),
        ),
    )[:5]

    top_films = [
        {
            "title": movie.title,
            "poster": movie.poster_path,
            "score": ratings[movie.id],
            "year": movie.release_date.year if movie.release_date else None,
            "watches": watches_of[movie.id],
            "backdrop": movie.backdrop_path,
        }
        for movie in ranked
    ]

    # ----- director and actor
    director = actor = None
    other_actors = []

    d_films, d_minutes, d_photos = _people_stats(events, runtime_of, "directors")

    if d_films:
        name = _rank_people(d_films, d_minutes)[0]
        director = _person_payload(
            name, d_films, d_minutes, d_photos, ratings
        )

    a_films, a_minutes, a_photos = _people_stats(events, runtime_of, "cast")

    if a_films:
        order = _rank_people(a_films, a_minutes)
        actor = _person_payload(
            order[0], a_films, a_minutes, a_photos, ratings
        )
        other_actors = [
            {"name": name, "films": len(a_films[name])}
            for name in order[1:4]
        ]

    # ----- rhythm
    by_month = Counter(event["date"].month for event in events)
    by_weekday = Counter(event["date"].weekday() for event in events)
    busiest_month = max(by_month, key=lambda m: (by_month[m], -m))
    busiest_day = max(by_weekday, key=lambda d: (by_weekday[d], -d))

    rhythm = {
        "months": [by_month.get(month, 0) for month in range(1, 13)],
        "month_labels": [month_name[m][:3] for m in range(1, 13)],
        "busiest_month": month_name[busiest_month],
        "busiest_month_count": by_month[busiest_month],
        "busiest_weekday": day_name[busiest_day],
        "streak": _longest_streak([event["date"] for event in events]),
        "posters": [
            m.poster_path
            for m in best_first([
                m for m in {
                    e["movie"].id: e["movie"]
                    for e in events
                    if e["date"].month == busiest_month
                }.values()
                if m.poster_path
            ])
        ][:4],
    }

    # ----- personality
    key = pick_personality(
        genre_counts, films, watches, rewatches, average, len(year_scores)
    )

    personality = {"key": key, **PERSONALITIES[key]}

    return {
        "year": year,
        "name": user.display_name or user.username,
        "films": films,
        "watches": watches,
        "rewatches": rewatches,
        "ratings": len(year_scores),
        "average_rating": average,
        "comments": comments,
        "time": time,
        "genres": genres,
        "collage": collage,
        "longest": longest,
        "top_films": top_films,
        "director": director,
        "actor": actor,
        "other_actors": other_actors,
        "rhythm": rhythm,
        "personality": personality,
    }


def default_year(years, today=None):
    """The year to open: this year if it has data, else the latest one."""
    today = today or date.today()

    if today.year in years or not years:
        return today.year

    return years[0]
