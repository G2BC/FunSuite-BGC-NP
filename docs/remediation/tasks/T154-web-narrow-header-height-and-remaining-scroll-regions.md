# T154 · Web: the sticky header is 200-270 px tall on a phone, the running-job pill's accessible name omits its visible words, and most scroll regions are not named for the keyboard (found in T124)

Phase 4 · effort S · depends on: T124 (`Navbar.tsx`, `index.css`) · spec: —

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, and the files listed under **Files**. Do not read the audit report or other task files.

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, and the files the card lists. Do **not** read the audit report, its journals, or other task files.
2. Budget: one task = one branch = one commit. A card lists at most ~10 files; if the work grows beyond that, stop, split the remainder into a new card in `docs/remediation/tasks/`, and commit what is done and green.
3. Rules that apply to every card: never reimplement a wrapped tool's algorithm; a missing binary/package/weight is a loud preflight failure; any value not produced by upstream carries `method: funsuite-heuristic:<name>` (T01) or is `null`; anything marked *unverified* in the card is verified against the named upstream source (fetch it) before it is coded, never guessed.
4. Every task ends with: its `Verify` commands run and their output reported honestly; docs touched in the card updated; the Conventional-Commits message printed (commit only when asked); the task's status set in `docs/remediation/README.md`.

## Why this card exists (state on 2026-10-01, after T124)

T124 made every page fit 390 px and 320 px (no sideways page scroll, nothing hidden). Three things it measured and left alone, because each is a design decision or a sweep, not part of the reflow:

1. **The sticky header takes a quarter of a phone screen.** Measured in headless Chrome (`mobile: false`, scrollbar 6 px, header `getBoundingClientRect().height`, no job running): 253 px at 320, 199 px at 360 and 390, 166 px at 430-500, 146 px at 600, and 248-270 px at 640-700 (the brand wraps to four lines beside the "About Pipeline" and "How to Use" buttons). `Navbar.tsx` is `sticky top-0` with the brand block (logo, `text-2xl` title, badge, a two-line tagline) over the tab strip, so at 390 px the reader sees about 640 px of content below it. Candidate fixes to choose between and measure: not sticky below `sm`, a smaller title (`text-xl`) and a hidden tagline below `sm`, or a single-row brand on a phone.
2. **The running-job pill's name omits its words.** The button says "Executing Steps →" (from 1024 px, T124) and its `aria-label` is "Pipeline is currently executing, click to view live telemetry": WCAG 2.2 SC 2.5.3 (Label in Name) wants the accessible name to contain the visible text. Below 1024 px only the icon is shown, so only the wide layout is affected.
3. **Scroll regions outside the dashboard are not named for the keyboard.** T124 gave the three dashboard scrollers (`TopHitsTable`, `ToolOverlapMatrix`, `MobilomeRadar`) `role="region"`, an `aria-label`, `tabIndex={0}` and the focus ring, the pattern `ChamoisClassesCard.tsx` and `DeepPkProfileCard.tsx` already use. The other `overflow-x-auto` wrappers (`ToolConsensusMatrix.tsx`, `MobilomeDeepDive.tsx`, `SyntenyTab.tsx`, `CatalyticDomainTable.tsx`, `AssemblyRibbon.tsx`, `ChemicalSpaceScatter.tsx`, `BgcDataGrid.tsx`, `DiscoveryPage.tsx` x2, `AboutPipelinePage.tsx`) hold a table or a figure; the ones whose cells carry no focusable control are unreachable by keyboard when they scroll (Chrome 130+ and Firefox focus a scroller with no focusable child on their own, Safari does not; this was not tested).

## Task card

**T154 · Compact the phone header; name the remaining scroll regions** — S · spec —

Files: `web/src/components/layout/Navbar.tsx`, the wrappers listed above, `web/src/tests/frontendGuidelines.test.mjs`.

Do:
1. Measure first (headless Chrome, both themes, `Emulation.setDeviceMetricsOverride` 320, 390, 430, 640, 700, with and without a running job: answer `*/api/pipeline/status*` through `Fetch.fulfillRequest` with `{job: {status: "running"}}`): header height and the content height left in a 390 x 844 viewport. Pick the smallest change that leaves at least 70% of the viewport to content at 390 px and keeps the brand, the theme toggle (36 px target) and the tab strip; keep desktop (1280 px) bounding boxes identical (compare every element's rect before and after, fonts blocked and animations off, as T124 did).
2. Make the pill's `aria-label` start with its visible words ("Executing Steps: the pipeline is running, open the live progress"), keep `title`, keep the icon-only form below 1024 px.
3. Give each scroll wrapper whose content has no focusable control `role="region"`, a label that names the table or figure, `tabIndex={0}` and `focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none` (the ring of T143, decision 27, with the Tailwind 3 outline class of T155; the scans in `frontendGuidelines.test.mjs` fail any other). Extend the T124 block of `frontendGuidelines.test.mjs`: every `overflow-x-auto` wrapper either is such a region or contains a focusable element.

Verify:

```bash
npm --prefix web test && npm --prefix web run build
# then the rendering check (scratch copy of ~/funsuite-demo/results/NC_007199.1, a port other than 8080): header height at 320/390/430/640/700, 1280 px rects unchanged, Tab reaches each region
```

Done when: the header leaves at least 70% of a 390 x 844 viewport to the page, the pill's name contains "Executing Steps", and a test lists every scroll wrapper as a named region or as holding a focusable control.

Commit: `fix(web): a compact header on a phone; scroll regions named for the keyboard`

## Reporting

End with: the `Verify` output (honest, including failures), the docs you updated, the Conventional Commits message, and the status update in `docs/remediation/README.md`.
