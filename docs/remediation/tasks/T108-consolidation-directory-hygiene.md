# T108 · Consolidation directory hygiene: the CoreFinder rule output read as candidates, the BiG-SCAPE rule's input scope, stale `clusters/*.gbk`, Step 3's `clusters/` path (found in T105, T102, T48)

Phase 4 · effort M · depends on: T105, T102; after T106 (`step3_chemical_classifier.py`), T107 (`etl.py`, `genome_io.py`), T100 and T101 · spec: —

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, and the files listed under **Files**. Do not read the audit report or other task files.

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, and the files the card lists. Do **not** read the audit report, its journals, or other task files. If the card says "spec: C1.3", the task file already embeds that paragraph.
2. Budget: one task = one branch = one commit. A card lists at most ~10 files; if the work grows beyond that, stop, split the remainder into a new card in `docs/remediation/tasks/`, and commit what is done and green.
3. Rules that apply to every card: never reimplement a wrapped tool's algorithm; a missing binary/package/weight is a loud preflight failure; any value not produced by upstream carries `method: funsuite-heuristic:<name>` (T01) or is `null`; anything marked *unverified* in the card is verified against the named upstream source (fetch it) before it is coded, never guessed; a wrapper that cannot run on this host is marked unverified in its docstring and README.
4. Every task ends with: its `Verify` commands run and their output reported honestly; docs touched in the card updated; the Conventional-Commits message printed (commit only when asked); the task's checkbox ticked in `docs/remediation/README.md`.
5. Statuses in `docs/remediation/README.md`: `todo` / `in-progress (branch)` / `done (commit)` / `blocked (why)`.

## Standing rules

never reimplement a wrapped tool's core algorithm; a missing binary/package/weight is a loud preflight failure, never a silent fallback; any value not produced by the upstream tool says so in its `method`/provenance field; a wrapper that cannot be exercised on this host is marked **unverified pending an environment where the real tool is present**. Efforts: S < 1 day, M 1–3 days, L 3–7 days, XL > 1 week.

## Why this card exists (state on 2026-09-29, tip `322d859`; T105 moved the consolidation's own runs under `consolidated/`)

Four problems around which files consolidation and its neighbours read or leave behind. They share `etl.py`, `bigscape.py`, `genome_io.py` and the Step 3 lookup, so one branch fixes them in this order (10, 12, 13, 11); if the budget runs out, commit 10 and 12 and split the rest.

