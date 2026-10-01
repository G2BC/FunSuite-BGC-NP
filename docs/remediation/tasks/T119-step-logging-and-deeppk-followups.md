# T119 · Step 2-4 loggers print every line twice, Deep-PK's job id reaches no log, spelling variants of one SMILES are submitted twice, the gate ignores the configured cache directory (found in T87, T91)

Phase 4 · effort M · depends on: T91, T87; after T95 (Deep-PK opt-in, `step4_bioactivity_properties.py`, `Snakefile`), T101, T110/T115 (`step2_structure_predictor.py`) and T118 (gate) · spec: —

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, and the files listed under **Files**. Do not read the audit report or other task files.

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, and the files the card lists. Do **not** read the audit report, its journals, or other task files. If the card says "spec: C1.3", the task file already embeds that paragraph.
2. Budget: one task = one branch = one commit. A card lists at most ~10 files; if the work grows beyond that, stop, split the remainder into a new card in `docs/remediation/tasks/`, and commit what is done and green.
3. Rules that apply to every card: never reimplement a wrapped tool's algorithm; a missing binary/package/weight is a loud preflight failure; any value not produced by upstream carries `method: funsuite-heuristic:<name>` (T01) or is `null`; anything marked *unverified* in the card is verified against the named upstream source (fetch it) before it is coded, never guessed; a wrapper that cannot run on this host is marked unverified in its docstring and README.
4. Every task ends with: its `Verify` commands run and their output reported honestly; docs touched in the card updated; the Conventional-Commits message printed (commit only when asked); the task's checkbox ticked in `docs/remediation/README.md`.
5. Statuses in `docs/remediation/README.md`: `todo` / `in-progress (branch)` / `done (commit)` / `blocked (why)`.

## Standing rules

never reimplement a wrapped tool's core algorithm; a missing binary/package/weight is a loud preflight failure, never a silent fallback; any value not produced by the upstream tool says so in its `method`/provenance field; a wrapper that cannot be exercised on this host is marked **unverified pending an environment where the real tool is present**. Efforts: S < 1 day, M 1–3 days, L 3–7 days, XL > 1 week.

## Why this card exists (state on 2026-09-29, tip `322d859`)

- **(35) `funsuite structure` prints every INFO line twice.** `step2_structure_predictor.py:105-111` builds `logging.getLogger("funsuite.step2")`, attaches a `StreamHandler` when it has none and never sets `propagate = False`; `cli.py` never configures logging. The cause is likely (from reading, not run here) that pikachu's `kekulisation.py` calls the module-level `logging.debug/info/error` (`pikachu/chem/kekulisation.py:66,79,140,176,181,187,189`), which run `logging.basicConfig()` when the root logger has no handler, so `funsuite.step2` records also reach a root `StreamHandler`. The same pattern, without `propagate = False`, is in `step3_chemical_classifier.py:97-111` and `step4_bioactivity_properties.py:171-186`; each `setup_logger(log_file)` call also adds a new `FileHandler`, so a second call in one process logs to the file twice.
- **(36b) Deep-PK's job id reaches no log.** `deeppk.py:603` logs "Deep-PK job %s submitted" at INFO on `funsuite.deeppk` (`:77`), which has no handler; Step 4's `setup_logger` configures only `funsuite.step4`. The INFO lines reach neither the Step 4 log nor the terminal; only the summary (`step4_bioactivity_properties.py:466-469`) and `metadata.deeppk.jobs` (`:461`) keep the id.
- **(36a) Two spellings of one molecule are submitted twice.** `deeppk.py:651` loops `unique_smiles(...)` (exact strings); the canonical form is only the cache key (`rdkit_canonical_smiles` `:428-439`, used `:475`). Two spellings that are not yet cached both go into one job (`:651-660`). The answer must fan back out per spelling: `step4_bioactivity_properties.py:300-301` raises when `deeppk.smiles` differs from the caller's, and `_read_cache` (`:478-500`) already builds `smiles=<caller spelling>`, `submitted_smiles=<other spelling>` for a cache hit.
- **(36c) The `onstart` gate checks the default cache directory.** `workflow/Snakefile` `onstart` → `preflight_check_tools(...)` → `setup_tools.py:926-932` `check_deeppk_health()` with no config, so `deeppk.py:731` (`cfg = config or DeepPKConfig()`) verifies `~/.funsuite/deeppk/cache` and not the `deeppk.cache_dir` of `config/config.yaml`. NPClassifier (`setup_tools.py:910-916`, config `npclassifier.cache_dir`) and ClassyFire (`:918-923`, `classyfire.cache_dir`) have the same gap. Mitigation that exists: the rule's CLI pre-flight checks the configured settings (`cli.py:351-358` `_ensure_deeppk_ready(config)`, `:267` `_ensure_npclassifier_ready`, `:454` `_ensure_classyfire_ready`), so an unwritable configured directory fails at job start, after earlier rules ran, instead of at `onstart`.

