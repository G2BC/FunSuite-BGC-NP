# T96 · Step 1 strategy: wire `ConsensusMiningStrategy` into `bgc_consolidation` through the factory

Phase 4 · effort S · depends on: T63 · spec: C4.4; split from T63, 2026-09-28; decided 2026-09-29 (board decision 16): wire it

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, and the files listed under **Files**. Do not read the audit report or other task files.

## Decision (user, 2026-09-29)

**Wire `ConsensusMiningStrategy`; retiring it is off the table** (board decision 16), following the orchestrator's recommendation to keep the project standardized on the `AGENTS.md` Strategy pattern (Steps 1–4 are strategy classes selectable through `config/config.yaml`). The card used to offer two options; option (b), deleting the strategy and amending `AGENTS.md`, is dropped, and `AGENTS.md` is not amended. Only the wiring remains, as specified under **Task card**: the strategy is selectable in `config/config.yaml`, honours `output_dir`, `threads` and the sample metadata, and is what the Snakemake Step 1 consolidation rule runs through the factory, while the CLI (`funsuite consolidate`, `funsuite mine`) and the web runner behave exactly as they do today.

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, and the files the card lists. Do **not** read the audit report, its journals, or other task files.
2. Budget: one task = one branch = one commit. A card lists at most ~10 files; if the work grows beyond that, stop, split the remainder into a new card in `docs/remediation/tasks/`, and commit what is done and green.
3. Rules that apply to every card: never reimplement a wrapped tool's algorithm; a missing binary/package/weight is a loud preflight failure; any value not produced by upstream carries `method: funsuite-heuristic:<name>` (T01) or is `null`; anything marked *unverified* in the card is verified against the named upstream source (fetch it) before it is coded, never guessed; a wrapper that cannot run on this host is marked unverified in its docstring and README.
4. Every task ends with: its `Verify` commands run and their output reported honestly; docs touched in the card updated; the Conventional-Commits message printed (commit only when asked); the task's checkbox ticked in `docs/remediation/README.md`.
5. Statuses in `docs/remediation/README.md`: `todo` / `in-progress (branch)` / `done (commit)` / `blocked (why)`.

## Standing rules

never reimplement a wrapped tool's core algorithm; a missing binary/package/weight is a loud preflight failure, never a silent fallback; any value not produced by the upstream tool says so in its `method`/provenance field; a wrapper that cannot be exercised on this host is marked **unverified pending an environment where the real tool is present**. Efforts: S < 1 day, M 1–3 days, L 3–7 days, XL > 1 week.

## Findings (state on 2026-09-29, after T88, T90, T97, T98 and T105)

