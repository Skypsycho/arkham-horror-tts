"""Campaign companion: playthroughs, Campaign Log operations, undo, the old
progress format, and the campaign rules files (campaign_rules/*.json)."""
import json

import pytest

import app as appmod
import companion


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(appmod, "DATA_DIR", tmp_path)
    monkeypatch.setattr(appmod, "AUDIO_DIR", tmp_path / "audio")
    monkeypatch.setattr(appmod, "COVERS_DIR", tmp_path / "_covers")
    monkeypatch.setitem(appmod.app.config, "AUTH_DISABLED", True)
    (tmp_path / "the_dunwich_legacy.json").write_text(json.dumps([]), encoding="utf-8")
    (tmp_path / "tsk.json").write_text(json.dumps([]), encoding="utf-8")
    return appmod.app.test_client()


def create(client, cid="the_dunwich_legacy", **body):
    body.setdefault("group", "Tuesday")
    r = client.post(f"/api/campaign/{cid}/playthroughs", json=body)
    assert r.status_code == 200, r.json
    return r.json


def patch(client, pid, ops, record=None, cid="the_dunwich_legacy"):
    return client.patch(f"/api/campaign/{cid}/playthroughs/{pid}",
                        json={"ops": ops, **({"record": record} if record else {})})


def test_create_with_difficulty_bag_and_investigators(client):
    pt = create(client, difficulty="Standard",
                investigators=[{"player": "Sky", "name": "Roland Banks"}, {"player": "", "name": ""}])
    assert pt["group"] == "Tuesday" and pt["difficulty"] == "Standard"
    assert pt["chaos"]["skull"] == 2 and pt["chaos"]["-4"] == 1 and "tablet" not in pt["chaos"]
    assert [i["name"] for i in pt["investigators"]] == ["Roland Banks", ""]
    data = client.get("/api/campaign/the_dunwich_legacy/companion").json
    assert data["definition"]["name"] == "The Dunwich Legacy"
    assert [p["id"] for p in data["playthroughs"]] == [pt["id"]]
    assert "undo" not in data["playthroughs"][0]


def test_two_groups_are_separate(client):
    a = create(client, group="Tuesday")
    b = create(client, group="Friday")
    patch(client, a["id"], [{"op": "note", "text": "the students were rescued"}])
    data = client.get("/api/campaign/the_dunwich_legacy/companion").json
    notes = {p["group"]: [n["text"] for n in p["notes"]] for p in data["playthroughs"]}
    assert notes == {"Tuesday": ["the students were rescued"], "Friday": []}
    assert b["id"] != a["id"]


def test_notes_lists_counters_chaos(client):
    pid = create(client)["id"]
    r = patch(client, pid, [
        {"op": "note", "text": "the Ghoul Priest is still alive", "scenario": "The Gathering"},
        {"op": "note", "text": "The Ghoul Priest is still alive"},          # same note, no duplicate
        {"op": "list", "list": "sacrificed", "value": "Earl Sawyer"},
        {"op": "list", "list": "sacrificed", "value": "earl sawyer"},
        {"op": "counter", "key": "brood", "delta": 3},
        {"op": "counter", "key": "brood", "delta": -5},
        {"op": "chaos", "token": "tablet", "delta": 2},
        {"op": "chaos", "token": "tablet", "delta": -1},
    ]).json
    assert [n["text"] for n in r["notes"]] == ["the Ghoul Priest is still alive"]
    assert r["notes"][0]["scenario"] == "The Gathering"
    assert r["lists"] == {"sacrificed": ["Earl Sawyer"]}
    assert r["counters"] == {"brood": 0}
    assert r["chaos"]["tablet"] == 1
    r = patch(client, pid, [{"op": "note", "text": "the ghoul priest is still alive", "state": "crossed"},
                            {"op": "chaos", "token": "tablet", "delta": -1}]).json
    assert r["notes"][0]["crossed"] is True and "tablet" not in r["chaos"]
    r = patch(client, pid, [{"op": "note", "text": "the Ghoul Priest is still alive", "state": "off"}]).json
    assert r["notes"] == []


