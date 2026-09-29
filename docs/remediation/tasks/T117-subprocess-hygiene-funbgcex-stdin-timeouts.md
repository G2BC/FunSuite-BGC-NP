# T117 · Subprocess hygiene: FunBGCeX `pfam` mode waits on stdin, a no-op `auto_download` option, `funsuite mine` has no `--timeout-min`, health probes outlive their timeout (found in T74, T104, T93)

Phase 4 · effort S · depends on: T74, T88, T104; after T100, T95 and T101 (`cli.py`) · spec: —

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

- **(16) FunBGCeX blocks on stdin.** Upstream 1.0.1 (`~/miniforge3/envs/funsuite-funbgcex/lib/python3.12/site-packages/funbgcex/main.py:60-86`): in `-m pfam`, a `-p` value that is not a `NAME` of `data/hmm/fungalSM/fungalSM.hmm` prints "... does not exist in the database." and loops on `input("Do you want to check the available protein family names? y/n: ")` until it reads `y` or `n`. FunSuite starts it without `stdin` (`funbgcex.py:475-490`: `reporter.run_command(...)` → `subprocess.Popen` with no `stdin` at `reporting.py:405-414`, or `run_process(...)`), so the child inherits the parent's stdin: from a terminal `funsuite funbgcex ... --pfam <typo>` sits at a prompt the log hides (stdout is captured into the tool log), under Snakemake or the web server an `EOFError` from the closed stdin ends it with a traceback. `run_funbgcex` exposes `pfam` (`:358`) and passes `-p` (`:453-454`).
- **(17) `auto_download` is accepted and ignored.** `run_funbgcex(..., auto_download: bool = False, ...)` (`funbgcex.py:370`) never reads it (it is not in the body), and `FunBGCeXTool.run_options = keyword_options(run_funbgcex) | {"sample_name"}` (`:550`) makes it a valid `discover_bgcs` option since T104. `discover_bgcs(auto_download=True)` therefore passes the option check and does nothing, against `AGENTS.md`'s "no downloads, no silent fallback": a caller who passes it believes something is downloaded.
- **(23a) `funsuite mine` has no `--timeout-min`.** T88 gave every other Step 1 command one (the loop at `cli.py:2026-2046`: antismash, fbgm, funbgcex, icsbgc, cassis, smips, starfish, corefinder, consolidate, bigscape, mibig-blast, structure, classify, bioactivity, bgc-mac, bgc-map, admet-ai, chamois), but not `mine`; its tools run on their `TOOL_TIMEOUTS_MIN` defaults and the user cannot lengthen or shorten them from that command, although `discover_bgcs` and each tool already take `timeout_min`.
- **(23b) The health probe `check_tools_health_with` uses a bare `subprocess.run(..., timeout=600)`** (`setup_envs.py:682-688`; also `tool_envs.distribution_version`, `:132-138`, `timeout=120`). `subprocess.run` kills only the direct child on timeout; the probe imports the package and runs each tool's health check, which starts binaries (`--version`), so grandchildren can outlive the timeout. T88 gave the tool runs a process-group kill (`reporting.run_process`); the probes were left on the plain form.

## Task card

**T117 · Subprocess hygiene** — S · spec — · depends T74, T88, T104 (after T100, T95, T101)

Files: `src/funsuite_bgc_np/funbgcex.py`, `src/funsuite_bgc_np/reporting.py` (`run_process`, `PipelineReporter.run_command`), `src/funsuite_bgc_np/setup_envs.py`, `src/funsuite_bgc_np/tool_envs.py`, `src/funsuite_bgc_np/cli.py` (the `mine` parser and its call), `src/funsuite_bgc_np/mining.py`, `tests/test_funbgcex.py`, `tests/test_reporting.py`, `tests/test_mining.py`, `tests/test_setup.py`, `tests/test_workflow_patterns.py` (`_CLI_THRESHOLD_FLAGS` if it lists timeouts), `README.md`, `docs/step_01_bgc_mining.md`.

Do:
1. **stdin.** No wrapped tool is meant to read the terminal. `run_process` and `run_command` start their child with `stdin=subprocess.DEVNULL` unless the caller passes another value. Check each tool that could read stdin (Nextflow under InterProScan, `perl`, `diamond`, `hmmsearch`) against its documentation before making it the default for all, and keep an explicit `stdin=None` opt-out for a caller that needs it; if one tool needs it, exempt that tool by name in a comment. A test that a child reading stdin (`python -c "input()"`) gets EOF at once instead of waiting.
2. **FunBGCeX names before the run.** `-m pfam` with an unknown family fails loudly *before* launching: read the `NAME` lines of the installed package's `data/hmm/fungalSM/fungalSM.hmm` (the file upstream's own check reads; no algorithm is reimplemented) and raise `ValueError` naming the value and a few close matches (`difflib`), and `-m target`'s missing FASTA likewise. With item 1 in place upstream's prompt gets EOF anyway; this makes the message actionable.
3. **`auto_download`.** Remove it from `run_funbgcex`'s signature (and its docstring), so `discover_bgcs(auto_download=True)` is refused by the T104 check with the "did you mean" text. Search the repository for other accepted-and-ignored options in the Step 1 tools' signatures (`git grep` each `run_*` parameter that its body never reads) and list what you find in the commit message; remove only the ones that mislead (a name that promises a download or a fallback).
4. **`funsuite mine --timeout-min`.** Add it through `_add_timeout_option` in the loop at `cli.py:2026-2046` (key `mining`? read `TOOL_TIMEOUTS_MIN` first: if `mine` has no key, define what the value means: one limit **per external tool run** of that command, each Step 1 tool and the consolidation getting the same number, which is how `consolidate`'s covers "the DIAMOND, BiG-SCAPE and CoreFinder runs of the consolidation"), forward it as `timeout_min` to `discover_bgcs`, and say in `--help` what it bounds.
5. **Probes.** Run the health probes (`check_tools_health_with`, `distribution_version` and the other probes at `tool_envs.py:111,152,196`) through `run_process` with a `TimeLimit`, so the process group dies with the probe, or record in a comment why a plain `subprocess.run` is enough for each. The 600 s / 120 s values stay as they are.

Verify:

```bash
conda activate funsuite-bgc-np
python -m pytest tests/test_funbgcex.py tests/test_reporting.py tests/test_mining.py tests/test_setup.py tests/test_workflow_patterns.py -q
python -m pytest -m "not integration" -q
ruff check src workflow tests
funsuite mine --help | grep -A2 -- --timeout-min
# FunBGCeX with a bad family name fails at once, naming close matches (needs FUNSUITE_FUNBGCEX_ENV)
funsuite funbgcex data/genomes/NC_007194.1 --mode pfam --pfam PKS_KS --output-dir "$(mktemp -d)" --log-dir "$(mktemp -d)"
python -c "import funsuite_bgc_np.mining as m; m.discover_bgcs('x', auto_download=True)"     # TypeError naming auto_download
```

Done when: no Step 1 child process can wait on the terminal, `-m pfam` with a wrong name fails before the run with close matches, `auto_download` is gone, `funsuite mine --timeout-min` exists and bounds each tool run, and the probes are bounded as tool runs are (or say why not).

Commit: `fix(funbgcex): give tools a closed stdin and check the pfam name first; add mine --timeout-min; drop the no-op auto_download`

## Reporting

End with: the `Verify` output (honest, including failures), the docs you updated, the Conventional Commits message, and the status update in `docs/remediation/README.md`.
