# T186 · Web: the keyboard focus ring of a genomic-track gene is covered by the genes drawn after it (found in T181)

Phase 4 · effort S · depends on: T181 (the ring of a selected gene, `utils/selectedStroke`) · spec: —

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, and the files listed under **Files**. `AGENTS.md` (frontend accessibility, dual-theme, typography and testing rules) applies to every line of this card.

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, and the files the card lists. Do **not** read the audit report, its journals, or other task files.
2. Budget: one task = one branch = one commit.
3. Rules that apply to every card: the running frontend never shows mock data; anything marked *unverified* is measured, never guessed (reproduce on the base build first).
4. Every task ends with: its `Verify` commands run and their output reported honestly; docs touched in the card updated; the Conventional-Commits message printed (commit only when asked); the task's status set in `docs/remediation/README.md`.

## Why this card exists (state on 2026-10-03, after T181)

`GeneArrow` draws its focus ring (`SvgFocusRing`) inside its own `<g>`, so every gene that comes later in `bgc.genes` order is painted over it. T173 met the same problem on the Chemical-space scatter and moved that ring to a layer after every point (`focusRing` state, `visible`); the Track was left as it was. Measured in T181 (headless Chrome 154, demo `NC_007199.1` BGC_009, 1280 px, DPR 2): a focused transport gene whose right neighbour abuts it loses the right side of its ring (the neighbour's body covers about 5 px of a ring that reaches 5 px, and since T181 the ring of a *selected* gene reaches 8.25 px, 10.3 at the head's tip, so more of it is covered); the top, bottom and left sides stay visible. The ring is a keyboard indicator (WCAG 2.2 SC 2.4.7): a side that a neighbour paints over is a side the person cannot see.

## Task card

**T186 · Draw the focused gene's ring after every gene** — S · spec —

Files: `web/src/components/visualizer/GenomicTrackCanvas.tsx`, `web/src/components/common/SvgFocusRing.tsx` (its `visible` prop exists), `web/src/tests/frontendGuidelines.test.mjs`.

Do:
1. Follow T173's scatter: keep the focused gene in state set by `onFocus` only when `element.matches(':focus-visible')` and cleared by `onBlur`, and render one `<SvgFocusRing visible d={ringPath} />` in a layer after the gene arrows (inside the canvas clip group, so T178's clip still cuts it), with the `d` that `GeneArrow` computes now (`ringPath`: the arrow, or the outset arrow for the selected gene). The arrow's own `<SvgFocusRing>` goes (`svg-own-focus-ring` and the roving tabindex of T125 stay). Mind T184: the reveal and the popover placement (from the arrow's `<path>`) must not change.
2. Measure from a zoomed crop of a focused gene against the same crop blurred, along rays from the gene's centre (the T173 method), light and dark, 1280 and 390 px, DPR 1 and 2, for a gene with abutting neighbours on both sides: every side of the ring reads 3:1 or better; bounding rects base vs branch 0 moved.
3. Tests: a scan that no `SvgFocusRing` is drawn inside a component that is mapped over a list of shapes that can overlap it, with mutants.

Verify:

```bash
npm --prefix web ci && npm --prefix web test && npm --prefix web run build
funsuite view "$RESULTS" --upload-dir "$(mktemp -d)" --host 127.0.0.1 --port 8186 --no-browser   # RESULTS = a copy of the demo results
```

Done when: no side of a focused gene's ring is painted over by another gene at 1280 and 390 px, the frontend tests and build pass, and the render check was done (say so if it was not).

Commit: `fix(web): the focus ring of a track gene is drawn after every gene, so a neighbour cannot cover it`