def test_investigators_xp_trauma_status(client):
    pid = create(client, investigators=[{"name": "Roland"}, {"name": "Agnes"}])["id"]
    r = patch(client, pid, [
        {"op": "inv", "all": True, "field": "xp", "delta": 3},
        {"op": "inv", "idx": 0, "field": "xp", "delta": -2, "spend": True},
        {"op": "inv", "idx": 1, "field": "status", "value": "killed"},
        {"op": "inv", "all": True, "field": "physical", "delta": 1},   # the dead don't suffer
        {"op": "inv_add", "name": "Daisy"},
    ]).json
    roland, agnes, daisy = r["investigators"]
    assert (roland["xp"], roland["earned"], roland["physical"]) == (1, 3, 1)
    assert (agnes["xp"], agnes["status"], agnes["physical"]) == (3, "killed", 0)
    assert daisy["name"] == "Daisy"
    assert patch(client, pid, [{"op": "inv", "idx": 0, "field": "status", "value": "bored"}]).status_code == 400
    # Agnes was killed: a replacement fits even with Roland, Daisy and two more
    r = patch(client, pid, [{"op": "inv_add", "name": "Zoey"}, {"op": "inv_add", "name": "Mark"}]).json
    assert len(r["investigators"]) == 5
    assert patch(client, pid, [{"op": "inv_add", "name": "Too many"}]).status_code == 400
    r = patch(client, pid, [{"op": "inv_remove", "idx": 4}, {"op": "inv_remove", "idx": 3}]).json
    r = patch(client, pid, [{"op": "inv_remove", "idx": 1}]).json
    assert [i["name"] for i in r["investigators"]] == ["Roland", "Daisy"]


def test_bad_batch_changes_nothing(client):
    pid = create(client)["id"]
    r = patch(client, pid, [{"op": "note", "text": "kept?"}, {"op": "chaos", "token": "banana", "delta": 1}])
    assert r.status_code == 400
    pt = client.get("/api/campaign/the_dunwich_legacy/companion").json["playthroughs"][0]
    assert pt["notes"] == []
    assert patch(client, "nope", []).status_code == 404


def test_record_and_undo(client):
    pid = create(client, investigators=[{"name": "Roland"}])["id"]
    first = [{"op": "note", "text": "Professor Warren Rice was kidnapped"},
             {"op": "scenario", "key": "ia", "resolution": "Resolution 2"},
             {"op": "next", "to": "ib"}]
    r = patch(client, pid, first, {"title": "I–A: Resolution 2", "scenario": "I–A"}).json
    assert r["can_undo"] and r["next"] == "ib" and r["scenarios"][0]["key"] == "ia"
    r = patch(client, pid, [{"op": "inv", "all": True, "field": "xp", "delta": 4},
                            {"op": "scenario", "key": "ib", "resolution": "Resolution 1"}],
              {"title": "I–B: Resolution 1"}).json
    assert [h["title"] for h in r["history"]] == ["I–A: Resolution 2", "I–B: Resolution 1"]
    r = client.post(f"/api/campaign/the_dunwich_legacy/playthroughs/{pid}/undo").json
    assert r["investigators"][0]["xp"] == 0
    assert [s["key"] for s in r["scenarios"]] == ["ia"]
    assert [h["title"] for h in r["history"]] == ["I–A: Resolution 2"]
    r = client.post(f"/api/campaign/the_dunwich_legacy/playthroughs/{pid}/undo").json
    assert r["notes"] == [] and r["next"] is None and not r["can_undo"]
    assert client.post(f"/api/campaign/the_dunwich_legacy/playthroughs/{pid}/undo").status_code == 400


def test_log_edits_are_not_undo_steps(client):
    pid = create(client)["id"]
    r = patch(client, pid, [{"op": "free_notes", "value": "Stopped at act 2"}]).json
    assert not r["can_undo"] and r["free_notes"] == "Stopped at act 2"


def test_old_progress_becomes_first_playthrough(client, tmp_path):
    (tmp_path / "_progress.json").write_text(json.dumps({"tsk": {"visited": ["11–B"], "time": 7}}), encoding="utf-8")
    pts = client.get("/api/campaign/tsk/companion").json["playthroughs"]
    assert len(pts) == 1 and pts[0]["visited"] == ["11–B"] and pts[0]["time"] == 7
    assert client.get("/api/campaign/tsk/progress").json == {"visited": ["11–B"], "time": 7}


