"""Regression tests against the real campaign guide PDFs.

Each assertion pins a behavior verified by hand against the PDF. Counts use
upper bounds (``<=``) so improvements don't fail the suite — tighten them
when extraction gets better.
"""
import re

import pytest

pytestmark = pytest.mark.pdf

JUNK = [
    r"is a campaign for Arkham Horror",
    r"Check Campaign Log",
    r"Congratulations on completing",
    r"^For example:",
    r"^Example:",
    r"^\(Note:",
    r"^\(remember to",
    r"^The investigators \w+",
    r"Draw 1 card\.",
    r"Place 1 resource",
]


# ---------------------------------------------------------------- all guides

@pytest.mark.parametrize("key, scenarios, max_unlabeled", [
    ("zealot", 3, 0),
    ("dunwich", 12, 3),
    ("carcosa", 12, 0),
    ("forgotten", 17, 6),
    ("brethren", 5, 0),
    ("scarlet", 29, 3),
])
def test_shape(guide, key, scenarios, max_unlabeled):
    g = guide(key)
    assert len(g.scenarios) == scenarios, g.names
    unlabeled = g.unlabeled()
    assert len(unlabeled) <= max_unlabeled, [(s, e["text"][:60]) for s, e in unlabeled]


ALL = ["zealot", "dunwich", "carcosa", "forgotten", "brethren", "scarlet"]


@pytest.mark.parametrize("key", ALL)
def test_no_rules_text_in_narrative(guide, key):
    bad = []
    for scen, e in guide(key).entries():
        for pat in JUNK:
            if re.search(pat, e["text"], re.IGNORECASE):
                bad.append((scen, e["display_label"], pat, e["text"][:80]))
    assert not bad


@pytest.mark.parametrize("key", ALL)
def test_no_stray_card_groups_or_ungrouped(guide, key):
    names = guide(key).names
    assert "Ungrouped" not in names
    for n in names:
        assert re.match(r"(Scenario|Part|Interlude|Codex|Prologue|Epilogue|File #|Status Reports)", n), n


@pytest.mark.parametrize("key", ALL)
def test_labels_unique_within_scenario(guide, key):
    for s in guide(key).scenarios:
        labels = [e["label"] for e in s["entries"]]
        dupes = {l for l in labels if labels.count(l) > 1}
        # Known PDF quirks: duplicated label text in the guide itself
        dupes -= {"resolution_2", "intro_5"}
        assert not dupes, (s["scenario"], dupes)


# ---------------------------------------------------------- Night of the Zealot

def test_zealot_intros(guide):
    g = guide("zealot")
    assert g.labels("Part I:")[:2] == ["Campaign Intro", "Intro"]
    _, e = g.find("Friday, September 18, 1925.")
    assert e["display_label"] == "Campaign Intro"
    assert e["text"].endswith("I won’t be holding my breath.")
    assert g.labels("Part III")[0] == "Intro"


def test_zealot_resolutions_stay_in_their_part(guide):
    # Regression: rules text above the Part II header once dragged page 5's
    # Midnight Masks resolutions into Part I.
    g = guide("zealot")
    assert g.find("You’ve managed to obtain some useful information")[0].startswith("Part II")
    assert g.find("Twelve bells ring out")[0].startswith("Part II")


# ------------------------------------------------------------ Dunwich Legacy

def test_dunwich_survivor_labels(guide):
    labels = guide("dunwich").labels("Interlude II")
    for name in ["Dr. Francis Morgan", "Zebulon Whateley", "Earl Sawyer",
                 "Dr. Henry Armitage", "Professor Warren Rice"]:
        assert name in labels
    assert labels[0] == "Intro"


def test_dunwich_short_resolution(guide):
    # 87 characters, right after "Resolution 2 (read Investigator Defeat first!):"
    scen, e = guide("dunwich").find("Rattled, you begin walking alongside the train tracks")
    assert scen.startswith("Scenario III") and e["display_label"] == "Resolution 2"


def test_dunwich_scenario_intros(guide):
    g = guide("dunwich")
    for scen in ["I–A", "II:", "III:", "IV:", "V:", "VII:"]:
        assert g.labels(f"Scenario {scen}")[0] == "Intro", scen