- **No production caller.** `StrategyFactory.get_mining_strategy` (`workflow/scripts/factory.py`) and `ConsensusMiningStrategy` (`workflow/scripts/strategies/mining_strategies.py`) are only instantiated by `tests/test_workflow_patterns.py::test_strategy_factory_mining`. The `bgc_consolidation` rule (`workflow/rules/step_01_bgc_mining.smk`) runs `workflow/scripts/run_consolidation.py`, which calls `consolidate_sample` in-process. No config key selects a mining strategy, while Steps 2–4 have `step2.engine`, `step3.method` and `step4.model` (`StrategyFactory._lookup` names the config key in its error for those three, not for mining). `factory.py` (`StrategyFactory`, the comment above `_mining_strategies`) points here.
- **The class no longer ignores threads or the time limit, but it still does not fit the rule.** T88 made `mine(genome_path, output_dir, config, threads, log_file)` run `funsuite consolidate <output_dir> --assembly <genome_path> --cpus <threads>` through `run_step_command` (`strategies/base.py`: the rule's `timeouts.consolidation` becomes `--timeout-min` and stops the command past it). T97 and T90 removed `starship_cutoff` and made the thresholds table-driven. What is still wrong or missing:
  - the arguments are misnamed: `genome_path` is the `--assembly` and `output_dir` is passed as the *sample results directory*, while the rule's `output_dir` is `results/<sample>/consolidated/` and the returned path is built as `output_dir / "consolidated" / "fungi_bgc_consolidated.json"`, which is wrong for that value;
  - it forwards only `min_overlap_bp`, `min_overlap_fraction` and the three `skip_*` flags. The rule's `bigscape_cutoff`, `bigscape_classify`, `mibig_evalue` and `mibig_db_dir`, the `--gff`, and the sample sheet's `organism` / `strain` / `taxonomy` / `tax_id` (`sample_metadata`) never reach the command, although `funsuite consolidate` accepts all of them (`cli.py`: `_add_sample_metadata_args`, `_add_consolidation_search_args`, `_add_timeout_option`, `--gff`);
  - no rule or script calls it, so none of the above is exercised in production.

## Task card

**T96 · Wire the Step 1 strategy** — S · spec C4.4 · depends T63 · runs after T103

Do:
1. **Config.** Add `consolidation.strategy: "consensus"` to `config/config.yaml` and document it in `config/README.md`. The rule passes it as a param, as `step2_structure_prediction` does for `engine` (a `config.get("consolidation", {}).get("strategy", "consensus")` read). An unknown name raises `ValueError` naming the valid choices *and* `consolidation.strategy` (extend `StrategyFactory._lookup`'s call for mining the way the other three stages pass their config key).
2. **The strategy.** Rename `genome_path` to what it is and give `mine` the arguments the rule has: the sample results directory (`sample_dir`), the consolidation `output_dir` (`results/<sample>/consolidated/`, passed as `--output-dir`), the optional `assembly` and `gff`, `config`, `threads` and `log_file`; return `output_dir / "fungi_bgc_consolidated.json"`. Update the `MiningStrategy` base signature and docstring in `strategies/base.py` (and `strategies/__init__.py` if a name changes). It forwards every value the rule script passes today, only when set (the T62 pattern, no literal fallback): `--min-overlap-bp`, `--min-overlap-fraction`, `--skip-bigscape`, `--skip-mibig-blast`, `--skip-corefinder`, `--bigscape-cutoff`, `--bigscape-classify`, `--mibig-evalue`, `--mibig-dir`, `--cpus` from `threads`, the timeout (`run_step_command`, already there) and `--organism` / `--strain` / `--taxonomy` / `--tax-id` from the sample metadata.
3. **The rule script.** `run_consolidation.py` reads the params, asks `StrategyFactory.get_mining_strategy(strategy)` for the strategy and calls `mine(...)`, as `run_structure_prediction.py` does for Step 2; its standalone CLI mode takes a `--strategy` option (default `consensus`) and goes through the same path, so a rule run can be reproduced from the command line. Design: the strategy keeps running `funsuite consolidate`, like the Step 2–4 strategies (one place where the workflow reaches the package, the rule's log and the process-group timeout of `run_step_command` come for free). If the executor finds a reason to call `consolidate_sample` in-process instead (a byte-identical result is the test), record the reason in the report; either way the rule goes through the factory.
4. **What must not change.** `funsuite consolidate`, `funsuite mine` and the web runner keep calling `consolidate_sample` exactly as they do, and their behaviour and defaults do not change (a test that they do not import the strategy is enough). The consolidated JSON the rule writes equals the one the current rule writes, byte for byte apart from timestamps.
5. **Docs and skill.** Remove the "no rule calls it" comment in `factory.py`; update `docs/step_01_bgc_mining.md` (the Snakemake consolidation paragraph), `README.md` (the Step 1 DAG line) and `.claude/skills/snakemake-workflow-best-practices/SKILL.md` (the Step 1 strategy line and the factory list) so they say the rule runs the configured strategy.

Files: `workflow/scripts/strategies/{mining_strategies.py,base.py,__init__.py}`, `workflow/scripts/factory.py`, `workflow/scripts/run_consolidation.py`, `workflow/rules/step_01_bgc_mining.smk`, `config/config.yaml`, `config/README.md`, `tests/test_workflow_patterns.py` (the mining-strategy test and the `run_consolidation_job` tests that mock `consolidate_sample`), `docs/step_01_bgc_mining.md`, `README.md`, `.claude/skills/snakemake-workflow-best-practices/SKILL.md`. `AGENTS.md` is not touched.
Coordinate with T100 (which then gives the consolidation rule its `threads` default) and with T103 (edits `config/config.yaml` and `step_01_bgc_mining.smk` too; merge one at a time).

Tests to add or rewrite: the wiring test that pins the consolidation runner to `consolidate_sample`'s real keyword names (the README's "Wiring test" bullet describes it) becomes one that every flag the strategy emits is accepted by `funsuite consolidate`'s real parser, and that bullet is updated; the strategy's command for a full config (every flag above appears, once, with the right value), for an empty config (only the mandatory arguments and no invented default), an unknown `consolidation.strategy` (the error names the choices and the key), the returned path, and that `config/config.yaml`'s `consolidation.strategy` is a registered name.

Verify:

```bash
conda activate funsuite-bgc-np
python -m pytest tests/test_workflow_patterns.py -q
python -m pytest -m "not integration" -q
ruff check src workflow tests                                     # 0 findings
snakefmt --check workflow Snakefile
snakemake -n --configfile .tests/integration/config/config.yaml
# live, in a scratch directory: the consolidated JSON matches the one written before the change
snakemake results/GCF_000002655.1/consolidated/fungi_bgc_consolidated.json --cores 4 \
  --configfile config/config.yaml -d "$(mktemp -d)"               # then compare with the pre-change output: jq -S on both, timestamp fields dropped
```

Done when: the `bgc_consolidation` rule runs the strategy named by `consolidation.strategy` through `StrategyFactory`, an unknown name fails naming the choices, the strategy forwards every option and the sample metadata, the CLI and web paths are unchanged, and a live rule job writes the same consolidated JSON as before.
Commit: `refactor(workflow): run the Step 1 consolidation through its configured strategy`

## Reporting

End with: the `Verify` output (honest, including failures), the docs you updated, the Conventional Commits message, and the status update in `docs/remediation/README.md`.
