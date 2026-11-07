# T222 · Web: 11 of 43,856 rays of the SVG focus ring still read under 3:1 where it lies over the Track's title text, a 4 to 5 px gene or a cyan dashed edge (found in T200)

**Status:** done (t213-t220-t221-t211-t466-t467-t436-t222-web-follow-ups, this commit; decision A, documentation only: no test pins the ray method, nothing re-measured, no component changed)

**Feature:** SVG focus ring

Phase 4 · effort S · depends on: T200 (the three-stroke ring: `FOCUS_RING_STROKES` in `web/src/utils/selectedStroke.ts`) · spec: —

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, and the files listed under **Files**. `AGENTS.md` (frontend accessibility, dual-theme, typography and testing rules) applies to every line of this card.

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, and the files the card lists. Do **not** read the audit report, its journals, or other task files.
2. Budget: one task = one branch = one commit.
3. Rules that apply to every card: the running frontend never shows mock data; anything marked *unverified* is measured, never guessed (reproduce on the base build first).
4. Every task ends with: its `Verify` commands run and their output reported honestly; docs touched in the card updated; the Conventional-Commits message printed (commit only when asked); the task's status set in this file (`**Status:**` under the title; never in `docs/remediation/README.md`).

## Why this card exists (state on 2026-10-07, after T200)

T200 gave `SvgFocusRing` a third stroke, a 2 px keyline in the canvas colour on each side of the neutral stroke, so one of the ring's tones reads 4.2:1 or more against any opaque colour. Measured (headless Chrome 154, the keyboard-focused state against the same state with the ring layer hidden, the best contrast of the two frames along each ray through the shape, DPR 1 and 2, 1280 and 390 px, light and dark) the base had 384 of 43,856 rays under 3:1 (worst 1.50) and the branch has 11 (worst 1.66): Track, every gene of the nine BGCs of the demo in four configurations, 9,712 rays, 39 to 7; GCF network, 70 configurations, 19,008 rays, 217 to 4; scatter, 14,112 rays, 115 to 0; Track, the nine genes with abutting neighbours in 16 configurations, 1,024 rays, 13 to 0. The 11 that remain:

| figure | configuration | shape | ray | reads | base |
|---|---|---|---|---|---|
| Track | dark, 1280 px, DPR 1, selected | BGC_006 `AFUA_6G08470` | up | 1.66 | 14.4 |
| Track | light, 1280 px, DPR 2, selected | BGC_006 `AFUA_6G08470` | up | 2.08 | 17.9 |
| Track | dark, 1280 px, DPR 1, selected | BGC_006 `AFUA_6G08600` | left | 2.88 | 19.8 / 11.3 / 19.5 |
| Track | dark, 390 px, DPR 1, selected | BGC_007 `AFUA_6G09450` (5.4 px wide) | up | 2.17 | 14.4 |
| Track | dark, 390 px, DPR 1, selected | BGC_008 `dprB` (4.2 px) | left | 2.90 | 9.9 |
| Track | dark, 390 px, DPR 1, selected | BGC_009 `AFUA_6G13900` (4.3 px) | right | 2.87 | 16.0 |
| Track | dark, 390 px, DPR 1, selected | BGC_009 `pyr5` (4.9 px) | left | 2.25 | 14.9 |
| GCF | five families, dark, 390 px, DPR 1, selected, orbit | BGC_007 (neighbour 11 px away) | 270 degrees | 2.88 | 17.5 |
| GCF | five families, dark, 390 px, DPR 1 and 2, selected, grid | BGC_007 (neighbour 11 px away) | 150 degrees | 2.11 / 2.24 | 18.7 / 19.9 |
| GCF | five families, dark, 1280 px, DPR 1, unselected, orbit | BGC_002 | 180 degrees | 2.85 | 2.86 |

The GCF grid row is two rays (DPR 1 and 2), so the table is 11 rays. What was looked at: the first Track gene's ring crosses the Track's title text ("CONSENSUS ARCHITECTURE", light on the dark canvas): along the vertical through a letter's stem the white and cyan strokes lie over light glyph pixels and the dark keyline lies over canvas, so no pixel of the ray changes 3:1, while the columns beside it read 7.6 and 11:1; the GCF rays at 150 and 270 degrees of BGC_007 run along its family's cyan dashed edge and under its cyan id label. The other rows were not looked at. All the Track rows are SELECTED genes: the selected ring is pushed 7.75 px out of the outline (T200: 5.75 before), so it now reaches content (text, neighbours) that the base's ring did not. The rest of the ring reads in the render in every case examined.

## Task card

**T222 · Decide what the ring must do where the content under it conspires with its tones** — S · spec — needs a user decision.

Files: `web/src/components/common/SvgFocusRing.tsx`, `web/src/utils/selectedStroke.ts`, `web/src/components/visualizer/GenomicTrackCanvas.tsx` (the title text), `web/src/components/network/GcfNetworkGraph.tsx` (the dashed active edges and the id labels), `web/src/tests/frontendGuidelines.test.mjs`.

Do:
1. Reproduce the 11 rays on the base of this card (the scripts of T200 may be wiped: a ring-on / ring-off capture pair of the focused state, a ray every 0.25 px, an integer clip rectangle, both device pixel ratios; the verification-only GCF samples are built from the demo by giving its BGCs a shared `gcf_id`).
2. Look at the rest of the table (only the first Track row and the BGC_007 network rays were examined) and say, per ray, what lies under each of the ring's three tones.
3. Decide with the user: (a) accept them, and measure the ring by its whole perimeter (a ring whose every 15-degree sector has a pixel that changes 3:1) instead of every ray through the shape's centre, which a line that runs along a light glyph stem or a cyan dashed edge always fails; (b) draw the Track's title and the network's id labels so the ring never lies over them (they are placed from the ring's reach already in the network: T187), or draw them under a canvas-coloured box where the ring crosses them; (c) a fourth stroke. Do not widen the keyline again without a measurement: 2 px is the whole device pixel at DPR 1.

Verify:

```bash
npm --prefix web ci && npm --prefix web test && npm --prefix web run build
funsuite view "$RESULTS" --upload-dir "$(mktemp -d)" --host 127.0.0.1 --port 8222 --no-browser   # RESULTS = a copy of the demo results
```

Done when: the decision is written here, the 11 rays read 3:1 or the acceptance says why they need not, the frontend tests and build pass, and the render check was done.

Commit: `fix(web): the focus ring keeps an edge over the track title and a family's dashed edge`

## Decided (the user, 2026-11-07, board decision 84)

"A": accept the 11 rays, and the ring's contrast is measured by its whole perimeter (every 15-degree sector of the ring has a pixel that changes 3:1 between the ring-on and ring-off captures) instead of every ray through the shape's centre. Options (b) (draw the Track's title and the network's id labels clear of the ring) and (c) (a fourth stroke) are not taken; the keyline stays 2 px (T200).

## Outcome

Documentation only. `frontendGuidelines.test.mjs` pins the ring's strokes, widths, any-fill rule and reach (T200) and no ray measurement (a test search for `ray` / `15-degree` finds none), so no test changes; nothing was re-measured, as asked. CLAUDE.md's T200 paragraph (the sentence about "the 11 that remain (card T222)") and the matching README bullet now say the 11 are accepted and how a ring's contrast is measured from now on: by its perimeter, in 15-degree sectors. A future ring measurement (a new figure, a new ring colour) uses that measure; the capture recipe is unchanged (ring-on / ring-off pair of the focused state, an integer clip rectangle, both device pixel ratios, a sample every 0.25 px).
