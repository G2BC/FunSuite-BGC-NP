# T251 · Five steps: code, rules and CLI named by function; numbers only in orchestration

**Status:** done (t251-five-steps-code-rules-and-cli-named-by-function, <this commit>; step modules, rule files, rules, classes, functions, constants and the step commands named by function per `docs/pipeline_five_steps.md` §3.1, §3.3-§3.5, `pipeline_steps.py` the one Python place a step number lives; verified: unit tier 3935 passed (base 3926: -4 alias tests +3 old-names-are-gone tests, -2 `annotate` log-dir rows, +12 `test_pipeline_steps.py`), ruff 0, snakefmt clean, `snakemake -n` the same 12 jobs as the base with rule names mapped, web 982 tests 964 pass 0 fail 18 skipped, build ok, live `funsuite chemical-classification` on a copy of the demo; not verified: no real Snakemake job, no web job, no headless render (no web source changed); the web job record keeps its numbered stages for T253; follow-up T300)

**Feature:** Five steps

Five steps, phase 1 · effort L · depends on: T250 · spec: `docs/pipeline_five_steps.md` (written by T249) §rename table

**Order.** After T250; before T252.

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, the spec named above and the files listed under **Files**.

## Decided (the user, 2026-10-19)

- **30 (D1)** five steps: 1 bgc-mining, 2 bgc-annotate (new), 3 chemical-structure, 4 chemical-classification, 5 bioactivity-properties; numbers only in UI badges, stage order and docs titles; names by function in code and interface; numeric names removed outright; Steps 2 and 3 run in parallel; old results need not load.

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, the spec this card names (only the sections it cites) and the files listed under **Files**. Do **not** read the audit report, its journals, or other task files (except a dependency card this one names, and only the section it cites).
2. Budget: one task = one branch = one commit, in its own git worktree off the branch of the card it depends on; never touch the main checkout, `~/funsuite-demo/` (read-only), `third_party/` or port 8080. A card lists about ten files; if the work grows beyond that, stop, split the remainder into a new card under `docs/remediation/tasks/`, and commit what is done and green.
3. Rules that apply to every card: never reimplement a wrapped tool's algorithm; no downloads or configuration at run time (`funsuite setup` does all of it, `AGENTS.md` Mandatory Rule); a missing binary, package, weight or database is a loud pre-flight failure, never a silent fallback; an upstream value carries `method: upstream:<tool>@<version>`, any value not produced by an upstream tool carries `method: funsuite-heuristic:<name>` (T01) or is `null`; anything marked *unverified* is measured, never guessed (reproduce on the base build first); a data-contract change goes in `consolidation/models.py`, `web/src/types/bgc.ts`, `docs/data_dictionary.md` and `web/src/tests/dataIngestion.test.mjs` together, and results trees and web jobs written before decision 30 need not load (the user, 2026-10-19); a reader that meets one stops with a message saying it predates the five-step layout and must be re-run; a new tool is wired in the CLI, Snakemake (adapter and `ToolAdapterFactory`), the web runner, `setup_tools.py` (a `SetupStep`, a `TOOL_ENVS` entry, `KNOWN_TOOLS`) and the package `ToolRegistry`; every asset path goes through `tool_assets.tool_asset_root` (decision 23); `ruff check src workflow tests` stays at 0 findings; the running frontend never shows mock data.
4. Every task ends with: its `Verify` commands run and their output reported honestly; the docs the card names updated (`AGENTS.md` documentation rule); the Conventional-Commits message printed (commit only when asked); the card's `**Status:**` line set in this file (never edit `docs/remediation/README.md`: it is an index and the decisions, see its "How the board works").

## Why this card exists (state on 2026-10-19, base `f1f9320`)

Step modules, rule files, rule names and report classes carry the old step numbers (see T249). The CLI aliases `step1..step4` would change meaning after decision 30; decision 30 renames the step commands to `bgc-mining`, `bgc-annotate`, `chemical-structure`, `chemical-classification`, `bioactivity-properties`. Reporter calls pass the step number as the first argument (`reporter.start_tool(1, …)` in the mining modules and `cli.py`, `reporter.start_tool(2, …)` in `server/pipeline_runner.py` L1688).

