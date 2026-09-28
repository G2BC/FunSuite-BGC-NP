# T74 · FunBGCeX: drop the unused source clone; surface worker crashes

Phase 3 · effort S · depends on: T47 · spec: C3.7 (split from T47)

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, and the files listed under **Files**. Do not read the audit report or other task files.

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, and the files the card lists. Do **not** read the audit report, its journals, or other task files. If the card says "spec: C1.3", the task file already embeds that paragraph.
2. Budget: one task = one branch = one commit. A card lists at most ~10 files; if the work grows beyond that, stop, split the remainder into a new card in `docs/remediation/tasks/`, and commit what is done and green.
3. Rules that apply to every card: never reimplement a wrapped tool's algorithm; a missing binary/package/weight is a loud preflight failure; any value not produced by upstream carries `method: funsuite-heuristic:<name>` (T01) or is `null`; anything marked *unverified* in the card is verified against the named upstream source (fetch it) before it is coded, never guessed; a wrapper that cannot run on this host is marked unverified in its docstring and README.
4. Every task ends with: its `Verify` commands run and their output reported honestly; docs touched in the card updated; the Conventional-Commits message printed (commit only when asked); the task's checkbox ticked in `docs/remediation/README.md`.
5. Statuses in `docs/remediation/README.md`: `todo` / `in-progress (branch)` / `done (commit)` / `blocked (why)`.

## Standing rules

never reimplement a wrapped tool's core algorithm; a missing binary/package/weight is a loud preflight failure, never a silent fallback; any value not produced by the upstream tool says so in its `method`/provenance field; a wrapper that cannot be exercised on this host is marked **unverified pending an environment where the real tool is present**. Efforts: S < 1 day, M 1–3 days, L 3–7 days, XL > 1 week.

## Context (state after T47)

- T47 made the run path use only the installed `funbgcex==1.0.1` package (PyPI wheel, sha256 `bf9bea19…`), through `python -m funsuite_bgc_np.funbgcex_launcher`, in `workflow/envs/funbgcex.yaml` (conda env `funsuite-funbgcex`). Preflight requires exactly 1.0.1 with every requirement it declares satisfied, and the data files the wheel ships under `funbgcex/data/` (`FUNBGCEX_DATA_FILES`: `proteins.csv`, `signal_peptide_model.keras`, `DIAMOND/{fungal_SM_proteins,AspfumDB,HumanDB}.dmnd`, `hmm/core/core.hmm`, `hmm/fungalSM/fungalSM.hmm`).
- `bootstrap_funbgcex` (called by `funsuite setup` and `funsuite bootstrap-funbgcex`) still runs `git clone --depth 1 https://github.com/ydmatsd/funbgcex.git third_party/funbgcex/source`: an unpinned HEAD (on 2026-09-24 `a80954d`, dated 2026-09-02, whose `main.py --version` prints 1.0.2 and whose `AddPfam` signature differs from 1.0.1). Since T47 nothing executes or reads it; it costs a ~300 MB download for nothing. README (setup list, `bootstrap-funbgcex` example, FunBGCeX section) marks it "removal: T74".
- Upstream 1.0.1 `BGCeXtractor.py`, `BGCeXtractorMain`: with `workers > 1` the genomes go through `concurrent.futures.ProcessPoolExecutor.map(...)` whose results are never consumed, so an exception raised for a genome is swallowed; `allBGCs.csv` is still written afterwards (header only), which the T47 completeness gate accepts as "no BGC found". With `workers == 1` the exception propagates and the process exits non-zero. The wrapper stages exactly one GenBank file (`stage_genbank_inputs`), so `-w` (upstream: "Number of concurrently analyzed genomes") cannot speed a FunSuite run up.
- Upstream collects `glob(f"{results_dir}/**/BGCs.csv", recursive=True)` into `allBGCs.csv`. An incomplete output directory (no `allBGCs.csv`) is rerun in place by `run_funbgcex`, so per-genome `results/<stem>_results/BGCs.csv` left by an interrupted earlier run on a differently named input file would be merged into the new summary.

## Review (2026-09-28, `origin/main` `cb5c3ea`)

