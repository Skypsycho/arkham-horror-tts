#!/usr/bin/env python3
"""
Arkham Horror LCG — Campaign Guide TTS App

A web-based app for extracting read-aloud sections from Arkham Horror
campaign guide PDFs and converting them to speech audio files.
"""

import json
import os
import re
import shutil
import threading
import time
import urllib.request
import uuid
from glob import escape as glob_escape
from pathlib import Path

from flask import Flask, jsonify, render_template, request, send_from_directory

import auth
import companion
import covers
import investigators
from extract import extract_sections
from generate import audio_ext, generate_audio_entry

app = Flask(__name__)
app.config['MAX_CONTENT_LENGTH'] = 100 * 1024 * 1024

BASE_DIR = Path(__file__).parent
# Where campaigns, audio, PDFs and settings live. Defaults to the code folder;
# the Docker image points it at a mounted volume so updates never touch it.
STORAGE_DIR = Path(os.environ.get("ARKHAM_STORAGE") or BASE_DIR)
DATA_DIR = STORAGE_DIR / "data"
AUDIO_DIR = STORAGE_DIR / "audio"
UPLOAD_DIR = STORAGE_DIR / "uploads"
SETTINGS_FILE = STORAGE_DIR / "settings.json"

DATA_DIR.mkdir(parents=True, exist_ok=True)
AUDIO_DIR.mkdir(parents=True, exist_ok=True)


def auth_file():
    return DATA_DIR / "_auth.json"


auth.init_app(app, auth_file)

generation_jobs = {}
generation_lock = threading.Lock()  # guards generation_jobs and a job's campaign-file writes

AUDIO_EXTENSIONS = {'.mp3', '.wav', '.m4a', '.ogg'}

# ArkhamDB encounter codes whose names don't appear in the campaign guide's
# scenario title. Values are matched against scenario names the same way
# encounter codes are (underscores and punctuation ignored).
ENCOUNTER_ALIASES = {
    # The Forgotten Age — Heart of the Elders is split into two parts
    "pillars_of_judgment": "heart_of_the_elders_part_1",
    "knyan": "heart_of_the_elders_part_2",
}


def _sanitize_for_path(name):
    name = re.sub(r'[<>:"/\\|?*]', '', name)
    name = re.sub(r'\s+', ' ', name).strip().strip('.')
    return name[:120]


def _build_audio_path(campaign_id, scenario, entry, ext='mp3'):
    campaign_name = _sanitize_for_path(campaign_id.replace("_", " ").title())
    scenario_name = _sanitize_for_path(scenario["scenario"])
    subgroup = entry.get("subgroup")
    display = entry.get("display_label", entry["label"])
    if subgroup:
        filename = _sanitize_for_path(f"{subgroup} - {display}")
    else:
        filename = _sanitize_for_path(display)
    return f"{campaign_name}/{scenario_name}/{filename}.{ext}"


def _resolve_audio_path(campaign_id, scenario, entry):
    af = entry.get("audio_file")
    if af:
        return AUDIO_DIR / af
    return AUDIO_DIR / campaign_id / scenario["scenario_folder"] / f"{entry['label']}.mp3"


def _migrate_campaign_audio(campaign_id, data):
    changed = False
    for scenario in data:
        for entry in scenario["entries"]:
            if "audio_file" in entry:
                continue
            old_path = AUDIO_DIR / campaign_id / scenario["scenario_folder"] / f"{entry['label']}.mp3"
            new_rel = _build_audio_path(campaign_id, scenario, entry, ext='mp3')
            new_path = AUDIO_DIR / new_rel
            if old_path.exists() and old_path != new_path:
                if not new_path.exists():
                    new_path.parent.mkdir(parents=True, exist_ok=True)
                    try:
                        shutil.move(str(old_path), str(new_path))
                    except (OSError, FileNotFoundError):
                        pass
            entry["audio_file"] = new_rel
            changed = True
    if changed:
        path = DATA_DIR / f"{campaign_id}.json"
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
        old_campaign_dir = AUDIO_DIR / campaign_id
        if old_campaign_dir.exists():
            _cleanup_empty_dirs(old_campaign_dir)


def _cleanup_empty_dirs(root):
    for dirpath, dirnames, filenames in os.walk(str(root), topdown=False):
        if not filenames and not dirnames:
            try:
                os.rmdir(dirpath)
            except OSError:
                pass


def _load_settings():
    if SETTINGS_FILE.exists():
        with open(SETTINGS_FILE) as f:
            return json.load(f)
    return {"api_key": "", "voice_id": "", "voice_name": ""}


def _save_settings(settings):
    with open(SETTINGS_FILE, "w") as f:
        json.dump(settings, f, indent=2)


CAMPAIGN_META_FILE = DATA_DIR / "_campaign_meta.json"


def _load_campaign_meta():
    if CAMPAIGN_META_FILE.exists():
        with open(CAMPAIGN_META_FILE) as f:
            return json.load(f)
    return {}


def _save_campaign_meta(meta):
    with open(CAMPAIGN_META_FILE, "w") as f:
        json.dump(meta, f, indent=2)


# Campaign companion (state shared by every device): each group's playthrough
# of a campaign — Campaign Log, chaos bag, investigators, Scarlet Keys map —
# in data/_progress.json as {campaign_id: {"playthroughs": [...]}}. Logic in
# companion.py; campaign rules in campaign_rules/<campaign_id>.json.
progress_lock = threading.Lock()


def _progress_file():
    return DATA_DIR / "_progress.json"


def _load_progress_all():
    try:
        with open(_progress_file(), encoding="utf-8") as f:
            raw = json.load(f)
    except (OSError, ValueError):
        return {}
    return {cid: companion.normalize_campaign(v) for cid, v in raw.items()} if isinstance(raw, dict) else {}


