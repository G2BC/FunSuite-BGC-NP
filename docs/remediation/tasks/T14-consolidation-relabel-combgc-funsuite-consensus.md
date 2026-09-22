# T14 · Consolidation: relabel comBGC

Phase 2 · effort M · depends on: T01 · spec: C1.10(1)

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, and the files listed under **Files**. Do not read the audit report or other task files.

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, and the files the card lists. Do **not** read the audit report, its journals, or other task files. If the card says "spec: C1.3", the task file already embeds that paragraph.
2. Budget: one task = one branch = one commit. A card lists at most ~10 files; if the work grows beyond that, stop, split the remainder into a new card in `docs/remediation/tasks/`, and commit what is done and green.
3. Rules that apply to every card: never reimplement a wrapped tool's algorithm; a missing binary/package/weight is a loud preflight failure; any value not produced by upstream carries `method: funsuite-heuristic:<name>` (T01) or is `null`; anything marked *unverified* in the card is verified against the named upstream source (fetch it) before it is coded, never guessed; a wrapper that cannot run on this host is marked unverified in its docstring and README.
4. Every task ends with: its `Verify` commands run and their output reported honestly; docs touched in the card updated; the Conventional-Commits message printed (commit only when asked); the task's checkbox ticked in `docs/remediation/README.md`.
5. Statuses in `docs/remediation/README.md`: `todo` / `in-progress (branch)` / `done (commit)` / `blocked (why)`.

Dependencies are minimal by design: Phase 1 cards unblock everything; Phase 2 cards (relabel/delete) need only T01; Phase 3 wrappers need T01–T04 and, where noted, T06/T34.

## Standing rules

never reimplement a wrapped tool's core algorithm; a missing binary/package/weight is a loud preflight failure, never a silent fallback; any value not produced by the upstream tool says so in its `method`/provenance field; a wrapper that cannot be exercised on this host is marked **unverified pending an environment where the real tool is present**. Efforts: S < 1 day, M 1–3 days, L 3–7 days, XL > 1 week.

## Task card

**T14 · Consolidation: relabel comBGC** — M · spec C1.10(1) · depends T01
Files: `src/funsuite_bgc_np/consolidation/consolidator.py` (rename `sweep_combgc_windows`; delete dead `Consolidator` class :274-582), `consolidation/__init__.py:4,71`, `consolidation/merger.py`, `workflow/scripts/run_consolidation.py:3,33`, `scripts/run_step1_etl.py:4,49`, `src/funsuite_bgc_np/server/job_manager.py:21`, `web/src/pages/ProgressPage.tsx:94-95,393`, `web/src/pages/AboutPipelinePage.tsx:111-117`, `web/src/pages/HelpPage.tsx:84,182`, `web/src/pages/HomePage.tsx:475,573`, `web/src/components/filters/FacetedFilters.tsx:115,120`, `web/src/components/*/BgcMacProbabilityBar.tsx:65,70`, `README.md:304,356-357`, `docs/step_01_bgc_mining.md:116`, `docs/data_dictionary.md:349`, `tests/test_consolidator.py:201`.
Do: rename to `sweep_consensus_windows` / "FunSuite Consensus Merger"; write `method: funsuite-consensus` on every consolidated BGC; delete the comBGC card and DOI.
Verify: `pytest tests/test_consolidator.py tests/test_consolidation.py -q`; `npm --prefix web test && npm --prefix web run build`; `grep -rni combgc src/ web/src docs README.md` → none.
Done when: the name comBGC appears nowhere.
Commit: `refactor(consolidation): relabel native consensus engine; drop comBGC attribution`

## Specification (from the audit report, Section C1.10(1))

**C1.10 Consolidation ("comBGC") — effort M (relabel; wrap only if genuinely wanted).** (1) Relabel everywhere: `sweep_combgc_windows` → `sweep_consensus_windows`, `TestComBgcSweepingLogic`, `run_consolidation.py:3,33`, `README.md:304,356-357`, `docs/step_01:116`, `data_dictionary.md:349`, `job_manager.py:21`, `ProgressPage.tsx:94-95,393`, `HelpPage.tsx:84,182`, `HomePage.tsx:475,573`, `FacetedFilters.tsx:115,120`, `BgcMacProbabilityBar.tsx:65,70`; delete the comBGC card with the fabricated DOI (`AboutPipelinePage.tsx:111-117`) and the dead `Consolidator` class (`consolidator.py:274-582`). Record `method: funsuite-consensus` (C0.1). (2) Fix `genome_io.py`: raise (or write `/pseudo` + `/note`) instead of poly-alanine translations (:815,867,893,897); sort minus-strand segments descending before `CompoundLocation` (:394-396); apply phase before `translate()` (:427); replace regex taxonomy scraping (:480-590) with explicit sample-sheet metadata. Fix `CLASS_MAP` `dmats`/`prenyltransferase` → Alkaloid (`ontology.py:54-56`); make `find_parser_for_tool` exact-match (`parsers/__init__.py:54-60`). (3) Only if comBGC is wanted: vendor nf-core/funcscan `bin/comBGC.py` 0.6.3 under `third_party/combgc/` (no bioconda package; PyPI `combgc` 0.6.9 is a different fork), parse `combgc_summary.tsv` with header `sample_id, contig_id, Prediction_tool, Product_class, BGC_probability, BGC_complete, BGC_start, BGC_end, BGC_length, BGC_region_contig_ids, CDS_count, PFAM_domains, MIBiG_ID, InterPro_ID`; cite Frangenberg et al. 2023, DOI 10.5281/zenodo.7643099.

## Reporting

End with: the `Verify` output (honest, including failures), the docs you updated, the Conventional Commits message, and the status update in `docs/remediation/README.md`.
