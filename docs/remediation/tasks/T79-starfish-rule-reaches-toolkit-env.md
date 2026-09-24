# T79 · starfish binaries reachable from the `starfish_mining` rule

Phase 3 · effort M · depends on: T30,T06 · spec: C1.1, amended 2026-09-24 (single-genome scope, board decision 7); split from T30

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, and the files listed under **Files**. Do not read the audit report or other task files.

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, and the files the card lists. Do **not** read the audit report, its journals, or other task files. If the card says "spec: C1.3", the task file already embeds that paragraph.
2. Budget: one task = one branch = one commit. A card lists at most ~10 files; if the work grows beyond that, stop, split the remainder into a new card in `docs/remediation/tasks/`, and commit what is done and green.
3. Rules that apply to every card: never reimplement a wrapped tool's algorithm; a missing binary/package/weight is a loud preflight failure; any value not produced by upstream carries `method: funsuite-heuristic:<name>` (T01) or is `null`; anything marked *unverified* in the card is verified against the named upstream source (fetch it) before it is coded, never guessed; a wrapper that cannot run on this host is marked unverified in its docstring and README.
4. Every task ends with: its `Verify` commands run and their output reported honestly; docs touched in the card updated; the Conventional-Commits message printed (commit only when asked); the task's checkbox ticked in `docs/remediation/README.md`.
5. Statuses in `docs/remediation/README.md`: `todo` / `in-progress (branch)` / `done (commit)` / `blocked (why)`.

## Standing rules

never reimplement a wrapped tool's core algorithm; a missing binary/package/weight is a loud preflight failure, never a silent fallback; any value not produced by the upstream tool says so in its `method`/provenance field; a wrapper that cannot be exercised on this host is marked **unverified pending an environment where the real tool is present**. Efforts: S < 1 day, M 1–3 days, L 3–7 days, XL > 1 week.

## Problem (found in T30)

T30 wraps the single-genome starfish chain (`annotate → consolidate → sketch` + the captain-family `hmmsearch`) in `src/funsuite_bgc_np/starfish.py`. The CLI (`funsuite starfish`, `funsuite mine`) and the web runner work when the starfish env's `bin/` is on `PATH`. The Snakemake rule `starfish_mining` cannot:

- `workflow/scripts/adapters/base.py::_execute_command` runs `funsuite starfish` with `build_subprocess_env`, which sets `PATH` to `<rule env>/bin` plus the system directories.
- The rule env `workflow/envs/starfish.yaml` holds only the funsuite package, on purpose. `egluckthaler::starfish` 1.1.0 is linux-64 and python 3.8, and the funsuite package needs >= 3.10. T30 also removed hmmer/bedtools/perl from that env, so they cannot shadow the package's pinned `hmmer=3.3.2` / `bedtools=2.30.0` and its perl modules.
- So `starfish`, `metaeuk`, `hmmsearch` and `bedtools` are never on the rule's `PATH`. That holds natively (`--use-conda`) and in the container (`workflow/containers/starfish.def` puts `/opt/conda/envs/starfish/bin` on `PATH`, which the rebuild drops). The rule stops at the `run_starfish` pre-flight. The failure is loud, not silent.

The precedent is a helper env reached through a variable: MEME for `cassis.pl` (`FUNSUITE_MEME_DIR`, `workflow/envs/meme.yaml`) and the MASPR server runtime (`FUNSUITE_MASPR_ENV`, `HELPER_ENV_TOOLS` in `setup_tools.py`). This card applies that pattern to starfish. It adds one lookup variable, which CLAUDE.md forbids without approval. Confirm the name with the user before coding.

## Task card

**T79 · starfish binaries reachable from the `starfish_mining` rule**: M · depends T30,T06

Files: `workflow/envs/starfish_toolkit.yaml` (new), `src/funsuite_bgc_np/starfish.py`, `src/funsuite_bgc_np/setup_tools.py`, `workflow/containers/starfish.def`, `workflow/Snakefile` (onstart only if needed), `config/config.yaml`, `tests/test_starfish.py`, `README.md`, `CLAUDE.md` (overrides list), `docs/step_01_bgc_mining.md`.

Do:

1. **Helper env.** `workflow/envs/starfish_toolkit.yaml` holds exactly the published package: channels `egluckthaler`, `conda-forge`, `bioconda`; `python=3.8`, `starfish=1.1.0`; no pip section and no funsuite package (linux-64 only, like `meme.yaml`). Register it in `HELPER_ENV_TOOLS` as `("workflow/envs/starfish_toolkit.yaml", "funsuite-starfish-toolkit", "FUNSUITE_STARFISH_ENV")`. The variable name is proposed, not approved. `FUNSUITE_STARFISH_DIR` already names the assets directory and must keep that meaning.
2. **Wrapper.** When `FUNSUITE_STARFISH_ENV` is set (a prefix or its `bin/`), the pre-flight looks for the four binaries there first. Every chain subprocess then gets that `bin/` prepended to `PATH`, because `annotate` calls `metaeuk`, `hmmsearch` and `bedtools` by name and `bin/starfish` calls `perl`. The manifest records which `bin/` was used. If the variable names a directory without the binaries, the run fails loudly and names the variable.
3. **Container.** `starfish.def` exports `FUNSUITE_STARFISH_ENV=/opt/conda/envs/starfish` in `%environment`, so `--use-conda --use-apptainer` works without host configuration. This is unverified until the image is built.
4. **Pre-flight parity.** The Snakemake `onstart` gate and `funsuite setup --check-only` honour the variable the same way. Without it they keep today's `PATH` check.
5. **Docs.** README § Starfish and § Containers: remove "stops at pre-flight until T79" and document the variable and the env. Also update the `config/config.yaml` comments, the CLAUDE.md list of overrides and `docs/step_01_bgc_mining.md`.

Tests (unit tier, `subprocess.run` mocked):

- With `FUNSUITE_STARFISH_ENV=<tmp>/env` holding stub binaries and nothing on `PATH`, the pre-flight passes. Every chain call gets `env["PATH"]` starting with `<tmp>/env/bin`.
- A variable naming an empty directory fails and names the variable. An unset variable keeps the T30 behaviour.
- `check_tool_health("starfish")` reports ready from the variable alone.

Verify:

```bash
python -m pytest tests/test_starfish.py -q
python -m pytest -m "not integration" -q
ruff check src workflow tests            # compare against the HEAD baseline
snakemake -n --configfile .tests/integration/config/config.yaml
# Live, Linux x86-64 only (record as UNVERIFIED until done):
conda env create -f workflow/envs/starfish_toolkit.yaml
FUNSUITE_STARFISH_ENV="$(conda info --base)/envs/funsuite-starfish-toolkit" \
  snakemake results/GCF_000002655.1/starfish --use-conda --cores 8 --configfile config/config.yaml
```

Done when: the `starfish_mining` rule runs the T30 chain natively and in the container without the user editing `PATH`, and a missing or wrong toolkit env is still a loud pre-flight failure.

Commit: `fix(starfish): let the starfish_mining rule reach the starfish toolkit env`
