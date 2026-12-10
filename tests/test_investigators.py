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
    card("01501", "Roland Banks", duplicate_of_code="01001", pack_code="rcore"),   # Revised Core reprint
    card("90024", "Roland Banks", alternate_of_code="01001"),      # parallel version
    card("98001", "Jenny Barnes", "rogue"),                        # later re-release under the same name…
    card("02003", "Jenny Barnes", "rogue"),                        # …the original wins
    card("01003", '"Skids" O\'Toole', "rogue"),
    card("11068b", "Lost Homunculus", "neutral", imagesrc=None),   # no image: left out
    {"code": "01006", "name": "Roland's .38 Special", "type_code": "asset", "imagesrc": "/x.png"},
]


def test_list_has_every_version_but_reprints():
    items = investigators.investigators_from_cards(CARDS)
    # 01501 (Revised Core reprint) is left out; the first release is the original
    assert [(i["code"], i["original"]) for i in items] == [
        ("01001", True), ("90024", False), ("02003", True), ("98001", False), ("01003", True)]
    assert items[0]["faction"] == "guardian" and items[0]["image"] == "/bundles/cards/01001.png"
    assert items[1]["version"] == "Parallel · Core Set" and items[4]["version"] == ""


def _portrait(tmp, code, shade):
    path = investigators.portrait_path(tmp, code)
    path.parent.mkdir(parents=True, exist_ok=True)
    im = Image.new("L", (64, 64), shade)
    im.paste(255 - shade, (0, 0, 32, 64))
    im.convert("RGB").save(path, "JPEG")


def test_picker_shows_new_class_or_new_art(tmp_path):
    """Originals always; another version only with a different class, or with
    different art once both portraits were compared."""
    investigators._art_differences.clear()
    cards = [card("05001", "Carolyn Fern", pack_name="The Circle Undone"),
             card("60251", "Carolyn Fern", "seeker", pack_name="Carolyn Fern"),          # other class
             card("01001", "Roland Banks"),
             card("90024", "Roland Banks", alternate_of_code="01001", pack_name="By the Book"),   # same art
             card("02003", "Jenny Barnes", "rogue"),
             card("98001", "Jenny Barnes", "rogue", pack_name="Hour of the Huntress"),   # new art
             card("01003", "Skids", "rogue")]
    items = investigators.investigators_from_cards(cards)
    shown = lambda: [(i["code"], i["version"]) for i in investigators.visible(items, tmp_path)]
    # portraits not fetched yet: same-class versions wait
    assert [c for c, _ in shown()] == ["05001", "01001", "60251", "02003", "01003"]
    for code in ("05001", "60251", "01001", "90024", "02003"):
        _portrait(tmp_path, code, 40)
    _portrait(tmp_path, "98001", 200)
    assert shown() == [("05001", "The Circle Undone"), ("01001", ""), ("60251", "Carolyn Fern (starter deck)"),
                       ("02003", "Core Set"), ("98001", "Hour of the Huntress"), ("01003", "")]


def test_version_labels():
    cards = [card("05001", "Carolyn Fern", pack_name="The Circle Undone"),
             card("60251", "Carolyn Fern", "seeker", pack_name="Carolyn Fern"),
             card("98010", "Carolyn Fern", pack_name="To Fight the Black Wind", duplicate_of_code="05001", pack_code="tftbw"),
             card("11007", "Agatha Crane", "seeker", pack_name="The Drowned City"),
             card("11008", "Agatha Crane", "mystic", pack_name="The Drowned City"),
             card("10016a", "Hank Samson", "survivor", pack_name="Hemlock Vale", health=4, sanity=6),
             card("10016b", "Hank Samson", "survivor", pack_name="Hemlock Vale", health=6, sanity=4)]
    v = {i["code"]: i["version"] for i in investigators.investigators_from_cards(cards)}
    assert v["05001"] == "The Circle Undone" and v["60251"] == "Carolyn Fern (starter deck)"
    assert v["98010"] == "Alternate art · To Fight the Black Wind"
    assert v["11007"] == "Seeker · The Drowned City" and v["11008"] == "Mystic · The Drowned City"
    assert v["10016a"] == "4 health, 6 sanity · Hemlock Vale"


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
    # same-class versions (parallel Roland, Jenny's novella art) wait until their art was compared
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
    cache.write_text(json.dumps({"rev": investigators.LIST_REV, "fetched": time.time() - 30 * 24 * 3600,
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


def test_portrait_download_is_retried(tmp_path, monkeypatch):
    calls = []

    def flaky(url, timeout=60):
        calls.append(url)
        if len(calls) < 2:
            raise OSError("connection reset")
        return _card_png(418, 300)

    monkeypatch.setattr(investigators, "_get", flaky)
    monkeypatch.setattr(investigators.time, "sleep", lambda s: None)
    path = investigators.ensure_portrait(tmp_path, {"code": "01001", "image": "/bundles/cards/01001.png"})
    assert path.exists() and len(calls) == 2


def test_busy_portrait_answers_503(client, monkeypatch):
    c, fetched, data_dir = client
    c.get("/api/investigators")
    investigators._download_lock.acquire()
    try:
        r = c.get("/api/investigator/02003/portrait.jpg")   # would wait 3 s, then give up
    finally:
        investigators._download_lock.release()
    assert r.status_code == 503 and r.headers["Retry-After"] == "3"
    assert c.get("/api/investigator/02003/portrait.jpg").status_code == 200


@pytest.mark.parametrize("bright", ["top", "bottom", "left", "right"])
def test_cards_are_turned_text_box_right(bright):
    """Card fronts have the light text box on the right; upright cards are
    stored turned either way (Hank Samson, the parallel Roland Banks)."""
    upright = bright in ("top", "bottom")
    w, h = (300, 420) if upright else (420, 300)
    im = Image.new("L", (w, h), 20)
    box = {"top": (0, 0, w, h // 2), "bottom": (0, h // 2, w, h),
           "left": (0, 0, w // 2, h), "right": (w // 2, 0, w, h)}[bright]
    im.paste(240, box)
    out = investigators._upright(im.convert("RGB")).convert("L")
    assert out.width > out.height
    assert out.getpixel((out.width - 5, out.height // 2)) > out.getpixel((5, out.height // 2))


def test_bright_colourful_art_is_not_the_text_box():
    """Parallel Daisy Walker: the art (golden halo) is as bright as the text
    box; the parchment is the pale, colourless side. Stored upright, text on top."""
    im = Image.new("RGB", (300, 420), (235, 190, 40))          # bright yellow art
    im.paste((236, 230, 214), (0, 0, 300, 180))                 # parchment on top
    out = investigators._upright(im)
    assert out.width > out.height
    right, left = out.getpixel((out.width - 5, out.height // 2)), out.getpixel((5, out.height // 2))
    assert right == (236, 230, 214) and left == (235, 190, 40)