def test_map_progress_per_playthrough(client):
    a = create(client, cid="tsk", group="A")["id"]
    b = create(client, cid="tsk", group="B")["id"]
    client.post("/api/campaign/tsk/progress", json={"pt": a, "visit": "11–B"})
    client.post("/api/campaign/tsk/progress", json={"pt": b, "time": 5})
    assert client.get(f"/api/campaign/tsk/progress?pt={a}").json == {"visited": ["11–B"], "time": 0}
    assert client.get(f"/api/campaign/tsk/progress?pt={b}").json == {"visited": [], "time": 5}
    assert client.post("/api/campaign/tsk/progress", json={"pt": "zzz", "time": 1}).status_code == 404


def test_delete_playthrough_keeps_backup(client, tmp_path):
    pid = create(client, group="Gone")["id"]
    assert client.delete(f"/api/campaign/the_dunwich_legacy/playthroughs/{pid}").json == {"ok": True}
    assert client.get("/api/campaign/the_dunwich_legacy/companion").json["playthroughs"] == []
    backups = list((tmp_path / "_backups").glob("playthroughs-the_dunwich_legacy-*.json"))
    assert backups and json.loads(backups[0].read_text(encoding="utf-8"))[0]["group"] == "Gone"


def test_append_story_card_once(client):
    pid = create(client, investigators=[{"name": "Roland"}, {"name": "Agnes"}])["id"]
    r = patch(client, pid, [
        {"op": "inv", "idx": 0, "field": "assets", "append": "Lita Chantler"},
        {"op": "inv", "idx": 0, "field": "assets", "append": "lita chantler"},
        {"op": "inv", "all": True, "field": "assets", "append": "Random Madness weakness"},
    ]).json
    assert r["investigators"][0]["assets"] == "Lita Chantler" + chr(10) + "Random Madness weakness"
    assert r["investigators"][1]["assets"] == "Random Madness weakness"


def test_supplies_and_removing_a_story_card(client):
    pid = create(client, investigators=[{"name": "Ursula"}, {"name": "Leo"}])["id"]
    r = patch(client, pid, [
        {"op": "supply", "idx": 0, "item": "Provisions", "delta": 2},
        {"op": "supply", "idx": 1, "item": "Blanket", "delta": 1},
        {"op": "supply", "all": True, "item": "Medicine", "delta": 1},
        {"op": "supply", "idx": 0, "item": "Provisions", "delta": -1},
        {"op": "inv", "idx": 1, "field": "assets", "append": "Alejandro Vela"},
        {"op": "inv", "idx": 1, "field": "assets", "append": "Poisoned (weakness)"},
    ]).json
    assert r["investigators"][0]["supplies"] == {"Provisions": 1, "Medicine": 1}
    assert r["investigators"][1]["supplies"] == {"Blanket": 1, "Medicine": 1}
    r = patch(client, pid, [{"op": "supply", "all": True, "item": "Medicine", "value": 0},
                            {"op": "inv", "idx": 1, "field": "assets", "remove": "poisoned"}]).json
    assert "Medicine" not in r["investigators"][0]["supplies"]
    assert r["investigators"][1]["assets"] == "Alejandro Vela"
    assert patch(client, pid, [{"op": "supply", "idx": 0}]).status_code == 400


def test_unknown_campaign(client):
    assert client.post("/api/campaign/nope/playthroughs", json={}).status_code == 404
    assert client.get("/api/campaign/nope/companion").json["definition"] is None


# ── Rules files ──

RULE_FILES = sorted(companion.DEFINITIONS_DIR.glob("*.json"))


def _conditions(c):
    """Yield every leaf condition in a rules condition."""
    if c is None:
        return
    if isinstance(c, str):
        yield c
    elif "not" in c:
        yield from _conditions(c["not"])
    elif "any" in c or "all" in c:
        for x in c["any"] if "any" in c else c["all"]:
            yield from _conditions(x)
    else:
        yield c


def _norm(s):
    return " ".join(s.lower().replace("’", "'").split()).rstrip(".")


