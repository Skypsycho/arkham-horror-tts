"""Fast tests for extract.py helpers (no PDFs needed)."""
import pytest

from extract import (
    _auto_subgroup,
    _cut_trailing_rules_text,
    _detect_entry_label,
    _ends_sentence,
    _entry_sort_key,
    _join_label_runs,
    _looks_like_non_narrative,
    _make_labels_unique,
    _precedes_header,
)


@pytest.mark.parametrize("bold, expected", [
    ("Resolution 1:", "Resolution 1"),
    ("Resolution 2 (read Investigator Defeat first!):", "Resolution 2"),
    ("Armitage’s Fate 2.Armitage’s Fate 1:", "Armitage’s Fate 1"),
    ("Intro 3:", "Intro 3"),
    ("Codex 1: David Renfield", "Codex 1: David Renfield"),
    ("Reality’s Shadow 1:", "Reality’s Shadow 1"),
    ("Sebastien’s Information:", "Sebastien’s Information"),
    ("If Dr. Francis Morgan is not listed under “Sacrificed to Yog‑Sothoth:”", "Dr. Francis Morgan"),
    ("If Earl Sawyer is not listed under “Sacrificed to Yog‑Sothoth:”", "Earl Sawyer"),
    # a "continue to Dream 8." reference glued onto the next label
    ("Dream 8.Dream 11:", "Dream 11"),
    ("Dream 10.Dream 12:", "Dream 12"),
    ("Dr. Francis Morgan’s Notes:", "Dr. Francis Morgan’s Notes"),
    # the end of a sentence glued on: "…You may embark.Special Delivery 2:"
    ("embark.Special Delivery 2:", "Special Delivery 2"),
    ("The Bomoh 4.The Bomoh 3:", "The Bomoh 3"),
    ("Read only if an investigator has the Criminal trait:", None),
    ("No matter what:", None),
    # supply-point table rows
    ("4 investigators:", None),
    # game-mechanics instructions are not labels
    ("Setup:", None),
    ("Proceed to:", None),
    ("Smoke and Mirrors", None),
    ("Expert:", None),
    ("Note:", None),
    ("):", None),
])
def test_detect_entry_label(bold, expected):
    assert _detect_entry_label(bold) == expected


@pytest.mark.parametrize("text", [
    "For example: If you were playing as Wendy Adams, treat the Body of a Yithian card as if…",
    "Example: Agenda 1a—“Expedition into the Wild” has the following ability…",
    "(Note: Provisions and medicine can each be taken more than once…",
    "(remember to use the versions of Abbey Tower and Chapel of St. Aubert…",
    "The investigators gave custody of the relic to Alejandro.",
    "the investigators killed the Servant of Flame. If there are 6 Elite enemies…",
    "Sebastien Moreau is not listed under VIPs Interviewed or VIPs Slain.",
    "(The Path to Carcosa #59) to their deck.",
    "(Scion of Yig) and Alejandro Vela (Or, Is He?) Note: These cards are double-sided…",
    "(In future scenarios, The Eye of Ravens begins play attached to the investigator…",
    "(If The Red-Gloved Man is the bearer of any keys, attach them only to his enemy version.)",
    "(i.e., an effect that deals 3 damage to each enemy at a location does not expose…",
    "Note that the following characters may vote “yea,” but do not have enemy cards…",
])
def test_non_narrative_filtered(text):
    assert _looks_like_non_narrative(text)


@pytest.mark.parametrize("text", [
    "You awaken with a start, as though shaken by an unseen force.",
    "“Thank you for everything you’ve done,” Dr. Morgan says.",
    "Sunday, June 28th, 1925 It’s been a hell of a day.",
])
def test_narrative_kept(text):
    assert not _looks_like_non_narrative(text)


def test_cut_rules_text_keeps_preceding_narrative():
    text = ("…but I won’t be holding my breath.Night of the Zealot is a campaign "
            "for Arkham Horror: The Card Game for 1–4 players.")
    assert _cut_trailing_rules_text(text) == "…but I won’t be holding my breath."


def test_cut_rules_text_whole_block_is_rules():
    assert _cut_trailing_rules_text(
        "The Path to Carcosa is a campaign for Arkham Horror: The Card Game.") == ""


def test_cut_rules_text_check_campaign_log():
    text = "Tonight is a night for dancing! For celebration!”Check Campaign Log. If the King…"
    assert _cut_trailing_rules_text(text) == "Tonight is a night for dancing! For celebration!”"


def test_ends_sentence():
    assert _ends_sentence("…offering her little comfort.")
    assert _ends_sentence("“Are you ready?”")
    assert _ends_sentence("hoping to find answers…")
    assert not _ends_sentence("though she refuses to tell you how to find")


