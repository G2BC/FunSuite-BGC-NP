# T197 · Web: the genomic track's texts are drawn in drawing units and render 3.9-4.3 px high at 390 px (found in T193)

Phase 4 · effort M · depends on: T181 (`utils/useSvgPxPerUnit`, the figure's measured scale), T187 (the same fault in the GCF network; decide the two together) · spec: —

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, and the files listed under **Files**. `AGENTS.md` (frontend accessibility, dual-theme, typography and testing rules) applies to every line of this card.

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, and the files the card lists. Do **not** read the audit report, its journals, or other task files (T187's "Why this card exists" is the one section worth reading).
2. Budget: one task = one branch = one commit.
3. Rules that apply to every card: the running frontend never shows mock data; anything marked *unverified* is measured, never guessed (reproduce on the base build first).
4. Every task ends with: its `Verify` commands run and their output reported honestly; docs touched in the card updated; the Conventional-Commits message printed (commit only when asked); the task's status set in `docs/remediation/README.md`.

## Why this card exists (state on 2026-10-06, after T193)

T187 measured the GCF network (3.34 px at 390 px) and said of the Track canvas: "the same shape ... arithmetic, not measured: measure it before opening its card". T193 measured it (headless Chrome 154, `getComputedStyle(text).fontSize` times `svg.getScreenCTM().a` for every `<text>` of the Track svg of `#/bgcs/BGC_007_NC_007199.1`, 27 texts, light):

| Width (px) | figure scale | smallest text | largest text | texts under 12.33 px |
|---|---|---|---|---|
| 1280 | 1.000 | 12.33 | 13.33 | 0 of 27 |
| 1024 | 0.929 | 11.45 | 12.38 | 1 of 27 |
| 768 | 0.684 | 8.43 | 9.12 | 27 of 27 |
| 390 (mobile) | 0.320 | 3.95 | 4.27 | 27 of 27 |
| 320 (mobile) | 0.249 | 3.07 | 3.32 | 27 of 27 |

`AGENTS.md` sets a floor of 12.33 px for SVG text. The Track is drawn in a 980-unit `viewBox` inside a `width="100%"` SVG whose height is in px, so below 980 px everything in it, the ruler labels, the locus tags, the captain labels and the tool names, is scaled down together, and `frontendGuidelines.test.mjs` checks the `font-size` attribute (`text-xs`) and not the rendered size. Every text-placement helper (`utils/trackLayout.ts`, `utils/trackLabels.ts`: `layoutRuler`, `placeLocusTag`, `placeCaptainLabels`, `placeAnchorLabels`, `placeBarText`, `toolDataStart`) works in canvas units with `MONO_CHAR_WIDTH` per character, so a size in CSS px changes every box they place: this is a design change of the figure, not a class swap.

## Task card

**T197 · Keep the Track's texts at 12.33 CSS px or replace them where they cannot** — M · spec —

Files: `web/src/components/visualizer/GenomicTrackCanvas.tsx`, `web/src/utils/useSvgPxPerUnit.ts`, `web/src/utils/trackLayout.ts`, `web/src/utils/trackLabels.ts`, `web/src/utils/exportUtils.ts` (the sheet is sized from the live figure's text boxes, T177), `web/src/tests/frontendGuidelines.test.mjs`, `web/src/tests/trackLayout.test.mjs`.

Do:
1. Decide, with the render, how the Track reads on a phone: its texts at `12.33 / pxPerUnit` units (so 12.33 CSS px at any scale; the placement helpers then run with `MONO_CHAR_WIDTH / pxPerUnit` and labels that no longer fit are left out, as they already are), or a canvas that scrolls sideways at its own scale below some width (a `role="region"` scroller, T154), or the labels replaced by what the gene table and the Mobilome tab already give. Say which and why.
2. Measure every `<text>` of the Track at 1280, 1024, 768, 390 and 320 px (the table above is the base), and that no text overlaps another text or a mark at any of them (T169's and T178's probes), the export from a phone-sized page (T177), and that every HTML element's rect on the BGC page is the same base vs branch at 1280 px (0 moved).
3. Extend the guideline test so that an SVG text inside a figure that has a `viewBox` and a `width="100%"` fails unless its size is divided by the measured scale (T187's scan, extended to the Track).

Verify:

```bash
npm --prefix web ci && npm --prefix web test && npm --prefix web run build
funsuite view "$RESULTS" --upload-dir "$(mktemp -d)" --host 127.0.0.1 --port 8197 --no-browser   # RESULTS = a copy of a report with BGCs and captains
```

Done when: every text of the Track renders at 12.33 px or more at every width down to 320 px, or is replaced as decided, the frontend tests and build pass, and the render check was done (say so if it was not).

Commit: `fix(web): the genomic track's texts keep their size in CSS px on a small figure`
