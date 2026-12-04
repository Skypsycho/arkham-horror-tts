"""ArkhamDB import endpoint, using saved pack responses (no network)."""
import io
import json
from pathlib import Path

import pytest

import app as appmod

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(appmod, "DATA_DIR", tmp_path)
    monkeypatch.setitem(appmod.app.config, "AUTH_DISABLED", True)

    def fake_urlopen(req, timeout=None):
        pack = req.full_url.rsplit("/", 1)[-1]
        return io.BytesIO((FIXTURES / f"arkhamdb_{pack}.json").read_bytes())

    monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)
    return appmod.app.test_client()


def write_campaign(tmp_path, cid, scenario_names):
    data = [{"scenario": n, "scenario_folder": n.lower(), "entries": []} for n in scenario_names]
    (tmp_path / f"{cid}.json").write_text(json.dumps(data), encoding="utf-8")


def read_campaign(tmp_path, cid):
    return json.loads((tmp_path / f"{cid}.json").read_text(encoding="utf-8"))


def test_heart_of_the_elders_aliases(client, tmp_path):
    write_campaign(tmp_path, "tfa", [
        "Scenario IV: The Boundary Beyond",
        "Scenario V–A: Heart of the Elders, Part 1",
        "Scenario V–B: Heart of the Elders, Part 2",
    ])
    r = client.post("/api/arkhamdb/import/tfa", json={"pack_code": "hote"}).json
    assert r["ok"]
    data = read_campaign(tmp_path, "tfa")
    assert len(data) == 3, "no stray scenario groups"
    part1 = [e["display_label"] for e in data[1]["entries"]]
    part2 = [e["display_label"] for e in data[2]["entries"]]
    assert "Agenda: The Jungle's Heart (Front)" in part1
    assert "Act: Opening the Maw (Back)" in part1
    assert "Agenda: The Lonely Caverns (Front)" in part2
    assert "Act: Descent into Dark (Back)" in part2
    assert not data[0]["entries"]


def test_black_stars_rise_alternate_decks(client, tmp_path):
    write_campaign(tmp_path, "ptc", ["Scenario VII: Black Stars Rise", "Scenario VIII: Dim Carcosa"])
    r = client.post("/api/arkhamdb/import/ptc", json={"pack_code": "bsr"}).json
    assert r["ok"]
    data = read_campaign(tmp_path, "ptc")
    assert len(data) == 2, "vortex/flood must not become their own groups"
    entries = data[0]["entries"]
    labels = [e["label"] for e in entries]
    assert len(labels) == len(set(labels))
    displays = [e["display_label"] for e in entries]
    # shared front imported once, differing backs suffixed with the deck name
    assert displays.count("Agenda: Let The Storm Rage (Front)") == 1
    assert "Agenda: Let The Storm Rage – The Vortex Above (Back)" in displays
    assert "Agenda: Let The Storm Rage – The Flood Below (Back)" in displays
    assert "Agenda: The Entity Above – The Vortex Above (Back)" in displays
    assert "Agenda: The Entity Above – The Flood Below (Back)" in displays
    assert all(e["subgroup"] in ("Agenda Deck", "Act Deck") for e in entries)


def test_reimport_skips_everything(client, tmp_path):
    write_campaign(tmp_path, "ptc", ["Scenario VII: Black Stars Rise"])
    first = client.post("/api/arkhamdb/import/ptc", json={"pack_code": "bsr"}).json
    second = client.post("/api/arkhamdb/import/ptc", json={"pack_code": "bsr"}).json
    assert first["added"] > 0
    assert second["added"] == 0
    assert second["skipped"] == first["added"] + first["skipped"]


def test_deck_entries_placed_before_resolutions(client, tmp_path):
    data = [{"scenario": "Scenario VII: Black Stars Rise", "scenario_folder": "bsr", "entries": [
        {"label": "intro", "display_label": "Intro", "text": "x" * 50, "page": 1, "subgroup": None},
        {"label": "resolution_1", "display_label": "Resolution 1", "text": "y" * 50, "page": 2,
         "subgroup": "Resolutions"},
    ]}]
    (tmp_path / "ptc.json").write_text(json.dumps(data), encoding="utf-8")
    client.post("/api/arkhamdb/import/ptc", json={"pack_code": "bsr"})
    subgroups = [e.get("subgroup") for e in read_campaign(tmp_path, "ptc")[0]["entries"]]
    assert subgroups[0] is None
    assert subgroups[-1] == "Resolutions"
    assert set(subgroups[1:-1]) == {"Agenda Deck", "Act Deck"}


