# T652 · Step 0: `_host_of_site` reads the first host in a site's listing, not the host model the site outweighed; `gated` changes type inside `run_combined_strategy`

**Status:** done (t495-t652-t667-small-follow-ups, this commit's branch; 9 unit tests in `tests/test_combined_strategy_host_conflict.py` on hand-built contenders and the real `run_family_choice`, three of them fail on the old `_host_of_site` body and pass; no genome or tool run; the scene's end-to-end with two host models was not built because two intact host models of different structures at one synthetic locus are not constructible there)

**Feature:** Step 0 · Gene Prediction (`gene_prediction/strategies.py`, T565 host-model curation, T570 family-domain choice)

Two loose ends T635 left on purpose, to keep that fix minimal.

1. `_host_of_site(site, host_by_key)` (docstring: "the one with the highest coverage among the site's host candidates") returns the FIRST candidate of `site.choice.candidates` whose `source` is `host`, in position order, and only among the candidates the choice record lists (the chosen and the kept model, then the best by coverage up to `family_choice.max_listed_candidates` = 12). With two host candidates at one site it can name the one that was not outweighed, and with a long listing it returns `None`, so the `host_model_conflict` record of T570 is not written for a site that `host_conflict` flagged. `SiteResult.host` (`family_loci.py`, set from `decided.host.contender`, the host model `pick` outweighed) already holds the right contender: look it up in `host_by_key` by `site.host.key` instead, and drop the listing walk.
2. In `run_combined_strategy` the name `gated` holds a gate outcome (the predictor loop and the EVM branch) and, in the loop over `projection.adopted`, a gated model. The runtime is safe (the model is read only inside its loop), but a type checker cannot follow it, which is how T635's `host` rebinding went unseen. Give the loop's value its own name.

## Task

Both changes in `strategies.py`; a unit test in `tests/test_combined_strategy_host_conflict.py` with two host candidates at one family site (the outweighed one is the second in position order) and one where the listing is cut by `max_listed_candidates`, asserting the `host_model_conflict` seed names the outweighed host model in both.

Verify: `python -m pytest -m "not integration" -q`; `ruff check src workflow tests`.

## Outcome

`_host_of_site` now returns `SiteResult.host` (the contender `pick` outweighed: the host model of the highest domain coverage) looked up in `host_by_key` by its key; the listing walk is gone. The conflict
record's construction moved from the family-site loop of `run_combined_strategy` into `_host_conflict_seed(site, host_by_key)` (same fields, same text) so a test can assert the seed. The adoption loop's
`gated` is now `adopted_model`: `gated` is assigned only from `apply_gate` in the function (a source scan pins it, as it pins `host` and `site_host`). Reading change only: a combined run with one host model per
site writes the same records; with two host models at a site the conflict now names the outweighed one, and a site whose listing was cut now has its record.
