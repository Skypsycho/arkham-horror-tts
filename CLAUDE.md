# Arkham Horror TTS - Campaign Guide Audio Generator

## What This Project Does
A web app that extracts read-aloud narrative text from Arkham Horror LCG campaign guide PDFs and converts them to speech audio files using ElevenLabs TTS API. Includes a library to organize, browse, and play the generated audio, plus ArkhamDB integration for importing agenda/act card text.

## Tech Stack
- **Backend**: Python 3 + Flask (`app.py`)
- **Frontend**: Single-page HTML/CSS/JS (`templates/index.html`)
- **PDF Extraction**: pdfplumber (`extract.py`)
- **TTS**: ElevenLabs API (`generate.py`)
- **CLI**: `arkham_tts.py` (extract/generate commands, also works standalone)

## Project Structure
```
app.py                  - Flask web app (main entry point)
auth.py                 - Login: one owner + guest accounts (listen/read only), setup token, sessions, lockout, set-password CLI
extract.py              - PDF extraction logic (font-based italic text detection)
generate.py             - ElevenLabs TTS generation (supports model selection)
arkham_tts.py           - CLI entry point (extract / generate / voices / merge)
merge.py                - Merge a fresh extraction into an existing, user-edited campaign
covers.py               - Renders a strip of a guide's first page (cover art) for the sidebar row
investigators.py        - Investigator list from ArkhamDB (originals + versions of another class or with new art) + square portrait crops of the card art
companion.py            - Campaign companion state: playthroughs (one per group) and their Campaign Log operations
campaign_rules/         - Per-campaign companion rules (<campaign_id>.json): what each resolution records, which passage to read, setup changes
templates/index.html    - Full UI (single file, inline CSS/JS)
templates/login.html    - Login / first-run account setup page
data/                   - Campaign JSON files (extracted sections)
data/_arkhamdb_packs.json - Cached ArkhamDB pack list (with cycle grouping)
data/_progress.json     - Playthroughs per campaign (Campaign Log, chaos bag, investigators, Scarlet Keys map) shared by every device
data/_auth.json         - Login account (username, password hash), guest accounts, session secret — never commit
data/_arkhamdb_investigators.json - Cached investigator list (refreshed weekly; a stale copy is used when ArkhamDB is down)
data/_portraits/        - Investigator portraits `<code>-r<PORTRAIT_REV>.jpg` (256px squares cropped from the ArkhamDB card image)
data/_covers/           - Cover strips per campaign (`<id>-r<COVER_REV>.jpg`), re-rendered from the PDF in uploads/
audio/                  - Generated audio files in human-readable paths (<Campaign>/<Scenario>/<Entry>.ext)
uploads/                - Temporarily stored PDFs uploaded via web UI
settings.json           - ElevenLabs API key, voice ID, model ID
requirements.txt        - Python dependencies (flask, pdfplumber, elevenlabs)
requirements-dev.txt    - Adds pytest
tests/                  - pytest suite (see Tests below); tests/fixtures/ holds saved ArkhamDB responses
static/                 - Served by Flask at /static/: cthulhu-profile.png (selected-campaign head art), cthulhu-arms.svg (its tentacles), fonts/arkham-icons.woff (ArkhamDB's icon font: chaos token symbols)
tools/build_carcosa_rules.py - Generates campaign_rules/the_path_to_carcosa.json (its resolutions repeat the same token/VIP/tally steps)
tools/build_forgotten_age_rules.py - Generates campaign_rules/the_forgotten_age.json (supplies, Yig's Fury, Harbinger steps)
tools/build_scarlet_keys_rules.py - Generates campaign_rules/the_scarlet_keys.json (Keys, time, trust/secrecy swaps, unlocks, status reports, the finale's vote)
tools/draft_effects.py  - Prints each resolution's "Æ" instruction bullets from a guide PDF: the starting point for a campaign_rules file
tools/cthulhu_svg.py    - Generates static/cthulhu-arms.svg (tapered tentacles with suckers and curls)
tools/cutout_checkerboard.py - Removes a baked-in "transparency" checkerboard from generated art → real transparent PNG
tools/art_src/          - Original head art (front + profile) the static PNG was cut from
run.bat                 - Windows launcher
Dockerfile              - Production image (waitress, code + campaign_rules/; data at /storage)
docker-compose.yml      - Synology Container Manager project: app on :8090 + Watchtower updater
constraints.txt         - Pinned versions used by the image and CI
.github/workflows/docker.yml - On push to main: fast tests, then build + push ghcr.io/skypsycho/arkham-horror-tts
CLAUDE.md               - This file (project context for Claude Code)
```

## Key Architecture Decisions

