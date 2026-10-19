# T250 · Five steps: config keys by function; numeric keys removed

**Status:** done (t250-five-steps-config-keys-by-function, this commit; unit tier 3857 passed, ruff 0, snakefmt clean, integration dry run = base plan, old-layout configs refused at parse by a real `snakemake -n`, web 964 pass / 0 fail and build, headless render at 1280/390/320 px light and dark; not verified: no real Snakemake or web job ran)

**Feature:** Five steps

Five steps, phase 1 · effort M · depends on: T249 (approved plan) · spec: `docs/pipeline_five_steps.md` (written by T249) §rename table, §legacy policy

**Order.** Merge train T250 → T251 → T252 → T253 → T254, merged with T265/T266.

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, the spec named above and the files listed under **Files**.

## Decided (the user, 2026-10-19)

- **30 (D1)** five steps: 1 bgc-mining, 2 bgc-annotate (new), 3 chemical-structure, 4 chemical-classification, 5 bioactivity-properties; numbers only in UI badges, stage order and docs titles; names by function in code and interface; numeric names removed outright; Steps 2 and 3 run in parallel; old results need not load.

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, the spec this card names (only the sections it cites) and the files listed under **Files**. Do **not** read the audit report, its journals, or other task files (except a dependency card this one names, and only the section it cites).
2. Budget: one task = one branch = one commit, in its own git worktree off the branch of the card it depends on; never touch the main checkout, `~/funsuite-demo/` (read-only), `third_party/` or port 8080. A card lists about ten files; if the work grows beyond that, stop, split the remainder into a new card under `docs/remediation/tasks/`, and commit what is done and green.
3. Rules that apply to every card: never reimplement a wrapped tool's algorithm; no downloads or configuration at run time (`funsuite setup` does all of it, `AGENTS.md` Mandatory Rule); a missing binary, package, weight or database is a loud pre-flight failure, never a silent fallback; an upstream value carries `method: upstream:<tool>@<version>`, any value not produced by an upstream tool carries `method: funsuite-heuristic:<name>` (T01) or is `null`; anything marked *unverified* is measured, never guessed (reproduce on the base build first); a data-contract change goes in `consolidation/models.py`, `web/src/types/bgc.ts`, `docs/data_dictionary.md` and `web/src/tests/dataIngestion.test.mjs` together, and results trees and web jobs written before decision 30 need not load (the user, 2026-10-19); a reader that meets one stops with a message saying it predates the five-step layout and must be re-run; a new tool is wired in the CLI, Snakemake (adapter and `ToolAdapterFactory`), the web runner, `setup_tools.py` (a `SetupStep`, a `TOOL_ENVS` entry, `KNOWN_TOOLS`) and the package `ToolRegistry`; every asset path goes through `tool_assets.tool_asset_root` (decision 23); `ruff check src workflow tests` stays at 0 findings; the running frontend never shows mock data.
4. Every task ends with: its `Verify` commands run and their output reported honestly; the docs the card names updated (`AGENTS.md` documentation rule); the Conventional-Commits message printed (commit only when asked); the card's `**Status:**` line set in this file (never edit `docs/remediation/README.md`: it is an index and the decisions, see its "How the board works").

## Why this card exists (state on 2026-10-19, base `f1f9320`)

`config/config.yaml` and the integration config select tools with `tools.step1..step4`, bound jobs with `timeouts.step2..step4` and configure Steps 2–4 under top-level `step2:`, `step3:`, `step4:`. After decision 30, `step2` names the annotation step; an old config read as-is would run the wrong step. Decision 30 removes the numeric keys outright (no alias, no dedicated message).

## Task card

**T250 · Rename the config keys by function and remove the numeric ones** — M · spec `docs/pipeline_five_steps.md` (written by T249) §rename table, §legacy policy —

Files: `config/config.yaml`, `.tests/integration/config/config.yaml`, `config/README.md`, `workflow/rules/common.smk` (parse-time checks), `workflow/Snakefile`, the rule scripts that read `config.get("stepN")` (`workflow/scripts/run_structure_prediction.py`, `run_chemical_classification.py`, `run_bioactivity_prediction.py`), `src/funsuite_bgc_np/defaults.py` (timeouts keys), `tests/test_workflow_patterns.py`, a new `tests/test_config_step_keys.py`.

