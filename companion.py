"""Campaign companion: each group's playthrough of a campaign and its Campaign Log.

A campaign can have several playthroughs (one per group). Each one holds what
the printed Campaign Log holds — investigators (XP, trauma, story cards,
killed/insane), Campaign Notes (recorded or crossed out), named lists
("Sacrificed to Yog-Sothoth"), counters, the chaos bag, which scenarios were
played with which resolution — plus The Scarlet Keys' state (files visited,
time passed and the letters written under it, the bearer of each Key).

The state is changed only through operations (`apply_ops`), so every device
sends small changes and the server applies them under a lock. Recording a
resolution sends a batch of operations with a `record` title; those batches
can be undone.

Campaign-specific rules (what each resolution records, which passage to read,
setup changes) live in campaign_rules/<campaign_id>.json and are evaluated by the
frontend.
"""
import copy
import json
import time
import uuid
from pathlib import Path

DEFINITIONS_DIR = Path(__file__).parent / "campaign_rules"

TOKENS = ["+1", "0", "-1", "-2", "-3", "-4", "-5", "-6", "-7", "-8",
          "skull", "cultist", "tablet", "elder_thing", "autofail", "elder_sign",
          "bless", "curse", "frost"]
INV_NUMBERS = ("xp", "earned", "physical", "mental")
INV_TEXTS = ("player", "name", "code", "assets", "status")   # code: ArkhamDB card (portrait)
STATUSES = ("", "killed", "insane")
MAX_INVESTIGATORS = 4      # in the campaign at once; the killed/insane stay listed
MAX_LISTED = 12
UNDO_DEPTH = 30
# Fields an undo restores (everything but the history itself)
STATE_FIELDS = ("group", "difficulty", "investigators", "notes", "lists", "counters",
                "chaos", "scenarios", "next", "visited", "time", "time_marks", "keys", "stolen",
                "free_notes")
TIME_BOXES = 35           # The Scarlet Keys: boxes under "Time Passed"


def _now():
    return time.strftime("%Y-%m-%dT%H:%M:%S")


def _text(value, limit=300):
    return str(value if value is not None else "").strip()[:limit]


def _int(value, lo=-999, hi=999):
    try:
        return max(lo, min(hi, int(value)))
    except (TypeError, ValueError):
        raise ValueError("expected a number")


def load_definition(campaign_id):
    path = DEFINITIONS_DIR / f"{campaign_id}.json"
    if not path.is_file():
        return None
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def new_investigator(player="", name="", code=""):
    return {"player": _text(player, 80), "name": _text(name, 80), "code": _text(code, 12),
            "xp": 0, "earned": 0, "physical": 0, "mental": 0, "assets": "", "status": "", "supplies": {}}


def new_playthrough(group="", difficulty="", chaos=None, investigators=None):
    now = _now()
    pt = {
        "id": uuid.uuid4().hex[:8],
        "group": _text(group, 80) or "Group 1",
        "difficulty": _text(difficulty, 20),
        "created": now,
        "updated": now,
        "investigators": [],
        "notes": [],          # [{"text", "crossed", "scenario"}]
        "lists": {},          # {list key: [names]}
        "counters": {},       # {counter key: n}
        "chaos": {},          # {token: count}
        "scenarios": [],      # [{"key": scenario name, "resolution": label, "at"}] in play order
        "next": None,         # scenario the last record pointed to
        "visited": [],        # Scarlet Keys: file codes / scenario names
        "time": 0,            # Scarlet Keys: boxes filled under Time Passed
        "time_marks": {},     # Scarlet Keys: letters written under a box ({"θ": 14}, δ = a time marker)
        "keys": {},           # Scarlet Keys: {Key name: bearer} (an investigator's or a character's name)
        "stolen": {},         # Scarlet Keys: {Key name: bearer before it was stolen} (status report ζ)
        "free_notes": "",
        "history": [],        # [{"at", "title", "scenario"}] one per recorded batch
        "undo": [],           # state before each of the last UNDO_DEPTH records
    }
    for t, n in (chaos or {}).items():
        if t in TOKENS:
            pt["chaos"][t] = _int(n, 0, 30)
    for inv in (investigators or [])[:MAX_INVESTIGATORS]:
        if isinstance(inv, dict):
            pt["investigators"].append(new_investigator(inv.get("player"), inv.get("name"), inv.get("code")))
    return pt


def normalize_campaign(raw):
    """One campaign's stored progress → {"playthroughs": [...]}.

    The first version stored {"visited": [...], "time": n} per campaign (Scarlet
    Keys map); that becomes the campaign's first playthrough."""
    if isinstance(raw, dict) and isinstance(raw.get("playthroughs"), list):
        pts = []
        for p in raw["playthroughs"]:
            if isinstance(p, dict) and p.get("id"):
                base = new_playthrough()
                base.update(p)
                pts.append(base)
        return {"playthroughs": pts}
    pts = []
    if isinstance(raw, dict) and (raw.get("visited") or raw.get("time")):
        pt = new_playthrough("Group 1")
        pt["visited"] = [str(k) for k in raw.get("visited") or []]
        pt["time"] = int(raw.get("time") or 0)
        pts.append(pt)
    return {"playthroughs": pts}


