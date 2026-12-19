import json

from flask import (
    Blueprint,
    current_app,
    flash,
    redirect,
    render_template,
    request,
    url_for,
)
from flask_login import current_user, login_required, logout_user
from sqlalchemy import or_

from src.extensions import db
from src.forms import ProfileForm
from src.models import Comment, CommentLike, Message, Notification, User
from src.models.associations import user_follows
from src.routes.auth import is_safe_redirect_url
from src.services.library import FILM_SORTS, get_user_diary, get_user_films
from src.services.notification_service import NotificationService
from src.services.profile_themes import PROFILE_THEMES, DEFAULT_THEME, theme_for
from src.services.taste_match import compare_users
from src.services.avatar_storage import upload_avatar, delete_avatar

profiles = Blueprint("profiles", __name__)


@profiles.route("/u/<string:username>")
def view_profile(username):
    user = User.query.filter_by(username=username).first_or_404()

    taste_dna = []

    if user.is_patron:
        genre_stats = {}

        for rating in user.ratings:
            if not rating.movie:
                continue

            for genre in rating.movie.genres:
                stats = genre_stats.setdefault(
                    genre.name, {"total": 0.0, "count": 0}
                )
                stats["total"] += rating.score
                stats["count"] += 1

        ranked = sorted(
            (
                {
                    "name": name,
                    "average": stats["total"] / stats["count"],
                    "count": stats["count"],
                }
                for name, stats in genre_stats.items()
            ),
            key=lambda item: (item["average"], item["count"]),
            reverse=True,
        )[:6]

        max_average = ranked[0]["average"] if ranked else 0

        for item in ranked:
            item["percentage"] = (
                round(item["average"] / max_average * 100)
                if max_average else 0
            )
            taste_dna.append(item)

    return render_template(
        "profiles/profile.html",
        profile=user,
        taste_dna=taste_dna,
        profile_theme=theme_for(user),
        profile_themes=PROFILE_THEMES,
        selected_theme=theme_for(user) or DEFAULT_THEME,
        is_owner=current_user.is_authenticated
        and current_user.id == user.id,
    )


@profiles.get("/u/<string:username>/films")
def view_films(username):
    user = User.query.filter_by(username=username).first_or_404()

    library = get_user_films(
        user,
        sort=request.args.get("sort", "recent"),
        page=request.args.get("page", 1, type=int),
    )

    return render_template(
        "profiles/films.html",
        profile=user,
        is_owner=current_user.is_authenticated
        and current_user.id == user.id,
        sort_options=FILM_SORTS,
        **library,
    )


@profiles.get("/u/<string:username>/diary")
def view_diary(username):
    user = User.query.filter_by(username=username).first_or_404()

    diary = get_user_diary(
        user,
        year=request.args.get("year", type=int),
    )

    return render_template(
        "profiles/diary.html",
        profile=user,
        is_owner=current_user.is_authenticated
        and current_user.id == user.id,
        **diary,
    )


@profiles.get("/u/<string:username>/comments")
def view_comments(username):
    profile = User.query.filter_by(username=username).first_or_404()
    page = max(request.args.get("page", 1, type=int), 1)
    per_page = 20

    query = (
        Comment.query
        .filter_by(user_id=profile.id, deleted_at=None)
        .order_by(Comment.created_at.desc(), Comment.id.desc())
    )

    pagination = query.paginate(
        page=page, per_page=per_page, error_out=False
    )

    items = []
    for comment in pagination.items:
        if comment.movie is None:
            continue

        items.append({
            "comment": comment,
            "movie": comment.movie,
            "score": next(
                (
                    rating.score for rating in profile.ratings
                    if rating.movie_id == comment.movie_id
                ),
                None,
            ),
            "reply_to": comment.parent.user if comment.parent else None,
            "likes": len(comment.likes),
            "replies": len(comment.replies),
        })

    return render_template(
        "profiles/comments.html",
        profile=profile,
        items=items,
        total=query.count(),
        page=pagination.page,
        pages=pagination.pages,
        is_owner=(
            current_user.is_authenticated
            and current_user.id == profile.id
        ),
    )


@profiles.get("/u/<string:username>/templates")
@login_required
def view_templates(username):
    profile = User.query.filter_by(username=username).first_or_404()

    if current_user.id != profile.id:
        return redirect(
            url_for("profiles.view_profile", username=username)
        )

    return render_template(
        "profiles/templates.html",
        profile=profile,
        is_owner=True,
        profile_themes=PROFILE_THEMES,
        selected_theme=theme_for(profile) or DEFAULT_THEME,
    )


@profiles.get("/u/<string:username>/taste-match")
@login_required
def taste_match(username):
    other = User.query.filter_by(username=username).first_or_404()

    if other.id == current_user.id:
        flash(
            "Taste Match compares you with other members. "
            "Visit someone else's profile to try it.",
            "error",
        )
        return redirect(
            url_for("profiles.view_profile", username=current_user.username)
        )

    match = compare_users(current_user._get_current_object(), other)

    return render_template(
        "profiles/taste_match.html",
        match=match,
        me=current_user,
        other=other,
    )



