# T753 · Local CI: run `.github/workflows/ci.yml` on this machine

**Status:** in progress (t753-local-ci-runner; the runner and its tests are written, the first full local run is being made)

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
