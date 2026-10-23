# T449 · Python 3.10 compatibility, a hermetic unit tier and an Af293 scientific regression test

**Status:** part (a) done (t449a-python-310-joinpath-and-hermetic-unit-tier, this commit; Python 3.10 call sites, `~` redirected in the unit tier, a Python 3.10 CI job); part (b), the Af293 regression test, waits for T459

**Feature:** Reproducibility

Python + CI · effort S for part (a) · audit issues C16 and C17 · plan section 1 row 3

## Why this card exists

`pyproject.toml` declares `requires-python = ">=3.10"`, but `environment.yml` pins `python>=3.11` and CI builds only that environment, so the declared minimum was never run. Audit C16 found a multi-argument `Traversable.joinpath(a, b, ...)`, which exists only from Python 3.11. Audit C17 found a unit tier that is not hermetic: `~/.funsuite` (the REST caches of ClassyFire and Deep-PK, the per-user asset roots) and `~/.cache/torch` are read from the developer's home.

## Part (a): done

- **Call sites.** `bgc_annotate/reconcile.py` (`joinpath("resources", *parts)`) and `bgc_annotate/p450.py` (`joinpath("p450", FILE)`) chain one name per call. On a regular filesystem install 3.10 hands back a `pathlib.Path`, which accepts several arguments, so the bug shows only for a non-`pathlib` Traversable; the chained form is correct for both.
- **A second 3.11-only name, found by running the package on 3.10.** `from datetime import UTC` (starfish, cassis, reporting, interproscan, job_manager, bgc_annotate/runner, and two test helpers) raised `ImportError` at import on 3.10, so the CLI could not start there. `timezone.utc` is the same object. Run from `origin/main` under `uvx --python 3.10` the import of `funsuite_bgc_np.reporting` fails; after the change every module of the package imports (only `funbgcex_launcher` does not, because the FunBGCeX package lives in its own env).
- **Scan.** `tests/test_python_310_compat.py` reads every `.py` of `src/` and `workflow/` with `ast` and fails a `joinpath` with several (or a starred) argument, `datetime.UTC` and `tomllib`; it also holds the positive and negative forms of the scan. `.smk` files are not Python syntax and are not read (none calls `joinpath`).
- **Hermetic home.** The autouse fixture `_hermetic_home` in `tests/conftest.py` points `HOME` / `USERPROFILE` at a fresh directory of the test (`Path.home()`, `expanduser()` and `tool_assets.home_assets_dir` follow it; the function itself is not patched, because the BiG-SCAPE and starfish tests replace `Path.home` themselves); integration tests keep the host's home. `test_host_environment.py` pins it. A full unit run leaves `~/.funsuite` byte for byte as it was (names, mtimes and sizes of its 132 entries compared before and after).
- **CI.** The new job `python310` of `.github/workflows/ci.yml` rewrites `environment.yml` for that job only (`python>=3.11` to `python=3.10`; `snakemake-minimal` and the `dev` extra, whose conda-forge Snakemake and snakefmt 2.0.3 need Python >= 3.11, are left out; `pytest`, `requests` and `tomli` are added) and runs the unit tier without `tests/test_workflow_patterns.py` and the real dry runs of `tests/test_config_step_keys.py` (`TestARealDryRun`), which need Snakemake and run in the existing job. Checked locally: a `conda env create --dry-run` of the rewritten file solves (python 3.10.22, rdkit 2026.03.6, pyhmmer 0.12.3, biopython 1.81), and the same pytest command on a Python 3.10.20 virtual environment gives 5439 passed. The job itself has not run on GitHub yet.

## Part (b): waits for T459

The Af293 ground-truth regression run (a fixed set of the 21 characterised clusters, expected class and compound family per cluster) needs the reference set that T459 defines. Nothing of it is started here.

## Run it

```bash
python -m pytest tests/test_python_310_compat.py tests/test_host_environment.py -q
python -m pytest -m "not integration" -q
PYTHONPATH=src uvx --python 3.10 --with biopython==1.81 --with pydantic --with pyyaml --with numpy --with pandas --with tqdm --with natsort --with pyhmmer --with huggingface-hub --with matplotlib python -c "import funsuite_bgc_np.reporting, funsuite_bgc_np.bgc_annotate.reconcile"
```