@profiles.post("/u/<string:username>/theme")
@login_required
def update_profile_theme(username):
    user = User.query.filter_by(username=username).first_or_404()

    if current_user.id != user.id:
        flash("You can only change your own profile template.", "error")
        return redirect(url_for("profiles.view_templates", username=username))

    if not current_user.is_patron:
        flash("Saving profile templates is a Patron feature.", "error")
        return redirect(url_for("profiles.view_templates", username=username))

    selected = request.form.get("profile_theme")

    if selected not in PROFILE_THEMES:
        flash("Please select a valid template.", "error")
        return redirect(url_for("profiles.view_templates", username=username))

    current_user.profile_theme = (
        None if selected == DEFAULT_THEME else selected
    )
    db.session.commit()

    flash("Your profile template has been updated.", "success")
    return redirect(url_for("profiles.view_templates", username=username))


@profiles.route("/profile/edit", methods=["GET", "POST"])
@login_required
def edit_profile():
    form = ProfileForm()
    form.profile_theme.choices = [(key, data["label"]) for key, data in PROFILE_THEMES.items()]

    if form.validate_on_submit():
        for field in ("website_url", "instagram_url"):
            value = (getattr(form, field).data or "").strip()

            if value and not value.startswith(("https://", "http://")):
                form.errors.setdefault(field, []).append(
                    "Please enter a valid URL starting with http:// or https://."
                )

        if form.errors:
            return render_template("profiles/edit.html", form=form, profile_themes=PROFILE_THEMES, selected_theme=(form.profile_theme.data or theme_for(current_user) or DEFAULT_THEME))
        uploaded_avatar_url = None

        if form.avatar.data and form.avatar.data.filename:
            try:
                uploaded_avatar_url = upload_avatar(form.avatar.data)
            except Exception:
                flash(
                    "Could not upload your profile picture. Please try again.",
                    "error",
                )
                return render_template("profiles/edit.html", form=form, profile_themes=PROFILE_THEMES, selected_theme=(form.profile_theme.data or theme_for(current_user) or DEFAULT_THEME))

        if current_user.is_patron and form.profile_theme.data in PROFILE_THEMES:
            current_user.profile_theme = (
                None if form.profile_theme.data == DEFAULT_THEME
                else form.profile_theme.data
            )

        current_user.display_name = (form.display_name.data or "").strip() or None
        current_user.bio = (form.bio.data or "").strip() or None
        current_user.cover_text = (form.cover_text.data or "").strip() or None

        if uploaded_avatar_url:
            current_user.avatar_url = uploaded_avatar_url

        current_user.website_url = (form.website_url.data or "").strip() or None
        current_user.instagram_url = (form.instagram_url.data or "").strip() or None

        current_user.favorite_genres = [
            item.strip()
            for item in (form.favorite_genres.data or "").splitlines()            if item.strip()
        ][:10]

        raw_top_movies = (form.top_movies.data or "").strip()

        try:
            selected_movies = json.loads(raw_top_movies) if raw_top_movies else []
        except json.JSONDecodeError:
            selected_movies = raw_top_movies.splitlines()

        saved_movies = []

        if isinstance(selected_movies, list):
            for movie in selected_movies:
                if isinstance(movie, str) and movie.strip():
                    saved_movies.append(movie.strip())

                elif isinstance(movie, dict):
                    try:
                        tmdb_id = int(movie.get("tmdb_id"))
                        title = str(movie.get("title", "")).strip()

                        if tmdb_id > 0 and title:
                            saved_movies.append({
                                "tmdb_id": tmdb_id,
                                "title": title[:200],
                                "poster_path": movie.get("poster_path"),
                            })
                    except (TypeError, ValueError):
                        continue

                if len(saved_movies) == 5:
                    break

        current_user.top_movies = saved_movies

        raw_top_actors = (form.top_actors.data or "").strip()

        try:
            selected_actors = json.loads(raw_top_actors) if raw_top_actors else []
        except json.JSONDecodeError:
            selected_actors = []

        saved_actors = []

        if isinstance(selected_actors, list):
            for actor in selected_actors:
                if not isinstance(actor, dict):
                    continue

                try:
                    tmdb_id = int(actor.get("tmdb_id"))
                    name = str(actor.get("name", "")).strip()

                    if tmdb_id > 0 and name:
                        saved_actors.append({
                            "tmdb_id": tmdb_id,
                            "name": name[:200],
                            "profile_path": actor.get("profile_path"),
                        })
                except (TypeError, ValueError):
                    continue

                if len(saved_actors) == 5:
                    break

        current_user.top_actors = saved_actors

        db.session.commit()

        flash("Your profile has been updated.", "success")

        return redirect(
            url_for("profiles.view_profile", username=current_user.username)
        )

    if not form.is_submitted():
        form.profile_theme.data = theme_for(current_user) or DEFAULT_THEME
        form.display_name.data = current_user.display_name or ""
        form.bio.data = current_user.bio or ""
        form.cover_text.data = current_user.cover_text or ""
        form.website_url.data = current_user.website_url or ""
        form.instagram_url.data = current_user.instagram_url or ""

        form.favorite_genres.data = "\n".join(
            current_user.favorite_genres or []
        )

        form.top_movies.data = json.dumps(
            current_user.top_movies or []
        )

        form.top_actors.data = json.dumps(
            current_user.top_actors or []
        )

    return render_template("profiles/edit.html", form=form, profile_themes=PROFILE_THEMES, selected_theme=(form.profile_theme.data or theme_for(current_user) or DEFAULT_THEME))