- **(10) The `corefinder_annotation` rule's output is read as candidate BGCs at 0..0.** `ConsolidationEngine.extract_predictions` skips `consolidated`, `logs`, `structures`, `bioactivity`, `classification`, `mibig_blast` and `bigscape` (`etl.py:385`) but not `corefinder`, and `CoreFinderParser` is registered in `ALL_PARSERS`. Its `can_parse` accepts a directory with `*_corefinder_summary.{tsv,json}` or `manifest.tsv` (`parsers/corefinder.py:17-24`); its records carry no coordinates: `start=0, end=0` (`:76-77` and `:143-144`, "resolved during interval unification with upstream antiSMASH regions", which never happens). The merger sets them aside as "unplaced" (`merger.py:79-82`, and reuses them only for gene roles at `:314`), but they stay in `raw_bgcs`, so they are also (a) MIBiG-queried, from their `gene_annotations` (`mibig_blast.py` protein source 3), (b) staged for BiG-SCAPE: `stage_predicted_bgcs` slices `parent_rec[0:0]` (`bigscape.py:486-487`, `s_idx = max(0, start - 1)`, `e_idx = min(len(seq), end)`), an empty candidate (read from the code, not run), and (c) counted in `tools_detected`. This is reachable whenever `results/<sample>/corefinder/` exists: the rule, `funsuite corefinder`, or `funsuite mine --run-corefinder` before T105 moved consolidation's own run. Careful: in the Snakemake route `run_consolidation.py` passes only `skip_corefinder` and `consolidate_sample` defaults `run_corefinder=False`, so there this parser is the only way the rule's CoreFinder output reaches the report (as gene roles, through `merger.py:314`). That use must keep working; only the candidate-BGC side effects go.
- **(11) `bigscape_clustering` reads every `.gbk` under the sample.** `funsuite bigscape results/<sample>` runs BiG-SCAPE with `--include-gbk '*'` on `bigscape_input_files(input_dir)` = `glob("**/*.gbk", recursive=True)` (`bigscape.py:592-594`), and the rule passes the whole `results/<sample>/` (`workflow/scripts/run_bigscape.py`: `input_path = Path("results") / sample`). After a consolidation the set also holds `consolidated/*.gbk` (the whole annotated assembly), `consolidated/clusters/*.gbk`, `consolidated/predicted_bgcs/*.gbk`, and on a rerun the rule's own `bigscape/` output, so the rule's input depends on whether consolidation ran first. `docs/step_01_bgc_mining.md:152` records it as "known, not fixed".
- **(12) Stale cluster files survive.** `export_cluster_genbanks` (`consolidation/genome_io.py:917-1030`) does `clusters_dir.mkdir(exist_ok=True)` and writes `<consolidated_id>.gbk` per BGC, never removing what an earlier run left. Consolidated ids (`BGC_001`, ...) are renumbered on every run, so a stale `clusters/BGC_014.gbk` from an earlier, larger run stays: CoreFinder reads the directory (`corefinder.find_corefinder_inputs(clusters_dir)` in `etl.py:786`), and a BGC that moved from usable to excluded keeps its old file in `clusters/`. (`bigscape.stage_predicted_bgcs` already clears its own `*.gbk`, `:434-435`.)
- **(13) Step 3 looks where nothing is written.** `Step3ChemicalClassifier._find_bgc_genbank` reads `sample_dir / "clusters"` (`step3_chemical_classifier.py:292`), but consolidation writes `<sample>/consolidated/clusters/` (`etl.py:753`, `target_out / "clusters"`); nothing writes `<sample>/clusters/`, so branch 1 of the lookup never fires. Since T102 the fallback is the antiSMASH region found by coordinates, so a BGC that no antiSMASH region overlaps (f-BGM, FunBGCeX, icsBGC, CASSIS candidates) gets "no region GenBank file located by its coordinates" and BGC-MAC/CHAMOIS skip it, although its sliced `consolidated/clusters/<id>.gbk` exists. It is only safe to read those files once (12) is fixed: a stale file of the same id would be taken for another BGC's region.

## Task card

**T108 · Consolidation directory hygiene** — M · spec — · depends T105, T102 (run after T106, T107, T100, T101)

Files: `src/funsuite_bgc_np/consolidation/etl.py` (`extract_predictions`, `ignored_names`), `src/funsuite_bgc_np/consolidation/parsers/corefinder.py`, `src/funsuite_bgc_np/consolidation/merger.py` (only if the unplaced handling moves), `src/funsuite_bgc_np/consolidation/genome_io.py` (`export_cluster_genbanks`), `src/funsuite_bgc_np/bigscape.py` (`bigscape_input_files`), `src/funsuite_bgc_np/step3_chemical_classifier.py` (`_find_bgc_genbank`), `tests/test_consolidation.py`, `tests/test_bigscape.py`, `tests/test_step3.py`, `docs/step_01_bgc_mining.md`, `docs/step_03_chemical_classification.md`. Over ~10 files: split item 13 into its own card at the start if needed (protocol 2).