Still valid; nothing is done. Current locations:
- Clone: `bootstrap_funbgcex` at `funbgcex.py:204-241` (`git clone` at `:235`, `FUNBGCEX_REPOSITORY` at `:29`); `funbgcex_assets_dir` / `FUNSUITE_FUNBGCEX_DIR` at `:59-64`, tested at `tests/test_funbgcex.py:19,41-46,81`. Setup dispatches at `setup_tools.py:898-899`. `bootstrap_raichu` (`setup_tools.py:1004`) is the no-asset model to copy.
- CLI: `bootstrap-funbgcex --assets-dir` (`cli.py:738-747`, dispatch `:2034-2040`), `mine --funbgcex-workers` (`:535-537`, used at `:1939`), `funbgcex -w/--workers` (`:721-723`, used at `:2027`). `run_funbgcex` always passes `-w` (`funbgcex.py:389-390`).
- Reruns: `run_funbgcex` only `mkdir`s (`:367`); completeness is `is_funbgcex_complete` (`:264-272`).
- "removal: T74" mentions: `README.md:306,752,853`, `funbgcex.py:217`.

Corrections:
- The workers option exists only in the CLI. The adapter (`workflow/scripts/adapters/funbgcex.py`) and `config/config.yaml:103-108` have no workers key (`threads` there is Snakemake's own), so "retire across CLI, adapter and config" means the CLI only.
- `prepare_funbgcex`'s error still tells the user to run `funsuite bootstrap-funbgcex` (`funbgcex.py:255`). Point it at `funsuite setup --tools funbgcex`, which creates the env.
- `FUNSUITE_FUNBGCEX_SCRIPT` / `--funbgcex-script` are a separate knob and stay.
- Order: before T86. T86 changes how `run_funbgcex` finds the `funsuite-funbgcex` interpreter, and this card removes code T86 would otherwise have to carry.

## Task card

**T74 · FunBGCeX: drop the unused source clone; surface worker crashes** — S · spec C3.7 · depends T47
Files: `src/funsuite_bgc_np/funbgcex.py` (`bootstrap_funbgcex`, `funbgcex_assets_dir`, `run_funbgcex`), `src/funsuite_bgc_np/cli.py` (`bootstrap-funbgcex` subcommand, `--funbgcex-workers`, `funbgcex --workers`), `src/funsuite_bgc_np/setup_tools.py` (funbgcex bootstrap dispatch), `workflow/scripts/adapters/funbgcex.py`, `config/config.yaml` + `config/README.md` (funbgcex keys), `README.md`, `tests/test_funbgcex.py`.
Do:
1. Stop cloning: `bootstrap_funbgcex` reports that FunBGCeX has no downloadable assets (its databases ship in the pinned wheel), like `bootstrap_raichu`; drop `funbgcex_assets_dir` / `FUNSUITE_FUNBGCEX_DIR` and the clone options of `funsuite bootstrap-funbgcex` (keep the subcommand as a no-op report, or remove it; document the choice). Leave existing clones on disk alone (git-ignored); say in README that `third_party/funbgcex/` can be deleted.
2. Worker crashes: verify the `ProcessPoolExecutor.map` behaviour against upstream 1.0.1 `funbgcex/BGCeXtractor.py` (PyPI wheel), then either always pass `-w 1` (and retire or document the workers option across CLI, adapter and config) or fail the run when upstream left a per-genome `results/<stem>_results/temp/` behind (removed on success; the whole `<stem>_results/` is removed when no BGC was found). Add a test for the chosen path.
3. Incomplete reruns: clear an incomplete `results/<sample>/funbgcex/` (no `allBGCs.csv`) before rerunning, so stale per-genome `BGCs.csv` files cannot be merged.
Verify: `pytest tests/test_funbgcex.py -q`; `conda run -n funsuite-funbgcex funsuite funbgcex data/genomes/NC_007194.1 --output-dir results` (T47 run on this host: 7 BGCs in ~48 s).
Commit: `refactor(funbgcex): drop the unused source clone and surface worker crashes`

## Reporting

End with: the `Verify` output (honest, including failures), the docs you updated, the Conventional Commits message, and the status update in `docs/remediation/README.md`.