## Task card

**T119 · Logging and Deep-PK follow-ups** — M · spec — · depends T91, T87 (after T95, T101, T110/T115, T118)

Files: `src/funsuite_bgc_np/step2_structure_predictor.py` (logger only), `src/funsuite_bgc_np/step3_chemical_classifier.py`, `src/funsuite_bgc_np/step4_bioactivity_properties.py`, `src/funsuite_bgc_np/deeppk.py`, `src/funsuite_bgc_np/setup_tools.py` (`preflight_check_tools` and the three health entries), `workflow/Snakefile` (`onstart`), `tests/test_step2.py`, `tests/test_step3.py`, `tests/test_step4.py`, `tests/test_deeppk.py`, `tests/test_workflow_patterns.py`, `docs/step_04_bioactivity_and_properties.md`, `config/README.md`. Over budget: split (36c) into its own card if needed.

Do:
1. **(35)** `logger.propagate = False` in the three step loggers, and `setup_logger` adds a `FileHandler` for a given path only once (remove the previous file handler of that logger, or check `handler.baseFilename`). Confirm the cause first: import pikachu, log once, count the lines; if the cause is different, fix that. A test imports the pikachu module the Step 2 code uses and asserts one line per record.
2. **(36b)** The Deep-PK logger's records reach Step 4's log file and the terminal: attach Step 4's handlers to `funsuite.deeppk` in `setup_logger` (or make it a child logger, `funsuite.step4.deeppk`), and test that the job-id line is written.
3. **(36a)** Submit one molecule once: group the caller's SMILES by canonical form, submit one representative per group, and fan the result out to every spelling (`smiles` = the caller's, `submitted_smiles` = the one sent), keeping the failure records per spelling. Update the tests around `step4_bioactivity_properties.py:300-301` so they pass through the fan-out.
4. **(36c)** The gate verifies the configured settings: `preflight_check_tools` accepts the per-tool settings the rules will use (at least `deeppk`, `npclassifier`, `classyfire` `cache_dir`, endpoints) and passes them to the health check, reading them in `onstart` from the same config sections the strategies read. With T95, Deep-PK is gated only when enabled.
5. Docs: the three loggers and where their output goes; the fan-out rule for Deep-PK.

Verify:

```bash
conda activate funsuite-bgc-np
python -m pytest tests/test_step2.py tests/test_step3.py tests/test_step4.py tests/test_deeppk.py tests/test_workflow_patterns.py -q
python -m pytest -m "not integration" -q
ruff check src workflow tests
snakefmt --check workflow Snakefile
snakemake -n --configfile .tests/integration/config/config.yaml
S="$(mktemp -d)" && cp -R results/GCA_014839625.1 "$S/"
funsuite structure "$S/GCA_014839625.1" --log-dir "$S/logs" 2>&1 | sort | uniq -c | sort -rn | head -3     # no line twice (needs FUNSUITE_RAICHU_ENV)
# a real run, not -n (dry runs never trigger `onstart`), stops at the gate before any job; run it in a scratch
# directory with no data/genomes. A boolean on --config arrives as the string "true" (T152), so the override is a
# second config file, in which YAML makes it a boolean:
printf 'tools: {step1: [], step2: [], step3: [classify], step4: [bioactivity]}\ndeeppk: {enabled: true, cache_dir: /dev/null/cache}\n' > overrides.yaml
snakemake --cores 1 --configfile .tests/integration/config/config.yaml overrides.yaml   # the gate names /dev/null/cache, not ~/.funsuite/deeppk/cache
```

Done when: each INFO line of Steps 2-4 appears once, Deep-PK's job id is in the Step 4 log, one molecule is submitted once whatever its spelling, and the gate verifies the configured cache directories.

Commit: `fix(steps): log once, log Deep-PK's job id, submit each molecule once and gate on the configured cache directory`

## Reporting

End with: the `Verify` output (honest, including failures), the docs you updated, the Conventional Commits message, and the status update in `docs/remediation/README.md`.
