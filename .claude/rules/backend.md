---
paths:
  - "src/**"
  - "workflow/**"
  - "rules/**"
  - "config/**"
  - "envs/**"
  - "tests/**"
  - ".tests/**"
  - "Snakefile"
  - "pyproject.toml"
  - "environment.yml"
---

# Backend & pipeline checklist

Rules are in `AGENTS.md` (Mandatory Rule, Snakemake Best-Practice Workflow Standards). Before finishing any backend or workflow change:

- Root `rules/` and root `envs/` are legacy copies that Snakemake does not read. Edit `workflow/rules/` and `workflow/envs/` only.
- Downloads and configuration happen only in `funsuite setup` (`src/funsuite_bgc_np/setup_tools.py`). Pipeline and initialization code only verifies, and fails upfront with a message telling the user to run `funsuite setup`.
- New or changed tool → `ToolAdapter` subclass in `workflow/scripts/adapters/`, registration in `workflow/scripts/factory.py`, env file in `workflow/envs/`, preflight check, setup step, test in `tests/` (see the `snakemake-workflow-best-practices` skill).
- Multi-stage step logic goes in a strategy class under `workflow/scripts/strategies/`, selectable from `config/config.yaml`.
- Rule scripts in `workflow/scripts/run_*.py` keep dual-mode execution (Snakemake `script:` and standalone CLI).
- `ponytail` ladder step 2 here means: check `workflow/scripts/adapters/`, `workflow/scripts/strategies/`, `workflow/scripts/factory.py` and `src/funsuite_bgc_np/` before writing new code; check `pyproject.toml` and `workflow/envs/` before adding a dependency.
- In the `funsuite-bgc-np` conda env (`conda run -n funsuite-bgc-np ...`), run `python -m pytest tests -q`, `ruff check src workflow tests`, and `snakemake -n --configfile .tests/integration/config/config.yaml`.
