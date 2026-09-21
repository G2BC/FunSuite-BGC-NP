@AGENTS.md

# Claude Code notes

`AGENTS.md` (imported above) is the single source of truth for project rules. Its rules override
any skill: where a skill (e.g. `ponytail`, `ui-ux-master`) conflicts with `AGENTS.md`, follow `AGENTS.md`.

## Layout

- Backend (Python package, CLI, API server): `src/funsuite_bgc_np/` (`cli.py`, `setup_tools.py`, `server/`, `consolidation/`)
- Pipeline: `workflow/` (`Snakefile`, `rules/`, `envs/`, `scripts/adapters/`, `scripts/strategies/`, `scripts/factory.py`), `config/`, root `Snakefile`
- Frontend (React + Vite + Tailwind): `web/`
- Tests: `tests/` (pytest), `.tests/integration/` (Snakemake), `web/src/tests/` (node:test)

## Verification commands

Python tooling (pytest, ruff, snakemake, snakefmt) lives in the `funsuite-bgc-np` conda env, not in `base`. Either `conda activate funsuite-bgc-np` first or prefix commands with `conda run -n funsuite-bgc-np`.

```bash
python -m pytest tests -q
ruff check src workflow tests
snakefmt --check workflow rules Snakefile
snakemake -n --configfile .tests/integration/config/config.yaml
npm --prefix web test
npm --prefix web run build
```

## Skills and scoped rules

- Project skills: `.claude/skills/frontend-mock-data-policy`, `.claude/skills/snakemake-workflow-best-practices`
- Path-scoped checklists: `.claude/rules/frontend.md` (`web/**`), `.claude/rules/backend.md` (Python/Snakemake), `.claude/rules/delivery.md` (always)
