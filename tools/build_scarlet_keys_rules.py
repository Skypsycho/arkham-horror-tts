"""Builds campaign_rules/the_scarlet_keys.json (guide: ahc70_the_scarlet_keys_campaign_guide).
Run from the repo root; edit this script rather than the JSON, then run the tests.

The Scarlet Keys is played on a map: files are visited in any order, so there
is no "next" between them. What the rules add on top of the map view:
- each passage's Campaign Log changes (notes, Keys and their bearers, time,
  the tablet/elder thing swap of an act of trust or secrecy, unlocked spots)
- which passage to read, from the log and the time passed
- status reports as recordable outcomes (key "status", hidden)
- the finale's vote: each Coterie member's passage and vote, tallied
"""
import json
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "campaign_rules" / "the_scarlet_keys.json"

KEYS = ["The Eye of Ravens", "The Last Blossom", "The Light of Pharos", "The Sable Glass", "The Weeping Lady",
        "The Twisted Antiprism", "The Shade Reaper", "The Mirroring Blade", "The Bale Engine", "The Ruinous Chime",
        "The Wellspring of Fortune"]
BEARERS = ["The Red-Gloved Man", "Amaranth", "The Sanguine Watcher", "La Chica Roja", "Ece Şahin",
           "Desiderio Delgado Álvarez", "Thorne", "The Claret Knight", "The Beast in a Cowl of Crimson",
           "Tzu San Niang", "Aliki Zoni Uperetria", "Tuwile Masai", "Abarran Arrigorriagakoa"]

# Spots marked by a red border: "You can only travel to such a location once
# you are permitted to do so by a Campaign Log entry." Unlocking adds to the
# "unlocked" list; the map shows the others as locked.
LOCKED = {"14–C": "Kabul, Quito, San Juan, Reykjavik (status report ζ)", "27–H": "London (File 49–R)",
          "45–P": "Manokwari (File 44–O or 55–X)", "46–Q": "Kuala Lumpur (File 50–S)",
          "50–S": "Hong Kong (File 32–J or status report ψ)", "56–Y": "Bermuda Triangle (File 51–T)",
          "59–Z": "Tunguska (status report β)"}
# Where each file is on the map (the Campaign Log's world map): "Go to location"
LOCATIONS = {
    "Alexandria": "38–N", "Anchorage": "33–K", "Bermuda": "20–E", "Bermuda Triangle": "56–Y",
    "Bombay": "36–L", "Buenos Aires": "16–D", "Constantinople (Istanbul)": "21–F", "Havana": "28–I",
    "Hong Kong": "50–S", "Kabul": "14–C", "Kathmandu": "53–V", "Kuala Lumpur": "46–Q", "Lagos": "37–M",
    "London": "27–H", "Manokwari": "45–P", "Marrakesh": "11–B", "Moscow": "26–G", "Nairobi": "54–W",
    "Perth": "55–X", "Quito": "14–C", "Reykjavik": "14–C", "Rio de Janeiro": "44–O", "Rome": "51–T",
    "San Francisco": "26–G", "San Juan": "14–C", "Shanghai": "32–J", "Stockholm": "36–L", "Sydney": "49–R",
    "Tokyo": "37–M", "Tunguska": "59–Z", "Ybor City": "52–U",
}
SPOT = {"14–C": ["Kabul (14–C)", "Quito (14–C)", "San Juan (14–C)", "Reykjavik (14–C)"],
        "27–H": ["London (27–H)"], "45–P": ["Manokwari (45–P)"], "46–Q": ["Kuala Lumpur (46–Q)"],
        "50–S": ["Hong Kong (50–S)"], "56–Y": ["Bermuda Triangle (56–Y)"], "59–Z": ["Tunguska (59–Z)"]}


# ── Step helpers ──
def note(text, record="In your Campaign Log, record"):
    return {"text": f"{record} *{text}*.", "ops": [{"op": "note", "text": text}]}


def cross(text):
    return {"text": f"In your Campaign Log, cross off *{text}*.", "ops": [{"op": "note", "text": text, "state": "crossed"}]}


def entry(label=None, starts=None):
    m = {}
    if label:
        m["label"] = [label]
    if starts:
        m["starts"] = starts
    return m


def xp(bonus=0, extra="", per=None):
    step = {"text": "Each investigator earns experience equal to the Victory X value of each card in the victory display." + extra,
            "xp": {"bonus": bonus}}
    if per:
        step["xp"]["per"] = per
    return step


def earn(n, why="as they gain insight into the strange happenings around the world"):
    return {"text": f"Each investigator earns {n} experience, {why}.",
            "ops": [{"op": "inv", "all": True, "field": "xp", "delta": n}]}


def time(n, extra=" You may embark."):
    return {"text": f"Mark {n} time in your Campaign Log.{extra}", "ops": [{"op": "time", "delta": n}]}


def write_mark(letter, name, offset=6):
    if offset == 0:
        return {"text": f"Under “Time Passed,” write {letter} ({name}) underneath the current time. (This symbol has no status report and is only used as a time marker.)",
                "ops": [{"op": "time_mark", "letter": letter, "offset": 0}]}
    return {"text": f"In your Campaign Log, under “Time Passed,” find the 6th spot from the current time. Under that spot, write “{letter}.” "
                    f"(When you reach it, proceed to status report {name.lower()} {letter}.) If there is fewer than 6 time remaining, write it under the final spot instead.",
            "ops": [{"op": "time_mark", "letter": letter, "offset": offset}]}


def bearer(key, who):
    return {"text": f"{who} is the bearer of {key}. Update the Campaign Log accordingly.",
            "ops": [{"op": "key", "key": key, "bearer": who}]}


def pick_bearer(key, text=None, others=None):
    step = {"text": text or f"Choose an investigator to be the bearer of {key} and update the Campaign Log accordingly.",
            "key_pick": {"key": key}}
    if others:
        step["key_pick"]["others"] = others
    return step


def unlock(code, text):
    return {"text": text, "ops": [{"op": "list", "list": "unlocked", "value": v} for v in SPOT[code]]}


def card(name, text=None):
    return {"text": text or f"Any one investigator may choose to add the {name} story asset to their deck. It does not count toward their deck size.",
            "pick_inv": {"field": "assets", "append": name, "max": 1}}


def trust():
    """An act of trust: remove an [elder thing], add a [tablet] (4 at most)."""
    return [
        {"text": "Remove 1 [elder thing] token from the chaos bag.", "ops": [{"op": "chaos", "token": "elder_thing", "delta": -1}]},
        {"text": "Add 1 [tablet] token.", "if": {"chaos": ["tablet", "<", 4]},
         "ops": [{"op": "chaos", "token": "tablet", "delta": 1}]},
        {"text": "There are already 4 [tablet] tokens: each investigator earns 1 experience instead.", "if": {"chaos": ["tablet", ">=", 4]},
         "ops": [{"op": "inv", "all": True, "field": "xp", "delta": 1}]},
    ]


def secrecy():
    """An act of secrecy: remove a [tablet], add an [elder thing] (4 at most)."""
    return [
        {"text": "Remove 1 [tablet] token from the chaos bag.", "ops": [{"op": "chaos", "token": "tablet", "delta": -1}]},
        {"text": "Add 1 [elder thing] token.", "if": {"chaos": ["elder_thing", "<", 4]},
         "ops": [{"op": "chaos", "token": "elder_thing", "delta": 1}]},
        {"text": "There are already 4 [elder thing] tokens: each investigator earns 1 experience instead.", "if": {"chaos": ["elder_thing", ">=", 4]},
         "ops": [{"op": "inv", "all": True, "field": "xp", "delta": 1}]},
    ]


def say(text):
    return {"text": text}


def out(oid, title, ent, steps, **kw):
    o = {"id": oid, "title": title, "entry": ent, "steps": steps}
    o.update(kw)
    return o


def res(n, steps, **kw):
    return out(f"r{n}", f"Resolution {n}", entry(f"Resolution {n}"), steps, **kw)


def passage(name, n, steps, title=None, **kw):
    """A numbered story passage: "Dead and Gone 3"."""
    return out(f"p{n}", title or f"{name} {n}", entry(f"{name} {n}"), steps, **kw)


def play(ent, cond, why=None, **kw):
    r = {"entry": ent, "if": cond}
    if why:
        r["why"] = why
    r.update(kw)
    return r


SEEN = "you haven’t seen the last of "
NOT_TOLD = "the cell hid the truth from Taylor"
TOLD = "the cell told the truth to Taylor"


