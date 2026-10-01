# T169 · Web: three more places where the genomic track draws text over another shape (found by the T158 render sweep)

Phase 4 · effort S (three placement fixes in one component, one test) · depends on: T158 (its render probe found them; `web/src/utils/trackLabels.ts` is the model for a pure placement rule) · spec: —

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, and the files listed under **Files**. `AGENTS.md` (frontend accessibility, dual-theme, typography and testing rules) applies to every line of this card. It does **not** touch the anchor-only labels (T158) or the dark-page export (T165).

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, and the files the card lists. Do **not** read the audit report, its journals, or other task files.
2. Budget: one task = one branch = one commit.
3. Rules that apply to every card: the running frontend never shows mock data; anything marked *unverified* is measured, never guessed (reproduce each item on the base build first).
4. Every task ends with: its `Verify` commands run and their output reported honestly; docs touched in the card updated; the Conventional-Commits message printed (commit only when asked); the task's status set in `docs/remediation/README.md`.

## Why this card exists (state on 2026-10-01, T158 done)

T158 measured every text and mark of Track 3 in headless Chrome (SVG `getBBox` and `getBoundingClientRect`, a scratch copy of `~/funsuite-demo/results-full/NC_007199.1`, BGC_001 to BGC_009, light, 1280 px, plus the view zoomed in with `+` 1 to 6 times). Besides the anchor-only labels it fixed, it found three other overlaps on the same canvas, all present on the base build (`GenomicTrackCanvas.tsx`, `c18864f`):

| What | Where | Measured |
|---|---|---|
| A bar that starts at the cluster's start is drawn under the end of its row's tool name | Track 3 rows: the name is at x = 14 and 8 px a character, the first bar starts at x = 81.7 (the 10 % buffer: `0.1 / 1.2` of the 980 px canvas) | `antiSMASH` (ends at x = 86) is overlapped by the bar's first 4.8 px in 4 of the 9 BGCs of `NC_007199.1` (BGC_001, 003, 008, 009; 6 of 9 in the default-tool sample) (the "H" is drawn over the blue bar, dark ink on blue). By the same arithmetic `CoreFinder` (10 characters, ends at x = 94) would be overlapped by 12 px; not measured, the demo samples have no CoreFinder row on Track 3 |
| A bar's class text (`raw_class`, centred on the bar) leaves the canvas when the bar does | the `pw > 60 && p.raw_class` branch of `ToolEvidenceTrack` | zoomed in 4 times on BGC_007: `NRPS, chimeric TS` is drawn at x = 972..1108 and `Other` at 1012..1052 of the 980-px canvas (the same text with the whole bar in view is inside it); BGC_005: `PT (UbiA)` at 975..1047 |
| The CASSIS island's dashed box and its caption sit over the Track 1 title | `bgc.cassis_boundaries` block, `consensusTrackY - 26 .. + 14`, caption at `consensusTrackY - 30`; the Track 1 title is at `consensusTrackY - 14`, x = 12 | BGC_007 and the other BGCs with a `cassis_boundaries`: the dashed left border of the box crosses the title's letters ("TRACK 1: C|ONSOLIDATED CONSENSUS ARCHITECTURE") and the box fill is drawn behind it (seen in the screenshots, not measured) |

## Task card

**T169 · No text of the genomic track is drawn through another shape or outside the canvas** — S · spec —

Files: `web/src/components/visualizer/GenomicTrackCanvas.tsx`, `web/src/utils/trackLabels.ts` (or a sibling util for the bar text), `web/src/tests/trackLabels.test.mjs`, `web/src/tests/frontendGuidelines.test.mjs`.

Do (reproduce each on the base build first):
1. Tool name versus bar: keep the name clear of the bars (for example the canvas keeps a left gutter of the longest tool name plus a gap for every row, or the buffer is not narrower than that), without changing the coordinate mapping other tracks use; do not shorten the name.
2. A bar's class text is centred on the part of the bar that is inside the canvas and is drawn only when it fits there (a pure function in `web/src/utils/`, positions in, box out, with a `node:test` test: the whole bar in view gives today's position).
3. The CASSIS island's caption and box leave the Track 1 title alone (move the title or the caption, or start the box below the title).
4. Re-measure with the same probe (every BGC of `NC_007199.1` and `NC_007198.1`, light and dark, 1280 and 390 / 320 px, the view zoomed in 1 to 6 times): no text box intersects another text box or a mark that is not its own, and no text leaves `[0, 980]`; bounding-rect A/B against the base build (only these texts move).

Verify:

```bash
npm --prefix web ci && npm --prefix web test && npm --prefix web run build
funsuite view "$RESULTS" --upload-dir "$(mktemp -d)" --host 127.0.0.1 --port 8169 --no-browser   # RESULTS = a copy of the demo results
```

Done when: the three items measure clean in the sweep above, the placement rules are covered by unit tests, and the frontend tests and build pass. If the live render was not done, say so.

Commit: `fix(web): genomic track texts never cross another shape or the canvas edge`

## Reporting

End with: the `Verify` output (honest, including failures), the docs you updated, the Conventional Commits message, and the status update in `docs/remediation/README.md`.
