"""Campaign display names and the old "Ungrouped" scenario in /api/library."""
import json

import pytest

import app as appmod


@pytest.fixture
def env(tmp_path, monkeypatch):
    data_dir = tmp_path / "data"
    data_dir.mkdir()
    monkeypatch.setattr(appmod, "DATA_DIR", data_dir)
    monkeypatch.setattr(appmod, "AUDIO_DIR", tmp_path / "audio")
    monkeypatch.setattr(appmod, "UPLOAD_DIR", tmp_path / "uploads")
    monkeypatch.setattr(appmod, "COVERS_DIR", data_dir / "_covers")
    monkeypatch.setattr(appmod, "CAMPAIGN_META_FILE", data_dir / "_campaign_meta.json")
    monkeypatch.setitem(appmod.app.config, "AUTH_DISABLED", True)
    return appmod.app.test_client(), data_dir


def write(data_dir, cid, data):
    (data_dir / f"{cid}.json").write_text(json.dumps(data), encoding="utf-8")


def test_default_names():
    assert appmod._default_campaign_name("night_of_the_zealot") == "Night of the Zealot"
    assert appmod._default_campaign_name("the_path_to_carcosa") == "The Path to Carcosa"
    assert appmod._default_campaign_name("the_dream-eaters_campaign_a") == "The Dream-Eaters (Campaign A)"
    assert appmod._default_campaign_name("the_house_of_the_dead") == "The House of the Dead"
    assert appmod._default_campaign_name("rise-of-the_old_ones") == "Rise-Of-The Old Ones"


def test_custom_name_wins(env):
    client, data_dir = env
    write(data_dir, "the_path_to_carcosa", [])
    write(data_dir, "night_of_the_zealot", [])
    (data_dir / "_campaign_meta.json").write_text(json.dumps({"night_of_the_zealot": {"name": "Core Set"}}))
    names = {c["id"]: c["name"] for c in client.get("/api/library").json}
    assert names == {"the_path_to_carcosa": "The Path to Carcosa", "night_of_the_zealot": "Core Set"}


def test_ungrouped_becomes_campaign_intro(env):
    client, data_dir = env
    entry = {"label": "entry_1", "display_label": "Campaign Intro", "text": "x",
             "audio_file": "The Path To Carcosa/Ungrouped/Entry 1.mp3"}
    write(data_dir, "the_path_to_carcosa", [
        {"scenario": "Ungrouped", "scenario_folder": "ungrouped", "entries": [entry]},
        {"scenario": "Prologue", "scenario_folder": "prologue", "entries": []},
    ])
    data = client.get("/api/campaign/the_path_to_carcosa").json
    assert [s["scenario"] for s in data] == ["Campaign Intro", "Prologue"]
    saved = json.loads((data_dir / "the_path_to_carcosa.json").read_text(encoding="utf-8"))
    assert saved[0]["scenario"] == "Campaign Intro"
    # the audio file keeps its path
    assert saved[0]["entries"][0]["audio_file"] == "The Path To Carcosa/Ungrouped/Entry 1.mp3"


def test_audio_path_with_hash_is_served(env, tmp_path):
    # Scarlet Keys case files: "File #11–B: Dead Heat" → folder with a "#"
    client, _ = env
    folder = tmp_path / "audio" / "The Scarlet Keys" / "File #11–B Dead Heat"
    folder.mkdir(parents=True)
    (folder / "Intro.mp3").write_bytes(b"ID3")
    r = client.get("/audio/The%20Scarlet%20Keys/File%20%2311%E2%80%93B%20Dead%20Heat/Intro.mp3")
    assert r.status_code == 200
    r.close()