def timed(lo=None, hi=None):
    """Time passed between lo and hi (inclusive)."""
    c = []
    if lo is not None:
        c.append({"time": [">=", lo]})
    if hi is not None:
        c.append({"time": ["<=", hi]})
    return c[0] if len(c) == 1 else {"all": c}


# Shown in every file with a scenario: where the Keys start, and status report ε
COMMON_SETUP = [
    {"if": {"keys": [">=", 1]}, "text": "Keys begin play attached to their bearer: {keys}."},
    {"if": {"reached": "ε"}, "text": "Status report ε: gather each *Red Coterie* enemy you “haven’t seen the last of” ({seen_last}), choose one at random and shuffle it into the encounter deck."},
]


def scen(key, match, title, outcomes=(), play_=(), setup=(), scenario=False, **kw):
    s = {"key": key, "match": match, "title": title}
    if play_:
        s["play"] = list(play_)
    setup = list(setup) + (COMMON_SETUP if scenario else [])
    if setup:
        s["setup"] = setup
    s["outcomes"] = list(outcomes)
    s.update(kw)
    return s


SCENARIOS = []

# ── 5–A (Prologue): Riddles and Rain ──
RR_RES = lambda n, bearer_steps, t: res(n, [xp()] + bearer_steps + [note(SEEN + "the Red-Gloved Man"), time(t, " Proceed to Interlude: The Foundation.")], next="foundation")
SCENARIOS.append(scen(
    "riddles", "Riddles and Rain", "5–A: Riddles and Rain", scenario=True,
    play_=[
        play(entry("Intro 2"), {"investigators": ["==", 1]}, "only one investigator"),
        play(entry("Intro 3"), {"investigators": ["==", 1]}, undecided={"investigators": [">", 1]}),
        play(entry("Intro 4"), {"investigators": ["==", 1]}, undecided={"investigators": [">", 1]}),
    ],
    outcomes=[
        out("i6", "Intro 6: Flint’s offer (trust)", entry("Intro 6"),
            [say("Trust is born of naïveté.")] + trust() + [time(1, " Then, proceed to Setup.")], completes=False),
        out("i7", "Intro 7: on your own terms (secrecy)", entry("Intro 7"),
            [say("Deception breeds uncertainty.")] + secrecy() + [time(2, " Then, proceed to Setup.")], completes=False),
        RR_RES(1, [pick_bearer("The Eye of Ravens", "Choose an investigator to be the bearer of The Eye of Ravens and update the Campaign Log accordingly. From now on, a Key begins play attached to its bearer.")], 1),
        RR_RES(2, [pick_bearer("The Eye of Ravens", "Choose an investigator to be the bearer of The Eye of Ravens and update the Campaign Log accordingly. From now on, a Key begins play attached to its bearer.")], 1),
        RR_RES(3, [bearer("The Eye of Ravens", "The Red-Gloved Man")], 1),
        RR_RES(4, [bearer("The Eye of Ravens", "The Red-Gloved Man")], 2),
    ]))

# ── Interlude: The Foundation ──
SCENARIOS.append(scen(
    "foundation", "Interlude: The Foundation", "Interlude: The Foundation",
    outcomes=[
        passage("The Foundation", 2, trust() + [note(TOLD)], title="The Foundation 2: told Taylor (trust)", completes=False),
        passage("The Foundation", 3, secrecy() + [note(NOT_TOLD)], title="The Foundation 3: hid the truth (secrecy)", completes=False),
        passage("The Foundation", 4, [say("Read the rules for “Embarking and Travel” and “The Foundation Dossiers.” Then embark from London to a new location: for each path you travel, mark 1 time (Map view, Time passed +).")],
                title="The Foundation 4: embark"),
    ]))

# ── 11–B: Dead Heat ──
LB = "The Last Blossom"
SCENARIOS.append(scen(
    "dead_heat", "Dead Heat", "11–B: Dead Heat", scenario=True,
    play_=[
        play(entry("Intro 2"), {"time": ["<", 15]}, "fewer than 15 time has passed"),
        play(entry("Intro 3"), timed(15, 24), "15 to 24 time has passed"),
        play(entry("Intro 4"), {"time": [">=", 25]}, "25 or more time has passed"),
    ],
    setup=[
        {"if": timed(11, 17), "text": "11–17 time has passed: choose 1 civilian per investigator, as evenly as possible among all locations in play. Those civilians are slain."},
        {"if": timed(18, 24), "text": "18–24 time has passed: choose 2 civilians per investigator, as evenly as possible among all locations in play. Those civilians are slain."},
        {"if": timed(15, 24), "text": "15 to 24 time has passed: remove act 1 from the game; the game begins at act 2a. Place doom equal to the number of players on agenda 1. Spawn Amaranth (Lurking Corruption) at Bahia Palace Garden and attach The Last Blossom to her. Put the set-aside Save the Civilians story card into play. Shuffle the Khalid enemy into the encounter deck."},
    ],
    outcomes=[
        res(1, [xp(), bearer(LB, "Amaranth"), note("the lovers are reunited"), time(1)]),
        res(2, [xp(), bearer(LB, "Amaranth"), note(SEEN + "Amaranth"), time(1)]),
        res(3, [xp(), pick_bearer(LB), note("Amaranth has left the Coterie"), time(2)]),
        res(4, [xp(), pick_bearer(LB), note(SEEN + "Amaranth"), time(1)]),
        res(5, [note(SEEN + "Amaranth"),
                {"text": "Each investigator suffers 1 mental trauma as they survey the ruins of Marrakesh.",
                 "ops": [{"op": "inv", "all": True, "field": "mental", "delta": 1}]},
                {"text": "Each investigator earns 3 bonus experience as they help the survivors of the city rebuild.",
                 "ops": [{"op": "inv", "all": True, "field": "xp", "delta": 3}]},
                bearer(LB, "Amaranth"), time(1)]),
    ]))

# ── 14–C: Ruses and Reclamation (status report ζ: where the stolen Keys went) ──
THIEVES = ["The Red-Gloved Man", "The Claret Knight", "La Chica Roja", "The Beast in a Cowl of Crimson",
           "The Sanguine Watcher", "Thorne", "Desiderio Delgado Álvarez", "Amaranth", "Tzu San Niang", "Aliki Zoni Uperetria"]
SCENARIOS.append(scen(
    "ruses", "Ruses and Reclamation", "14–C: Ruses and Reclamation",
    play_=[play(entry(f"Ruses and Reclamation 2 (if {t} stole the Key(s))"), {"thief": t}, f"{t} holds your stolen Key(s)",
                undecided={"stolen": False}) for t in THIEVES],
    setup=[{"if": {"count": ["wrong_leads", ">=", 1]},
            "text": "Wrong leads: {counter:wrong_leads}. Gather one fewer decoy for each tally mark; with 3, skip the search and go straight to Ruses and Reclamation 2."}],
    outcomes=[
        out("p1", "Ruses and Reclamation 1: a wrong lead", entry("Ruses and Reclamation 1"),
            [{"text": "In your Campaign Log, record *wrong leads*, and next to this, record 1 tally mark (or add 1 tally mark to it).",
              "ops": [{"op": "counter", "key": "wrong_leads", "delta": 1}]}], completes=False),
        out("p2", "Ruses and Reclamation 2: Keys recovered", entry(starts="You finally narrow down your quarry"),
            [time(1, ""),
             {"text": "Update the Keys section of your Campaign Log such that the Key(s) that were stolen return to their original bearers.",
              "ops": [{"op": "keys_return"}]},
             {"text": "Each investigator earns 1 experience, plus 1 additional experience for each tally mark recorded next to *wrong leads*.",
              "ops": [{"op": "inv", "all": True, "field": "xp", "delta": 1, "delta_counter": "wrong_leads"}]},
             {"text": "Cross off “14–C” on each of the remaining locations in the Campaign Log. You may embark.",
              "ops": [{"op": "list", "list": "unlocked", "value": v, "on": False} for v in SPOT["14–C"]]}]),
    ]))