def _save_progress_all(all_progress):
    tmp = _progress_file().with_suffix(".tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(all_progress, f, indent=2, ensure_ascii=False)
    os.replace(tmp, _progress_file())


def _campaign_exists(campaign_id):
    return (DATA_DIR / f"{campaign_id}.json").exists()


@app.route("/api/campaign/<campaign_id>/companion")
def api_companion(campaign_id):
    campaign = _load_progress_all().get(campaign_id) or {"playthroughs": []}
    return jsonify({
        "definition": companion.load_definition(campaign_id),
        "tokens": companion.TOKENS,
        "playthroughs": [companion.public(p) for p in campaign["playthroughs"]],
    })


# Investigators for the Campaign Log (ArkhamDB list + portrait art, see investigators.py)
def _investigator_list():
    return investigators.load_list(DATA_DIR / "_arkhamdb_investigators.json")


_portraits_warming = threading.Lock()


def _warm_portraits(items):
    """Crop every missing portrait in the background (one card image at a
    time), so the picker doesn't wait on ArkhamDB the first time it opens.
    Versions whose art must be compared go first (they're hidden until then)."""
    if not _portraits_warming.acquire(blocking=False):
        return
    by_code = {i["code"]: i for i in items}
    first = []
    for v in investigators.needs_check(items):
        first += [by_code.get(v["original_code"], v), v]
    try:
        for inv in first + items:
            if not investigators.portrait_path(PORTRAITS_DIR, inv["code"]).exists():
                try:
                    investigators.ensure_portrait(PORTRAITS_DIR, inv)
                except Exception:
                    pass
                time.sleep(0.2)
    finally:
        _portraits_warming.release()


@app.route("/api/investigators")
def api_investigators():
    try:
        items = _investigator_list()
    except Exception as e:
        return jsonify({"error": f"Couldn't load the investigators from ArkhamDB: {e}"}), 502
    if not app.config.get("TESTING") and any(not investigators.portrait_path(PORTRAITS_DIR, i["code"]).exists() for i in items):
        threading.Thread(target=_warm_portraits, args=(items,), daemon=True).start()
    shown = investigators.visible(items, PORTRAITS_DIR)
    return jsonify([{k: i.get(k, "") for k in ("code", "name", "subname", "faction", "pack", "version", "original")} for i in shown])


@app.route("/api/investigator/<code>/portrait.jpg")
def api_investigator_portrait(code):
    if not investigators.CODE_RE.match(code):
        return jsonify({"error": "Unknown investigator"}), 404
    path = investigators.portrait_path(PORTRAITS_DIR, code)
    if not path.exists():
        try:
            inv = next((i for i in _investigator_list() if i["code"] == code), None)
            if not inv:
                return jsonify({"error": "Unknown investigator"}), 404
            path = investigators.ensure_portrait(PORTRAITS_DIR, inv, wait=3)
        except investigators.Busy:
            resp = jsonify({"error": "busy"})
            resp.status_code = 503
            resp.headers["Retry-After"] = "3"
            return resp
        except Exception as e:
            return jsonify({"error": f"Couldn't get the portrait: {e}"}), 502
    resp = send_from_directory(path.parent, path.name, mimetype="image/jpeg")
    resp.cache_control.max_age = 30 * 24 * 3600
    resp.cache_control.public = False
    return resp


@app.route("/api/campaign/<campaign_id>/playthroughs", methods=["POST"])
def api_create_playthrough(campaign_id):
    """{"group", "difficulty", "investigators": [{"player", "name", "code"?}]}; the chaos
    bag starts from the campaign's difficulty preset."""
    if not _campaign_exists(campaign_id):
        return jsonify({"error": "Campaign not found"}), 404
    body = request.get_json(silent=True) or {}
    definition = companion.load_definition(campaign_id) or {}
    difficulty = str(body.get("difficulty") or "")
    bag = body.get("chaos") or (definition.get("difficulties") or {}).get(difficulty) or {}
    pt = companion.new_playthrough(body.get("group"), difficulty, bag, body.get("investigators"))
    with progress_lock:
        all_progress = _load_progress_all()
        campaign = all_progress.setdefault(campaign_id, {"playthroughs": []})
        campaign["playthroughs"].append(pt)
        _save_progress_all(all_progress)
    return jsonify(companion.public(pt))


@app.route("/api/campaign/<campaign_id>/playthroughs/<pid>", methods=["PATCH"])
def api_update_playthrough(campaign_id, pid):
    """{"ops": [...], "record": {"title", "scenario"}?} — see companion.apply_op"""
    body = request.get_json(silent=True) or {}
    with progress_lock:
        all_progress = _load_progress_all()
        pt = companion.find(all_progress.get(campaign_id) or {"playthroughs": []}, pid)
        if not pt:
            return jsonify({"error": "Playthrough not found"}), 404
        try:
            companion.apply_ops(pt, body.get("ops") or [], body.get("record"))
        except ValueError as e:
            return jsonify({"error": str(e)}), 400
        _save_progress_all(all_progress)
    return jsonify(companion.public(pt))


@app.route("/api/campaign/<campaign_id>/playthroughs/<pid>/undo", methods=["POST"])
def api_undo_playthrough(campaign_id, pid):
    with progress_lock:
        all_progress = _load_progress_all()
        pt = companion.find(all_progress.get(campaign_id) or {"playthroughs": []}, pid)
        if not pt:
            return jsonify({"error": "Playthrough not found"}), 404
        try:
            companion.undo(pt)
        except ValueError as e:
            return jsonify({"error": str(e)}), 400
        _save_progress_all(all_progress)
    return jsonify(companion.public(pt))


@app.route("/api/campaign/<campaign_id>/playthroughs/<pid>", methods=["DELETE"])
def api_delete_playthrough(campaign_id, pid):
    with progress_lock:
        all_progress = _load_progress_all()
        campaign = all_progress.get(campaign_id) or {"playthroughs": []}
        pt = companion.find(campaign, pid)
        if not pt:
            return jsonify({"error": "Playthrough not found"}), 404
        _backup_playthroughs(campaign_id, [pt])
        campaign["playthroughs"].remove(pt)
        _save_progress_all(all_progress)
    return jsonify({"ok": True})


def _progress_target(campaign, pid):
    return companion.find(campaign, pid) if pid else companion.latest(campaign)


@app.route("/api/campaign/<campaign_id>/progress", methods=["GET"])
def api_get_progress(campaign_id):
    """Scarlet Keys map state of a playthrough (?pt=<id>, default: latest)."""
    campaign = _load_progress_all().get(campaign_id) or {"playthroughs": []}
    pt = _progress_target(campaign, request.args.get("pt"))
    return jsonify({"visited": list(pt["visited"]), "time": pt["time"]} if pt else {"visited": [], "time": 0})


@app.route("/api/campaign/<campaign_id>/progress", methods=["POST"])
def api_update_progress(campaign_id):
    """{"pt"?, "visit": key, "visited": bool} | {"time": n} | {"reset": true}.
    Without a playthrough yet, the first one is created."""
    if not _campaign_exists(campaign_id):
        return jsonify({"error": "Campaign not found"}), 404
    body = request.get_json(silent=True) or {}
    ops = []
    if body.get("reset"):
        ops += [{"op": "time", "value": 0}]
    if body.get("visit"):
        ops.append({"op": "visit", "key": body["visit"], "on": bool(body.get("visited", True))})
    if "time" in body:
        try:
            ops.append({"op": "time", "value": max(0, min(999, int(body["time"])))})
        except (TypeError, ValueError):
            return jsonify({"error": "time must be a number"}), 400
    with progress_lock:
        all_progress = _load_progress_all()
        campaign = all_progress.setdefault(campaign_id, {"playthroughs": []})
        pt = _progress_target(campaign, body.get("pt"))
        if not pt:
            if body.get("pt"):
                return jsonify({"error": "Playthrough not found"}), 404
            pt = companion.new_playthrough("Group 1")
            campaign["playthroughs"].append(pt)
        if body.get("reset"):
            pt["visited"] = []
            pt["time_marks"] = {}
        companion.apply_ops(pt, ops)
        _save_progress_all(all_progress)
    return jsonify({"visited": list(pt["visited"]), "time": pt["time"]})


def _backup_playthroughs(campaign_id, playthroughs):
    """Playthroughs are a group's game record: keep a copy before removing one."""
    if not playthroughs:
        return
    backups = DATA_DIR / "_backups"
    backups.mkdir(parents=True, exist_ok=True)
    stamp = time.strftime("%Y%m%d-%H%M%S")
    with open(backups / f"playthroughs-{campaign_id}-{stamp}.json", "w", encoding="utf-8") as f:
        json.dump(playthroughs, f, indent=2, ensure_ascii=False)


def _remove_progress(campaign_id):
    with progress_lock:
        all_progress = _load_progress_all()
        campaign = all_progress.pop(campaign_id, None)
        if campaign is not None:
            _backup_playthroughs(campaign_id, campaign["playthroughs"])
            _save_progress_all(all_progress)


COVERS_DIR = DATA_DIR / "_covers"
PORTRAITS_DIR = DATA_DIR / "_portraits"
cover_lock = threading.Lock()


def _cover_path(campaign_id):
    # The revision in the name re-renders every cover when covers.py changes
    return COVERS_DIR / f"{campaign_id}-r{covers.COVER_REV}.jpg"


def _cover_pdf(campaign_id, meta=None):
    """The guide PDF on disk the campaign was extracted from, if any."""
    if meta is None:
        meta = _load_campaign_meta()
    names = [meta.get(campaign_id, {}).get("pdf")]
    guide = _guide_for_campaign(campaign_id)
    if guide:
        names.append(guide["url"].rsplit("/", 1)[-1])
    for name in names:
        if name and (UPLOAD_DIR / name).is_file():
            return UPLOAD_DIR / name
    return None


def _cover_url(campaign_id, meta):
    """URL of the campaign's cover strip, or None when there's no art for it."""
    path = _cover_path(campaign_id)
    if path.exists():
        version = int(path.stat().st_mtime)
    elif _cover_pdf(campaign_id, meta):
        version = 0  # rendered on first request
    else:
        return None
    return f"/api/campaign/{campaign_id}/cover.jpg?v={version}"


def _remove_covers(campaign_id):
    for old in COVERS_DIR.glob(f"{glob_escape(campaign_id)}-r*.jpg"):
        old.unlink(missing_ok=True)


def _render_cover(campaign_id, pdf_path):
    """(Re)render the campaign's cover strip; never fails the caller."""
    try:
        with cover_lock:
            _remove_covers(campaign_id)
            covers.render_cover(pdf_path, _cover_path(campaign_id))
    except Exception as e:
        app.logger.warning("Cover for %s failed: %s", campaign_id, e)


# Words kept lowercase inside a campaign name ("The Path to Carcosa")
SMALL_WORDS = {"a", "an", "and", "as", "at", "but", "by", "for", "from", "in",
               "into", "nor", "of", "on", "or", "the", "to", "with"}


def _default_campaign_name(campaign_id):
    """Name shown until the user renames the campaign: the official name for
    a Fantasy Flight guide, otherwise the id in title case."""
    guide = _guide_for_campaign(campaign_id)
    if guide:
        return guide["name"]
    words = campaign_id.replace("_", " ").split()
    out = []
    for i, w in enumerate(words):
        if i and w in SMALL_WORDS:
            out.append(w)
        else:
            out.append("-".join(part[:1].upper() + part[1:] for part in w.split("-")))
    return " ".join(out)


def _migrate_scenario_names(campaign_id, data):
    """Older extractions kept the campaign's opening narrative in a scenario
    called "Ungrouped"; it is the campaign intro. Audio paths are stored per
    entry, so renaming the scenario doesn't move any audio."""
    changed = False
    for scenario in data:
        if scenario.get("scenario") == "Ungrouped":
            scenario["scenario"] = "Campaign Intro"
            changed = True
    if changed:
        with open(DATA_DIR / f"{campaign_id}.json", "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)


def _get_campaigns():
    meta = _load_campaign_meta()
    campaigns = []
    for path in sorted(DATA_DIR.glob("*.json")):
        if path.name.startswith("_"):
            continue
        with open(path) as f:
            data = json.load(f)
        if not isinstance(data, list):
            continue
        campaign_id = path.stem
        _migrate_campaign_audio(campaign_id, data)
        _migrate_scenario_names(campaign_id, data)

        total = 0
        generated = 0
        for scenario in data:
            for entry in scenario["entries"]:
                total += 1
                audio_path = _resolve_audio_path(campaign_id, scenario, entry)
                entry["has_audio"] = audio_path.exists()
                if entry["has_audio"]:
                    generated += 1

        cm = meta.get(campaign_id, {})
        display_name = cm.get("name") or _default_campaign_name(campaign_id)

        campaigns.append({
            "id": campaign_id,
            "name": display_name,
            "full_name": display_name,
            "scenarios": data,
            "total_entries": total,
            "generated_entries": generated,
            "has_guide": _guide_for_campaign(campaign_id) is not None,
            "cover": _cover_url(campaign_id, meta),
        })

    order = meta.get("_order", [])
    if order:
        order_map = {cid: i for i, cid in enumerate(order)}
        campaigns.sort(key=lambda c: order_map.get(c["id"], 9999))

    return campaigns


@app.route("/")
def index():
    # Guests get a listen-and-read page (the server refuses everything else anyway)
    return render_template("index.html", guest=auth.current_role() == "guest")


@app.route("/banner.jpg")
def serve_banner():
    return send_from_directory(str(BASE_DIR), "Banner5.jpg")


@app.route("/background.jpg")
def serve_background():
    return send_from_directory(str(BASE_DIR), "Background.jpg")


@app.route("/api/campaign/<campaign_id>/cover.jpg")
def api_campaign_cover(campaign_id):
    """Strip of the guide's cover art for the sidebar row (see covers.py)."""
    if not (DATA_DIR / f"{campaign_id}.json").exists():
        return jsonify({"error": "Campaign not found"}), 404
    path = _cover_path(campaign_id)
    if not path.exists():
        pdf_path = _cover_pdf(campaign_id)
        if not pdf_path:
            return jsonify({"error": "No guide PDF for this campaign"}), 404
        _render_cover(campaign_id, pdf_path)
        if not path.exists():
            return jsonify({"error": "Cover could not be rendered"}), 500
    # The URL carries the file's version, so it can be cached for long
    return send_from_directory(str(COVERS_DIR), path.name, max_age=30 * 86400)


@app.route("/api/library")
def api_library():
    return jsonify(_get_campaigns())


@app.route("/api/campaign/<campaign_id>/rename", methods=["POST"])
def api_rename_campaign(campaign_id):
    path = DATA_DIR / f"{campaign_id}.json"
    if not path.exists():
        return jsonify({"error": "Campaign not found"}), 404

    body = request.json
    new_name = body.get("name", "").strip()
    if not new_name:
        return jsonify({"error": "Name required"}), 400

    meta = _load_campaign_meta()
    if campaign_id not in meta:
        meta[campaign_id] = {}
    meta[campaign_id]["name"] = new_name
    _save_campaign_meta(meta)
    return jsonify({"ok": True})


@app.route("/api/reorder-campaigns", methods=["POST"])
def api_reorder_campaigns():
    body = request.json
    order = body.get("order", [])
    meta = _load_campaign_meta()
    meta["_order"] = order
    _save_campaign_meta(meta)
    return jsonify({"ok": True})


FFG_CAMPAIGN_GUIDES = [
    {"name": "Night of the Zealot", "url": "https://cdn.svc.asmodee.net/production-fantasyflightgames/uploads/2026/09/night_of_the_zealot_campaign_guide.pdf"},
    {"name": "The Dunwich Legacy", "url": "https://cdn.svc.asmodee.net/production-fantasyflightgames/uploads/2026/09/ahc66_campaign_guide_v6-compressed.pdf"},
    {"name": "The Path to Carcosa", "url": "https://cdn.svc.asmodee.net/production-fantasyflightgames/uploads/2026/09/ahc68_campaign_guide_v4-compressed.pdf"},
    {"name": "The Forgotten Age", "url": "https://cdn.svc.asmodee.net/production-fantasyflightgames/uploads/2026/09/ahc73_campaign_guide_v2-compressed.pdf"},
    {"name": "The Circle Undone", "url": "https://cdn.svc.asmodee.net/production-fantasyflightgames/uploads/2026/09/ahc75_campaign_guide-compressed.pdf"},
    {"name": "The Dream-Eaters (Campaign A)", "url": "https://cdn.svc.asmodee.net/production-fantasyflightgames/uploads/2026/09/ahc79_campaign_guide_a-web.pdf"},
    {"name": "The Dream-Eaters (Campaign B)", "url": "https://cdn.svc.asmodee.net/production-fantasyflightgames/uploads/2026/09/ahc79_campaign_guide_b-web.pdf"},
    {"name": "The Innsmouth Conspiracy", "url": "https://cdn.svc.asmodee.net/production-fantasyflightgames/uploads/2026/09/ahc82_campaign_guide-web_1.pdf"},
    {"name": "Edge of the Earth", "url": "https://cdn.svc.asmodee.net/production-fantasyflightgames/uploads/2026/09/ahc64_edge_of_the_earth_campaign_guide-compressed.pdf"},
    {"name": "The Scarlet Keys", "url": "https://cdn.svc.asmodee.net/production-fantasyflightgames/uploads/2026/09/ahc70_the_scarlet_keys_campaign_guide-compressed.pdf"},
    {"name": "The Feast of Hemlock Vale", "url": "https://cdn.svc.asmodee.net/production-fantasyflightgames/uploads/2026/09/ahc77_campaign_guide_web-compressed.pdf"},
    {"name": "The Drowned City", "url": "https://cdn.svc.asmodee.net/production-fantasyflightgames/uploads/2026/09/ahc84_campaign_guide-web_1.pdf"},
    {"name": "Brethren of Ash", "url": "https://cdn.svc.asmodee.net/production-fantasyflightgames/uploads/2026/09/ahc100_campaign_guide-web.pdf"},
    {"name": "Children of Blood", "url": "https://cdn.svc.asmodee.net/production-fantasyflightgames/uploads/2026/09/ahc106_campaign_guide-web.pdf"},
]


def _guide_for_campaign(campaign_id):
    """The FFG catalog guide a library campaign was imported from, if any."""
    for g in FFG_CAMPAIGN_GUIDES:
        gid = re.sub(r"\s+", "_", re.sub(r"[^\w\s\-]", "", g["name"])).lower()[:60]
        if gid == campaign_id:
            return g
    return None


def _ensure_guide_pdf(guide):
    """Local path of a catalog guide PDF, downloading it first if needed."""
    pdf_path = UPLOAD_DIR / guide["url"].rsplit("/", 1)[-1]
    if not pdf_path.exists():
        import urllib.request
        pdf_path.parent.mkdir(parents=True, exist_ok=True)
        req = urllib.request.Request(guide["url"], headers={"User-Agent": "ArkhamTTS/1.0"})
        with urllib.request.urlopen(req, timeout=120) as r:
            data = r.read()
        tmp = pdf_path.with_suffix(".part")
        tmp.write_bytes(data)
        tmp.replace(pdf_path)
    return pdf_path


# Reading a guide (import, Update from guide) takes ~30 s on a PC and minutes
# on the NAS, longer than the reverse proxy waits for a response (60 s). So it
# runs in a thread: a request that isn't done within JOB_WAIT seconds answers
# 202 {"job_id"} and the page polls /api/job/<job_id>.
jobs = {}                  # job_id -> {"campaign", "status", "at", "result" | "error", "extracted"?}
jobs_lock = threading.Lock()
JOB_WAIT = 20
JOB_TTL = 3600


class JobFailed(Exception):
    """A job's error message for the user."""


def _job_response(job_id, job):
    if job["status"] == "done":
        return jsonify(dict(job["result"], status="done", job_id=job_id))
    if job["status"] == "error":
        return jsonify({"status": "error", "error": job["error"], "job_id": job_id}), 500
    return jsonify({"status": "running", "job_id": job_id}), 202


def _start_job(campaign_id, work):
    """Run work(job) -> result dict in a thread; answer with the result if it
    is done within JOB_WAIT seconds, else 202 with the job id to poll."""
    job_id = uuid.uuid4().hex[:12]
    job = {"campaign": campaign_id, "status": "running", "at": time.time()}
    with jobs_lock:
        now = time.time()
        for jid in [j for j, x in jobs.items() if x["status"] != "running" and now - x["at"] > JOB_TTL]:
            del jobs[jid]
        jobs[job_id] = job

    def run():
        try:
            result = work(job)
            job.update(status="done", result=result, at=time.time())
        except JobFailed as e:
            job.update(status="error", error=str(e), at=time.time())
        except Exception as e:
            job.update(status="error", error=f"Failed: {e}", at=time.time())

    worker = threading.Thread(target=run, daemon=True)
    worker.start()
    worker.join(JOB_WAIT)
    return _job_response(job_id, job)


@app.route("/api/job/<job_id>")
def api_job_status(job_id):
    with jobs_lock:
        job = jobs.get(job_id)
    if not job:
        return jsonify({"status": "error", "error": "This job was lost (the server restarted?). Please try again."}), 404
    return _job_response(job_id, job)


def _read_guide(pdf_path):
    try:
        return extract_sections(str(pdf_path))
    except Exception as e:
        raise JobFailed(f"Extraction failed: {e}")


def _merge_result(campaign_id, extracted, apply):
    """Merge an extraction into the library file; save it (with a backup) if `apply`."""
    from merge import ACTION_TITLES, merge_campaign

    path = DATA_DIR / f"{campaign_id}.json"
    with open(path, encoding="utf-8") as f:
        existing = json.load(f)
    has_audio = lambda e: bool(e.get("audio_file")) and (AUDIO_DIR / e["audio_file"]).exists()
    merged, report = merge_campaign(existing, json.loads(json.dumps(extracted)), has_audio)
    changed = merged != existing

    sections = []
    for action, title in ACTION_TITLES:
        items = [{"scenario": r["scenario"], "label": r["label"], "detail": r["detail"]}
                 for r in report if r["action"] == action]
        if items:
            sections.append({"action": action, "title": title, "items": items})

    result = {
        "changed": changed,
        "sections": sections,
        "entries_before": sum(len(s["entries"]) for s in existing),
        "entries_after": sum(len(s["entries"]) for s in merged),
        "applied": False,
    }
    if apply and changed:
        backup_dir = DATA_DIR / "_backups"
        backup_dir.mkdir(exist_ok=True)
        backup = backup_dir / f"{campaign_id}-{time.strftime('%Y%m%d-%H%M%S')}.json"
        shutil.copy2(path, backup)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(merged, f, indent=2, ensure_ascii=False)
        result["applied"] = True
        result["backup"] = f"data/_backups/{backup.name}"
    return result


@app.route("/api/campaign/<campaign_id>/merge-extraction", methods=["POST"])
def api_merge_extraction(campaign_id):
    """Re-extract the campaign's guide and merge it into the library entry,
    keeping edits, audio and ArkhamDB cards (see merge.py). Preview by
    default; {"apply": true} backs the file up and saves. With the `job_id`
    of a finished preview, Apply reuses its extraction. Answers with the
    result, or 202 {"job_id"} to poll at /api/job/<job_id>."""
    path = DATA_DIR / f"{campaign_id}.json"
    if not path.exists():
        return jsonify({"error": "Campaign not found"}), 404
    guide = _guide_for_campaign(campaign_id)
    if not guide:
        return jsonify({"error": "This campaign wasn't imported from a Fantasy Flight guide, so there's nothing to re-read."}), 400
    body = request.get_json(silent=True) or {}
    apply = bool(body.get("apply"))

    with jobs_lock:
        prev = jobs.get(body.get("job_id") or "")
        extracted = prev.get("extracted") if prev and prev["campaign"] == campaign_id else None
    if extracted is not None:
        try:
            return jsonify(dict(_merge_result(campaign_id, extracted, apply), status="done", job_id=body["job_id"]))
        except Exception as e:
            return jsonify({"error": f"Merge failed: {e}"}), 500

    def work(job):
        try:
            pdf_path = _ensure_guide_pdf(guide)
        except Exception as e:
            raise JobFailed(f"Download failed: {e}")
        extracted = _read_guide(pdf_path)
        job["extracted"] = extracted     # kept for Apply
        try:
            return _merge_result(campaign_id, extracted, apply)
        except Exception as e:
            raise JobFailed(f"Merge failed: {e}")

    return _start_job(campaign_id, work)


@app.route("/api/merge-extraction/<job_id>")
def api_merge_extraction_status(job_id):
    """Older name of /api/job/<job_id> (a page loaded before the update)."""
    return api_job_status(job_id)


@app.route("/api/ffg-campaigns")
def api_ffg_campaigns():
    return jsonify(FFG_CAMPAIGN_GUIDES)


@app.route("/api/ffg-download", methods=["POST"])
def api_ffg_download():
    body = request.json
    campaign_name = body.get("name")
    url = body.get("url")

    guide = next((g for g in FFG_CAMPAIGN_GUIDES if g["url"] == url), None)
    if not guide:
        return jsonify({"error": "Unknown campaign guide URL"}), 400

    campaign_id = re.sub(r"[^\w\s\-]", "", campaign_name)
    campaign_id = re.sub(r"\s+", "_", campaign_id).lower()[:60]

    already_downloaded = (UPLOAD_DIR / url.rsplit("/", 1)[-1]).exists()

    def work(job):
        try:
            pdf_path = _ensure_guide_pdf(guide)
        except Exception as e:
            raise JobFailed(f"Download failed: {e}")
        sections = _read_guide(pdf_path)
        output_path = DATA_DIR / f"{campaign_id}.json"
        with open(output_path, "w", encoding="utf-8") as f:
            json.dump(sections, f, indent=2, ensure_ascii=False)
        _render_cover(campaign_id, pdf_path)
        return {
            "campaign_id": campaign_id,
            "scenarios": len(sections),
            "entries": sum(len(s["entries"]) for s in sections),
            "cached": already_downloaded,
        }

    return _start_job(campaign_id, work)


@app.route("/api/extract", methods=["POST"])
def api_extract():
    if "pdf" not in request.files:
        return jsonify({"error": "No PDF file uploaded"}), 400

    pdf_file = request.files["pdf"]
    if not pdf_file.filename.lower().endswith(".pdf"):
        return jsonify({"error": "File must be a PDF"}), 400

    campaign_name = request.form.get("campaign_name", "").strip()
    if not campaign_name:
        campaign_name = Path(pdf_file.filename).stem

    campaign_id = re.sub(r"[^\w\s\-]", "", campaign_name)
    campaign_id = re.sub(r"\s+", "_", campaign_id).lower()[:60]

    pdf_path = UPLOAD_DIR / Path(pdf_file.filename).name
    pdf_path.parent.mkdir(parents=True, exist_ok=True)
    pdf_file.save(str(pdf_path))

    def work(job):
        sections = _read_guide(pdf_path)
        output_path = DATA_DIR / f"{campaign_id}.json"
        with open(output_path, "w", encoding="utf-8") as f:
            json.dump(sections, f, indent=2, ensure_ascii=False)
        # Remember the source PDF so the cover can be re-rendered from it
        meta = _load_campaign_meta()
        meta.setdefault(campaign_id, {})["pdf"] = pdf_path.name
        _save_campaign_meta(meta)
        _render_cover(campaign_id, pdf_path)
        return {
            "campaign_id": campaign_id,
            "scenarios": len(sections),
            "entries": sum(len(s["entries"]) for s in sections),
        }

    return _start_job(campaign_id, work)


@app.route("/api/campaign/<campaign_id>")
def api_campaign(campaign_id):
    path = DATA_DIR / f"{campaign_id}.json"
    if not path.exists():
        return jsonify({"error": "Campaign not found"}), 404

    with open(path) as f:
        data = json.load(f)

    _migrate_campaign_audio(campaign_id, data)
    _migrate_scenario_names(campaign_id, data)
    for scenario in data:
        for entry in scenario["entries"]:
            audio_path = _resolve_audio_path(campaign_id, scenario, entry)
            entry["has_audio"] = audio_path.exists()

    return jsonify(data)


@app.route("/api/campaign/<campaign_id>/reorder-scenario", methods=["POST"])
def api_reorder_scenario(campaign_id):
    path = DATA_DIR / f"{campaign_id}.json"
    if not path.exists():
        return jsonify({"error": "Campaign not found"}), 404

    body = request.json
    from_idx = body.get("from_idx")
    to_idx = body.get("to_idx")

    with open(path) as f:
        data = json.load(f)

    if (from_idx is None or to_idx is None
            or from_idx >= len(data) or to_idx >= len(data)):
        return jsonify({"error": "Invalid indices"}), 400

    scenario = data.pop(from_idx)
    data.insert(to_idx, scenario)

    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)

    return jsonify({"ok": True})


@app.route("/api/campaign/<campaign_id>", methods=["PUT"])
def api_update_campaign(campaign_id):
    path = DATA_DIR / f"{campaign_id}.json"
    if not path.exists():
        return jsonify({"error": "Campaign not found"}), 404

    data = request.json
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)

    return jsonify({"ok": True})


