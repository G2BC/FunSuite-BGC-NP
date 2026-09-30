# T140 · Web: a loaded dataset with zero BGCs still gets the "No Consolidated Dataset Loaded" screen on four pages, and the launcher checks the installation only after an upload (found in the end-to-end runs)

Phase 4 · effort M · depends on: T122, T125, T126 (`HomePage.tsx`, `web/src/tests/frontendGuidelines.test.mjs`); before T141 and T142 · spec: —

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, and the files listed under **Files**. Do not read the audit report or other task files. `AGENTS.md` (frontend accessibility, dual-theme, typography, testing and mock-data rules) applies to every line of this card.

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, and the files the card lists. Do **not** read the audit report, its journals, or other task files.
2. Budget: one task = one branch = one commit. A card lists at most ~10 files; if the work grows beyond that, stop, split the remainder into a new card in `docs/remediation/tasks/`, and commit what is done and green.
3. Rules that apply to every card: never reimplement a wrapped tool's algorithm; a missing binary/package/weight is a loud preflight failure; any value not produced by upstream carries `method: funsuite-heuristic:<name>` (T01) or is `null`; anything marked *unverified* in the card is verified against the named upstream source before it is coded, never guessed.
4. Every task ends with: its `Verify` commands run and their output reported honestly; docs touched in the card updated; the Conventional-Commits message printed (commit only when asked); the task's status set in `docs/remediation/README.md`.

## Why this card exists (state on 2026-09-30, origin/main `878cf84`)

Two web findings of the third end-to-end session, verified today against `web/src`.

**(d) Zero-BGC dataset, four pages.** Session 3 fixed only the dashboard: `DashboardPage.tsx:33-64` renders "No consolidated BGCs in <sample>" (with the tools that reported and the starfish captains) when `bgcs.length === 0 && report.sample_id`, and keeps "No Consolidated Dataset Loaded" (`:66`) for no dataset. The other pages test `bgcs.length === 0` alone: `ExplorerPage.tsx:28`, `DiscoveryPage.tsx:54` (the Step 2-4 views) and `components/network/GcfNetworkGraph.tsx:424` (the network page) each show "No Consolidated Dataset Loaded ... upload a fungal genome sequence", which reads as a failed run for a finished sample whose tools called no BGC. `VisualizerPage.tsx:77-88` says "No biosynthetic gene cluster selected" with a button to the Explorer, which then shows the same screen. There is no shared empty-state component (`CLAUDE.md`: states are inlined per page).

**(c) The launcher checks the installation late.** `HomePage.tsx:229-247` fetches `GET /api/tools/availability` (`fetchLauncherToolAvailability`, `services/api.ts:236-243`) only `if (isConfiguring)`, that is once a genome has been staged by an upload; the CPU count (`:208`) and the environment warning (`:221`) are fetched on mount. The endpoint runs seven health checks per request, none cached (`server/pipeline_runner.py:672-710`: `cassis`, `smips`, `smips_perl_problems`, `icsbgc`, the icsBGC anchor scan, `deeppk`, `chamois`; a Nextflow probe alone has a 300 s limit, `cassis.py:914-925`), so after the upload the cards for icsBGC, SMIPS, CASSIS, CHAMOIS and Deep-PK read "Checking this server's installation…" (`HomePage.tsx:255`, `:819`, `:1000`, `:1050`) for as long as the checks take, while the user is already choosing tools. The latency itself has not been measured.

## Task card

**T140 · One zero-BGC notice on every page, and the launcher asks about the installation on load** — M · spec —

Files: `web/src/components/common/NoBgcNotice.tsx` (new), `web/src/pages/DashboardPage.tsx`, `web/src/pages/ExplorerPage.tsx`, `web/src/pages/DiscoveryPage.tsx`, `web/src/pages/VisualizerPage.tsx`, `web/src/components/network/GcfNetworkGraph.tsx`, `web/src/pages/HomePage.tsx`, `web/src/tests/frontendGuidelines.test.mjs`; `README.md` / `docs/` only if a described behaviour changes.

Do:
1. A shared, dual-theme `NoBgcNotice` ("The run finished and this dataset is loaded, but no mining tool called a candidate BGC in <sample>. Tools that reported: ...") used by the dashboard (replacing its inline block), Explorer, Discovery, Network and Visualizer when `report.sample_id` is set and `bgcs.length === 0`. The "No Consolidated Dataset Loaded" screens stay for no dataset. No mock data, no invented counts. Semantics: `<section aria-labelledby>` and a heading, `type="button"` buttons with the focus-visible ring, text at least 12.33px, contrast at least 4.5:1 in both themes (use `text-cyan-700`/`text-slate-600` on light: see T142).
2. `HomePage.tsx` requests the availability on mount, next to the CPU count and the environment warning, keeps the result for the life of the page and keeps the existing error text on failure; it is refreshed when the user returns from a finished job. Measure the endpoint (`time curl -s http://127.0.0.1:<port>/api/tools/availability`) and write the number in the commit message; only if it is slow (seconds) add a short server-side cache in `pipeline_runner.launcher_tool_availability` (it must not outlive a `funsuite setup`, which needs the server restarted anyway: say so) — otherwise do not.
3. `frontendGuidelines.test.mjs`: the component exists and the five pages use it; `HomePage.tsx` calls `fetchLauncherToolAvailability` outside the `isConfiguring` effect.
4. Live check with headless Chrome (recipe in the memory file `headless-chrome-app-check.md`): a real zero-BGC sample (session 3 built one: a web job with only starfish ticked on the 120 kb slice `[2300000:2420000]` of NC_007199.1, 15 s, 0 BGCs, 0 captains) on `#/dashboard`, `#/bgcs`, `#/discovery`, `#/network`, `#/bgcs/<id>`, light and dark, 1280 and 390 px, and the launcher's first paint after an upload with the availability already resolved.

Verify:

```bash
npm --prefix web ci
npm --prefix web test
npm --prefix web run build
# live check (serve a scratch results directory that holds one zero-BGC sample; never the real results/)
funsuite view "$RESULTS" --upload-dir "$(mktemp -d)" --host 127.0.0.1 --port 8140 --no-browser
# open http://127.0.0.1:8140/#/bgcs and the other four routes; then upload a genome and watch the launcher cards
```

Done when: a finished sample with no BGC never shows "No Consolidated Dataset Loaded" on any page, all five pages say what ran and found nothing, the launcher shows the tools' readiness as soon as the genome is staged (no "Checking..." beyond the request itself), and the frontend guideline tests pass. If the live check was not run, say so.

Commit: `fix(web): one zero-BGC notice on every page and a launcher that checks the installation on load`

## Reporting

End with: the `Verify` output (honest, including failures), the docs you updated, the Conventional Commits message, and the status update in `docs/remediation/README.md`.
