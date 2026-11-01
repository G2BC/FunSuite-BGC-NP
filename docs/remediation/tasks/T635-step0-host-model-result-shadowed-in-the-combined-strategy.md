# T635 · Step 0: the family-site loop reuses the name `host`, so the combined strategy crashes or silently drops the host-annotation defects

**Status:** done (branch `t635-step0-host-rebound`, the commit that adds this line; the per-site host model is `site_host`, `_host_of_site` is typed `HostModel | None`, four unit tests fail on `docs-science-pack-2026-11-01` and pass with the fix; unit tier and ruff green; the live Step 0 on a copy of `uploads/SSB000684.1` is the user's integration check and was not run)

**Feature:** Step 0 · Gene Prediction (`gene_prediction/strategies.py`, T565 host-model curation, T570 family-domain choice)

`run_combined_strategy` binds `host` to the host-model step's result (`HostModelsResult`, line 490). The loop over starfish-family sites (T570) rebinds the same name to one site's host model (line 677: `host = _host_of_site(site, host_by_key)`, a `curation.HostModel`). Line 695 then reads `host.lifted` to record the host-annotation defects (T565 rule 7). There are two outcomes, both wrong:

- the last conflicting site returns a host model: `AttributeError: 'HostModel' object has no attribute 'lifted'`, and Step 0 fails;
- the last conflicting site returns `None`: `host is not None` is false at line 694, and the host-annotation defects are dropped without a word.

The path is taken only when host curation is `applied`, which means the element placed on its host at identity 0.99 or more. Those are the Starships with the best evidence (244 of the 368 curated Starships of Starbase 0.4.0-pre state an NCBI host assembly).

## Evidence

- `results/SSB000684.1` (run of 2026-10-31 09:02:30 UTC): host models `GCA_040142855.1 (genbank), 12 lifted, 12 intact`, placed on CM079222.1 3,787,110-3,814,916 (-) at identity 1.0000; then `✗ Step 0/5 failed — Gene Prediction: AttributeError: 'HostModel' object has no attribute 'lifted'`, traceback ending at `curation.extend(_seed_of_defect(item, kept_contenders) for item in host_defects(host.lifted))` (line 693 then, line 695 at `main` `2bfe90fe` (2026-11-01 04:26 CET)).
- The statement and the rebinding are unchanged at `main` `2bfe90fe` (2026-11-01 04:26 CET).
- `_host_of_site` (line 800) is annotated `-> Any`, so the type checker cannot see the rebinding.
- No test drives the path: `tests/test_family_choice.py` tests `host_conflict` without a host stage; `tests/test_gene_prediction_curation.py` uses a host stage but no family-site conflict.

## Task

1. Give the per-site host model its own name (for example `site_host`) in the loop of lines 675-689, so `host` stays the `HostModelsResult` for line 695.
2. Annotate `_host_of_site` as `-> HostModel | None` (and `host_by_key` accordingly), so the type checker catches any future reuse.
3. Read the whole function once for any other name that changes type inside it, and record what was checked in the Outcome.
4. Regression tests (unit tier, tiny synthetic records; the Fast & Cheap rule): a host stage whose intact host model lies at a YR family locus with domain coverage more than the tolerance below the best candidate (`site.choice.host_conflict`), in two variants: (a) the last conflicting site returns a host model; (b) it returns `None`. In both, `run_combined_strategy` returns, and the host-annotation defects of the host-model result are recorded as before.

## Files

`src/funsuite_bgc_np/gene_prediction/strategies.py`; `tests/test_gene_prediction_curation.py` (or a new `tests/test_combined_strategy_host_conflict.py`).

## Acceptance

The two regression tests fail on `main` `2bfe90fe` (2026-11-01 04:26 CET) and pass with the card. A live Step 0 on a copy of `uploads/SSB000684.1` (integration; run by the user) completes with host curation `applied` and records any host defects.

Verify: `python -m pytest -m "not integration" -q`; `ruff check src workflow tests`.

## Outcome

**What was wrong, exactly (verified against the code of `origin/docs-science-pack-2026-11-01`, `c7ec920f`).** In `run_combined_strategy` the name `host` was bound to the host-model step's `HostModelsResult` (line 490-492) and rebound inside the loop over the family sites (line 677) to a `curation.HostModel`. Three later statements read `host` as the result: the defect records (`host_defects(host.lifted)`, line 695), `_curation_metadata(..., host, ...)` (`host.candidates`, `metadata.combination.curation.host_models_intact`) and `CombinedRun(host=host)`. So when the last conflicting site returned a host model, line 695 raised `AttributeError: 'HostModel' object has no attribute 'lifted'` (reproduced by the new test on the base: `strategies.py:695`); when it returned `None`, `host is not None` was false, the defects were dropped, and, beyond what the card says, `CombinedRun.host` became `None` (the host-model record and run lost to `finish_step`) and `host_models_intact` read 0. The tests assert all three.

**Change** (`src/funsuite_bgc_np/gene_prediction/strategies.py`, 9 lines): the per-site model is `site_host` in the loop; `_host_of_site` is annotated `-> HostModel | None` with `host_by_key: Mapping[tuple[str, str], HostModel]` (also on `_family_extra`), and the local `host_by_key` is annotated `dict[tuple[str, str], HostModel]`; `HostModel` is imported from `.curation`. No behaviour changes for any run that does not rebind (no host stage, no conflicting site): the only statements that moved are the ones that used the wrong object.

**Other names that change type inside `run_combined_strategy` (checked with an AST listing of every name assigned more than once, then by reading each use).** The rest are safe at run time: `gated` (the gate outcome at lines 394 and 480, a gated model at line 618 inside the projection loop, read only there; a type checker would object, so a rename is a cheap follow-up, not done to keep this change minimal), `hints` (a list of miniprot hints in the TSEBRA branch, `HostHints` at the projection; each is read right after its own assignment), `record` (`projection.record` inside the projection branch, `CombinationRecord` at the end; `projection.record` is read through `projection` in between), `action` (always a `CurationAction`, or `None` before its guard), `site` (a `SiteResult` in both loops), `sources`, `outcome`, `curated`, `selection`, `projection`, `unsupported` (one type each), and the annotated `consensus_result`, `miniprot`, `family`, `consensus_contenders`, `tsebra_scores`. The names `a`, `item`, `index`, `tool`, `model`, `models`, `winner`, `key` that appear several times are comprehension variables (their own scope) or loop variables not read after their loop. Only `host` was rebound to a different type and read afterwards.

**Tests** (`tests/test_combined_strategy_host_conflict.py`, new, 4 tests, 0.03 s each, synthetic scene of `test_gene_prediction_curation` plus a stand-in Pfam scan and family scorer; gate, curation, family choice and report are real): (a) the host model outweighed by domain coverage at a `tyr` family locus (host 0.50, prediction 1.00, `site.choice.host_conflict`), the last conflicting site returns the host model: the run returns, `run.host` is the `HostModelsResult`, `host_models_intact` is 1, the `host_model_defect` seed is recorded, the `host_model_conflict` seed carries the host model's identifiers, and `finish_step` writes both into the report; (b) the same with `_host_of_site` patched to return `None`: the defect is still recorded and `run.host` is still the result (`_host_of_site` reads only the candidates a site's choice record lists, at most `max_listed_candidates` = 12 and always the kept and the chosen model; a `None` therefore needs a site whose host model is neither kept nor chosen and is cut from the listing, which the test does not build from 13 candidates, to stay tiny); plus the annotation of `_host_of_site` and a source scan that `host` is assigned twice and `site_host` once. Against the base file in a scratch copy of `src`: all four fail (the first with `AttributeError: 'HostModel' object has no attribute 'lifted'` at `strategies.py:695`, the second with `run.host` being `None`); with the fix all four pass.

**Not done.** The live Step 0 on a copy of `uploads/SSB000684.1` (integration, needs NCBI and the five predictors; the user's). The docstring of `_host_of_site` says "the one with the highest coverage among the site's host candidates" but it returns the first host candidate of the site's listing in position order: noticed, behaviour unchanged; it and the `gated` rebinding are the new card T652. No CLAUDE.md or docs sentence became stale.

**Gates.** `ruff check src workflow tests`: 0 findings. `python -m pytest -m "not integration" -q` (root env, `PYTHONPATH=<worktree>/src:<worktree>/workflow/scripts`): 10,940 passed, 219 deselected, 800 subtests passed, 0 failures, 481 s.
