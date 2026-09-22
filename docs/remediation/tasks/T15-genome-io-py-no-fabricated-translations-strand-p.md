# T15 · `genome_io.py`: no fabricated translations; strand/phase

Phase 2 · effort M · depends on: — · spec: C1.10(2)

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

**T15 · `genome_io.py`: no fabricated translations; strand/phase** — M · spec C1.10(2)
Files: `src/funsuite_bgc_np/consolidation/genome_io.py:330,353,394-396,427,480-590,796-818,815,867,893,897`, `tests/test_consolidation.py:572-600,742-800`, `docs/data_dictionary.md` (GenBank export note).
Do: never write `"M"+"A"*n`: if a translation cannot be derived, omit `/translation`, add `/pseudo` + `/note="translation unavailable"` and exclude the feature from CoreFinder/BiG-SCAPE input; synthetic `"N"*len` records get `/note="synthetic placeholder"` and are excluded likewise; sort minus-strand segments descending before `CompoundLocation`; apply the first segment's phase before `translate()`; replace regex taxonomy scraping with sample-sheet fields (fallback `null`); add tests: minus-strand two-exon CDS, phase-1 CDS, missing sequence.
Verify: `pytest tests/test_consolidation.py -q`; translate a known minus-strand multi-exon gene from `.tests/integration/data/genomes/test_sample/test_sample.gbk` and compare to BioPython's own `feature.translate`.
Done when: no exported protein is fabricated or scrambled.
Commit: `fix(consolidation): stop fabricating translations; fix exon order and phase in CDS translation`

## Specification (from the audit report, Section C1.10(2))

**C1.10 Consolidation ("comBGC") — effort M (relabel; wrap only if genuinely wanted).** (1) Relabel everywhere: `sweep_combgc_windows` → `sweep_consensus_windows`, `TestComBgcSweepingLogic`, `run_consolidation.py:3,33`, `README.md:304,356-357`, `docs/step_01:116`, `data_dictionary.md:349`, `job_manager.py:21`, `ProgressPage.tsx:94-95,393`, `HelpPage.tsx:84,182`, `HomePage.tsx:475,573`, `FacetedFilters.tsx:115,120`, `BgcMacProbabilityBar.tsx:65,70`; delete the comBGC card with the fabricated DOI (`AboutPipelinePage.tsx:111-117`) and the dead `Consolidator` class (`consolidator.py:274-582`). Record `method: funsuite-consensus` (C0.1). (2) Fix `genome_io.py`: raise (or write `/pseudo` + `/note`) instead of poly-alanine translations (:815,867,893,897); sort minus-strand segments descending before `CompoundLocation` (:394-396); apply phase before `translate()` (:427); replace regex taxonomy scraping (:480-590) with explicit sample-sheet metadata. Fix `CLASS_MAP` `dmats`/`prenyltransferase` → Alkaloid (`ontology.py:54-56`); make `find_parser_for_tool` exact-match (`parsers/__init__.py:54-60`). (3) Only if comBGC is wanted: vendor nf-core/funcscan `bin/comBGC.py` 0.6.3 under `third_party/combgc/` (no bioconda package; PyPI `combgc` 0.6.9 is a different fork), parse `combgc_summary.tsv` with header `sample_id, contig_id, Prediction_tool, Product_class, BGC_probability, BGC_complete, BGC_start, BGC_end, BGC_length, BGC_region_contig_ids, CDS_count, PFAM_domains, MIBiG_ID, InterPro_ID`; cite Frangenberg et al. 2023, DOI 10.5281/zenodo.7643099.

## Reporting

End with: the `Verify` output (honest, including failures), the docs you updated, the Conventional Commits message, and the status update in `docs/remediation/README.md`.
