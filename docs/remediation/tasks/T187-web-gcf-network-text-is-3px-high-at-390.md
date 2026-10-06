# T187 · Web: the GCF network's texts are drawn in drawing units and read 3.3 px high at 390 px (found in T181)

Phase 4 · effort S · depends on: T181 (`utils/useSvgPxPerUnit`, the figure's measured scale) · spec: —

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, and the files listed under **Files**. `AGENTS.md` (frontend accessibility, dual-theme, typography and testing rules) applies to every line of this card.

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, and the files the card lists. Do **not** read the audit report, its journals, or other task files.
2. Budget: one task = one branch = one commit.
3. Rules that apply to every card: the running frontend never shows mock data; anything marked *unverified* is measured, never guessed (reproduce on the base build first).
4. Every task ends with: its `Verify` commands run and their output reported honestly; docs touched in the card updated; the Conventional-Commits message printed (commit only when asked); the task's status set in `docs/remediation/README.md`.

## Why this card exists (state on 2026-10-03, after T181)

`GcfNetworkGraph` draws its family labels (`GCF` ids) and the selected / hovered node's BGC id as SVG `<text fontSize="12.33">` in the figure's drawing units, inside a `viewBox` of 1100 x 900 units in a `width="100%"` SVG. Measured in T181 (headless Chrome 154, scratch variant of the demo `NC_007199.1s`, `getComputedStyle(text).fontSize` times `svg.getScreenCTM().a`): 10.99 px at 1280 px (scale 0.89) and **3.34 px at 390 px** (scale 0.27), every one of the 6 texts. `AGENTS.md` sets a floor of 12.33 px for SVG text ("axis tick labels and legends must render at 12.33px"); `frontendGuidelines.test.mjs` checks the attribute, not the rendered size, so it passes. At 390 px the labels are unreadable and the list below the graph is the only way to the nodes by name. The Track canvas has the same shape (its texts are in drawing units too, so a 12.33 unit text at its 0.36 scale at 390 px would be 4.4 px: arithmetic, not measured) and is out of scope here: measure it before opening its card.

## Task card

**T187 · Draw the GCF network's texts at a size in CSS px** — S · spec —

Files: `web/src/components/network/GcfNetworkGraph.tsx`, `web/src/utils/useSvgPxPerUnit.ts` (the scale is already measured), `web/src/tests/frontendGuidelines.test.mjs`.

Do:
1. Give every `<text>` of the network a `fontSize` of `12.33 / pxPerUnit` units (so 12.33 CSS px at any scale), with its halo stroke (`strokeWidth` 3, `paintOrder`) scaled the same way and the offsets that place it (`selectedNode.y - 18`, the label stems) divided by the scale too, or decide, with the render, that below some width the labels are replaced by what the drawer and the list already give (say which, and why). Keep T125's operability, T158 / T169's no-overlap rules where they apply, and the export (the exporter stamps `font-size` from the live figure: a size in units that follows the live scale exports as the size it had on the page).
2. Measure the rendered size of every text at 1280, 1024, 768, 390 and 320 px (`getComputedStyle(text).fontSize` times the screen matrix scale), and that no label overlaps a node or another label at 390 px on the demo variant; bounding rects of every HTML element base vs branch 0 moved.
3. Extend the guideline test so that an SVG text whose `fontSize` is a bare number inside a figure with a `viewBox` and a `width="100%"` fails unless it is divided by the measured scale.

Verify:

```bash
npm --prefix web ci && npm --prefix web test && npm --prefix web run build
funsuite view "$RESULTS" --upload-dir "$(mktemp -d)" --host 127.0.0.1 --port 8187 --no-browser   # RESULTS = a copy of a report with GCF families and edges
```

Done when: every text of the network renders at 12.33 px or more at every width down to 320 px, or is replaced as decided, the frontend tests and build pass, and the render check was done (say so if it was not).

Commit: `fix(web): the GCF network's texts keep their size in CSS px on a small figure`
