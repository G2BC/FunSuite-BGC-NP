# T252 · Five steps: persisted names by function; old results trees not read

**Status:** done (t252-five-steps-persisted-names-by-function, <this commit>; unit 3955 passed, web 982/964 pass/18 skipped as on the base, ruff 0, snakefmt clean, Snakemake DAG of the integration config identical to the base but for the renamed paths, a real CLI re-run of Steps 3-5 on a copy of the demo NC_007199.1 tree (BGC-MAP, BGC-MAC and ClassyFire skipped) and a headless-Chrome render of the BGC page and the Step pages on it, 1280/390 px, light/dark; not verified: a real Snakemake job and a web job; `Step1_Domain` left for a decision, card T301)

**Feature:** Five steps

Five steps, phase 1 · effort M · depends on: T251 · spec: `docs/pipeline_five_steps.md` (written by T249) §legacy policy

**Order.** After T251; before T253.

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, the spec named above and the files listed under **Files**.

## Decided (the user, 2026-10-19)

- **30 (D1)** five steps: 1 bgc-mining, 2 bgc-annotate (new), 3 chemical-structure, 4 chemical-classification, 5 bioactivity-properties; numbers only in UI badges, stage order and docs titles; names by function in code and interface; numeric names removed outright; Steps 2 and 3 run in parallel; old results need not load.
- **31 (D2)** per-gene evidence under `results/{sample}/bgc_annotate/` plus a summary block per gene and per BGC in the consolidated report (`models.py` → `bgc.ts` → `docs/data_dictionary.md`).
- **Answer of 2026-10-19 (decision 39).** Old results trees: one generic message from the report and job loaders ("predates the five-step layout; re-run it"), keyed on `pipeline_layout` or on the missing new names. This replaces "old names are not read and get no special message" in step 2 below; old names are still never read or aliased.

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, the spec this card names (only the sections it cites) and the files listed under **Files**. Do **not** read the audit report, its journals, or other task files (except a dependency card this one names, and only the section it cites).
2. Budget: one task = one branch = one commit, in its own git worktree off the branch of the card it depends on; never touch the main checkout, `~/funsuite-demo/` (read-only), `third_party/` or port 8080. A card lists about ten files; if the work grows beyond that, stop, split the remainder into a new card under `docs/remediation/tasks/`, and commit what is done and green.
3. Rules that apply to every card: never reimplement a wrapped tool's algorithm; no downloads or configuration at run time (`funsuite setup` does all of it, `AGENTS.md` Mandatory Rule); a missing binary, package, weight or database is a loud pre-flight failure, never a silent fallback; an upstream value carries `method: upstream:<tool>@<version>`, any value not produced by an upstream tool carries `method: funsuite-heuristic:<name>` (T01) or is `null`; anything marked *unverified* is measured, never guessed (reproduce on the base build first); a data-contract change goes in `consolidation/models.py`, `web/src/types/bgc.ts`, `docs/data_dictionary.md` and `web/src/tests/dataIngestion.test.mjs` together, and results trees and web jobs written before decision 30 need not load (the user, 2026-10-19); a reader that meets one stops with a message saying it predates the five-step layout and must be re-run; a new tool is wired in the CLI, Snakemake (adapter and `ToolAdapterFactory`), the web runner, `setup_tools.py` (a `SetupStep`, a `TOOL_ENVS` entry, `KNOWN_TOOLS`) and the package `ToolRegistry`; every asset path goes through `tool_assets.tool_asset_root` (decision 23); `ruff check src workflow tests` stays at 0 findings; the running frontend never shows mock data.
4. Every task ends with: its `Verify` commands run and their output reported honestly; the docs the card names updated (`AGENTS.md` documentation rule); the Conventional-Commits message printed (commit only when asked); the card's `**Status:**` line set in this file (never edit `docs/remediation/README.md`: it is an index and the decisions, see its "How the board works").

## Why this card exists (state on 2026-10-19, base `f1f9320`)

Three output files and one report field carry step numbers: `structures/step2_predictions.json`, `classification/step3_classification.json`, `bioactivity/step4_bioactivity.json` and `step2_warnings` (`docs/data_dictionary.md` §7.F). The result directories are already named by function (`consolidated/`, `structures/`, `classification/`, `bioactivity/`, `base.py` L116–139). The user decided on 2026-10-19 that results written before the renumbering need not load; the real trees on disk (`results/Rickiella_edulis`, `results/GCF_000219625.1`, `results/GCF_000585535.1`) are re-run after the train merges.

## Task card

**T252 · Write function-named outputs and directories; old trees are not read** — M · spec `docs/pipeline_five_steps.md` (written by T249) §legacy policy —

Files: `src/funsuite_bgc_np/consolidation/models.py` (class renames `ChemicalStructureReport`, `ChemicalClassificationReport`, `BioactivityPropertiesReport`; `chemical_structure_warnings` replaces `step2_warnings`, no alias), `src/funsuite_bgc_np/chemical_structure.py`, `chemical_classification.py`, `bioactivity_properties.py` (writers), `src/funsuite_bgc_np/cli.py` (report path resolution, L270 today), `src/funsuite_bgc_np/base.py` (result directory names, L116–139), `src/funsuite_bgc_np/server/app.py` (loaders, ZIP), `web/src/types/bgc.ts`, `docs/data_dictionary.md`, `web/src/tests/dataIngestion.test.mjs`, a new `tests/test_report_names.py`.

