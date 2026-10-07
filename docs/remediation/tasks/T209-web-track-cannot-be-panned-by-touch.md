# T209 · Web: the genomic track pans by mouse only, so a phone can zoom it and click the minimap but not drag it (found in T197)

**Status:** todo

**Feature:** Genomic track

Phase 4 · effort S · depends on: T197 · spec: —

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, and the files listed under **Files**. `AGENTS.md` (frontend accessibility, dual-theme, typography and testing rules) applies to every line of this card.

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, and the files the card lists. Do **not** read the audit report, its journals, or other task files.
2. Budget: one task = one branch = one commit.
3. Rules that apply to every card: the running frontend never shows mock data; anything marked *unverified* is measured, never guessed (reproduce on the base build first).
4. Every task ends with: its `Verify` commands run and their output reported honestly; docs touched in the card updated; the Conventional-Commits message printed (commit only when asked); the card's `**Status:**` line set in this file (never edit `docs/remediation/README.md`: it is an index and the decisions, see its "How the board works").

## Why this card exists (state on 2026-10-07, after T197)

With T197 the Track is readable on a phone (every text 12.33-13.33 px at 390 and 320 px), so a phone is now a place where a person zooms it. `GenomicTrackCanvas` pans with `onMouseDown`, `onMouseMove`, `onMouseUp` and `onMouseLeave` on the canvas box only (a drag moves the view, `handleMouseMove`): a finger drag scrolls the page instead (a touch emits no `mousemove` while it moves), and there is no pinch. The zoom buttons, the `+` / `-` / `0` keys (a physical keyboard), a tap on the minimap (the browser's synthesised mouse events) and the gene arrows (tap = select) work. UNVERIFIED on a real touch device: read from the code; headless Chrome's touch emulation has not been run on the Track.

## Task card

**T209 · Pan and pinch the Track with Pointer Events** — S · spec —

Files: `web/src/components/visualizer/GenomicTrackCanvas.tsx`, `web/src/utils/trackLayout.ts` (a pure `panView(view, dxPx, canvasWidth)` and `pinchView(...)` with oracles), `web/src/tests/frontendGuidelines.test.mjs`, `web/src/tests/trackLayout.test.mjs`.

Do:
1. Replace the mouse handlers with Pointer Events (`onPointerDown` / `Move` / `Up` / `Cancel`, `setPointerCapture`) and `touch-action: pan-y` on the canvas box, so a horizontal drag pans the view, a vertical one still scrolls the page, and two pointers zoom about their midpoint (the span limits of `handleZoom`); keep the mouse drag exactly as it is (the T184/T185/T186/T189 probes must read the same).
2. Verify with CDP touch emulation (`Emulation.setTouchEmulationEnabled`, `Input.dispatchTouchEvent`) at 390 and 320 px and with the mouse at 1280 px; the page must not scroll sideways.

Verify:

```bash
npm --prefix web ci && npm --prefix web test && npm --prefix web run build
funsuite view "$RESULTS" --upload-dir "$(mktemp -d)" --host 127.0.0.1 --port 8209 --no-browser   # open #/bgcs/BGC_007_NC_007199.1 on a touch device or with touch emulation
```

Done when: a finger drag pans the Track and a pinch zooms it on an emulated phone, the mouse behaves as before, the tests and build pass, and the render check was done (say if it was not).

Commit: `feat(web): the genomic track pans and zooms by touch`
