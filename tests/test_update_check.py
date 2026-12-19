"""Settings → "Check for updates now": POST /api/update-check asks Watchtower
to look for a new image. The updater is faked, no network."""
import pytest

import app as appmod


class FakeResponse:
    status = 200

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setitem(appmod.app.config, "AUTH_DISABLED", True)
    monkeypatch.setenv("WATCHTOWER_TOKEN", "tok")
    monkeypatch.delenv("WATCHTOWER_URL", raising=False)
    return appmod.app.test_client()


def test_calls_watchtower_with_the_token(client, monkeypatch):
    seen = {}

    def fake_urlopen(req, timeout=None):
        seen["url"] = req.full_url
        seen["method"] = req.get_method()
        seen["auth"] = req.get_header("Authorization")
        return FakeResponse()

    monkeypatch.setattr(appmod.urllib.request, "urlopen", fake_urlopen)
    r = client.post("/api/update-check")
    assert r.status_code == 200
    assert r.json == {"ok": True, "finished": True}
    assert seen == {"url": "http://watchtower:8080/v1/update", "method": "POST",
                    "auth": "Bearer tok"}


def test_unreachable_updater_is_reported(client, monkeypatch):
    def fake_urlopen(req, timeout=None):
        raise OSError("connection refused")

    monkeypatch.setattr(appmod.urllib.request, "urlopen", fake_urlopen)
    r = client.post("/api/update-check")
    assert r.status_code == 502
    assert "connection refused" in r.json["error"]


def test_slow_update_answers_before_it_finishes(client, monkeypatch):
    """Watchtower restarts the app while it answers: don't wait for it."""
    import threading
    release = threading.Event()

    def fake_urlopen(req, timeout=None):
        release.wait(5)
        return FakeResponse()

    monkeypatch.setattr(appmod, "UPDATE_CHECK_WAIT", 0.05)
    monkeypatch.setattr(appmod.urllib.request, "urlopen", fake_urlopen)
    r = client.post("/api/update-check")
    release.set()
    assert r.status_code == 200
    assert r.json == {"ok": True, "finished": False}


def test_without_a_token_it_is_not_set_up(client, monkeypatch):
    monkeypatch.delenv("WATCHTOWER_TOKEN")
    assert client.post("/api/update-check").status_code == 400


def test_guests_cannot_trigger_it(client, monkeypatch):
    monkeypatch.setitem(appmod.app.config, "AUTH_ROLE", "guest")
    assert client.post("/api/update-check").status_code == 403
