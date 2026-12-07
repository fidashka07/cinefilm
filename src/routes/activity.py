from flask import Blueprint, render_template, request
from flask_login import current_user, login_required

from src.services.activity_service import SCOPE_FOLLOWING, get_feed

activity = Blueprint("activity", __name__, url_prefix="/activity")


@activity.get("/")
@login_required
def feed():
    data = get_feed(
        current_user._get_current_object(),
        scope=request.args.get("scope", SCOPE_FOLLOWING),
        page=request.args.get("page", 1, type=int),
    )

    return render_template("activity/index.html", **data)