# ── 16–D: Sanguine Shadows ──
WL = "The Weeping Lady"
TARGETS = " Each investigator earns 1 bonus experience for each target that was on the scenario reference card when the scenario ended."
INSIGHT3 = " Each investigator earns 3 bonus experience, as they gain insight into the inner workings of the Red Coterie."
SCENARIOS.append(scen(
    "sanguine", "Sanguine Shadows", "16–D: Sanguine Shadows", scenario=True,
    outcomes=[
        out("i2", "Intro 2: tell Bolívar everything (trust)", entry(starts="You decide that honesty is the best policy"),
            [say("Remember that “Matias Bolívar trusts you” (for Cast a Light, this scenario).")] + trust(), completes=False),
        out("i4", "Intro 4: Bolívar tells you (secrecy)", entry("Intro 4"),
            [say("Remember that “Matias Bolívar doesn’t trust you” (for Cast a Light, this scenario).")] + secrecy(), completes=False),
        out("red", "No resolution (Seeing Red)", entry(starts="A crack of thunder heralds"),
            [xp(3, INSIGHT3), note("The Sanguine Watcher’s torment continues"), note("La Chica Roja is on your side"),
             bearer(WL, "The Sanguine Watcher"), time(2)]),
        res(1, [xp(0, TARGETS, per="Targets on the scenario reference card"), note(SEEN + "La Chica Roja"), pick_bearer(WL), time(1)]),
        res(2, [xp(3, INSIGHT3), note(SEEN + "the Sanguine Watcher"), note("La Chica Roja is on your side"), pick_bearer(WL), time(3)]),
        res(3, [xp(0, TARGETS, per="Targets on the scenario reference card"), note(SEEN + "La Chica Roja"), bearer(WL, "La Chica Roja"), time(1)]),
    ]))

# ── 20–E: The Great Work (Bermuda) ──
BALE = "The Bale Engine"
GW_RIVALS = ["Ece does not trust the cell", SEEN + "La Chica Roja", SEEN + "Desi", SEEN + "the Claret Knight",
             SEEN + "Thorne", SEEN + "Aliki Zoni Uperetria"]
MASAI_JOINS = lambda: [note("Tuwile Masai is on your side"), earn(1, "as they gain insight into the inner workings of the Red Coterie"),
                       pick_bearer(BALE, "Choose an investigator to be the bearer of The Bale Engine and update the Campaign Log accordingly (Globetrotting encounter set)."),
                       time(1)]
SCENARIOS.append(scen(
    "great_work", "The Great Work", "20–E: The Great Work",
    play_=[
        play(entry("The Great Work 2"), "Tuwile Masai fled to Bermuda", "Tuwile Masai fled to Bermuda"),
        play(entry("The Great Work 5"), {"not": "Tuwile Masai fled to Bermuda"}, "Tuwile Masai didn’t flee to Bermuda"),
        play(entry("The Great Work 3"), {"all": ["Tuwile Masai fled to Bermuda", {"compare": [{"notes": GW_RIVALS}, ">=", 2]}]},
             "at least two of the listed entries are recorded"),
        play(entry("The Great Work 4"), {"all": ["Tuwile Masai fled to Bermuda", {"compare": [{"notes": GW_RIVALS}, "<", 2]}]},
             "fewer than two of the listed entries are recorded"),
    ],
    outcomes=[
        passage("The Great Work", 3, [earn(3, "as they gain insight into the inner workings of the Red Coterie"), say("You may embark.")]),
        passage("The Great Work", 4, MASAI_JOINS()),
        passage("The Great Work", 5, [say("Each investigator may begin the next scenario with 1 additional card in their opening hand."),
                                      say("You may return to Bermuda again during this campaign, but only after playing another scenario. You may embark.")],
                completes=False),
    ]))

# ── 21–F: Dealings in the Dark ──
TA = "The Twisted Antiprism"
ECE = ["the cell is working with Ece", "the cell is deceiving Ece", "the cell refused Ece’s offer"]
SCENARIOS.append(scen(
    "dealings", "Dealings in the Dark", "21–F: Dealings in the Dark", scenario=True,
    play_=[
        play(entry("Intro 1 (if at least 1 key is bound to an investigator)"), {"investigator_keys": [">=", 1]}, "an investigator bears a Key"),
        play(entry("Resolution 2"), ECE[2], ECE[2]),
        play(entry("Resolution 3"), {"any": ECE[:2]}, "the cell is working with or deceiving Ece"),
        play(entry("Resolution 4"), ECE[0], ECE[0]),
        play(entry("Resolution 5"), ECE[1], ECE[1]),
    ],
    setup=[
        {"if": {"any": ECE[:2]}, "text": "Put the Ece Şahin story asset into play under any investigator’s control."},
        {"if": ECE[2], "text": "*The cell refused Ece’s offer*: remove the Ece Şahin story asset from the game."},
    ],
    outcomes=[
        out("i2", "Intro 2: “We will place it in your care” (trust)", entry("Intro 2"), [note(ECE[0])] + trust(), completes=False),
        out("i3", "Intro 3: you are lying (secrecy)", entry("Intro 3"), [note(ECE[1])] + secrecy(), completes=False),
        out("i4", "Intro 4: into our custody", entry("Intro 4"), [note(ECE[2])], completes=False),
        out("r0", "No resolution, act 1 or 2", entry("If no resolution was reached because each investigator was defeated, and it is act 1 or 2"),
            [xp(), bearer(TA, "The Red-Gloved Man"), time(1)]),
        res(2, [xp(), pick_bearer(TA), time(2)]),
        res(4, [xp(), note("Ece trusts the cell"), bearer(TA, "Ece Şahin"), time(3)]),
        res(5, [xp(), note("Ece does not trust the cell"), pick_bearer(TA), time(3)]),
        res(6, [xp(), bearer(TA, "The Red-Gloved Man"), time(2)]),
    ]))

# ── 26–G: Quid Pro Quo (San Francisco / Moscow) ──
def qpq(n, intel_on, intel_next):
    return passage("Quid Pro Quo", n, [
        {"text": "The investigators must decide (choose one):", "choose": [
            {"label": "“We’d like to get around faster.” (the lead investigator adds Expedited Ticket)", "ops": []},
            {"label": "“We’d like some supplies.” Each investigator earns 1 experience.", "ops": [{"op": "inv", "all": True, "field": "xp", "delta": 1}]},
            {"label": f"“We’d like some intel on ‘Subject #{intel_on}.’” (read Quid Pro Quo {intel_next})", "ops": []}]},
        {"text": "If you asked to get around faster: the lead investigator adds one copy of Expedited Ticket to their deck.",
         "pick_inv": {"field": "assets", "append": "Expedited Ticket", "max": 1}},
    ])


SCENARIOS.append(scen(
    "quid", "Quid Pro Quo", "26–G: Quid Pro Quo",
    play_=[play(entry("Quid Pro Quo 3"), {"not": {"done": "dead_heat"}}, "intel on 11–B: only if you haven’t visited Marrakesh",
                undecided={"not": {"done": "dead_heat"}}),
           play(entry("Quid Pro Quo 4"), {"not": {"done": "dancing"}}, "intel on 28–I: only if you haven’t visited Havana",
                undecided={"not": {"done": "dancing"}})],
    outcomes=[
        qpq(1, "11–B", 3), qpq(2, "28–I", 4),
        passage("Quid Pro Quo", 3, [note("the cell knows Amaranth’s real name"), say("You may embark.")]),
        passage("Quid Pro Quo", 4, [note("the cell knows Desi’s past"), say("You may embark.")]),
    ]))

# ── 27–H: Dead and Gone (London, unlocked by 49–R) ──
QUINN = "Agent Quinn does not trust the cell"
WHISTLE = "the cell possesses a mysterious whistle"
SCENARIOS.append(scen(
    "dead_gone", "Dead and Gone", "27–H: Dead and Gone",
    play_=[
        play(entry("Dead and Gone 2"), QUINN, QUINN),
        play(entry("Dead and Gone 5"), {"not": QUINN}, "Agent Quinn trusts the cell"),
        play(entry("Dead and Gone 6"), {"all": [WHISTLE, {"time": ["<=", 30]}]}, "the cell has the whistle and 30 or fewer time has passed"),
        play(entry("Dead and Gone 7"), {"not": {"all": [WHISTLE, {"time": ["<=", 30]}]}}, "no whistle, or more than 30 time has passed"),
    ],
    outcomes=[
        passage("Dead and Gone", 3, [cross(QUINN)] + trust(), title="Dead and Gone 3: tell Quinn the truth (trust)", completes=False),
        passage("Dead and Gone", 4, [note("the Foundation remains in the dark")] + secrecy() + [say("You may embark.")],
                title="Dead and Gone 4: keep your secrets (secrecy)"),
        passage("Dead and Gone", 6, [note("the cell is off-mission"), earn(1), time(1)]),
        passage("Dead and Gone", 7, [earn(2), time(1)]),
    ]))