# ---------------------------------------------------------- Path to Carcosa

def test_carcosa_prologue(guide):
    labels = guide("carcosa").labels("Prologue")
    assert labels[:2] == ["Campaign Intro", "Prologue"]
    assert "Lola’s Prologue" in labels


def test_carcosa_dream_2_kept(guide):
    # Shares a text box with "Check Campaign Log…"; must be truncated, not dropped
    _, e = guide("carcosa").find("Constance takes your hand")
    assert e["display_label"] == "Dream 2"
    assert e["text"].endswith("For celebration!”")


def test_carcosa_short_dreams_kept(guide):
    # Under 100 characters, but right after their own label
    g = guide("carcosa")
    _, e = g.find("Daniel’s voice calls out to you.")
    assert e["display_label"] == "Dream 13"
    # A bold "Dream 1" inside the sentence doesn't split it
    _, e = g.find("You peer in the mirror, and your reflection")
    assert e["display_label"] == "Dream 5"
    assert e["text"].endswith("this isn’t Dream 1,” you say.")


def test_carcosa_dream_labels_not_glued_to_references(guide):
    labels = guide("carcosa").labels("Phantom of Truth")
    assert {"Dream 11", "Dream 12"} <= set(labels)
    assert not any("." in l for l in labels if l.startswith("Dream"))
    assert sorted(l for l in labels if l.startswith("Dream ")) == sorted(f"Dream {n}" for n in range(1, 14))


def test_carcosa_handwriting_read(guide):
    # Daniel's notes in the margins are set in a script font
    g = guide("carcosa")
    possessed = [e for s, e in g.entries() if e["display_label"] == "Daniel Was Possessed"][0]
    assert "Carcosa is real Do not let them open the path" in possessed["text"]
    assert "Hastur is the king in tatters" in possessed["text"]
    assert possessed["text"].endswith("play out in your mind over and over again.")
    assert "*" not in possessed["text"]
    res = [e for s, e in g.entries() if s.startswith("Scenario V:") and e["display_label"] == "Resolution 1"][0]
    assert res["text"].endswith("it reads: He is already here.")


def test_carcosa_intro_flows_to_next_column(guide):
    # Phantom of Truth Intro 1 ends at the bottom of p17's left column and
    # carries on at the top of the right one
    _, e = guide("carcosa").find("Several months have passed since")
    assert e["display_label"] == "Intro 1"
    assert e["text"].endswith("black stars, twin suns, shattered moons, and twisted spires.")
    assert "You’ve found the records those investigators kept" in e["text"]


def test_carcosa_inline_title_absorbed(guide):
    _, e = guide("carcosa").find("There are no coincidences when it comes to")
    assert "The King in Yellow" in e["text"][:80]


# ---------------------------------------------------------- Forgotten Age

def test_forgotten_journal_dates(guide):
    g = guide("forgotten")
    _, e = g.find("Sunday, June 28th, 1925 It’s been a hell of a day.")
    assert e["display_label"] == "Intro"
    dated = [e["text"] for _, e in g.entries() if re.match(r"\w+day, \w+ \d+\w\w, 1925", e["text"])]
    assert len(dated) >= 10
    assert all(re.match(r"\w+day, \w+ \d+\w\w, 1925 ", t) for t in dated), "date glued to text"


def test_forgotten_boundary_beyond_frames(guide):
    # p17's text frame starts bottom-right ("After arriving…"), jumps to the
    # top-left (the real intro), and continues on p18 ("it. “It is a fool’s errand…")
    g = guide("forgotten")
    scen, intro = g.find("Rays of hot yellow sunlight")
    assert scen.startswith("Scenario IV") and intro["display_label"] == "Intro"
    assert intro["text"].endswith("offering her little comfort.")
    scen, cont = g.find("After arriving in Mexico City")
    assert scen.startswith("Scenario IV")
    assert "how to find it. “It is a fool’s errand,”" in cont["text"]
    assert not any(e["text"].startswith("it. ") for _, e in g.entries())


