from datetime import date

from flask import Blueprint, abort, current_app, redirect, render_template, url_for
from flask_login import current_user, login_required

from src.services.cinetwin import find_cinetwin
from src.services.tmdb_client import TMDBClient
from src.services.wrapped import (
    available_years,
    build_wrapped,
    collect_events,
    default_year,
)

wrapped = Blueprint("wrapped", __name__, url_prefix="/wrapped")


def _tmdb_fetcher():
    """A ``tmdb_id -> details`` callable, or ``None`` without a TMDB token."""
    try:
        client = TMDBClient(
            token=current_app.config.get("TMDB_READ_ACCESS_TOKEN"),
            base_url=current_app.config["TMDB_BASE_URL"],
        )
    except (ValueError, KeyError):
        return None

    return client.get_movie_details


@wrapped.get("/")
@login_required
def index():
    years = available_years(current_user)

    return redirect(
        url_for("wrapped.story", year=default_year(years))
    )


@wrapped.get("/<int:year>")
@login_required
def story(year):
    if year < 1900 or year > date.today().year:
        abort(404)

    events = collect_events(current_user)
    years = available_years(current_user, events)

    data = build_wrapped(
        current_user._get_current_object(),
        year,
        fetch=_tmdb_fetcher(),
        events=events,
    )

    twin = find_cinetwin(current_user._get_current_object()) if data else None

    return render_template(
        "wrapped/story.html",
        data=data,
        year=year,
        years=years,
        twin=twin,
    )