# ── 28–I: Dancing Mad (Havana) ──
MB = "The Mirroring Blade"
SCENARIOS.append(scen(
    "dancing", "Dancing Mad", "28–I: Dancing Mad", scenario=True,
    play_=[play(entry("Intro 2"), {"time": ["<", 20]}, "fewer than 20 time has passed"),
           play(entry("Intro 3"), {"time": [">=", 20]}, "20 or more time has passed")],
    outcomes=[
        out("i2", "Intro 2: a deal with Desi", entry("Intro 2"), [note("the cell made a deal with Desi")], completes=False),
        out("i4", "Intro 4: ambushed", entry("Intro 4"), [note("the cell has been ambushed!")], completes=False),
        out("r0", "No resolution", entry("If no resolution was reached"),
            [xp(), note("the cell didn’t discover the truth in Havana"), note(SEEN + "Desiderio Delgado Álvarez"),
             bearer(MB, "Desiderio Delgado Álvarez"), time(1)]),
        res(1, [xp(), note("Desi is in your debt"), note("you know the passphrase"), write_mark("θ", "Theta"),
                say("Remember not to look at the other side of Desiderio Delgado Álvarez when you clean up (store him in a safe place)."),
                time(2)]),
        res(2, [xp(), note("the cell didn’t discover the truth in Havana"), note(SEEN + "Desi"), bearer(MB, "Desiderio Delgado Álvarez"), time(1)]),
    ]))

# ── 32–J: The Coiled Serpent (Shanghai) ──
SCENARIOS.append(scen(
    "serpent", "The Coiled Serpent", "32–J: The Coiled Serpent",
    play_=[play(entry("The Coiled Serpent 2"), TOLD, TOLD), play(entry("The Coiled Serpent 3"), NOT_TOLD, NOT_TOLD)],
    outcomes=[
        passage("The Coiled Serpent", 2, [note("Flint is working solo"), write_mark("ψ", "Psi"), say("You may embark.")]),
        passage("The Coiled Serpent", 4, [note("Flint is working solo"), write_mark("ψ", "Psi"), say("You may embark.")]),
        passage("The Coiled Serpent", 5, [note("the cell aided in Flint’s investigation"),
                                          earn(1, "as they gain insight into the inner workings of the Red Coterie"),
                                          unlock("50–S", "In the Southeast Asia section of the Campaign Log, find Hong Kong. In its spot, write “50–S.” You are now allowed to travel to Hong Kong whenever you embark."),
                                          time(3)]),
        passage("The Coiled Serpent", 6, [note("Flint abandoned his search"), card("Inspector Flint"), say("You may embark.")]),
    ]))

# ── 33–K: On Thin Ice (Anchorage) ──
SG = "The Sable Glass"
SCENARIOS.append(scen(
    "thin_ice", "On Thin Ice", "33–K: On Thin Ice", scenario=True,
    outcomes=[
        passage("Raw Deal", 3, [note("the cell made a deal with Thorne")] + trust() +
                [say("Put the Thorne story asset into play under the lead investigator’s control and attach The Sable Glass to Thorne, Stable side faceup. Remove all Crimson Conspiracy cards from the game.")],
                title="Raw Deal 3: work with Thorne (trust)", completes=False),
        passage("Raw Deal", 4, secrecy() + [say("Put The Sable Glass key into play under the lead investigator’s control. Spawn the Thorne enemy at the Mountain Stream location.")],
                title="Raw Deal 4: “We won, fair and square” (secrecy)", completes=False),
        passage("Raw Deal", 5, secrecy() + [say("Spawn the Thorne enemy at the Mountain Stream location. Attach The Sable Glass key to Thorne, Unstable side faceup.")],
                title="Raw Deal 5: keep the Key from the Coterie (secrecy)", completes=False),
        out("r0", "No resolution", entry("If no resolution was reached"),
            [xp(), note("The Void Chimera escaped"),
             pick_bearer(SG, "If *the cell made a deal with Thorne* or no investigator controls The Sable Glass, Thorne is its bearer. Otherwise the investigator who controls it is its bearer.", others=["Thorne"]),
             {"text": "If an investigator controls The Sable Glass, record *you haven’t seen the last of Thorne*.",
              "ask": "Does an investigator control The Sable Glass (and no deal was made with Thorne)?",
              "ops": [{"op": "note", "text": SEEN + "Thorne"}]},
             time(1)]),
        res(1, [xp(), bearer(SG, "Thorne"), time(3)]),
        res(2, [xp(), note(SEEN + "Thorne"), pick_bearer(SG, "The investigator who controls The Sable Glass is its bearer."), time(3)]),
        res(3, [xp(), note("Thorne disappeared"),
                pick_bearer(SG, "If an investigator controls The Sable Glass, that investigator is its bearer. If no investigator controls it, Thorne is its bearer.", others=["Thorne"]),
                time(3)]),
        res(4, [say("This scenario never happened. Do not mark any time, do not record any experience gained or trauma suffered, and do not update the Keys section."),
                note("there is nothing of note in Anchorage"),
                say("You cannot stop at Anchorage again for the remainder of the campaign. You may embark, departing from Anchorage.")]),
    ]))

# ── 36–L: Strange Architecture (Bombay / Stockholm) ──
ARCH = "the cell appreciated the architecture"
def arch_seen(n):
    return passage("Strange Architecture", n, [cross(ARCH), earn(2), time(1)])
def arch_first(n):
    return passage("Strange Architecture", n, [note(ARCH), say("You may embark.")])
SCENARIOS.append(scen(
    "architecture", "Strange Architecture", "36–L: Strange Architecture",
    play_=[play(entry(f"Strange Architecture {n}"), ARCH if n in (2, 5) else {"not": ARCH},
                "you have seen the building before" if n in (2, 5) else "first time you see the building")
           for n in (2, 3, 5, 6)],
    outcomes=[arch_seen(2), arch_first(3), arch_seen(5), arch_first(6)]))

# ── 37–M: Special Delivery (Tokyo / Lagos) ──
INTEL = "the cell is delivering intel"
UPGRADE = {"text": "Choose any number token in the chaos bag. Replace it with a number token of a value 1 higher.", "choose": [
    {"label": f"{a} → {b}", "ops": [{"op": "chaos", "token": a, "delta": -1}, {"op": "chaos", "token": b, "delta": 1}]}
    for a, b in (("0", "+1"), ("-1", "0"), ("-2", "-1"), ("-3", "-2"), ("-4", "-3"), ("-5", "-4"), ("-6", "-5"), ("-8", "-7"))]}
def deliver_start(n):
    return passage("Special Delivery", n, [
        note(INTEL),
        {"text": "Each investigator must add one copy of Foundation Intel to their deck (Globetrotting encounter set). It does not count toward their deck size.",
         "ops": [{"op": "inv", "all": True, "field": "assets", "append": "Foundation Intel"}]},
        time(1)])
def deliver_end(n):
    return passage("Special Delivery", n, [
        cross(INTEL),
        {"text": "Each investigator removes one copy of Foundation Intel from their deck.",
         "ops": [{"op": "inv", "all": True, "field": "assets", "remove": "Foundation Intel"}]},
        UPGRADE, say("You may embark.")])
SCENARIOS.append(scen(
    "delivery", "Special Delivery", "37–M: Special Delivery",
    play_=[play(entry("Special Delivery 1"), {"not": INTEL}, "in Tokyo, not delivering intel yet"),
           play(entry("Special Delivery 3"), {"not": INTEL}, "in Lagos, not delivering intel yet"),
           play(entry("Special Delivery 2"), INTEL, "in Tokyo, delivering intel"),
           play(entry("Special Delivery 4"), INTEL, "in Lagos, delivering intel")],
    outcomes=[deliver_start(1), deliver_end(2), deliver_start(3), deliver_end(4)]))

