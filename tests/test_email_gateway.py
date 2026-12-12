import pytest

from src.services import email_service as es


def test_factory_picks_adapter(app):
    assert isinstance(es.get_email_gateway(), es.BrevoGateway)
    app.config["EMAIL_BACKEND"] = "console"
    assert isinstance(es.get_email_gateway(), es.ConsoleGateway)
    app.config["EMAIL_BACKEND"] = "bogus"
    with pytest.raises(RuntimeError):
        es.get_email_gateway()


def test_unconfigured_brevo_does_not_send(app):
    assert es.email_is_configured() is False
    assert es.send_email("a@b.c", "s", "b") is False


def test_brevo_adapter_translates_payload(app, monkeypatch):
    app.config.update(BREVO_API_KEY="k", MAIL_DEFAULT_SENDER="from@x.io")
    captured = {}

    class Resp:
        def raise_for_status(self):
            pass

    def fake_post(url, json, headers, timeout):
        captured.update(url=url, json=json, headers=headers)
        return Resp()

    monkeypatch.setattr(es.requests, "post", fake_post)

    assert es.send_email("to@x.io", "Hi", "text", html="<b>x</b>") is True
    assert captured["url"] == es.BREVO_URL
    assert captured["json"]["to"] == [{"email": "to@x.io"}]
    assert captured["json"]["htmlContent"] == "<b>x</b>"
    assert captured["headers"]["api-key"] == "k"


def test_console_gateway(app):
    app.config["EMAIL_BACKEND"] = "console"
    assert es.send_email("a@b.c", "s", "b") is True
    assert es.send_email("", "s", "b") is False
