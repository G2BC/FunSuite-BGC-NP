# T135 · BiG-SCAPE's families come from an unseeded Affinity Propagation: seed numpy through a `python -c` launcher and pin the numeric stack (decision 26; found in T111)

Phase 4 · effort S · depends on: T111 (`bigscape.py`; T133 also edits that file, take whichever runs second on top of the other) · spec: — · **decided: decision 26, option B (2026-09-30); deploy together with `funsuite setup --tools bigscape`, ideally after the 2026-10-01 demo (see Deployment)**

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, and the files listed under **Files**. Do not read the audit report or other task files.

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, and the files the card lists. Do **not** read the audit report, its journals, or other task files.
2. Budget: one task = one branch = one commit. A card lists at most ~10 files; if the work grows beyond that, stop, split the remainder into a new card in `docs/remediation/tasks/`, and commit what is done and green.
3. Rules that apply to every card: never reimplement a wrapped tool's algorithm; a missing binary/package/weight is a loud preflight failure; any value not produced by upstream carries `method: funsuite-heuristic:<name>` (T01) or is `null`; anything marked *unverified* in the card is verified against the named upstream source before it is coded, never guessed.
4. Every task ends with: its `Verify` commands run and their output reported honestly; docs touched in the card updated; the Conventional-Commits message printed (commit only when asked); the task's status set in `docs/remediation/README.md`.

## Why this card exists (state on 2026-09-30, after T111)

T111 measured BiG-SCAPE 2.0.3's run-to-run variability on the real staged Af293 candidates (105 records, 2011 pairs) and on T100's 40 slices, and removed the dominant part: every run now gets `PYTHONHASHSEED=0` (`bigscape.BIGSCAPE_HASH_SEED`), which makes the distances and edges identical at 1, 4 and 10 cores (`docs/step_01_bgc_mining.md`, *Reproducibility of a run*). Two things were left, on purpose, because the card forbade wrapping BiG-SCAPE:

- **The families.** `big_scape/network/families.py:149-155` calls scikit-learn's `AffinityPropagation` with no `random_state`; in the installed scikit-learn 1.9.1 the default is `None` (`_affinity_propagation.py:475`), so its tie-breaking noise comes from numpy's unseeded global generator (`:76-78`, `:531`). With the hash seed fixed, the 41 edges at cutoff 0.7 were one and the same set in 33 runs, yet their 13 or 14 families were a different partition in each of 5 runs, at 1, 4 and 10 cores alike; at the default cutoff 0.3 (four distance-0.00 pairs) the partition never changed, only the `FAM_0000n` numbers in 1 of 5 runs. Experiment, not applied: running upstream's own `__main__` after `numpy.random.seed(0)` (`python -c "import runpy, sys, numpy; numpy.random.seed(0); sys.argv = ['big_scape'] + sys.argv[1:]; runpy.run_module('big_scape', run_name='__main__', alter_sys=True)" cluster ...`) gave identical families and `FAM_` numbers at both cutoffs in 5 of 5 runs at 10 cores and 3 of 3 at 1 core (`PYTHONHASHSEED=0` as well), in about the same wall time (18 s and 66 s against 16 s and 59 s).
- **Unpinned numeric stack.** `workflow/envs/bigscape.yaml` pins `bigscape=2.0.3` and `sqlalchemy=2.0.2` but only `numpy>=1.26`; scikit-learn, scipy and pyhmmer come from the solver (1.9.1, 1.17.1 and 0.12.3 in the named env here). The `random_state` default above is one of them, and BiG-SCAPE itself warns about pyhmmer older than 0.8.2 (`hmm/hmmer.py:478-488`, an `env_start` offset that changes the DSS). `bigscape_cache_key` records only the BiG-SCAPE version.

## Decision (user, 2026-09-30)

