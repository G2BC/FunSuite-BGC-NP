---
paths:
  - "src/**"
  - "workflow/**"
  - "config/**"
  - "tests/**"
  - ".tests/**"
  - "Snakefile"
  - "pyproject.toml"
  - "environment.yml"
---

# Backend & pipeline checklist

Rules are in `AGENTS.md` (Mandatory Rule, Snakemake Best-Practice Workflow Standards). Before finishing any backend or workflow change:

- Snakemake reads `workflow/rules/` and `workflow/envs/` only; the root `rules/` and `envs/` copies were deleted, never recreate them. The only root-level env spec is `environment.yml`.
- Downloads and configuration happen only in `funsuite setup` (`src/funsuite_bgc_np/setup_tools.py`). Pipeline and initialization code only verifies, and fails upfront with a message telling the user to run `funsuite setup`.
- Every third-party tool is installed in a dedicated env (`workflow/envs/<tool>.yaml` + a `setup_envs.TOOL_ENVS` entry), never in `environment.yml`. A wrapper that only launches a binary or interpreter reaches it through `FUNSUITE_<TOOL>_ENV` (`tool_envs.py`, strict when set); a tool imported in-process runs inside its env (`SetupStep.env`).
- Python packages are never pip-installed by code, not even in `funsuite setup`: they come from `environment.yml` or the tool's `workflow/envs/<tool>.yaml` (conda packages, with the explicit list `<tool>.<platform>.pin.txt` beside it) and `<tool>.post-deploy.sh` (the PyPI packages, each `name==version` with its sha256, `pip install --no-deps --require-hashes`, then the editable funsuite package; `scripts/pip_pins.py` writes and checks them; no spec has a `pip:` section), and `funsuite setup` creates those environments (`setup_envs.py`). A missing package is a pre-flight failure that names the env spec providing it (`SetupStep.env` / `TOOL_ENVS`).
- New or changed tool → `ToolAdapter` subclass in `workflow/scripts/adapters/`, registration in `workflow/scripts/factory.py`, env file in `workflow/envs/`, preflight check, setup step, test in `tests/` (see the `snakemake-workflow-best-practices` skill).
- Multi-stage step logic goes in a strategy class under `workflow/scripts/strategies/`, selectable from `config/config.yaml`.
- Rule scripts in `workflow/scripts/run_*.py` keep dual-mode execution (Snakemake `script:` and standalone CLI).
- Rule scripts never use `from __future__ import ...`: Snakemake writes its `script:` preamble above the source, so the import is a `SyntaxError` at job start that `snakemake -n` never shows (guarded in `tests/test_workflow_patterns.py`).
- `ponytail` ladder step 2 here means: check `workflow/scripts/adapters/`, `workflow/scripts/strategies/`, `workflow/scripts/factory.py` and `src/funsuite_bgc_np/` before writing new code; check `pyproject.toml` and `workflow/envs/` before adding a dependency.
- In the `funsuite-bgc-np` conda env (`conda run -n funsuite-bgc-np ...`), run `python -m pytest tests -q`, `ruff check src workflow tests`, and `snakemake -n --configfile .tests/integration/config/config.yaml`.