def find(campaign, pid):
    for p in campaign["playthroughs"]:
        if p["id"] == pid:
            return p
    return None


def latest(campaign):
    """The most recently changed playthrough (default when none is chosen)."""
    pts = campaign["playthroughs"]
    return max(pts, key=lambda p: p.get("updated") or "") if pts else None


def public(pt):
    """A playthrough as sent to the browser: no undo snapshots."""
    out = {k: v for k, v in pt.items() if k != "undo"}
    out["can_undo"] = bool(pt.get("undo"))
    return out


def _note(pt, op):
    text = _text(op.get("text"), 300)
    if not text:
        raise ValueError("note needs text")
    state = op.get("state", "on")
    if state not in ("on", "crossed", "off"):
        raise ValueError("note state must be on, crossed or off")
    existing = [n for n in pt["notes"] if n["text"].lower() == text.lower()]
    if state == "off":
        pt["notes"] = [n for n in pt["notes"] if n["text"].lower() != text.lower()]
    elif existing:
        existing[0]["crossed"] = state == "crossed"
    else:
        pt["notes"].append({"text": text, "crossed": state == "crossed",
                            "scenario": _text(op.get("scenario"), 120)})


def _investigator_targets(pt, op):
    if op.get("all"):
        # "Each investigator…": everyone still in the campaign
        return [i for i in pt["investigators"] if not i.get("status")]
    idx = op.get("idx")
    if not isinstance(idx, int) or not 0 <= idx < len(pt["investigators"]):
        raise ValueError("unknown investigator")
    return [pt["investigators"][idx]]


def _inv(pt, op):
    field = op.get("field")
    targets = _investigator_targets(pt, op)
    if field in INV_NUMBERS:
        for inv in targets:
            if "delta" in op:
                d = _int(op["delta"])
                inv[field] = max(0, inv.get(field, 0) + d)
                if field == "xp" and d > 0 and not op.get("spend"):
                    inv["earned"] = inv.get("earned", 0) + d
            else:
                inv[field] = _int(op.get("value"), 0, 999)
    elif field == "assets" and "remove" in op:
        # "…remove Alejandro Vela from that investigator's deck": drop the line naming it
        needle = _text(op["remove"], 200).lower()
        for inv in targets:
            lines = [l for l in (inv.get("assets") or "").split("\n") if l.strip()]
            for i, l in enumerate(lines):
                if needle and needle in l.lower():
                    del lines[i]
                    break
            inv["assets"] = "\n".join(lines)
    elif field == "assets" and "append" in op:
        # "…earns the Lita Chantler card": one more line, never twice
        line = _text(op["append"], 200)
        for inv in targets:
            lines = [l for l in (inv.get("assets") or "").split("\n") if l.strip()]
            if line and line.lower() not in (l.strip().lower() for l in lines):
                inv["assets"] = "\n".join(lines + [line])[:2000]
    elif field in INV_TEXTS:
        value = _text(op.get("value"), 2000 if field == "assets" else 12 if field == "code" else 80)
        if field == "status" and value not in STATUSES:
            raise ValueError("status must be killed, insane or empty")
        for inv in targets:
            inv[field] = value
    else:
        raise ValueError(f"unknown investigator field {field!r}")


def _list(pt, op):
    key = _text(op.get("list"), 60)
    value = _text(op.get("value"), 120)
    if not key or not value:
        raise ValueError("list op needs list and value")
    items = pt["lists"].setdefault(key, [])
    present = [v for v in items if v.lower() == value.lower()]
    if op.get("on", True):
        if not present:
            items.append(value)
    else:
        pt["lists"][key] = [v for v in items if v.lower() != value.lower()]


def _scenario(pt, op):
    key = _text(op.get("key"), 200)
    if not key:
        raise ValueError("scenario op needs key")
    pt["scenarios"] = [s for s in pt["scenarios"] if s["key"] != key]
    if op.get("done", True):
        pt["scenarios"].append({"key": key, "resolution": _text(op.get("resolution"), 200),
                                "at": _now()})


def _key(pt, op):
    """{"key", "bearer"} sets a Key's bearer ("" = nobody); with "steal" the
    previous bearer is remembered so the Key can be returned later."""
    name = _text(op.get("key"), 80)
    if not name:
        raise ValueError("key op needs key")
    bearer = _text(op.get("bearer"), 80)
    keys = pt.setdefault("keys", {})
    stolen = pt.setdefault("stolen", {})
    if op.get("steal"):
        stolen.setdefault(name, keys.get(name, ""))
    else:
        stolen.pop(name, None)
    if bearer:
        keys[name] = bearer
    else:
        keys.pop(name, None)


