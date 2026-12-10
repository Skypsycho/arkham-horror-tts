"""Investigators for the Campaign Log: the ArkhamDB list (reprints and
alternate versions folded in), portrait crops and their endpoints (no network)."""
import io
import json
import time

import pytest
from PIL import Image

import app as appmod
import companion
import investigators


def card(code, name, faction="guardian", **kw):
    c = {"code": code, "name": name, "subname": "The " + name.split()[-1], "type_code": "investigator",
         "faction_code": faction, "pack_name": "Core Set", "imagesrc": f"/bundles/cards/{code}.png"}
    c.update(kw)
    return c


CARDS = [
    card("01001", "Roland Banks"),
    card("01501", "Roland Banks", duplicate_of_code="01001"),      # revised core reprint
    card("90024", "Roland Banks", alternate_of_code="01001"),      # parallel version
    card("98001", "Jenny Barnes", "rogue"),                        # later re-release under the same name…
    card("02003", "Jenny Barnes", "rogue"),                        # …the original wins
    card("01003", '"Skids" O\'Toole', "rogue"),
    card("11068b", "Lost Homunculus", "neutral", imagesrc=None),   # no image: left out
    {"code": "01006", "name": "Roland's .38 Special", "type_code": "asset", "imagesrc": "/x.png"},
]


def test_list_keeps_one_version_per_investigator():
    items = investigators.investigators_from_cards(CARDS)
    assert [(i["code"], i["name"]) for i in items] == [
        ("01001", "Roland Banks"), ("02003", "Jenny Barnes"), ("01003", '"Skids" O\'Toole')]
    assert items[0]["faction"] == "guardian" and items[0]["image"] == "/bundles/cards/01001.png"


def _card_png(w, h):
    im = Image.new("RGB", (w, h), "white")
    out = io.BytesIO()
    im.save(out, "PNG")
    return out.getvalue()


@pytest.mark.parametrize("size", [(418, 300), (1048, 738), (756, 1064)])
def test_portrait_is_a_square(size):
    im = Image.open(io.BytesIO(investigators.crop_portrait(_card_png(*size))))
    assert im.size == (investigators.PORTRAIT_SIZE, investigators.PORTRAIT_SIZE) and im.format == "JPEG"


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(appmod, "DATA_DIR", tmp_path)
    monkeypatch.setattr(appmod, "PORTRAITS_DIR", tmp_path / "_portraits")
    monkeypatch.setitem(appmod.app.config, "TESTING", True)   # no background warm-up
    monkeypatch.setitem(appmod.app.config, "AUTH_DISABLED", True)
    fetched = []

    def fake_get(url, timeout=60):
        fetched.append(url)
        if url.endswith("/api/public/cards/"):
            return json.dumps(CARDS).encode()
        return _card_png(418, 300)

    monkeypatch.setattr(investigators, "_get", fake_get)
    return appmod.app.test_client(), fetched, tmp_path


def test_endpoints_cache_the_list_and_portraits(client):
    c, fetched, data_dir = client
    names = [i["name"] for i in c.get("/api/investigators").json]
    assert names == ["Roland Banks", "Jenny Barnes", '"Skids" O\'Toole']
    c.get("/api/investigators")
    assert sum(u.endswith("/cards/") for u in fetched) == 1          # cached in data/
    assert (data_dir / "_arkhamdb_investigators.json").exists()
    r = c.get("/api/investigator/01001/portrait.jpg")
    assert r.status_code == 200 and r.mimetype == "image/jpeg"
    c.get("/api/investigator/01001/portrait.jpg")
    assert sum("bundles/cards/01001" in u for u in fetched) == 1     # cropped once
    assert c.get("/api/investigator/99999/portrait.jpg").status_code == 404
    assert c.get("/api/investigator/..%2Fx/portrait.jpg").status_code == 404


def test_stale_list_is_used_when_arkhamdb_is_down(tmp_path, monkeypatch):
    cache = tmp_path / "_arkhamdb_investigators.json"
    cache.write_text(json.dumps({"fetched": time.time() - 30 * 24 * 3600,
                                 "investigators": [{"code": "01001", "name": "Roland Banks"}]}), encoding="utf-8")

    def down(url, timeout=60):
        raise OSError("no network")

    monkeypatch.setattr(investigators, "_get", down)
    assert investigators.load_list(cache)[0]["name"] == "Roland Banks"


def test_playthrough_investigators_keep_their_card():
    pt = companion.new_playthrough(investigators=[{"player": "Sky", "name": "Roland Banks", "code": "01001"}])
    assert pt["investigators"][0]["code"] == "01001"
    companion.apply_ops(pt, [{"op": "inv", "idx": 0, "field": "code", "value": "02003"},
                             {"op": "inv_add", "name": "Agnes Baker", "code": "01004"}])
    assert [i["code"] for i in pt["investigators"]] == ["02003", "01004"]