@app.route("/api/campaign/<campaign_id>/scenario", methods=["PATCH"])
def api_update_scenario(campaign_id):
    path = DATA_DIR / f"{campaign_id}.json"
    if not path.exists():
        return jsonify({"error": "Campaign not found"}), 404

    body = request.json
    scenario_idx = body.get("scenario_idx")
    new_name = body.get("scenario")

    with open(path) as f:
        data = json.load(f)

    if scenario_idx is None or scenario_idx >= len(data):
        return jsonify({"error": "Invalid scenario_idx"}), 400

    if new_name is not None:
        data[scenario_idx]["scenario"] = new_name

    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)

    return jsonify({"ok": True})


@app.route("/api/campaign/<campaign_id>/scenario", methods=["DELETE"])
def api_delete_scenario(campaign_id):
    path = DATA_DIR / f"{campaign_id}.json"
    if not path.exists():
        return jsonify({"error": "Campaign not found"}), 404

    body = request.json
    scenario_idx = body.get("scenario_idx")

    with open(path) as f:
        data = json.load(f)

    if scenario_idx is None or scenario_idx >= len(data):
        return jsonify({"error": "Invalid scenario_idx"}), 400

    scenario = data[scenario_idx]
    keep_audio = body.get("keep_audio", False)
    if not keep_audio:
        for entry in scenario["entries"]:
            audio_path = _resolve_audio_path(campaign_id, scenario, entry)
            if audio_path.exists():
                audio_path.unlink()

    data.pop(scenario_idx)

    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)

    return jsonify({"ok": True})


