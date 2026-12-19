"""Compact credits (directors and top-billed cast) kept on each movie."""

CAST_LIMIT = 6
DIRECTOR_LIMIT = 2


def summarize_credits(credits, cast_limit=CAST_LIMIT):
    """Reduce a TMDB ``credits`` payload to what Wrapped needs.

    Returns ``None`` when there is no credits payload at all, so callers
    can tell "not fetched" apart from "fetched, but empty".
    """
    if not isinstance(credits, dict):
        return None

    directors = [
        {"name": person["name"], "profile_path": person.get("profile_path")}
        for person in credits.get("crew") or []
        if person.get("job") == "Director" and person.get("name")
    ][:DIRECTOR_LIMIT]

    cast = [
        {"name": person["name"], "profile_path": person.get("profile_path")}
        for person in (credits.get("cast") or [])[:cast_limit]
        if person.get("name")
    ]

    return {"directors": directors, "cast": cast}
