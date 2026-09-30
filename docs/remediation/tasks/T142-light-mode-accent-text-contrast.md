# T142 · Light-mode accent text fails 4.5:1: `text-cyan-600` (3.68:1 on white) appears 77 times, and other accent hues, a separator, two badges and the skip link do too (found in the end-to-end runs)

Phase 4 · effort M (a mechanical sweep over about 30 web files: over the ~10-file guideline by design) · depends on: T122, T125, T126, T140, T141 (every web file; run after them) · spec: —

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, and the files listed under **Files**. Do not read the audit report or other task files. `AGENTS.md` (frontend accessibility, dual-theme, typography and testing rules) applies to every line of this card. The focus-ring colour is **not** part of this card: it needs the user's decision and is T143.

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, and the files the card lists. Do **not** read the audit report, its journals, or other task files.
2. Budget: one task = one branch = one commit. A card lists at most ~10 files; if the work grows beyond that, stop, split the remainder into a new card in `docs/remediation/tasks/`, and commit what is done and green. (This card is a mechanical sweep: the file count is the sweep's, not a design's.)
3. Rules that apply to every card: never reimplement a wrapped tool's algorithm; a missing binary/package/weight is a loud preflight failure; any value not produced by upstream carries `method: funsuite-heuristic:<name>` (T01) or is `null`; anything marked *unverified* in the card is verified against the named upstream source before it is coded, never guessed.
4. Every task ends with: its `Verify` commands run and their output reported honestly; docs touched in the card updated; the Conventional-Commits message printed (commit only when asked); the task's status set in `docs/remediation/README.md`.

## Why this card exists (state on 2026-09-30, origin/main `878cf84`)

`AGENTS.md` asks for at least 4.5:1 for normal text and 3:1 for large text and UI components, in both themes. Contrast ratios below are computed from Tailwind's hex values (the page background is `bg-slate-50`, cards are white, the dark surfaces are `dark-900` `#0a0f18` and `dark-950` `#06090e`); the render harness of the third end-to-end session (168 views, light and dark, 1280 and 390 px, the NC_007199.1 dataset) measured the same values on screen.

| Colour | on white | on slate-50 | on slate-100 |
|---|---|---|---|
| cyan-400 / 500 / 600 | 1.81 / 2.43 / **3.68** | 1.73 / 2.32 / 3.52 | 1.65 / 2.22 / 3.36 |
| cyan-700 / 800 | 5.36 / 7.27 | 5.12 / 6.95 | 4.89 / 6.63 |
| emerald-500 / 600 / 700 | 2.54 / 3.77 / 5.48 | 2.42 / 3.60 / 5.24 | 2.32 / 3.44 / 5.01 |
| amber-500 / 600 / 700 | 2.15 / 3.19 / 5.02 | 2.05 / 3.04 / 4.80 | 1.96 / 2.91 / 4.58 |
| slate-300 (the breadcrumb "/") | 1.48 | 1.42 | 1.36 |

Usage in `web/src` (tests excluded): `text-cyan-600` **77** times (71 plain, 5 as `hover:`/`group-hover:`, 1 checkbox tint at `HomePage.tsx:753`); plain `text-cyan-500` 13 and `text-cyan-400` 4; the same problem in other hues: plain `text-emerald-600` 19, `-500` 7, `-400` 2, `text-amber-600` 9, `-500` 3, `-400` 1, `text-teal-500` 1; `bg-cyan-600` 6 (white text on cyan-600 is 3.68:1; one on the same line as `text-white`, `VisualizerPage.tsx:84`). Some of these are icon glyphs, for which 3:1 applies (cyan-600 passes); the sweep classifies each.

What the harness flagged in **light** mode: the active inspector tab labels ("Step 2: Structure & Assembly", "Step 3: Chemotaxonomy", "Step 4: Bioactivity & ADMET", "Gene & Domain Features", "starfish Mobilome Deep-Dive", "Tool Consensus Matrix", "MIBiG Synteny": 3.68:1, 8-14 views each), "Step 3 Classifier" 3.67:1, the "Orbits" toggle 3.68:1, the BGC id link `BGC_001_NC_007199.1` 3.52:1 (68 views), the NRPS / PKS / Terpene class badges 3.34:1 (32 / 16 / 18 views; their colours are the hex table `CLASS_COLORS` in `utils/colorScales.ts:66-70`), a progress "0 %" label 3.67:1, "Bypassed" 4.34:1, and the breadcrumb separator `VisualizerPage.tsx:182` (`text-slate-300 dark:text-slate-600`) 1.42:1 (66 views). In **dark** mode: the same separator 2.63:1 (66 views), the legend labels "Additional / Tailoring" 2.43:1, "Regulator / TF" 2.54:1 and "Transport / Efflux" 2.15:1 (18 views; the category colours are set at `GenomicTrackCanvas.tsx:563-565`, locate the rendered label with the harness), "Bypassed" 3.51:1. The skip link (`index.css:37`) is white on `#0891b2` (cyan-600): 3.68:1.

