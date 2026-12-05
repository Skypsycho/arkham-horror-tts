"""Builds campaign_rules/the_path_to_carcosa.json (guide: ahc68_campaign_guide_v4). Run from the repo root;
edit this script rather than the JSON, then run the tests."""
import json
from pathlib import Path

VIPS = ["Constance Dumaine", "Jordan Perry", "Ishimaru Haruko", "Sebastien Moreau", "Ashleigh Clarke"]
TOK = {"cultist": "[cultist]", "tablet": "[tablet]", "elder_thing": "[elder thing]"}


def note(text, extra=""):
    return {"text": f"In your Campaign Log, record that *{text}*.{extra}", "ops": [{"op": "note", "text": text}]}


def record_note(text, extra=""):
    return {"text": f"Record in your Campaign Log that *{text}*.{extra}", "ops": [{"op": "note", "text": text}]}


def mark(kind, n=1):
    return {"op": "counter", "key": kind, "delta": n}


def tokens(adds):
    """Remove all cultist, tablet and elder thing tokens, then add {token: n}."""
    names = " and ".join(f"{n} {TOK[t]} token{'s' if n > 1 else ''}" for t, n in adds.items())
    ops = [{"op": "chaos", "token": t, "value": 0} for t in ("cultist", "tablet", "elder_thing")]
    ops += [{"op": "chaos", "token": t, "delta": n} for t, n in adds.items()]
    return {"text": f"Remove all [cultist], [tablet], and [elder thing] tokens from the chaos bag. Then, add {names} to the chaos bag.", "ops": ops}


def xp(bonus=0, extra=""):
    t = "Each investigator earns experience equal to the Victory X value of each card in the victory display."
    return {"text": t + extra, "xp": {"bonus": bonus}}


def slain(name, subtitle, pronoun="his"):
    return {"text": f"If {name} *({subtitle})* is in the victory display, record {pronoun} name in your Campaign Log, under “VIPs Slain.”",
            "ask": f"Is {name} in the victory display?",
            "if": {"not": {"listed": ["slain", name]}},
            "ops": [{"op": "list", "list": "slain", "value": name}]}


STRANGER = {"text": "Under “Chasing the Stranger,” place one tally mark for each time The Man in the Pallid Mask was defeated during this game.",
            "counter_add": "stranger"}
STRANGER_ON_TO_YOU = {"text": "In your Campaign Log, record that *the Stranger is on to you*. Add The Man in the Pallid Mask weakness to the lead investigator’s deck (does not count towards deck size). Any time its bearer leaves the campaign, choose a new investigator to become the bearer.",
                      "ops": [{"op": "note", "text": "the Stranger is on to you"}]}
PALLID_BEARER = {"text": "Choose the lead investigator: they become the bearer of The Man in the Pallid Mask weakness.",
                 "pick_inv": {"field": "assets", "append": "The Man in the Pallid Mask (weakness)", "max": 1}}
ACT_CLUES = {"text": "For every 2 clues that were on the act deck when the game ended, choose an investigator to earn 1 additional experience (divided as evenly among the investigators as possible). Tick each investigator who earns 1:",
             "pick_inv": {"field": "xp", "delta": 1}}


def interviewed_pick():
    return {"text": "In your Campaign Log, under “VIPs Interviewed,” record the name of each character you “interviewed.”", "pick": "interviewed"}


def slain_pick():
    return {"text": "In your Campaign Log, under “VIPs Slain,” record the name of each unique *Possessed* enemy in the victory display.", "pick": "slain"}


def info(name, label, starts):
    return {"entry": {"label": [label], "starts": starts}, "if": {"listed": ["interviewed", name]},
            "why": f"{name} is listed under VIPs Interviewed"}


def entry(label, starts=None):
    m = {"label": [label]}
    if starts:
        m["starts"] = starts
    return m


def res(n, steps, nxt=None, **kw):
    o = {"id": f"r{n}", "title": f"Resolution {n}", "entry": entry(f"Resolution {n}"), "steps": steps}
    if nxt:
        o["next"] = nxt
    o.update(kw)
    return o


NO_RES = {"label": ["If no resolution was reached"]}
CLAIMED = "the King claimed its victims"
INTRUDED = "you intruded on a secret meeting"
SLAYED = "you slayed the monsters at the dinner party"
DOUBT_GE = {"compare": ["doubt", ">=", "conviction"]}
CONV_GT = {"compare": ["conviction", ">", "doubt"]}
WON = {"resolution": ["dim", ["Resolution 1", "Resolution 2", "Resolution 3"]]}


