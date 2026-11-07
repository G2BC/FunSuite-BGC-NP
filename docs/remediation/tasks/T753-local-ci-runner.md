# T753 · Local CI: run `.github/workflows/ci.yml` on this machine

**Status:** done (t753-local-ci-runner, commits 54d09079 and 55d5ffbf; `tests/test_local_ci.py` 29 passed; the runner itself run end to end: on its own branch all three jobs green after the fix it found, and on `integrate-decision84-wave1` dfe8f24e every blocking step green: python 13,022 passed, python310 12,742 passed, web 3,276 pass / 0 fail, ruff, snakefmt and both dry runs; the advisory `ruff --isolated` reports 1,415 findings against main's 1,404)

**Feature:** Development (verification)

Tooling · effort S · depends on: none · the user, 2026-11-07: "my github actions credits ended for the whole november. no more CI test running in github. everything must be done here."

## Why

GitHub Actions has no minutes left for the project in November 2026, so no pull request gets CI's three jobs (the unit and heuristic tiers with ruff, snakefmt and the two
Snakemake dry runs, in an environment built from `environment.yml`; the unit tiers on Python 3.10; `npm ci` / `npm test` / `npm run build` under Node 24). The local gates the
agents run cover most of it, but in the long-lived root environment, which has drifted from `environment.yml`, and never on Python 3.10.

## Task

`scripts/local_ci.py` reads the workflow file of the commit it checks and runs its jobs in CI's order, each in a fresh detached worktree of that commit:
`mamba-org/setup-micromamba` builds the job's environment from the job's own `environment.yml` with `conda env create` into a prefix keyed by the file's sha256 and the
platform (cached, as CI's `cache-environment`; a reused environment's editable install is pointed at the job's worktree), `actions/setup-node` checks node's major version,
a `run` step runs with GitHub's shell options in a clean environment (no `FUNSUITE_*`, `PYTHON*`, `CONDA_*`, no login profile, `CI=true`) with the environment activated
by conda's own hook; a failed step ends its job, a `continue-on-error` step is advisory, `timeout-minutes` bounds a job (times `--timeout-factor`, 2). Any construct the
runner does not reproduce (another action or input, a condition, a matrix, `needs`, a job or step `env`, another shell) stops it with exit 2. `tests/test_local_ci.py`
plans the real workflow and pins the refusals, so a `ci.yml` edit the runner cannot reproduce fails the unit tier.

## Verify

```bash
python -m pytest -m "not integration" -q tests/test_local_ci.py
python scripts/local_ci.py --ref t753-local-ci-runner
```

## Outcome (2026-11-07)

The first run found a bug the long-lived root environment had hidden: three Nextflow stand-ins of the tests counted their calls with `wc -l`, whose BSD form pads the
count with blanks, so the T726 retry test read `log of call        1` on macOS (the root environment's GNU coreutils come first on its PATH; GitHub runs GNU). Fixed in
the three tests (`tr -d "[:space:]"`). The environments are built from `environment.yml` in about a minute when conda's package cache holds the packages
(`~/.cache/funsuite-local-ci/envs/`), and a full run of the three jobs takes about 20 minutes on this Mac. Not reproduced: GitHub's platform (the runs are darwin-arm64),
a login shell's profile, and the jobs' concurrency (they run one after the other).
