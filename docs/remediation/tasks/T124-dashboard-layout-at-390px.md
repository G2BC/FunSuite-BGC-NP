# T124 · `#/dashboard` lays out at 637 px on a 390 px viewport (found in T64)

Phase 4 · effort S · depends on: T64; independent of the backend cards · spec: —

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, and the files listed under **Files**. Do not read the audit report or other task files.

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, and the files the card lists. Do **not** read the audit report, its journals, or other task files. If the card says "spec: C1.3", the task file already embeds that paragraph.
2. Budget: one task = one branch = one commit. A card lists at most ~10 files; if the work grows beyond that, stop, split the remainder into a new card in `docs/remediation/tasks/`, and commit what is done and green.
3. Rules that apply to every card: never reimplement a wrapped tool's algorithm; a missing binary/package/weight is a loud preflight failure; any value not produced by upstream carries `method: funsuite-heuristic:<name>` (T01) or is `null`; anything marked *unverified* in the card is verified against the named upstream source (fetch it) before it is coded, never guessed; a wrapper that cannot run on this host is marked unverified in its docstring and README.
4. Every task ends with: its `Verify` commands run and their output reported honestly; docs touched in the card updated; the Conventional-Commits message printed (commit only when asked); the task's checkbox ticked in `docs/remediation/README.md`.
5. Statuses in `docs/remediation/README.md`: `todo` / `in-progress (branch)` / `done (commit)` / `blocked (why)`.

## Standing rules

never reimplement a wrapped tool's core algorithm; a missing binary/package/weight is a loud preflight failure, never a silent fallback; any value not produced by the upstream tool says so in its `method`/provenance field; a wrapper that cannot be exercised on this host is marked **unverified pending an environment where the real tool is present**. Efforts: S < 1 day, M 1–3 days, L 3–7 days, XL > 1 week.

## Why this card exists (state on 2026-09-29, tip `322d859`)

- Measured by the T64 session in headless Chrome (its notes, **not re-measured here**): `#/dashboard` renders 637 px wide on a 390 px viewport, so the page scrolls sideways. WCAG 2.2 SC 1.4.10 (Reflow) expects content to fit a 320 CSS px column without two-dimensional scrolling; `AGENTS.md` makes WCAG 2.2 AA the standard for every frontend change.
- Static hints only (a hypothesis to measure, not a diagnosis): `DashboardPage.tsx:99` is `grid grid-cols-1 lg:grid-cols-12 gap-6`, and grid items default to `min-width: auto`, so a child with wide intrinsic content widens its track; the dashboard components put `whitespace-nowrap` cells in `TopHitsTable.tsx` (`:77-126`, inside an `overflow-x-auto` wrapper at `:45`) and an SVG with `min-w-full` in `ToolOverlapMatrix.tsx:119`, and `MobilomeRadar.tsx:98` has its own `overflow-x-auto`. Whether a grid item, the navbar (`Navbar.tsx:192` has `overflow-x-auto`) or something else sets the 637 px is what the measurement decides.

## Task card

**T124 · Make the dashboard reflow at 390 px (and 320 px)** — S · spec — · depends T64

Files: `web/src/pages/DashboardPage.tsx`, the dashboard components it renders (`web/src/components/dashboard/*.tsx`) and `web/src/components/layout/Navbar.tsx` as the measurement dictates, `web/src/tests/frontendGuidelines.test.mjs`.

Rendering check (the frontend tests are static source scans, nothing is rendered; `AGENTS.md` requires a real check): serve a scratch copy of a completed sample and drive headless Chrome over CDP from Node 24 (the project's usual recipe: `funsuite view <results copy> --host 127.0.0.1 --port 8080 --no-browser --upload-dir <scratch> --log-dir <scratch>` from a scratch working directory, the sample chosen through `sessionStorage['funsuite_active_sample']`; a backgrounded `funsuite view` ignores SIGINT, stop it with `kill`). Take the measurements and screenshots in light **and** dark (`localStorage['fungibgc_theme']`). If the frontend was only built and tested, say so in the report.

Do:
1. **Measure first** at viewport widths 390 and 320 (CDP `Emulation.setDeviceMetricsOverride`): `document.documentElement.scrollWidth`, and the list of elements whose `getBoundingClientRect().right` exceeds `window.innerWidth` with their tag, class and width, on a real sample and on the empty state. Name the element that sets the width in the commit message.
2. Fix at the source (for a grid blow-out `min-w-0` on the grid item, `overflow-x-auto` only on the wide table/figure itself, wrapping instead of `whitespace-nowrap` where a label can wrap), not by `overflow-x: hidden` on the body, which would hide content. Keep `text-caption` (12.33 px) as the type floor, targets at least 24×24 px, dual-theme classes and the focus rings; run the same measurement on the other pages that share the layout (Explorer, Network, Visualizer, Discovery, Progress, Home) and record any that also overflow (fix those that share the cause; new cards for others).
3. Add a static test that the dashboard grid items carry `min-w-0` (or whatever the fix is) so the regression is caught without a browser, and say in the report that the rendering was checked by hand.

Verify:

```bash
npm --prefix web test && npm --prefix web run build
# then the rendering check above: scrollWidth <= innerWidth at 390 and 320, light and dark, on a real sample and on the empty state
```

Done when: `scrollWidth` equals the viewport width at 390 and 320 px on every dashboard state in both themes, the cause is named, and a test guards it.

Commit: `fix(web): let the dashboard reflow on narrow viewports`

## Reporting

End with: the `Verify` output (honest, including failures), the docs you updated, the Conventional Commits message, and the status update in `docs/remediation/README.md`.
