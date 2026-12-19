"""Import a Letterboxd data export into a CINEFILM account.

Letterboxd (Settings → Import & Export → "Export your data") gives you a
zip of CSV files.  The ones we care about:

* ``diary.csv``     – every logged watch (Date, Name, Year, Rating, Rewatch, Watched Date)
* ``ratings.csv``   – the current rating of every rated film
* ``reviews.csv``   – written reviews
* ``watchlist.csv`` – films on the watchlist
* ``watched.csv``   – every film marked as watched

Parsing is pure (no database, no network) so it is easy to test.
Matching a film against TMDB lives in ``resolve_film`` below.
"""

import csv
import html
import io
import re
import unicodedata
import zipfile
from datetime import UTC, date, datetime, timedelta
from pathlib import PurePosixPath

KNOWN_FILES = {
    "diary.csv",
    "ratings.csv",
    "reviews.csv",
    "watchlist.csv",
    "watched.csv",
}

# Folders in the export that hold things we don't import.
SKIPPED_FOLDERS = {"lists", "likes", "deleted", "orphaned", "__macosx"}

MAX_MEMBER_BYTES = 25 * 1024 * 1024
MAX_ROWS_PER_FILE = 25_000
MAX_FILMS = 15_000


class LetterboxdImportError(ValueError):
    """A problem with the uploaded file that the member can fix."""


# ----------------------------------------------------------------------
# Reading the upload
# ----------------------------------------------------------------------

def _decode_csv(data):
    text = data.decode("utf-8-sig", errors="replace")
    rows = list(csv.DictReader(io.StringIO(text)))

    if len(rows) > MAX_ROWS_PER_FILE:
        raise LetterboxdImportError("One of the files has too many rows.")

    return rows


def collect_csvs(uploads):
    """Turn uploaded ``(filename, bytes)`` pairs into ``{csv_name: rows}``.

    Accepts the full Letterboxd zip, or the individual CSV files.
    """
    found = {}

    def add(name, data):
        name = name.lower()
        if name in KNOWN_FILES and name not in found:
            found[name] = _decode_csv(data)

    for filename, data in uploads:
        lowered = (filename or "").lower()

        if lowered.endswith(".zip"):
            try:
                archive = zipfile.ZipFile(io.BytesIO(data))
            except zipfile.BadZipFile as exc:
                raise LetterboxdImportError(
                    "That doesn't look like a valid zip file."
                ) from exc

            for info in archive.infolist():
                if info.is_dir():
                    continue

                parts = PurePosixPath(info.filename.replace("\\", "/")).parts

                if not parts or any(p.lower() in SKIPPED_FOLDERS for p in parts[:-1]):
                    continue

                if parts[-1].lower() not in KNOWN_FILES:
                    continue

                if info.file_size > MAX_MEMBER_BYTES:
                    raise LetterboxdImportError("A file inside the zip is too large.")

                add(parts[-1], archive.read(info))

        elif lowered.endswith(".csv"):
            add(PurePosixPath(lowered.replace("\\", "/")).name, data)

    if not found:
        raise LetterboxdImportError(
            "No Letterboxd data found. Upload the zip you got from "
            "Letterboxd, or files such as diary.csv and ratings.csv."
        )

    return found


# ----------------------------------------------------------------------
# Merging the CSVs into one record per film
# ----------------------------------------------------------------------

def normalize_title(title):
    """Lower-case, accent-free, punctuation-free form used for matching."""
    decomposed = unicodedata.normalize("NFKD", title or "")
    stripped = "".join(ch for ch in decomposed if not unicodedata.combining(ch))
    return "".join(ch for ch in stripped.casefold() if ch.isalnum())


def _parse_year(value):
    value = (value or "").strip()
    return int(value) if value.isdigit() and len(value) == 4 else None


def _parse_date(value):
    try:
        return date.fromisoformat((value or "").strip()[:10])
    except ValueError:
        return None


