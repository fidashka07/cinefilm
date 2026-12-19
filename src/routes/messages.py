from datetime import datetime, timezone

from flask import Blueprint, current_app, flash, jsonify, redirect, render_template, request, url_for
from flask_login import current_user, login_required
from sqlalchemy import and_, case, func, or_
from sqlalchemy.exc import SQLAlchemyError

from src.extensions import db, limiter
from src.forms import MessageForm
from src.models import Message, User
from src.services.email_service import send_email
from src.services.avatar_storage import upload_social_media
from src.services.gif_provider import validate_giphy_url
from src.services.movie_service import MovieService
from src.services.tmdb_client import TMDBClient, TMDBError

messages = Blueprint("messages", __name__, url_prefix="/messages")

CONVERSATION_MESSAGE_LIMIT = 1000

def get_movie_service():
    client = TMDBClient(
        token=current_app.config["TMDB_READ_ACCESS_TOKEN"],
        base_url=current_app.config["TMDB_BASE_URL"],
    )
    return MovieService(client)


@messages.app_context_processor
def inject_unread_messages_count():
    """Makes `unread_messages_count` available in every template (navbar)."""
    if not current_user.is_authenticated:
        return {"unread_messages_count": 0}

    try:
        count = Message.query.filter(
            Message.recipient_id == current_user.id,
            Message.read_at.is_(None),
        ).count()
    except SQLAlchemyError:
        # e.g. the migration has not been applied yet: keep the site usable.
        db.session.rollback()
        count = 0

    return {"unread_messages_count": count}


@messages.get("/")
@login_required
def inbox():
    me = current_user.id

    other_id = case(
        (Message.sender_id == me, Message.recipient_id),
        else_=Message.sender_id,
    )

    latest_per_conversation = (
        db.session.query(func.max(Message.id).label("last_id"))
        .filter(or_(Message.sender_id == me, Message.recipient_id == me))
        .group_by(other_id)
        .subquery()
    )

    last_messages = (
        Message.query.join(
            latest_per_conversation,
            Message.id == latest_per_conversation.c.last_id,
        )
        .order_by(Message.id.desc())
        .all()
    )

    unread_by_sender = dict(
        db.session.query(Message.sender_id, func.count(Message.id))
        .filter(Message.recipient_id == me, Message.read_at.is_(None))
        .group_by(Message.sender_id)
        .all()
    )

    conversations = []

    for message in last_messages:
        from_me = message.sender_id == me
        other = message.recipient if from_me else message.sender

        conversations.append(
            {
                "user": other,
                "last_message": message,
                "from_me": from_me,
                "unread": unread_by_sender.get(other.id, 0),
            }
        )

    return render_template(
        "messages/inbox.html",
        conversations=conversations,
    )


@messages.post("/share-movie")
@login_required
@limiter.limit("20 per minute")
def share_movie():
    payload = request.get_json(silent=True) or {}
    try:
        tmdb_id = int(payload.get("tmdb_id", 0))
        recipient_ids = list(dict.fromkeys(int(value) for value in payload.get("recipient_ids", [])))
    except (TypeError, ValueError):
        return jsonify({"error": "Invalid movie or recipient selection."}), 400

    if tmdb_id <= 0 or not recipient_ids:
        return jsonify({"error": "Choose a movie and at least one person."}), 400
    if len(recipient_ids) > 30 or current_user.id in recipient_ids:
        return jsonify({"error": "Invalid recipient selection."}), 400

    followed_ids = {user.id for user in current_user.following}
    if not set(recipient_ids).issubset(followed_ids):
        return jsonify({"error": "You can only share films with people you follow."}), 403

    try:
        movie = get_movie_service().tmdb.get_movie_details(tmdb_id)
    except TMDBError:
        current_app.logger.exception("Unable to fetch movie for DM sharing.")
        return jsonify({"error": "Movie information is temporarily unavailable."}), 502

    recipients = User.query.filter(User.id.in_(recipient_ids)).all()
    messages_created = []
    for recipient in recipients:
        message = Message(
            sender_id=current_user.id,
            recipient_id=recipient.id,
            body="",
            movie_tmdb_id=tmdb_id,
            movie_title=movie.get("title") or "Untitled movie",
            movie_poster_path=movie.get("poster_path"),
            movie_release_date=movie.get("release_date"),
        )
        db.session.add(message)
        messages_created.append(message)

    db.session.commit()
    return jsonify({"message": "Movie shared successfully.", "sent": len(messages_created)}), 201


