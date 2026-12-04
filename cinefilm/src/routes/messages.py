from datetime import datetime, timezone

from flask import Blueprint, flash, redirect, render_template, url_for
from flask_login import current_user, login_required
from sqlalchemy import and_, case, func, or_
from sqlalchemy.exc import SQLAlchemyError

from src.extensions import db, limiter
from src.forms import MessageForm
from src.models import Message, User
from src.services.email_service import send_email

messages = Blueprint("messages", __name__, url_prefix="/messages")

CONVERSATION_MESSAGE_LIMIT = 100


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


@messages.route("/<string:username>", methods=["GET", "POST"])
@login_required
@limiter.limit("30 per minute", methods=["POST"])
def conversation(username):
    other = User.query.filter_by(username=username).first_or_404()

    if other.id == current_user.id:
        flash("You cannot send messages to yourself.", "error")
        return redirect(url_for("messages.inbox"))

    form = MessageForm()

    if form.validate_on_submit():
        db.session.add(
            Message(
                sender_id=current_user.id,
                recipient_id=other.id,
                body=form.body.data.strip(),
            )
        )
        db.session.commit()

        recipient_email = (other.email or "").strip()
        email_sent = False
        if recipient_email:
            conversation_url = (
                "https://cinefilm-c1ec.onrender.com"
                + url_for(
                    "messages.conversation",
                    username=other.username,
                )
            )
            email_sent = send_email(
                recipient_email,
                f"New message from {current_user.display_name or current_user.username} on CINEFILM",
                "You have received a new message on CINEFILM.\n\n"
                f"From: {current_user.display_name or current_user.username} (@{current_user.username})\n"
                f"Message: {form.body.data.strip()[:300]}\n\n"
                f"Open your conversation: {conversation_url}\n\n"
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