def _parse_rating(value):
    """Letterboxd rates 0.5–5 in half steps. Returns None when invalid."""
    try:
        rating = float((value or "").strip())
    except ValueError:
        return None

    if 0.5 <= rating <= 5.0 and (rating * 2).is_integer():
        return rating

    return None


def merge_films(csvs):
    films = {}

    def film_for(row):
        name = (row.get("Name") or "").strip()

        if not name:
            return None

        year = _parse_year(row.get("Year"))
        key = (normalize_title(name), year)

        if key not in films:
            if len(films) >= MAX_FILMS:
                raise LetterboxdImportError("That export has too many films.")

            films[key] = {
                "name": name,
                "year": year,
                "rating": None,
                "diary": [],
                "review": None,
                "review_date": None,
                "watchlist": False,
                "watched": False,
                "watched_date": None,
            }

        return films[key]

    def add_diary(film, watched_on, rewatch):
        if watched_on is None:
            return

        iso = watched_on.isoformat()

        if any(entry["date"] == iso for entry in film["diary"]):
            return

        film["diary"].append({"date": iso, "rewatch": rewatch})

    for row in csvs.get("ratings.csv", []):
        film = film_for(row)
        rating = _parse_rating(row.get("Rating"))

        if film and rating is not None:
            film["rating"] = rating

    for row in csvs.get("diary.csv", []):
        film = film_for(row)

        if not film:
            continue

        watched_on = _parse_date(row.get("Watched Date")) or _parse_date(row.get("Date"))
        add_diary(film, watched_on, (row.get("Rewatch") or "").strip().lower() == "yes")

        rating = _parse_rating(row.get("Rating"))

        if film["rating"] is None and rating is not None:
            film["rating"] = rating

    for row in csvs.get("reviews.csv", []):
        film = film_for(row)

        if not film:
            continue

        text = (row.get("Review") or "").strip()

        if text:
            film["review"] = text[:5000]
            film["review_date"] = (_parse_date(row.get("Date")) or date.today()).isoformat()

        rating = _parse_rating(row.get("Rating"))

        if film["rating"] is None and rating is not None:
            film["rating"] = rating

        add_diary(
            film,
            _parse_date(row.get("Watched Date")),
            (row.get("Rewatch") or "").strip().lower() == "yes",
        )

    for row in csvs.get("watchlist.csv", []):
        film = film_for(row)

        if film:
            film["watchlist"] = True

    for row in csvs.get("watched.csv", []):
        film = film_for(row)

        if film:
            film["watched"] = True
            film["watched_date"] = (_parse_date(row.get("Date")) or date.today()).isoformat()

    result = sorted(films.values(), key=lambda f: (f["name"].casefold(), f["year"] or 0))

    for film in result:
        film["diary"].sort(key=lambda entry: entry["date"])
        # Watched, but with no date or rating of its own: "watched only".
        film["watched_only"] = bool(
            film["watched"] and not film["diary"] and film["rating"] is None
        )

    return result


def summarize(films):
    return {
        "films": len(films),
        "diary": sum(len(f["diary"]) for f in films),
        "ratings": sum(1 for f in films if f["rating"] is not None),
        "reviews": sum(1 for f in films if f["review"]),
        "watchlist": sum(1 for f in films if f["watchlist"]),
        "watched_only": sum(1 for f in films if f["watched_only"]),
    }


def parse_upload(uploads):
    """Uploaded files -> ``(films, summary)``."""
    films = merge_films(collect_csvs(uploads))

    if not films:
        raise LetterboxdImportError("The files were empty — nothing to import.")

    return films, summarize(films)


# ----------------------------------------------------------------------
# Validation of what the browser sends back for each batch
# ----------------------------------------------------------------------

