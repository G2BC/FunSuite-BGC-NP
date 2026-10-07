# T212 · Web: in the dark theme the scatter's keyboard focus ring reads 1.9-2.7:1 where it crosses a neighbouring point (found in T201)

Phase 4 · effort S · depends on: T201 · spec: —

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, and the files listed under **Files**. `AGENTS.md` (frontend accessibility, dual-theme, typography and testing rules) applies to every line of this card.

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, and the files the card lists. Do **not** read the audit report, its journals, or other task files.
2. Budget: one task = one branch = one commit.
3. Rules that apply to every card: the running frontend never shows mock data; anything marked *unverified* is measured, never guessed (reproduce on the base build first).
4. Every task ends with: its `Verify` commands run and their output reported honestly; docs touched in the card updated; the Conventional-Commits message printed (commit only when asked); the task's status set in `docs/remediation/README.md`.

## Why this card exists (state on 2026-10-07, after T201)

T173 put the focus ring of a scatter point in a layer after every point, so a neighbour drawn later no longer paints over it. The ring is two strokes (`SvgFocusRing`: a 5 px neutral stroke, white on the dark card, under a 2.5 px `focus` stroke, cyan-400) and each is light in the dark theme; where it crosses a NEIGHBOUR's fill (BGC_003, BGC_006 and BGC_009 of the demo sit within 15 px of each other; the point is `#64748b` at 0.75 opacity, which reads light grey over the dark card) the ring is only 1.9 to 2.7:1 against what it replaced. T201 measured it from screenshots (the focused state with and without the ring layer, 16 rays from the point's centre, the best pixel of the ring's band against the pixel it replaced) and finds the same class on both builds: the base reads 2.36 and 2.12 at 1280 and 768 px in dark mode, the branch 1.95, 2.17 and 2.72 at 1024, 768 and 320 px (the overlaps change with the layout; the light theme reads 4.05 and more on the branch, 4.47 and more on the base; an isolated point reads 14-15:1 in both). WCAG 2.2 SC 1.4.11 asks 3:1 for the indicator of a focused control against its neighbouring colours.

## Task card

**T212 · Make the focus ring hold 3:1 over a neighbouring point in the dark theme** — S · spec —

Files: `web/src/components/common/SvgFocusRing.tsx` (shared with the GCF network and the Track), `web/src/components/discovery/ChemicalSpaceScatter.tsx`, `web/src/tests/frontendGuidelines.test.mjs`.

Do:
1. Measure the ring over a neighbour on both themes with the demo and the 40-point variant at five widths (the T201 method), then pick the smallest change that holds 3:1 on every ray: a thin dark under-stroke inside the white one for the dark theme, or a darker neighbour fill, or drawing the neighbours the ring crosses behind a halo. A change to `SvgFocusRing` must be measured on the Track and the GCF network too (T186, T187).
2. Keep the ring's layer order and its geometry (T173, T181).

Verify:

```bash
npm --prefix web ci && npm --prefix web test && npm --prefix web run build
funsuite view "$RESULTS" --upload-dir "$(mktemp -d)" --host 127.0.0.1 --port 8212 --no-browser   # open #/discovery in the dark theme and Tab through the points
```

Done when: the ring over a neighbouring point holds 3:1 in both themes at every width, the Track's and the network's rings read as before, the tests and build pass, and the render check was done (say if it was not).

Commit: `fix(web): the focus ring of a scatter point holds 3:1 over a neighbouring point in the dark theme`