def by_diff(values, why):
    return {"id": "difficulty-token",
            "text": f"Based on your difficulty level, add the following chaos token to the chaos bag for the remainder of the campaign: Easy {values['Easy']}, Standard {values['Standard']}, Hard {values['Hard']}, Expert {values['Expert']}.",
            "text_by_difficulty": {d: f"{d} difficulty: add a {v} chaos token to the chaos bag for the remainder of the campaign." for d, v in values.items()},
            "by_difficulty": {d: [{"op": "chaos", "token": v.replace("–", "-"), "delta": 1}] for d, v in values.items()}}


def bag(nums):
    b = {}
    for n in nums:
        b[n] = b.get(n, 0) + 1
    b.update({"skull": 3, "autofail": 1, "elder_sign": 1})
    return b


rules = {
    "name": "The Path to Carcosa",
    "difficulties": {
        "Easy": bag(["+1", "+1", "0", "0", "0", "-1", "-1", "-1", "-2", "-2"]),
        "Standard": bag(["+1", "0", "0", "-1", "-1", "-1", "-2", "-2", "-3", "-4"]),
        "Hard": bag(["0", "0", "0", "-1", "-1", "-2", "-2", "-3", "-3", "-4", "-5"]),
        "Expert": bag(["0", "-1", "-1", "-2", "-2", "-3", "-3", "-4", "-4", "-5", "-6", "-8"]),
    },
    "lists": [
        {"key": "interviewed", "name": "VIPs Interviewed", "options": VIPS},
        {"key": "slain", "name": "VIPs Slain", "options": VIPS},
    ],
    "counters": [
        {"key": "stranger", "name": "Chasing the Stranger"},
        {"key": "doubt", "name": "Doubt"},
        {"key": "conviction", "name": "Conviction"},
    ],
    "scenarios": [
        {"key": "prologue", "match": "Prologue", "title": "Prologue",
         "play": [{"entry": entry("Lola’s Prologue", "Act I came and went without a hitch"), "if": {"investigator": "Lola Hayes"},
                   "why": "Lola Hayes is one of your investigators (only she reads it, out loud)"}],
         "outcomes": [{"id": "done", "title": "Prologue read",
                       "steps": [{"text": "Proceed to Scenario I: Curtain Call."}], "next": "curtain"}]},

        {"key": "curtain", "match": "Curtain Call", "title": "I: Curtain Call",
         "setup": [{"if": {"investigator": "Lola Hayes"}, "text": "Lola Hayes begins play at Backstage instead of the Theatre."}],
         "outcomes": [
             {"id": "r0", "title": "No resolution", "entry": NO_RES, "steps": [
                 STRANGER_ON_TO_YOU, PALLID_BEARER,
                 {"text": "In your Campaign Log, under “Chasing the Stranger,” place one tally mark for each time The Man in the Pallid Mask was defeated during this scenario.", "counter_add": "stranger"},
                 xp()], "next": "last_king"},
             res(1, [
                 {"text": "Did you really think the police would help you?"},
                 {"text": "In your Campaign Log, record that *you tried to warn the police*. Mark one *Conviction* in your Campaign Log.",
                  "ops": [{"op": "note", "text": "you tried to warn the police"}, mark("conviction")]},
                 {"text": "If you “stole from the box office,” record in your Campaign Log that *the police are suspicious of you*.",
                  "ask": "Did you steal from the box office?", "ops": [{"op": "note", "text": "the police are suspicious of you"}]},
                 STRANGER_ON_TO_YOU, PALLID_BEARER,
                 {"text": "In your Campaign Log, under “Chasing the Stranger,” place two tally marks.", "ops": [mark("stranger", 2)]},
                 xp()], "last_king"),
             res(2, [
                 {"text": "Do you think it was wise not to warn anyone?"},
                 {"text": "In your Campaign Log, record that *you chose not to go to the police*. Mark one *Doubt* in your Campaign Log.",
                  "ops": [{"op": "note", "text": "you chose not to go to the police"}, mark("doubt")]},
                 STRANGER_ON_TO_YOU, PALLID_BEARER,
                 {"text": "In your Campaign Log, under “Chasing the Stranger,” place two tally marks.", "ops": [mark("stranger", 2)]},
                 xp()], "last_king"),
         ]},

        {"key": "last_king", "match": "The Last King", "title": "II: The Last King",
         "outcomes": [
             res(1, [
                 {"text": "Also read if no resolution was reached and at least one investigator resigned. (If each investigator was defeated, read Resolution 2.)"},
                 interviewed_pick(), slain_pick(), xp(), ACT_CLUES, STRANGER,
                 {"text": "Proceed to Interlude I: Reality’s Shadow."}], "shadow"),
             res(2, [interviewed_pick(), slain_pick(), xp(), ACT_CLUES,
                     tokens({"cultist": 1, "tablet": 1, "elder_thing": 1}), STRANGER,
                     {"text": "Skip Interlude I: Reality’s Shadow, and proceed directly to Scenario III: Echoes of the Past."}], "echoes"),
             res(3, [{"text": "In your Campaign Log, under “VIPs Interviewed,” record the name of each character you “interviewed.” Then, cross off each of those names, since you forgot everything that happened that night. (Nothing to record.)"},
                     slain_pick(), xp(), ACT_CLUES,
                     tokens({"cultist": 1, "tablet": 1, "elder_thing": 1}), STRANGER,
                     {"text": "Skip Interlude I: Reality’s Shadow, and proceed directly to Scenario III: Echoes of the Past."}], "echoes"),
         ]},

        {"key": "shadow", "match": "Reality’s Shadow", "title": "Interlude I: Reality’s Shadow",
         "outcomes": [
             {"id": "rs1", "title": "Reality’s Shadow 1", "entry": entry("Reality’s Shadow 1", "The change in the atmosphere has you curious"), "steps": [
                 {"text": "Why would you go back inside?"},
                 {"text": "In your Campaign Log, record that *you intruded on a secret meeting*. Mark one *Doubt* in your Campaign Log.",
                  "ops": [{"op": "note", "text": INTRUDED}, mark("doubt")]},
                 tokens({"elder_thing": 2})], "next": "echoes"},
             {"id": "rs2", "title": "Reality’s Shadow 2", "entry": entry("Reality’s Shadow 2", "You can’t trust your senses"), "steps": [
                 {"text": "That door isn’t going to stop them."},
                 note("you fled the dinner party"),
                 tokens({"tablet": 2})], "next": "echoes"},
             {"id": "rs3", "title": "Reality’s Shadow 3", "entry": entry("Reality’s Shadow 3", "You dare not risk stepping back"), "steps": [
                 {"text": "You did what had to be done… Right?"},
                 {"text": "In your Campaign Log, record that *you slayed the monsters at the dinner party*. Mark one *Conviction* in your Campaign Log.",
                  "ops": [{"op": "note", "text": SLAYED}, mark("conviction")]},
                 {"text": "In your Campaign Log, under “VIPs Slain,” record the names of all five “VIPs,” if not already recorded there: Constance Dumaine, Jordan Perry, Ishimaru Haruko, Sebastien Moreau, and Ashleigh Clarke.",
                  "ops": [{"op": "list", "list": "slain", "value": v} for v in VIPS]},
                 tokens({"cultist": 2})], "next": "echoes"},
         ]},

        {"key": "echoes", "match": "Echoes of the Past", "title": "III: Echoes of the Past", "decided_after": "last_king",
         "play": [info("Sebastien Moreau", "Sebastien’s Information", "You recall what Sebastien told you")],
         "setup": [{"if": "you fled the dinner party", "text": "*You fled the dinner party*: you arrive at the Historical Society with time to spare; each investigator can take 1 additional action during their first turn of this game."},
                   {"if": {"listed": ["interviewed", "Sebastien Moreau"]}, "text": "Sebastien’s Information: after you put Entry Hall into play during setup, place 1 clue per investigator on it."}],
         "outcomes": [
             res(1, [
                 {"text": "In your Campaign Log, record that *you took the onyx clasp*. Mark one *Conviction* in your Campaign Log. For the remainder of the campaign, one investigator must include the Clasp of Black Onyx weakness in their deck (does not count toward deck size).",
                  "ops": [{"op": "note", "text": "you took the onyx clasp"}, mark("conviction")]},
                 {"text": "Choose the investigator who takes the Clasp of Black Onyx:", "pick_inv": {"field": "assets", "append": "Clasp of Black Onyx (weakness)", "max": 1}},
                 xp(), slain("Sebastien Moreau", "Savage Hysteria"), tokens({"cultist": 2}), STRANGER], "oath"),
             res(2, [
                 {"text": "In your Campaign Log, record that *you left the onyx clasp behind*. Mark one *Doubt* in your Campaign Log.",
                  "ops": [{"op": "note", "text": "you left the onyx clasp behind"}, mark("doubt")]},
                 xp(), slain("Sebastien Moreau", "Savage Hysteria"), tokens({"elder_thing": 2}), STRANGER], "oath"),
             res(3, [
                 note("you destroyed the oathspeaker", " Any one investigator may choose to add The Tattered Cloak to their deck. This card does not count toward that investigator’s deck size."),
                 {"text": "Who takes The Tattered Cloak?", "pick_inv": {"field": "assets", "append": "The Tattered Cloak", "max": 1}},
                 xp(), slain("Sebastien Moreau", "Savage Hysteria"), tokens({"tablet": 2}), STRANGER], "oath"),
             res(4, [
                 {"text": "Also read if no resolution was reached (each investigator resigned or was defeated)."},
                 note("the followers of the sign have found the way forward"),
                 xp(1, " Each investigator earns 1 bonus experience as they gain insight into the machinations of The King in Yellow."),
                 slain("Sebastien Moreau", "Savage Hysteria"), tokens({"cultist": 1, "tablet": 1, "elder_thing": 1}), STRANGER], "oath"),
         ]},

        {"key": "oath", "match": "The Unspeakable Oath", "title": "IV: The Unspeakable Oath", "decided_after": "echoes",
         "play": [
             {"entry": entry("Intro 1", "The words echo in your thoughts"), "if": "the followers of the sign have found the way forward", "why": "the followers of the sign have found the way forward"},
             {"entry": entry("Intro 2", "Over the course of the next few days"), "if": {"not": "the followers of the sign have found the way forward"}, "why": "the followers of the sign have not found the way forward"},
             info("Constance Dumaine", "Constance’s Information", "You recall what Constance had told you")],
         "cards": [
             {"name": "\"The Really Bad Ones\" (v. I)", "if": "you took the onyx clasp", "why": "you took the onyx clasp"},
             {"name": "\"The Really Bad Ones\" (v. II)", "if": {"not": "you took the onyx clasp"}, "why": "you did not take the onyx clasp"}],
         "setup": [
             by_diff({"Easy": "–2", "Standard": "–3", "Hard": "–4", "Expert": "–5"}, ""),
             {"if": "you took the onyx clasp", "text": "*You took the onyx clasp*: use Act 2 — “The Really Bad Ones” (v. I)."},
             {"if": {"not": "you took the onyx clasp"}, "text": "Use Act 2 — “The Really Bad Ones” (v. II)."}],
         "outcomes": [
             {"id": "defeat", "title": "Investigator Defeat", "entry": entry("Investigator Defeat"), "completes": False, "steps": [
                 {"text": "Each investigator who was defeated is driven *insane*. If there are not enough investigators to continue the campaign, the campaign is over and the players lose.",
                  "pick_inv": {"field": "status", "value": "insane"}},
                 {"text": "If another resolution was reached, the remaining investigators proceed to that resolution. If no resolution was reached (each investigator was defeated): go to Resolution 1."}]},
             res(1, [
                 note(CLAIMED),
                 {"text": "If there are not enough investigators to continue the campaign, the campaign is over and the players lose. Otherwise, each player whose investigator has been driven insane chooses a new investigator."},
                 {"text": "Check Campaign Log. *If you took the onyx clasp,* choose a new investigator to take the clasp. That investigator must include the Clasp of Black Onyx weakness in their deck.",
                  "if": "you took the onyx clasp", "pick_inv": {"field": "assets", "append": "Clasp of Black Onyx (weakness)", "max": 1}},
                 xp(), slain("Constance Dumaine", "A Little Too Sociable", "her"), tokens({"cultist": 2}), STRANGER,
                 {"text": "Skip Interlude II: Lost Soul and proceed directly to Scenario V: A Phantom of Truth."}], "phantom"),
             res(2, [
                 note("the investigators were attacked as they escaped the Asylum"),
                 {"text": "Each investigator suffers 1 physical trauma as they are assaulted by the Asylum’s guards.",
                  "ops": [{"op": "inv", "all": True, "field": "physical", "delta": 1}]},
                 xp(), slain("Constance Dumaine", "A Little Too Sociable", "her"), tokens({"tablet": 2}), STRANGER], "lost_soul"),
             res(3, [
                 note("the investigators escaped the Asylum"),
                 xp(), slain("Constance Dumaine", "A Little Too Sociable", "her"), tokens({"elder_thing": 2}), STRANGER], "lost_soul"),
         ]},

        {"key": "lost_soul", "match": "Lost Soul", "title": "Interlude II: Lost Soul",
         "outcomes": [
             {"id": "survived", "title": "Daniel Survived", "entry": entry("Daniel Survived"), "completes": False, "steps": [
                 {"text": "Read this if an investigator resigned with the asset version of Daniel Chesterfield under their control."},
                 {"text": "Each investigator earns 2 additional experience as they gain insight into the machinations of the Tattered King.",
                  "ops": [{"op": "inv", "all": True, "field": "xp", "delta": 2}]},
                 {"text": "The investigators must decide (choose one): Ignore the Warning or Heed the Warning."}]},
             {"id": "ignore", "title": "Ignore the Warning", "entry": entry("Ignore the Warning"), "steps": [
                 {"text": "In your Campaign Log, record that *you ignored Daniel’s warning*. Mark two *Doubt* in your Campaign Log.",
                  "ops": [{"op": "note", "text": "you ignored Daniel’s warning"}, mark("doubt", 2)]}], "next": "phantom"},
             {"id": "heed", "title": "Heed the Warning", "entry": entry("Heed the Warning"), "steps": [
                 {"text": "In your Campaign Log, record that *you heeded Daniel’s warning*. Mark two *Conviction* in your Campaign Log.",
                  "ops": [{"op": "note", "text": "you heeded Daniel’s warning"}, mark("conviction", 2)]},
                 {"text": "Each investigator earns 1 additional experience as they gain insight into the machinations of the Tattered King.",
                  "ops": [{"op": "inv", "all": True, "field": "xp", "delta": 1}]},
                 {"text": "For the remainder of the campaign, any time an investigator speaks the name of HASTUR aloud during a scenario (or during its setup), that investigator must immediately take 1 horror."}], "next": "phantom"},
         ]},

        {"key": "phantom", "match": "A Phantom of Truth", "title": "V: A Phantom of Truth", "decided_after": "oath",
         "play": [
             {"entry": entry("Intro 1", "Several months have passed since"), "if": CLAIMED, "why": CLAIMED},
             {"entry": entry("Intro 2", "It has been several weeks since the events in the asylum"), "if": {"not": CLAIMED}, "why": "the King did not claim its victims"},
             {"entry": entry("Dream 3", "“Ah, if it isn’t our esteemed guest,”"), "if": {"all": [{"not": CLAIMED}, INTRUDED]}, "why": "you intruded on a secret meeting"},
             {"entry": entry("Dream 4", "Smoke and embers float upwards"), "if": {"all": [{"not": CLAIMED}, {"not": INTRUDED}, SLAYED]}, "why": "you slayed the monsters at the dinner party"},
             {"entry": entry("Dream 5", "You peer in the mirror, and your reflection gives you a curious"), "if": {"any": []}, "why": "no dream leads here"},
             {"entry": entry("Dream 6", "The lights of the theatre dim"), "if": {"not": CLAIMED}, "why": "the King did not claim its victims"},
             {"entry": entry("Dream 7", "You find yourself inside the Arkham Police Department"), "if": {"all": [{"not": CLAIMED}, "the police are suspicious of you"]}, "why": "the police are suspicious of you"},
             {"entry": entry("Dream 9", "You chase the Stranger through dark, chilly passageways"), "if": {"count": ["stranger", "<=", 3]}, "why": "3 or fewer tally marks under Chasing the Stranger"},
             {"entry": entry("Dream 10", "You chase the Stranger up a steep staircase"), "if": {"count": ["stranger", ">=", 4]}, "why": "4 or more tally marks under Chasing the Stranger"},
             {"entry": entry("Dream 11", "You avoid looking at the stained glass"), "if": {"count": ["stranger", ">=", 4]}, "why": "after Dream 10, choose Dream 11 or 12"},
             {"entry": entry("Dream 12", "You peer up at the stained glass, curious"), "if": {"count": ["stranger", ">=", 4]}, "why": "after Dream 10, choose Dream 11 or 12"},
             info("Jordan Perry", "Jordan’s Information", "According to Mr. Jordan Perry")],
         "cards": [
             {"name": "The Parisian Conspiracy (v. I)", "if": DOUBT_GE, "why": "you have more (or equal) Doubt than Conviction"},
             {"name": "The Parisian Conspiracy (v. II)", "if": CONV_GT, "why": "you have more Conviction than Doubt"}],
         "setup": [
             {"if": DOUBT_GE, "text": "More (or equal) *Doubt* than *Conviction*: remove both copies of Twin Suns and all 3 copies of Hunting Shadow from the game. Use Act 1 — The Parisian Conspiracy (v. I)."},
             {"if": CONV_GT, "text": "More *Conviction* than *Doubt*: remove both copies of Black Stars Rise and both copies of False Lead from the game. Use Act 1 — The Parisian Conspiracy (v. II)."},
             {"if": {"listed": ["interviewed", "Jordan Perry"]}, "text": "Jordan’s Information: each investigator begins the game with 3 additional resources, at Montparnasse instead of Gare d’Orsay."}],
         "outcomes": [
             {"id": "dream1", "title": "Dream 1: Lost Soul weakness", "entry": entry("Dream 1", "You fall through the empty abyss of Hali"), "completes": False, "steps": [
                 {"text": "Each investigator has earned the Lost Soul weakness (does not count toward deck size). Shuffle one copy into each investigator’s deck.",
                  "ops": [{"op": "inv", "all": True, "field": "assets", "append": "Lost Soul (weakness)"}]}]},
             {"id": "dream4", "title": "Dream 4: mental trauma", "entry": entry("Dream 4", "Smoke and embers float upwards"), "completes": False, "steps": [
                 {"text": "Each investigator suffers 1 mental trauma.", "ops": [{"op": "inv", "all": True, "field": "mental", "delta": 1}]}]},
             {"id": "dream7", "title": "Dream 7: Paranoia", "entry": entry("Dream 7", "You find yourself inside the Arkham Police Department"), "completes": False, "steps": [
                 {"text": "Choose an investigator. The chosen investigator has earned the Paranoia weakness (does not count toward deck size).",
                  "pick_inv": {"field": "assets", "append": "Paranoia (weakness)", "max": 1}}]},
             {"id": "dream11", "title": "Dream 11: Conviction", "entry": entry("Dream 11", "You avoid looking at the stained glass"), "completes": False, "steps": [
                 {"text": "Mark one *Conviction* in your Campaign Log.", "ops": [mark("conviction")]}]},
             {"id": "dream12", "title": "Dream 12: Doubt", "entry": entry("Dream 12", "You peer up at the stained glass, curious"), "completes": False, "steps": [
                 {"text": "Mark one *Doubt* in your Campaign Log.", "ops": [mark("doubt")]}]},
             {"id": "r0", "title": "No resolution", "entry": NO_RES, "steps": [
                 record_note("you did not escape the gaze of the phantom"), tokens({"elder_thing": 2}),
                 slain("Jordan Perry", "An Imposing Presence"), xp(), STRANGER], "next": "pallid"},
             res(1, [record_note("you found Nigel’s home"), tokens({"cultist": 2}),
                     slain("Jordan Perry", "An Imposing Presence"), xp(), STRANGER], "pallid"),
             res(2, [{"text": "Record in your Campaign Log that *you found Nigel Engram*. Each investigator suffers 1 mental trauma from the shock of their discovery. Each investigator earns 2 additional experience as they gain insight into the machinations of the Tattered King.",
                      "ops": [{"op": "note", "text": "you found Nigel Engram"}, {"op": "inv", "all": True, "field": "mental", "delta": 1}, {"op": "inv", "all": True, "field": "xp", "delta": 2}]},
                     tokens({"tablet": 2}), slain("Jordan Perry", "An Imposing Presence"), xp(), STRANGER], "pallid"),
             res(3, [record_note("you were unable to find Nigel"), tokens({"elder_thing": 2}),
                     slain("Jordan Perry", "An Imposing Presence"), xp(), STRANGER], "pallid"),
         ]},

        {"key": "pallid", "match": "The Pallid Mask", "title": "VI: The Pallid Mask", "decided_after": "phantom",
         "play": [
             {"entry": entry("Intro 1", "You are stirred awake by dirty, stale air"), "if": {"any": ["you did not escape the gaze of the phantom", "you were unable to find Nigel"]}, "why": "you did not find Nigel"},
             {"entry": entry("Intro 2", "The contents of Nigel Engram’s home"), "if": {"any": ["you found Nigel’s home", "you found Nigel Engram"]}, "why": "you found Nigel’s home"},
             info("Ishimaru Haruko", "Haruko’s Information", "Just past the archway closest to you")],
         "setup": [
             {"if": "you awoke inside the catacombs", "text": "*You awoke inside the catacombs*: put a random Catacombs location (other than Tomb of Shadows or Blocked Passage) into play as the starting location."},
             {"if": "you entered the catacombs on your own", "text": "*You entered the catacombs on your own*: put The Gate to Hell into play, Catacombs side faceup, as the starting location."},
             {"if": {"listed": ["interviewed", "Ishimaru Haruko"]}, "text": "Haruko’s Information: you opened a secret passageway — choose a Catacombs location adjacent to the starting location and reveal it."}],
         "outcomes": [
             {"id": "intro1", "title": "Intro 1: awoke inside the catacombs", "entry": entry("Intro 1", "You are stirred awake by dirty, stale air"), "completes": False,
              "steps": [record_note("you awoke inside the catacombs")]},
             {"id": "intro2", "title": "Intro 2: entered on your own", "entry": entry("Intro 2", "The contents of Nigel Engram’s home"), "completes": False,
              "steps": [record_note("you entered the catacombs on your own")]},
             {"id": "r0", "title": "No resolution", "entry": NO_RES, "steps": [
                 note("you know the site of the gate"),
                 {"text": "Each investigator must choose whether or not to read Act II of *The King in Yellow* (at least one must). Record their names. Each investigator who read Act II adds a random basic *Madness* or *Pact* weakness to their deck and earns 2 additional experience. Tick each investigator who read Act II:",
                  "pick_inv": {"each": [{"field": "assets", "append": "Read Act II of The King in Yellow"},
                                        {"field": "assets", "append": "Random basic Madness or Pact weakness"},
                                        {"field": "xp", "delta": 2}]}},
                 tokens({"elder_thing": 2}), slain("Ishimaru Haruko", "Just Skin and Bones", "her"), xp()], "next": "bsr"},
             res(1, [note("you know the site of the gate"), tokens({"cultist": 2}),
                     slain("Ishimaru Haruko", "Just Skin and Bones", "her"), xp()], "bsr"),
             res(2, [{"text": "In your Campaign Log, record that *you know the site of the gate*. Add two tally marks under “Chasing the Stranger.”",
                      "ops": [{"op": "note", "text": "you know the site of the gate"}, mark("stranger", 2)]},
                     tokens({"tablet": 2}), slain("Ishimaru Haruko", "Just Skin and Bones", "her"), xp()], "bsr"),
         ]},

        {"key": "bsr", "match": "Black Stars Rise", "title": "VII: Black Stars Rise", "decided_after": "last_king",
         "play": [info("Ashleigh Clarke", "Ashleigh’s Information", "You recall the night where this all began")],
         "setup": [
             by_diff({"Easy": "–3", "Standard": "–5", "Hard": "–6", "Expert": "–7"}, ""),
             {"id": "weakness", "text": "Each investigator searches the collection for a random basic *Madness*, *Pact*, *Cultist*, or *Detective* weakness, and adds it to their deck.",
              "ops": [{"op": "inv", "all": True, "field": "assets", "append": "Random basic Madness, Pact, Cultist or Detective weakness"}]},
             {"if": {"listed": ["interviewed", "Ashleigh Clarke"]}, "text": "Ashleigh’s Information: once per game, as a triggered ability, an investigator may remove 1 doom from an agenda in play."}],
         "outcomes": [
             res(1, [note("you opened the path below"), tokens({"cultist": 2, "tablet": 2}),
                     slain("Ashleigh Clarke", "Songs Die Unheard", "her"), xp(), STRANGER], "dim"),
             res(2, [note("you opened the path above"), tokens({"cultist": 2, "elder_thing": 2}),
                     slain("Ashleigh Clarke", "Songs Die Unheard", "her"), xp(), STRANGER], "dim"),
             res(3, [{"text": "Also read if no resolution was reached (each investigator was defeated). You’ve met with a terrible fate, haven’t you?"},
                     note("the realm of Carcosa merged with our own, and Hastur rules over them both"),
                     {"text": "Each investigator is driven *insane*.", "ops": [{"op": "inv", "all": True, "field": "status", "value": "insane"}]},
                     {"text": "The investigators lose the campaign."}]),
         ]},

        {"key": "dim", "match": "Dim Carcosa", "title": "VIII: Dim Carcosa", "decided_after": "bsr",
         "play": [
             {"entry": entry("Intro 1", "You swim to the edge of the water"), "if": "you opened the path below", "why": "you opened the path below"},
             {"entry": entry("Intro 2", "You land on a piece of black obsidian stone"), "if": "you opened the path above", "why": "you opened the path above"}],
         "cards": [
             {"name": "Search For the Stranger (v. I)", "if": {"sum": [["doubt", "conviction"], "<=", 5]}, "why": "5 or less total Doubt and Conviction"},
             {"name": "Search For the Stranger (v. II)", "if": {"all": [{"sum": [["doubt", "conviction"], ">=", 6]}, {"compare": ["doubt", ">=", "conviction"]}]}, "why": "6 or more total, more (or equal) Doubt"},
             {"name": "Search For the Stranger (v. III)", "if": {"all": [{"sum": [["doubt", "conviction"], ">=", 6]}, {"compare": ["conviction", ">=", "doubt"]}]}, "why": "6 or more total, more (or equal) Conviction"}],
         "setup": [
             {"if": {"sum": [["doubt", "conviction"], "<=", 5]}, "text": "{counter:doubt} Doubt and {counter:conviction} Conviction (5 or less in total): use Act 2 — Search For the Stranger (v. I)."},
             {"if": {"all": [{"sum": [["doubt", "conviction"], ">=", 6]}, {"compare": ["doubt", ">", "conviction"]}]}, "text": "{counter:doubt} Doubt and {counter:conviction} Conviction: use Act 2 — Search For the Stranger (v. II)."},
             {"if": {"all": [{"sum": [["doubt", "conviction"], ">=", 6]}, {"compare": ["conviction", ">", "doubt"]}]}, "text": "{counter:doubt} Doubt and {counter:conviction} Conviction: use Act 2 — Search For the Stranger (v. III)."},
             {"if": {"all": [{"sum": [["doubt", "conviction"], ">=", 6]}, {"compare": ["conviction", "==", "doubt"]}]}, "text": "{counter:doubt} Doubt and {counter:conviction} Conviction (equal): choose Act 2 — Search For the Stranger (v. II) or (v. III)."},
             {"if": "you opened the path below", "text": "*You opened the path below*: each investigator begins play at Shores of Hali."},
             {"if": "you opened the path above", "text": "*You opened the path above*: each investigator begins play at Dark Spires."},
             {"if": {"count": ["stranger", "<=", 2]}, "text": "{counter:stranger} tally mark(s) under “Chasing the Stranger”: add 3 doom to agenda 1a."},
             {"if": {"all": [{"count": ["stranger", ">=", 3]}, {"count": ["stranger", "<=", 5]}]}, "text": "{counter:stranger} tally marks under “Chasing the Stranger”: add 2 doom to agenda 1a."},
             {"if": {"all": [{"count": ["stranger", ">=", 6]}, {"count": ["stranger", "<=", 8]}]}, "text": "{counter:stranger} tally marks under “Chasing the Stranger”: add 1 doom to agenda 1a."},
             {"if": {"count": ["stranger", ">=", 9]}, "text": "{counter:stranger} tally marks under “Chasing the Stranger”: no change."}],
         "outcomes": [
             res(1, [note("the investigators prevented Hastur from escaping his prison"),
                     {"text": "In your Campaign Log, record the names of each investigator who ended the game with at least 1 copy of the Possession treachery in their hand:",
                      "pick_inv": {"field": "assets", "append": "Possessed (Possession in hand at the end of Dim Carcosa)"}},
                     {"text": "Each investigator suffers 2 physical trauma and 2 mental trauma, as they never fully recover from their time spent in Carcosa, the realm of madness.",
                      "ops": [{"op": "inv", "all": True, "field": "physical", "delta": 2}, {"op": "inv", "all": True, "field": "mental", "delta": 2}]},
                     xp(5, " Each investigator earns 5 bonus experience, as they have triumphed over their own self—the most dangerous of foes."),
                     {"text": "The investigators win the campaign!"}], "epilogue"),
             res(2, [note("the investigators prevented Hastur from escaping his prison"),
                     {"text": "In your Campaign Log, record the names of each investigator who ended the game with at least 1 copy of the Possession treachery in their hand:",
                      "pick_inv": {"field": "assets", "append": "Possessed (Possession in hand at the end of Dim Carcosa)"}},
                     {"text": "Each investigator suffers 2 mental trauma, as they never fully recover from their time spent in Carcosa, the realm of madness.",
                      "ops": [{"op": "inv", "all": True, "field": "mental", "delta": 2}]},
                     xp(5, " Each investigator earns 5 bonus experience, as they have learned the truth behind The King in Yellow."),
                     {"text": "The investigators win the campaign!"}], "epilogue"),
             res(3, [note("the investigators prevented Hastur from escaping his prison"),
                     {"text": "In your Campaign Log, record the names of each investigator who ended the game with at least 1 copy of the Possession treachery in their hand:",
                      "pick_inv": {"field": "assets", "append": "Possessed (Possession in hand at the end of Dim Carcosa)"}},
                     {"text": "Each investigator suffers 2 physical trauma, as they never fully recover from their time spent in Carcosa, the realm of madness.",
                      "ops": [{"op": "inv", "all": True, "field": "physical", "delta": 2}]},
                     xp(5, " Each investigator earns 5 bonus experience, as they have learned the truth behind The King in Yellow."),
                     {"text": "The investigators win the campaign!"}], "epilogue"),
             res(4, [{"text": "Also read if no resolution was reached and you have more (or equal) Conviction than Doubt. You’ve met with a terrible fate, haven’t you?"},
                     note("the realm of Carcosa merged with our own, and Hastur rules over them both"),
                     {"text": "Each investigator is driven *insane*.", "ops": [{"op": "inv", "all": True, "field": "status", "value": "insane"}]},
                     {"text": "The investigators lose the campaign."}]),
             res(5, [{"text": "Also read if no resolution was reached and you have more Doubt than Conviction. You didn’t really think you could escape, did you?"},
                     note("Hastur has you in his grasp"),
                     {"text": "Each investigator is driven *insane*.", "ops": [{"op": "inv", "all": True, "field": "status", "value": "insane"}]},
                     {"text": "The investigators lose the campaign."}]),
         ]},

        {"key": "epilogue", "match": "Epilogue", "title": "Epilogue", "decided_after": "dim",
         "play": [{"entry": entry("Epilogue", "It has taken months of preparation"), "if": WON,
                   "why": "the investigators won the campaign (if anyone was possessed, only they read it)"}],
         "outcomes": [{"id": "end", "title": "Campaign complete", "steps": [
             {"text": "Read the epilogue only if the investigators won. If at least one investigator was possessed, only those investigators read it, not out loud unless all of them were possessed."}]}]},
    ],
}

out = Path("campaign_rules/the_path_to_carcosa.json")
out.write_text(json.dumps(rules, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
print("wrote", out, sum(len(s.get("outcomes", [])) for s in rules["scenarios"]), "outcomes")
