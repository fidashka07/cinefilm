import pytest

from src import create_app
from src.config import Config
from src.extensions import db


class TestConfig(Config):
    TESTING = True
    SECRET_KEY = "test-secret-key"
    SQLALCHEMY_DATABASE_URI = "sqlite://"
    WTF_CSRF_ENABLED = False
    RATELIMIT_ENABLED = False

    # Never send real email from the test suite.
    EMAIL_BACKEND = "brevo"
    BREVO_API_KEY = None
    MAIL_DEFAULT_SENDER = None


@pytest.fixture
def app():
    app = create_app(TestConfig)

    with app.app_context():
        db.create_all()

        yield app

        db.session.remove()
        db.drop_all()


@pytest.fixture
def client(app):
    return app.test_client()