@pytest.mark.parametrize("block, header, expected", [
    # header in right column: left column belongs to previous scenario
    ({"x0": 54, "top": 300}, (315, 51), True),
    ({"x0": 331, "top": 300}, (315, 51), False),
    # header mid-way down the left column: above it is previous, below is new
    ({"x0": 54, "top": 109}, (99, 272), True),
    ({"x0": 54, "top": 400}, (99, 272), False),
    # right column after a left-column header reads after it
    ({"x0": 331, "top": 60}, (99, 272), False),
    # header at top-left: nothing precedes it
    ({"x0": 54, "top": 80}, (54, 51), False),
    ({"x0": 331, "top": 60}, (54, 51), False),
])
def test_precedes_header(block, header, expected):
    assert _precedes_header(block, header, 612) is expected


def test_auto_subgroup():
    assert _auto_subgroup("Resolution 2") == "Resolutions"
    assert _auto_subgroup("If no resolution was reached") == "Resolutions"
    assert _auto_subgroup("Intro 1") == "Intros"
    assert _auto_subgroup("Codex 1: David Renfield (cont.)") == "Codex Entries"
    assert _auto_subgroup("Intro") is None


def test_sort_key_intros_first():
    entries = [
        {"display_label": "Resolution 1", "page": 4},
        {"display_label": "Intro 2", "page": 3},
        {"display_label": "Intro", "page": 3},
        {"display_label": "Campaign Intro", "page": 2},
        {"display_label": "If no resolution was reached", "page": 4},
        {"display_label": "Part 1", "page": 3},
    ]
    order = [e["display_label"] for e in sorted(entries, key=_entry_sort_key)]
    assert order == ["Campaign Intro", "Intro", "Intro 2", "Part 1",
                     "If no resolution was reached", "Resolution 1"]


def _run(text, style, top, x0=54):
    return {"text": text, "style": style, "is_narrative": style == "bold_italic",
            "top": top, "bottom": top + 9, "x0": x0}


def test_join_label_runs_trait_names():
    runs = [_run("Read only if an investigator has the ", "bold", 310),
            _run("Sorcerer", "bold_italic", 310),
            _run(" or", "bold", 310),
            _run("Clairvoyant", "bold_italic", 321),
            _run(" trait:", "bold", 321),
            _run("As you study Melati’s aura…", "italic", 321)]
    out = _join_label_runs(runs)
    assert out[0]["text"] == "Read only if an investigator has the Sorcerer orClairvoyant trait:"
    assert out[0]["style"] == "bold"
    assert out[1]["text"].startswith("As you study")


def test_join_label_runs_roman_colon_and_sub_header():
    out = _join_label_runs([_run("Strange Architecture 2", "bold", 314), _run(":", "regular", 314)])
    assert [r["text"] for r in out] == ["Strange Architecture 2:"]
    out = _join_label_runs([_run(" Codex ", "sub_header", 411), _run("Φ", "bold", 412.7),
                            _run(":", "regular", 412.6), _run(" Servant of Flame", "sub_header", 411)])
    assert [r["text"] for r in out] == [" Codex Φ: Servant of Flame"]
    assert out[0]["style"] == "sub_header"


def test_join_label_runs_leaves_plain_bold_alone():
    # bold-italic inside a label that doesn't end in ":" is not joined
    runs = [_run("Resolution 2 (", "bold", 100), _run("note", "bold_italic", 100),
            _run(")", "bold", 100), _run("text", "italic", 120)]
    assert _join_label_runs(runs) == runs


def test_make_labels_unique():
    entries = [
        {"scenario": "S", "label": "The Trial 1 (if none of the above are true)", "after": "Ece Şahin votes “nay.”"},
        {"scenario": "S", "label": "The Trial 1 (if none of the above are true)", "after": "Thorne abstains."},
        {"scenario": "S", "label": "Dream 1", "after": None},
        {"scenario": "S", "label": "Dream 1", "after": None},
        {"scenario": "T", "label": "Dream 1", "after": None},
    ]
    _make_labels_unique(entries)
    assert [e["label"] for e in entries] == [
        "The Trial 1 (Ece Şahin, if none of the above are true)",
        "The Trial 1 (Thorne, if none of the above are true)",
        "Dream 1", "Dream 1 (2)", "Dream 1"]


def test_sort_key_numbered_sections():
    entries = [
        {"display_label": "Cast a Light 4", "page": 18},
        {"display_label": "Cast a Light 1", "page": 18},
        {"display_label": "Dream 10", "page": 20},
        {"display_label": "Dream 2", "page": 21},
        {"display_label": "Resolution 1", "page": 19},
    ]
    groups = {"Cast a Light": 18, "Dream": 20}
    order = [e["display_label"] for e in sorted(entries, key=lambda e: _entry_sort_key(e, groups))]
    assert order == ["Resolution 1", "Cast a Light 1", "Cast a Light 4", "Dream 2", "Dream 10"]