## Task card

**T251 · Rename step modules, rule files and rules by function; rename the step commands** — L · spec `docs/pipeline_five_steps.md` (written by T249) §rename table —

Files: `git mv` of `src/funsuite_bgc_np/step2_structure_predictor.py` → `chemical_structure.py`, `step3_chemical_classifier.py` → `chemical_classification.py`, `step4_bioactivity_properties.py` → `bioactivity_properties.py`; `workflow/rules/step_01_bgc_mining.smk` → `bgc_mining.smk`, `step_02_structure_prediction.smk` → `chemical_structure.smk`, `step_03_chemical_classification.smk` → `chemical_classification.smk`, `step_04_bioactivity_and_properties.smk` → `bioactivity_properties.smk` (rules renamed per T249); `workflow/Snakefile` (includes, `rule all`); `src/funsuite_bgc_np/cli.py` (imports, step commands renamed, old names removed); `src/funsuite_bgc_np/server/pipeline_runner.py` and the reporter call sites (the step index comes from one map, not a literal); import updates in tests.

**Split.** Pure renames touch many files; the ~10-file budget counts the files whose logic changes (`cli.py`, `steps.py`, `pipeline_runner.py`, `workflow/Snakefile`, the rule files). If import updates exceed one screen of diff per area, split tests into a second commit card.

Do:
0. Check T250 merged into the train branch.
1. Pure renames first (`git mv`), then import updates; no behaviour change in the same hunk.
2. One step map in the package (`src/funsuite_bgc_np/steps.py`: snake id → kebab id → step number → display title) is the only place a step number lives in Python; reporter calls and the web catalogue read it.
3. CLI: the step commands become `funsuite bgc-mining`, `chemical-structure`, `chemical-classification`, `bioactivity-properties` (and `bgc-annotate` in T265); the old names and aliases listed in T249 are removed (decision 30: simply removed, no hidden refusal parser).
4. Rule names by function; `rule all` asks for the same outputs (T252 renames files).
5. DAG (decision 30): `chemical_structure` depends on Step 1 outputs only, so it runs in parallel with `bgc_annotate`; record the before/after `snakemake -n --dag` in the Outcome.
6. Run the unit tier on base and branch: same counts (only renamed test ids).

Verify:

```bash
python -m pytest -m "not integration" -q && ruff check src workflow tests
uvx snakefmt==2.0.3 --check workflow Snakefile && snakemake -n --configfile .tests/integration/config/config.yaml
npm --prefix web test && npm --prefix web run build
funsuite step2 --help; echo $?          # non-zero: invalid choice
funsuite chemical-structure --help      # the renamed command
```

Done when: no module, rule, class or CLI name carries a step number, the old step command names and aliases are gone, the step map is the only place numbers live, and the unit tier passes with the same count as the base.

Commit: `refactor(pipeline): name step modules, rules and commands by function and rename the step commands`

## Outcome

Done on 2026-10-19 on `t251-five-steps-code-rules-and-cli-named-by-function` (base `t250-five-steps-config-keys-by-function`
`73d8907`), applying §3.1, §3.3, §3.4 and §3.5 of `docs/pipeline_five_steps.md` (decision 39). 117 paths change: 14
`git mv` (3 modules, 4 rule files, 7 test files), 3 new (`pipeline_steps.py`, `tests/test_pipeline_steps.py`, card
T300), 1 removed (`annotation.py`), 99 edited (38 under `src/`, 18 under `workflow/`, 41 under `tests/`, 15 docs, 4 web
tests); most of it is the mechanical rename. The files whose logic changed: `pipeline_steps.py`, `reporting.py`,
`base.py`, `setup_tools.py`, `cli.py`, `server/pipeline_runner.py`, `server/job_manager.py` (one map),
`workflow/Snakefile` and the four rule files.

