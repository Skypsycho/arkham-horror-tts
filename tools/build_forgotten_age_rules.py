"""Builds campaign_rules/the_forgotten_age.json (guide: ahc73_campaign_guide_v2). Run from the repo root;
edit this script rather than the JSON, then run the tests."""
import json
from pathlib import Path

TOK = {"cultist": "[cultist]", "tablet": "[tablet]", "elder_thing": "[elder thing]"}


def note(text, extra="", record="In your Campaign Log, record that"):
    return {"text": f"{record} *{text}*.{extra}", "ops": [{"op": "note", "text": text}]}


def entry(label, starts=None):
    m = {"label": [label]}
    if starts:
        m["starts"] = starts
    return m


def xp(bonus=0, extra="", per=None):
    step = {"text": "Each investigator earns experience equal to the Victory X value of each card in the victory display." + extra,
            "xp": {"bonus": bonus}}
    if per:
        step["xp"]["per"] = per
    return step


def res(n, steps, nxt=None, **kw):
    o = {"id": f"r{n}", "title": f"Resolution {n}", "entry": entry(f"Resolution {n}"), "steps": steps}
    if nxt:
        o["next"] = nxt
    o.update(kw)
    return o


def add_token(token, n=1):
    return {"text": f"Add {n} {TOK[token]} token{'s' if n > 1 else ''} to the chaos bag for the remainder of the campaign.",
            "ops": [{"op": "chaos", "token": token, "delta": n}]}


def card(name, text=None, mx=1):
    return {"text": text or f"Any one investigator may choose to add {name} to their deck. This card does not count toward that investigator’s deck size.",
            "pick_inv": {"field": "assets", "append": name, "max": mx}}


FURY = {"text": "For each vengeance point in the victory display, record one tally mark under “Yig’s Fury” in your Campaign Log.",
        "counter_add": "fury"}
POISONED = {"text": "Which investigators have a Poisoned weakness in their deck now? (The interludes ask about it.)",
            "pick_inv": {"field": "assets", "append": "Poisoned (weakness)", "preselect": {"asset": "Poisoned"}}}
HARBINGER = [
    {"text": "If the Harbinger of Valusia entered play during this scenario and is in the victory display, cross out *“the Harbinger is still alive”* in your Campaign Log.",
     "if": "the Harbinger is still alive", "ask": "Is the Harbinger of Valusia in the victory display?",
     "ops": [{"op": "note", "text": "the Harbinger is still alive", "state": "crossed"}]},
    {"text": "If it is still in play or set aside, record how much damage is on it (replacing the number recorded before).",
     "if": "the Harbinger is still alive", "counter_input": "harbinger"},
]
HARBINGER_FIRST = [
    {"text": "If the Harbinger of Valusia is still in play or set aside, record in your Campaign Log that *the Harbinger is still alive*.",
     "ask": "Is the Harbinger of Valusia still in play or set aside?", "ops": [{"op": "note", "text": "the Harbinger is still alive"}]},
    {"text": "Next to this, in parentheses, record how much damage is on the Harbinger of Valusia.", "counter_input": "harbinger"},
]
RELIC = card("Relic of Ages", "One investigator must add the Relic of Ages to their deck. This card does not count toward that investigator’s deck size.")


def provisions(short_entry="Low on Rations"):
    return {"id": "provisions", "title": "Check provisions", "completes": False, "steps": [
        {"text": "Check your supplies. The investigators, as a group, must cross off one provisions per investigator from their supplies.",
         "supply_cross": {"item": "Provisions", "per_investigator": True,
                          "short": f"choose {{n}} investigator(s) to read *{short_entry}* (they begin the next scenario with 3 fewer resources)"}}]}


def medicine():
    return {"id": "medicine", "title": "Medicine and poison", "completes": False, "steps": [
        {"text": "Each investigator with medicine may cross it off from their supplies to choose and remove a Poisoned weakness from any investigator’s deck.",
         "supply_cross": {"item": "Medicine"}},
        {"text": "Whose Poisoned weakness was removed?", "pick_inv": {"remove": "Poisoned", "field": "assets"}}]}


def poison_spreads(starts):
    return {"id": "poison", "title": "The Poison Spreads", "entry": entry("The Poison Spreads", starts), "completes": False, "steps": [
        {"text": "Each investigator who still has a Poisoned weakness in their deck suffers 1 physical trauma.",
         "pick_inv": {"field": "physical", "delta": 1, "preselect": {"asset": "Poisoned"}}}]}


def tossing(starts):
    return {"id": "tossing", "title": "Tossing and Turning", "entry": entry("Tossing and Turning", starts), "completes": False, "steps": [
        {"text": "Each investigator without a blanket suffers 1 physical or mental trauma (their choice). Physical:",
         "pick_inv": {"field": "physical", "delta": 1}},
        {"text": "Mental:", "pick_inv": {"field": "mental", "delta": 1}}]}


def gasoline():
    return {"id": "gasoline", "title": "Check gasoline", "completes": False, "steps": [
        {"text": "Check your supplies. Any one investigator must cross off one gasoline from their supplies. If no gasoline was crossed off, read *Out of Gas*.",
         "supply_cross": {"item": "Gasoline", "total": 1, "short": "read *Out of Gas*: investigators cannot take a mulligan in the next scenario"}}]}


ICHTACA_TRUST = "the investigators have earned Ichtaca’s trust"
FOUND = "the investigators found the missing relic"
MISSING = "the relic is missing"
RESCUED = "the investigators rescued Alejandro"
AL_MISSING = "Alejandro is missing"
BOND = "the investigators forged a bond with Ichtaca"
DARK = "Ichtaca is in the dark"
FORGING = "you are forging your own path"