# ── 38–N: Dogs of War (Alexandria) ──
LP = "The Light of Pharos"
DEAL_KNIGHT = "the cell made a deal with the Claret Knight"
SIRRY = "the cell is assisting Agent Sirry"
BEAST = "the Beast in a Cowl of Crimson"
SCENARIOS.append(scen(
    "dogs", "Dogs of War", "38–N: Dogs of War", scenario=True,
    play_=[play(entry(starts="Upon entering, you are greeted by your host—an elderly man of English or perhaps French descent, wearing a elegant brown coat over an outfit of outdated red formal wear. “Ah, here they are.”"),
                {"time": ["<", 20]}, "fewer than 20 time has passed"),
           play(entry("Intro 3"), {"time": [">=", 20]}, "20 or more time has passed")],
    outcomes=[
        out("i4", "Intro 4: defend the Light (trust)", entry("Intro 4"), [note(DEAL_KNIGHT)] + trust() + [say("Proceed to Setup (v. I).")], completes=False),
        out("i5", "Intro 5: refuse (secrecy)", entry("Intro 5"), secrecy() + [note(SIRRY), say("Proceed to Setup (v. II).")], completes=False),
        out("i6", "Intro 6: recover the Light (trust)", entry("Intro 6"), [note(DEAL_KNIGHT)] + trust() + [say("Proceed to Setup (v. III).")], completes=False),
        out("i7", "Intro 7: refuse (secrecy)", entry("Intro 7"), secrecy() + [note(SIRRY), say("Proceed to Setup (v. III).")], completes=False),
        res(2, [xp(), note(SEEN + "the Claret Knight"), pick_bearer(LP), time(2)]),
        res(3, [xp(), {"text": "Each investigator who was not defeated suffers 1 mental trauma.", "pick_inv": {"field": "mental", "delta": 1}},
                note("the cell failed to fend off the Beast"), note(SEEN + BEAST), bearer(LP, "The Beast in a Cowl of Crimson"), time(1)]),
        res(4, [xp(), note(SEEN + "the Claret Knight"), bearer(LP, "The Claret Knight"), time(1)]),
        res(6, [xp(), note(SEEN + BEAST), pick_bearer(LP), time(2)]),
        res(7, [xp(), note("the dogs are at war"), time(1)]),
        res(8, [xp(), note("the cell aided the knight"), note(SEEN + BEAST), bearer(LP, "The Claret Knight"), time(3)]),
    ]))

# ── 44–O: Theory of Annihilation (Rio) and 55–X: Paranatural Selection (Perth) ──
MET = "the cell met Dr. Irawan"
VANISHED = "Dr. Irawan vanished from existence"
def irawan(key, name, match, code):
    return scen(
        key, match, f"{code}: {name}",
        play_=[play(entry(f"{name} 2"), {"all": [MET, {"time": ["<", 25]}]}, "the cell met Dr. Irawan and less than 25 time has passed"),
               play(entry(f"{name} 3"), {"all": [MET, {"time": [">=", 25]}]}, "the cell met Dr. Irawan and 25 or more time has passed"),
               play(entry(f"{name} 4"), {"not": MET}, "the cell hasn’t met Dr. Irawan yet")],
        outcomes=[
            passage(name, 2, [note("Dr. Irawan traveled to New Guinea"), earn(1), write_mark("δ", "delta", offset=0),
                              unlock("45–P", "In the Southeast Asia section of the Campaign Log, find Manokwari. In its spot, write “45–P.” You are now able to travel to Manokwari whenever you embark."),
                              say("You may embark.")]),
            passage(name, 3, [note(VANISHED), say("You may embark.")]),
            passage(name, 4, [note(MET), earn(1), say("You may embark.")]),
        ])
SCENARIOS.append(irawan("theory", "Theory of Annihilation", "Theory of Annihilation", "44–O"))

# ── 45–P: Metamorphosis (Manokwari) ──
SCENARIOS.append(scen(
    "metamorphosis", "Metamorphosis", "45–P: Metamorphosis",
    play_=[play(entry("Metamorphosis 2"), {"since": ["δ", "<=", 10]}, "10 or fewer time has passed since δ"),
           play(entry("Metamorphosis 3"), {"since": ["δ", ">=", 11]}, "11 or more time has passed since δ")],
    outcomes=[
        passage("Metamorphosis", 2, [note("Dr. Irawan joined the cell"), card("Dr. Dewi Irawan"),
                                     pick_bearer("The Ruinous Chime", "Choose an investigator to be the bearer of The Ruinous Chime and update the Campaign Log accordingly (Globetrotting encounter set)."),
                                     time(1)]),
        passage("Metamorphosis", 3, [note(VANISHED), earn(2), time(1)]),
    ]))

# ── 46–Q: Shades of Suffering (Kuala Lumpur, unlocked by 50–S) ──
SR = "The Shade Reaper"
FLINT_KL = "Flint traveled to Kuala Lumpur"
FLINT_MISSING = "Agent Flint is missing"
FLINT_BACK = "Flint rejoined the cell"
SCENARIOS.append(scen(
    "shades", "Shades of Suffering", "46–Q: Shades of Suffering", scenario=True,
    play_=[play(entry("Intro 1"), FLINT_KL, FLINT_KL), play(entry("Intro 2"), FLINT_MISSING, FLINT_MISSING),
           play(entry("The Bomoh 2"), FLINT_BACK, FLINT_BACK), play(entry("The Bomoh 3"), FLINT_MISSING, FLINT_MISSING)],
    setup=[
        {"if": FLINT_BACK, "text": "*Flint rejoined the cell*: each investigator begins play at Selangor Club. An investigator with Inspector Flint in their deck may put him into play (he takes no ally slot this scenario)."},
        {"if": FLINT_MISSING, "text": "*Agent Flint is missing*: each investigator begins play at Kuala Lumpur Station (West Wing)."},
        {"if": timed(12, 18), "text": "12–18 time has passed: place three resources on The Shade Reaper, as charges."},
        {"if": timed(19, 26), "text": "19–26 time has passed: place six resources on The Shade Reaper, as charges."},
        {"if": {"time": [">=", 27]}, "text": "27 or more time has passed: place nine resources on The Shade Reaper, as charges. Place 1 doom on the agenda."},
    ],
    outcomes=[
        out("i1", "Intro 1: Flint rejoins", entry("Intro 1"), [note(FLINT_BACK), card("Inspector Flint")], completes=False),
        out("b3", "The Bomoh 3", entry("The Bomoh 3"),
            [{"text": "In your Campaign Log, cross off *Agent Flint is missing*. In its place, record *Agent Flint is dead*.",
              "ops": [{"op": "note", "text": FLINT_MISSING, "state": "crossed"}, {"op": "note", "text": "Agent Flint is dead"}]},
             say("Place two charges on The Shade Reaper.")], completes=False),
        out("r0", "No resolution", entry("If no resolution was reached"),
            [xp(), note(SEEN + "Tzu San Niang"), bearer(SR, "Tzu San Niang"), time(1)]),
        res(1, [xp(1, " Each investigator earns 1 bonus experience, as they mastered the Shade Reaper."),
                {"text": "Each investigator suffers 1 physical trauma as the Shade Reaper draws essence from your soul.",
                 "ops": [{"op": "inv", "all": True, "field": "physical", "delta": 1}]},
                note("Tzu San Niang is under your sway"), pick_bearer(SR), time(1)]),
        res(2, [xp(), note(SEEN + "Tzu San Niang"), pick_bearer(SR), time(1)]),
        res(3, [xp(), note("Tzu San Niang has you under her sway"), bearer(SR, "Tzu San Niang"), time(1)]),
    ]))

# ── 49–R: Ringing Hollow (Sydney) ──
LONDON = "In the North Atlantic section of the Campaign Log, find London. In its spot, write “27–H.” You are now allowed to travel back to London whenever you embark."
SCENARIOS.append(scen(
    "ringing", "Ringing Hollow", "49–R: Ringing Hollow",
    play_=[play(entry("Ringing Hollow 1"), {"time": ["<", 20]}, "less than 20 time has passed"),
           play(entry("Ringing Hollow 4"), {"time": [">=", 20]}, "20 or more time has passed"),
           play(entry("Ringing Hollow 2"), {"all": [TOLD, {"time": ["<", 20]}]}, TOLD),
           play(entry("Ringing Hollow 3"), {"all": [NOT_TOLD, {"time": ["<", 20]}]}, NOT_TOLD)],
    outcomes=[
        passage("Ringing Hollow", 2, [unlock("27–H", LONDON), say("You may embark.")]),
        passage("Ringing Hollow", 3, [note(QUINN), unlock("27–H", LONDON), say("You may embark.")]),
        passage("Ringing Hollow", 4, [note("Agent Quinn vanished from existence"), say("You may embark.")]),
    ]))

