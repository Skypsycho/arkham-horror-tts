"""Campaign progress (visited files, time passed), stored on the server."""
import json

import pytest

import app as appmod


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(appmod, "DATA_DIR", tmp_path)
    monkeypatch.setattr(appmod, "AUDIO_DIR", tmp_path / "audio")
    monkeypatch.setattr(appmod, "COVERS_DIR", tmp_path / "_covers")
    monkeypatch.setitem(appmod.app.config, "AUTH_DISABLED", True)
    (tmp_path / "tsk.json").write_text(json.dumps([]), encoding="utf-8")
    return appmod.app.test_client()


def test_empty_progress(client):
    assert client.get("/api/campaign/tsk/progress").json == {"visited": [], "time": 0}


def test_visit_time_and_reset(client):
    client.post("/api/campaign/tsk/progress", json={"visit": "11–B"})
    client.post("/api/campaign/tsk/progress", json={"visit": "11–B"})
    client.post("/api/campaign/tsk/progress", json={"visit": "16–D"})
    r = client.post("/api/campaign/tsk/progress", json={"time": 7}).json
    assert r == {"visited": ["11–B", "16–D"], "time": 7}
    r = client.post("/api/campaign/tsk/progress", json={"visit": "11–B", "visited": False}).json
    assert r["visited"] == ["16–D"]
    assert client.post("/api/campaign/tsk/progress", json={"time": -3}).json["time"] == 0
    assert client.post("/api/campaign/tsk/progress", json={"time": "x"}).status_code == 400
    assert client.post("/api/campaign/tsk/progress", json={"reset": True}).json == {"visited": [], "time": 0}


def test_unknown_campaign(client):
    assert client.post("/api/campaign/nope/progress", json={"time": 1}).status_code == 404


def test_delete_campaign_clears_progress(client, tmp_path):
    client.post("/api/campaign/tsk/progress", json={"time": 4})
    client.delete("/api/campaign/tsk", json={"keep_audio": True})
    saved = json.loads((tmp_path / "_progress.json").read_text(encoding="utf-8"))
    assert "tsk" not in saved
