# T94 · `bigscape.yaml`: pin SQLAlchemy to BiG-SCAPE 2.0.3's declared 2.0.2 (2.1.0 breaks `init_run`)

Phase 3 · effort S · depends on: T48 · spec: — (found in T86, evidence gathered in T66)

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, and the files listed under **Files**. Do not read the audit report or other task files.

## Why this card exists

`workflow/envs/bigscape.yaml` pins `bigscape=2.0.3` but leaves SQLAlchemy to the solver. The bioconda package (`bigscape-2.0.3-pyhdfd78af_0`) declares only `sqlalchemy >=2.0.2`, so a fresh `funsuite-bigscape` env resolves SQLAlchemy 2.1.0. With it, upstream BiG-SCAPE 2.0.3 fails at the start of every run:

```
big_scape/cli/cluster_cli.py:172 cluster -> big_scape/run_bigscape.py:128 run_bigscape
-> big_scape/data/sqlite.py:446 DB.init_run -> big_scape/data/sqlite.py:303 DB.execute
sqlalchemy.exc.ObjectNotExecutableError: Not an executable object: <sqlalchemy.sql.compiler.StrSQLCompiler object at 0x...>
```

`DB.init_run` passes `insert(...).compile()` (a compiled statement) to `Connection.execute`, which SQLAlchemy 2.1 no longer accepts. So on a freshly built env every `funsuite bigscape`, every consolidation that runs BiG-SCAPE (`funsuite consolidate`/`mine`, the `bgc_consolidation` rule, web jobs) and the `bigscape_clustering` rule fail. On this host the named env has had SQLAlchemy 2.1.0 since at least 2026-09-28 (found in T86). Web jobs there had to pass `skip_bigscape: true`.

## Upstream evidence (fetched 2026-09-28)

- BiG-SCAPE tag `v2.0.3` (commit `e137287b71bd07b5082a98da32442cd7cfbfc975`), `environment.yml`: `python=3.11`, `biopython=1.81`, `numpy=1.26.0`, `pandas=2.1.1`, `pyhmmer=0.12.0`, **`sqlalchemy=2.0.2`**, … (https://raw.githubusercontent.com/medema-group/BiG-SCAPE/v2.0.3/environment.yml).
- Same tag, `pyproject.toml`: no `dependencies`; its hatch environments (`bigscape`, `dev`, `hatch-test`) are all built from that `environment.yml`, so it is upstream's only declared runtime spec.
- The bioconda recipe relaxed the pin to `sqlalchemy >=2.0.2` (installed `conda-meta/bigscape-2.0.3-pyhdfd78af_0.json`, `depends`).

## Verified on this host (T66, 2026-09-28)

A throwaway env built from `workflow/envs/bigscape.yaml`'s conda dependencies plus `sqlalchemy=2.0.2`, without the editable funsuite install, resolved Python 3.11.16, SQLAlchemy 2.0.2, Biopython 1.81, numpy 2.4.6 and pandas 2.3.3. The build command was `mamba env create -p <scratch>/env-bigscape-sqla202 -f <that yaml>`. With it:

- `FUNSUITE_BIGSCAPE_ENV=<that env> funsuite bigscape <10 staged Af293 records> --cpus 8` completed in ~39 s, and every protein in BiG-SCAPE's `cds` table matched the staged `/translation`.
- `funsuite consolidate` on a real icsbgc sample of Af293 chromosome 5 completed with `metadata.bigscape.status: completed`.
- The same `funsuite bigscape` command with the named env (SQLAlchemy 2.1.0) exits 1 with the traceback above.

`sqlalchemy>=2.0.2,<2.1` (a newer 2.0.x) was **not** tried.

## Task card

**T94 · `bigscape.yaml`: pin SQLAlchemy** (S)

Files: `workflow/envs/bigscape.yaml`, `tests/test_bigscape.py` (`TestPreflight.test_env_spec_pins_python_311_and_bigscape_203`), `README.md` (the `funsuite-bigscape` row of the env table, ~line 290), `docs/step_01_bgc_mining.md` (BiG-SCAPE 2 bullet, ~line 141).

Do:
- Add `sqlalchemy=2.0.2` to `workflow/envs/bigscape.yaml`, with a header comment that cites upstream's `environment.yml` at `v2.0.3` and the `init_run` failure under 2.1. With this pin the solver picks Python 3.11, upstream's own version. Keep `python>=3.11`.
- Extend the env-spec test to assert the pin.
- Mention the pin and why in the README env row and in the step 1 doc.
- Editing the yaml changes Snakemake's env hash (the `bigscape_clustering` rule env is rebuilt on the next `--use-conda` run) and `funsuite setup`'s spec fingerprint (`funsuite setup --tools bigscape` rebuilds `funsuite-bigscape`). Say so in the delivery notes. The rebuild itself is the user's action: do not run `funsuite setup` in the card session.
- If the user prefers not to hold SQLAlchemy at 2.0.2 (a 2023 release), first verify `sqlalchemy>=2.0.2,<2.1` the same way in a throwaway env. Pin only what was run.

Verify: `python -m pytest tests/test_bigscape.py -q`; `snakemake -n --configfile .tests/integration/config/config.yaml`. Then, in a throwaway env built from the edited yaml, or after the user reruns `funsuite setup --tools bigscape`: `FUNSUITE_BIGSCAPE_ENV=<env> funsuite bigscape <dir of staged .gbk> --output-dir <scratch>/bigscape --cpus 8` completes, and `<env>/bin/python -c "import sqlalchemy; print(sqlalchemy.__version__)"` prints `2.0.2`.

Done when: a `funsuite-bigscape` env built from the spec runs `python -m big_scape cluster` past `init_run`, and the spec says why SQLAlchemy is pinned.

Commit: `fix(envs): pin SQLAlchemy 2.0.2 for BiG-SCAPE 2.0.3`

## Reporting

End with: the `Verify` output (honest, including failures), the docs you updated, the Conventional Commits message, and the status update in `docs/remediation/README.md`.