def test_backs_without_italics(client, tmp_path):
    """Lost in Time and Space agendas 1–2: the back's read-aloud text is a
    quoted paragraph after a bold "…read the following:" (no <i>)."""
    write_campaign(tmp_path, "dwl", ["Scenario VIII: Lost in Time and Space"])
    client.post("/api/arkhamdb/import/dwl", json={"pack_code": "litas"})
    entries = read_campaign(tmp_path, "dwl")[0]["entries"]
    by_display = {e["display_label"]: e["text"] for e in entries}
    all_is_one = by_display["Agenda: All is One – If the investigators failed to save the students (Back)"]
    assert all_is_one.startswith("A huge canine creature")
    assert all_is_one.endswith("cries of pain.")
    past = by_display['Agenda: Past, Present and Future – If at least one name is recorded under '
                      '"Sacrificed to Yog-Sothoth" (Back)']
    labels = {e["label"] for e in entries}
    assert {"agenda_all_is_one_back", "agenda_past_present_and_future_back"} <= labels
    assert past.startswith("You hear a familiar voice")
    assert '"No… don\'t!"' in past
    assert "tests [willpower]" not in past
    # Breaking Through's back is rules only
    assert not any(d.startswith("Agenda: Breaking Through") and "(Back)" in d for d in by_display)


def test_missing_back_inserted_after_front(client, tmp_path):
    write_campaign(tmp_path, "dwl", ["Scenario VIII: Lost in Time and Space"])
    client.post("/api/arkhamdb/import/dwl", json={"pack_code": "litas"})
    data = read_campaign(tmp_path, "dwl")
    entries = data[0]["entries"]
    entries[:] = [e for e in entries if e["label"] != "agenda_all_is_one_back"]
    (tmp_path / "dwl.json").write_text(json.dumps(data), encoding="utf-8")
    r = client.post("/api/arkhamdb/import/dwl", json={"pack_code": "litas"}).json
    assert r["added"] == 1
    labels = [e["label"] for e in read_campaign(tmp_path, "dwl")[0]["entries"]]
    assert labels.index("agenda_all_is_one_back") == labels.index("agenda_all_is_one_front") + 1


def test_back_choices_become_variants(client, tmp_path):
    """The Path is Barred: one back entry per "If …:" branch, shown as
    choices on the card (display "Act: Name – <condition> (Back)")."""
    write_campaign(tmp_path, "ptc", ["Scenario VI: The Pallid Mask"])
    client.post("/api/arkhamdb/import/ptc", json={"pack_code": "tpm"})
    entries = read_campaign(tmp_path, "ptc")[0]["entries"]
    backs = [e for e in entries if e["display_label"].startswith("Act: The Path is Barred –")]
    assert [e["display_label"] for e in backs] == [
        "Act: The Path is Barred – If The Man in the Pallid Mask was defeated (Back)",
        "Act: The Path is Barred – If you spent clues to advance (Back)",
    ]
    assert backs[0]["text"].startswith("The Stranger drops to one knee")
    assert "Recognizing" not in backs[0]["text"]
    assert backs[1]["text"].startswith("Recognizing that the Stranger")
    labels = [e["label"] for e in entries]
    front = labels.index("act_the_path_is_barred_front")
    assert labels[front + 1:front + 3] == [e["label"] for e in backs]


def test_reimport_replaces_merged_back(client, tmp_path):
    """Skin Game was imported with both branches in one back entry; a
    re-import swaps it for the choices and leaves its audio file alone."""
    write_campaign(tmp_path, "dwl", ["Scenario I–B: The House Always Wins"])
    data = read_campaign(tmp_path, "dwl")
    data[0]["entries"] = [
        {"label": "act_skin_game_front", "display_label": "Act: Skin Game (Front)",
         "text": "x" * 50, "page": 0, "subgroup": "Act Deck"},
        {"label": "act_skin_game_back", "display_label": "Act: Skin Game (Back)",
         "text": "both branches", "page": 0, "subgroup": "Act Deck",
         "audio_file": "Dunwich/Skin Game.mp3"},
    ]
    (tmp_path / "dwl.json").write_text(json.dumps(data), encoding="utf-8")
    r = client.post("/api/arkhamdb/import/dwl", json={"pack_code": "dwl"}).json
    assert r["replaced"] == ["Act: Skin Game (Back)"]
    entries = read_campaign(tmp_path, "dwl")[0]["entries"]
    labels = [e["label"] for e in entries]
    assert "act_skin_game_back" not in labels
    skin = [e for e in entries if e["label"].startswith("act_skin_game_back_")]
    assert len(skin) == 2
    assert skin[1]["text"].startswith("The VIP rooms are filled")   # <em> italics
    assert labels.index(skin[0]["label"]) == labels.index("act_skin_game_front") + 1
    again = client.post("/api/arkhamdb/import/dwl", json={"pack_code": "dwl"}).json
    assert again["added"] == 0 and again["replaced"] == []