Do:
0. Check T249 decided; branch off the T249 branch.
1. Apply the T249 table: `tools.bgc_mining`, `tools.bgc_annotate` (empty list until T265), `tools.chemical_structure`, `tools.chemical_classification`, `tools.bioactivity_properties`; `timeouts.<same names>`; top-level `chemical_structure:`, `chemical_classification:`, `bioactivity_properties:` (and `bgc_annotate:` reserved).
2. Remove every reader of `tools.stepN`, `timeouts.stepN` and top-level `stepN:` (decision 30: simply removed). Measure what an old config does now and write it in the Outcome; it must not run a step with another step's settings (a parse error from an existing unknown-key check, or the key being ignored with the tool list empty, are both acceptable; running the wrong step is not).
3. The CLI and web runner read the same keys through the existing helpers (`TOOL_DEFAULTS`, `job_parameters`); update them, never retype a value.
4. Update `config/README.md`.

Verify:

```bash
python -m pytest -m "not integration" -q && ruff check src workflow tests
uvx snakefmt==2.0.3 --check workflow Snakefile && snakemake -n --configfile .tests/integration/config/config.yaml
npm --prefix web test && npm --prefix web run build
snakemake -n --configfile <a copy of the integration config with tools.step2>   # record the result: never runs a step with another step's settings
```

Done when: every config key is named by function, no code reads a numeric key, an old config never runs the wrong step, and the standard gates pass.

Commit: `refactor(config): name step config keys by function and remove the numeric ones`

## Outcome

Done on 2026-10-19 on `t250-five-steps-config-keys-by-function` (base `t292-bgc-mac-map-rename-the-names-that-say-annotation` `8be31b3`), applying §3.2 of `docs/pipeline_five_steps.md` with decision 39's answers to §7 Q2 and Q3.