@pytest.mark.parametrize("path", RULE_FILES, ids=lambda p: p.stem)
def test_rules_file_is_consistent(path):
    d = json.loads(path.read_text(encoding="utf-8"))
    keys = [s["key"] for s in d["scenarios"]]
    assert len(keys) == len(set(keys)), "scenario keys must be unique"
    lists = {l["key"] for l in d.get("lists", [])}
    supply_items = {i["name"] for i in (d.get("supplies") or {}).get("items", [])}
    counters = {c["key"] for c in d.get("counters", [])}
    for bag in (d.get("difficulties") or {}).values():
        assert set(bag) <= set(companion.TOKENS)

    pt = companion.new_playthrough(investigators=[{"name": "A"}])
    notes = set()
    conds = []
    for s in d["scenarios"]:
        for k in [s.get("decided_after")] if isinstance(s.get("decided_after"), str) else s.get("decided_after") or []:
            assert k in keys, f"{s['key']}: decided_after {k}"
        for rule in s.get("play", []) + s.get("cards", []) + s.get("setup", []):
            conds.append((s["key"], rule.get("if")))
            conds.append((s["key"], rule.get("undecided")))
            who = rule.get("who")
            if who and ("has" in who or "lacks" in who):
                assert (who.get("has") or who.get("lacks")) in supply_items, f"{s['key']}: unknown supply {who}"
        for item in s.get("setup", []):
            for ops in ([item["ops"]] if "ops" in item else []) + list((item.get("by_difficulty") or {}).values()):
                companion.apply_ops(pt, ops)
        ids = [o["id"] for o in s.get("outcomes", [])]
        assert len(ids) == len(set(ids)), f"{s['key']}: outcome ids must be unique"
        for o in s.get("outcomes", []):
            conds.append((s["key"], o.get("if")))
            nxt = o.get("next")
            for n in [nxt] if isinstance(nxt, str) else nxt or []:
                to = n if isinstance(n, str) else n["to"]
                assert to in keys, f"{s['key']}/{o['id']}: next {to}"
                if isinstance(n, dict):
                    conds.append((s["key"], n.get("if")))
            for st in o.get("steps", []):
                assert st.get("text"), f"{s['key']}/{o['id']}: step without text"
                conds.append((s["key"], st.get("if")))
                if st.get("key_pick"):
                    assert st["key_pick"]["key"] in d.get("keys", []), f"{s['key']}/{o['id']}: unknown Key"
                if st.get("key_steal"):
                    assert all(t["name"] in d.get("bearers", []) for t in st["key_steal"]["thieves"])
                if st.get("pick"):
                    assert st["pick"] in lists
                if st.get("counter_input"):
                    assert st["counter_input"] in counters
                if st.get("counter_add"):
                    assert st["counter_add"] in counters
                if st.get("supply_cross"):
                    assert st["supply_cross"]["item"] in supply_items
                for ops_ in (st.get("by_difficulty") or {}).values():
                    companion.apply_ops(pt, ops_)
                for spec in [(st.get("pick_inv") or {}).get("preselect")]:
                    if spec and ("has" in spec or "lacks" in spec):
                        assert (spec.get("has") or spec.get("lacks")) in supply_items
                pick_inv = st.get("pick_inv")
                if pick_inv:
                    for change in pick_inv.get("each") or [pick_inv]:
                        if "append" in change or "remove" in change:
                            key_ = "append" if "append" in change else "remove"
                            companion.apply_ops(pt, [{"op": "inv", "idx": 0, "field": "assets", key_: change[key_]}])
                        else:
                            companion.apply_ops(pt, [{"op": "inv", "idx": 0, "field": change["field"],
                                                      **({"delta": change["delta"]} if "delta" in change else {"value": change["value"]})}])
                    companion.apply_ops(pt, [{"op": "inv", "idx": 0, "field": "status", "value": ""}])
                choices = st.get("choose") or []
                for c in choices:
                    assert c.get("label") and isinstance(c.get("ops"), list), f"{s['key']}/{o['id']}: choice without label/ops"
                all_ops = (st.get("ops") or []) + [op for c in choices for op in c["ops"]]
                companion.apply_ops(pt, all_ops)   # raises on a malformed op
                notes.update(_norm(op["text"]) for op in all_ops if op["op"] == "note")
                for op in all_ops:
                    if op["op"] == "list":
                        assert op["list"] in lists
                    if op["op"] == "counter":
                        assert op["key"] in counters
                    if op.get("delta_counter"):
                        assert op["delta_counter"] in counters
                    if op["op"] == "key":
                        assert op["key"] in d.get("keys", []), f"{s['key']}/{o['id']}: unknown Key {op['key']!r}"
                        assert op["bearer"] in d.get("bearers", []), f"{s['key']}/{o['id']}: unknown bearer {op['bearer']!r}"
    # Side stories outside the guide record notes the rules can't
    notes.update(_norm(t) for t in d.get("extra_notes", []))
    # Map locations ("Go to location") and locked spots name files the rules know
    codes = {s["title"].split(":")[0] for s in d["scenarios"]}
    for place, code in (d.get("locations") or {}).items():
        assert code in codes, f"location {place}: unknown file {code}"
    for code in (d.get("locked") or {}):
        assert code in codes, f"locked: unknown file {code}"
    # The finale's vote (The Scarlet Keys): every variant's condition and votes
    trial = d.get("trial")
    if trial:
        assert trial["scenario"] in keys
        conds.append(("trial", trial.get("skip_to_6")))
        for sec in trial["sections"]:
            assert sec["variants"][-1]["if"] == {"all": []}, f"trial {sec['name']}: last variant must always apply"
            for v in sec["variants"]:
                conds.append(("trial", v["if"]))
                assert set(v["votes"].values()) <= {"yea", "nay", "abstain", "silent"}
    # A condition naming a note nobody records is a typo: it would never apply
    for key, c in conds:
        for leaf in _conditions(c):
            if isinstance(leaf, str):
                assert _norm(leaf) in notes, f"{key}: condition names an unknown note: {leaf!r}"
            elif "listed" in leaf:
                assert leaf["listed"][0] in lists
            elif "count" in leaf:
                assert leaf["count"][0] in lists | counters
            elif "done" in leaf:
                assert leaf["done"] in keys
            elif "resolution" in leaf:
                assert leaf["resolution"][0] in keys
            elif "compare" in leaf:
                a, op, b = leaf["compare"]
                assert op in ("<", "<=", "==", ">=", ">")
                for k in (a, b):
                    if isinstance(k, dict):
                        # {"notes": [...]}: how many of these notes are recorded (or crossed off)
                        for n in k["notes"]:
                            assert _norm(n if isinstance(n, str) else n["crossed"]) in notes, f"{key}: compare names an unknown note: {n!r}"
                        continue
                    assert isinstance(k, int) or k in lists | counters or (k.startswith("chaos:") and k[6:] in companion.TOKENS), f"{key}: compare {k!r}"
            elif "sum" in leaf:
                assert all(k in lists | counters for k in leaf["sum"][0])
            elif "supply" in leaf:
                assert leaf["supply"] in supply_items, f"{key}: unknown supply {leaf}"
            elif "chaos" in leaf:
                assert leaf["chaos"][0] in companion.TOKENS
            elif "asset" in leaf:
                assert isinstance(leaf["asset"], str)
            elif "investigator" in leaf:
                assert isinstance(leaf["investigator"], str)
            elif "difficulty" in leaf:
                assert set(leaf["difficulty"]) <= set(d.get("difficulties") or {})
            elif "investigators" in leaf or "keys" in leaf or "investigator_keys" in leaf or "time" in leaf:
                op_, n = next(leaf[k] for k in ("investigators", "keys", "investigator_keys", "time") if k in leaf)
                assert op_ in ("<", "<=", "==", ">=", ">") and isinstance(n, int)
            elif "since" in leaf or "reached" in leaf:
                letter = leaf["since"][0] if "since" in leaf else leaf["reached"]
                assert letter in ("α", "β", "γ", "ε", "ζ", "Ω", "θ", "ψ", "δ"), f"{key}: unknown time letter {letter!r}"
            elif "thief" in leaf:
                assert leaf["thief"] in d.get("bearers", [])
            elif "stolen" in leaf or "trial" in leaf or "trial_open" in leaf:
                assert trial or "stolen" in leaf
            else:
                raise AssertionError(f"{key}: unknown condition {leaf!r}")