@app.route("/api/campaign/<campaign_id>/subgroup", methods=["DELETE"])
def api_delete_subgroup(campaign_id):
    path = DATA_DIR / f"{campaign_id}.json"
    if not path.exists():
        return jsonify({"error": "Campaign not found"}), 404

    body = request.json
    si = body.get("scenario_idx")
    sg_name = body.get("subgroup")

    with open(path) as f:
        data = json.load(f)

    if si is None or si >= len(data):
        return jsonify({"error": "Invalid scenario_idx"}), 400

    entries = data[si]["entries"]
    keep_audio = body.get("keep_audio", False)
    if not keep_audio:
        for entry in entries:
            if entry.get("subgroup") == sg_name:
                audio_path = _resolve_audio_path(campaign_id, data[si], entry)
                if audio_path.exists():
                    audio_path.unlink()

    data[si]["entries"] = [e for e in entries if e.get("subgroup") != sg_name]

    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)

    return jsonify({"ok": True})


@app.route("/api/campaign/<campaign_id>/reorder-subgroup", methods=["POST"])
def api_reorder_subgroup(campaign_id):
    path = DATA_DIR / f"{campaign_id}.json"
    if not path.exists():
        return jsonify({"error": "Campaign not found"}), 404

    body = request.json
    si = body.get("scenario_idx")
    sg_name = body.get("subgroup")
    direction = body.get("direction")  # "before" or "after"
    target_sg = body.get("target_subgroup")  # None for ungrouped

    with open(path) as f:
        data = json.load(f)

    if si is None or si >= len(data):
        return jsonify({"error": "Invalid scenario_idx"}), 400

    entries = data[si]["entries"]
    sg_entries = [e for e in entries if e.get("subgroup") == sg_name]
    other_entries = [e for e in entries if e.get("subgroup") != sg_name]

    if target_sg is None:
        # Move before all subgroups (to ungrouped area)
        data[si]["entries"] = sg_entries + other_entries
    else:
        # Find first entry of target subgroup and insert before/after
        result = []
        inserted = False
        for e in other_entries:
            if not inserted and e.get("subgroup") == target_sg:
                if direction == "before":
                    result.extend(sg_entries)
                    inserted = True
            result.append(e)
            if not inserted and e.get("subgroup") == target_sg:
                # Check if next entry is different subgroup
                idx = other_entries.index(e)
                if idx + 1 >= len(other_entries) or other_entries[idx + 1].get("subgroup") != target_sg:
                    if direction == "after":
                        result.extend(sg_entries)
                        inserted = True
        if not inserted:
            result.extend(sg_entries)
        data[si]["entries"] = result

    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)

    return jsonify({"ok": True})