Do:
0. Check T251 merged into the train branch.
1. Writers emit `chemical_structure.json`, `chemical_classification.json`, `bioactivity_properties.json` (names from the T249 table) and `chemical_structure_warnings`.
2. Readers (CLI, Snakemake inputs of later steps, web server, ZIP) read only the new names and directories (`chemical_structure/`, `chemical_classification/`, `bioactivity_properties/`, `bgc_annotate/`); old names are not read and get no special message (decision 30).
3. Snakemake outputs use the new names; on an old tree Snakemake sees missing outputs and re-runs those steps; state it in `docs/pipeline_five_steps.md` and in the runbook line of `README.md`.
4. Re-run one real sample on the branch: its new tree loads in the CLI and the web.

Verify:

```bash
python -m pytest -m "not integration" -q && ruff check src workflow tests
uvx snakefmt==2.0.3 --check workflow Snakefile && snakemake -n --configfile .tests/integration/config/config.yaml
npm --prefix web test && npm --prefix web run build
python -m pytest tests/test_report_names.py -q
```

Done when: new runs write function-named files and fields, and the data contract is changed in its four places together.

Commit: `refactor(reports): name step outputs by function`

## Outcome

**What changed.**
- **One place of the results tree** (`src/funsuite_bgc_np/step_reports.py`): `BGC_MINING_DIR` (`consolidated/`, unchanged),
  `BGC_ANNOTATE_DIR`, `CHEMICAL_STRUCTURE_DIR`, `CHEMICAL_CLASSIFICATION_DIR`, `BIOACTIVITY_PROPERTIES_DIR` and the reports
  `chemical_structure/chemical_structure.json`, `chemical_classification/chemical_classification.json`,
  `bioactivity_properties/bioactivity_properties.json` (`chemical_structure/fungi_bgc_consolidated_with_structures.json`
  beside the first), `REPORT_DIRECTORIES` and `sample_dir_of_report` (the one reading of "the sample a report belongs to",
  which `cli.py`, `paras.py`, the two readers and the RAIChU default directory used to spell each). The writers
  (`chemical_classification.py`, `bioactivity_properties.py`, `chemical_structure.py`'s default `raichu/`, the CLI's
  `chemical-structure` / `maspr` / `paras` defaults) and the web runner's `CHEMICAL_STRUCTURE_JSON` ... use it; the
  Snakemake rules and `rule all` spell the same paths (a test keeps them equal).
