# T152 · The `onstart` gate reads `deeppk.enabled` and `step4.admet_ai.enabled` differently from the rule, so a `--config` string `"true"` runs Deep-PK without the gate verifying it (found in T119)

Phase 4 · effort S · depends on: T119 (`workflow/Snakefile`, `setup_tools.py`) · spec: —

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, and the files listed under **Files**. Do not read the audit report or other task files.

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, and the files the card lists. Do **not** read the audit report, its journals, or other task files.
2. Budget: one task = one branch = one commit. A card lists at most ~10 files; if the work grows beyond that, stop, split the remainder into a new card in `docs/remediation/tasks/`, and commit what is done and green.
3. Rules that apply to every card: never reimplement a wrapped tool's algorithm; a missing binary/package/weight is a loud preflight failure; any value not produced by upstream carries `method: funsuite-heuristic:<name>` (T01) or is `null`; anything marked *unverified* in the card is verified against the named upstream source before it is coded, never guessed.
4. Every task ends with: its `Verify` commands run and their output reported honestly; docs touched in the card updated; the Conventional-Commits message printed (commit only when asked); the task's status set in `docs/remediation/README.md`.

## Why this card exists (state on 2026-10-01, branch `t119-step-logging-and-deeppk-followups`)

T118 made the Step 3 gate read the same flags as the strategy (`setup_tools.step3_options_from_config`, equality kept by a test) and T119 made the REST services' gate read the same sections as the rules. Step 4 was left as it was (T95/T40), and its two switches are read two ways:

- **Deep-PK.** `workflow/Snakefile` (the `STEP4_TOOLS` block at the top) adds `deeppk` to the gate only when `config.get("deeppk", {}).get("enabled", False) is True`. The rule's adapter (`workflow/scripts/adapters/deeppk.py`, `deeppk_enabled`) takes `true`, `"true"`, `"yes"`, `"on"` and `"1"` as enabled and passes `--deeppk`.
- **What reaches the job.** On the command line, `snakemake --config 'deeppk={enabled: true}'` gives the **string** `"true"` (checked with `snakemake.cli.parse_config` on 9.27.0; `{enabled: True}` gives `"True"`). The adapter enables Deep-PK, so the job sends the predicted SMILES to the University of Queensland server, and the `onstart` gate did not list `deeppk`, so its offline check (settings, `pred_type`, cache directory) did not run. The job's own pre-flight (`funsuite bioactivity --deeppk`, `_ensure_deeppk_ready`) still checks it at job start, after the earlier rules ran, which is the gap T119 closed for a literal `true`. Found by running the verify line of T119, `--config 'deeppk={enabled: true, cache_dir: /dev/null/cache}'`, which passed the gate before and after its change.
- **ADMET-AI is the mirror image, and harmless.** The top of the Snakefile keeps `admet_ai` in the gate unless `step4.admet_ai.enabled is False`; the adapter's `_is_false` also takes `"false"`, `"no"`, `"off"` and `"0"`. With the string `"false"` the rule passes `--skip-admet-ai` and the gate still verifies `admet_ai`: it over-checks, which fails a run that would not have needed the env, never one that would have failed later.

## Task card

**T152 · Read `deeppk.enabled` and `step4.admet_ai.enabled` for the gate exactly as the rule does** — S · spec —

Files: `src/funsuite_bgc_np/setup_tools.py`, `workflow/Snakefile`, `tests/test_workflow_patterns.py` (`TestDeepPKOptIn`), `config/README.md`, `docs/step_04_bioactivity_and_properties.md`.

Do:
1. Add `setup_tools.step4_options_from_config(config) -> {"skip_admet_ai": bool, "deeppk": bool}`, next to `step3_options_from_config`, reading the two switches with the adapters' spellings (`deeppk_enabled`, `_is_false`).
2. In `workflow/Snakefile`, expand the Step 4 gate in `onstart` from it, as Step 3's `classify` is, instead of the two top-level `STEP4_TOOLS` appends (the targets only need `"bioactivity"` / `"predict"`; keep the parse free of the package, as it is today). Keep `STEP4_TOOLS` meaning the listed names.
3. A test in `tests/test_workflow_patterns.py` compares the function with `deeppk_enabled` and `adapters.admet_ai._is_false` over `True`, `False`, `None`, `"true"`, `"True"`, `" yes "`, `"on"`, `"1"`, `"false"`, `"no"`, `1`, `0`, `""`, `[]`, `{}`, as the Step 3 one does, and runs the real `onstart` body with `{"deeppk": {"enabled": "true"}}` (gates `deeppk`) and `{"step4": {"admet_ai": {"enabled": "false"}}}` (does not gate `admet_ai`). Update the static test that looks for `.get("enabled", False) is True` in the Snakefile.
4. Docs: drop the "string" caveat T119 wrote in `config/README.md` (the gate's Deep-PK opt-in) and say that both spellings are read alike.

Verify:

```bash
conda activate funsuite-bgc-np
python -m pytest tests/test_workflow_patterns.py -q -m "not integration"
python -m pytest -m "not integration" -q
ruff check src workflow tests
uvx snakefmt==2.0.3 --check workflow Snakefile
snakemake -n --configfile .tests/integration/config/config.yaml
# a real run (dry runs never trigger `onstart`) in a scratch directory with no data/genomes, stops at the gate before any job:
snakemake --cores 1 --configfile .tests/integration/config/config.yaml --config 'deeppk={enabled: true, cache_dir: /dev/null/cache}'   # the gate names /dev/null/cache
```

Done when: the string and the boolean spellings of the two switches give one gate and one set of flags, and the verify line above stops at the gate naming the configured directory.

Commit: `fix(gate): read deeppk.enabled and step4.admet_ai.enabled for the onstart gate exactly as the Step 4 rule does`

## Reporting

End with: the `Verify` output (honest, including failures), the docs you updated, the Conventional Commits message, and the status update in `docs/remediation/README.md`.
