# T118 · Pre-flight gaps: the BiG-SCAPE gate ignores SQLAlchemy, `consolidate` does not verify its own searches, the `onstart` gate skips `cassis.meme_bin_dir` and checks Step 3 services the config disables, and `corefinder` without `antismash` fails only inside its job (found in T94, T73, T81, T51 and the end-to-end runs)

Phase 4 · effort M · depends on: T94, T99, T51; after T103, T96, T95, T101 (`Snakefile`, `setup_tools.py`, `required_tools_for_step`) and T114 · spec: —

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

`AGENTS.md`: verify everything up front and fail immediately, never during the run. Five gaps where the gate and the run disagree (the fifth, item 23, was added on 2026-09-30 from the end-to-end runs):

- **(18) BiG-SCAPE's check does not look at SQLAlchemy.** `bigscape.bigscape_runtime_problem` (`bigscape.py:130-152`) refuses only a `big_scape` that is missing or whose version does not start with `2.`. T94 pinned `sqlalchemy=2.0.2` in `workflow/envs/bigscape.yaml:27` because the bioconda package allows `>=2.0.2`, a fresh env resolves 2.1, and under 2.1 every run fails at start in `DB.init_run` with `sqlalchemy.exc.ObjectNotExecutableError`. `docs/step_01_bgc_mining.md:143` says "the pre-flight does not check the SQLAlchemy version". A `funsuite-bigscape` built before the pin passes `funsuite setup --check-only`, `ensure_tool_ready("bigscape")` and the `onstart` gate, then fails inside consolidation after the MIBiG search has run. The same function backs the setup health check (`setup_tools.py:746-751`) and `bootstrap_bigscape` (`:1284`), so one fix covers all three.
- **(19) Consolidation does not verify the searches it will run.** `funsuite consolidate` pre-flights only CoreFinder (`cli.py:2508-2515`); `funsuite mine` verifies its mining tools and CoreFinder (`:2181-2192`); the composite `consolidate` health only imports Biopython and pydantic (`setup_tools.py:900-901`). Consolidation runs the MIBiG DIAMOND search and BiG-SCAPE by default (`skip_*` false), so a missing DIAMOND, KnownClusterBlast database or Pfam file surfaces mid-run: the BiG-SCAPE checks run in `run_bigscape` after the MIBiG search (`etl.py` order: MIBiG, then BiG-SCAPE) and are fatal (T73). The web runner already does it right (`server/pipeline_runner.py`, Step 1 pre-flight: `mibig_blast` unless `skip_mibig_blast`, `bigscape` unless `skip_bigscape`, `corefinder` unless skipped), the default `tools.step1` lists both so the default Snakemake gate covers them, but a config that lists `consolidate` without `mibig_blast`/`bigscape` (and `consolidation.skip_*: false`) is not verified.
- **(20, the part T103 leaves) The `onstart` gate ignores `cassis.meme_bin_dir` / `icsbgc.meme_bin_dir`.** The adapters pass those keys as `--meme-bin-dir` (`workflow/scripts/adapters/cassis.py:66-67`, `icsbgc.py:47-48`), and `funsuite cassis` applies it before its pre-flight (`cli.py:2068-2076`, `_apply_meme_bin_dir`). `workflow/Snakefile` `onstart` exports `smips.interproscan` and `mibig_blast.database_dir` for the gate but nothing for MEME, so the gate looks at `FUNSUITE_MEME_DIR`/`PATH` while the job uses the config directory: a working config fails the gate, and a wrong `meme_bin_dir` is never verified. T103 removes only the image-side refusal in `common.smk`.
- **(22) The Step 3 gate checks services the config disables.** `onstart` removes CHAMOIS from Step 3's composite gate when `step3.chamois.enabled` is false (T51; T101 turns it into opt-in) but keeps `npclassifier` and `classyfire`, while the Step 3 strategy passes `--skip-npclassifier` / `--skip-classyfire` for `npclassifier.enabled: false` / `classyfire.enabled: false` (`workflow/scripts/strategies/classification_strategies.py:59-64`). Their checks (endpoint URL, cache directory, rdkit, `setup_tools.py:910-923`) are cheap but they can fail a run that would not have used the service.

- **(23, added 2026-09-30) `corefinder` in `tools.step1` without `antismash` fails only inside its job.** The `corefinder_annotation` rule's declared input is `get_primary_mining_dirs` (`workflow/rules/common.smk:375-384`: whichever mining tools are active), but its job is handed `results/<sample>` (`workflow/scripts/run_mining_tool.py:33-36`) and `corefinder.find_corefinder_inputs` (`corefinder.py:482-554`) looks for the antiSMASH region GenBank files by convention (`results/<sample>/antismash`); with none it raises `FileNotFoundError: No GenBank files or antiSMASH regions were found in CoreFinder input` (`:553-555`). So `tools.step1: [funbgcex, corefinder, consolidate]` passes the dry run and the `onstart` gate and fails in the corefinder job (seen on a NC_007194.1 slice in the first end-to-end session; the default config lists `antismash`, so the default run is not affected). Neither the dry run nor the gate can see it, because it is about which files will exist, not which tools are installed: a parse-time check like the stale-`containers` one (`common.smk:124-134`) is the place, and it also makes `snakemake -n` refuse.

## Task card

**T118 · Make the gate verify what the run will do** — M · spec — · depends T94, T99, T51 (after T103, T96, T95, T101, T114)

