from functools import wraps
from datetime import UTC, datetime, timedelta

from flask import (
    Blueprint, abort, current_app, redirect,
    render_template, request, url_for, flash
)
from flask_login import current_user, login_required
from sqlalchemy import or_, select

from src.extensions import db
from src.models import (
    Comment, CommentLike, DiaryEntry, Genre, Message,
    Movie, MovieLike, Notification, Rating, Review,
    User, WatchlistEntry
)

admin = Blueprint("admin", __name__, url_prefix="/admin")


def admin_required(view):
    @wraps(view)
    @login_required
    def wrapped(*args, **kwargs):
        allowed = current_app.config.get("ADMIN_EMAILS", set())
        email = (current_user.email or "").strip().lower()

        if email not in allowed:
            abort(403)

        return view(*args, **kwargs)
    return wrapped


DATASETS = {
    "users": {
        "title": "Members", "model": User,
        "columns": ["id", "username", "email", "display_name", "is_patron", "created_at"],
        "search": ["username", "email", "display_name"],
    },
    "movies": {
        "title": "Movies", "model": Movie,
        "columns": ["id", "tmdb_id", "title", "release_date", "vote_average", "popularity"],
        "search": ["title", "original_title"],
    },
    "genres": {
        "title": "Genres", "model": Genre,
        "columns": ["id", "tmdb_id", "name"],
        "search": ["name"],
    },
    "reviews": {
        "title": "Reviews", "model": Review,
        "columns": ["id", "user_id", "movie_id", "content", "contains_spoilers", "created_at"],
        "search": ["content"],
    },
    "ratings": {
        "title": "Ratings", "model": Rating,
        "columns": ["id", "user_id", "movie_id", "score", "created_at"],
        "search": [],
    },
    "comments": {
        "title": "Comments", "model": Comment,
        "columns": ["id", "user_id", "movie_id", "parent_id", "body", "has_spoiler", "created_at"],
        "search": ["body"],
    },
    "comment-likes": {
        "title": "Comment Likes", "model": CommentLike,
        "columns": ["id", "user_id", "comment_id", "created_at"],
        "search": [],
    },
    "movie-likes": {
        "title": "Movie Likes", "model": MovieLike,
        "columns": ["id", "user_id", "movie_id", "created_at"],
        "search": [],
    },
    "diary": {
        "title": "Diary Entries", "model": DiaryEntry,
        "columns": ["id", "user_id", "movie_id", "watched_on", "is_rewatch", "notes"],
        "search": ["notes"],
    },
    "watchlist": {
        "title": "Watchlist", "model": WatchlistEntry,
        "columns": ["id", "user_id", "movie_id", "added_at"],
        "search": [],
    },
    "messages": {
        "title": "Messages", "model": Message,
        "columns": ["id", "sender_id", "recipient_id", "body", "created_at", "read_at"],
        "search": ["body"],
    },
    "notifications": {
        "title": "Notifications", "model": Notification,
        "columns": [
            "id", "user_id", "actor_id", "movie_id",
            "notification_type", "message", "created_at",
            "read_at", "email_sent_at"
        ],
        "search": ["message", "notification_type"],
    },
}


def get_stats():
    return {
        "users": User.query.count(),
        "patrons": User.query.filter_by(is_patron=True).count(),
        "movies": Movie.query.count(),
        "genres": Genre.query.count(),
        "reviews": Review.query.count(),
        "ratings": Rating.query.count(),
        "comments": Comment.query.count(),
        "comment_likes": CommentLike.query.count(),
        "movie_likes": MovieLike.query.count(),
        "diary": DiaryEntry.query.count(),
        "watchlist": WatchlistEntry.query.count(),
        "messages": Message.query.count(),
        "notifications": Notification.query.count(),
    }


