"""Tests for the home page and the greeting route."""


def test_index_route(client):
    """The '/' route returns the HTML home page."""
    response = client.get("/")

    assert response.status_code == 200
    assert response.content_type.startswith("text/html")
    assert b"CINEFILM" in response.data


def test_greet_route(client):
    """The '/greet/<name>' route returns a personalized greeting."""
    response = client.get("/greet/TestUser")

    assert response.status_code == 200
    assert response.data == b"Hello, TestUser!"


def test_greet_route_with_another_name(client):
    """The greeting changes depending on the name in the URL."""
    response = client.get("/greet/Fidan")

    assert response.status_code == 200
    assert response.data == b"Hello, Fidan!"


def test_unknown_route_returns_404(client):
    """A route that does not exist returns 404 Not Found."""
    response = client.get("/this-page-does-not-exist")

    assert response.status_code == 404

def test_fail_on_purpose():
    assert 1 == 2
