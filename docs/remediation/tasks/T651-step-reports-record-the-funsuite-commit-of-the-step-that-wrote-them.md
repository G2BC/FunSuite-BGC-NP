# T651 · Each step report records the FunSuite commit of the step that wrote it

**Status:** done (t448-t651-run-manifest-and-step-commit, this commit; the seven reports are stamped, the merge, `final_report`, `README.txt` and the manifest name a mixed tree; unit tier and node tests green; no live run: the writers are exercised on tiny trees)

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

## Outcome

`provenance.stamp_step` / `step_record` put `funsuite_commit`, `funsuite_dirty` and `funsuite_dirty_files` in the `metadata` of the Step 0 (`finalize_report`), BGC Mining (`consolidate_sample`), BGC Annotate (`run_bgc_annotate`), Chemical Structure, Chemical Classification and Bioactivity & Properties reports, each in the one place it builds the report, and in the new `StructureOfRecordReport.metadata` of the join (`extra="forbid"` model: an optional field, `{}` for an older join). The server's merge validates them as `StepProvenance` and writes `metadata.step_provenance` (by step id; a report written before has no entry; a record that breaks the contract is a warning). `final_report` gains `step_provenance`, `commits`, `mixed_commits` and `dirty_steps` (absent when no step recorded its code; the schema lists them), `README.txt` a `WARNING:` paragraph when the commits differ and another for steps written with uncommitted changes, and the manifest's `run` block (T448) the same summary with each step's commit in `steps`. `provenance.commits_summary` is the one rule: `not_available` is no commit, `mixed_commits` is `null` when none is known. Data contract: `models.py` (`StepProvenance`, `StructureOfRecordReport.metadata`) -> `bgc.ts` (`StepProvenance`, `ReportMetadata.step_provenance`) -> `docs/data_dictionary.md` (§16.P, §16.P.1, §7.Y2, the six `metadata` rows) -> `dataIngestion.test.mjs`.

Known and intended: a step report's bytes now change with the commit, so BGC Annotate's `context_ingest` cache (keyed on BGC Mining's report sha256) and the join's staleness check (the sha256 of the two reports it was made from) see a step re-run at another commit as changed. A report whose model is frozen by an A/B test is not affected: none of the stamped `metadata` dicts was frozen (Chemical Structure's `TierAStructurePrediction` records are untouched; its report-level `metadata` gains three keys).