def get_analytics(days=7):
    days = 30 if days == 30 else 7
    today = datetime.now(UTC).date()
    start = today - timedelta(days=days - 1)
    start_dt = datetime.combine(start, datetime.min.time(), tzinfo=UTC)

    models = {
        "Members": User,
        "Reviews": Review,
        "Ratings": Rating,
        "Comments": Comment,
    }

    labels = [
        (start + timedelta(days=i)).strftime("%b %d")
        for i in range(days)
    ]
    series = {}

    for label, model in models.items():
        moments = db.session.execute(
            select(model.created_at).where(model.created_at >= start_dt)
        ).scalars().all()

        counts = {}
        for moment in moments:
            if moment:
                day = moment.date()
                counts[day] = counts.get(day, 0) + 1

        series[label] = [
            counts.get(start + timedelta(days=i), 0)
            for i in range(days)
        ]

    return {"labels": labels, "series": series, "days": days}


@admin.route("/")
@admin_required
def dashboard():
    search = request.args.get("q", "").strip()
    query = User.query

    if search:
        pattern = f"%{search}%"
        query = query.filter(or_(
            User.username.ilike(pattern),
            User.email.ilike(pattern),
            User.display_name.ilike(pattern),
        ))

    users = query.order_by(User.created_at.desc()).limit(50).all()
    days = 30 if request.args.get("days", type=int) == 30 else 7

    return render_template(
        "admin/dashboard.html",
        stats=get_stats(),
        users=users,
        search=search,
        datasets=DATASETS,
        analytics=get_analytics(days),
    )


@admin.route("/data/<string:dataset>")
@admin_required
def data_view(dataset):
    config = DATASETS.get(dataset)
    if config is None:
        abort(404)

    model = config["model"]
    query = model.query
    search = request.args.get("q", "").strip()

    if search and config["search"]:
        pattern = f"%{search}%"
        query = query.filter(or_(*[
            getattr(model, field).ilike(pattern)
            for field in config["search"]
        ]))

    pagination = query.order_by(model.id.desc()).paginate(
        page=request.args.get("page", 1, type=int),
        per_page=25,
        error_out=False,
    )

    return render_template(
        "admin/data.html",
        stats=get_stats(),
        datasets=DATASETS,
        dataset=dataset,
        config=config,
        pagination=pagination,
        columns=config["columns"],
        search=search,
    )


@admin.post("/users/<int:user_id>/patron")
@admin_required
def toggle_patron(user_id):
    user = db.session.get(User, user_id)
    if user is None:
        abort(404)

    user.is_patron = not user.is_patron
    db.session.commit()
    return redirect(url_for("admin.dashboard", q=request.form.get("q", "")))


@admin.post("/users/<int:user_id>/admin")
@admin_required
def toggle_admin(user_id):
    user = db.session.get(User, user_id)
    if user is None:
        abort(404)

    user.has_admin_badge = not user.has_admin_badge
    db.session.commit()
    return redirect(url_for("admin.dashboard", q=request.form.get("q", "")))


@admin.post("/moderation/<string:kind>/<int:item_id>/delete")
@admin_required
def moderate_delete(kind, item_id):
    if kind == "comment":
        item = db.session.get(Comment, item_id)
        if item is None:
            abort(404)

        if item.is_deleted:
            flash("This comment has already been removed.", "info")
            return redirect(url_for("admin.data_view", dataset="comments"))

        has_replies = (
            item.parent_id is None
            and Comment.query.filter_by(parent_id=item.id).count() > 0
        )

        if has_replies:
            item.deleted_at = datetime.now(UTC)
            item.body = ""
            item.media_url = None
            item.media_type = None
            item.has_spoiler = False
            item.likes.clear()
        else:
            parent = item.parent

            if parent is not None and parent.is_deleted:
                remaining = Comment.query.filter(
                    Comment.parent_id == parent.id,
                    Comment.id != item.id,
                ).count()

                if remaining == 0:
                    db.session.delete(parent)
                else:
                    db.session.delete(item)
            else:
                db.session.delete(item)

        db.session.commit()
        flash("Comment moderated successfully.", "success")
        return redirect(url_for("admin.data_view", dataset="comments"))

    if kind == "review":
        item = db.session.get(Review, item_id)
        if item is None:
            abort(404)

        db.session.delete(item)
        db.session.commit()
        flash("Review deleted successfully.", "success")
        return redirect(url_for("admin.data_view", dataset="reviews"))

    abort(404)