### PDF Extraction (`extract.py`)
- Uses font analysis: ArnoPro-Italic (size 9) = read-aloud narrative, ArnoPro-Bold = labels, Teutonic = headers
- Teutonic size >= 16 = scenario headers (Scenario, Part, Interlude, Codex, Prologue, Epilogue, Design Notes)
- Teutonic size 12-15 = sub-headers (Codex entries), treated as bold/label blocks in `_extract_page_blocks`
- Two-column PDF layouts: blocks processed in native pdfplumber order (NOT sorted by Y-position — sorting interleaves columns)
- Scenario headers pre-scanned from Teutonic font chars (`_prescan_scenarios` → page → [(name, (x0, top))] in reading order; a page can hold two, e.g. Forgotten Age p37: Epilogue + Secret Scenario IX), then blocks processed page-by-page. Each block goes to the last header it doesn't precede (or the previous scenario). Also "Status Reports" (Scarlet Keys)
- Scarlet Keys case-file titles: "File #11–B: Dead Heat" in a typewriter face ≥12pt at the top of the page (`_file_header`; some are set on a slant, so chars are sorted by x; p56's letter "Y" is Teutonic inside the title). Every file, scenario or side story, is its own scenario. Typewriter ≥12pt is `header` style
- Page 1 is processed if it contains narrative blocks (e.g., Night of the Zealot intro); otherwise skipped (cover page)
- "Ungrouped" entries (narrative before the first detected scenario): the first is the "Campaign Intro" (every guide has exactly one); unlabeled ones on later pages are italic flavor on the rules pages (Scarlet Keys' "A decoy marks…") and are dropped; the rest are reassigned to the first real scenario
- Resolution pages after Codex pages auto-associate back to parent scenario via `last_main_scenario` tracking
- Design Notes pages: scenario switch is skipped so resolutions sharing the page are still captured; narrative below the Design Notes header in its own column is an epigraph and skipped (Dunwich "Mis’ Corey", Scarlet Keys House of Leaves quote)
- Gap absorption: consecutive non-narrative `regular` runs under 30 chars between narrative runs are merged (handles inline title references like "The King in Yellow"). Only `regular` gaps absorbed — `bold` gaps always break narrative since they're labels/headers
- Spatial checks: style runs are split when text jumps columns (`COLUMN_JUMP`), and narrative runs are only merged when on the same/next line (`MAX_LINE_GAP`). Stops card subtitles like "(Repossess the Past)" or campaign-log phrases gluing onto narrative elsewhere on the page
- Header position: `_prescan_scenarios` also returns each header's (x0, top). On a page whose header starts in the right column or mid-column, blocks before it (earlier column, or above it in the same column) stay with the previous scenario (`_precedes_header`) — e.g. a resolution in the left column of an Interlude's first page
- Page-break continuations: an unlabeled narrative block starting lowercase is appended to the latest entry in the scenario that ends mid-sentence
- "continue reading": when regular text between two narrative blocks says "continue reading" (Brethren Codex entries), the second half is labeled "<label> (cont.)"
- Unlabeled intros: narrative before the first header → "Campaign Intro"; the first unlabeled entry by reading position in a scenario → "Intro" (or "Prologue"/"Epilogue"); skipped for Codex groups
- Scarlet Keys dossiers (`_extract_dossiers` / `_dossier_text`): pages saying "You may read this dossier at any time" have an 8pt typewriter sidebar; it becomes the file's first entry (`label` `dossier`, subgroup `Dossier`), one paragraph per field (`Subject Class:`, `2.` sightings…). The black redaction bars are images drawn over text that is still in the PDF: the page is rendered with pypdfium2 and a character whose box is ≥85% near-black becomes `█` (one per character, so the length survives; spaces/punctuation between bars are filled in). 15 of the 26 files have one (story files like 14–C don't); 44–O and 55–X share theirs. Special Delivery's profile hides a note from the designer — never read the text under the bars
- `_cut_trailing_rules_text`: truncates narrative at "… is a campaign for Arkham Horror", "Check Campaign Log", "Congratulations on completing" (rules text sharing an italic text box)
- AnkeCalligraphicFG (handwriting font for journal dates, Forgotten Age) is treated as narrative (`journal` style); so is WolgastScript at body size (8–11pt: Daniel's margin notes and wall writing in Carcosa; larger sizes are Campaign Log decorations). Runs next to a `journal` run may be up to `MAX_JOURNAL_GAP` apart (handwriting is set off by a blank line); `*` scribble marks are dropped. Scarlet Keys: letters typed in AnotherTypewriter 9pt inside the read-aloud text, and the signature font, are `journal` too; the 8pt typewriter text is the dossier sidebars (not narrative; extracted separately, see dossiers above)
- Short passages: narrative blocks of 40–99 chars are kept only directly after their own label (`short` flag; Carcosa Dream 13, Dunwich Essex Resolution 2); otherwise `MIN_BLOCK_LENGTH` (100) applies. Blocks entirely in parentheses are dropped (bold-italic notes inside labels like `Resolution 2 (each defeated investigator…):`)
- Bold inside a sentence: a short bold run without a colon followed by narrative that continues the sentence (lowercase/punctuation) is absorbed (`“…this isn’t Dream 1,” you say.`)
- Campaign Log conditions in italic are not narrative: a block starting `If ` that ends in `:` or is followed by regular text starting with `,`/`:` (`is_condition`); a new-line `If …` run is not merged into the narrative above, and a trailing `.If …` sentence inside the same run is cut. A short regular gap followed by a `(`-italic card subtitle is not absorbed (`Remove Relic of Ages (Forestalling the Future)`)
- Column continuation (`_merge_column_continuations`, after reading): an unlabeled passage that is the first block of a column is joined to the passage whose last block is the last block of the previous column (same page's left column, or the previous page's right column), same scenario. Phantom of Truth Intro 1. Runs after reading because the PDF can list the right column first. An unlabeled passage starting lowercase joins a mid-sentence passage ending in the previous column even if it isn't first in its column (a dossier box above it, Quid Pro Quo)
- Passage flow while reading: a passage continues down its column, into the next column, or onto the next page's left column; a narrative block anywhere else (earlier column, or skipping a column) closes the pending passage so the continuation pass can pair the pieces. Dogs of War p38–40: four intros each run on into the next column/page and the PDF lists the right column first
- A short roman run opening a column, followed by italic that carries on its sentence, is part of the passage ("tooth and nail" + "to prevent it…")
- Short regular gaps containing "Campaign Log"/"record" are never absorbed ("In your Campaign Log, record <italic key>"); italics inside "(…)" right after regular text ending "(" are Campaign Log key lists, not narrative
- Auto-subgrouping via `_auto_subgroup()`: Resolutions, Intros, Parts, Codex Entries, Armitage's Fate
- Filters via `_looks_like_non_narrative()`: encounter set lists, game state conditions, strategy tips, notes, campaign log instructions
- Entries sorted within scenarios by `_entry_sort_key()`: intros first, then parts, then no-resolution/investigator defeat, then resolutions; other numbered passages ("Dream 1…13", "Cast a Light 1…7") by number, placed at the page where their section starts
- `_make_labels_unique`: two passages with one label in a scenario would share an audio file. Variants ending in a vote get the voter's name (`The Trial 1 (Thorne, if none of the above are true)`), others get " (2)". Slugs (cut at 60 chars) are made unique too

### Re-extraction merge (`merge.py`, `arkham_tts.py merge <campaign_id> [--pdf] [--apply]`)
- Lets extractor improvements reach an existing library without losing edits. Dry run by default; `--apply` backs up to `data/_backups/<id>-<timestamp>.json` first
- Matches old ↔ new entries by shared 6-word shingles (greedy one-to-one by overlap); extracted scenarios map to library scenarios by majority of matched entries, so renamed scenarios still match
- Label changes only for generic "Entry N" labels, and only when the old text corresponds to the new entry. Text changes only when one text contains the other (≥90% shingles) — otherwise treated as hand-edited
- Entries with audio on disk: text and scenario never changed (reported instead); labels may still upgrade
- Moves entries to the scenario the extractor now assigns, except audio entries and the only entry of a group (likely deliberate grouping)
- Removes old fragments now contained in a merged entry (no audio only); adds new passages after their extraction-order predecessor; never touches ArkhamDB card entries (Deck subgroups / page 0); unmatched entries are reported, not deleted
- Also in the web UI: Edit mode toolbar → "⟳ Update from guide" (only for campaigns from the FFG catalog, `has_guide` in `/api/library`) → `POST /api/campaign/<id>/merge-extraction` previews; `{"apply": true}` backs up and saves. Downloads the guide PDF to `uploads/` if missing (`_ensure_guide_pdf`). This is how to apply extractor fixes on the NAS (no SSH). Reading a guide takes ~30 s on the PC (Scarlet Keys) and longer on the NAS, past the DSM reverse proxy's 60 s timeout, so it runs in a thread (`_start_job`, shared with `/api/ffg-download` and `/api/extract`): the request waits `JOB_WAIT` (20 s), then answers 202 `{job_id}` and the page polls `GET /api/job/<job_id>` (`followJob` in the frontend). Apply sends the preview's `job_id` and reuses its extraction (no second read)
- Note: `/api/ffg-download` still **overwrites** the campaign file — use merge for an existing campaign

### Entry Label Detection (`_detect_entry_label`)
- Three-tier matching on bold text blocks:
  1. Known patterns with colon (Resolution X:, Part X:, Intro X:, Codex X:, etc.) — uses LAST match (handles concatenated labels like "Armitage's Fate 2.Armitage's Fate 1:")
  2. Known patterns without colon — uses FIRST match (handles "Resolution 2 (read Investigator Defeat first!):" where Investigator Defeat appears later)
  3. Generic fallback: any bold text ending with `:` becomes a label if under 50 chars and doesn't start with game-mechanics verbs (Proceed, Check, Setup, etc.)
- Generic fallback catches campaign-specific labels like "Reality's Shadow 1:", "Sebastien's Information:", "Daniel Was Possessed:", "Lola's Prologue:"
- Checked before the tiers: `If <Name> is not listed under "...:"` (Dunwich Interlude II survivors) → label `<Name>`
- Generic labels: a reference glued in front is dropped (`Dream 8.Dream 11:` → `Dream 11`, `embark.Special Delivery 2:` → `Special Delivery 2`); labels starting with a digit are table rows (`4 investigators:`), not sections
- `_join_label_runs`: a bold label with words in other fonts is one label when it ends in ":" (trait names in bold italic: "Read only if an investigator has the *Criminal* trait:"; a roman ":" up to a line below: "Strange Architecture 2" + ":"). `_join_sub_header_line`: a Teutonic sub-header with a bold symbol or roman colon inside ("Codex" "Φ" ":" "Servant of Flame")
- A numbered bold label without a colon is a label when its passage starts on the same line ("Strange Architecture 3 As you navigate…"), or on the next line when glued to a reference ("Skip to The Bomoh 4.The Bomoh 3")
- References are not labels: a bold label without a colon right after regular text ending in `go/proceed/skip/continue… to` or `read` is ignored (`Go to Resolution 2.`)
- An italic or bold-italic `If <condition>` followed by a bold `:` is turned into a bold `If …:` label (Brethren, Queen of Ash codex: `Codex Phi: Servant of Flame (if David Renfield is the harbinger of Elokoss)`)
- Conditional variants: an unlabeled passage right after regular text ending `If <condition>:` inside a labeled section gets `<section label> (if <condition>)` (Doom of Eztli: `Investigator Defeat (if there are four or more tally marks under “Yig’s Fury”)`). Same for a bold `If …:` / `Read only if …:` (also the guide's typo "Ready only if") / `No matter what:` right above a passage, and for a passage that itself starts with an italic `If <condition>: ` (the condition is cut from the text: the Congress of the Keys votes)
- The section is looked up by reading position (`section_marks` + `section_at`), filled for each page in a pre-pass before its blocks are read, because the PDF can list a conditional ahead of the label above it (Congress p59 right column, trait boxes). Headers and Teutonic sub-headers end a section

### Campaign companion (`companion.py`, `campaign_rules/`)
- **Playthrough** = one group's run of one campaign: group name, difficulty, investigators (player, name, unspent `xp`, `earned`, physical/mental trauma, story assets text, status killed/insane), Campaign Notes (`{text, crossed, scenario}`), named `lists`, `counters`, `chaos` bag `{token: n}` (tokens in `companion.TOKENS`), `scenarios` played `[{key, resolution}]`, `next` (scenario key the last record pointed to), Scarlet Keys `visited`/`time`/`time_marks` (`{letter: box}`: Θ, ψ, δ written under Time Passed)/`keys` (`{Key: bearer}`)/`stolen` (`{Key: bearer before status report ζ}`), `free_notes`, `history` + `undo`. Stored in `data/_progress.json` as `{campaign_id: {"playthroughs": [...]}}`; the first format (`{visited, time}` per campaign) is read as a first playthrough "Group 1"
- Changed only through operations (`apply_op`: note on/crossed/off, list, counter, chaos, chaos_bag, inv (one `idx` or `all` living investigators; an `xp` delta also adds to `earned` unless `spend`; `assets` with `append` adds a line once), inv_add (at most 4 not killed/insane — a replacement fits beside the killed — and 12 listed)/inv_remove, supply (`{idx|all, item, delta|value}` → investigator `supplies: {item: n}`), scenario, next, visit, time (`value` or `delta`), time_mark (`{letter, offset}` from the current time, capped at box 35, or `{letter, box}`), key (`{key, bearer, steal?}`; a bearer set without `steal` forgets that it was stolen), keys_return, group, difficulty, free_notes), applied as an all-or-nothing batch under `progress_lock`. A batch sent with `record: {title}` is undoable (snapshot in `undo`, `UNDO_DEPTH` 30); plain Log edits are not
- **Investigators and portraits** (`investigators.py`): `GET /api/investigators` lists each original plus the versions (parallel `alternate_of`, alternate art `duplicate_of`, later releases: 2026 Core Set, starter decks `60xxx`; Revised Core reprints `REPRINT_PACKS` never) that are of a different class (always shown: Carolyn Fern Seeker, Agatha Crane Mystic) or have different art. Art is compared on the portraits (`visible` / `art_difference`: 16×16 grey, mean difference under `ART_SAME_BELOW` 25 = same painting; many parallels reuse the original art); a same-class version stays hidden until both portraits are fetched (the warm-up fetches those first; the picker reloads the list each time it opens). `version` labels them when a name has several ("Parallel · By the Book", "Carolyn Fern (starter deck)", class or health/sanity for two in one box: Agatha Crane, Hank Samson); `original` (first release) is what a typed name stands for. Sorted by faction, name, original first. Bump `LIST_REV` after changing `investigators_from_cards` so saved lists are rebuilt. The first request starts a background thread that crops every missing portrait (`_warm_portraits`). `GET /api/investigator/<code>/portrait.jpg` crops the left-hand art of the card front to a square once (`_upright` turns the card so the light text box is on the right: upright cards are stored turned either way); downloads go one at a time with retries, and a request waiting over 3 s answers 503 + Retry-After (the page retries, `portraitRetry`) so picker requests don't hold all 8 waitress threads; bump `PORTRAIT_REV` after changing the crop. Each playthrough investigator stores the card `code`; the new-group form and each Log card have a round portrait button that opens the picker (`pickInvestigator`: search, faction filter, grid; the group's other picks dimmed). Typing a name that matches an investigator picks it; logs from before portraits match by name (`portraitHtml`). Faction colours on the portrait border. On the Log cards the name shrinks to fit its box (`fitNameInput`: measured on a canvas with the input's font, again after `document.fonts.ready` and on resize; Chrome's datalist arrow is hidden because it eats the room), the × sits in the card's corner, and the player has a highlighted line with an icon at the top of the card
- **Chaos tokens** are drawn as round coins (`tokenPill`): numbers as text, symbols as glyphs of the ArkhamDB icon font (`TOKEN_GLYPHS`: skull k, cultist l, tablet q, elder thing n, auto-fail m, elder sign o, bless v, curse w, frost x), coloured per token (`.tok-*`). Used in the Log's chaos bag, `[token]` pills in rules texts and record summaries
- Deleting a playthrough or its campaign writes `data/_backups/playthroughs-<id>-<timestamp>.json` first
- The active playthrough is chosen per device (localStorage `playthrough|<campaign>`, default: most recently updated). `/api/campaign/<id>/progress` (Scarlet Keys map) takes `pt` and creates "Group 1" when none exists
- **Rules files** `campaign_rules/<campaign_id>.json` (The Dunwich Legacy, Night of the Zealot, Brethren of Ash, The Path to Carcosa, The Forgotten Age, The Scarlet Keys; Carcosa's, Forgotten Age's and Scarlet Keys' are generated by `tools/build_*_rules.py`: edit the script, not the JSON), `supplies` (`items` with costs, `points` per phase for 1–4 investigators: shown on the Log page): `difficulties` (starting bags), `lists`, `counters`, `scenarios[]` with `key`, `match` (substring of the library scenario name; make it specific enough not to hit a codex group: `"II: Smoke and Mirrors"`, not `"Smoke and Mirrors"`), `title`, `hidden` (not listed in the Log's scenario checklist: a codex group that only needs `decided_after`), `decided_after` (scenario keys that must be played before the log picks passages there, also for automatic "If …" matching), `play` (passage + condition: "Read this" / "Skip"; with `who: {has|lacks: supply}` or `{asset: text}` the badge names the investigators who read it: "Read: Ursula Downs"), `cards` (card versions left out of the deck when their condition fails), `setup` (reminders shown above the intro when their condition holds; `ops`/`by_difficulty` give an "Add to the chaos bag" button, `text_by_difficulty` shows only the line for the playthrough's difficulty), `outcomes` (one per resolution/choice: `entry` matcher, `steps`, `next`, `completes: false` for passages that don't finish the scenario)
- `play` rules may have `undecided` (a condition: while it holds, no badge; e.g. Intro 3/4 of the Scarlet Keys prologue when there's more than one investigator). Templates in setup texts: `{list:k}`, `{counter:k}`, `{keys}` (Keys and bearers), `{seen_last}` (names you "haven't seen the last of")
- **The Scarlet Keys** rules file adds: `keys` (the Log's Keys table), `bearers` (characters who can bear a Key), `locked` (`{file code: where}`: map rows show 🔒 until a value containing the code is in the `unlocked` list), `locations` (`{city: file code}`, the Campaign Log's world map: Go to location; several cities can share a file, e.g. 14–C), `extra_notes` (notes recorded by side stories outside the guide: Abarran), `trial` (finale vote: `sections[]` of `{name, members, variants[{entry, if, votes: {member: yea|nay|abstain|silent}, ask?}]}`; the first variant whose condition holds is read, one with `ask` stays open until answered in the vote box (Desi's card, remembered per device); the tally picks The Trial 2–7 (`skip_to_6`, 3+ silent → 7, yeas ≥ nays → 2, `overthrow`/`join` members all nay → 3/4 as options beside 5). Steps `key_pick` (`{key, others?}`: radio of investigators + others), `key_steal` (status report ζ: stolen Keys + thief); op field `delta_counter` adds a counter's value (wrong leads). Conditions `time`, `since: [letter, op, n]`, `reached: letter`, `investigators`, `keys`, `investigator_keys`, `thief`, `stolen`, `trial`, `trial_open`; `compare` also counts `{notes: [text | {crossed: text}]}` (The Great Work, Infernal Machinery, the Epilogue's Foundation Trust vs Cell Deception). Status reports are outcomes of the hidden `status` scenario: the status report dialog has a Record button. Recording a map file marks it visited; marking time past a letter offers its status report
- Entry matchers: `{"label": [...], "starts": "…"}`: a label equal to / starting with one of the labels, or text starting with `starts` (labels differ between extractions and renames; text rarely does). `tests/test_companion.py::test_rules_find_their_passages` (pdf) checks each matcher hits exactly one entry of a fresh extraction
- Steps: `text` (guide wording, `*italic*`, `[tablet]` token pills), `ops`, `if` (unchecked + "Doesn't apply" when false), `ask` (a question, unchecked by default), `xp: {bonus, per?}` (Victory X input; `per` labels a second count added to it, "Enemies beneath the act"), `choose: [{label, ops}]` (pick one: the harbinger of Elokoss, which enemy was drawn), `pick` (names for a list), `counter_input` (sets a counter), `counter_add` (adds to a running tally: Chasing the Stranger), `pick_inv` (per investigator: `delta`, `value`, `append`/`remove` a story-card line, `supply`, or several at once as `each: [...]`; `max`; `preselect: {has|lacks|asset}` ticks matching investigators), `supply_cross: {item, per_investigator|total, short}` (cross off supplies, prefilled; reports the shortfall: Low on Rations / Out of Gas), `note_input: {prefix}` (a note with free text in parentheses: "the jungle watches (…)"), `by_difficulty` (ops for the playthrough's difficulty). A step whose `if` fails is shown as "Doesn't apply" and not recorded. Steps with none of these are reminders
- Conditions: a string = that note is recorded and not crossed out; `{not}`, `{any}`, `{all}`, `{listed: [list, name]}`, `{count: [list|counter, op, n]}`, `{done: key}`, `{resolution: [key, [labels]]}`, `{difficulty: [...]}`, `{compare: [a, op, b]}` (counters/lists/numbers: Doubt vs Conviction), `{sum: [[keys], op, n]}`, `{investigator: name}` (one of the group's investigators, e.g. Lola Hayes), `{supply: item}` (a living investigator has it), `{asset: text}` (in someone's story cards: Poisoned), `{chaos: [token, op, n]}`; `compare` also takes `chaos:<token>`. `test_rules_file_is_consistent` fails on a condition naming a note no step records (typos), unknown keys, lists or counters, and malformed ops
- Card version names are compared without quotes and spaces (`"The Really Bad Ones" (v. I)` = `Search For the Stranger (v.I)` style). Card sides whose variant starts "If …" (ArkhamDB branching backs) are decided automatically when the condition is a note the rules can record (`autoCondition`); "Otherwise" applies when no sibling does. Same for "(if …)" labels
- To add a campaign: run `tools/draft_effects.py` on its guide, check each bullet against the page (two-column pages attribute some bullets to the wrong label), write the rules file, run the tests

### Authentication (`auth.py`)
- **Guest accounts** (owner adds/removes them in Settings → Guest accounts; `GET/POST /api/guests`, `DELETE /api/guests/<name>`; stored in `_auth.json` `guests: [{username, password_hash, session_version}]`): log in on the same page; the session has `role: guest`. `require_login` lets a guest through only to `GUEST_ENDPOINTS` with GET/HEAD (the page, library, campaign, covers, audio, companion = Campaign Log, map progress, investigators/portraits, `/api/settings` reduced to `tentacle_style`, `/api/me`); everything else → 403 JSON (`GUEST_DENIED`) / redirect to `/`. Saving a guest again sets a new password and signs them out; removing one signs them out. `index` renders with `guest` → `<body class="guest">` and `IS_GUEST` in the script: CSS hides Import/Settings tabs, credits, Edit mode, sidebar rename/delete/drag, Record/setup/status-report record buttons, map reset and time +/−; the Log is read-only (inputs readOnly/disabled, edit buttons hidden); `ptOps`, `saveProgress`, `setTime`, `markVisitedFromEntry`, `saveText`, `loadCredits`, `resumeBulkJob` do nothing. A guest still picks which playthrough to view (per device) and plays audio. Tests can act as a guest with `AUTH_DISABLED` + `AUTH_ROLE = "guest"`
- The owner: one account. Every route requires login except `/login`, `/setup`, `/logout`, `/static/*`, `/banner.jpg`, `/background.jpg`; `/api/*` → 401 JSON, pages → redirect to `/login?next=…`
- No account yet → everything redirects to `/setup`, which needs the one-time token printed in the server console (safe even if the instance is already public)
- `python arkham_tts.py set-password` creates/resets the account; changing the password bumps `session_version`, signing out all sessions
- Passwords hashed with werkzeug; sessions are permanent cookies (30 days, HttpOnly, SameSite=Lax); 5 failed logins per IP → 15 min lockout
- Env: `ARKHAM_SECURE_COOKIES` = `auto` (default: Secure cookie when the request is HTTPS) / `1` / `0`; `ARKHAM_TRUST_PROXY=1` (take client IP from X-Forwarded-For behind a reverse proxy, needed for the lockout)
- `GET /api/settings` never returns the ElevenLabs key — only `api_key_set` and `api_key_hint` (last 4 chars); `PUT` with a blank key keeps the saved one
- Frontend wraps `fetch`: any 401 sends the page to `/login`. "Log out" sits next to the credits indicator
- Tests set `app.config["AUTH_DISABLED"] = True` to bypass login (`tests/test_arkhamdb_import.py`); `tests/test_auth.py` covers the login rules

### Web App (`app.py`)
- Campaign data stored as JSON arrays of scenario objects in `data/`
- Campaign metadata (display names, sort order) stored in `data/_campaign_meta.json`. Without a custom name a campaign shows `_default_campaign_name`: the FFG catalog name, else the id in title case with small words lowercase ("The Path to Carcosa"). Audio folders still use the id's `.title()` form, so names never move audio
- `_migrate_scenario_names` (on load): a scenario still called "Ungrouped" (older extractions) is renamed "Campaign Intro" and saved; audio paths are stored per entry, so nothing moves
- Files starting with `_` in data/ are skipped (cache files); non-list JSON also skipped
- FFG campaign guide catalog (`FFG_CAMPAIGN_GUIDES`): auto-download PDFs from Fantasy Flight Games CDN via `/api/ffg-download`
- Audio organized as `audio/<Campaign Name>/<Scenario Name>/<[Subgroup - ]Display Label>.<ext>` (human-readable paths)
- Legacy audio paths (`audio/<campaign_id>/<scenario_folder>/<label>.mp3`) auto-migrated on first load
- Each entry stores `audio_file` field with relative path from audio dir (supports mp3/wav/m4a/ogg)
- Delete operations accept optional `keep_audio` flag to preserve audio files on disk for reuse
- Entries can have audio attached via file upload (attach-audio endpoint) instead of TTS generation
- Settings in `settings.json` (API key, voice ID, model ID)
- TTS model is configurable in Settings (supports eleven_v4, eleven_v4_turbo, eleven_v3, eleven_multilingual_v2, etc.)
- Background thread for bulk TTS generation with job status polling. `POST /api/generate/<id>` takes an optional scope (`scenario_idx`, + `subgroup`), only generates entries without audio (and with text), allows one running job per campaign (409 returns the running `job_id`), and saves each result into the file as it is *now* (entry found at its old position or by label + text), so edits made during a job survive
- Single-entry generation/regeneration via `/api/campaign/<id>/generate-entry`
- Redacted text (`█`, Scarlet Keys dossiers): `generate.audio_ext()` → `wav`; `_generate_redacted` asks ElevenLabs for `pcm_24000` per visible stretch (with `previous_text`/`next_text` for flow, retried without them for models that refuse), puts `static_noise()` (local band-limited noise + crackle, 0.05 s per hidden character, 0.4–3 s) between them and writes a WAV with the stdlib `wave` module (no mp3 encoder in the image). `█` isn't sent, so it costs no characters (`ttsChars()` in the frontend leaves it out of counts)
- Entry metadata: `generated_at` timestamp and `generated_model` saved per entry on generation
- Credits indicator via ElevenLabs `/v1/user/subscription` endpoint (requires `user_read` API key permission)

### Frontend (`templates/index.html`)
- Three tabs: Library, Import, Settings (only the active one is shown; Import and Settings scroll as a whole with their sections in a centred column); an "i" button after them opens the help dialog (`#helpDialog`, native `<dialog>`). Update its text when the UI changes
- **Library tab**: campaign sidebar (renameable, reorderable via drag-and-drop), scenario groups with collapsible subgroups, entry cards with inline audio player
- **Campaign cover art**: each sidebar row shows a strip of its guide's first page (`covers.py`: 640px wide, vertical centre per guide PDF in `GUIDE_CENTERS`, default 0.52 = the art band of the FFG covers) behind a left-to-right dark gradient (`.has-cover`, `--cover` set per row from `cover` in `/api/library`). The same strip sits behind the scenario panel's toolbar (`.library-toolbar.has-cover`, set in `buildLibraryToolbar`); 1200px wide so it stays sharp there. Rendered on import (`/api/ffg-download`, `/api/extract`, which records the PDF name as `pdf` in `_campaign_meta.json`) or on first request of `/api/campaign/<id>/cover.jpg` when the PDF is in `uploads/` (so existing NAS campaigns get one without re-importing). Night of the Zealot's guide has no cover art: its strip is the teal Arkham Horror banner of page 1. Bump `COVER_REV` after changing a crop so saved covers are re-rendered
- **Campaigns**: renameable (pencil icon), drag-and-drop reordering, deleteable; display names and order stored in `_campaign_meta.json`. The sidebar shows names only; the audio count is in the library toolbar
- **Selected campaign marker**: the active row (70px tall) shows the painted side-view Cthulhu head (`static/cthulhu-profile.png`) emerging from the left edge (1.5× the row height with the crown and eyes in view, shoulders cut off below, ~35% past the left edge), with pulsing eye glows (positions are % of the image in `CTHULHU_ART`) and seven tentacle arms (the last two reach to the row's right end and close around the name) inlined from `static/cthulhu-arms.svg` (drawn for 260×70; `preserveAspectRatio="none"` + `width: 100%` stretch them when the sidebar is narrower, e.g. 210px on the tablet). Everything is clipped to the row (`.cthulhu-mark { overflow: hidden }`). Entrance animation (head rises, arms grow) plays only when switching campaigns (`no-grow` class on re-render); honours `prefers-reduced-motion`. To change the arms edit `ARMS` in `tools/cthulhu_svg.py` and run it; to re-cut art run `tools/cutout_checkerboard.py <src> static/cthulhu-profile.png`
- **Map campaigns (The Scarlet Keys)**: when ≥5 groups are named `File #NN–X…` (`FILE_RE`, `isMapCampaign`), Play mode shows `renderMapList` instead of the scenario list: the Time passed track (`TIME_TRACK`: 35 boxes, each numbered above (`.tt-num`; only 1, 5, 10… when the track is under 640px wide, a container query), status report letters at 7 α, 10 ε, 15 β, 20 ζ, 24 γ, 35 Ω; filling one opens `showStatusReports`), filter All / Scenarios / Story (`fileKind`: scenario = has Resolutions or act/agenda cards; `(Prologue)` / `(Finale)` from the title), Go to file (dropdown of every file by number, ✓ visited / 🔒 locked: `mapFileOptions`), Go to location (dropdown of the map's cities → their file, from the rules' `locations`: `mapLocationOptions`; only when the campaign's rules have them), then Start / Destinations (sorted by file number) / Status reports (one button per letter) / Finale / after. Rows: code, title, place (`filePlace`, from the dossier's Last Known Location / Area of Operation / Sanctum Locations / Current Assignment, redactions left out), kind, 📁 Dossier (`openDossier`, a `showDialog` dialog), visited ✓. Inside a file: "‹ Map" instead of Previous/Next, a Visited toggle, the dossier as a collapsible paper card on top (`classifyScenario` leaves the `Dossier` subgroup out). Playing any non-dossier entry of a file marks it visited (`markVisitedFromEntry`). Dossier text renders field labels underlined and `█` runs as black bars (`dossierHtml`, typewriter font Special Elite)
- **Campaign progress**: the map's visited files and time belong to the active playthrough (`campaignProgress` mirrors `companion.pt`); `POST /api/campaign/<id>/progress` sends `pt`
- **Companion in the UI**: toolbar playthrough chip (`playthroughChip` → `openPlaythroughs` dialog: switch, delete, new); mode switch Play / Log / Edit (`viewMode` `log` → `renderLogView`: investigators, notes, chaos bag, lists/counters, scenario checklist, other notes, recorded history + undo). Play mode with rules: played/Next status in the scenario list, "From your Campaign Log" setup box (`buildSetupBox`), `Read this` / `Skip` badges (`entryRule`, `ruleBadge`; sections holding a "Read this" open by themselves), `cardRule` filtering in `buildDeck`, 📜 Record on entries with an outcome and a Record bar at the bottom (`buildRecordBar`; the outcome whose passage applies is highlighted) → `openRecord` dialog → `applyRecord` (ops + `scenario` + `next`, then "Continue to …")
- **Play / Edit modes** (toolbar switch, remembered in localStorage `viewMode`): Edit mode shows the full scenario/subgroup tree with all tools plus a 2-line text preview. Play mode (`renderPlayMode`) shows a list of scenarios; clicking one (`playScenario`) fills the panel with: intro button(s) (ungrouped + `Intros` entries), one big Agenda card and one big Act card, then the other subgroups (Resolutions, Codex…) as collapsible play rows. "‹ Previous" / "Next ›" in the header step to the neighbouring scenario
- **Act/agenda cards**: entries in `* Deck` subgroups labelled `Agenda: Name (Front|Back)` (optionally `– Variant`) are parsed by `parseCard`; `buildDeck` turns them into ordered steps (each card's front, then back). The card shows the current side with play button(s) (one per variant) and "Flip to back" / "Next card", plus ‹ to step back. Position per deck is stored in localStorage (`deckPos|<campaign>|<scenario name>|<Agenda|Act>`); "Reset decks" returns both to the first card. In Edit mode backs are indented under their front with a "↳ flip side" marker
- **Bulk generation (Edit mode)**: "⚡ Generate all (N)" in the library toolbar, and a hover ⚡ on each scenario and subgroup header (shown only when something lacks audio). A confirm modal (`showModal` with confirm text/class) shows entry count, characters and remaining credits. `bulkJob` mirrors the server job; a progress row in the toolbar updates every 2s, re-rendering when an entry finishes unless an input/textarea has focus. `resumeBulkJob` picks up a running job when a campaign is opened (`/api/generate/active/<id>`)
- **Entries**: play/pause toggle button, drag handle, rename (pencil icon), expand/edit text (auto-saves on collapse or click-away), generate/regenerate audio, attach audio file (paperclip icon), info popover (timestamp + model), delete
- **Subgroups**: collapsible (collapsed by default), renameable, deleteable, draggable for reordering within and across scenarios
- **Groups (scenarios)**: renameable, deleteable, draggable for reordering, add-subgroup button — all action icons appear on hover only
- **Drag-and-drop**: entries within/across scenarios and subgroups; subgroup reordering within and across scenarios; scenario reordering; campaign reordering; entries onto scenario/subgroup headers
  - During drag, `body.is-dragging` / `body.is-dragging-scenario` classes disable `pointer-events` on child elements so drag events reach wrapper/header targets
  - After any drop, `is-dragging` cleared and `dragData` nulled BEFORE re-render
  - After mutations, data re-fetched from server (`refreshAndRender()`) — no local state manipulation
- Open/collapsed state of scenarios and subgroups preserved across re-renders via `getOpenState()`
- **Audio player bar**: fixed at bottom, shows current track, progress bar with seek, play/pause, back 10 s (`skipBack`), mute + volume slider (`setVolume`/`toggleMute`, remembered per device in localStorage `volume` / `lastVolume`)
- **Import tab**: FFG campaign guide download (auto-downloads from FFG CDN) or manual PDF upload; ArkhamDB card import with cycle-based accordion pack picker
- **ArkhamDB import**: accordion pack picker grouped by cycle with select-all cycle checkboxes; packs without agenda/act cards filtered out; imported Act/Agenda Deck subgroups auto-positioned before Resolutions
- **Settings tab**: API key, voice ID, TTS model dropdown, save button; Appearance section with the tentacle style (`tentacle_style` in settings.json, saved on change so it applies on every device: `original` / `outline` / `glow` / `pale` / `dim` → `tentacles-<style>` class on body, CSS next to `.campaign-item.dragging`) and a live preview row (`renderTentaclePreview`; its SVG gets its own gradient/filter ids because the sidebar's sit in a hidden tab). Sidebar queries are scoped to `#campaignList .campaign-item` so the preview row isn't counted; Updates section with the "Check for updates now" button (`checkForUpdate` → `POST /api/update-check`, see Deployment)
- **Credits indicator**: below tab buttons, shows remaining characters with color-coded bar and days until reset countdown, refreshes every 60s and after generation
- **Escaping in templates**: `escHtml` for text, `escAttr` for any HTML attribute value (entities: `'` → `&#39;`), `escJs` only for a JavaScript string inside an inline handler (`onclick="f('${escJs(x)}')"`, `playCall`). Don't use `escAttr` in handler code or `escJs` in attributes (it once turned `O'Toole` into `O'Toole` in the Log)
- **Old-browser support (Tabletop Simulator tablet = Chrome 74) — no longer a target** (dropped 2026-12): new code may use modern CSS/JS and isn't tested in Chrome 74. Leftovers from that support: Flex `gap` fallback: `flexGapFallback()` at the top of the script detects it and re-applies gaps as child margins (remembered in `data-gapmargin-*`; only written when the value changes, since clearing and re-setting margins made `transition: all` elements wobble; player-bar text changes are ignored). The header banner sits in an absolutely-filled wrapper so it can't set the header's height. The tablet viewport is ~1024×600: `@media (max-height: 760px)` and `(max-width: 1100px)` compact the Play view so intro + both cards fit without scrolling
- **Custom banner and background**: Banner5.jpg header image, Background.jpg full-page background with semi-transparent UI panels
- **Entry text auto-save**: text saves automatically on collapse or click-away (no Save button needed)
- **Update from guide dialog** (`#mergeDialog`, native `<dialog>` reusing `.help-dialog` styles): fixed height/position because Chrome 74 places a modal dialog once at its opening size and the report arrives later. Change sections first, then "left alone" notes (`MERGE_SECTIONS` / `MERGE_CHANGES`)
- **Confirmation modal**: used for all delete operations (campaigns, groups, subgroups, entries) with "Keep audio files on disk" checkbox (default: checked)

### ArkhamDB Integration
- Packs cached locally at `data/_arkhamdb_packs.json` with cycle name and position
- Packs without agenda/act cards filtered out via hardcoded exclude set (36 packs: investigator expansions, promos, books, starter decks)
- Packs endpoint serves from cache instantly, refreshes in background thread
- After import, Act/Agenda Deck subgroups reordered before Resolutions subgroup in each scenario
- Cards fetched per-pack from `https://arkhamdb.com/api/public/cards/{pack_code}` (60s timeout)
- Agenda/act cards: `flavor` = front read-aloud, `back_flavor` = back read-aloud
- When `back_flavor` is empty, read-aloud text comes from `back_text` HTML (`card_back_choices`): `<i>`/`<em>`, else `<blockquote>`, else a quoted paragraph after a bold "…read the following:" (Lost in Time and Space agendas 1–2). `(page 23)` and italic `If …,` sub-conditions are dropped
- Branching backs: each bold `If …:` / `Otherwise:` section becomes its own entry, a choice shown as one play button on the card side (`Act: Name – <condition> (Back)`, label `…_back_<condition slug>`). Passages under "In either case" / "Regardless…" / "No matter how…" or outside any condition are added to every choice; with a single condition plus shared text an "Otherwise" choice gets the shared text alone (Expose the Anomaly). One condition and nothing shared → one entry with the plain `…_back` label whose display still names the condition, so the button says when to read it (`Agenda: All is One – If the investigators failed to save the students (Back)`); re-import adds the condition to the name of such an entry imported earlier (`relabeled`; label, text and audio unchanged). Only headers starting `If`/`Otherwise` become conditions (instructions like "The investigator entering the Engine Car reads the following" don't); leading sentences and ", that investigator reads the following" are trimmed. `<br>` and `<hr>` both separate sections
- Re-import replaces an older plain `…_back` entry when the side is now split into choices or twin copies (`replaced` in the response); its audio file stays on disk
- Duplicate detection by `label` field before adding entries
- Multi-pack import: frontend loops through selected packs sequentially, shows progress
- Cards matched to existing scenarios by fuzzy encounter_code comparison, with `ENCOUNTER_ALIASES` in `app.py` for sub-encounter sets whose names aren't in the scenario title (e.g. Heart of the Elders: `pillars_of_judgment` → Part 1, `knyan` → Part 2)
- Fallback for unmatched encounter codes: the scenario whose `scenario` card comes last before the card in pack position order (else the pack's only scenario). Campaign expansions hold every scenario, each followed by its cards: `ptcc` vortex/flood → Black Stars Rise, `tcuc` music_of_the_damned/secrets_of_the_universe → In the Clutches of Chaos, `eoec` sub-sets → Ice and Death / The Heart of Madness. ArkhamDB's all-cards endpoint omits these reprints — fetch the pack itself to check
- Cards sharing a name get a suffix (label + display variant) on a side where two or more copies have differing read-aloud text: the encounter set name when the copies come from different sets (Black Stars Rise alternate agenda decks), else the card's `back_name` (Threads of Fate "At the Exhibit" → The Relic's Location / The Brotherhood's Plot; Curtain Call "The Stranger"). Copies without text on that side don't count (Harlan's Curse); identical sides are imported once
- Old campaigns split across multiple packs (e.g., Dunwich: dwl, tmm, tece, bota, uau, wda, litas); newer campaigns have single Campaign Expansion packs (e.g., dwlc)

## Deployment (Synology DS920+)
- Pushing to `main` deploys: GitHub Actions runs `pytest -m "not pdf"`, builds the image (linux/amd64) and pushes `ghcr.io/skypsycho/arkham-horror-tts:latest` (+ `sha-<commit>`). Watchtower (`nicholas-fedor/watchtower` fork; the original is archived) on the NAS polls every 5 min and restarts the container on a new image. A failing test blocks the deploy
- Settings → Updates → "Check for updates now" (`POST /api/update-check`, owner only) skips the 5-minute wait: the app calls Watchtower's HTTP API (`POST $WATCHTOWER_URL/v1/update`, default `http://watchtower:8080`, header `Authorization: Bearer $WATCHTOWER_TOKEN`) from a thread and waits `UPDATE_CHECK_WAIT` (8 s). It answers `{ok, finished}`: `finished: true` = the check ended and nothing new was found; `false` = Watchtower is still pulling/restarting the app (the page then asks for a reload; a network error in the page also means "restarting"). No `WATCHTOWER_TOKEN` → 400; updater unreachable → 502. Needs in `docker-compose.yml`: `WATCHTOWER_URL` + `WATCHTOWER_TOKEN` on `app`, and `WATCHTOWER_HTTP_API_UPDATE`, `WATCHTOWER_HTTP_API_PERIODIC_POLLS` (keeps the 5-minute poll) and `WATCHTOWER_HTTP_API_TOKEN` (same value as the app's token) on `watchtower`. Port 8080 is not published, so only containers of the project reach it. After changing the compose, recreate the project in Container Manager. Tests: `tests/test_update_check.py` (fake updater)
- Container DNS: if the NAS firewall blocks port 53, the container can't resolve `api.elevenlabs.io` (`[Errno -3] Temporary failure in name resolution` on Generate audio). Fix used: `dns: [1.1.1.1, 8.8.8.8]` on `app` plus a DSM firewall rule that allows port 53 (UDP/TCP) from the Docker subnet, above the rule that denies it to everyone else
- SSH is off on the NAS by default; it can be turned on for a short test (Control Panel → Terminal & SNMP) and then off again. Docker commands need `sudo` (e.g. `sudo docker inspect arkham-tts --format '{{.HostConfig.Dns}}'`). Otherwise, to debug, ask the user for the container log (Container Manager → Container → arkham-tts → Log)
- User data lives on the NAS in `/volume1/docker/arkham-tts` (mounted at `/storage`): `data/`, `audio/`, `uploads/`, `settings.json`. The NAS copy is the source of truth; the local copy on the dev PC is a sandbox
- `ARKHAM_STORAGE` sets that location (default: the code folder). App reachable on the LAN at `http://<nas-ip>:8090`; public access via DSM reverse proxy (HTTPS) → `localhost:8090` with `X-Forwarded-For`/`X-Forwarded-Proto` headers
- Rollback: revert the commit and push, or pin `image: …:sha-<commit>` in the compose project
- Changing dependencies: update `constraints.txt` too (the image installs with it)

## Running the App
```bash
pip install -r requirements.txt
python app.py
# Open http://localhost:5000
```

On Windows: double-click `run.bat`

## Tests
```bash
pip install -r requirements-dev.txt
python -m pytest            # everything (~25s)
python -m pytest -m "not pdf"   # fast unit + ArkhamDB tests only
```
- `tests/test_extract_units.py` — extract.py helpers (labels, filters, header position, sort order)
- `tests/test_extract_guides.py` (`pdf` marker) — runs extraction on the real guides in `uploads/` (or `$ARKHAM_PDF_DIR`); skipped if a PDF is missing. Pins verified behaviors per campaign; unlabeled counts are upper bounds — tighten them when extraction improves
- `tests/test_arkhamdb_import.py` — import endpoint with saved pack responses in `tests/fixtures/` (no network): aliases, twins, backs without italics, branching backs → choices, replacing merged entries
- `tests/test_auth.py` — login, setup token, lockout, logout, API key never returned; guests: owner manages them, guest can only listen/read (every write → 403), signed out when removed or password changes, lockout applies
- `tests/test_generate_bulk.py` — bulk generation scope, skipping, edits during a job, one job per campaign (fake TTS)
- `tests/test_merge_endpoint.py` — Update from guide endpoint (preview, apply + backup, non-catalog campaigns, slow guide → job + polling, Apply reuses the extraction, slow import → job)
- `tests/test_covers.py` — cover strips: render on request / on upload, library URL, cleanup on delete, crop centre
- `tests/test_library_names.py` — default campaign names, custom name wins, "Ungrouped" → "Campaign Intro"
- `tests/test_merge.py` — merge rules on synthetic campaigns (edits/audio/cards protected, moves, fragments, additions)
- `tests/test_generate_redacted.py` — redacted text → spoken parts + static as WAV (fake TTS client)
- `tests/test_investigators.py` — investigator list (every version but reprints, version labels, original), portrait crop and orientation (text box right), retried / busy downloads, endpoints cache list and portraits (ArkhamDB faked), playthrough investigators keep their card code
- `tests/test_progress.py` — campaign progress endpoint (visited, time, reset, removed with the campaign)
- `tests/test_companion.py` — playthroughs, log operations (story card append, replacement investigators), undo, old progress format, map progress per playthrough, rules files consistency (incl. `choose` options, Keys/bearers, trial sections, notes counted in `compare`), Scarlet Keys ops (Keys, stolen/returned, time marks, undo); (pdf) rules matchers find their passages in every campaign with rules (incl. the trial's variants)
- Run the suite after any change to `extract.py`; fixes for one campaign often regress another

## API Endpoints
- `GET /api/library` - List all campaigns with entry/audio counts and cover URL (respects custom names/order)
- `GET /api/campaign/<id>/cover.jpg` - Cover strip for the sidebar row (rendered from the guide PDF on first request)
- `GET /api/campaign/<id>` - Get campaign data with audio status per entry
- `POST /api/campaign/<id>/rename` - Rename campaign display name
- `POST /api/reorder-campaigns` - Set campaign display order
- `GET /api/ffg-campaigns` - List available FFG campaign guide PDFs
- `POST /api/ffg-download` - Download FFG campaign guide PDF and extract sections (202 `{job_id}` when it takes longer than 20 s)
- `POST /api/campaign/<id>/merge-extraction` - Re-extract the campaign's FFG guide and merge it in (preview; `apply: true` saves with a backup; `job_id` reuses a finished preview's extraction). Slow guides answer 202 `{job_id}`
- `GET /api/job/<job_id>` - Poll a guide-reading job (import or Update from guide; 202 while running). `/api/merge-extraction/<job_id>` is an older alias
- `POST /api/extract` - Upload PDF and extract sections (multipart form; 202 `{job_id}` when it takes longer than 20 s)
- `POST /api/generate/<id>` - Bulk generate missing audio (background job, returns job_id + total); optional `scenario_idx` / `subgroup` scope
- `GET /api/generate/status/<job_id>` - Poll bulk generation progress
- `GET|POST /api/campaign/<id>/progress` - Scarlet Keys map state of a playthrough (`pt`; visited files, time passed)
- `GET /api/campaign/<id>/companion` - Rules file + playthroughs (without undo snapshots)
- `POST /api/campaign/<id>/playthroughs` - New playthrough (`group`, `difficulty`, `investigators`); bag from the rules' difficulty
- `PATCH /api/campaign/<id>/playthroughs/<pid>` - Apply `ops` (optional `record: {title, scenario}` makes it undoable)
- `POST /api/campaign/<id>/playthroughs/<pid>/undo` / `DELETE /api/campaign/<id>/playthroughs/<pid>` (backup kept)
- `GET /api/generate/active/<id>` - The campaign's running bulk job, if any
- `POST /api/campaign/<id>/generate-entry` - Generate/regenerate single entry audio
- `POST /api/campaign/<id>/attach-audio` - Upload/attach audio file to entry (multipart form, accepts mp3/wav/m4a/ogg)
- `PUT /api/campaign/<id>` - Replace full campaign data
- `PATCH /api/campaign/<id>/entry` - Update entry label/text/subgroup
- `DELETE /api/campaign/<id>/entry` - Delete entry (optional `keep_audio` flag preserves audio file)
- `PATCH /api/campaign/<id>/scenario` - Rename scenario
- `DELETE /api/campaign/<id>/scenario` - Delete scenario and entries (optional `keep_audio` flag)
- `DELETE /api/campaign/<id>/subgroup` - Delete subgroup and entries (optional `keep_audio` flag)
- `POST /api/campaign/<id>/reorder` - Reorder entry within scenario
- `POST /api/campaign/<id>/move-entry` - Move entry between scenarios
- `POST /api/campaign/<id>/reorder-scenario` - Reorder scenarios within campaign
- `POST /api/campaign/<id>/reorder-subgroup` - Reorder subgroups within scenario
- `POST /api/campaign/<id>/move-subgroup` - Move subgroup between scenarios
- `DELETE /api/campaign/<id>` - Delete entire campaign and audio (optional `keep_audio` flag)
- `POST /api/arkhamdb/import/<id>` - Import agenda/act cards from ArkhamDB pack
- `GET /api/arkhamdb/packs` - List ArkhamDB packs (cached, grouped by cycle)
- `GET /api/investigators` - Investigator list (ArkhamDB, cached) for the Campaign Log picker
- `GET /api/investigator/<code>/portrait.jpg` - Square portrait cropped from the card art (cached in data/_portraits/)
- `GET /api/credits` - ElevenLabs credit/character usage
- `GET /api/settings` / `PUT /api/settings` - Read/write app settings (API key write-only)
- `POST /api/update-check` - Ask Watchtower to look for a new image now (owner only; see Deployment)
- `GET|POST /login`, `GET|POST /setup?token=…`, `POST /logout`, `GET /api/me` - Authentication

## Tested Campaign Guides
- Night of the Zealot (`night_of_the_zealot_campaign_guide.pdf`)
- The Dunwich Legacy (`ahc66_campaign_guide_v6-compressed.pdf`)
- Brethren of Ash (`ahc100_campaign_guide-web.pdf`)
- The Path to Carcosa (`ahc68_campaign_guide_v4-compressed.pdf`)
- The Forgotten Age (`ahc73_campaign_guide_v2-compressed.pdf`)
- The Scarlet Keys (`ahc70_the_scarlet_keys_campaign_guide-compressed.pdf`)

## Known Extraction Patterns by Campaign
- **Night of the Zealot**: scenarios named "Part I/II/III:" instead of "Scenario", narrative intro on page 1, Campaign Log instructions in italic to filter
- **Dunwich Legacy**: two-column layout, Armitage's Fate interludes, encounter set names in italic within Setup sections
- **Brethren of Ash**: Codex pages (Teutonic size 14 entry headers), resolution pages after Codex pages, Strategy Tips to filter
- **Path to Carcosa**: inline "The King in Yellow" title references in regular font within italic narrative, Lola's Prologue conditional, Reality's Shadow / Daniel conditional labels
- **Forgotten Age**: journal entries with handwriting-font date lines, text frames that flow from the bottom of the right column back to the top-left (Boundary Beyond intro) and across pages, scenario headers in the right column with the previous scenario's resolutions in the left column, many unlabeled single intros
- **Scarlet Keys**: scenarios and side stories are case files ("File #NN–X: Name", typewriter titles); letters typed inside intros; dossier sidebars in 8pt typewriter (not narrative; extracted separately as each file's `Dossier` entry); "Scenario Interlude: …" Teutonic-14 sub-headers stay inside their file; side stories numbered "Name 1…N" with labels missing colons or glued to references; many `If …:` / trait variants; Congress of the Keys voting passages per Coterie member. Known leftovers (unlabeled "Entry N"): Trial passages on p61 (mixed-font condition) and p62 (condition without "If"), the second half of Resolution 1 on p66