@pytest.mark.parametrize("text_start, scenario", [
    # previous scenario's resolutions in the left column of a header page
    ("The boundary along the horizon shimmers", "Scenario IV"),
    ("Somehow, despite the odds stacked against you", "Scenario VII"),
    ("The hazards of the jungle are too dangerous", "Scenario V–A"),
    ("There is only one way to stop all of this", "Epilogue"),  # shares p37 with Scenario IX
    ("Though you long for a proper bed", "Interlude IV"),
    # and the new scenario's own content stays put
    ("Once more, you venture south", "Interlude III"),
    ("You descend down miles of steep, cold stone", "Scenario V–B"),
])
def test_forgotten_header_position(guide, text_start, scenario):
    scen, _ = guide("forgotten").find(text_start)
    assert scen.startswith(scenario)


def test_forgotten_epilogue(guide):
    g = guide("forgotten")
    assert g.names[-2:] == ["Scenario IX: Turn Back Time", "Epilogue"]
    assert g.labels("Epilogue") == ["Epilogue"]


def test_forgotten_prologue_label(guide):
    # Not "4 investigators" from the supply table in the other column
    assert guide("forgotten").labels("Prologue") == ["Campaign Intro", "Prologue"]


def test_forgotten_eztli_defeat_variants(guide):
    labels = guide("forgotten").labels("Doom of Eztli")
    assert "Investigator Defeat (if there are four or more tally marks under “Yig’s Fury”)" in labels
    assert "Investigator Defeat (if there are three or fewer tally marks under “Yig’s Fury”)" in labels
    # "Go to Resolution 2." is a reference, not a label
    assert labels.count("Resolution 2") == 1


def test_forgotten_conditions_not_read(guide):
    g = guide("forgotten")
    for _, e in g.entries():
        assert not e["text"].startswith("If "), e["text"][:80]
        assert not re.search(r"\bIf the investigators [^.!?]*$", e["text"]), e["text"][-80:]
    _, e = g.find("The loss of the Eztli relic weighs heavily")
    assert e["text"].endswith("but for what purpose?")
    _, e = g.find("Your hand traces over the lines carved")
    assert e["text"].endswith("since you have seen natural light.")


def test_forgotten_card_subtitles_not_glued(guide):
    g = guide("forgotten")
    assert not any(e["text"].startswith(("(Repossess", "(Scion of Yig)", "the braziers"))
                   for _, e in g.entries())
    assert "Ichtaca’s Quest" in g.labels("Boundary Beyond")


# ---------------------------------------------------------- Brethren of Ash

def test_brethren_codex_continuations(guide):
    labels = guide("brethren").labels("Codex: Smoke and Mirrors")
    for codex in ["Codex 1: David Renfield", "Codex 2: Cornelia Akely",
                  "Codex 3: Naomi O’Bannion", "Codex 4: Sgt. Earl Monroe"]:
        assert codex in labels
        assert f"{codex} (cont.)" in labels


def test_brethren_codex_rules_text_trimmed(guide):
    _, e = guide("brethren").find("The junior librarian waves your questions away")
    assert e["text"].endswith("whatever she is looking for.")


def test_brethren_intros(guide):
    g = guide("brethren")
    assert g.labels("Spreading Flames")[:2] == ["Campaign Intro", "Intro"]
    assert g.labels("Scenario II:")[0] == "Intro"
    # Codex groups never get an "Intro"
    assert "Intro" not in g.labels("Codex: Queen of Ash")


def test_brethren_codex_phi(guide):
    # "Codex" and the name in Teutonic, "Φ" in Arno Bold, ":" in roman
    g = guide("brethren")
    assert "Codex Phi: Servant of Flame" in g.labels("Codex: Queen of Ash")
    assert "Codex Phi: Servant of Flame" in g.labels("Codex: Smoke and Mirrors")