**What changed.**
- **Configs** (`config/config.yaml`, `.tests/integration/config/config.yaml`): `tools.bgc_mining`, `tools.bgc_annotate: []`, `tools.chemical_structure: [chemical_structure]`, `tools.chemical_classification: [chemical_classification]`, `tools.bioactivity_properties: [bioactivity_properties]` (Q2: the entry of each later list is the step's own id); `timeouts.chemical_structure|chemical_classification|bioactivity_properties`; top-level `chemical_structure:`, `chemical_classification:`, `bioactivity_properties:`, every sub-key unchanged. `bgc_annotate:` is a reserved top-level key that nothing reads.
- **Readers** (minimal changes, identifiers kept for T251): `workflow/Snakefile` reads the new tool keys; the step id selects the target and, in the onstart gate, is replaced by the tools it needs (Step 4's in place, so the gate's lists are the same as before); the legacy target entries `maspr` and `predict` and the flat `step2_engine` / `step3_method` / `step4_model` reads are gone. The three step rules read their renamed sections (`rule_cpus`, `mem_mb`, `time_min`, `engine` / `method` / `model`, `chamois`, `admet_ai`); the rule scripts and strategies pass `timeouts.<new key>`; `factory.py` names the new keys in its errors; `defaults.TOOL_TIMEOUTS_MIN`, the CLI's `--timeout-min` keys and the `TimeLimit` keys of Steps 2-4 and of the web runner use the new names; `setup_tools.step2_paras_from_config` / `step3_options_from_config` / `step4_options_from_config` read the renamed sections. `_check_step2_retired_keys` became `_check_chemical_structure_retired_keys` (the T190 refusal stays).
- **Unknown keys (Q3).** `common.smk` now refuses an unknown top-level key (`CONFIG_TOP_LEVEL_KEYS`) and an unknown key of `tools:` (`TOOLS_CONFIG_KEYS`) at parse time, a dry run included, with one generic line per section ("Unknown key(s) at the top level of the config: ... Known keys: ..."; the same words as `timeouts:`, which keeps its own check). There is no alias and no message for an old key: a numbered key gets exactly the words of a typo (a test compares them). Q3 asks for "the top-level keys" to be checked (spec §7); the sub-keys of the step sections are not checked, as before.
- **Texts naming a key**: every message, docstring, help and doc that named a numbered key (`README.md`, `CLAUDE.md`, `config/README.md` (new first section), `docs/step_*.md`, the Snakemake skill, `workflow/envs/maspr.yaml`'s comment: not a rule env, and the named env's fingerprint ignores comments). Two persisted sentences name the new key from now on: `metadata.chamois_reason` ("not requested (opt-in: --chamois / chemical_classification.chamois.enabled: true / ...)") and the ADMET-AI skip reason.
- **Web**: the three strings that name a config key (`utils/chamois.ts`, two About-page notes). The CHAMOIS key is 40 characters with no space: on the base the two CHAMOIS notes fit 320 px, with the new key they pushed `#/step3` to 338 px and a BGC's Step 3 tab to 334 px (measured), so both notes now carry `[overflow-wrap:anywhere]` (then 320/320, the key on two lines; 1280 and 390 px unchanged). `frontendGuidelines.test.mjs` pins both.

**What an old config does now (measured, Snakemake 9.27, real `snakemake -n`).** The integration config of the base: exit 1 at parse, before any job, `WorkflowError`: "Unknown key(s) at the top level of the config: step2, step3, step4. Known keys: ..." and "Unknown key(s) in the 'tools' config section: step1, step2, step3, step4. Known keys: bgc_mining, bgc_annotate, chemical_structure, chemical_classification, bioactivity_properties." The base's `config/config.yaml`: the same two lines (its `timeouts.step2..4` would be the next message). The new integration config plus only `tools.step2`, only `timeouts.step2`, only a top-level `step2:` or only a flat `step2_engine`: each exit 1 at parse with the one line of its section. No step runs with another step's settings. Why the check is needed: the BASE code given the NEW integration config ignores every unknown key and plans its defaults (6 jobs instead of 12, Step 2 with `mem_mb=12000` instead of 2000); without the check, the branch would do the same with an old config.

**Verified.** `python -m pytest -m "not integration" -q`: 3857 passed (base 3842 + 15 new in `tests/test_config_step_keys.py`, 0 failed on the base); `ruff check src workflow tests`: 0; `uvx snakefmt==2.0.3 --check workflow Snakefile`: clean; `snakemake -n --configfile .tests/integration/config/config.yaml`: 12 jobs, the same plan as the base (timestamps, paths and set ordering aside; the step rules show `mem_mb=2000, time_min=10`, read from the renamed sections); `npm --prefix web test`: 982 tests, 964 pass, 0 fail, 18 skipped (no local results report); `npm --prefix web run build`: ok; headless Chrome 155 on a copy of the demo sample, `#/pipeline`, `#/step3` and a BGC's Step 3 tab at 1280 / 390 / 320 px, light and dark, base and branch.

**Not verified.** No real (non-dry) Snakemake job and no web job ran: the change renames the keys a job reads, and the dry run, the rule-script tests and the gate tests read them.

**Left to later cards, on purpose (§3).** Identifiers with a step number (`STEP1_TOOLS`, `step2_gate`, the onstart gate's `{"step1", "step3", "step4"}` labels, `params: step2_config`, `RETIRED_STEP2_KEYS`, `_check_step2_paras`, `step2_paras_from_config`, `required_tools_for_step(int)`, the `TimeLimit` `tool=` texts) are T251's; the composite health names `structure` / `classify` / `bioactivity` / `predict` in `KNOWN_TOOLS` and `funsuite setup --tools` follow the CLI names (T251), and an old entry listed under a new key is now only a gate check that selects no step; `metadata.parameters.step1..step4` of a web job and the result paths are T252's; `timeouts.bgc_annotate` (and its `TOOL_TIMEOUTS_MIN` value) and the `bgc_annotate:` section's keys are T265's, since nothing runs under them yet (§3.2: "New (T265)").

**Rebase onto T293.** T293 adds `timeouts.deeploc2` (`TOOL_TIMEOUTS_MIN`, `TIMEOUT_CONFIG_KEYS`, `config.yaml`) and no top-level section; expect a small textual conflict in the comment of `TOOL_TIMEOUTS_MIN` in `defaults.py` (adjacent lines). A new top-level section must be added to `CONFIG_TOP_LEVEL_KEYS`; `tests/test_config_step_keys.py` fails until it is.

## Reporting

The final report carries: the branch and the commit hash; what changed per file group; each `Verify` command and its result with counts (pre-existing failures named as such); the base-against-branch evidence this card asks for; what stayed unverified and why; the exact copy-pasteable commands to run and test the feature; the commit message as committed; and any open question of the card's spec that the work touched, with what was found.