# ── 50–S: Blood, Sweat, and Tea (Hong Kong) ──
KL = "In the Southeast Asia section of the Campaign Log, find Kuala Lumpur. In its spot, write “46–Q.” You are now allowed to travel to Kuala Lumpur whenever you embark."
SOLO = "Flint is working solo"
SCENARIOS.append(scen(
    "tea", "Blood, Sweat, and Tea", "50–S: Blood, Sweat, and Tea",
    play_=[play(entry("Blood, Sweat, and Tea 1"), "the cell aided in Flint’s investigation", "the cell aided in Flint’s investigation"),
           play(entry("Blood, Sweat, and Tea 2"), {"all": [SOLO, {"since": ["ψ", "<=", 10]}]}, "Flint is working solo, 10 or fewer time since ψ"),
           play(entry("Blood, Sweat, and Tea 3"), {"all": [SOLO, {"since": ["ψ", ">=", 11]}]}, "Flint is working solo, 11 or more time since ψ")],
    outcomes=[
        passage("Blood, Sweat, and Tea", 1, [note(FLINT_KL), unlock("46–Q", KL), say("You may embark.")]),
        passage("Blood, Sweat, and Tea", 2, [note(FLINT_KL), unlock("46–Q", KL), say("You may embark.")]),
        passage("Blood, Sweat, and Tea", 3, [note(FLINT_MISSING), unlock("46–Q", KL), say("You may embark.")]),
    ]))

# ── 51–T: Romulus and Remus (Rome) ──
OFF = "the cell is off-mission"
SCENARIOS.append(scen(
    "romulus", "Romulus and Remus", "51–T: Romulus and Remus",
    play_=[play(entry("Romulus and Remus 1"), OFF, OFF), play(entry("Romulus and Remus 2"), {"not": OFF}, "the cell isn’t off-mission")],
    outcomes=[
        passage("Romulus and Remus", 1, [unlock("56–Y", "In the Americas section of the Campaign Log, inside the Bermuda Triangle (between Ybor City, San Juan and Bermuda), write “56–Y.” You may now travel inside the Bermuda Triangle from Ybor City, San Juan or Bermuda, at the cost of 1 time."),
                                         say("You may embark.")]),
        passage("Romulus and Remus", 2, [say("Each investigator may begin the next scenario they play with 1 additional resource in their resource pool."),
                                         say("You may return to Rome again during this campaign, but only after playing another scenario. You may embark.")],
                completes=False),
    ]))

# ── 52–U: The Safehouse (Ybor City) ──
PASS = "you know the passphrase"
SCENARIOS.append(scen(
    "safehouse", "The Safehouse", "52–U: The Safehouse",
    play_=[play(entry("The Safehouse 2"), {"all": [PASS, {"reached": "θ"}]}, "you know the passphrase and the time is at or after θ"),
           play(entry("The Safehouse 3"), {"not": {"all": [PASS, {"reached": "θ"}]}}, "no passphrase yet, or θ not reached")],
    outcomes=[
        passage("The Safehouse", 2, [pick_bearer(MB, "Choose an investigator to be the bearer of The Mirroring Blade and update the Campaign Log accordingly (Globetrotting encounter set)."),
                                     earn(2, "as they gain insight into the inner workings of the Red Coterie"), time(1)]),
        passage("The Safehouse", 3, [say("You may return to this location again later. For now, you may embark.")], completes=False),
    ]))

# ── 53–V: Whistle on the Wind (Kathmandu) ──
SCENARIOS.append(scen(
    "whistle", "Whistle on the Wind", "53–V: Whistle on the Wind",
    outcomes=[
        passage("Whistle on the Wind", 2, [note(WHISTLE),
                                           {"text": "Each investigator suffers 1 mental or 1 physical trauma as the shrill sound follows them everywhere they go. Tick those who take mental trauma:",
                                            "pick_inv": {"field": "mental", "delta": 1}},
                                           {"text": "…and those who take physical trauma:", "pick_inv": {"field": "physical", "delta": 1}}]
                + trust() + [say("You may embark.")], title="Whistle on the Wind 2: accept (trust)"),
        passage("Whistle on the Wind", 3, [note("the cell refused Aliki’s offer"),
                                           earn(1, "as they gain insight into the inner workings of the Red Coterie")]
                + secrecy() + [say("You may embark.")], title="Whistle on the Wind 3: refuse (secrecy)"),
    ]))

# ── 54–W: Infernal Machinery (Nairobi) ──
ALLIES = ["La Chica Roja is on your side", "the cell aided the knight", "Aliki is on your side", "Desi is in your debt",
          "the cell made a deal with Thorne", "Ece trusts the cell"]
SCENARIOS.append(scen(
    "infernal", "Infernal Machinery", "54–W: Infernal Machinery",
    play_=[play(entry("Infernal Machinery 2"), {"compare": [{"notes": ALLIES}, ">=", 3]}, "at least three of the listed allies are recorded"),
           play(entry("Infernal Machinery 3"), {"compare": [{"notes": ALLIES}, "<", 3]}, "fewer than three of the listed allies are recorded")],
    outcomes=[
        passage("Infernal Machinery", 2, MASAI_JOINS()),
        passage("Infernal Machinery", 3, [note("Tuwile Masai fled to Bermuda"), say("You may embark.")]),
    ]))

SCENARIOS.append(irawan("paranatural", "Paranatural Selection", "Paranatural Selection", "55–X"))

# ── 56–Y: Without a Trace (Bermuda Triangle) ──
NATURE = "the cell knows the true nature of the Coterie"
EMBARK_TRI = " You may embark (from Bermuda, Ybor City, or San Juan)."
SCENARIOS.append(scen(
    "trace", "Without a Trace", "56–Y: Without a Trace", scenario=True,
    outcomes=[
        out("i2", "Intro 2: blow the whistle", entry("Intro 2"), [note("the cell blew the whistle")], completes=False),
        out("i3", "Intro 3: throw the whistle away", entry("Intro 3"),
            [note("Agent Quinn has your back"), card("Agent Ari Quinn"), note("the cell threw away the whistle")], completes=False),
        out("r0", "No resolution (defeated)", entry("If no resolution was reached because each investigator was defeated"),
            [note("the cell was hollowed"), say("The investigators lose the campaign.")]),
        res(1, [xp(1, " Each investigator earns 1 bonus experience, as they gain insight into the strange happenings around the world."),
                note(NATURE), note("Aliki is on your side"), time(3, EMBARK_TRI)]),
        res(2, [xp(1, " Each investigator earns 1 bonus experience, as they gain insight into the strange happenings around the world."),
                note(NATURE), note(SEEN + "Aliki Zoni Uperetria"), time(2, EMBARK_TRI)]),
        res(3, [xp(), note("Aliki is on your side"), time(2, EMBARK_TRI)]),
        res(4, [xp(), note(SEEN + "Aliki Zoni Uperetria"), time(1, EMBARK_TRI)]),
    ]))

# ── 59–Z (Finale): Congress of the Keys ──
def tv(label, cond, votes, **kw):
    v = {"entry": entry(label), "if": cond, "votes": votes}
    v.update(kw)
    return v


