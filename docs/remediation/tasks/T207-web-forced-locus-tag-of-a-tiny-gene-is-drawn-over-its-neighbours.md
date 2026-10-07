# T207 · Web: the locus tag of a selected, hovered or keyboard-focused gene narrower than its tag is drawn over the neighbouring arrows, and a phone's canvas has many such genes (found in T197)

**Status:** todo (decided 2026-10-07: option B, leave the tag out when the arrow body is under 8 px)

Phase 4 · effort S · depends on: T197 (the canvas is as wide as its card, so a gene is as wide in CSS px as in the canvas) · spec: —

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, and the files listed under **Files**. `AGENTS.md` (frontend accessibility, dual-theme, typography and testing rules) applies to every line of this card.

## Decided (the user, 2026-10-07)

**Option B: leave the tag out when the arrow's own body is under `TAG_MIN_ROOM` (8 px).** "A text with no room is left out" holds for a selected, hovered or focused gene too: `placeLocusTag` returns null when `bodyRoom < TAG_MIN_ROOM`, `bodyRoom` being the visible part of the body when the view cuts it. The selection is still drawn by its outline and ring and the gene is named by the popover, the accessible name and the gene table. A (leave it) and C (draw it beside the arrow) are not taken. The T178 oracle's forced cases change with it.

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, and the files the card lists. Do **not** read the audit report, its journals, or other task files.
2. Budget: one task = one branch = one commit.
3. Rules that apply to every card: the running frontend never shows mock data; anything marked *unverified* is measured, never guessed (reproduce on the base build first).
4. Every task ends with: its `Verify` commands run and their output reported honestly; docs touched in the card updated; the Conventional-Commits message printed (commit only when asked); the card's `**Status:**` line set in this file (never edit `docs/remediation/README.md`: it is an index and the decisions, see its "How the board works").

## Why this card exists (state on 2026-10-07, after T197)

`utils/trackLayout.ts` `placeLocusTag` keeps the tag of a FORCED gene (selected, hovered, focused: `forced`) "whatever the room" (T178, pinned by its oracle in `trackLayout.test.mjs`): a tag with `room` under `TAG_MIN_ROOM` (8) is squeezed to 8 units, centred on the arrow's body, so a gene whose body (`width - head - 4`) is under 8 px gets a tag that is wider than the arrow and lies over the arrows beside it. Before T197 that was rare on a phone because the canvas was 980 units drawn at 0.32 and the tag was 4 px high anyway; with T197 the canvas is as wide as its card, so a gene is 3 times narrower in the units the rule reads, and the tag is 12.33 px high.

Measured on the T197 branch (headless Chrome 154, `NC_007199.1x`, the demo report plus synthetic captains, BGCs 001, 003, 006, 007 and 009, the first, the middle and the last gene of each, each selected (click), hovered (mouse) and focused (Tab), light and dark; the probe reads each text's ink box against every gene arrow and island outline): 0 of 45 states overlap anything at 1280 px, 3 (one gene, BGC_007's 19th) at 768 px, 15 (5 genes) at 390 px and 19 (7 genes) at 320 px, in both themes. Nothing else of the Track overlaps anything in the 621 resting states of T197's matrices (9 BGCs, zoom 0 / 2 / 4, 1280 to 280 px, light and dark).

## Task card

**T207 · Decide what a selected gene narrower than its tag shows** — S · decision + implementation

Files: `web/src/utils/trackLayout.ts` (`placeLocusTag`), `web/src/tests/trackLayout.test.mjs` (the T178 oracle and the "tiny arrow" test), `web/src/components/visualizer/GenomicTrackCanvas.tsx`, `web/src/tests/frontendGuidelines.test.mjs`.

Options (a recommendation, open to the user):
- **A. Leave it** (T178's rule): a selected gene always carries its tag; on a phone the tag of a tiny gene is a blob over its neighbours. The gene is also named by the popover, the accessible name and the gene table.
- **B. Leave the tag out when the arrow's own body is under `TAG_MIN_ROOM`** (recommended): "a text with no room is left out" holds for the selected gene too; the selection is still drawn by its outline and ring (T174, T186) and named by the popover, the accessible name and the gene table. One line in `placeLocusTag` (`if (bodyRoom < TAG_MIN_ROOM) return null`, `bodyRoom` the visible part of the body when the view cuts it) and the T178 oracle's forced cases.
- **C. Draw it beside the arrow**, above it with a halo (a new visual element: the rows would need the room, and the export would carry it).

Verify:

```bash
npm --prefix web ci && npm --prefix web test && npm --prefix web run build
funsuite view "$RESULTS" --upload-dir "$(mktemp -d)" --host 127.0.0.1 --port 8207 --no-browser   # open #/bgcs/BGC_007_NC_007199.1 at 390 px, select its 19th gene
```

Done when: a selected, hovered or focused gene of the demo's BGCs shows no tag over another arrow at 1280, 768, 390 and 320 px (or the user chose A), the oracle and the guideline test cover the choice, and the render check was done.

Commit: `fix(web): a gene too narrow for its locus tag does not draw it over its neighbours`