Do:
1. **(10)** A record without a span is never a candidate BGC. `extract_predictions` returns the CoreFinder records apart from the candidates (or marks them unplaced) so they reach neither `annotate_raw_bgcs_with_mibig`, nor `stage_predicted_bgcs`, nor the `tools_detected` list of candidate producers. Check `docs/step_01_bgc_mining.md` §2.3 for what the rule's CoreFinder output is *for* (gene roles of genes inside consolidated BGCs, via `integrate_corefinder_results`); keep exactly that use (establish first which route feeds gene roles in the Snakemake route: `run_consolidation.py` and `consolidate_sample(run_corefinder=...)`), and say in the docs which one it is. A `results/<sample>/corefinder/` made by the rule must give the same consolidated candidates as a sample without it.
2. **(12)** `export_cluster_genbanks` removes the `*.gbk` files that an earlier run of it wrote into `clusters/` and `clusters_excluded/` before writing (only `*.gbk` inside those two directories, which consolidation owns; never a recursive delete of anything else). Test: a first run with 3 BGCs, a second with 2, leaves 2 files.
3. **(13)** Step 3 looks in `consolidated/clusters/` (one constant shared with the writer in `etl.py`), and accepts a file only when its record says it is the BGC's slice: the writer puts `Consolidated BGC <id> on <scaffold>:<start>-<end> (...)` into the record's DEFINITION (`genome_io.py:972-975`); compare scaffold and span with the BGC being classified, and treat a mismatch (or a file written before this card) as "not this BGC's region" with the reason, never as a match by file name. The antiSMASH-by-coordinates lookup (T102) stays the next step.
4. **(11)** Define the rule's BiG-SCAPE input instead of "whatever `.gbk` lies under the sample". Which files BiG-SCAPE should read from antiSMASH's output (region files only, or also the whole-genome GenBank) is checked in the installed 2.0.3 (`big_scape/file_input`, the `--include-gbk` / `--include-gbk-str` handling) and in its documentation before the filter is written, not assumed. Exclude the directories that are not mining-tool outputs (`consolidated/`, `bigscape/`, `predicted_bgcs/`, `mibig_blast/`, `corefinder/`, `logs/`, `structures/`, `classification/`, `bioactivity/`) through one constant shared with `extract_predictions`' `ignored_names`, keep the input file list in the run's manifest (the cache key already hashes every input), and make the same set the rule's declared input in `workflow/rules/step_01_bgc_mining.smk` if it changes. A rerun after consolidation must read the same set as the first run (assert it with a test on a temp tree). Update `docs/step_01_bgc_mining.md:152` from "known, not fixed" to what now holds.

Verify:

```bash
conda activate funsuite-bgc-np
python -m pytest tests/test_consolidation.py tests/test_bigscape.py tests/test_step3.py tests/test_workflow_patterns.py -q
python -m pytest -m "not integration" -q
ruff check src workflow tests
snakefmt --check workflow Snakefile
snakemake -n --configfile .tests/integration/config/config.yaml
# (10) a rule-made corefinder/ adds gene roles but no candidate (same BGC count and spans): consolidate a sample that has one (funsuite corefinder results/<sample> makes one), with and without it
S="$(mktemp -d)"; mkdir "$S/with" "$S/without"; cp -R results/GCA_014839625.1 "$S/with/"; cp -R results/GCA_014839625.1 "$S/without/"; rm -rf "$S/without/GCA_014839625.1/corefinder"
for v in with without; do funsuite consolidate "$S/$v/GCA_014839625.1" --skip-bigscape --skip-mibig-blast --log-dir "$S/logs-$v"; done
jq -S '[.total_consolidated_bgcs, [.bgcs[] | [.scaffold, .max_start, .max_end]]]' "$S/with/GCA_014839625.1/consolidated/fungi_bgc_consolidated.json" "$S/without/GCA_014839625.1/consolidated/fungi_bgc_consolidated.json"
# (12) two consolidations with fewer BGCs the second time leave only the second set in consolidated/clusters/
# (13) funsuite classify on a sample whose BGCs include non-antiSMASH candidates: the BGC-MAC region column is filled for them
```

Done when: a spanless CoreFinder record is never a candidate, `consolidated/clusters/` holds exactly the last run's files, Step 3 finds a BGC's slice there and refuses one that describes another span, the BiG-SCAPE rule reads the same input before and after a consolidation, and the docs say so.

Commit: `fix(consolidation): keep spanless CoreFinder records, stale cluster files and foreign inputs out of the candidate set`

## Reporting

End with: the `Verify` output (honest, including failures), the docs you updated, the Conventional Commits message, and the status update in `docs/remediation/README.md`.