rules = {
    "name": "The Forgotten Age",
    "difficulties": {
        "Easy": {"+1": 2, "0": 3, "-1": 2, "-2": 1, "-3": 1, "skull": 2, "elder_thing": 1, "autofail": 1, "elder_sign": 1},
        "Standard": {"+1": 1, "0": 3, "-1": 1, "-2": 2, "-3": 1, "-5": 1, "skull": 2, "elder_thing": 1, "autofail": 1, "elder_sign": 1},
        "Hard": {"+1": 1, "0": 2, "-1": 1, "-2": 1, "-3": 2, "-4": 1, "-6": 1, "skull": 2, "elder_thing": 1, "autofail": 1, "elder_sign": 1},
        "Expert": {"0": 1, "-1": 1, "-2": 2, "-3": 2, "-4": 2, "-6": 1, "-8": 1, "skull": 2, "elder_thing": 1, "autofail": 1, "elder_sign": 1},
    },
    "supplies": {
        "points": {"Prologue": [10, 7, 5, 4], "Resupply Point": [8, 5, 4, 3]},
        "items": [
            {"name": "Provisions", "cost": 1}, {"name": "Medicine", "cost": 2}, {"name": "Rope", "cost": 3},
            {"name": "Blanket", "cost": 2}, {"name": "Canteen", "cost": 2}, {"name": "Torches", "cost": 3},
            {"name": "Compass", "cost": 2}, {"name": "Map", "cost": 3}, {"name": "Binoculars", "cost": 2},
            {"name": "Chalk", "cost": 2}, {"name": "Pendant", "cost": 1}, {"name": "Gasoline", "cost": 1},
            {"name": "Pocketknife", "cost": 2}, {"name": "Pickaxe", "cost": 2}],
    },
    "counters": [
        {"key": "fury", "name": "Yig’s Fury"},
        {"key": "paths", "name": "Paths known to you"},
        {"key": "harbinger", "name": "Damage on the Harbinger of Valusia"},
    ],
    "scenarios": [
        {"key": "prologue", "match": "Prologue", "title": "Prologue",
         "outcomes": [{"id": "done", "title": "Supplies chosen", "steps": [
             {"text": "If Ursula Downs, Leo Anderson, or Monterey Jack was chosen as an investigator: choose one of them to be the expedition leader (lead investigator in Scenarios I and II)."},
             {"text": "Each investigator chooses supplies with supply points (1 investigator: 10, 2: 7 each, 3: 5 each, 4: 4 each): Provisions 1 (each), Medicine 2 (each), Rope 3, Blanket 2, Canteen 2, Torches 3, Compass 2, Map 3, Binoculars 2, Chalk 2, Pendant 1. Record them on the Log page, under each investigator."}],
             "next": "wilds"}]},

        {"key": "wilds", "match": "The Untamed Wilds", "title": "I: The Untamed Wilds",
         "outcomes": [
             {"id": "r0", "title": "No resolution", "entry": {"label": ["If no resolution was reached"]}, "steps": [
                 note("the investigators were forced to wait for additional supplies"),
                 {"text": "Depending on how the scenario ended:", "ask": "Which is true?", "choose": [
                     {"label": "It was act 1 or 2: *Ichtaca observed your progress with keen interest*; *Alejandro followed the investigators into the ruins*",
                      "ops": [{"op": "note", "text": "Ichtaca observed your progress with keen interest"}, {"op": "note", "text": "Alejandro followed the investigators into the ruins"}]},
                     {"label": "“You fought with Ichtaca”: *Ichtaca is wary of the investigators*; *Alejandro followed the investigators into the ruins*",
                      "ops": [{"op": "note", "text": "Ichtaca is wary of the investigators"}, {"op": "note", "text": "Alejandro followed the investigators into the ruins"}]},
                     {"label": "“Ichtaca is leading the way”: *the investigators have earned Ichtaca’s trust*; *Alejandro chose to remain at camp*",
                      "ops": [{"op": "note", "text": ICHTACA_TRUST}, {"op": "note", "text": "Alejandro chose to remain at camp"}]}]},
                 card("Alejandro Vela", "If Alejandro followed the investigators into the ruins, any one investigator may choose to add Alejandro Vela to their deck (does not count toward deck size)."),
                 FURY, xp(), POISONED], "next": "restless"},
             res(1, [note("the investigators cleared a path to the Eztli ruins"),
                     note("Alejandro chose to remain at camp", " Do not add Alejandro Vela to any investigator’s deck.", "Record in your Campaign Log that"),
                     note(ICHTACA_TRUST), FURY, xp(), POISONED], "restless"),
             res(2, [note("the investigators cleared a path to the Eztli ruins"),
                     note("Alejandro followed the investigators into the ruins", "", "Record in your Campaign Log that"),
                     card("Alejandro Vela"), note("Ichtaca is wary of the investigators"), FURY, xp(), POISONED], "restless"),
         ]},

        {"key": "restless", "match": "Restless Nights", "title": "Interlude I: Restless Nights", "decided_after": "wilds",
         "play": [
             {"entry": entry("Restful Sleep", "Mercifully, I was able to sleep"), "who": {"has": "Blanket"}, "why": "they have a blanket"},
             {"entry": entry("Tossing and Turning", "Those nights in the jungle, I barely slept"), "who": {"lacks": "Blanket"}, "why": "no blanket"},
             {"entry": entry("Shapes in the Trees", "Most of the nights passed without incident"), "who": {"has": "Binoculars"}, "why": "choose one of them as the lookout"},
             {"entry": entry("Eyes in the Dark", "Each night, I was watched"), "if": {"not": {"supply": "Binoculars"}}, "why": "nobody has binoculars: the lookout reads this"},
             {"entry": entry("The Poison Spreads", "As the days went by, the poison"), "who": {"asset": "Poisoned"}, "why": "still Poisoned after medicine"}],
         "outcomes": [
             tossing("Those nights in the jungle, I barely slept"),
             provisions(),
             {"id": "shapes", "title": "Shapes in the Trees", "entry": entry("Shapes in the Trees", "Most of the nights passed without incident"), "completes": False, "steps": [
                 {"text": "The lookout earns 2 additional experience as they gain further insight into the motivations of the Eztli.",
                  "pick_inv": {"field": "xp", "delta": 2, "max": 1}}]},
             {"id": "eyes", "title": "Eyes in the Dark", "entry": entry("Eyes in the Dark", "Each night, I was watched"), "completes": False, "steps": [
                 {"text": "The lookout suffers 1 mental trauma.", "pick_inv": {"field": "mental", "delta": 1, "max": 1}}]},
             medicine(), poison_spreads("As the days went by, the poison"),
             {"id": "done", "title": "Interlude done", "steps": [{"text": "Proceed to Scenario II: The Doom of Eztli."}], "next": "eztli"}]},

        {"key": "eztli", "match": "The Doom of Eztli", "title": "II: The Doom of Eztli", "decided_after": "wilds",
         "play": [
             {"entry": entry("Intro 1", "Wednesday, July 8th, 1925"), "if": "the investigators were forced to wait for additional supplies", "why": "you were forced to wait for additional supplies"},
             {"entry": entry("Intro 2", "Friday, July 3rd, 1925"), "if": "the investigators cleared a path to the Eztli ruins", "why": "you cleared a path to the Eztli ruins"},
             {"entry": {"label": ["Investigator Defeat (if there are four or more"], "starts": "The creatures are upon you"}, "if": {"count": ["fury", ">=", 4]}, "why": "4 or more tally marks under Yig’s Fury"},
             {"entry": {"label": ["Investigator Defeat (if there are three or fewer"], "starts": "Suddenly, a distant voice hisses"}, "if": {"count": ["fury", "<=", 3]}, "why": "3 or fewer tally marks under Yig’s Fury"}],
         "outcomes": [
             {"id": "defeat4", "title": "Defeat: 4+ Yig’s Fury", "entry": {"label": ["Investigator Defeat (if there are four or more"], "starts": "The creatures are upon you"}, "completes": False, "steps": [
                 {"text": "Each investigator who was defeated is *killed*. If another resolution was reached, the others proceed to it. If none was reached, go to Resolution 2.",
                  "pick_inv": {"field": "status", "value": "killed"}}]},
             {"id": "defeat3", "title": "Defeat: 3 or fewer Yig’s Fury", "entry": {"label": ["Investigator Defeat (if there are three or fewer"], "starts": "Suddenly, a distant voice hisses"}, "completes": False, "steps": [
                 {"text": "Record three tally marks under “Yig’s Fury.” If another resolution was reached, the others proceed to it. If none was reached, go to Resolution 3.",
                  "ops": [{"op": "counter", "key": "fury", "delta": 3}]}]},
             res(1, [note("the investigators recovered the Relic of Ages"), RELIC] + HARBINGER_FIRST + [FURY, xp(), POISONED], "exp_end"),
             res(2, [note("Alejandro recovered the Relic of Ages")] + HARBINGER_FIRST + [FURY, xp(), POISONED], "exp_end"),
             res(3, [{"text": "Also read if each investigator resigned before act 3. The investigators must decide: “We can’t stop now—we have to go back inside!” (Resolution 4) or “It’s too dangerous. This place must be destroyed.” (Resolution 5)."}], completes=False),
             res(4, [{"text": "The investigators must replay Scenario II: The Doom of Eztli. Record nothing except trauma from this game; no experience is earned. During setup, place 1 doom on the Entryway for each time this resolution has been reached."}], completes=False),
             res(5, [note("the investigators recovered the Relic of Ages"), RELIC] + HARBINGER_FIRST + [
                 FURY, {"text": "Record an additional ten tally marks under “Yig’s Fury,” as you have angered Yig with your foolish actions.",
                        "ops": [{"op": "counter", "key": "fury", "delta": 10}]},
                 xp(), POISONED], "exp_end"),
         ]},

        {"key": "exp_end", "match": "Expedition’s End", "title": "Interlude II: Expedition’s End", "decided_after": "eztli",
         "play": [
             {"entry": entry("Expedition’s End 1", "Friday, July 17th, 1925"), "if": "the investigators recovered the Relic of Ages", "why": "the investigators recovered the Relic of Ages"},
             {"entry": entry("Expedition’s End 5", "Harlan Earnstone paces across your living room"), "if": "Alejandro recovered the Relic of Ages", "why": "Alejandro recovered the Relic of Ages"},
             {"entry": entry("Expedition’s End 2", "Sunday, July 19th, 1925 I’ve decided to give custody of the relic to Alejan"), "if": "the investigators recovered the Relic of Ages", "why": "if you chose “It belongs in a museum”"},
             {"entry": entry("Expedition’s End 3", "Sunday, July 19th, 1925 I’ve decided to keep the relic hidden"), "if": "the investigators recovered the Relic of Ages", "why": "if you chose “It is too dangerous to be on display”"},
             {"entry": entry("Expedition’s End 4", "You drop your pen as a loud knocking"), "if": "the investigators recovered the Relic of Ages", "why": "after Expedition’s End 2 or 3"}],
         "outcomes": [
             {"id": "ee2", "title": "Expedition’s End 2 (museum)", "entry": entry("Expedition’s End 2", "Sunday, July 19th, 1925 I’ve decided to give custody of the relic to Alejan"), "steps": [
                 note("the investigators gave custody of the relic to Alejandro", "", "Record in your Campaign Log that"),
                 note("the investigators have earned Alejandro’s trust", "", "Record in your Campaign Log that"),
                 card("Alejandro Vela", "If it is not already in an investigator’s deck, any one investigator may choose to add Alejandro Vela to their deck (does not count toward deck size)."),
                 add_token("tablet"),
                 {"text": "Skip to Expedition’s End 4, then proceed to Scenario III: Threads of Fate."}], "next": "threads"},
             {"id": "ee3", "title": "Expedition’s End 3 (keep it hidden)", "entry": entry("Expedition’s End 3", "Sunday, July 19th, 1925 I’ve decided to keep the relic hidden"), "steps": [
                 note("the investigators gave custody of the relic to Harlan Earnstone", "", "Record in your Campaign Log that"),
                 note("Alejandro is continuing his research on his own", "", "Record in your Campaign Log that"),
                 {"text": "If Alejandro Vela is currently in an investigator’s deck, remove him from that investigator’s deck.",
                  "pick_inv": {"remove": "Alejandro Vela", "field": "assets", "preselect": {"asset": "Alejandro Vela"}}},
                 {"text": "Proceed to Expedition’s End 4, then Scenario III: Threads of Fate."}], "next": "threads"},
             {"id": "ee5", "title": "Expedition’s End 5", "entry": entry("Expedition’s End 5", "Harlan Earnstone paces across your living room"),
              "steps": [{"text": "Proceed to Scenario III: Threads of Fate."}], "next": "threads"}]},

        {"key": "threads", "match": "Threads of Fate", "title": "III: Threads of Fate", "decided_after": "exp_end",
         "play": [
             {"entry": entry("Intro 2", "Setting aside your many questions for the time being, you call your contact"), "if": {"any": ["the investigators gave custody of the relic to Alejandro", "Alejandro recovered the Relic of Ages"]}, "why": "Alejandro has the relic"},
             {"entry": entry("Intro 3", "Setting aside your many questions for the time being, you call Harlan"), "if": "the investigators gave custody of the relic to Harlan Earnstone", "why": "Harlan Earnstone has the relic"},
             {"entry": entry("Intro 6", "Once Ichtaca has left, you consider her words"), "if": "the investigators gave custody of the relic to Harlan Earnstone", "why": "only if you answered “Have it your way” (Intro 5)"}],
         "setup": [
             {"if": {"any": ["Alejandro recovered the Relic of Ages", "the investigators gave custody of the relic to Alejandro"]}, "text": "“a/b” act deck: remove Harlan Is in Danger!, both copies of Harlan’s Curse, and one of the two copies of At the Exhibit, at random."},
             {"if": "the investigators gave custody of the relic to Harlan Earnstone", "text": "“a/b” act deck: remove The Relic Is Missing!, both copies of At the Exhibit, and one of the two copies of Harlan’s Curse, at random."},
             {"text": "“c/d” act deck: going to the police? Remove Search for Alejandro, both Friends in High Places and one At the Station. Looking on your own? Remove Missing Persons, both At the Station and one Friends in High Places."},
             {"text": "“e/f” act deck: “you listened to Ichtaca’s tale” (Intro 4)? Remove Trial of the Huntress, both The Cave of Darkness and one Strange Relics. “Ichtaca left without you” (Intro 5)? Remove The Guardian’s Inquiry, both Strange Relics and one The Cave of Darkness."}],
         "outcomes": [
             {"id": "intro4", "title": "Intro 4: Ichtaca’s tale", "entry": entry("Intro 4", "Ichtaca grits her teeth and pauses"), "completes": False, "steps": [
                 {"text": "Remember that “you listened to Ichtaca’s tale.”"}, add_token("cultist")]},
             {"id": "intro6", "title": "Intro 6: whom to trust", "entry": entry("Intro 6", "Once Ichtaca has left, you consider her words"), "completes": False, "steps": [
                 {"text": "The investigators must decide (choose one):", "ask": "What did you decide?", "choose": [
                     {"label": "“We should be wary of them.” Remove all [cultist] and [tablet] tokens and replace them with 1 [elder thing] token. Record *you are forging your own path*. Each investigator cannot include Alejandro Vela or Ichtaca in their deck; whenever they would be offered, each investigator earns 2 experience instead.",
                      "ops": [{"op": "chaos", "token": "cultist", "value": 0}, {"op": "chaos", "token": "tablet", "value": 0},
                              {"op": "chaos", "token": "elder_thing", "delta": 1}, {"op": "note", "text": FORGING}]},
                     {"label": "“Maybe I should listen to them after all…” (nothing to record)", "ops": [{"op": "note", "text": FORGING, "state": "off"}]}]}]},
             res(1, [
                 {"text": "Also read if no resolution was reached. Check which acts were completed during this scenario."},
                 {"text": "The “a/b” act deck:", "ask": "Was act 3b completed?", "choose": [
                     {"label": "Act 3b was completed: record *the investigators found the missing relic*. If the Relic of Ages is not already in an investigator’s deck, one investigator must include it.",
                      "ops": [{"op": "note", "text": FOUND}]},
                     {"label": "The “a/b” deck is still in play: record *the relic is missing*. Remove the Relic of Ages from any deck for the rest of the campaign.",
                      "ops": [{"op": "note", "text": MISSING}]}]},
                 {"text": "Who holds the Relic of Ages (if the investigators found it)?", "if": {"not": MISSING},
                  "pick_inv": {"field": "assets", "append": "Relic of Ages", "max": 1, "preselect": {"asset": "Relic of Ages"}}},
                 {"text": "The “c/d” act deck:", "ask": "Was act 3d completed?", "choose": [
                     {"label": "Act 3d was completed: record *the investigators rescued Alejandro*. Any one investigator may include Alejandro Vela in their deck.",
                      "ops": [{"op": "note", "text": RESCUED}]},
                     {"label": "The “c/d” deck is still in play: record *Alejandro is missing*. Remove Alejandro Vela from any deck.",
                      "ops": [{"op": "note", "text": AL_MISSING}]}]},
                 {"text": "The “e/f” act deck:", "ask": "Was act 3f completed?", "choose": [
                     {"label": "Act 3f was completed: record *the investigators forged a bond with Ichtaca*. Any one investigator may include Ichtaca (The Forgotten Guardian) in their deck.",
                      "ops": [{"op": "note", "text": BOND}]},
                     {"label": "The “e/f” deck is still in play: record *Ichtaca is in the dark*.",
                      "ops": [{"op": "note", "text": DARK}]}]},
                 {"text": "Add Alejandro Vela or Ichtaca (The Forgotten Guardian) to a deck, as earned above:",
                  "pick_inv": {"field": "assets", "append": "Alejandro Vela / Ichtaca (story ally)"}},
                 {"text": "The lead investigator earns the Expedition Journal card and may include it in their deck (does not count toward deck size).",
                  "pick_inv": {"field": "assets", "append": "Expedition Journal", "max": 1}},
                 xp(0, " Each investigator earns 1 additional experience for each act 1 card that was completed during this scenario.", "Act 1 cards completed"),
                 {"text": "Resupply Point: each investigator may buy more supplies on the Log page (1 investigator: 8 points, 2: 5 each, 3: 4 each, 4: 3 each): Provisions 1 (each), Medicine 2 (each), Gasoline 1 (each), Blanket 2, Canteen 2, Compass 2, Binoculars 2, Chalk 2, Pocketknife 2, Pickaxe 2. At St. Mary’s Hospital, an investigator may spend 3 experience to remove a Poisoned weakness, or 5 experience to remove 1 physical or mental trauma."}],
                 "boundary"),
         ]},

        {"key": "boundary", "match": "The Boundary Beyond", "title": "IV: The Boundary Beyond", "decided_after": "threads",
         "play": [
             {"entry": entry("Ichtaca’s Quest", "“How close are we?” Ichtaca asks"), "if": BOND, "why": "you forged a bond with Ichtaca"},
             {"entry": entry("Silent Journey", "Ichtaca is quiet and pensive"), "if": DARK, "why": "Ichtaca is in the dark"},
             {"entry": entry("Arcane Thrumming", "Throughout the journey south, the device"), "if": FOUND, "why": "you found the missing relic"},
             {"entry": entry("Growing Concern", "The loss of the Eztli relic"), "if": MISSING, "why": "the relic is missing"},
             {"entry": entry("Alejandro’s Thoughts", "Throughout your journey, Alejandro scribbles"), "if": RESCUED, "why": "you rescued Alejandro"},
             {"entry": entry("An Empty Seat", "Somewhere just north of the border"), "if": AL_MISSING, "why": "Alejandro is missing"},
             {"entry": entry("Out of Gas", "Fuel is a constant concern"), "if": {"not": {"supply": "Gasoline"}}, "why": "nobody has gasoline"}],
         "setup": [
             {"if": {"chaos": ["cultist", ">=", 2]}, "text": "2 or more [cultist] tokens in the chaos bag: also gather the *Pnakotic Brotherhood* and *Dark Cult* encounter sets."},
             {"if": {"chaos": ["tablet", ">=", 2]}, "text": "2 or more [tablet] tokens in the chaos bag: also gather the *Yig’s Venom* and *Guardians of Time* encounter sets."},
             {"if": {"all": [{"chaos": ["cultist", "<", 2]}, {"chaos": ["tablet", "<", 2]}]}, "text": "Neither: also gather the *Pnakotic Brotherhood* and *Guardians of Time* encounter sets."},
             {"if": DARK, "text": "Silent Journey: each investigator begins this scenario with 2 fewer cards in their opening hand."},
             {"if": RESCUED, "text": "Alejandro’s Thoughts: each investigator begins this scenario with 2 additional resources."},
             {"if": FOUND, "text": "Arcane Thrumming: the investigator with Relic of Ages (…A Device, of Some Sort) swaps it with Relic of Ages (Forestalling the Future)."},
             {"if": MISSING, "text": "Growing Concern: remove Relic of Ages (Forestalling the Future) from the game."}],
         "outcomes": [
             gasoline(),
             {"id": "r0", "title": "No resolution", "entry": {"label": ["If no resolution was reached"]}, "steps": [
                 {"text": "If it was act 2 when the game ended, add each *Tenochtitlán* location in play that has no clues on it to the victory display."},
                 {"text": "In your Campaign Log, record that *X paths are known to you*. X is the number of *Tenochtitlán* locations in the victory display.", "counter_input": "paths"},
             ] + HARBINGER + [FURY, xp(0, " Each investigator earns 1 additional experience for each Tenochtitlán location in the victory display.", "Tenochtitlán locations in the victory display")],
              "next": "jungle"},
             res(1, [
                 {"text": "In your Campaign Log, record that *X paths are known to you*. X is the number of *Tenochtitlán* locations in the victory display.", "counter_input": "paths"},
                 {"text": "If X is 3 or more, also record that *Ichtaca has confidence in you*.", "ask": "Are 3 or more Tenochtitlán locations in the victory display?",
                  "ops": [{"op": "note", "text": "Ichtaca has confidence in you"}]},
             ] + HARBINGER + [FURY, xp(0, " Each investigator earns 1 additional experience for each Tenochtitlán location in the victory display.", "Tenochtitlán locations in the victory display")], "jungle"),
             res(2, [
                 {"text": "If it was act 2 when the game ended, add each *Tenochtitlán* location in play that has no clues on it to the victory display."},
                 {"text": "In your Campaign Log, record that *X paths are known to you*. X is the number of *Tenochtitlán* locations in the victory display.", "counter_input": "paths"},
             ] + HARBINGER + [FURY, xp(0, " Each investigator earns 1 additional experience for each Tenochtitlán location in the victory display.", "Tenochtitlán locations in the victory display")], "jungle"),
         ]},

        {"key": "jungle", "match": "The Jungle Beckons", "title": "Interlude III: The Jungle Beckons", "decided_after": "boundary",
         "play": [
             {"entry": entry("Out of Gas", "Unfortunately, a dozen or so miles north"), "if": {"not": {"supply": "Gasoline"}}, "why": "nobody has gasoline"},
             {"entry": entry("A Path Discovered", "Thanks to your map"), "who": {"has": "Map"}, "why": "they have a map"},
             {"entry": entry("The Poison Spreads", "The poison continues to work its way"), "who": {"asset": "Poisoned"}, "why": "still Poisoned after medicine"},
             {"entry": entry("Patterns in the Stone", "You take out your canteen"), "who": {"has": "Canteen"}, "why": "they have a canteen"},
             {"entry": entry("Secrets in the Stone", "Try as you might, you are unable to clear"), "if": {"not": {"supply": "Canteen"}}, "why": "nobody has a canteen"},
             {"entry": entry("Faith Restored", "On the eve of your second night"), "if": {"all": [{"chaos": ["cultist", ">=", 2]}, BOND, "Ichtaca has confidence in you"]},
              "why": "2+ [cultist] tokens, you forged a bond with Ichtaca and she has confidence in you"}],
         "outcomes": [
             gasoline(),
             {"id": "map", "title": "A Path Discovered", "entry": entry("A Path Discovered", "Thanks to your map"), "completes": False,
              "steps": [note("the investigators mapped out the way forward")]},
             provisions(), medicine(), poison_spreads("The poison continues to work its way"),
             {"id": "faith", "title": "Faith Restored", "entry": entry("Faith Restored", "On the eve of your second night"), "completes": False,
              "steps": [note("Ichtaca’s faith is restored"), add_token("cultist")]},
             {"id": "done", "title": "Interlude done", "steps": [
                 {"text": "Each investigator who has a canteen begins the next scenario with 1 clue (Patterns in the Stone). Proceed to Scenario V–A: Heart of the Elders, Part 1."}], "next": "hote1"}]},

        {"key": "hote1", "match": "Heart of the Elders, Part 1", "title": "V–A: Heart of the Elders, Part 1",
         "play": [
             {"entry": entry("Intro 2", "“The entrance is warded against intruders,”"), "who": {"asset": "Ichtaca"}, "why": "choose one consultation: Ichtaca is in their deck"},
             {"entry": entry("Intro 3", "Alejandro examines each of the pillars"), "who": {"asset": "Alejandro"}, "why": "choose one consultation: Alejandro Vela is in their deck"},
             {"entry": entry("Intro 4", "The previous expedition’s journal"), "who": {"asset": "Expedition Journal"}, "why": "choose one consultation: the Expedition Journal is in their deck"}],
         "setup": [
             {"if": {"count": ["paths", ">=", 6]}, "text": "6 paths are known to you: skip this scenario and proceed immediately to Resolution 1."},
             {"if": {"count": ["paths", ">=", 1]}, "text": "{counter:paths} path(s) known to you: place 1 resource on the Mouth of K’n-yan per path, as pillar tokens."},
             {"if": "the investigators mapped out the way forward", "text": "*The investigators mapped out the way forward*: put the randomly chosen Ruins location into play instead of shuffling it into the exploration deck."}],
         "outcomes": [
             {"id": "r0", "title": "No resolution", "entry": {"label": ["If no resolution was reached"]}, "completes": False, "steps": [
                 {"text": "If there are more pillar tokens on the Mouth of K’n-yan than when the scenario began, cross out how many paths are known to you and record that *X paths are known to you*, X being the number of pillar tokens.",
                  "counter_input": "paths"},
                 {"text": "The investigators must replay Scenario V–A. Record nothing else except trauma; no experience is earned."}]},
             res(1, [
                 {"text": "In your Campaign Log, record that *the jungle watches*. Next to this, in parentheses, record the names of each card with Vengeance X in the victory display. Do not record any tally marks under “Yig’s Fury.”",
                  "note_input": {"prefix": "the jungle watches", "placeholder": "cards with Vengeance X"}},
                 xp(),
                 {"text": "Investigators may not spend experience or alter their decks between Scenarios V–A and V–B."}], "hote2"),
         ]},

        {"key": "hote2", "match": "Heart of the Elders, Part 2", "title": "V–B: Heart of the Elders, Part 2",
         "outcomes": [
             res(1, [{"text": "If no resolution was reached: read Resolution 1 if you rescued Alejandro, Resolution 2 if Alejandro is missing."}]
                 + HARBINGER + [FURY, xp()], "archives"),
             res(2, HARBINGER + [FURY, xp()], "archives"),
         ]},

        {"key": "archives", "match": "The City of Archives", "title": "VI: The City of Archives",
         "setup": [
             {"if": "the investigators cooperated with the Yithians", "text": "*You cooperated with the Yithians*: start in Interview Room (Arrival Chamber); spawn a Yithian Observer unengaged at the lead investigator’s location; each investigator gains 1 clue."},
             {"if": "the investigators resisted captivity", "text": "*You resisted captivity*: start in Interview Room (Restraining Chamber); place a Yithian Observer in the victory display."}],
         "outcomes": [
             {"id": "intro2", "title": "Intro 2: cooperate", "entry": entry("Intro 2", "You cooperate with the creatures"), "completes": False,
              "steps": [note("the investigators cooperated with the Yithians")]},
             {"id": "intro3", "title": "Intro 3: resist", "entry": entry("Intro 3", "These creatures abducted you"), "completes": False,
              "steps": [note("the investigators resisted captivity")]},
             {"id": "r0", "title": "No resolution", "entry": {"label": ["If no resolution was reached"]}, "steps": [
                 note("the investigators had their memories expunged"),
                 {"text": "Each investigator is driven *insane*.", "ops": [{"op": "inv", "all": True, "field": "status", "value": "insane"}]},
                 {"text": "The investigators lose the campaign."}]},
             res(1, [
                 {"text": "Check the number of tasks on act 2b that were completed during this scenario.", "ask": "How many tasks were completed?", "choose": [
                     {"label": "All 6: record *the process was perfected*; each investigator earns 4 bonus experience",
                      "ops": [{"op": "note", "text": "the process was perfected"}, {"op": "inv", "all": True, "field": "xp", "delta": 4}]},
                     {"label": "5: record *the process was successful*; each investigator earns 2 bonus experience",
                      "ops": [{"op": "note", "text": "the process was successful"}, {"op": "inv", "all": True, "field": "xp", "delta": 2}]},
                     {"label": "4: record *the process backfired*; each investigator earns 1 bonus experience",
                      "ops": [{"op": "note", "text": "the process backfired"}, {"op": "inv", "all": True, "field": "xp", "delta": 1}]},
                     {"label": "3: record *the process backfired spectacularly*",
                      "ops": [{"op": "note", "text": "the process backfired spectacularly"}]}]},
                 {"text": "Was The Custodian under an investigator’s control when the scenario ended? (The app keeps this as a note for Interlude IV.)",
                  "ask": "Was The Custodian under your control?", "ops": [{"op": "note", "text": "The Custodian was under an investigator’s control"}]},
                 xp()], "captive"),
         ]},

        {"key": "captive", "match": "Those Held Captive", "title": "Interlude IV: Those Held Captive", "decided_after": "archives",
         "play": [
             {"entry": entry("A Mind Recovered", "You turn your attention to your surroundings. Though"),
              "if": {"all": [{"chaos": ["tablet", ">=", 2]}, RESCUED, "The Custodian was under an investigator’s control"]},
              "why": "2+ [tablet] tokens, you rescued Alejandro and controlled The Custodian"},
             {"entry": entry("Forever Lost", "You turn your attention to your surroundings. Both"),
              "if": {"not": {"all": [{"chaos": ["tablet", ">=", 2]}, RESCUED, "The Custodian was under an investigator’s control"]}},
              "why": "one of the conditions for A Mind Recovered isn’t met"},
             {"entry": entry("The Way Is Open", "The situation sparks your memory"), "who": {"has": "Chalk"}, "why": "they have chalk"},
             {"entry": entry("The Way Is Shut", "You are unsure how to proceed"), "if": {"not": {"supply": "Chalk"}}, "why": "nobody has chalk"},
             {"entry": entry("The Poison Spreads", "The poison has spread to nearly every part"), "who": {"asset": "Poisoned"}, "why": "still Poisoned after medicine"},
             {"entry": entry("Restful Sleep", "Though you long for a proper bed"), "who": {"has": "Blanket"}, "why": "they have a blanket"},
             {"entry": entry("Tossing and Turning", "Sleep does not come easily for you"), "who": {"lacks": "Blanket"}, "why": "no blanket"}],
         "outcomes": [
             {"id": "backfire", "title": "The process backfired", "if": {"any": ["the process backfired", "the process backfired spectacularly"]}, "completes": False, "steps": [
                 {"text": "Each investigator reveals a random chaos token (two if *the process backfired spectacularly*, resolving the lower one). [elder sign] or +1: no ill effects. [skull] or any other number: gains the Out of Body Experience weakness.",
                  "pick_inv": {"field": "assets", "append": "Out of Body Experience (weakness)"}},
                 {"text": "[cultist], [tablet], [elder thing] or [auto-fail]: uses the Body of a Yithian investigator card for the rest of the campaign (and gains Out of Body Experience).",
                  "pick_inv": {"each": [{"field": "assets", "append": "Body of a Yithian (investigator card)"}, {"field": "assets", "append": "Out of Body Experience (weakness)"}]}}]},
             {"id": "mind", "title": "A Mind Recovered", "entry": entry("A Mind Recovered", "You turn your attention to your surroundings. Though"), "completes": False,
              "steps": [note("Alejandro remembers everything"), add_token("tablet")]},
             {"id": "lost", "title": "Forever Lost", "entry": entry("Forever Lost", "You turn your attention to your surroundings. Both"), "completes": False, "steps": [
                 note("Alejandro is set against you"),
                 {"text": "If Alejandro Vela is part of an investigator’s deck, remove him for the remainder of the campaign.",
                  "pick_inv": {"remove": "Alejandro Vela", "field": "assets", "preselect": {"asset": "Alejandro Vela"}}}]},
             provisions(), medicine(), poison_spreads("The poison has spread to nearly every part"),
             tossing("Sleep does not come easily for you"),
             {"id": "done", "title": "Interlude done", "steps": [
                 {"text": "If nobody had chalk (The Way Is Shut), investigators cannot take a mulligan in the next scenario. Proceed to Scenario VII: The Depths of Yoth."}], "next": "yoth"}]},

        {"key": "yoth", "match": "The Depths of Yoth", "title": "VII: The Depths of Yoth", "decided_after": "captive",
         "play": [
             {"entry": entry("Intro 2", "You realize now that Ichtaca has her own agenda"), "if": FORGING, "why": "you are forging your own path"},
             {"entry": entry("Intro 3", "You approach Ichtaca and rest a hand"), "if": {"all": [{"not": FORGING}, "Ichtaca’s faith is restored"]}, "why": "Ichtaca’s faith is restored"},
             {"entry": entry("Intro 4", "You hesitate, unsure what to do next"), "if": {"all": [{"not": FORGING}, {"not": "Ichtaca’s faith is restored"}]}, "why": "Ichtaca’s faith is not restored"},
             {"entry": entry("Intro 5", "“You must leave this place at once"), "if": {"all": [{"not": "Ichtaca’s faith is restored"}, MISSING]}, "why": "after Intro 4: the relic is missing"},
             {"entry": entry("Intro 6", "“Now drop your weapons.”"), "if": {"all": [{"not": "Ichtaca’s faith is restored"}, FOUND]}, "why": "after Intro 4: you found the missing relic"},
             {"entry": entry("Intro 7", "As Ichtaca reaches out to grab the relic"), "who": {"has": "Pocketknife"}, "if": {"all": [{"not": "Ichtaca’s faith is restored"}, FOUND]}, "why": "they have a pocketknife"},
             {"entry": entry("Intro 8", "Ichtaca grabs the relic"), "if": {"all": [{"not": "Ichtaca’s faith is restored"}, FOUND, {"not": {"supply": "Pocketknife"}}]}, "why": "nobody has a pocketknife"}],
         "setup": [
             {"if": {"count": ["fury", "==", 0]}, "text": "0 tally marks under “Yig’s Fury”: remove Yig and each copy of Pit Warden from the game."},
             {"if": {"all": [{"count": ["fury", ">=", 1]}, {"count": ["fury", "<=", 5]}]}, "text": "{counter:fury} tally marks under “Yig’s Fury”: no changes."},
             {"if": {"all": [{"count": ["fury", ">=", 6]}, {"count": ["fury", "<=", 10]}]}, "text": "{counter:fury} tally marks under “Yig’s Fury”: remove agenda 1a; the game begins at agenda 2a."},
             {"if": {"all": [{"count": ["fury", ">=", 11]}, {"count": ["fury", "<=", 14]}]}, "text": "{counter:fury} tally marks under “Yig’s Fury”: remove agendas 1a and 2a; the game begins at agenda 3a."},
             {"if": {"all": [{"count": ["fury", ">=", 15]}, {"count": ["fury", "<=", 17]}]}, "text": "{counter:fury} tally marks under “Yig’s Fury”: remove agendas 1a–3a; the game begins at agenda 4a."},
             {"if": {"all": [{"count": ["fury", ">=", 18]}, {"count": ["fury", "<=", 20]}]}, "text": "{counter:fury} tally marks under “Yig’s Fury”: remove agendas 1a–4a; the game begins at agenda 5a."},
             {"if": {"count": ["fury", ">=", 21]}, "text": "{counter:fury} tally marks under “Yig’s Fury”: remove agendas 1a–5a; the game begins at agenda 6a."},
             {"if": "the Harbinger is still alive", "text": "*The Harbinger is still alive*: set the Harbinger of Valusia aside with {counter:harbinger} damage on it (in the pursuit area at agenda 5a or 6a)."}],
         "outcomes": [
             {"id": "intro2", "title": "Intro 2: Ichtaca set against you", "entry": entry("Intro 2", "You realize now that Ichtaca has her own agenda"), "completes": False,
              "steps": [note("Ichtaca is set against you"), add_token("elder_thing")]},
             {"id": "intro4", "title": "Intro 4: Ichtaca set against you", "entry": entry("Intro 4", "You hesitate, unsure what to do next"), "completes": False, "steps": [
                 note("Ichtaca is set against you"),
                 {"text": "If Ichtaca is part of an investigator’s deck, remove her for the remainder of the campaign.",
                  "pick_inv": {"remove": "Ichtaca", "field": "assets", "preselect": {"asset": "Ichtaca"}}}]},
             {"id": "intro8", "title": "Intro 8: the relic is taken", "entry": entry("Intro 8", "Ichtaca grabs the relic"), "completes": False, "steps": [
                 {"text": "If Relic of Ages is part of an investigator’s deck, remove it for the remainder of the campaign.",
                  "pick_inv": {"remove": "Relic of Ages", "field": "assets", "preselect": {"asset": "Relic of Ages"}}},
                 {"text": "In your Campaign Log, cross off *the investigators found the missing relic* and record *the relic is missing*.",
                  "ops": [{"op": "note", "text": FOUND, "state": "crossed"}, {"op": "note", "text": MISSING}]}]},
             res(1, [
                 {"text": "Also read if no resolution was reached."},
                 note("the investigators fell into the depths"),
                 {"text": "Check the current depth level when the scenario ended.", "ask": "What was the current depth level?", "choose": [
                     {"label": "1: the fall is fatal. Each investigator is *killed*; the investigators lose the campaign.",
                      "ops": [{"op": "inv", "all": True, "field": "status", "value": "killed"}]},
                     {"label": "2: each investigator suffers 2 physical trauma and adds a random basic *Injury* weakness to their deck.",
                      "ops": [{"op": "inv", "all": True, "field": "physical", "delta": 2}, {"op": "inv", "all": True, "field": "assets", "append": "Random basic Injury weakness"}]},
                     {"label": "3: each investigator suffers 1 physical trauma.", "ops": [{"op": "inv", "all": True, "field": "physical", "delta": 1}]},
                     {"label": "4: you suffer no ill effects.", "ops": []}]},
             ] + HARBINGER + [FURY, xp(0, " Each investigator earns additional experience equal to the current depth level.", "Current depth level")], "darkness"),
             res(2, [note("the Nexus is near")] + HARBINGER + [
                 FURY, xp(0, " Each investigator earns additional experience equal to the current depth level.", "Current depth level")], "darkness"),
         ]},

        {"key": "darkness", "match": "The Darkness", "title": "Interlude V: The Darkness", "decided_after": "yoth",
         "play": [
             {"entry": entry("The Darkness 1", "You stir awake, lying facedown"), "if": "the investigators fell into the depths", "why": "the investigators fell into the depths"},
             {"entry": entry("Arcane Thrumming", "Worried that your fall may have damaged"), "if": FOUND, "why": "you found the missing relic"},
             {"entry": entry("Growing Concern", "As you rise to your feet, the ground rumbles"), "if": MISSING, "why": "the relic is missing"},
             {"entry": entry("Final Dawning", "Without Alejandro or Ichtaca to distract you"), "if": {"all": [FOUND, "the investigators recovered the Relic of Ages", FORGING]}, "why": "you recovered the relic and are forging your own path"},
             {"entry": entry("Torchlight", "Though the light from your torches"), "who": {"has": "Torches"}, "why": "they have torches"},
             {"entry": entry("The Abyss", "The odd material inside does not seem"), "if": {"not": {"supply": "Torches"}}, "why": "nobody has torches"},
             {"entry": entry("Reading Signs", "As you traverse the caverns"), "who": {"has": "Map"}, "if": {"supply": "Torches"}, "why": "the braziers are lit and they have a map"}],
         "outcomes": [
             {"id": "concern", "title": "Growing Concern", "entry": entry("Growing Concern", "As you rise to your feet, the ground rumbles"), "completes": False, "steps": [
                 {"text": "Depending on your difficulty, add a chaos token for the remainder of the campaign: Easy –3, Standard –4, Hard –5, Expert –7.",
                  "by_difficulty": {"Easy": [{"op": "chaos", "token": "-3", "delta": 1}], "Standard": [{"op": "chaos", "token": "-4", "delta": 1}],
                                    "Hard": [{"op": "chaos", "token": "-5", "delta": 1}], "Expert": [{"op": "chaos", "token": "-7", "delta": 1}]}}]},
             {"id": "dawning", "title": "Final Dawning", "entry": entry("Final Dawning", "Without Alejandro or Ichtaca to distract you"), "completes": False, "steps": [
                 {"text": "The investigator with Relic of Ages in their deck swaps it with Relic of Ages (Repossess the Past).",
                  "pick_inv": {"field": "assets", "append": "Relic of Ages (Repossess the Past)", "max": 1, "preselect": {"asset": "Relic of Ages"}}}]},
             {"id": "torch", "title": "Torchlight", "entry": entry("Torchlight", "Though the light from your torches"), "completes": False,
              "steps": [note("the braziers are lit")]},
             {"id": "abyss", "title": "The Abyss", "entry": entry("The Abyss", "The odd material inside does not seem"), "completes": False,
              "steps": [note("the braziers remain unlit")]},
             {"id": "signs", "title": "Reading Signs", "entry": entry("Reading Signs", "As you traverse the caverns"), "completes": False, "steps": [
                 {"text": "Each investigator with a map earns 2 additional experience.", "pick_inv": {"field": "xp", "delta": 2, "preselect": {"has": "Map"}}}]},
             {"id": "done", "title": "Interlude done", "steps": [
                 {"text": "Cross off all provisions and medicine the investigators have remaining in their supplies.",
                  "ops": [{"op": "supply", "all": True, "item": "Provisions", "value": 0}, {"op": "supply", "all": True, "item": "Medicine", "value": 0}]}],
              "next": "aeons"}]},

        {"key": "aeons", "match": "Shattered Aeons", "title": "VIII: Shattered Aeons", "decided_after": "darkness",
         "play": [
             {"entry": entry("Intro 1", "The silver-blue flames"), "if": "the braziers are lit", "why": "the braziers are lit"},
             {"entry": entry("Intro 2", "Since you possess no light"), "if": "the braziers remain unlit", "why": "the braziers remain unlit"},
             {"entry": entry("Intro 4", "The stone doorway is sealed shut"), "if": FOUND, "why": "you found the missing relic"},
             {"entry": entry("Intro 5", "The stone doorway is already open"), "if": MISSING, "why": "the relic is missing"}],
         "setup": [
             {"if": "the braziers remain unlit", "text": "*The braziers remain unlit*: each investigator begins this scenario with 2 fewer cards in their opening hand."},
             {"if": {"compare": ["chaos:cultist", ">", "chaos:tablet"]}, "text": "More [cultist] than [tablet] tokens in the chaos bag: also gather the *Dark Cult* encounter set."},
             {"if": {"compare": ["chaos:tablet", ">", "chaos:cultist"]}, "text": "More [tablet] than [cultist] tokens in the chaos bag: also gather the *Agents of Yig* encounter set."},
             {"if": {"compare": ["chaos:tablet", "==", "chaos:cultist"]}, "text": "Equal [cultist] and [tablet] tokens: also gather both the *Dark Cult* and *Agents of Yig* encounter sets."},
             {"if": {"count": ["fury", ">=", 10]}, "text": "{counter:fury} tally marks under “Yig’s Fury”: for every 10, place the top card of the lead investigator’s deck in the victory display, facedown (Vengeance 1)."}],
         "outcomes": [
             res(1, [note("the investigators mended the tear in the fabric of time"),
                     {"text": "Each investigator suffers 2 physical trauma and 2 mental trauma, as they never fully recover from the expedition into N’kai.",
                      "ops": [{"op": "inv", "all": True, "field": "physical", "delta": 2}, {"op": "inv", "all": True, "field": "mental", "delta": 2}]},
                     {"text": "Each location attached to the Relic of Ages with Victory X is added to the victory display."},
                     xp(5, " Each investigator earns 5 bonus experience, as they have mended the shattered timeline and saved the Earth from catastrophe."),
                     {"text": "The investigators win the campaign! Do not read the Epilogue."}]),
             res(2, [note("the investigators saved the civilization of the Serpents"),
                     {"text": "The Earth is saved, and the investigators win the campaign… but they have reshaped the world and cannot be transferred to a different campaign. Do not read the Epilogue."}]),
             res(3, [note("the investigators saved the civilization of the Yithians"),
                     {"text": "The Earth is saved, and the investigators win the campaign… but they have reshaped the world and cannot be transferred to a different campaign. Do not read the Epilogue."}]),
             res(4, [{"text": "Also read if no resolution was reached."}, note("the fabric of time is unwoven"),
                     {"text": "Each investigator is driven *insane*.", "ops": [{"op": "inv", "all": True, "field": "status", "value": "insane"}]},
                     {"text": "The investigators lose the campaign."}]),
             res(5, [note("the investigators turned back time"),
                     {"text": "Each location attached to the Relic of Ages with Victory X is added to the victory display."},
                     xp(), {"text": "Proceed to the Epilogue."}], "epilogue"),
         ]},

        {"key": "epilogue", "match": "Epilogue", "title": "Epilogue", "decided_after": "aeons",
         "play": [{"entry": entry("Epilogue", "There is only one way to stop all of this"), "if": "the investigators turned back time", "why": "the investigators turned back time"}],
         "outcomes": [{"id": "done", "title": "Epilogue read", "steps": [{"text": "Proceed to Scenario IX: Turn Back Time."}], "next": "tbt"}]},

        {"key": "tbt", "match": "Turn Back Time", "title": "IX: Turn Back Time", "decided_after": "epilogue",
         "play": [
             {"entry": entry("Intro 1", "You stand in front of the main temple"), "if": "the investigators were forced to wait for additional supplies", "why": "you were forced to wait for additional supplies"},
             {"entry": entry("Intro 2", "You stand near the main temple"), "if": "the investigators cleared a path to the Eztli ruins", "why": "you cleared a path to the Eztli ruins"}],
         "setup": [
             {"text": "In your Campaign Log, cross off all entries after the first three entries: they have been undone by your actions (do this on the Log page)."},
             {"id": "elder-thing", "text": "Add 1 [elder thing] token to the chaos bag, for the remainder of the campaign.", "ops": [{"op": "chaos", "token": "elder_thing", "delta": 1}]}],
         "outcomes": [
             {"id": "r0", "title": "No resolution", "entry": {"label": ["If no resolution was reached"]}, "steps": [
                 note("the fabric of time is unwoven"),
                 {"text": "Each investigator is driven *insane*.", "ops": [{"op": "inv", "all": True, "field": "status", "value": "insane"}]},
                 {"text": "The investigators lose the campaign."}]},
             res(1, [note("the investigators sealed the Relic of Ages forever"), xp(), {"text": "The investigators win the campaign!"}]),
         ]},
    ],
}

out = Path("campaign_rules/the_forgotten_age.json")
out.write_text(json.dumps(rules, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
print("wrote", out, sum(len(s.get("outcomes", [])) for s in rules["scenarios"]), "outcomes")