T1 = "The Trial 1"
KN, BST = "The Claret Knight", "The Beast in a Cowl of Crimson"
TRIAL = {
    "scenario": "congress",
    "skip_to_6": NATURE,
    "overthrow": ["La Chica Roja", "Ece Şahin", "Desiderio Delgado Álvarez"],
    "join": ["Thorne", "Tuwile Masai", "The Claret Knight"],
    "results": {"2": "The Trial 2 (you are deemed a liability)", "3": "The Trial 3 (if you try to overthrow the Coterie)",
                "4": "The Trial 4 (if you try to join the Coterie)", "5": "The Trial 5 (you are deemed an asset)",
                "6": "The Trial 6 (the cell knows the true nature of the Coterie)", "7": "The Trial 7 (3 or more eerily silent)"},
    "sections": [
        {"name": "The Claret Knight", "variants": [
            tv(f"{T1} (if the cell aided the knight)", "the cell aided the knight", {KN: "nay", BST: "abstain"}),
            tv(f"{T1} (if the cell failed to fend off the Beast)", "the cell failed to fend off the Beast", {KN: "abstain", BST: "yea"}),
            tv(f"{T1} (if you haven’t seen the last of the Claret Knight)", SEEN + "the Claret Knight", {KN: "yea", BST: "yea"}),
            tv(f"{T1} (if the dogs are at war)", "the dogs are at war", {KN: "abstain", BST: "abstain"}),
            tv(f"{T1} (The Claret Knight, if none of the above are true)", None, {KN: "nay", BST: "yea"})]},
        {"name": "Ece Şahin", "variants": [
            tv(f"{T1} (if Ece trusts the cell)", "Ece trusts the cell", {"Ece Şahin": "nay"}),
            tv(f"{T1} (if Ece does not trust the cell)", "Ece does not trust the cell", {"Ece Şahin": "abstain"}),
            tv(f"{T1} (Ece Şahin, if neither of the above are true)", None, {"Ece Şahin": "nay"})]},
        {"name": "Amaranth", "variants": [
            tv(f"{T1} (if you haven’t seen the last of Amaranth)", SEEN + "Amaranth", {"Amaranth": "yea"}),
            tv(f"{T1} (if the lovers are reunited)", "the lovers are reunited", {"Amaranth": "yea", "Razin Farhi": "yea"}),
            tv(f"{T1} (if Amaranth has left the Coterie)", "Amaranth has left the Coterie", {"Amaranth": "abstain"}),
            tv(f"{T1} (Amaranth, if none of the above are true)", None, {"Amaranth": "yea"})]},
        {"name": "Thorne", "variants": [
            tv(f"{T1} (if you haven’t seen the last of Thorne)", SEEN + "Thorne", {"Thorne": "yea"}),
            tv(f"{T1} (if the cell made a deal with Thorne)", "the cell made a deal with Thorne", {"Thorne": "nay"}),
            tv(f"{T1} (if Thorne disappeared)", "Thorne disappeared", {"Thorne": "silent"}),
            tv(f"{T1} (Thorne, if none of the above are true)", None, {"Thorne": "abstain"})]},
        {"name": "Aliki Zoni Uperetria", "variants": [
            tv(f"{T1} (if Aliki is on your side)", "Aliki is on your side", {"Aliki Zoni Uperetria": "nay"}),
            tv(f"{T1} (if you haven’t seen the last of Aliki)", SEEN + "Aliki Zoni Uperetria", {"Aliki Zoni Uperetria": "silent"}),
            tv(f"{T1} (Aliki, if none of the above are true)", None, {"Aliki Zoni Uperetria": "yea"})]},
        {"name": "Desiderio Delgado Álvarez", "variants": [
            tv(f"{T1} (if the other side of Desiderio Delgado Álvarez is his story asset version)",
               {"all": ["Desi is in your debt", {"not": {"any": [SEEN + "Desiderio Delgado Álvarez", SEEN + "Desi"]}}]},
               {"Desiderio Delgado Álvarez": "nay"},
               ask="Desi is in your debt: look at the other side of the Desiderio Delgado Álvarez card you stored. Is it his story asset version?"),
            {"entry": entry(starts="Your eyes snap over to Desi, hoping he will speak on your behalf"),
             "if": {"any": [SEEN + "Desiderio Delgado Álvarez", SEEN + "Desi", "Desi is in your debt"]},
             "votes": {"Desiderio Delgado Álvarez": "silent"}},
            tv(f"{T1} (Desiderio Delgado Álvarez, if none of the above are true)", None, {"Desiderio Delgado Álvarez": "yea"})]},
        {"name": "Abarran Arrigorriagakoa", "variants": [
            tv(f"{T1} (if the cell meddled in Abarran’s affairs)", "the cell meddled in Abarran’s affairs", {"Abarran Arrigorriagakoa": "yea"}),
            tv(f"{T1} (Abarran Arrigorriagakoa, if the above is not true)", None, {"Abarran Arrigorriagakoa": "abstain"})]},
        {"name": "The Red-Gloved Man", "variants": [
            tv(f"{T1} (no matter what)", None, {"The Red-Gloved Man": "silent"})]},
        {"name": "La Chica Roja", "variants": [
            tv(f"{T1} (if you haven’t seen the last of La Chica Roja)", SEEN + "La Chica Roja", {"La Chica Roja": "abstain", "The Sanguine Watcher": "yea"}),
            tv(f"{T1} (if you haven’t seen the last of the Sanguine Watcher)", SEEN + "the Sanguine Watcher", {"La Chica Roja": "nay", "The Sanguine Watcher": "yea"}),
            tv(f"{T1} (if the Sanguine Watcher’s torment continues)", "the Sanguine Watcher’s torment continues", {"La Chica Roja": "nay", "The Sanguine Watcher": "abstain"}),
            tv(f"{T1} (La Chica Roja, if none of the above are true)", None, {"La Chica Roja": "abstain", "The Sanguine Watcher": "abstain"})]},
        {"name": "Tzu San Niang", "variants": [
            tv(f"{T1} (if you haven’t seen the last of Tzu San Niang)", SEEN + "Tzu San Niang", {"Tzu San Niang": "yea"}),
            tv(f"{T1} (if Tzu San Niang has you under her sway)", "Tzu San Niang has you under her sway", {"Tzu San Niang": "yea"},
               why="the lead investigator votes “yea” in her stead"),
            {"entry": entry(starts="Tzu San Niang is under your sway: There is an awkward pause"),
             "if": "Tzu San Niang is under your sway", "votes": {"Tzu San Niang": "abstain"}},
            tv(f"{T1} (Tzu San Niang, if neither of the above are true)", None, {"Tzu San Niang": "yea"})]},
        {"name": "Tuwile Masai", "variants": [
            tv(f"{T1} (if Tuwile Masai is on your side)", "Tuwile Masai is on your side", {"Tuwile Masai": "nay"}),
            tv(f"{T1} (Tuwile Masai, if the above is not true)", None, {"Tuwile Masai": "yea"})]},
    ],
}
# A variant without a condition applies when none above it does; "members"
# keeps the guide's order (the server sends objects with sorted keys)
for sec in TRIAL["sections"]:
    sec["members"] = list(dict.fromkeys(m for v in sec["variants"] for m in v["votes"]))
    for v in sec["variants"]:
        if v["if"] is None:
            v["if"] = {"all": []}

NONE_OF = lambda sec: {"not": {"any": [v["if"] for v in next(s for s in TRIAL["sections"] if s["name"] == sec)["variants"][:-1]]}}
SCENARIOS.append(scen(
    "congress", "Congress of the Keys", "59–Z: Congress of the Keys",
    setup=[COMMON_SETUP[0]],
    play_=[play(entry("Intro 1"), {"reached": "Ω"}, "time ran out (status report Ω)"),
           play(entry("Intro 2"), {"not": {"reached": "Ω"}}, "you traveled to Tunguska of your own accord")]
    + [play(entry(f"The Trial {n}"), {"trial": str(n)}, TRIAL["results"][str(n)], undecided={"trial_open": True})
       for n in (2, 3, 4, 5, 6, 7)],
    outcomes=[
        out("keys", "The Trial 1: Keys", entry(starts="The Coterie casts votes to determine your fate"), [
            {"text": "None of the above (The Claret Knight): flip a coin. Heads: the bearer of The Light of Pharos is “The Claret Knight”; tails: “The Beast in a Cowl of Crimson.”",
             "if": NONE_OF("The Claret Knight"), "choose": [
                 {"label": "Heads: The Claret Knight", "ops": [{"op": "key", "key": LP, "bearer": KN}]},
                 {"label": "Tails: The Beast in a Cowl of Crimson", "ops": [{"op": "key", "key": LP, "bearer": BST}]}]},
            dict(bearer(LB, "Amaranth"), **{"if": NONE_OF("Amaranth"), "text": "None of the above (Amaranth): Amaranth is the bearer of The Last Blossom."}),
            dict(bearer(SG, "Thorne"), **{"if": NONE_OF("Thorne"), "text": "None of the above (Thorne): Thorne is the bearer of The Sable Glass."}),
            dict(bearer(MB, "Desiderio Delgado Álvarez"), **{"if": NONE_OF("Desiderio Delgado Álvarez"), "text": "None of the above (Desi): Desiderio Delgado Álvarez is the bearer of The Mirroring Blade."}),
            dict(bearer(WL, "The Sanguine Watcher"), **{"if": NONE_OF("La Chica Roja"), "text": "None of the above (La Chica Roja): The Sanguine Watcher is the bearer of The Weeping Lady."}),
            dict(bearer(SR, "Tzu San Niang"), **{"if": NONE_OF("Tzu San Niang"), "text": "Neither of the above (Tzu San Niang): Tzu San Niang is the bearer of The Shade Reaper."}),
        ], completes=False),
        out("t2", "The Trial 2: escape", entry("The Trial 2"), [note("the cell escaped the Red Coterie"), say("Proceed to Setup (v. I).")], completes=False),
        out("t3", "The Trial 3: overthrow", entry("The Trial 3"), [note("the cell overthrew the Red Coterie"), say("Skip to The Trial 8.")], completes=False),
        out("t4", "The Trial 4: join", entry("The Trial 4"), [
            say("Each investigator chooses an article of clothing depicted in their investigator art. Your keys are now bound through this mundane implement. Its color becomes scarlet-red from now until the end of time."),
            note("the cell joined the Red Coterie"), say("Skip to The Trial 8.")], completes=False),
        out("t5", "The Trial 5: spared", entry("The Trial 5"), [note("the Red Coterie spared the cell"), say("Skip to The Trial 8.")], completes=False),
        out("t6", "The Trial 6: spared", entry("The Trial 6"), [note("the Red Coterie spared the cell"), say("Proceed to Setup (v. III).")], completes=False),
        out("t7", "The Trial 7: destroyed from within", entry("The Trial 7"), [note("the Red Coterie was destroyed from within"), say("Proceed to Setup (v. III).")], completes=False),
        out("defeat", "Investigator Defeat", entry("Investigator Defeat"), [
            {"text": "Each investigator who was defeated is driven insane and is never seen or heard from again. All memory of their existence is purged from reality.",
             "pick_inv": {"field": "status", "value": "insane"}},
            say("If another resolution was reached, the remaining investigators proceed to that resolution. If no resolution was reached: go to Resolution 2.")],
            completes=False),
        res(1, [say("Lay out the world map. Each investigator tosses a coin or chaos token onto it: that is where they ended up."),
                note("the Outsiders were stopped"),
                {"text": "Each investigator suffers 2 physical trauma and 2 mental trauma, as they may never truly recover from their paradimensional ordeal.",
                 "ops": [{"op": "inv", "all": True, "field": "physical", "delta": 2}, {"op": "inv", "all": True, "field": "mental", "delta": 2}]},
                xp(5, " Each investigator earns 5 bonus experience, having saved their dimension from a terrible fate."),
                say("The investigators win the campaign! Proceed to the Epilogue.")], next="epilogue"),
        res(2, [note("the cell was hollowed"), say("The investigators lose the campaign.")]),
    ]))