@messages.get("/share-recipients")
@login_required
def share_recipients():
    people = sorted(current_user.following, key=lambda user: (user.display_name or user.username).casefold())
    return jsonify({"people": [{
        "id": user.id,
        "username": user.username,
        "name": user.display_name or user.username,
        "avatar_url": user.avatar_url,
    } for user in people]})


@messages.route("/<string:username>", methods=["GET", "POST"])
@login_required
@limiter.limit("30 per minute", methods=["POST"])
def conversation(username):
    other = User.query.filter_by(username=username).first_or_404()

    if other.id == current_user.id:
        flash("You cannot send messages to yourself.", "error")
        return redirect(url_for("messages.inbox"))

    form = MessageForm()

    if request.method == "POST":
        submitted_body = (form.body.data or "").strip()
        submitted_media = request.files.get("media")
        submitted_gif = (request.form.get("gif_url") or "").strip()
        if not submitted_body and not (
            (submitted_media and submitted_media.filename) or submitted_gif
        ):
            form.body.process_errors = ["Write a message or attach an image/GIF."]

    if form.validate_on_submit() and (
        (form.body.data or "").strip()
        or (request.files.get("media") and request.files["media"].filename)
        or (request.form.get("gif_url") or "").strip()
    ):
        body = (form.body.data or "").strip()
        media_file = request.files.get("media")
        media_url = media_type = None
        gif_url = (request.form.get("gif_url") or "").strip()

        if gif_url:
            media_url = validate_giphy_url(gif_url)
            if not media_url:
                flash("Invalid GIF URL.", "error")
                return redirect(
                    url_for("messages.conversation", username=other.username)
                )
            media_type = "gif"

        if media_file and media_file.filename:
            try:
                media_url, media_type = upload_social_media(
                    media_file, "cinefilm/messages"
                )
            except (ValueError, RuntimeError) as error:
                flash(str(error), "error")
                return redirect(
                    url_for("messages.conversation", username=other.username)
                )

        if not body and not media_url:
            flash("Write a message or attach an image/GIF.", "error")
            return redirect(
                url_for("messages.conversation", username=other.username)
            )

        db.session.add(
            Message(
                sender_id=current_user.id,
                recipient_id=other.id,
                body=body,
                media_url=media_url,
                media_type=media_type,
            )
        )
        db.session.commit()

        recipient_email = (other.email or "").strip()
        email_sent = False
        if recipient_email:
            conversation_url = (
                "https://cinefilm-c1ec.onrender.com"
                + url_for("messages.conversation", username=other.username)
            )
            message_preview = body[:300] if body else "Sent an image/GIF attachment."
            email_sent = send_email(
                recipient_email,
                f"New message from {current_user.display_name or current_user.username} on CINEFILM",
                "You have received a new message on CINEFILM.\\n\\n"
                f"From: {current_user.display_name or current_user.username} (@{current_user.username})\\n"
                f"Message: {message_preview}\\n\\n"
                f"Open your conversation: {conversation_url}\\n\\n"
                "Log in to CINEFILM to reply.",
            )

        if email_sent:
            flash("Message sent. An email notification was sent too.", "success")
        else:
            flash(
                "Message sent in CINEFILM, but the email notification could not be sent.",
                "info",
            )

        return redirect(
            url_for("messages.conversation", username=other.username)
        )

    Message.query.filter_by(
        sender_id=other.id,
        recipient_id=current_user.id,
        read_at=None,
    ).update({"read_at": datetime.now(timezone.utc)})
    db.session.commit()

    thread = (
        Message.query.filter(
            or_(
                and_(
                    Message.sender_id == current_user.id,
                    Message.recipient_id == other.id,
                ),
                and_(
                    Message.sender_id == other.id,
                    Message.recipient_id == current_user.id,
                ),
            )
        )
        .order_by(Message.id.desc())
        .limit(CONVERSATION_MESSAGE_LIMIT)
        .all()
    )
    thread.reverse()

    return render_template(
        "messages/conversation.html",
        other=other,
        thread=thread,
        form=form,
    )
