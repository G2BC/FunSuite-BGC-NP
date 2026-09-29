# T129 · The default `--log-dir` is `logs/` relative to the current directory (found in T99)

Phase 4 · effort M · depends on: T99, T62; after T100, T95, T101, T117, T118 (`cli.py`, adapters, runner) · spec: —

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

- `cli.py` has 35 options `add_argument("--log-dir", default="logs", help="Directory for structured run logs.")` (first `:721`, last `:2022`), and each command builds `PipelineReporter(args.log_dir)`. `reporting.py:253-258`: `PipelineReporter.__init__(self, log_root="logs", ...)` sets `self.run_dir = Path(log_root).resolve() / f"run-{timestamp}-{os.getpid()}"`, i.e. relative to the working directory. Running `funsuite` from another directory silently creates `logs/run-*` there (the T99 live runs left stray `logs/` directories in the main checkout).
- The web runner: `server/pipeline_runner.py:92` `JobPipelineReporter(..., log_root="logs")`, created at `:737` without `log_root`, so job logs land in the server's working directory; only the Step 2 subprocess gets an explicit `--log-dir` (the sample's `logs/`, `:427-451`, `:1083`), and the runner copies `reporter.run_dir` into `<sample>/logs/tool_logs` at the end (`:1085-1091`).
- Snakemake: the adapters `classyfire.py:95`, `admet_ai.py:81`, `chamois.py:85`, `maspr.py:55`, `bgc_mac_map.py:64`, `deeppk.py:100` and `npclassifier.py:75` pass `--log-dir <dir of the rule's log>`. The mining, structure and classification strategies and the antiSMASH, CASSIS, BiG-SCAPE, starfish, CoreFinder, icsBGC, FunBGCeX, SMIPS, f-BGM and MIBiG adapters do not, so their `funsuite` commands write `<snakemake -d>/logs/run-*` (the `onstart` block does `mkdir -p results logs tmp`, `workflow/Snakefile:109`) next to the rule's own `logs/<sample>/<rule>.log`. There is no `FUNSUITE_LOG_DIR`.

## Task card

**T129 · One default for where the run logs go** — M (35 options, mechanical) · spec — · depends T99, T62 (after T100, T95, T101, T117, T118)

Files: `src/funsuite_bgc_np/cli.py` (the 35 options and the code that builds each `PipelineReporter`), `src/funsuite_bgc_np/reporting.py` (`PipelineReporter.__init__`, a `default_log_root(...)` helper), `src/funsuite_bgc_np/server/pipeline_runner.py`, `workflow/scripts/adapters/*.py` and `workflow/scripts/strategies/*.py` that do not pass `--log-dir`, `workflow/scripts/run_*.py` standalone modes, `tests/test_reporting.py`, `tests/test_workflow_patterns.py`, `tests/test_server.py`, `README.md`, `config/README.md`.

Design (proposed; the runner checks it against each command's arguments and stops if a command has no sensible sample directory):
- Resolution order, in one helper: an explicit `--log-dir`; else `FUNSUITE_LOG_DIR`; else, for a command that works on a sample or writes an output directory, `<that sample's results directory>/logs` (the place the web runner already puts a job's logs); else `logs/` in the current directory, which stays only for `setup`, `bootstrap-*` and `view`, and `--help` says so. The 35 options' default becomes `None` (help text states the resolution) and the reporter resolves it.
- Snakemake: every adapter and strategy passes `--log-dir` (the directory of the rule's own log, as the seven that do), so no rule writes `logs/run-*` into the working directory; a test fails when an adapter/strategy command line lacks it.
- Web: `JobPipelineReporter` writes into the job's sample `logs/` from the start, not the server's working directory, and the final copy step goes.

Do: implement the helper and thread it through; keep every explicit `--log-dir` behaving as today; document the order in the README and `config/README.md`; tests for each rung of the order and for "no `logs/` appears in the cwd" (run a command in a temporary cwd and list it).

Verify:

```bash
conda activate funsuite-bgc-np
python -m pytest tests/test_reporting.py tests/test_workflow_patterns.py tests/test_server.py -q
python -m pytest -m "not integration" -q
ruff check src workflow tests
snakefmt --check workflow Snakefile
snakemake -n --configfile .tests/integration/config/config.yaml
# no logs/ in the working directory after a run started elsewhere
R="$(pwd)"; W="$(mktemp -d)"; S="$(mktemp -d)"
(cd "$W" && funsuite antismash "$R/data/genomes/NC_007194.1" --output-dir "$S/results" && ls -A "$W")          # empty: no logs/ here
FUNSUITE_LOG_DIR="$S/logs" funsuite consolidate "$S/results/NC_007194.1" && ls "$S/logs"
```

Done when: running any funsuite command from any directory leaves no `logs/` there (except the three named commands), the web runner and every Snakemake rule keep their logs beside their outputs, and the docs give the resolution order.

Commit: `refactor(logging): resolve the default log directory once; no run logs in the working directory`

## Reporting

End with: the `Verify` output (honest, including failures), the docs you updated, the Conventional Commits message, and the status update in `docs/remediation/README.md`.