# ── Epilogue ──
TRUST_NOTES = [SIRRY, TOLD, "Agent Quinn has your back", {"crossed": INTEL}]
DECEPTION_NOTES = [NOT_TOLD, OFF, "the cell aided the knight", "Ece trusts the cell", "the cell made a deal with Thorne",
                   "Aliki is on your side", "Desi is in your debt", "Tuwile Masai is on your side"]
JOINED = "the cell joined the Red Coterie"
SCENARIOS.append(scen(
    "epilogue", "Epilogue", "Epilogue",
    play_=[play(entry("Epilogue 2"), JOINED, JOINED), play(entry("Epilogue 3"), {"not": JOINED}, "the cell didn’t join the Red Coterie"),
           play(entry("Epilogue 4"), {"all": [{"not": JOINED}, {"compare": [{"notes": TRUST_NOTES}, ">=", {"notes": DECEPTION_NOTES}]}]},
                "Foundation Trust is at least Cell Deception"),
           play(entry("Epilogue 5"), {"all": [{"not": JOINED}, {"compare": [{"notes": TRUST_NOTES}, "<", {"notes": DECEPTION_NOTES}]}]},
                "Cell Deception is greater than Foundation Trust")],
    outcomes=[
        passage("Epilogue", 2, [note("the Red Coterie and The Foundation agreed to work together"), say("File closed.")]),
        passage("Epilogue", 4, [note("the cell was given a permanent position"), say("File closed.")]),
        passage("Epilogue", 5, [note("the cell was dismantled"), say("File closed.")]),
    ]))

# ── Status reports (filling a lettered box under Time Passed) ──
def report(oid, name, letter, steps, **kw):
    return out(oid, f"Status Report {name} ({letter})", entry(f"Status Report {name}"), steps, completes=False, **kw)
CULTIST = {"text": "Add 1 [cultist] token to the chaos bag.", "ops": [{"op": "chaos", "token": "cultist", "delta": 1}]}
SCENARIOS.append(scen(
    "status", "Status Reports", "Status Reports", hidden=True,
    outcomes=[
        report("alpha", "Alpha", "α", [CULTIST]),
        report("beta", "Beta", "β", [CULTIST, unlock("59–Z", "In the Central Asia section of the Campaign Log, find Tunguska. In its spot, write “59–Z.” You may now travel there whenever you embark (this will end the campaign).")]),
        report("epsilon", "Epsilon", "ε", [say("For the remainder of the campaign, whenever you set up a scenario: gather each Red Coterie enemy you “haven’t seen the last of,” choose one at random and shuffle it into the encounter deck (not during the finale). The setup reminders show it.")]),
        report("zeta", "Zeta", "ζ", [
            {"text": "Choose 1 Key borne by an investigator at random (2 instead if the investigators control 5 or more Keys in total): it has been stolen. Then choose at random one of the Red Coterie enemies you “haven’t seen the last of”: that is the thief.",
             "key_steal": {"thieves": [{"name": t, "seen": [SEEN + t, SEEN + t.replace("The ", "the ")] + ([SEEN + "Desi"] if t.startswith("Desiderio") else [])} for t in THIEVES]}},
            unlock("14–C", "In the Central Asia, Americas, and North Atlantic sections of the Campaign Log, find Kabul, Quito, San Juan, and Reykjavik. In each of these spots, write “14–C.” You may now travel to these locations whenever you embark.")]),
        report("gamma", "Gamma", "γ", [CULTIST,
                                       {"text": "Each investigator must add 1 copy of the Paradimensional Understanding weakness to their deck. It does not count toward their deck size.",
                                        "ops": [{"op": "inv", "all": True, "field": "assets", "append": "Paradimensional Understanding (weakness)"}]}]),
        report("theta", "Theta", "θ", [say("Desi’s people in Ybor City know about the new passphrase: you may drop by The Safehouse (52–U).")]),
        report("psi", "Psi", "ψ", [unlock("50–S", "In the Southeast Asia section of the Campaign Log, find Hong Kong. In its spot, write “50–S.” You may now travel there whenever you embark.")]),
        report("omega", "Omega", "Ω", [CULTIST, say("You are out of time. Immediately travel directly to Tunguska and proceed to the finale: Congress of the Keys.")], next="congress"),
    ]))

# Map files are listed in the Log by file number; the prologue and its interlude first
ORDER = ["riddles", "foundation"]
SCENARIOS.sort(key=lambda s: (ORDER.index(s["key"]) if s["key"] in ORDER else 2,
                              int(s["title"].split("–")[0]) if s["title"][0].isdigit() else 99))

DEF = {
    "name": "The Scarlet Keys",
    "difficulties": {
        "Easy": {"+1": 2, "0": 3, "-1": 3, "-2": 2, "skull": 2, "tablet": 1, "elder_thing": 1, "autofail": 1, "elder_sign": 1},
        "Standard": {"+1": 1, "0": 2, "-1": 3, "-2": 2, "-3": 1, "-4": 1, "skull": 2, "tablet": 1, "elder_thing": 1, "autofail": 1, "elder_sign": 1},
        "Hard": {"0": 3, "-1": 2, "-2": 2, "-3": 2, "-4": 1, "-5": 1, "skull": 2, "tablet": 1, "elder_thing": 1, "autofail": 1, "elder_sign": 1},
        "Expert": {"0": 1, "-1": 2, "-2": 2, "-3": 2, "-4": 2, "-5": 1, "-6": 1, "-8": 1, "skull": 2, "tablet": 1, "elder_thing": 1, "autofail": 1, "elder_sign": 1},
    },
    "keys": KEYS,
    "bearers": BEARERS,
    "locked": LOCKED,
    "locations": LOCATIONS,
    "lists": [{"key": "unlocked", "name": "Unlocked destinations", "options": [v for vs in SPOT.values() for v in vs]}],
    "counters": [{"key": "wrong_leads", "name": "Wrong leads"}],
    # Recorded by side stories outside this guide (Fortune and Folly)
    "extra_notes": ["the cell meddled in Abarran’s affairs"],
    "trial": TRIAL,
    "scenarios": SCENARIOS,
}

if __name__ == "__main__":
    OUT.write_text(json.dumps(DEF, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"wrote {OUT} ({len(SCENARIOS)} scenarios)")
