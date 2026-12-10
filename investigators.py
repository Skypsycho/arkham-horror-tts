"""Investigators for the Campaign Log: the official list and portrait art.

The list comes from ArkhamDB's public card API and is cached in
data/_arkhamdb_investigators.json: every investigator card except the
Revised Core Set's identical reprints. The picker shows each original, plus
another version only when it is of a different class (Carolyn Fern as a
Seeker) or has different art (2026 Core Set, novellas, some parallels) —
compared on the portraits themselves (`visible`), since many parallel cards
reuse the original painting. A portrait is the art on the left of the
investigator card's front, cropped to a square once and saved in
data/_portraits/ so ArkhamDB is asked for each card image only once.
"""
import io
import json
from collections import Counter
import re
import threading
import time
import urllib.request
from pathlib import Path

from PIL import Image

ARKHAMDB = "https://arkhamdb.com"
USER_AGENT = "ArkhamTTS/1.0"
LIST_MAX_AGE = 7 * 24 * 3600      # refresh the list weekly (new investigators)
# Bump when investigators_from_cards changes, so saved lists are rebuilt
LIST_REV = 3
REPRINT_PACKS = {"rcore"}         # same card, same art as the original
# Mean difference (0–255) between two 16×16 grey portraits below which they
# are the same painting: same art scores up to ~16 (a reframed promo), new
# art 35 and more
ART_SAME_BELOW = 25
# Bump to re-crop every saved portrait (after changing the crop below)
PORTRAIT_REV = 2
PORTRAIT_SIZE = 256
CODE_RE = re.compile(r"^[0-9]{5}[a-z]?$")
FACTIONS = ["guardian", "seeker", "rogue", "mystic", "survivor", "neutral"]


def _get(url, timeout=60):
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def _version_label(c, same_name):
    """What sets this card apart from the investigator's other versions."""
    pack = c.get("pack_name") or ""
    if c.get("alternate_of_code"):
        return f"Parallel · {pack}"
    if c.get("duplicate_of_code"):
        return f"Alternate art · {pack}"
    if c["code"].startswith("60"):
        return f"{pack} (starter deck)"
    in_pack = [o for o in same_name if (o.get("pack_name") or "") == pack
               and not o.get("duplicate_of_code") and not o.get("alternate_of_code")]
    if len(in_pack) > 1:
        # Two versions in one box: Agatha Crane (Seeker / Mystic), Hank Samson's three cards
        if len({o.get("faction_code") for o in in_pack}) > 1:
            return f"{(c.get('faction_code') or '').title()} · {pack}"
        return f"{c.get('health')} health, {c.get('sanity')} sanity · {pack}"
    return pack


def investigators_from_cards(cards):
    """ArkhamDB cards -> [{code, name, subname, faction, pack, version, original, image}]:
    every investigator card with an image except identical reprints. `version`
    tells an investigator's versions apart ("" when there is only one);
    `original` marks the one a typed name stands for (the first release)."""
    cards = [c for c in cards if c.get("type_code") == "investigator" and c.get("imagesrc")
             and (c.get("name") or "").strip()
             and not (c.get("duplicate_of_code") and c.get("pack_code") in REPRINT_PACKS)]
    by_name = {}
    for c in sorted(cards, key=lambda c: c["code"]):
        by_name.setdefault(c["name"].strip(), []).append(c)
    items = []
    for name, versions in by_name.items():
        first = next((c for c in versions if not c.get("duplicate_of_code") and not c.get("alternate_of_code")), versions[0])
        for c in versions:
            items.append({
                "code": c["code"],
                "original_code": first["code"],
                "name": name,
                "subname": c.get("subname") or "",
                "faction": c.get("faction_code") if c.get("faction_code") in FACTIONS else "neutral",
                "pack": c.get("pack_name") or "",
                "version": _version_label(c, versions) if len(versions) > 1 else "",
                "original": c is first,
                "image": c["imagesrc"],
            })
    return sorted(items, key=lambda i: (FACTIONS.index(i["faction"]), i["name"].strip('"'), not i["original"], i["code"]))


_art_differences = {}


def art_difference(portraits_dir, a, b):
    """How different two investigators' portraits are, or None while either
    hasn't been fetched yet."""
    pa, pb = portrait_path(portraits_dir, a), portrait_path(portraits_dir, b)
    key = (str(pa), str(pb))
    if key not in _art_differences:
        if not (pa.exists() and pb.exists()):
            return None
        ga = Image.open(pa).convert("L").resize((16, 16))
        gb = Image.open(pb).convert("L").resize((16, 16))
        _art_differences[key] = sum(abs(ga.getpixel((x, y)) - gb.getpixel((x, y)))
                                    for x in range(16) for y in range(16)) / 256
    return _art_differences[key]