@app.route("/api/campaign/<campaign_id>/move-subgroup", methods=["POST"])
def api_move_subgroup(campaign_id):
    path = DATA_DIR / f"{campaign_id}.json"
    if not path.exists():
        return jsonify({"error": "Campaign not found"}), 404

    body = request.json
    from_si = body.get("from_si")
    to_si = body.get("to_si")
    sg_name = body.get("subgroup")
    target_sg = body.get("target_subgroup")

    with open(path) as f:
        data = json.load(f)

    if (from_si is None or to_si is None
            or from_si >= len(data) or to_si >= len(data)):
        return jsonify({"error": "Invalid indices"}), 400

    sg_entries = [e for e in data[from_si]["entries"] if e.get("subgroup") == sg_name]
    data[from_si]["entries"] = [e for e in data[from_si]["entries"] if e.get("subgroup") != sg_name]

    if target_sg is not None:
        insert_idx = None
        for i, e in enumerate(data[to_si]["entries"]):
            if e.get("subgroup") == target_sg:
                insert_idx = i
                break
        if insert_idx is not None:
            for j, e in enumerate(sg_entries):
                data[to_si]["entries"].insert(insert_idx + j, e)
        else:
            data[to_si]["entries"].extend(sg_entries)
    else:
        data[to_si]["entries"].extend(sg_entries)

    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)

    return jsonify({"ok": True})


@app.route("/api/campaign/<campaign_id>/add-entry", methods=["POST"])
def api_add_entry(campaign_id):
    path = DATA_DIR / f"{campaign_id}.json"
    if not path.exists():
        return jsonify({"error": "Campaign not found"}), 404

    body = request.json
    si = body.get("scenario_idx")
    label = body.get("label", "New Entry").strip()
    subgroup = body.get("subgroup")

    with open(path) as f:
        data = json.load(f)

    if si is None or si >= len(data):
        return jsonify({"error": "Invalid scenario_idx"}), 400

    slug = re.sub(r"[^\w\s\-]", "", label)
    slug = re.sub(r"\s+", "_", slug).lower()[:60]
    existing = {e["label"] for e in data[si]["entries"]}
    base_slug = slug
    counter = 2
    while slug in existing:
        slug = f"{base_slug}_{counter}"
        counter += 1

    entry = {
        "label": slug,
        "display_label": label,
        "text": "",
        "page": 0,
    }
    if subgroup:
        entry["subgroup"] = subgroup

    data[si]["entries"].append(entry)

    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)

    return jsonify({"ok": True, "entry_idx": len(data[si]["entries"]) - 1})


@app.route("/api/campaign/<campaign_id>/entry", methods=["PATCH"])
def api_update_entry(campaign_id):
    path = DATA_DIR / f"{campaign_id}.json"
    if not path.exists():
        return jsonify({"error": "Campaign not found"}), 404

    body = request.json
    scenario_idx = body.get("scenario_idx")
    entry_idx = body.get("entry_idx")
    new_label = body.get("display_label")
    new_text = body.get("text")
    new_subgroup = body.get("subgroup")

    with open(path) as f:
        data = json.load(f)

    if scenario_idx is None or entry_idx is None:
        return jsonify({"error": "scenario_idx and entry_idx required"}), 400
    if scenario_idx >= len(data) or entry_idx >= len(data[scenario_idx]["entries"]):
        return jsonify({"error": "Invalid index"}), 400

    entry = data[scenario_idx]["entries"][entry_idx]
    if new_label is not None:
        entry["display_label"] = new_label
    if new_subgroup is not None:
        entry["subgroup"] = new_subgroup if new_subgroup else None
    if new_text is not None:
        entry["text"] = new_text

    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)

    return jsonify({"ok": True})


@app.route("/api/campaign/<campaign_id>/reorder", methods=["POST"])
def api_reorder_entry(campaign_id):
    path = DATA_DIR / f"{campaign_id}.json"
    if not path.exists():
        return jsonify({"error": "Campaign not found"}), 404

    body = request.json
    si = body.get("scenario_idx")
    from_idx = body.get("from_idx")
    to_idx = body.get("to_idx")

    with open(path) as f:
        data = json.load(f)

    if si is None or from_idx is None or to_idx is None:
        return jsonify({"error": "scenario_idx, from_idx, and to_idx required"}), 400

    entries = data[si]["entries"]
    if from_idx >= len(entries) or to_idx >= len(entries):
        return jsonify({"error": "Invalid index"}), 400

    entry = entries.pop(from_idx)
    entries.insert(to_idx, entry)

    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)

    return jsonify({"ok": True})


@app.route("/api/campaign/<campaign_id>/move-entry", methods=["POST"])
def api_move_entry(campaign_id):
    path = DATA_DIR / f"{campaign_id}.json"
    if not path.exists():
        return jsonify({"error": "Campaign not found"}), 404

    body = request.json
    from_si = body.get("from_si")
    from_ei = body.get("from_ei")
    to_si = body.get("to_si")
    to_ei = body.get("to_ei")

    with open(path) as f:
        data = json.load(f)

    if (from_si is None or from_ei is None or to_si is None
            or from_si >= len(data) or to_si >= len(data)
            or from_ei >= len(data[from_si]["entries"])):
        return jsonify({"error": "Invalid indices"}), 400

    entry = data[from_si]["entries"].pop(from_ei)

    if to_ei is None or to_ei >= len(data[to_si]["entries"]):
        data[to_si]["entries"].append(entry)
    else:
        data[to_si]["entries"].insert(to_ei, entry)

    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)

    return jsonify({"ok": True})


@app.route("/api/campaign/<campaign_id>/generate-entry", methods=["POST"])
def api_generate_single_entry(campaign_id):
    path = DATA_DIR / f"{campaign_id}.json"
    if not path.exists():
        return jsonify({"error": "Campaign not found"}), 404

    settings = _load_settings()
    api_key = settings.get("api_key") or os.environ.get("ELEVENLABS_API_KEY")
    voice_id = settings.get("voice_id")
    model_id = settings.get("model_id", "eleven_multilingual_v2")

    if not api_key:
        return jsonify({"error": "No API key configured"}), 400
    if not voice_id:
        return jsonify({"error": "No voice selected"}), 400

    body = request.json
    si = body.get("scenario_idx")
    ei = body.get("entry_idx")

    with open(path) as f:
        data = json.load(f)

    if si is None or ei is None or si >= len(data) or ei >= len(data[si]["entries"]):
        return jsonify({"error": "Invalid index"}), 400

    scenario = data[si]
    entry = scenario["entries"][ei]

    old_audio = _resolve_audio_path(campaign_id, scenario, entry)
    if old_audio.exists():
        old_audio.unlink()

    new_rel = _build_audio_path(campaign_id, scenario, entry, ext=audio_ext(entry['text']))
    filepath = AUDIO_DIR / new_rel
    filepath.parent.mkdir(parents=True, exist_ok=True)

    try:
        generate_audio_entry(
            text=entry["text"],
            filepath=str(filepath),
            api_key=api_key,
            voice_id=voice_id,
            model_id=model_id,
        )
    except Exception as e:
        return jsonify({"error": str(e)}), 500

    from datetime import datetime, timezone
    entry["audio_file"] = new_rel
    entry["generated_at"] = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    entry["generated_model"] = model_id

    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)

    return jsonify({"ok": True, "size_kb": round(filepath.stat().st_size / 1024, 1)})


