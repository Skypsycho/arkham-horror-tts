"""Investigators for the Campaign Log: the official list and portrait art.

The list comes from ArkhamDB's public card API (every investigator card,
reprints and alternate versions folded into the original) and is cached in
data/_arkhamdb_investigators.json. A portrait is the art on the left of the
investigator card's front, cropped to a square once and saved in
data/_portraits/ so ArkhamDB is asked for each card image only once.
"""
import io
import json
import re
import time
import urllib.request
from pathlib import Path

from PIL import Image

ARKHAMDB = "https://arkhamdb.com"
USER_AGENT = "ArkhamTTS/1.0"
LIST_MAX_AGE = 7 * 24 * 3600      # refresh the list weekly (new investigators)
# Bump to re-crop every saved portrait (after changing the crop below)
PORTRAIT_REV = 1
PORTRAIT_SIZE = 256
CODE_RE = re.compile(r"^[0-9]{5}[a-z]?$")
FACTIONS = ["guardian", "seeker", "rogue", "mystic", "survivor", "neutral"]


def _get(url, timeout=60):
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def investigators_from_cards(cards):
    """ArkhamDB cards → [{code, name, subname, faction, pack, image}], one per
    investigator: reprints (duplicate_of), parallel/alternate versions and
    later re-releases under the same name are left out (the original's art)."""
    found = {}
    for c in sorted(cards, key=lambda c: c.get("code", "")):
        if c.get("type_code") != "investigator" or not c.get("imagesrc"):
            continue
        if c.get("duplicate_of_code") or c.get("alternate_of_code"):
            continue
        name = (c.get("name") or "").strip()
        if not name or name in found:
            continue
        found[name] = {
            "code": c["code"],
            "name": name,
            "subname": c.get("subname") or "",
            "faction": c.get("faction_code") if c.get("faction_code") in FACTIONS else "neutral",
            "pack": c.get("pack_name") or "",
            "image": c["imagesrc"],
        }
    return sorted(found.values(), key=lambda i: (FACTIONS.index(i["faction"]), i["name"].strip('"')))


def load_list(cache_path, max_age=LIST_MAX_AGE):
    """The cached list, fetched from ArkhamDB when missing or stale. A stale
    cache is still returned if ArkhamDB can't be reached."""
    cache_path = Path(cache_path)
    cached = None
    if cache_path.exists():
        try:
            cached = json.loads(cache_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            cached = None
    if cached and time.time() - cached.get("fetched", 0) < max_age:
        return cached["investigators"]
    try:
        cards = json.loads(_get(f"{ARKHAMDB}/api/public/cards/", timeout=120))
        fresh = {"fetched": time.time(), "investigators": investigators_from_cards(cards)}
        tmp = cache_path.with_suffix(".tmp")
        tmp.write_text(json.dumps(fresh, ensure_ascii=False), encoding="utf-8")
        tmp.replace(cache_path)
        return fresh["investigators"]
    except Exception:
        if cached:
            return cached["investigators"]
        raise


def crop_portrait(image_bytes):
    """The square portrait from an investigator card front (JPEG bytes).
    Card fronts are landscape with the art on the left, below the name; a few
    are stored upright (rotated a quarter turn)."""
    im = Image.open(io.BytesIO(image_bytes)).convert("RGB")
    if im.height > im.width:
        im = im.rotate(90, expand=True)
    w, h = im.size
    side = int(h * 0.6)
    left, top = int(w * 0.04), int(h * 0.175)
    im = im.crop((left, top, left + side, top + side)).resize((PORTRAIT_SIZE, PORTRAIT_SIZE), Image.LANCZOS)
    out = io.BytesIO()
    im.save(out, "JPEG", quality=85)
    return out.getvalue()


def portrait_path(portraits_dir, code):
    return Path(portraits_dir) / f"{code}-r{PORTRAIT_REV}.jpg"


def ensure_portrait(portraits_dir, investigator):
    """Path of the saved portrait, downloading and cropping the card once."""
    path = portrait_path(portraits_dir, investigator["code"])
    if not path.exists():
        data = crop_portrait(_get(ARKHAMDB + investigator["image"]))
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_bytes(data)
        tmp.replace(path)
    return path