@profiles.post("/profile/avatar/remove")
@login_required
def remove_avatar():
    old_avatar_url = current_user.avatar_url

    if not old_avatar_url:
        flash("You don't have a profile picture to remove.", "info")
        return redirect(url_for("profiles.edit_profile"))

    # Remove the avatar from the user's profile first.
    current_user.avatar_url = None
    db.session.commit()

    # Try to delete the old image from Cloudinary.
    try:
        delete_avatar(old_avatar_url)
    except Exception:
        flash(
            "Your profile picture was removed, but the stored image "
            "could not be deleted.",
            "warning",
        )
        return redirect(url_for("profiles.edit_profile"))

    flash("Your profile picture has been removed.", "success")

    return redirect(url_for("profiles.edit_profile"))

@profiles.post("/profile/delete")
@login_required
def delete_account():
    confirmation = request.form.get("confirm_username", "").strip()

    if confirmation != current_user.username:
        flash("Username confirmation does not match.", "error")
        return redirect(url_for("profiles.edit_profile"))

    user_id = current_user.id

    try:
        # Delete sent and received messages.
        Message.query.filter(
            or_(
                Message.sender_id == user_id,
                Message.recipient_id == user_id,
            )
        ).delete(synchronize_session=False)

        # Delete notifications this user triggered for other members.
        Notification.query.filter(
            Notification.actor_id == user_id
        ).delete(synchronize_session=False)

        # Delete follower/following relationships.
        db.session.execute(
            db.delete(user_follows).where(
                or_(
                    user_follows.c.follower_id == user_id,
                    user_follows.c.followed_id == user_id,
                )
            )
        )

        # Delete the user and related ORM-cascaded records.
        db.session.delete(current_user)
        db.session.commit()

    except Exception:
        db.session.rollback()
        flash("Account deletion failed. Please try again.", "error")
        return redirect(url_for("profiles.edit_profile"))

    logout_user()
    flash("Your account has been permanently deleted.", "success")

    return redirect("/")

PEOPLE_LIMIT = 48


def _escape_like(value):
    return (
        value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    )


@profiles.get("/people")
def people():
    query = request.args.get("q", "").strip()[:50]

    users_query = User.query

    if current_user.is_authenticated:
        users_query = users_query.filter(User.id != current_user.id)

    if query:
        pattern = f"%{_escape_like(query)}%"
        users_query = users_query.filter(
            or_(
                User.username.ilike(pattern, escape="\\"),
                User.display_name.ilike(pattern, escape="\\"),
            )
        )

    users = users_query.order_by(User.username).limit(PEOPLE_LIMIT).all()

    return render_template("profiles/people.html", users=users, query=query)


def _after_follow_redirect(username):
    target = request.form.get("next")

    if target and is_safe_redirect_url(target):
        return redirect(target)

    return redirect(url_for("profiles.view_profile", username=username))


@profiles.post("/u/<string:username>/follow")
@login_required
def follow_user(username):
    user = User.query.filter_by(username=username).first_or_404()

    if current_user.id == user.id:
        flash("You cannot follow yourself.", "error")
        return redirect(url_for("profiles.view_profile", username=username))

    if not current_user.is_following(user):
        current_user.following.append(user)
        db.session.commit()

        try:
            NotificationService.notify_follow(
                current_user._get_current_object(),
                user,
            )
        except Exception:
            # A failed alert must never block the follow itself.
            db.session.rollback()
            current_app.logger.exception(
                "Could not create follower notification."
            )

        flash(f"You are now following {user.username}.", "success")

    return _after_follow_redirect(username)


@profiles.post("/u/<string:username>/unfollow")
@login_required
def unfollow_user(username):
    user = User.query.filter_by(username=username).first_or_404()

    if current_user.is_following(user):
        current_user.following.remove(user)
        db.session.commit()
        flash(f"You unfollowed {user.username}.", "success")

    return _after_follow_redirect(username)


@profiles.get("/u/<string:username>/followers")
def view_followers(username):
    user = User.query.filter_by(username=username).first_or_404()

    return render_template(
        "profiles/followers.html",
        profile=user,
        users=user.followers,
        heading="Followers",
    )


@profiles.get("/u/<string:username>/following")
def view_following(username):
    user = User.query.filter_by(username=username).first_or_404()

    return render_template(
        "profiles/followers.html",
        profile=user,
        users=user.following,
        heading="Following",
    )