# ── Rules ↔ the guide's passages (same matching as the frontend) ──

GUIDE_OF = {"the_dunwich_legacy": "dunwich", "night_of_the_zealot": "zealot", "brethren_of_ash": "brethren",
            "the_path_to_carcosa": "carcosa", "the_forgotten_age": "forgotten", "the_scarlet_keys": "scarlet"}


def _norm_entry(s):
    s = (s or "").lower()
    for a, b in (("’", "'"), ("‘", "'"), ("“", '"'), ("”", '"'), ("‑", "-"), ("–", "-"), ("—", "-")):
        s = s.replace(a, b)
    return " ".join(s.replace("*", "").split()).rstrip(" .:;,!")


def _matches(entry, m):
    label = _norm_entry(entry["display_label"])
    for l in m.get("label", []):
        n = _norm_entry(l)
        if label == n or label.startswith(n + " ") or label.startswith(n + " ("):
            return True
    return bool(m.get("starts")) and _norm_entry(entry["text"]).startswith(_norm_entry(m["starts"]))


@pytest.mark.pdf
@pytest.mark.parametrize("campaign_id", sorted(GUIDE_OF))
def test_rules_find_their_passages(guide, campaign_id):
    d = companion.load_definition(campaign_id)
    g = guide(GUIDE_OF[campaign_id])
    for s in d["scenarios"]:
        scen = [x for x in g.scenarios if _norm_entry(s["match"]) in _norm_entry(x["scenario"])]
        assert scen, f"no scenario matches {s['match']!r}"
        # the first match, as defScenarioFor / libraryIndexOf pick it
        entries = scen[0]["entries"]
        trial = d.get("trial") or {}
        variants = [v for sec in trial.get("sections", []) for v in sec["variants"]] if trial.get("scenario") == s["key"] else []
        for rule in s.get("play", []) + [o for o in s.get("outcomes", []) if o.get("entry")] + variants:
            hits = [e["display_label"] for e in entries if _matches(e, rule["entry"])]
            assert len(hits) == 1, f"{s['key']}: {rule['entry']} matches {hits}"