**What changed.**
- **The step map** (`src/funsuite_bgc_np/pipeline_steps.py`, §3.4's recommended name; the card says `steps.py`): the five
  steps (`STEPS`: snake id, kebab id, number, display title, the steps it waits for), the five id constants and
  `pipeline_step` / `step_number` / `step_title` / `step_position` / `step_heading`. It is the only Python place a step's
  number lives: `reporting.PipelineReporter.start_tool(step_id | None, ...)` / `complete_tool` / `complete_step(step_id)`
  print `Step 3/5 — Chemical Structure` and `✓ Step 3/5 complete — Chemical Structure` (§3.4); `STEP_DIR_NAMES` is keyed by
  step id (its values, the run-log directories, are T252's); `base.STEP_TOOL_ORDER`, a tool's `step` and
  `ToolRegistry.list_tools` / `resolve_tools_for_step` take step ids and sort by the catalogue's order (`STEP_NAMES` was
  unused and is gone); `setup_tools.required_tools_for_step(step_id, ...)` refuses an int; `consolidation.etl` and the
  mining tools pass `BGC_MINING`; the loggers are `funsuite.chemical_structure`, `funsuite.chemical_classification`,
  `funsuite.bioactivity_properties` (`.deeppk`) with the display titles as labels; the step commands' `--help` titles are
  `f"{step_title(...)}: ..."`.
- **The four `bootstrap-*` commands** that passed step `0` to the reporter (PARAS, NP-Classifier, BGC-MAC/MAP, MASPR)
  pass `None`: no step heading, the log in the run directory itself. Before, `STEPS[0 - 1]` printed `Step 0/4 —
  Bioactivity and Properties` and logged in `step_00_bioactivity_and_properties/` (a bug).
- **CLI (§3.3).** `funsuite bgc-mining`, `chemical-structure`, `chemical-classification`, `bioactivity-properties`; `mine`,
  `structure`, `classify`, `bioactivity`, the aliases `step1`-`step4`, `predict-structure`, `classify-chemical`,
  `predict`, `predict-bioactivity` and the deprecated `annotate` are removed with no alias and no message of their own
  (argparse `invalid choice`, exit 2, measured for each). `annotation.py` served only `annotate` and is removed.
  `consolidate`, `mine-consolidate` and the per-tool commands keep their names. Every caller changed with them: the
  strategies, `pipeline_runner.chemical_structure_command`, the tests, `README.md`, `config/README.md`, `docs/` (519 `funsuite <old command>` mentions in 59 files; the alias examples of the step guides removed), `CLAUDE.md`.
- **Composite tool names (question raised by T250, answered by §7 Q2's rule "the removed command names are not kept
  anywhere"):** `KNOWN_TOOLS`, `check_tool_health`, `bootstrap_tool` and `funsuite setup --tools` take
  `chemical_structure`, `chemical_classification`, `bioactivity_properties` in place of `structure`, `classify`,
  `bioactivity`; `predict` is gone. So the step's own tool-list entry (`tools.chemical_structure: [chemical_structure]`)
  and its composite check have one name; `bioactivity_properties` remains the step's own PIKAChU check, as `bioactivity`
  was.
- **Modules, classes, functions, constants (§3.4, §3.1):** `chemical_structure.py` (`ChemicalStructurePredictor`,
  `chemical_structure_warning`), `chemical_classification.py` (`ChemicalClassifier`, `ChemicalClassificationInput`),
  `bioactivity_properties.py` (`BioactivityPropertiesPredictor`, `BioactivityPropertiesInput`,
  `read_bioactivity_properties_input`), `ChemicalStructureReport` / `ChemicalClassificationReport` /
  `BioactivityPropertiesReport`, `step_reports.BGC_MINING_REPORT` ..., the runner's `CHEMICAL_STRUCTURE_JSON` ...
  `BIOACTIVITY_PROPERTIES_TSV` (values unchanged: T252), `server/app.py`'s `BGC_MINING_EXTENSION_GROUPS` /
  `is_allowed_bgc_mining_file` ..., `mining.register_bgc_mining_tools` ..., `setup_tools.chemical_structure_python` /
  `chemical_structure_paras_from_config` / `chemical_classification_options_from_config` /
  `bioactivity_properties_options_from_config`, `ProteinInput(kind="chemical_structure")`, and the rest of the 286 step-numbered compound names (helpers, locals,
  test functions and test classes) by the fragment rule (a `tokenize` pass renamed the bare `step1`..`step4` locals
  and aliases only, never a string). One name is not the mechanical one: `STEP1_MINING_TOOLS` (common.smk) is
  `BGC_MINING_MINING_TOOLS`, because dropping the repeated word gives `BGC_MINING_TOOLS`, which §3.5 gives to the
  Snakefile's `STEP1_TOOLS` in the same namespace.
- **Snakemake (§3.5).** `workflow/rules/bgc_mining.smk`, `chemical_structure.smk`, `chemical_classification.smk`,
  `bioactivity_properties.smk`; rules `chemical_structure`, `chemical_classification`, `bioactivity_properties`;
  `BGC_MINING_TOOLS` ..., `bgc_mining_gate` ..., `params: chemical_structure_config`, `RETIRED_CHEMICAL_STRUCTURE_KEYS`,
  `_check_chemical_structure_paras`; the `onstart` gate's groups are the step ids and it asks
  `required_tools_for_step("chemical_structure", ...)` etc. `rule all` asks for the same files (T252 renames them).
- **Web job (`server/`).** The reporter calls take the step id; the runner's `_preflight` and its `TimeLimit` text
  (`Chemical Structure (funsuite chemical-structure with ...)`, §3.4), the job log's `Started Tool: X (Step 1/5, Tool
  1/2)` and the stream prefix `[Chemical Structure]` come from the catalogue. **Not changed, on purpose:** the job record
  (`job_manager.py`: `ALL_PIPELINE_TOOLS`, `PIPELINE_STEPS`, `STAGE_TIMED_STEPS`, `Job.current_step`, its stage names
  and badges) is T253's (§3.7 "It changes with the web, in T253"), and the web tests read that file's
  text (18 mentions in `frontendGuidelines.test.mjs` and `starfishScope.test.mjs`); the runner reaches its four numbered stages only through one map, `job_manager.JOB_STAGE_OF_STEP`. Until T253 the
  progress page's stage tabs say "Step 2" for the structure stage while its log says "Step 3/5".
- **Forced edits outside T251's area (decision 39 boundaries).** `web/src/tests/dataIngestion.test.mjs`,
  `firstDrawableCall.test.mjs`, `structureRoute.test.mjs`, `frontendGuidelines.test.mjs`: the Python file paths and names
  they read (`chemical_structure.py`, `chemical_structure_warning(`, `ChemicalStructureReport`, `CHEMICAL_CLASSIFICATION_JSON`,
  `BGC_MINING_EXTENSION_GROUPS = (` of the server; `HomePage.tsx`'s own `STEP1_EXTENSION_GROUPS` is T253's) and nothing
  else; no web source changed. `docs/data_dictionary.md`: the three report headings and two anchors carry the new class
  names (the web test finds the sections by them). Docs, README, CLAUDE.md, config/README and the Snakemake skill: only
  the command names, renamed identifiers, module and rule-file paths, logger names and log labels (no "Step N" prose:
  T254, T300). `tests/test_config_step_keys.py` (T250's test of the removed config keys) was edited by hand: its old key
  spellings stay, its rule names are new and its "no job planned" check reads the job-stats table (the rule name is now
  also a config key the refusal message lists).
- **Docs.** `CLAUDE.md` (Architecture: the step names, `pipeline_steps.py`, what stays numbered and why), `README.md`
  (package tree, commands, composite tool table), `config/README.md`, `docs/step_0*.md` (commands, loggers, labels,
  test file names), `docs/data_dictionary.md`.

**DAG (Do 5), `snakemake -n --dag --configfile .tests/integration/config/config.yaml`, base and branch:** 12 nodes and 35
edges each, the same graph with the rule names mapped. The step edges, before: `bgc_consolidation ->
step2_structure_prediction`, `bgc_consolidation -> step3_chemical_classification`, `step2_structure_prediction ->
step3_chemical_classification`, `step2_structure_prediction -> step4_bioactivity_and_properties`,
`step3_chemical_classification -> step4_bioactivity_and_properties`; after: `bgc_consolidation -> chemical_structure`,
`bgc_consolidation -> chemical_classification`, `chemical_structure -> chemical_classification`, `chemical_structure ->
bioactivity_properties`, `chemical_classification -> bioactivity_properties` (each step rule also `-> root_all`).
`chemical_structure` reads Step 1's output only, so nothing orders it against `bgc_annotate` (T265 adds that rule).
`snakemake -n`: 12 jobs both, every job's inputs, outputs, logs, wildcards and resources equal after mapping the three
rule names (only set order, column widths, dates and workflow ids differ).

**Verified.**
- `python -m pytest -m "not integration" -q`: 3935 passed, 64 deselected, 494 subtests (base `73d8907`: 3926 passed, 64
  deselected, 494 subtests, 0 failed). Collected ids compared base against branch with the fragment rule applied: the
  differences are the 4 alias tests replaced by 3 `test_the_old_command_names_are_gone`, the 2 `annotate` rows of the
  log-directory tests, the 12 tests of `tests/test_pipeline_steps.py` (the catalogue, the commands and the removed names,
  the reporter, `required_tools_for_step`, and a scan that fails a step number passed to the reporter, the registry or the
  pre-flight and a module, class, function, rule file or rule name with one), and parametrize ids that carry a command
  name.
- `ruff check src workflow tests`: 0. (`--isolated`, advisory: 286 against 266 on the base, longer names.)
- `uvx snakefmt==2.0.3 --check workflow Snakefile`: clean (the Snakefile and `common.smk` were reformatted).
- `npm --prefix web ci && npm --prefix web test`: 982 tests, 964 pass, 0 fail, 18 skipped (as on the base);
  `npm --prefix web run build`: ok.
- CLI: `funsuite step2|structure|mine|step1|classify|bioactivity|predict|annotate --help`: exit 2, argparse's `invalid
  choice`; `funsuite bgc-mining|chemical-structure|chemical-classification|bioactivity-properties --help`: exit 0.
- Live: `funsuite chemical-classification <copy of ~/funsuite-demo/results-full/NC_007199.1> --skip-bgc-mac
  --skip-npclassifier --skip-classyfire --log-dir <scratch>` with the branch's code: exit 0, 9 BGCs, terminal `Step 4/5 —
  Chemical Classification`, logger label `[Chemical Classification]`, tool log under `step_03_chemical_classification/`
  (T252 renames it).

**Not verified.** No real (non-dry) Snakemake job and no web job ran (the rule and command renames are exercised by the
dry run, the strategy and adapter tests and the runner tests); no headless-Chrome render (no web source changed; the
progress page's log text changed, see above).

**Left, on purpose.**
- Persisted names (`step2_predictions.json`, `metadata.step2_warnings`, `metadata.parameters.step1`..., the
  `step_0N_*` run-log directories, `step2-domain-call`, the `step2_prediction_before_T227` fixture) and the default
  domain `source` value `Step1_Domain` (`chemical_structure.py`, written into reports): T252.
- The web job record and web sources: T253. Six web sources still tell the reader to run a removed command
  (`utils/chamois.ts`, `utils/deeppk.ts`, `ChamoisClassesCard.tsx`, `DeepPkProfileCard.tsx`, `AboutPipelinePage.tsx`,
  `HelpPage.tsx`), pinned by three `frontendGuidelines.test.mjs` assertions; listed in T300 in case T253 does not take
  them.
- "Step N" prose in the package (521 lines), the workflow (75) and the tests (291), and the comments of 10 rule-env files
  (`workflow/envs/*.yaml`) that name an old rule or command (a comment-only edit renames Snakemake's rule env): new card
  **T300**. `funsuite deeploc2` still logs under BGC Mining, as T293 chose, until T275.

## Reporting

The final report carries: the branch and the commit hash; what changed per file group; each `Verify` command and its result with counts (pre-existing failures named as such); the base-against-branch evidence this card asks for; what stayed unverified and why; the exact copy-pasteable commands to run and test the feature; the commit message as committed; and any open question of the card's spec that the work touched, with what was found.