@app.route("/api/campaign/<campaign_id>/attach-audio", methods=["POST"])
def api_attach_audio(campaign_id):
    path = DATA_DIR / f"{campaign_id}.json"
    if not path.exists():
        return jsonify({"error": "Campaign not found"}), 404

    if "audio" not in request.files:
        return jsonify({"error": "No audio file uploaded"}), 400

    audio_file = request.files["audio"]
    ext = Path(audio_file.filename).suffix.lower()
    if ext not in AUDIO_EXTENSIONS:
        return jsonify({"error": f"Unsupported format. Use: {', '.join(AUDIO_EXTENSIONS)}"}), 400

    si = int(request.form.get("scenario_idx", -1))
    ei = int(request.form.get("entry_idx", -1))

    with open(path) as f:
        data = json.load(f)

    if si < 0 or si >= len(data) or ei < 0 or ei >= len(data[si]["entries"]):
        return jsonify({"error": "Invalid index"}), 400

    scenario = data[si]
    entry = scenario["entries"][ei]

    old_audio = _resolve_audio_path(campaign_id, scenario, entry)
    if old_audio.exists():
        old_audio.unlink()

    new_rel = _build_audio_path(campaign_id, scenario, entry, ext=ext.lstrip('.'))
    filepath = AUDIO_DIR / new_rel
    filepath.parent.mkdir(parents=True, exist_ok=True)
    audio_file.save(str(filepath))

    from datetime import datetime, timezone
    entry["audio_file"] = new_rel
    entry["generated_at"] = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    entry["generated_model"] = "uploaded"

    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)

    return jsonify({"ok": True, "size_kb": round(filepath.stat().st_size / 1024, 1)})


@app.route("/api/campaign/<campaign_id>/entry", methods=["DELETE"])
def api_delete_entry(campaign_id):
    path = DATA_DIR / f"{campaign_id}.json"
    if not path.exists():
        return jsonify({"error": "Campaign not found"}), 404

    body = request.json
    scenario_idx = body.get("scenario_idx")
    entry_idx = body.get("entry_idx")

    with open(path) as f:
        data = json.load(f)

    if scenario_idx is None or entry_idx is None:
        return jsonify({"error": "scenario_idx and entry_idx required"}), 400
    if scenario_idx >= len(data) or entry_idx >= len(data[scenario_idx]["entries"]):
        return jsonify({"error": "Invalid index"}), 400

    entry = data[scenario_idx]["entries"][entry_idx]
    keep_audio = body.get("keep_audio", False)
    if not keep_audio:
        audio_path = _resolve_audio_path(campaign_id, data[scenario_idx], entry)
        if audio_path.exists():
            audio_path.unlink()

    data[scenario_idx]["entries"].pop(entry_idx)

    if len(data[scenario_idx]["entries"]) == 0:
        data.pop(scenario_idx)

    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)

    return jsonify({"ok": True})


@app.route("/api/campaign/<campaign_id>", methods=["DELETE"])
def api_delete_campaign(campaign_id):
    body = request.get_json(silent=True) or {}
    keep_audio = body.get("keep_audio", False)
    path = DATA_DIR / f"{campaign_id}.json"
    if path.exists():
        path.unlink()
    _remove_covers(campaign_id)
    _remove_progress(campaign_id)
    if not keep_audio:
        old_dir = AUDIO_DIR / campaign_id
        if old_dir.exists():
            shutil.rmtree(old_dir)
        new_dir = AUDIO_DIR / _sanitize_for_path(campaign_id.replace("_", " ").title())
        if new_dir.exists():
            shutil.rmtree(new_dir)
    return jsonify({"ok": True})


@app.route("/api/generate/<campaign_id>", methods=["POST"])
def api_generate(campaign_id):
    path = DATA_DIR / f"{campaign_id}.json"
    if not path.exists():
        return jsonify({"error": "Campaign not found"}), 404

    body = request.get_json(silent=True) or {}
    settings = _load_settings()
    api_key = body.get("api_key") or settings.get("api_key") or os.environ.get("ELEVENLABS_API_KEY")
    voice_id = body.get("voice_id") or settings.get("voice_id")
    model_id = settings.get("model_id", "eleven_multilingual_v2")

    if not api_key:
        return jsonify({"error": "No API key configured"}), 400
    if not voice_id:
        return jsonify({"error": "No voice selected"}), 400

    # Optional scope: one scenario (scenario_idx), or one subgroup of it (+ subgroup)
    scope_si = body.get("scenario_idx")
    scope_sg = body.get("subgroup")

    with open(path, encoding="utf-8") as f:
        sections = json.load(f)

    if scope_si is not None and not (isinstance(scope_si, int) and 0 <= scope_si < len(sections)):
        return jsonify({"error": "Invalid scenario index"}), 400
    if scope_sg is not None and scope_si is None:
        return jsonify({"error": "subgroup needs scenario_idx"}), 400

    with generation_lock:
        for jid, j in generation_jobs.items():
            if j["campaign_id"] == campaign_id and j["status"] == "running":
                return jsonify({"error": "Audio is already being generated for this campaign", "job_id": jid}), 409

        # Only entries without audio; already-generated ones are left alone
        todo = []
        for si, scenario in enumerate(sections):
            if scope_si is not None and si != scope_si:
                continue
            for ei, entry in enumerate(scenario["entries"]):
                if scope_sg is not None and entry.get("subgroup") != scope_sg:
                    continue
                if not entry.get("text", "").strip():
                    continue
                if _resolve_audio_path(campaign_id, scenario, entry).exists():
                    continue
                todo.append((si, ei))

        job_id = str(uuid.uuid4())[:8]
        generation_jobs[job_id] = {
            "campaign_id": campaign_id,
            "scope": (scope_sg if scope_sg is not None
                      else sections[scope_si]["scenario"] if scope_si is not None
                      else "whole campaign"),
            "status": "running",
            "total": len(todo),
            "completed": 0,
            "errors": 0,
            "characters": sum(len(sections[si]["entries"][ei]["text"]) for si, ei in todo),
            "current": "",
            "last_error": "",
        }

    def save_result(si, snapshot, new_rel):
        """Record the new audio on the entry in the file as it is *now*, so
        edits made while the job runs are kept. The entry is found at its old
        position, or by label + text if it was moved meanwhile."""
        from datetime import datetime, timezone
        with generation_lock:
            with open(path, encoding="utf-8") as f:
                data = json.load(f)

            def same(e):
                return e.get("label") == snapshot.get("label") and e.get("text") == snapshot.get("text")

            target = None
            if si < len(data):
                target = next((e for e in data[si]["entries"] if same(e)), None)
            if target is None:
                target = next((e for s in data for e in s["entries"] if same(e)), None)
            if target is None:
                return False  # deleted or edited meanwhile; leave it
            target["audio_file"] = new_rel
            target["generated_at"] = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
            target["generated_model"] = model_id
            with open(path, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=2, ensure_ascii=False)
            return True

    def run_generation():
        job = generation_jobs[job_id]
        try:
            for si, ei in todo:
                scenario = sections[si]
                entry = scenario["entries"][ei]
                new_rel = _build_audio_path(campaign_id, scenario, entry, ext=audio_ext(entry['text']))
                filepath = AUDIO_DIR / new_rel
                filepath.parent.mkdir(parents=True, exist_ok=True)

                job["current"] = f"{scenario['scenario']} / {entry['display_label']}"
                try:
                    generate_audio_entry(
                        text=entry["text"],
                        filepath=str(filepath),
                        api_key=api_key,
                        voice_id=voice_id,
                        model_id=model_id,
                    )
                    save_result(si, entry, new_rel)
                    job["completed"] += 1
                except Exception as e:
                    job["errors"] += 1
                    job["last_error"] = str(e)

                time.sleep(0.2)
        finally:
            job["status"] = "complete"
            job["current"] = ""

    thread = threading.Thread(target=run_generation, daemon=True)
    thread.start()

    return jsonify({"job_id": job_id, "total": len(todo)})


@app.route("/api/generate/status/<job_id>")
def api_generate_status(job_id):
    job = generation_jobs.get(job_id)
    if not job:
        return jsonify({"error": "Job not found"}), 404
    return jsonify(job)


@app.route("/api/generate/active/<campaign_id>")
def api_generate_active(campaign_id):
    """The campaign's running bulk job, if any (lets a reloaded page pick it up)."""
    for jid, j in list(generation_jobs.items()):
        if j["campaign_id"] == campaign_id and j["status"] == "running":
            return jsonify({"job_id": jid, **j})
    return jsonify({"job_id": None})