**Option B, the card's recommendation, recorded as decision 26** ("T134 e T135 follow recommendation"): run BiG-SCAPE as the `python -c` launcher above instead of `python -m big_scape` (same modules, same arguments, upstream's own `__main__` untouched, no algorithm changed and nothing reimplemented, so `CLAUDE.md`'s rule to wrap the real CLI holds), record the seed in the manifest `environment` and in the cache key, and say in the docs that the seed picks one reproducible tie-breaking outcome, not a better one. Measured: 8 of 8 identical runs (5 at 10 cores, 3 at 1 core) at about the same wall time. Reason: `AGENTS.md` asks for a fixed seed on every stochastic step and this is the only one left in Step 1's clustering; reports become comparable between runs. The numeric stack is pinned in the same change. Cost: a launcher that must keep working when BiG-SCAPE changes its entry point (`__main__.py`, click's `sys.argv` handling), which the command-line test pins; T111's rule against wrapping BiG-SCAPE is lifted for this one call.

Not taken: **A** (leave it, documented): the families of a non-trivial network would stay one of several equally valid outcomes that differ between two runs on the same files. Asking upstream to pass `random_state` (an issue or pull request at `medema-group/BiG-SCAPE`) is compatible and is the maintainer's to send; FunSuite never patches the installed package.

## Deployment (read before merging)

Pinning `scikit-learn`, `scipy`, `numpy` and `pyhmmer` edits `workflow/envs/bigscape.yaml`, and that has two consequences:

- The named env `funsuite-bigscape` records a spec fingerprint (`<prefix>/share/funsuite/env-spec.sha256`: sha256 of the parsed yaml plus the post-deploy without comments, `setup_envs.spec_fingerprint`), so the next `funsuite setup` finds "created from an earlier version of workflow/envs/bigscape.yaml" and **rebuilds the env**. Consolidation's BiG-SCAPE run, `funsuite bigscape` and the web runner reach BiG-SCAPE through that env (`FUNSUITE_BIGSCAPE_ENV`).
- Snakemake names a rule env by the md5 of the env file's raw bytes (the reason T128 leaves two comments alone), so `snakemake --use-conda` would look for a `bigscape_clustering` env that does not exist yet and **build it at run time**, which `AGENTS.md` forbids. `funsuite setup` pre-builds it in its phase 3 (`SetupStep("bigscape", ..., rule_envs=("bigscape.yaml",))`, `setup_tools.py:203`).

So this card is merged and deployed together with `funsuite setup --tools bigscape` (which rebuilds the named env and pre-builds the rule env) **before** the next Snakemake or web run, and it must not be merged into a checkout a demo runs from: **schedule it after the 2026-10-01 demo**. The card itself does not rebuild any env (it tells the user to).

## Task card

**T135 · Seed the families through the launcher and pin the numeric stack** — S · spec — · decision 26 applied

Files: `src/funsuite_bgc_np/bigscape.py` (launcher and manifest), `workflow/envs/bigscape.yaml`, `tests/test_bigscape.py`, `docs/step_01_bgc_mining.md`, `config/README.md`, `CLAUDE.md` (its BiG-SCAPE reproducibility line).

Do:
1. Build the command with the `-c` launcher (the seed a module constant next to `BIGSCAPE_HASH_SEED`), put the seed in `bigscape_cache_key` and in the manifest's `environment`, and pin the command line with a test. Measure five real runs at two core counts (a scratch harness comparing families as partitions of GenBank names, not by `FAM_` number) and put the numbers in the docs, with the sentence that the seed picks one reproducible tie-breaking outcome.
2. Pin `scikit-learn`, `scipy`, `numpy` and `pyhmmer` in `workflow/envs/bigscape.yaml` to the versions BiG-SCAPE 2.0.3 was measured with (read them from the named env: scikit-learn 1.9.1, scipy 1.17.1 and pyhmmer 0.12.3 on 2026-09-30) or state why not; extend `TestPreflight::test_env_spec_pins_python_311_bigscape_203_and_sqlalchemy_202`; and tell the user, in the commit message and the report, to run `funsuite setup --tools bigscape` (see Deployment). Do not rebuild the env from the card.

Verify:

```bash
conda activate funsuite-bgc-np
python -m pytest tests/test_bigscape.py -q -m "not integration"
python -m pytest -m "not integration" -q
ruff check src workflow tests
snakefmt --check workflow Snakefile
snakemake -n --configfile .tests/integration/config/config.yaml
# the five-run comparison of the families (scratch harness, real staged Af293 candidates, two core counts), numbers into docs/step_01_bgc_mining.md
```

Done when: BiG-SCAPE runs through the seeded launcher, the seed is in the cache key and the manifest, five real runs at two core counts give the same families, the numeric stack is pinned and tested, and the docs say what the seed does and that `funsuite setup --tools bigscape` must be run once after merging.

Commit: `feat(bigscape): seed the families and pin the numeric stack`

## Reporting

End with: the `Verify` output (honest, including failures), the docs you updated, the Conventional Commits message, and the status update in `docs/remediation/README.md`.

## Result (2026-09-30, branch `t135-bigscape-numpy-seed-launcher`, on top of `t148-mibig-blast-declared-directories`)

**Deployment warning (read before merging).** `workflow/envs/bigscape.yaml` changed, so:

- the next `funsuite setup` rebuilds the named env `funsuite-bigscape` (its recorded spec fingerprint no longer matches the branch's spec: "was created from an earlier version of workflow/envs/bigscape.yaml"); `funsuite setup --check-only` does **not** compare fingerprints and reports the existing env as ready (checked: exit 0, `bigscape: ready`);
- Snakemake gives the `bigscape_clustering` rule env a new hash, so a `snakemake --use-conda` run before the setup would look for an env that does not exist and build it at run time, which `AGENTS.md` forbids.

So merge this branch together with `funsuite setup --tools bigscape` (rebuilds the named env, pre-builds the rule env) run from the user's checkout, and **after the 2026-10-01 demo**. Until then the existing named env keeps working with the branch's code: it already has the pinned versions (numpy 2.4.6, scikit-learn 1.9.1, scipy 1.17.1, pyhmmer 0.12.3). No env was rebuilt from this card; the pinned spec was solved and run in a throwaway prefix (same builds as the named env) that was deleted afterwards.

What was done, per the card's *Do*:

1. `src/funsuite_bgc_np/bigscape.py`: `BIGSCAPE_NUMPY_SEED = 0` and `BIGSCAPE_LAUNCHER` (`import runpy, numpy; numpy.random.seed({seed}); runpy.run_module('big_scape', run_name='__main__', alter_sys=True)`) with `bigscape_launcher_command(python)`; `run_bigscape` builds `<python> -c <launcher> cluster ...` instead of `<python> -m big_scape cluster ...`; the seed is `numpy_seed` in `bigscape_cache_key` and `environment["numpy.random.seed"]` in the manifest. The constants' comments say what is seeded (numpy's global generator, the one scikit-learn's `AffinityPropagation` falls back to), with which value, why, and that it is FunSuite's reproducibility choice and not a better outcome.
2. `workflow/envs/bigscape.yaml`: `numpy=2.4.6`, `scikit-learn=1.9.1`, `scipy=1.17.1`, `pyhmmer=0.12.3`, with the sources cited in the file (bioconda recipe: numpy, scikit-learn and scipy unpinned, `pyhmmer >=0.12.0`; BiG-SCAPE's `environment.yml` at v2.0.3 pins older versions, numpy 1.26.0, scikit-learn 1.3.1, scipy 1.11.3, pyhmmer 0.12.0, which were not measured here).
3. Tests, docs and measurements as recorded in the board row of `docs/remediation/README.md` and in `docs/step_01_bgc_mining.md` (*Reproducibility of a run (T111, T135)*).

Follow-up not done (not the card's): the manifest and the pre-flight do not record or check the installed numeric-stack versions (the pins and the env fingerprint are what keep them fixed); the report's `metadata.bigscape` does not carry the seeds (a contract change in three places for no reader).