def clean_item(raw):
    """Re-validate one film sent by the browser. Returns None if unusable."""
    if not isinstance(raw, dict):
        return None

    name = str(raw.get("name") or "").strip()[:255]

    if not name:
        return None

    year = raw.get("year")
    year = year if isinstance(year, int) and not isinstance(year, bool) and 1870 <= year <= 2100 else None

    rating = raw.get("rating")
    if isinstance(rating, bool) or not isinstance(rating, (int, float)) or not (0.5 <= rating <= 5.0 and (rating * 2).is_integer()):
        rating = None

    diary = []
    latest = date.today() + timedelta(days=1)

    for entry in (raw.get("diary") or [])[:500]:
        if not isinstance(entry, dict):
            continue

        watched_on = _parse_date(str(entry.get("date") or ""))

        if watched_on is None or watched_on.year < 1888 or watched_on > latest:
            continue

        diary.append({"date": watched_on, "rewatch": entry.get("rewatch") is True})

    review = raw.get("review")
    review = str(review).strip()[:5000] if review else None

    return {
        "name": name,
        "year": year,
        "rating": float(rating) if rating is not None else None,
        "diary": diary,
        "review": review or None,
        "review_date": _parse_date(str(raw.get("review_date") or "")),
        "watchlist": raw.get("watchlist") is True,
        "watched_only": raw.get("watched_only") is True,
        "watched_date": _parse_date(str(raw.get("watched_date") or "")),
    }


# ----------------------------------------------------------------------
# Finding the film on TMDB
# ----------------------------------------------------------------------

def _release_year(result):
    release = (result.get("release_date") or "")[:4]
    return int(release) if release.isdigit() else None


def pick_match(results, name, year):
    """Choose the TMDB result that is really this Letterboxd film."""
    target = normalize_title(name)
    candidates = []

    for index, result in enumerate(results):
        result_year = _release_year(result)

        if year and result_year:
            diff = abs(result_year - year)

            if diff > 1:
                continue
        elif year:
            continue
        else:
            diff = 0

        titles = {
            normalize_title(result.get("title")),
            normalize_title(result.get("original_title")),
        }

        candidates.append(
            (
                target in titles,
                diff == 0,
                -index,
                result,
            )
        )

    if not candidates:
        return None

    candidates.sort(key=lambda c: c[:3], reverse=True)
    title_match, _, _, best = candidates[0]

    if title_match:
        return best

    # Titles differ (localised names, alternative titles). Trust TMDB's
    # own ranking only when the very first hit also has the exact year.
    first = results[0]
    if year and _release_year(first) == year:
        return first

    return None


def search_tmdb(tmdb, name, year):
    """Look a film up on TMDB. Raises ``TMDBError`` if TMDB is unreachable."""
    attempts = []

    if year:
        attempts.append({"query": name, "year": year, "include_adult": False})

    attempts.append({"query": name, "include_adult": False})

    for params in attempts:
        results = tmdb.get("search/movie", params=params).get("results", [])
        match = pick_match(results, name, year)

        if match:
            return match

    return None


def to_utc_datetime(value):
    """A ``date`` as a midday UTC datetime (so it never slips a day)."""
    if value is None:
        return None

    return datetime(value.year, value.month, value.day, 12, tzinfo=UTC)


_BREAKS = re.compile(r"<\s*(?:br\s*/?|/p|/div|/li)\s*>", re.IGNORECASE)
_TAGS = re.compile(r"<[^>]+>")
COMMENT_LIMIT = 1000  # same cap the site's comments have


def review_to_comment(text):
    """Letterboxd review -> plain comment text that fits the site's limit."""
    text = _TAGS.sub("", _BREAKS.sub("\n", text or ""))
    text = html.unescape(text).replace("\r\n", "\n").replace("\r", "\n").strip()
    text = re.sub(r"\n{3,}", "\n\n", text)

    if len(text) > COMMENT_LIMIT:
        text = text[: COMMENT_LIMIT - 1].rstrip() + "…"

    return text