def test_brethren_harbinger_variants(guide):
    # "If David Renfield is the harbinger of Elokoss" in bold italic + a bold
    # ":" labels the passage below it; David's isn't glued to the codex intro
    g = guide("brethren")
    labels = g.labels("Codex: Queen of Ash")
    for name in ["David Renfield", "Cornelia Akely", "Naomi O’Bannion", "Sgt. Earl Monroe",
                 "Abigail Foreman", "Margaret Liu"]:
        assert f"Codex Phi: Servant of Flame (if {name} is the harbinger of Elokoss)" in labels
    _, e = g.find("By defeating the Servant of Flame")
    assert "David snarls" not in e["text"]


def test_brethren_campaign_log_not_in_resolutions(guide):
    # "In your campaign log, record …" (29 chars of roman) isn't an inline title
    for _, e in guide("brethren").entries():
        assert "In your campaign log" not in e["text"], e["display_label"]


# ------------------------------------------------- side effects on other guides

def test_numbered_passages_in_order(guide):
    dreams = [l for l in guide("carcosa").labels("Phantom of Truth") if l.startswith("Dream ")]
    assert dreams == [f"Dream {n}" for n in range(1, 14)]
    ends = [l for l in guide("forgotten").labels("Expedition’s End") if l.startswith("Expedition")]
    assert ends == [f"Expedition’s End {n}" for n in range(1, 6)]


def test_design_notes_epigraph_skipped(guide):
    assert not any(e["text"].startswith("“An’ he says, says he, Mis’ Corey")
                   for _, e in guide("dunwich").entries())


# ------------------------------------------------------------ The Scarlet Keys

def test_scarlet_files_are_scenarios(guide):
    names = guide("scarlet").names
    assert names[0] == "File #5–A (Prologue): Riddles and Rain"
    assert "Interlude: The Foundation" in names
    # the letter Y is set in Teutonic inside the typewriter title
    assert "File #56–Y: Without a Trace" in names
    assert names[-3:] == ["File #59–Z (Finale): Congress of the Keys", "Epilogue", "Status Reports"]
    assert sum(n.startswith("File #") for n in names) == 26


def test_scarlet_letters_are_narrative(guide):
    # typed letters (9pt typewriter) and the signature are read aloud
    g = guide("scarlet")
    _, e = g.find("The dark stifles.")
    assert "That’s when the letter arrived. Greetings, I hope this letter finds you well." in e["text"]
    # …signed, then the intro carries on in the right column
    assert "Come alone. In truth, Li Flint The ticket in the envelope" in e["text"]
    _, e = g.find("You have only just checked into your lodge in Anchorage")
    assert "Agents, We have lost contact with several operatives" in e["text"]
    assert "“October the 4th, 1923:" in e["text"]  # the journal in the next column
    # the 8pt dossier sidebars are not part of the narrative (they are their own entries)
    assert not any("Subject Class:" in e["text"] for _, e in g.entries() if e["subgroup"] != "Dossier")


def test_scarlet_rules_pages_dropped(guide):
    g = guide("scarlet")
    assert not any(e["text"].startswith(("A decoy marks", "(i.e.,", "(In future scenarios",
                                         "Note that the following", "(If The Red-Gloved"))
                   for _, e in g.entries())
    assert g.labels("Riddles and Rain")[0] == "Campaign Intro"
    assert "Intro" not in g.labels("Riddles and Rain")


def test_scarlet_campaign_log_lists_dropped(guide):
    # italic key lists inside "(…)" of a Campaign Log check
    for _, e in guide("scarlet").entries():
        assert "you haven’t seen the last of La Chica Roja, you" not in e["text"]
        assert not e["text"].startswith(("the cell is assisting", "the cell hid the truth",
                                         "La Chica Roja is on your side, the cell"))


def test_scarlet_dogs_of_war_flow(guide):
    # p38–40: each intro runs on into the next column/page; the PDF lists the
    # right column first, so the pieces must be joined by reading position
    g = guide("scarlet")
    labels = {e["display_label"]: e["text"] for e in g.scenario("Dogs of War")["entries"]}
    assert "We have guarded this implement" in labels["Intro 2"]
    assert "I fought tooth and nail to prevent it from joining our ranks" in labels["Intro 3"]
    assert "We have guarded this implement" not in labels["Intro 5"]
    assert "claim the knight’s Key for your own" in labels["Intro 5"]
    assert "claim the Beast’s Key before the Coterie does" in labels["Intro 7"]
    assert labels["Intro 4"] == "You agree to help defend the Light of Pharos."
    assert "Intro 2 (if an investigator has the Miskatonic or Scholar trait)" in labels