The existing scan (`web/src/tests/frontendGuidelines.test.mjs:217-247`) only catches bare `text-slate|gray|zinc-400`; nothing checks the accent hues, so none of this fails a test today.

## Task card

**T142 · Bring light-mode accent text to 4.5:1 and make a test keep it there** — M · spec —

Files: a sweep of about 30 files under `web/src` (`text-cyan-600` occurs in `pages/HomePage.tsx`, `ProgressPage.tsx`, `AboutPipelinePage.tsx`, `VisualizerPage.tsx`, `ExplorerPage.tsx`, `DiscoveryPage.tsx`, `DashboardPage.tsx`, `HelpPage.tsx`, and in `components/network`, `inspector`, `explorer`, `structure`, `visualizer`, `discovery`, `dashboard`, `bioactivity`, `classification`, `common`, `layout`; find them with `grep -rn 'text-cyan-600' web/src`), `web/src/utils/colorScales.ts`, `web/src/index.css` (the skip link), `web/src/tests/frontendGuidelines.test.mjs`.

Do:
1. Light-mode accent **text**: `text-cyan-600`/`-500`/`-400` become `text-cyan-700` (hover: `hover:text-cyan-800`), `text-emerald-*` and `text-amber-*` below 700 become `-700`; keep every `dark:text-*` pair unchanged (cyan-300/400 on the dark surfaces measures 10-11:1). **Icons** (a lucide glyph with `aria-hidden` and `w-`/`h-` sizing) may keep `text-cyan-600` (3:1 applies), but never `-500` or `-400`. `bg-cyan-600` with white text becomes `bg-cyan-700` (5.36:1); the skip link's `#0891b2` becomes `#0e7490`.
2. The breadcrumb "/" (`VisualizerPage.tsx:182`) is decorative: `aria-hidden="true"` and `text-slate-500 dark:text-slate-400` (or at least 3:1). Class badges (`CLASS_COLORS` and the components that draw them) and the two dark-mode legend labels: raise the text colour to 4.5:1 against the badge/legend surface in both themes (compute it; do not eyeball).
3. A new scan in `frontendGuidelines.test.mjs`, driven by a small table of Tailwind hex values (not a hard-coded class list): it fails on any plain (not `dark:`) `text-<hue>-<shade>` whose ratio on white is under 4.5:1 unless the element is an icon (`aria-hidden` plus `w-`/`h-` sizing, where 3:1 applies), on the same class under `hover:`/`group-hover:`, and on `bg-cyan-600` (or any background under 4.5:1) with `text-white`. The test file's own examples of the accepted pairs (`text-cyan-800` / `dark:text-cyan-300`, `:812-813`) stay.
4. Live check: rerun the render harness (memory `headless-chrome-app-check.md`) on the NC_007199.1 dataset and a zero-BGC one, light and dark, 1280 and 390 px; the failing list must be empty or each entry justified (an icon at 3:1). Report the before/after counts.

Verify:

```bash
grep -rn 'text-cyan-600' web/src --include='*.tsx' --include='*.ts' | wc -l        # 77 before; only justified icons remain
npm --prefix web ci
npm --prefix web test
npm --prefix web run build
# live check on a real dataset (scratch results; port 8142)
funsuite view "$RESULTS" --upload-dir "$(mktemp -d)" --host 127.0.0.1 --port 8142 --no-browser
```

Done when: no light-mode accent text is below 4.5:1 (icons at 3:1 at least), the separator, the badges, the legend labels and the skip link pass in both themes, the new scan fails on a re-introduced `text-cyan-600` text class, and the frontend tests and build pass. If the live render was not done, say so.

Commit: `fix(web): light-mode accent text at 4.5:1 (cyan/emerald/amber 700), separator, badges, skip link, and a contrast scan for the accent hues`

## Reporting

End with: the `Verify` output (honest, including failures), the docs you updated, the Conventional Commits message, and the status update in `docs/remediation/README.md`.