@pytest.mark.parametrize("html, expected", [
    # shared passage under "Regardless…": first time reads both, otherwise only the shared one
    ('<b>If this is the first time this act has advanced, read the following:</b>\n'
     '<blockquote><i>First time passage, long enough to count.</i></blockquote><hr>'
     '<b>Regardless of how many times this act has advanced, read the following:</b>\n'
     '<blockquote><i>Shared passage, also long enough to count.</i></blockquote>\nRules.',
     [("If this is the first time this act has advanced",
       "First time passage, long enough to count. Shared passage, also long enough to count."),
      ("Otherwise", "Shared passage, also long enough to count.")]),
    # bold condition split around an italic trait; page references dropped
    ('<b>If there are 3 or more </b><i>Cultist</i><b> cards under this act:</b>\n'
     '<blockquote><i>Branch one passage that is long enough.</i></blockquote>\n'
     '<b>(→R1)</b> <i>(page 23)</i>.<hr><b>Otherwise:</b>\n'
     '<blockquote><i>Branch two passage that is long enough.</i></blockquote>',
     [("If there are 3 or more Cultist cards under this act", "Branch one passage that is long enough."),
      ("Otherwise", "Branch two passage that is long enough.")]),
    # a single condition with nothing shared: one passage, condition kept for the button
    ('Rules.\n<b>Check Campaign Log. If the investigators failed to save the students, read the following:</b>\n'
     '"A quoted passage that is long enough to be read."\nEach investigator takes 1 horror.',
     [("If the investigators failed to save the students",
       "A quoted passage that is long enough to be read.")]),
])
def test_card_back_choices(html, expected):
    assert appmod.card_back_choices(html) == expected


def test_alternate_backs_named_by_back_title(client, tmp_path):
    """Threads of Fate: two "At the Exhibit" cards (same set) with different
    backs become two choices named after each back. A twin whose copy has no
    read-aloud back (Harlan's Curse) is not suffixed, so an old import stays."""
    write_campaign(tmp_path, "tfa", ["Scenario III: Threads of Fate"])
    data = read_campaign(tmp_path, "tfa")
    data[0]["entries"] = [
        {"label": "act_at_the_exhibit_front", "display_label": "Act: At the Exhibit (Front)",
         "text": "x" * 50, "page": 0, "subgroup": "Act Deck"},
        {"label": "act_at_the_exhibit_back", "display_label": "Act: At the Exhibit (Back)",
         "text": "one copy only", "page": 0, "subgroup": "Act Deck"},
        {"label": "act_harlans_curse_back", "display_label": "Act: Harlan's Curse (Back)",
         "text": "kept", "page": 0, "subgroup": "Act Deck"},
    ]
    (tmp_path / "tfa.json").write_text(json.dumps(data), encoding="utf-8")
    r = client.post("/api/arkhamdb/import/tfa", json={"pack_code": "tof"}).json
    assert "Act: At the Exhibit (Back)" in r["replaced"]
    entries = read_campaign(tmp_path, "tfa")[0]["entries"]
    displays = [e["display_label"] for e in entries]
    i = displays.index("Act: At the Exhibit (Front)")
    assert displays[i + 1:i + 3] == ["Act: At the Exhibit – The Relic's Location (Back)",
                                     "Act: At the Exhibit – The Brotherhood's Plot (Back)"]
    assert sorted(d for d in displays if d.startswith("Act: Harlan's Curse")) == [
        "Act: Harlan's Curse (Back)", "Act: Harlan's Curse (Front)"]


def test_reimport_adds_condition_to_old_name(client, tmp_path):
    """A single-condition back imported before keeps its label, text and
    audio; only its name gains the condition."""
    write_campaign(tmp_path, "dwl", ["Scenario VIII: Lost in Time and Space"])
    data = read_campaign(tmp_path, "dwl")
    data[0]["entries"] = [
        {"label": "agenda_all_is_one_back", "display_label": "Agenda: All is One (Back)",
         "text": "edited text", "page": 0, "subgroup": "Agenda Deck", "audio_file": "x.mp3"},
    ]
    (tmp_path / "dwl.json").write_text(json.dumps(data), encoding="utf-8")
    r = client.post("/api/arkhamdb/import/dwl", json={"pack_code": "litas"}).json
    assert r["replaced"] == []
    assert "Agenda: All is One – If the investigators failed to save the students (Back)" in r["relabeled"]
    old = next(e for e in read_campaign(tmp_path, "dwl")[0]["entries"]
               if e["label"] == "agenda_all_is_one_back")
    assert old["display_label"].endswith("failed to save the students (Back)")
    assert old["text"] == "edited text" and old["audio_file"] == "x.mp3"


def test_campaign_expansion_sub_encounter_sets(client, tmp_path):
    """The Path to Carcosa Campaign Expansion holds all eight scenarios, so
    the vortex/flood agendas are placed by the scenario card before them."""
    names = ["Prologue", "Scenario I: Curtain Call", "Scenario II: The Last King",
             "Scenario III: Echoes of the Past", "Scenario IV: The Unspeakable Oath",
             "Scenario V: A Phantom of Truth", "Scenario VI: The Pallid Mask",
             "Scenario VII: Black Stars Rise", "Scenario VIII: Dim Carcosa", "Epilogue"]
    write_campaign(tmp_path, "ptc", names)
    r = client.post("/api/arkhamdb/import/ptc", json={"pack_code": "ptcc"}).json
    assert r["ok"]
    data = read_campaign(tmp_path, "ptc")
    assert [s["scenario"] for s in data] == names, "no Vortex / Flood groups"
    bsr = [e["display_label"] for e in data[7]["entries"]]
    assert "Agenda: Let The Storm Rage – The Vortex Above (Back)" in bsr
    assert "Agenda: The Entity Above – The Flood Below (Back)" in bsr