@app.route("/api/settings", methods=["GET"])
def api_get_settings():
    # Guests only get the look of the page
    if auth.current_role() == "guest":
        return jsonify({"tentacle_style": _load_settings().get("tentacle_style", "original")})
    # The API key never leaves the server; the page only learns whether one is set
    s = dict(_load_settings())
    key = s.pop("api_key", "") or ""
    s["api_key_set"] = bool(key)
    s["api_key_hint"] = key[-4:] if len(key) >= 8 else ""
    return jsonify(s)


@app.route("/api/settings", methods=["PUT"])
def api_update_settings():
    settings = _load_settings()
    updates = dict(request.json or {})
    updates.pop("api_key_set", None)
    updates.pop("api_key_hint", None)
    if not updates.get("api_key"):
        updates.pop("api_key", None)   # blank = keep the saved key
    settings.update(updates)
    _save_settings(settings)
    return jsonify({"ok": True})


# Watchtower (the updater container next to the app) can be asked to look for a
# new image now, over its HTTP API, instead of waiting for its 5-minute poll.
# When it finds one it restarts this very container, so the call runs in a
# thread and we only wait a few seconds to report an immediate failure.
UPDATE_CHECK_WAIT = 8


@app.route("/api/update-check", methods=["POST"])
def api_update_check():
    token = os.environ.get("WATCHTOWER_TOKEN")
    if not token:
        return jsonify({"error": "The updater is not set up here (WATCHTOWER_TOKEN is missing)"}), 400
    base = os.environ.get("WATCHTOWER_URL", "http://watchtower:8080").rstrip("/")
    outcome = {}

    def call():
        req = urllib.request.Request(
            base + "/v1/update", method="POST",
            headers={"Authorization": f"Bearer {token}"},
        )
        try:
            with urllib.request.urlopen(req, timeout=600) as r:
                outcome["status"] = r.status
        except Exception as e:
            outcome["error"] = str(e)

    worker = threading.Thread(target=call, daemon=True)
    worker.start()
    worker.join(UPDATE_CHECK_WAIT)
    if "error" in outcome:
        return jsonify({"error": f"Could not reach the updater: {outcome['error']}"}), 502
    # finished = the check ended without restarting us, i.e. nothing new;
    # still running = it is pulling an image or restarting the app
    return jsonify({"ok": True, "finished": not worker.is_alive()})