Files: `src/funsuite_bgc_np/bigscape.py`, `src/funsuite_bgc_np/setup_tools.py` (composite `consolidate` health, `required_tools_for_step`), `src/funsuite_bgc_np/cli.py` (`consolidate` and `mine` pre-flight), `src/funsuite_bgc_np/server/pipeline_runner.py` (use the shared helper), `workflow/Snakefile` (`onstart`), `tests/test_tools.py`, `tests/test_bigscape.py`, `tests/test_workflow_patterns.py`, `tests/test_pipeline_runner.py`, `workflow/rules/common.smk` (item 23), `docs/step_01_bgc_mining.md`, `config/README.md`. Over ~10 files: split (20), (22) and (23) into a follow-up card at the start if needed.

Do:
1. **(18)** `bigscape_runtime_problem` also reads SQLAlchemy's version in the interpreter it will run BiG-SCAPE with (`tool_envs.distribution_version(python, "sqlalchemy")`) and refuses one that is missing or in the range that breaks 2.0.3. Establish the boundary at run time, not from this card: the installed `funsuite-bigscape` env holds 2.0.2 (works, T94) and a scratch env can hold 2.1.x (fails, T94); read BiG-SCAPE's own requirement (`importlib.metadata.requires("big-scape")` and its `environment.yml`) and write the check from that. The message names the version found, the pin, `workflow/envs/bigscape.yaml` and `funsuite setup --tools bigscape`. Update the sentence at `docs/step_01_bgc_mining.md:143`.
2. **(19)** One helper, next to `required_tools_for_step`, returns the tools consolidation will call for the given options (`mibig_blast` unless skipped, `bigscape` unless skipped, `corefinder` when run) and is used by `funsuite consolidate`, `funsuite mine`, the web runner (replacing its inline list) and the Snakemake gate (reading `consolidation.skip_bigscape`, `skip_mibig_blast`, `skip_corefinder` from the config, as the rule does). A skipped search is not verified, as today.
3. **(20)** `onstart` applies `cassis.meme_bin_dir` and `icsbgc.meme_bin_dir` to the gate exactly as the CLI's `_apply_meme_bin_dir` does (set `FUNSUITE_MEME_DIR` from the config for the gate, resolved like the other keys), so the gate verifies the directory the job will use. If both are set and differ, refuse with a message naming both.
4. **(22)** The Step 3 gate follows `npclassifier.enabled` and `classyfire.enabled` (and `step3.chamois.enabled` as T101 defines it) with `required_tools_for_step(3, ...)`, the same flags the strategy turns into `--skip-*`; one function, so the gate and the rule read the flags from one place. A test fails when the strategy and the gate read a different set of flags.
5. **(23)** `common.smk` refuses at parse time (a dry run included), with a `WorkflowError`, a `tools.step1` that lists `corefinder` without `antismash`: "corefinder reads antiSMASH's region GenBank files (results/<sample>/antismash): add antismash to tools.step1 or drop corefinder". Declaring `results/{sample}/antismash` as the rule's input instead is not taken: it would add antiSMASH to the run without being asked. Test in `tests/test_workflow_patterns.py`: refused without `antismash`, accepted with it (the default config parses unchanged).
6. Tests: a bigscape env with SQLAlchemy 2.1 is refused by `check_tool_health("bigscape")`; `funsuite consolidate` on a sample fails before extraction when `diamond` is missing (patch the binary lookup); the Snakemake gate call includes `mibig_blast`/`bigscape` for a `consolidate`-only config and omits them with the skip flags; the MEME directory reaches the gate; a disabled ClassyFire is not gated.

Verify:

```bash
conda activate funsuite-bgc-np
python -m pytest tests/test_tools.py tests/test_bigscape.py tests/test_workflow_patterns.py tests/test_pipeline_runner.py -q
python -m pytest -m "not integration" -q
ruff check src workflow tests
snakefmt --check workflow Snakefile
snakemake -n --configfile .tests/integration/config/config.yaml
funsuite setup --check-only --tools bigscape                      # names the SQLAlchemy version on an env built before the pin
snakemake -n --snakefile workflow/Snakefile --configfile .tests/integration/config/config.yaml --config 'tools={step1: [funbgcex, corefinder, consolidate]}'   # (23) refused at parse time, naming corefinder and antismash
# a real run, not -n (dry runs never trigger `onstart`), stops at the gate before any job; it leaves empty results/, logs/ and tmp/ in the worktree (git-ignored)
snakemake --cores 1 --configfile .tests/integration/config/config.yaml --config 'tools={step1: [consolidate]}' 'mibig_blast={database_dir: /nonexistent}'   # stops at the gate naming the missing MIBiG database, although `mibig_blast` is not in tools.step1
```

Done when: `funsuite setup --check-only`, the CLI and the `onstart` gate refuse a BiG-SCAPE env with a breaking SQLAlchemy before any job, `consolidate`/`mine`/the web runner/the gate verify the searches consolidation will run, the gate uses the MEME directory the job uses, it skips services the config disables, and a `corefinder` without `antismash` in `tools.step1` is refused before any job, `snakemake -n` included.

Commit: `fix(preflight): verify SQLAlchemy for BiG-SCAPE, the consolidation searches, the configured MEME directory and only the enabled Step 3 services, and refuse corefinder without antismash at parse time`

## Reporting

End with: the `Verify` output (honest, including failures), the docs you updated, the Conventional Commits message, and the status update in `docs/remediation/README.md`.
