# T139 · Provenance commits such as `smips_commit` are null in the osx-64 (Rosetta) rule envs when `git` resolves to the Xcode shim, and nothing says why (found in the end-to-end runs)

Phase 4 · effort S · depends on: — (`cassis.py`; run before T144 and T131, which edit the same file) · spec: —

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, and the files listed under **Files**. Do not read the audit report or other task files.

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, and the files the card lists. Do **not** read the audit report, its journals, or other task files.
2. Budget: one task = one branch = one commit. A card lists at most ~10 files; if the work grows beyond that, stop, split the remainder into a new card in `docs/remediation/tasks/`, and commit what is done and green.
3. Rules that apply to every card: never reimplement a wrapped tool's algorithm; a missing binary/package/weight is a loud preflight failure; any value not produced by upstream carries `method: funsuite-heuristic:<name>` (T01) or is `null`; anything marked *unverified* in the card is verified against the named upstream source before it is coded, never guessed.
4. Every task ends with: its `Verify` commands run and their output reported honestly; docs touched in the card updated; the Conventional-Commits message printed (commit only when asked); the task's status set in `docs/remediation/README.md`.

## Why this card exists (state on 2026-09-30, origin/main `878cf84`)

`CLAUDE.md` asks for the tool name and version in every output ("Reproducibility"). The run manifests of CASSIS and SMIPS record the upstream clone's commit, and it can be `null` without any explanation. Verified today:

- `cassis._git_commit` (`cassis.py:2257-2268`) runs `git -C <dir> rev-parse HEAD` and returns `None` for an `OSError`, a timeout or any non-zero exit, with no message. It feeds `cassis_commit` (`:2289`), `smips_commit` (`:2666`) and `interproscan_commit` (`:2681`) of the manifests. The other `git rev-parse` callers (`fbgm.py:223`, `maspr.py:219`, `corefinder.py:472`, `bgc_mac_map.py:557`) run in arm64 envs and are not affected.
- On Apple silicon the `smips`, `antismash`, `meme` and `starfish-toolkit` envs are osx-64, run under Rosetta 2. `/usr/bin/git` is Apple's Xcode shim; from an x86_64 process with no other `git` on the PATH it dies. Reproduced today: `env -i PATH=/usr/bin:/bin arch -x86_64 /usr/bin/git --version` prints `xcrun: error: unable to load libxcrun (... fat file, but missing compatible architecture (have 'arm64,arm64e', need 'x86_64'))`; without `arch` it prints `git version 2.54.0 (Apple Git-157)`.
- A real manifest: `~/funsuite-demo/results-full/NC_007199.1/smips/NC_007199.1_smips_runs.json` has `tool_version.smips_commit: null` and `interproscan_commit: null` (the smips rule env, osx-64), while `cassis/NC_007199.1_cassis_runs.json` has `cassis_commit: aacb8540849a90a3fb7040a7bbb6677395337319` (the cassis env, arm64). That run had a sanitised PATH without `/opt/homebrew/bin`. With Homebrew's git on the PATH (`which -a git`: `/opt/homebrew/bin/git`, `/usr/bin/git`) it works, so the impact is limited to runs launched with a minimal PATH (cron, launchd, `env -i`, some IDEs). Provenance only: no result changes.

## Options

The reason is recorded in every case (item 1 of the card). To obtain the commit itself:

- **A (recommended). Read the checkout's own `HEAD`, no subprocess.** `funsuite setup` pins every clone with `git checkout --detach <sha>` (`cassis.py:1248`), so `.git/HEAD` holds the SHA; for a branch head, resolve `ref: refs/heads/<name>` through the loose ref file or `packed-refs`. It is a read of upstream's own metadata, not a reimplementation of a wrapped tool, and it works in any env, on any PATH.
- B. Try further `git` locations (`shutil.which` results in order, then `/opt/homebrew/bin/git`, `/usr/local/bin/git`), skipping candidates that fail. No parsing, but it hard-codes host paths and still fails on a host with only the shim.
- C. Add `git` to `workflow/envs/smips.yaml`. Rejected: any edit of a rule env spec changes Snakemake's env hash and forces every host to rebuild it (the reason T128 leaves two comments alone).

## Task card

**T139 · Record the clone commit without depending on the Xcode shim, and say why when it cannot be read** — S · spec —

Files: `src/funsuite_bgc_np/cassis.py`, `tests/test_cassis.py`, `docs/step_01_bgc_mining.md` (the CASSIS/SMIPS manifest fields).

Do:
1. Whatever else is done: when a commit cannot be read, the manifest keeps `null` **and** records the reason next to it (`smips_commit_error`: the shim's message, "not a git checkout", "git not found"), so a null is never unexplained.
2. Option A (or B if the implementer finds A unsafe): implement it in `_git_commit`, keep the `git` route as the first choice when it works.
3. Tests (`tests/test_cassis.py`): a detached `HEAD`; a branch head through a loose ref; through `packed-refs`; a directory that is not a checkout (null plus a reason); a `git` that fails (patch `subprocess.run`) still yields the commit through the file read.

Verify:

```bash
conda activate funsuite-bgc-np
python -m pytest tests/test_cassis.py -q -m "not integration"
python -m pytest -m "not integration" -q
ruff check src workflow tests
# the Rosetta case from the repository root (the branch's code through PYTHONPATH), with a PATH that has no working git
# (the named funsuite-smips env is osx-64; Apple silicon only)
env -i PATH=/usr/bin:/bin HOME="$HOME" PYTHONPATH="$PWD/src" "$HOME/miniforge3/envs/funsuite-smips/bin/python" -c \
  "from pathlib import Path; from funsuite_bgc_np.cassis import _git_commit; print(_git_commit(Path('third_party/smips')))"
# expected: the 40-character pinned commit (null before the fix)
```

Done when: `smips_commit` and `interproscan_commit` carry the checkout's commit in the Rosetta rule envs with a bare PATH, and any remaining null has its reason recorded beside it.

Commit: `fix(cassis): read the upstream clone's commit without the Xcode git shim and record why a commit is null`

## Reporting

End with: the `Verify` output (honest, including failures), the docs you updated, the Conventional Commits message, and the status update in `docs/remediation/README.md`.