@app.route("/api/credits")
def api_credits():
    settings = _load_settings()
    api_key = settings.get("api_key") or os.environ.get("ELEVENLABS_API_KEY")
    if not api_key:
        return jsonify({"error": "No API key configured"}), 400

    import urllib.request
    req = urllib.request.Request(
        "https://api.elevenlabs.io/v1/user/subscription",
        headers={"xi-api-key": api_key},
    )
    try:
        with urllib.request.urlopen(req) as r:
            data = json.loads(r.read())
            reset_unix = data.get("next_character_count_reset_unix")
            days_left = None
            if reset_unix:
                import math
                days_left = max(0, math.ceil((reset_unix - time.time()) / 86400))
            return jsonify({
                "tier": data.get("tier"),
                "character_limit": data.get("character_limit"),
                "character_count": data.get("character_count"),
                "remaining": data.get("character_limit", 0) - data.get("character_count", 0),
                "days_until_reset": days_left,
            })
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/api/arkhamdb/packs")
def api_arkhamdb_packs():
    cache_path = DATA_DIR / "_arkhamdb_packs.json"

    cycle_names = {
        1: "Core Set",
        2: "The Dunwich Legacy",
        3: "The Path to Carcosa",
        4: "The Forgotten Age",
        5: "The Circle Undone",
        6: "The Dream-Eaters",
        7: "The Innsmouth Conspiracy",
        8: "Edge of the Earth",
        9: "The Scarlet Keys",
        10: "The Feast of Hemlock Vale",
        11: "The Drowned City",
        12: "Core Set (2026)",
        13: "Children of Blood",
        50: "Return To...",
        60: "Investigator Starter Decks",
        61: "Investigator Starter Decks (2)",
        70: "Standalone Scenarios",
        80: "Promo / Books",
        90: "Challenge Scenarios",
    }

    packs_without_agenda_act = {
        "promo", "books", "hoth", "iotv", "tdor", "tftbw", "tdg", "bob",
        "nat", "har", "win", "jac", "ste", "rcore", "dre", "eoep", "tskp",
        "otr", "blbe", "ptr", "dwlp", "ptcp", "tcup", "fhvp", "hfa", "tfap",
        "pap", "tdep", "ticp", "aof", "tdcp", "tom", "car", "and", "mar", "mig",
    }

    def build_pack_list(raw_packs):
        return [
            {
                "code": p["code"],
                "name": p["name"],
                "cycle": cycle_names.get(p.get("cycle_position", 0), "Other"),
                "cycle_position": p.get("cycle_position", 99),
            }
            for p in raw_packs
            if p["code"] not in packs_without_agenda_act
        ]

    if cache_path.exists():
        with open(cache_path) as f:
            cached = json.load(f)
        def refresh_cache():
            import urllib.request
            try:
                req = urllib.request.Request(
                    "https://arkhamdb.com/api/public/packs/",
                    headers={"User-Agent": "ArkhamTTS/1.0"},
                )
                with urllib.request.urlopen(req, timeout=30) as r:
                    packs = json.loads(r.read())
                    with open(cache_path, "w") as fw:
                        json.dump(build_pack_list(packs), fw)
            except Exception:
                pass
        threading.Thread(target=refresh_cache, daemon=True).start()
        return jsonify(cached)

    import urllib.request
    req = urllib.request.Request(
        "https://arkhamdb.com/api/public/packs/",
        headers={"User-Agent": "ArkhamTTS/1.0"},
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            packs = json.loads(r.read())
            result = build_pack_list(packs)
            with open(cache_path, "w") as f:
                json.dump(result, f)
            return jsonify(result)
    except Exception as e:
        return jsonify({"error": f"Could not reach ArkhamDB: {e}"}), 500


def _card_html_text(text):
    import html as html_mod
    if not text:
        return ""
    return html_mod.unescape(re.sub(r"<[^>]+>", "", text)).strip()


_SHARED_CONDITION = re.compile(r"^(in either case|regardless|no matter)|also read", re.IGNORECASE)


def card_back_choices(text):
    """Read-aloud text of a card side from its HTML rules text, as a list of
    (condition, text). condition is None for a single passage; a side with
    several "If …:" branches gives one choice per branch.

    Read-aloud text is italic, a <blockquote>, or a quoted paragraph after a
    bold "…read the following:" (Lost in Time and Space agendas). Passages
    outside a condition or under "In either case" / "Regardless…" / "No matter
    how…" are shared and added to every choice; with only one condition, an
    "Otherwise" choice holds the shared passages alone."""
    if not text:
        return []
    text = re.sub(r"<(/?)em>", r"<\1i>", text)
    text = re.sub(r"<b>\s*<hr\s*/?>", "<hr><b>", text)
    text = re.sub(r"<(hr|br)\s*/?>", "\n", text)
    # one header / passage per line
    text = re.sub(r":\s*</b>", ":</b>\n", text)
    text = re.sub(r"</blockquote>", "</blockquote>\n", text)

    sections = [[None, []]]  # [condition, lines]
    for line in text.split("\n"):
        plain = _card_html_text(line)
        is_header = (
            len(plain) < 200 and (
                (line.lstrip().startswith("<b>") and plain.endswith(":"))
                or re.search(r"read the following", plain, re.IGNORECASE)
            )
        )
        if is_header:
            # "Check your supplies. If X, that investigator reads the following:" → "If X"
            cond = re.sub(r"^.*?\.\s+(?=If )", "", plain)
            cond = re.sub(r',"', '"', cond)  # If "you took the keys by force,"
            cond = re.split(r"(?:,[^,]*)?\breads? the following", cond, flags=re.IGNORECASE)[0]
            cond = cond.rstrip(" :.")
            # only real conditions name a choice; "In either case", "Regardless…"
            # and instructions ("The investigator entering the Engine Car
            # reads…") are passages everyone reads
            if not re.match(r"(If|Otherwise)\b", cond) or _SHARED_CONDITION.search(cond):
                cond = None
            sections.append([cond, [line]])
        else:
            sections[-1][1].append(line)

    def passages(cond, lines):
        body = "\n".join(lines)
        parts = re.findall(r"<i>(.*?)</i>", body, re.DOTALL)
        if not parts:
            parts = re.findall(r"<blockquote>(.*?)</blockquote>", body, re.DOTALL)
        if not parts:
            parts = [m.strip()[1:-1] for m in re.findall(
                r"read the following:?\s*</b>\s*\n\s*(\"[^\n]+\")", body, re.IGNORECASE)]
        parts = [_card_html_text(p) for p in parts]
        return [p for p in parts if len(p) > 20
                and not (p.startswith("(") and p.endswith(")"))   # "(page 23)"
                and not re.match(r"If .*[,:]$", p)]               # italic sub-conditions

    choices, shared_before, shared_after = [], [], []
    for cond, lines in sections:
        found = passages(cond, lines)
        if not found:
            continue
        if cond is None:
            (shared_after if choices else shared_before).extend(found)
        else:
            choices.append((cond, found))

    if len(choices) >= 2 or (choices and (shared_before or shared_after)):
        result = [(c, " ".join(shared_before + found + shared_after)) for c, found in choices]
        if len(choices) == 1:
            result.append(("Otherwise", " ".join(shared_before + shared_after)))
        return result
    if len(choices) == 1:
        # one condition, nothing else to read: the condition is kept so the
        # card can show when to read it
        return [(choices[0][0], " ".join(choices[0][1]))]
    everything = shared_before + shared_after
    return [(None, " ".join(everything))] if everything else []


@app.route("/api/arkhamdb/import/<campaign_id>", methods=["POST"])
def api_arkhamdb_import(campaign_id):
    path = DATA_DIR / f"{campaign_id}.json"
    if not path.exists():
        return jsonify({"error": "Campaign not found"}), 404

    pack_code = request.json.get("pack_code")
    if not pack_code:
        return jsonify({"error": "Pack code required"}), 400

    import urllib.request
    req = urllib.request.Request(
        f"https://arkhamdb.com/api/public/cards/{pack_code}",
        headers={"User-Agent": "ArkhamTTS/1.0"},
    )
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            cards = json.loads(r.read())
    except Exception as e:
        return jsonify({"error": f"Failed to fetch from ArkhamDB: {e}"}), 500

    agenda_act = sorted(
        [c for c in cards if c.get("type_code") in ("agenda", "act")],
        key=lambda c: c.get("position", 0),
    )

    if not agenda_act:
        return jsonify({"error": "No agenda/act cards found in this pack"}), 404

    with open(path) as f:
        data = json.load(f)

    existing_scenarios = {
        s["scenario"].lower().replace(" ", ""): i for i, s in enumerate(data)
    }

    def match_scenario(encounter_code):
        if not encounter_code:
            return None
        enc_clean = re.sub(r"[^a-z0-9]", "", encounter_code.lower())
        for name, idx in existing_scenarios.items():
            name_clean = re.sub(r"[^a-z0-9]", "", name)
            if enc_clean in name_clean or name_clean in enc_clean:
                return idx
        return None

    # Fallback for sub-encounter sets whose name isn't a scenario (Black
    # Stars Rise's "vortex"/"flood" agendas, In the Clutches of Chaos's
    # "music_of_the_damned"): such a card belongs to the scenario whose
    # scenario card comes last before it in the pack. Campaign expansions
    # (ptcc, tcuc, eoec…) hold every scenario, each followed by its cards.
    scenario_cards = sorted(
        (c.get("position", 0), c["encounter_code"]) for c in cards
        if c.get("type_code") == "scenario" and c.get("encounter_code"))

    def pack_scenario_code(card):
        before = [code for pos, code in scenario_cards if pos <= card.get("position", 0)]
        if before:
            return before[-1]
        codes = {code for _, code in scenario_cards}
        return next(iter(codes)) if len(codes) == 1 else None

    def resolve_scenario(card):
        encounter_code = card.get("encounter_code", "")
        alias = ENCOUNTER_ALIASES.get(encounter_code)
        if alias:
            si = match_scenario(alias)
            if si is not None:
                return si
        si = match_scenario(encounter_code)
        if si is None:
            fallback = pack_scenario_code(card)
            if fallback:
                si = match_scenario(fallback)
        return si

    # Some packs have several cards sharing one name: alternate agenda decks
    # (Black Stars Rise) or alternate backs of one act (Threads of Fate's
    # "At the Exhibit"). Copies whose read-aloud text differs on a side get a
    # suffix there: the encounter set when the copies come from different
    # sets, else the card's back title.
    by_name = {}
    for c in agenda_act:
        by_name.setdefault((c["type_code"], c["name"]), []).append(c)

    def card_sides(c):
        """Read-aloud choices per side: [(condition or None, text)]."""
        front = _card_html_text(c.get("flavor", ""))
        back = _card_html_text(c.get("back_flavor", ""))
        return ([(None, front)] if front else [],
                [(None, back)] if back else card_back_choices(c.get("back_text", "")))

    def twin_suffix(card, side):
        """(label part, display part) telling this copy apart, or None."""
        twins = [t for t in by_name[(card["type_code"], card["name"])]
                 if any(len(x) > 20 for _, x in card_sides(t)[side])]
        if len(twins) < 2 or len({tuple(card_sides(t)[side]) for t in twins}) < 2:
            return None
        enc = card.get("encounter_code", "")
        if len({t.get("encounter_code") for t in twins}) > 1:
            return enc, card.get("encounter_name") or enc.replace("_", " ").title()
        name = (side and card.get("back_name")) or f"v. {twins.index(card) + 1}"
        return slug(name, 40).strip("_"), name

    def slug(text, limit=60):
        text = re.sub(r"[^\w\s\-]", "", text)
        return re.sub(r"\s+", "_", text).lower()[:limit]

    added = 0
    skipped = 0
    replaced = []
    relabeled = []
    for card in agenda_act:
        card_type = card["type_code"].title()
        enc = card.get("encounter_code", "")
        si = resolve_scenario(card)

        if si is None:
            scenario_name = enc.replace("_", " ").title()
            data.append({
                "scenario": scenario_name,
                "scenario_folder": re.sub(r"\s+", "_", scenario_name).lower()[:60],
                "entries": [],
            })
            si = len(data) - 1
            existing_scenarios[scenario_name.lower().replace(" ", "")] = si

        entries = data[si]["entries"]
        card_prefix = f"{card_type.lower()}_{slug(card['name'])}_"
        suffixes = [twin_suffix(card, 0), twin_suffix(card, 1)]
        card_bases = [card_prefix + (f"{sfx[0]}_" if sfx else "") + name
                      for sfx, name in zip(suffixes, ("front", "back"))]

        def of_this_card(label):
            # any side, choice or copy of a card with this name
            rest = label[len(card_prefix):] if label.startswith(card_prefix) else None
            return rest is not None and re.search(r"(^|_)(front|back)(_|$)", rest) is not None

        for side, side_name in ((0, "front"), (1, "back")):
            choices = [(c, t) for c, t in card_sides(card)[side] if t and len(t) > 20]
            if not choices:
                continue
            twin = suffixes[side]
            base_label = card_bases[side]

            # Choices (branches or alternate copies) replace an entry imported
            # before they were split: all branches in one text, or only one
            # copy. Its audio file stays on disk.
            split = len(choices) > 1
            if split or twin:
                plain = card_prefix + side_name
                old = next((e for e in entries if e["label"] == plain), None)
                if old is not None:
                    entries.remove(old)
                    replaced.append(old.get("display_label") or plain)

            used = set()
            for cond, text in choices:
                variant = ", ".join(v for v in (twin and twin[1], cond) if v)
                label = base_label
                if cond and split:
                    label = f"{base_label}_{slug(cond, 50).strip('_')}"
                    n = 2
                    while label in used:
                        label = f"{base_label}_{slug(cond, 50).strip('_')}_{n}"
                        n += 1
                used.add(label)
                display = (f"{card_type}: {card['name']}"
                           + (f" – {variant}" if variant else "")
                           + f" ({side_name.title()})")
                existing = next((e for e in entries if e["label"] == label), None)
                if existing is not None:
                    # an older import without the condition: add it to the name
                    # (label, text and audio unchanged)
                    unconditional = (f"{card_type}: {card['name']}"
                                     + (f" – {twin[1]}" if twin else "")
                                     + f" ({side_name.title()})")
                    if display != unconditional and existing.get("display_label") == unconditional:
                        existing["display_label"] = display
                        relabeled.append(display)
                    else:
                        skipped += 1
                    continue
                new_entry = {
                    "label": label,
                    "display_label": display,
                    "text": text,
                    "page": 0,
                    "subgroup": f"{card_type} Deck",
                }
                # Keep a card's sides together: a back (or a choice) added on
                # a later import goes after the card's last entry
                last = max((i for i, e in enumerate(entries)
                            if of_this_card(e["label"])), default=None)
                if last is not None:
                    entries.insert(last + 1, new_entry)
                else:
                    entries.append(new_entry)
                added += 1

    # Reorder entries so Act/Agenda Deck subgroups come before Resolutions
    for scenario in data:
        entries = scenario["entries"]
        deck_entries = [e for e in entries if (e.get("subgroup") or "").endswith("Deck")]
        other_entries = [e for e in entries if not (e.get("subgroup") or "").endswith("Deck")]
        # Insert deck entries before the Resolutions subgroup
        result = []
        inserted = False
        for e in other_entries:
            if not inserted and e.get("subgroup") == "Resolutions":
                result.extend(deck_entries)
                inserted = True
            result.append(e)
        if not inserted:
            result.extend(deck_entries)
        scenario["entries"] = result

    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)

    return jsonify({"ok": True, "added": added, "skipped": skipped,
                    "replaced": replaced, "relabeled": relabeled,
                    "cards": len(agenda_act)})


@app.route("/audio/<path:filepath>")
def serve_audio(filepath):
    return send_from_directory(str(AUDIO_DIR), filepath)


if __name__ == "__main__":
    print("\n  Arkham Horror TTS App")
    print("  Open http://localhost:5000 in your browser\n")
    app.run(debug=False, host="0.0.0.0", port=5000)