def test_scarlet_side_story_labels(guide):
    g = guide("scarlet")
    assert g.labels("Strange Architecture") == [f"Strange Architecture {n}" for n in range(1, 7)]
    assert g.labels("Special Delivery") == ["Dossier"] + [f"Special Delivery {n}" for n in range(1, 5)]
    cast = [l for l in g.labels("Sanguine Shadows") if l.startswith("Cast a Light")]
    assert cast == [f"Cast a Light {n}" for n in range(1, 8)]
    bomoh = [l for l in g.labels("Shades of Suffering") if l.startswith("The Bomoh")]
    assert bomoh[:2] == ["The Bomoh 1", "The Bomoh 1 (if an investigator has the Sorcerer or Clairvoyant trait)"]
    assert {"The Bomoh 2", "The Bomoh 3", "The Bomoh 4"} <= set(bomoh)
    ruses = g.labels("Ruses and Reclamation")
    assert "Ruses and Reclamation 2 (if The Claret Knight stole the Key(s))" in ruses
    assert len([l for l in ruses if l.startswith("Ruses and Reclamation 2 (if")]) == 10
    # "Ready only if…" is the guide's own typo
    assert "Intro (if an investigator has the Wayfarer trait)" in g.labels("On Thin Ice")
    assert "Intro 2 (if an investigator has the Criminal trait)" in g.labels("Sanguine Shadows")


def test_scarlet_trial_votes(guide):
    g = guide("scarlet")
    labels = g.labels("Congress of the Keys")
    assert "The Trial 1 (if Ece trusts the cell)" in labels
    assert "The Trial 1 (no matter what)" in labels
    # the condition moves into the label
    _, e = g.find("Ece steps forward and clears her throat.")
    # "none of the above" variants are told apart by who votes
    for who in ["The Claret Knight", "Amaranth", "Thorne", "Aliki", "La Chica Roja"]:
        assert f"The Trial 1 ({who}, if none of the above are true)" in labels
    assert not any(l.startswith("Intro 2 (") for l in labels)


def test_scarlet_epilogue_and_status_reports(guide):
    g = guide("scarlet")
    assert g.labels("Epilogue") == [f"Epilogue {n}" for n in range(1, 6)]
    assert len(g.labels("Status Reports")) == 8


def test_scarlet_dossiers(guide):
    """Each file's dossier sidebar is its own entry, first in the file; the
    words under the black redaction bars become █ (the text is still in the
    PDF under the bars)."""
    g = guide("scarlet")
    dossiers = {s: e for s, e in g.entries() if e["subgroup"] == "Dossier"}
    assert len(dossiers) == 15
    for s, e in dossiers.items():
        assert e["label"] == "dossier" and e["display_label"] == "Dossier"
    dead_heat = dossiers["File #11–B: Dead Heat"]["text"]
    lines = dead_heat.split("\n")
    assert lines[:3] == ["Subject Class: Red", "Real Identity: Unknown", "Last Known Location: Marrakesh, Morocco"]
    assert "Paradimensional Capabilities: Power to █████████████ and █████. Channels" in dead_heat
    assert any(line.startswith("2. January 11, 1924: Lisbon, Portugal.") for line in lines)
    # Special Delivery's profile is blacked out entirely (it hides a note from the designer)
    special = dossiers["File #37–M: Special Delivery"]["text"]
    assert "Most people" not in special and "kudos" not in special
    assert re.search("Current Assignment: █+ Tokyo, Japan; █+ Lagos, Nigeria.", special)
    # unredacted dossiers stay clean
    assert "█" not in dossiers["File #32–J: The Coiled Serpent"]["text"]
    # files without a dossier (story files such as Ruses and Reclamation) have none
    assert "File #14–C: Ruses and Reclamation" not in dossiers
    # it comes first in its file
    for s, e in dossiers.items():
        assert g.scenarios[g.names.index(s)]["entries"][0] is e
