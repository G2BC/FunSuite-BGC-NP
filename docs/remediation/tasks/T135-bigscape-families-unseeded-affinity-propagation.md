# T135 · BiG-SCAPE's families come from an unseeded Affinity Propagation: decide whether to seed it, and pin the numeric stack (found in T111)

Phase 4 · effort S · depends on: T111 (`bigscape.py`; T133 also edits that file, take whichever runs second on top of the other) · needs a decision (below) · spec: —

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

## Decision needed (user)

- **A. Leave it (documented today).** Families of a non-trivial network can differ between two runs on the same files; the docs say so and tell readers to compare partitions, not `FAM_` numbers. Nothing new to maintain; a report's `gcf_id` grouping at a high cutoff is one of several equally valid outcomes.
- **B. Seed numpy in the BiG-SCAPE process (recommended).** Run BiG-SCAPE as the `python -c` above instead of `python -m big_scape` (same modules, same arguments, upstream's `__main__` untouched, no algorithm changed), record the seed in the manifest `environment` and the cache key, and say in the docs that the seed picks one reproducible tie-breaking outcome, not a better one. Reason: `AGENTS.md` asks for a fixed seed on every stochastic step and this is the only one left in Step 1's clustering; reports become comparable between runs. Cost: a launcher that must keep working when BiG-SCAPE changes its entry point (`__main__.py`, click's `sys.argv` handling), which the wrapper tests below pin, and T111's rule against wrapping BiG-SCAPE is lifted for this one call.
- Asking upstream to pass `random_state` (an issue or pull request at `medema-group/BiG-SCAPE`) is compatible with both and is the maintainer's to send; FunSuite never patches the installed package.

## Task card

**T135 · Seed (B) or record (A) the families; pin the numeric stack** — S · needs the decision above

Files: `src/funsuite_bgc_np/bigscape.py` (launcher and manifest, B only), `workflow/envs/bigscape.yaml`, `tests/test_bigscape.py`, `docs/step_01_bgc_mining.md`, `config/README.md`, `CLAUDE.md` (its BiG-SCAPE reproducibility line).

Do:
1. If B: build the command with the `-c` launcher (the seed a module constant next to `BIGSCAPE_HASH_SEED`), put the seed in the cache key and in the manifest's `environment`, and pin it with a command-line test; measure five real runs at two core counts (a scratch harness comparing families as partitions of GenBank names) and put the numbers in the docs; if A: only refresh the docs.
2. Pin `scikit-learn`, `scipy`, `numpy` and `pyhmmer` in `workflow/envs/bigscape.yaml` to the versions BiG-SCAPE 2.0.3 was measured with (or state why not), test the spec in `TestPreflight::test_env_spec_pins_python_311_bigscape_203_and_sqlalchemy_202`, and tell the user that `funsuite setup --tools bigscape` rebuilds the named env (the spec fingerprint changes). Do not rebuild it from the card.

Verify: the five-run comparison above; `python -m pytest tests/test_bigscape.py -q`, `python -m pytest -m "not integration" -q`, `ruff check src workflow tests`, `snakefmt --check workflow Snakefile`.

Commit: `feat(bigscape): seed the families and pin the numeric stack` (B) or `docs(bigscape): pin the numeric stack; state that families are unseeded` (A)