def test_scarlet_keys_ops():
    """Keys change bearer, a stolen Key returns to its bearer, time is marked
    in steps and letters are written relative to it."""
    pt = companion.new_playthrough(investigators=[{"name": "Kymani Jones"}])
    companion.apply_ops(pt, [{"op": "key", "key": "The Eye of Ravens", "bearer": "Kymani Jones"},
                             {"op": "key", "key": "The Last Blossom", "bearer": "Amaranth"},
                             {"op": "time", "delta": 3}, {"op": "time", "delta": 2},
                             {"op": "time_mark", "letter": "θ", "offset": 6},
                             {"op": "time_mark", "letter": "δ", "offset": 0}])
    assert pt["time"] == 5 and pt["time_marks"] == {"θ": 11, "δ": 5}
    companion.apply_ops(pt, [{"op": "time", "delta": 31}, {"op": "time_mark", "letter": "ψ", "offset": 6}])
    assert pt["time"] == 36 and pt["time_marks"]["ψ"] == companion.TIME_BOXES   # never past the last box
    companion.apply_ops(pt, [{"op": "key", "key": "The Eye of Ravens", "bearer": "Thorne", "steal": True}])
    assert pt["keys"]["The Eye of Ravens"] == "Thorne" and pt["stolen"] == {"The Eye of Ravens": "Kymani Jones"}
    companion.apply_ops(pt, [{"op": "keys_return"}])
    assert pt["keys"]["The Eye of Ravens"] == "Kymani Jones" and pt["stolen"] == {}
    # Setting a bearer by hand forgets that it was stolen; "" clears it
    companion.apply_ops(pt, [{"op": "key", "key": "The Last Blossom", "bearer": "Thorne", "steal": True},
                             {"op": "key", "key": "The Last Blossom", "bearer": ""}])
    assert "The Last Blossom" not in pt["keys"] and pt["stolen"] == {}
    # Undo restores Keys and letters too
    companion.apply_ops(pt, [{"op": "key", "key": "The Sable Glass", "bearer": "Thorne"},
                             {"op": "time_mark", "letter": "θ", "box": 20}], record={"title": "On Thin Ice: Resolution 1"})
    companion.undo(pt)
    assert "The Sable Glass" not in pt["keys"] and pt["time_marks"]["θ"] == 11