def apply_op(pt, op):
    if not isinstance(op, dict):
        raise ValueError("operation must be an object")
    kind = op.get("op")
    if kind == "group":
        pt["group"] = _text(op.get("value"), 80) or pt["group"]
    elif kind == "difficulty":
        pt["difficulty"] = _text(op.get("value"), 20)
    elif kind == "note":
        _note(pt, op)
    elif kind == "list":
        _list(pt, op)
    elif kind == "counter":
        key = _text(op.get("key"), 60)
        if not key:
            raise ValueError("counter op needs key")
        if "delta" in op:
            pt["counters"][key] = max(0, pt["counters"].get(key, 0) + _int(op["delta"]))
        else:
            pt["counters"][key] = _int(op.get("value"), 0, 999)
    elif kind == "chaos":
        token = op.get("token")
        if token not in TOKENS:
            raise ValueError(f"unknown chaos token {token!r}")
        n = pt["chaos"].get(token, 0) + _int(op["delta"]) if "delta" in op else _int(op.get("value"), 0, 30)
        pt["chaos"][token] = max(0, min(30, n))
        if not pt["chaos"][token]:
            del pt["chaos"][token]
    elif kind == "chaos_bag":
        bag = op.get("bag") or {}
        pt["chaos"] = {t: _int(n, 0, 30) for t, n in bag.items() if t in TOKENS and _int(n, 0, 30)}
    elif kind == "inv":
        _inv(pt, op)
    elif kind == "supply":
        # The Forgotten Age: supplies per investigator ({"Provisions": 2})
        item = _text(op.get("item"), 40)
        if not item:
            raise ValueError("supply op needs item")
        for inv in _investigator_targets(pt, op):
            supplies = inv.setdefault("supplies", {})
            n = supplies.get(item, 0) + _int(op["delta"]) if "delta" in op else _int(op.get("value"), 0, 20)
            n = max(0, min(20, n))
            if n:
                supplies[item] = n
            else:
                supplies.pop(item, None)
    elif kind == "inv_add":
        alive = [i for i in pt["investigators"] if not i.get("status")]
        if len(alive) >= MAX_INVESTIGATORS or len(pt["investigators"]) >= MAX_LISTED:
            raise ValueError(f"at most {MAX_INVESTIGATORS} investigators in the campaign")
        pt["investigators"].append(new_investigator(op.get("player"), op.get("name"), op.get("code")))
    elif kind == "inv_remove":
        _investigator_targets(pt, op)
        del pt["investigators"][op["idx"]]
    elif kind == "scenario":
        _scenario(pt, op)
    elif kind == "next":
        pt["next"] = _text(op.get("to"), 200) or None
    elif kind == "visit":
        key = _text(op.get("key"), 200)
        if op.get("on", True):
            if key and key not in pt["visited"]:
                pt["visited"].append(key)
        else:
            pt["visited"] = [k for k in pt["visited"] if k != key]
    elif kind == "time":
        pt["time"] = _int(pt.get("time", 0) + _int(op["delta"]) if "delta" in op else op.get("value"), 0, 999)
    elif kind == "time_mark":
        # "find the 6th spot from the current time. Under that spot, write Θ"
        letter = _text(op.get("letter"), 4)
        if not letter:
            raise ValueError("time_mark needs a letter")
        if op.get("remove"):
            pt.setdefault("time_marks", {}).pop(letter, None)
        else:
            box = _int(op["box"], 0, TIME_BOXES) if "box" in op else                 min(TIME_BOXES, pt.get("time", 0) + _int(op.get("offset", 0), 0, TIME_BOXES))
            pt.setdefault("time_marks", {})[letter] = box
    elif kind == "key":
        _key(pt, op)
    elif kind == "keys_return":
        # "the Key(s) that were stolen return to their original bearers"
        for name, bearer in (pt.get("stolen") or {}).items():
            pt.setdefault("keys", {})[name] = bearer
        pt["stolen"] = {}
    elif kind == "free_notes":
        pt["free_notes"] = _text(op.get("value"), 20000)
    else:
        raise ValueError(f"unknown operation {kind!r}")


def apply_ops(pt, ops, record=None):
    """Apply a batch atomically (all or nothing). With `record` (a title), the
    batch is a recorded step that can be undone."""
    if not isinstance(ops, list):
        raise ValueError("ops must be a list")
    work = copy.deepcopy(pt)
    for op in ops:
        apply_op(work, op)
    if record:
        work["undo"] = (pt.get("undo") or [])[-(UNDO_DEPTH - 1):] + [
            {k: copy.deepcopy(pt.get(k)) for k in STATE_FIELDS}]
        work["history"] = (pt.get("history") or [])[-199:] + [{
            "at": _now(), "title": _text(record.get("title"), 200),
            "scenario": _text(record.get("scenario"), 200)}]
    work["updated"] = _now()
    pt.clear()
    pt.update(work)
    return pt


def undo(pt):
    if not pt.get("undo"):
        raise ValueError("nothing to undo")
    snap = pt["undo"].pop()
    pt.update(snap)
    if pt.get("history"):
        pt["history"].pop()
    pt["updated"] = _now()
    return pt
