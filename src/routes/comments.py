from functools import wraps

from flask import Blueprint, jsonify, request
from flask_login import current_user

from src.extensions import db, limiter
from src.models import Comment
from src.services import comment_service as service
from src.services.comment_service import CommentError
from src.services.avatar_storage import upload_social_media
from src.services.gif_provider import search_gifs, validate_giphy_url

comments = Blueprint("comments", __name__, url_prefix="/movies")


def api_login_required(view):
    """Like @login_required, but answers fetch() calls with JSON, not a redirect."""

    @wraps(view)
    def wrapper(*args, **kwargs):
        if not current_user.is_authenticated:
            return jsonify({"error": "Please log in to do that."}), 401

        return view(*args, **kwargs)

    return wrapper


@comments.get("/gifs")
@limiter.limit("30 per minute")
def gif_search():
    try:
        return jsonify({"gifs": search_gifs(request.args.get("q", ""))})
    except Exception:
        return jsonify({"error": "GIF search is temporarily unavailable."}), 503


@comments.errorhandler(CommentError)
def handle_comment_error(error):
    return jsonify({"error": error.message}), error.status


def _viewer_id():
    return current_user.id if current_user.is_authenticated else None


def _movie_or_404(tmdb_id):
    movie = service.find_movie(tmdb_id)

    if movie is None:
        raise CommentError("Movie not found.", 404)

    return movie


def _comment_or_404(comment_id):
    comment = db.session.get(Comment, comment_id)

    if comment is None:
        raise CommentError("Comment not found.", 404)

    return comment


# ---------------------------------------------------------------- comments


@comments.get("/<int:tmdb_id>/comments")
def list_comments(tmdb_id):
    movie = _movie_or_404(tmdb_id)

    sort = request.args.get("sort", service.SORT_NEW)
    page = request.args.get("page", 1, type=int) or 1

    data = service.list_comments(movie, _viewer_id(), sort, page)
    data["film"] = service.movie_like_state(movie, _viewer_id())
    data["viewer"] = (
        service.serialize_user(current_user._get_current_object())
        if current_user.is_authenticated
        else None
    )

    return jsonify(data)


@comments.post("/<int:tmdb_id>/comments")
@api_login_required
@limiter.limit("20 per minute")
def create_comment(tmdb_id):
    movie = _movie_or_404(tmdb_id)

    if request.is_json:
        data = request.get_json(silent=True) or {}
        media_file = None
    else:
        data = request.form
        media_file = request.files.get("media")

    media_url = media_type = None
    gif_url = validate_giphy_url(data.get("gif_url"))

    if data.get("gif_url") and not gif_url:
        raise CommentError("Invalid GIF URL.", 400)

    if media_file and media_file.filename:
        try:
            media_url, media_type = upload_social_media(
                media_file, "cinefilm/comments"
            )
        except (ValueError, RuntimeError) as error:
            raise CommentError(str(error), 400)
    elif gif_url:
        media_url, media_type = gif_url, "gif"

    parent_id = data.get("parent_id")
    if parent_id not in (None, "", "null"):
        if request.is_json:
            if isinstance(parent_id, bool) or not isinstance(parent_id, int):
                raise CommentError("Invalid comment to reply to.")
        else:
            if not isinstance(parent_id, str) or not parent_id.isdigit():
                raise CommentError("Invalid comment to reply to.")
            parent_id = int(parent_id)
    else:
        parent_id = None

    spoiler_value = data.get("has_spoiler", False)
    has_spoiler = spoiler_value is True or str(spoiler_value).lower() in {
        "true", "1", "on"
    }

    comment = service.create_comment(
        current_user._get_current_object(),
        movie,
        data.get("body"),
        parent_id,
        has_spoiler,
        media_url,
        media_type,
    )

    return jsonify(
        {"comment": service.serialize_comments([comment], _viewer_id())[0]}
    ), 201


@comments.get("/comments/<int:comment_id>/replies")
def list_replies(comment_id):
    comment = _comment_or_404(comment_id)

    return jsonify({"replies": service.list_replies(comment, _viewer_id())})


@comments.delete("/comments/<int:comment_id>")
@api_login_required
def delete_comment(comment_id):
    comment = _comment_or_404(comment_id)

    placeholder = service.delete_comment(
        current_user._get_current_object(), comment
    )

    return jsonify({"deleted": True, "placeholder": placeholder})


# ------------------------------------------------------------------- likes


@comments.route("/comments/<int:comment_id>/like", methods=["POST", "DELETE"])
@api_login_required
@limiter.limit("120 per minute")
def like_comment(comment_id):
    comment = _comment_or_404(comment_id)

    return jsonify(
        service.set_comment_like(
            current_user._get_current_object(),
            comment,
            liked=request.method == "POST",
        )
    )


@comments.route("/<int:tmdb_id>/like", methods=["POST", "DELETE"])
@api_login_required
@limiter.limit("120 per minute")
def like_movie(tmdb_id):
    movie = _movie_or_404(tmdb_id)

    return jsonify(
        service.set_movie_like(
            current_user._get_current_object(),
            movie,
            liked=request.method == "POST",
        )
    )
