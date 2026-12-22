import os
from flask import Flask, render_template
from markupsafe import escape

from src import models
from src.config import Config
from src.extensions import (
    csrf,
    db,
    limiter,
    login_manager,
    migrate,
)
from src.routes.activity import activity
from src.routes.admin import admin
from src.routes.auth import auth
from src.routes.comments import comments
from src.routes.discover import discover
from src.routes.letterboxd_import import letterboxd
from src.routes.messages import messages
from src.routes.movies import movies
from src.routes.notifications import notifications
from src.routes.profiles import profiles
from src.routes.wrapped import wrapped


@login_manager.user_loader
def load_user(user_id):
    try:
        return db.session.get(models.User, int(user_id))
    except (ValueError, TypeError):
        return None


def create_app(config_class=Config):
    app = Flask(__name__)
    app.config.from_object(config_class)

    db.init_app(app)
    migrate.init_app(app, db)
    login_manager.init_app(app)
    csrf.init_app(app)
    limiter.init_app(app)

    login_manager.login_view = "auth.login"
    login_manager.login_message_category = "info"

    app.register_blueprint(activity)
    app.register_blueprint(admin)
    app.register_blueprint(auth)
    app.register_blueprint(movies)
    app.register_blueprint(comments)
    app.register_blueprint(discover)
    app.register_blueprint(profiles)
    app.register_blueprint(notifications)
    app.register_blueprint(messages)
    app.register_blueprint(wrapped)
    app.register_blueprint(letterboxd)

    @app.route("/")
    def index():
        if os.getenv("RENDER") == "true" :
            raise RuntimeError ("Pw8 demo failure")
            
        return render_template("index.html")


    @app.route("/greet/<name>")
    def greet(name):
        """Returns a personalized greeting. Updated for PW7 deployment test."""
        return f"Hello, {escape(name)}!"

    return app
