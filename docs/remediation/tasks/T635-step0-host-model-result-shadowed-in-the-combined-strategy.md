# T635 · Step 0: the family-site loop reuses the name `host`, so the combined strategy crashes or silently drops the host-annotation defects

**Status:** todo (bug; blocker for the curated-Starship run; proposed by Claude Science 2026-11-01 against `main` `2bfe90fe` (2026-11-01 04:26 CET))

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

(Written by the implementer: what was built, the tests, the live check on a copy, what was not done.)