- **Report fields** (§3.6): `metadata.chemical_structure_warnings` / `_by_stage` (the predictor's attribute too),
  `paras_domain.chemical_structure_start` / `_end`, `substrate_source` `chemical-structure-domain-call` /
  `chemical-structure-first-drawable-call`, and the `metadata.parameters` keys `bgc_mining`, `chemical_structure`
  (`.routing`, `.paras`), `chemical_classification`, `bioactivity_properties` (`describe_job_parameters` walks
  `STEP_IDS`, so T266's `bgc_annotate` needs no change there). Run logs: `reporting.STEP_DIR_NAMES` is gone, a step logs in
  `run-*/<step id>/`.
- **Old trees** (decision 39, §4): `pre_five_step_problem` / `require_five_step_layout` / `PreFiveStepTreeError` (a
  `ReportInputError`): `<sample dir>: this results tree predates the five-step layout (<old file> found, <new file>
  missing); re-run the pipeline on this sample.` The old file is only looked for (`is_file`), never opened; each reader asks
  about the reports it reads (Chemical Classification the structure report; Bioactivity & Properties the classification and
  structure reports; for an explicit file the tree around the file as well), so a tree re-run step by step is read as soon
  as its new reports exist. `merge_step_reports` raises `PreFiveStepTreeDataset` (an `EnrichmentError`): `GET /api/results`
  answers **409** (`SampleResultsError` carries a status, 500 by default), the ZIP **409**, and `GET /api/samples` lists the
  tree as unreadable with the sentence alone (`detail=False`): with the paths the web's row of sample buttons made a 390 px
  page 569 px wide (an older defect of those rows: card T302). `base.NON_MINING_RESULT_DIRS` gains `bgc_annotate` and the
  three new names and keeps the three old ones, so a re-run of BGC Mining on a tree re-run in place never reads, e.g.,
  CHAMOIS's staged `classification/chamois/chamois_input.gbk` as BiG-SCAPE input.
- **Data contract**: `bgc.ts` (`JobParameters` keys, the renamed field and value comments), `docs/data_dictionary.md`
  (§0c new: the tree, the renamed fields, the old-tree rule; §1.C keys; every path and field), `dataIngestion.test.mjs`
  (the `JobParameters` field list, the runner's keys, the sample filter passes over a pre-five-step tree in `results/`).
  `models.py` holds none of the renamed names as a field (they are metadata keys), so only its docstrings changed. Web
  sources touched for the contract only: `utils/step2Problems.ts` reads `metadata.chemical_structure_warnings` (the file
  and the `Step2Warning` type keep their names for T253); `frontendGuidelines.test.mjs` pins the runner's names through
  `step_reports.py` and the 409; four web tests' data paths.
- **Tests**: new `tests/test_report_names.py` (23: the layout, the Snakemake paths, the writers through the CLI, the run-log
  directory of every step, the job parameters, the producer's fields, the four contract places, a scan of `src`, `workflow`,
  `config`, `web/src`, `tests`, `.claude` and the docs for any old persisted name with its allow-list, the old-tree message
  for the CLI, the merge, the web job's write, `GET /api/results`, the ZIP and the sample list); the sweep of ~600 old names in
  the suite; the pre-T227 fixture dropped (§3.6, decision 30): three tests that only loaded it deleted, two kept without it.
- **Docs**: README (tree, run logs, *Results written before the five steps* with the re-run commands, the T84 note),
  CLAUDE.md, `config/README.md`, `docs/data_management_plan.md`, the step guides' paths, `docs/pipeline_five_steps.md` §3.6
  and §4 (what T252 did, the Snakemake re-run).

**Measured.**
- Unit suite: base `t251` 3935 passed; branch 3955 passed (+23 new, -3 deleted), 64 deselected. Web: 982 tests, 964 pass,
  18 skipped, 0 fail on base and branch. `ruff check src workflow tests` 0. `snakefmt --check` clean (the Snakefile was
  reformatted by snakefmt where the longer paths broke a line).
- Snakemake DAG, integration config: 12 jobs on base and branch, identical rule by rule (inputs, outputs, log, wildcards,
  threads) once the new paths are mapped back to the old ones. On a copy of the demo's pre-renumbering
  `results-full/NC_007199.1` (`--rerun-triggers mtime -n`): the branch plans `chemical_structure`, `chemical_classification`,
  `bioactivity_properties` and `all`, each "Missing output files: .../chemical_structure/chemical_structure.json" ...;
  no BGC Mining rule re-runs.
- CLI on that copy (branch code, asserted from `funsuite_bgc_np.__file__`): `funsuite chemical-classification` and
  `bioactivity-properties` exit 2 with the message (structure and classification report named respectively), nothing
  written, no run directory; `funsuite view` answered 409 for `/api/results` and the ZIP and listed the sample unreadable.
  Then `funsuite chemical-structure --skip-bgc-map` (funsuite-raichu, ~1 s, 9 BGCs, 1 Assembled), `chemical-classification
  --skip-bgc-mac --skip-classyfire` (local NP-Classifier) and `bioactivity-properties` (ADMET-AI 2.0.1, 1 SMILES) wrote the
  new tree (`chemical_structure/{chemical_structure.json, stachelhaus_nn_predictions.tsv, structure_routes.tsv, raichu/,
  hints/}`, `chemical_classification/`, `bioactivity_properties/{..., admet_ai/}`), `hint_smiles[].svg` recorded under
  `chemical_structure/hints/`, `substrate_source` `chemical-structure-first-drawable-call` on BGC_008, logs in
  `run-*/chemical_structure/` ...; the three old reports stayed byte-identical. The server then served the sample (9 BGCs
  with structure, classification and bioactivity records, 6 hint drawings and 1 RAIChU diagram embedded) and zipped it (200).
- Headless Chrome 155, that tree, 1280 and 390 px, light and dark: `#/dashboard`, `#/step2`, `#/step3`, `#/step4`, `#/bgcs`
  and the seven tabs of `#/bgcs/BGC_008_NC_007199.1` loaded the dataset, no sideways scroll, every image loaded (the Step 2
  tab's structure and hint drawing), 0 console errors; a pre-renumbering tree beside it: the sample list shows it unreadable
  with the sentence (fits 390 and 320 px), opening it shows "Failed to Load Dataset" with the full message, wrapped.

**Not verified.** No real (non-dry) Snakemake job and no web job (`pipeline_runner` is exercised by the runner tests, whose
paths and parameter keys changed with it); BGC-MAP, BGC-MAC, ClassyFire and CHAMOIS were skipped in the live run (their
outputs are not renamed: they live inside the step reports and directories above).

**Stopped on (a name §3.6 does not cover).** The default domain `source` value `Step1_Domain` (`chemical_structure.py`,
written into `ADomainFeature.metadata.source`) is unchanged: decision card **T301**.

**New cards.** T301 (decision: `Step1_Domain`), T302 (web: an unreadable sample's reason with a path widens the page at
390/320 px; older than this card).

## Reporting

The final report carries: the branch and the commit hash; what changed per file group; each `Verify` command and its result with counts (pre-existing failures named as such); the base-against-branch evidence this card asks for; what stayed unverified and why; the exact copy-pasteable commands to run and test the feature; the commit message as committed; and any open question of the card's spec that the work touched, with what was found.
