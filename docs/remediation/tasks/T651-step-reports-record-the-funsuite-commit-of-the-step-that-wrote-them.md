# T651 · Each step report records the FunSuite commit of the step that wrote it

**Status:** todo (reproducibility follow-up of T645; no decision needed)

**Feature:** run provenance (`step_reports.py` reports, `provenance.py`)

T645 records the FunSuite commit and the dirty flag in `results_manifest.json`, `final_report`, the summaries, `README.txt` and the `initialization.log` of every run (each `funsuite` command, Snakemake adapter and web job step has its own run directory under `i_logs/`). The step reports themselves (`gene_prediction.json`, `bgc_mining.json`, `bgc_annotate.json`, `chemical_structure.json`, `chemical_classification.json`, `bioactivity_properties.json`, `structure_of_record.json`) carry no commit. When a Snakemake run resumes after a code change, or one step is re-run alone with `funsuite <step>`, the tree holds steps made at different commits and only the run directories say which; `final_report` names the commit of the export alone.

## Task

1. Add `funsuite_commit`, `funsuite_dirty` and `funsuite_dirty_files` (from `provenance.current_provenance().record()`) to the `metadata` of each step report, in the one place each step writes it, additively (a report written before loads unchanged: `null` = not recorded); `models.py` -> `web/src/types/bgc.ts` -> `docs/data_dictionary.md` -> `dataIngestion.test.mjs` for any model that gains a field.
2. `final_report` lists the commit of each step next to its status (`step_status` already carries the level) and `README.txt` says so when the commits differ.
3. Unit tests with `provenance.current_provenance` patched (never the host's git); the byte-for-byte guarantee of a step report that has no provenance stays for the reports whose models are frozen by an A/B test.

## Acceptance

A tree whose steps were run at two commits says so in `final_report`; `python -m pytest -m "not integration" -q` and `npm --prefix web test` pass.

## Board review (2026-11-04)

Only resumed or mixed-commit trees need it: a run records its commit in `results_manifest.json`, `final_report`, the summaries, README and the logs (T645). Take it with T448.
