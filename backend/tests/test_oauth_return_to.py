"""Sign-in returns to the client that started it, never to arbitrary sites."""

from app.auth import oauth


def test_login_remembers_allowed_return_origin(client):
    r = client.get(
        "/api/auth/github/login",
        params={"redirect_to": "http://localhost:5050/?x=1#frag"},
        follow_redirects=False,
    )
    assert r.status_code in (302, 307)
    assert r.headers["location"].startswith("https://github.com/login/oauth/authorize")
    from urllib.parse import unquote

    assert unquote(r.cookies.get(oauth.RETURN_TO_COOKIE)) == "http://localhost:5050/"


def test_login_ignores_foreign_return_origin(client):
    r = client.get(
        "/api/auth/github/login",
        params={"redirect_to": "https://evil.example/steal"},
        follow_redirects=False,
    )
    assert oauth.RETURN_TO_COOKIE not in r.cookies


def test_safe_return_to_rules():
    assert oauth._safe_return_to("http://localhost:5050") == "http://localhost:5050/"
    assert oauth._safe_return_to("http://localhost:3000/dash") == "http://localhost:3000/dash"  # FRONTEND_URL
    assert oauth._safe_return_to("http://localhost:5051/") is None
    assert oauth._safe_return_to("javascript:alert(1)") is None
    assert oauth._safe_return_to("//evil.example") is None
    assert oauth._safe_return_to(None) is None


def test_callback_chosen_by_sign_in_host(client, monkeypatch):
    from urllib.parse import parse_qs, unquote, urlsplit

    from app.core.config import settings

    monkeypatch.setattr(settings, "GITHUB_OAUTH_REDIRECT_URI", "http://localhost:8001/api/auth/github/callback")
    monkeypatch.setattr(settings, "GITHUB_OAUTH_REDIRECT_URIS", "https://demo.ngrok-free.dev/api/auth/github/callback")

    def redirect_uri(host):
        r = client.get("/api/auth/github/login", headers={"host": host}, follow_redirects=False)
        sent = parse_qs(urlsplit(r.headers["location"]).query)["redirect_uri"][0]
        assert unquote(r.cookies.get(oauth.REDIRECT_URI_COOKIE)) == sent  # remembered for the callback
        return sent

    assert redirect_uri("localhost:8001") == "http://localhost:8001/api/auth/github/callback"
    assert redirect_uri("demo.ngrok-free.dev") == "https://demo.ngrok-free.dev/api/auth/github/callback"
    # Unknown host: never an arbitrary URL, always the configured default.
    assert redirect_uri("evil.example") == "http://localhost:8001/api/auth/github/callback"
