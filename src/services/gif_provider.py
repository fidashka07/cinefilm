import json
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, urlopen

from flask import current_app


def validate_giphy_url(value):
    if not value:
        return None

    parsed = urlsplit(value.strip())
    host = (parsed.hostname or "").lower()

    if (
        parsed.scheme != "https"
        or not (host == "giphy.com" or host.endswith(".giphy.com"))
    ):
        return None

    return value.strip()


def search_gifs(query=""):
    api_key = current_app.config.get("GIPHY_API_KEY")

    if not api_key:
        raise RuntimeError("GIPHY API key is not configured.")

    query = (query or "").strip()[:100]

    endpoint = (
        "https://api.giphy.com/v1/gifs/search"
        if query
        else "https://api.giphy.com/v1/gifs/trending"
    )

    params = urlencode({
        "api_key": api_key,
        "rating": "g",
        "limit": 24,
        "q": query,
    })

    request = Request(
        f"{endpoint}?{params}",
        headers={"User-Agent": "CINEFILM/1.0"},
    )

    with urlopen(request, timeout=10) as response:
        payload = json.loads(response.read().decode("utf-8"))

    results = []

    for item in payload.get("data", []):
        images = item.get("images", {})
        preview = images.get("fixed_width", {})
        original = images.get("original", {})

        preview_url = preview.get("url")
        original_url = original.get("url")

        if not preview_url or not validate_giphy_url(original_url):
            continue

        results.append({
            "id": item.get("id"),
            "title": item.get("title") or "GIF",
            "preview": preview_url,
            "url": original_url,
        })

    return results
