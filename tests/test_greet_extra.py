"""Extra tests for the greeting route."""


def test_greet_route_with_long_name(client):
    """The greeting also works with another name."""
    response = client.get("/greet/Aziza")

    assert response.status_code == 200
    assert response.data == b"Hello, Aziza!"
