# T78 · Web: starfish candidate captains and single-genome empty states

Phase 4 · effort M · depends on: T30,T77 · spec: C1.1, amended 2026-09-24 (single-genome scope, board decision 7)

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, and the files listed under **Files**. Do not read the audit report or other task files.

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, and the files the card lists. Do **not** read the audit report, its journals, or other task files. If the card says "spec: C1.3", the task file already embeds that paragraph.
2. Budget: one task = one branch = one commit. A card lists at most ~10 files; if the work grows beyond that, stop, split the remainder into a new card in `docs/remediation/tasks/`, and commit what is done and green.
3. Rules that apply to every card: never reimplement a wrapped tool's algorithm; a missing binary/package/weight is a loud preflight failure; any value not produced by upstream carries `method: funsuite-heuristic:<name>` (T01) or is `null`; anything marked *unverified* in the card is verified against the named upstream source (fetch it) before it is coded, never guessed; a wrapper that cannot run on this host is marked unverified in its docstring and README.
4. Every task ends with: its `Verify` commands run and their output reported honestly; docs touched in the card updated; the Conventional-Commits message printed (commit only when asked); the task's checkbox ticked in `docs/remediation/README.md`.
5. Statuses in `docs/remediation/README.md`: `todo` / `in-progress (branch)` / `done (commit)` / `blocked (why)`.

## Standing rules

never reimplement a wrapped tool's core algorithm; a missing binary/package/weight is a loud preflight failure, never a silent fallback; any value not produced by the upstream tool says so in its `method`/provenance field; a wrapper that cannot be exercised on this host is marked **unverified pending an environment where the real tool is present**. Efforts: S < 1 day, M 1–3 days, L 3–7 days, XL > 1 week.

## Scope: one genome (board decision 7, 2026-09-24)

FunSuite runs starfish on one genome with no comparison genomes. The data the web can show is:

- `report.starfish_captains`: candidate captains with coordinates, strand, `sketch` neighbourhood and captain family (a `YRsuperfams.p1-512.hmm` profile name, or `null`), all from starfish;
- `bgc.mobilome.nearest_captain`: a distance and side, labelled `funsuite-heuristic:captain-proximity` (T77).

Element boundaries, DRs, TIRs, target sites, cargo, naves and haplotypes are **never** available: starfish finds them by comparing genomes. `is_starship_linked` is always `false`, and `tir_boundaries`, `element_id` and `mobilome_elements` are always empty.

## Why this card exists

The current views are element-shaped and would stay blank or mislead:

- `MobilomeDeepDive.tsx` shows "No Direct Starship Mobilome Association" whenever `is_starship_linked` is false, and otherwise draws `tir_boundaries`.
- `GenomicTrackCanvas.tsx` draws a "Starship Transposons & TIRs" track.
- `MobilomeRadar.tsx` counts Starship-linked BGCs.
- `HomePage.tsx` locks `starfish` in the launcher as "not yet wrapped".

## Task card

**T78 · Web: starfish candidate captains and single-genome empty states**: M · spec C1.1 (amended) · depends T30,T77

Files: `web/src/pages/HomePage.tsx`, `web/src/components/inspector/MobilomeDeepDive.tsx`, `web/src/components/visualizer/GenomicTrackCanvas.tsx`, `web/src/components/dashboard/MobilomeRadar.tsx`, `web/src/pages/AboutPipelinePage.tsx`, `web/src/pages/HelpPage.tsx`, `web/src/types/bgc.ts`, `web/src/tests/frontendGuidelines.test.mjs`, `web/src/tests/starfishScope.test.mjs` (new).

Do:

1. **Captains.** Show `starfish_captains` in the mobilome views:
   - contig, 1-based coordinates, strand and neighbourhood;
   - captain family by its profile name, with "no family hit" when `null`;
   - the label "Candidate captain (starfish Gene Finder)".

   Never use "Starship", "element" or "transposon" for these records.
2. **BGC inspector.** Show `nearest_captain` as "Nearest candidate captain: <gene> (<family>), <n> bp, on its 3′/5′ side", with a "FunSuite heuristic: distance only" badge. Show no "Starship-linked" or "cargo" claim.
3. **One empty-state message** for every place that would show element boundaries, DR/TIR, cargo, navis or haplotype: "Not computed. starfish delimits Starship elements by finding the same site empty in another genome; FunSuite analyses one genome." It must be dual-theme and accessible (AGENTS.md).
4. **Delete the element-shaped rendering:**
   - the TIR bracket track in `GenomicTrackCanvas.tsx`, replaced by a candidate-captain marker track;
   - the "Starship-linked" counters in `MobilomeRadar.tsx`;
   - the TypeScript-only `MobilomeContext` fields that no producer emits (`captain_family`, `tsd_sequence`, `hgt_confidence`, `cargo_genes`; listed as "not produced" in T77).
5. **Launcher.** Make `starfish` selectable in `HomePage.tsx`, with the description "Finds and classifies candidate Starship captains in one genome (starfish Gene Finder). Element boundaries need other genomes and are not computed." Update the About and Help pages to match. On `HelpPage.tsx` this covers:
   - the KPI banner's "Starship mobilome linkage count";
   - the "Starship Mobilome Radar" entry;
   - the "Starship mobile element linkage" filter;
   - the "Mobilome Context" entry promising TIRs, TSDs and cargo boundaries;
   - the "Starship Mobile Element" glossary term.

   On `AboutPipelinePage.tsx`, update the Starfish `role` and `statusNote`.

Tests:

- `starfishScope.test.mjs` (static scan, like the existing tests):
  - the empty-state sentence is present in `MobilomeDeepDive.tsx`;
  - no component reads `tir_boundaries`, `dr_sequence` or `element_id`;
  - the launcher description contains "one genome";
  - the heuristic badge text sits next to `nearest_captain`.
- `frontendGuidelines.test.mjs` passes, and is extended if a new pattern is added.

Verify:

```bash
npm --prefix web test
npm --prefix web run build
funsuite view --host 127.0.0.1 --port 8080 --no-browser
```

Then check by hand with a consolidated JSON built from the T31 fixture: the dashboard, the BGC inspector and the visualizer, in light and dark themes. The frontend tests are source scans, so this manual check is the only proof of rendering. Say so if it was not done.

Done when: the web shows candidate captains and their families, every missing element-level value has the single-genome empty state, and no view says or draws a Starship element.

Commit: `feat(web): show starfish candidate captains with single-genome empty states`

## Hand-off from T30

T30 wrapped the single-genome chain, but two texts outside the files above still say starfish is not wrapped. Update them with the launcher unlock:

- `src/funsuite_bgc_np/server/job_manager.py`: the comment above the tool list and the label `"Starfish (Mobilome/HGT — disabled: wrapper pending)"`.
- `web/src/pages/ProgressPage.tsx`: the Step 1 tool summary ("CASSIS & SMIPS and Starfish are disabled until their wrappers land").

## Reporting

End with: the `Verify` output (honest, including failures), the docs you updated, the Conventional Commits message, and the status update in `docs/remediation/README.md`.
