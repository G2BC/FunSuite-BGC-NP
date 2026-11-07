# T221 · Web: the locus tag of a selected, hovered or focused gene with 8 to 20 px of room is squeezed to a smear that nobody can read (found in T207; a proposal that needs the user's yes)

**Status:** done (t213-t220-t221-t211-t466-t467-t436-t222-web-follow-ups, this commit; `npm --prefix web test` and `run build` green, in headless Chrome at 1280 px on three real Af293 BGCs (119 genes selected in turn) no squeezed tag is narrower than 20.9 px and the selected narrow genes have none; at 390 px no tag is drawn)

**Feature:** Genomic track

Phase 4 · effort XS · depends on: T207 (the forced tag is left out under `TAG_MIN_ROOM`, 8 px) · spec: —

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, and the files listed under **Files**. `AGENTS.md` (frontend accessibility, dual-theme, typography and testing rules) applies to every line of this card.

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, and the files the card lists. Do **not** read the audit report, its journals, or other task files.
2. Budget: one task = one branch = one commit.
3. Rules that apply to every card: the running frontend never shows mock data; anything marked *unverified* is measured, never guessed (reproduce on the base build first).
4. Every task ends with: its `Verify` commands run and their output reported honestly; docs touched in the card updated; the Conventional-Commits message printed (commit only when asked); the card's `**Status:**` line set in this file (never edit `docs/remediation/README.md`: it is an index and the decisions, see its "How the board works").

## Why this card exists (state on 2026-10-07, after T207)

T207 (the user's decision of 2026-10-07, option B) leaves the locus tag out of an arrow whose body is under `TAG_MIN_ROOM` (8 px). A selected, hovered or keyboard-focused gene whose body has 8 to 20 px keeps its tag, squeezed with `textLength` to that room (`placeLocusTag`: an unselected gene needs 14 px, 20 when the tag must be squeezed, `TAG_MIN_SHOWN_ROOM` and `TAG_MIN_SQUEEZED_ROOM`; a selected one is exempt from both). A 12-character tag is 86 px wide at 12.33 px, so it is drawn 4 to 10 times narrower than its own letters: on the demo's NC_007199.1 (each of the 165 genes selected in turn, T207's probe) the tags that a selection adds on the branch are 22 of 22 at 1280 px, 9 of 9 at 768, 2 of 2 at 390 and 2 of 2 at 320 squeezed to 8-19 px (a screenshot at 8x of `AFUA_6G13920` in a 21.5 px arrow: a condensed column of glyphs a person cannot read at 1x). They overlap nothing (T207's oracle and its sweeps, 3,330 states per build, find none), so this is a legibility matter, not a collision one, and T207's card named 8 px.

## Task card

**T221 · Decide whether a selected gene's tag is shown squeezed under 20 px** — XS · decision + implementation

Files: `web/src/utils/trackLayout.ts` (`placeLocusTag`, `TAG_MIN_SQUEEZED_ROOM`), `web/src/tests/trackLayout.test.mjs` (the T207 cases at 8 px), `web/src/tests/frontendGuidelines.test.mjs` (the T207 scan pins `if (room < TAG_MIN_ROOM) return null;` and the two reads of `forced`).

Options (the user decides):
- **A. Leave it** (T207's rule): a selected gene with 8 px of body keeps a tag squeezed to 8 px.
- **B. Hold a selected gene's squeezed tag to the same 20 px as an unselected one** (recommended): a tag that has to be squeezed is drawn only with `TAG_MIN_SQUEEZED_ROOM` (20 px) of room, selected or not; a selected gene whose whole tag fits in less than 20 px (a short tag) keeps it. `forced` then only relaxes the 14 px floor for a tag that fits as it is. The selection is still drawn by its outline and ring and named by the popover, the accessible name and the gene panel, and the Help page already says that a gene too narrow for its tag has none.
- **C. Leave the squeezed tag out for a selected gene only when it would be squeezed under half its width.** A new number; not recommended.

Verify:

```bash
npm --prefix web ci && npm --prefix web test && npm --prefix web run build
funsuite view "$RESULTS" --upload-dir "$(mktemp -d)" --host 127.0.0.1 --port 8221 --no-browser   # #/bgcs/BGC_009_NC_007199.1 at 1280 px: select its 13th gene (AFUA_6G13920)
```

Done when: a selected, hovered or focused gene shows no tag squeezed to less than a readable width (or the user chose A), the oracle and the scan cover the choice, and the render check was done.

Commit: `fix(web): a selected gene's locus tag is not squeezed under 20 px`

## Decided (the user, 2026-11-07, board decision 84)

"B": a squeezed locus tag is drawn only with `TAG_MIN_SQUEEZED_ROOM` (20 px) of room, selected or not; a selected gene whose whole tag fits unsqueezed keeps it.

## Outcome

`placeLocusTag` (`web/src/utils/trackLayout.ts`) now reads `forced` in its signature and at the 14 px floor only: `if (squeezed && room < TAG_MIN_SQUEEZED_ROOM) return null;` applies to every gene. A selected gene with 8 to 19.99 px of body and a tag wider than that has none (it is still told apart by its outline and ring, its popover, accessible name and the gene panel); one whose whole tag fits (a tag of at most the room, 8 px or more) keeps it. `trackLayout.test.mjs`: the T207 cases at 8 px are rewritten, a new `20 px` case, and the 8,000-arrow and 30,000-row oracles recompute the rule independently (`droppedSqueezed`, `forcedSqueezedLeftOut` must be exercised); `frontendGuidelines.test.mjs` pins the two reads of `forced` and the squeezed line, with three mutants. Docs: `README.md`, `docs/bgc_mining.md` (Track 1), CLAUDE.md's Track paragraph.