def needs_check(items):
    """Versions whose art must be compared with their original's (same class)."""
    by_code = {i["code"]: i for i in items}
    return [i for i in items if not i.get("original", True)
            and i["faction"] == by_code.get(i.get("original_code"), i)["faction"]]


def visible(items, portraits_dir):
    """The investigators the picker shows: each original, plus versions of a
    different class or with different art. A same-class version waits until
    both portraits have been fetched. Version labels only where a name is
    shown more than once."""
    by_code = {i["code"]: i for i in items}
    unsure = {i["code"] for i in needs_check(items)}
    out = []
    for i in items:
        if i["code"] in unsure:
            d = art_difference(portraits_dir, i["original_code"], i["code"])
            if d is None or d < ART_SAME_BELOW:
                continue
        out.append(i)
    shown = Counter(i["name"] for i in out)
    return [dict(i, version=i.get("version", "") if shown[i["name"]] > 1 else "") for i in out]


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
    if cached and cached.get("rev") == LIST_REV and time.time() - cached.get("fetched", 0) < max_age:
        return cached["investigators"]
    try:
        cards = json.loads(_get(f"{ARKHAMDB}/api/public/cards/", timeout=120))
        fresh = {"rev": LIST_REV, "fetched": time.time(), "investigators": investigators_from_cards(cards)}
        tmp = cache_path.with_suffix(".tmp")
        tmp.write_text(json.dumps(fresh, ensure_ascii=False), encoding="utf-8")
        tmp.replace(cache_path)
        return fresh["investigators"]
    except Exception:
        if cached:
            return cached["investigators"]
        raise


def _upright(im):
    """Turn a card front so its text box (light parchment) is on the right and
    the art on the left. Cards stored upright are turned either way."""
    if im.width >= im.height:
        options = [im, im.rotate(180)]
    else:
        options = [im.rotate(90, expand=True), im.rotate(-90, expand=True)]

    def text_on_right(c):
        # The parchment is pale AND colourless; art can be just as bright
        # (Daisy Walker's golden halo) but is colourful
        px = c.convert("HSV").resize((40, 28)).load()

        def parchment(xs):
            return sum(1 for x in xs for y in range(4, 26) if px[x, y][2] > 150 and px[x, y][1] < 70) / (len(xs) * 22)
        return parchment(range(23, 40)) - parchment(range(0, 17))

    return max(options, key=text_on_right)


def crop_portrait(image_bytes):
    """The square portrait from an investigator card front (JPEG bytes).
    Card fronts are landscape with the art on the left, below the name; a few
    are stored upright (rotated a quarter turn)."""
    im = _upright(Image.open(io.BytesIO(image_bytes)).convert("RGB"))
    w, h = im.size
    side = int(h * 0.6)
    left, top = int(w * 0.04), int(h * 0.175)
    im = im.crop((left, top, left + side, top + side)).resize((PORTRAIT_SIZE, PORTRAIT_SIZE), Image.LANCZOS)
    out = io.BytesIO()
    im.save(out, "JPEG", quality=85)
    return out.getvalue()


def portrait_path(portraits_dir, code):
    return Path(portraits_dir) / f"{code}-r{PORTRAIT_REV}.jpg"


# One card download at a time: the picker asks for many portraits at once
# (plus the background warm-up), and ArkhamDB drops some parallel requests
_download_lock = threading.Lock()


class Busy(Exception):
    """Another portrait is being downloaded: ask again in a moment."""


def ensure_portrait(portraits_dir, investigator, attempts=3, wait=None):
    """Path of the saved portrait, downloading and cropping the card once.
    With `wait` (seconds), gives up with Busy rather than queueing longer
    behind other downloads (a web request shouldn't hold a server thread)."""
    path = portrait_path(portraits_dir, investigator["code"])
    if path.exists():
        return path
    if not _download_lock.acquire(timeout=-1 if wait is None else wait):
        raise Busy()
    try:
        if path.exists():          # saved while this request waited
            return path
        for attempt in range(attempts):
            try:
                data = crop_portrait(_get(ARKHAMDB + investigator["image"]))
                break
            except Exception:
                if attempt == attempts - 1:
                    raise
                time.sleep(1 + attempt)
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(f".{threading.get_ident()}.tmp")
        tmp.write_bytes(data)
        tmp.replace(path)
    finally:
        _download_lock.release()
    return path
