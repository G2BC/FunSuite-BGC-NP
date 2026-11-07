# T527 · The "not requested" reason of a default annotator names the switch that left it out (`--no-hitec`, the launcher's box)

**Status:** done (t527-t436-t730-t736-small-follow-ups, commit 1 of that branch; unit tests `tests/test_not_requested_reason.py` (18) and the contract/HIT-EC/ConTP/CUPP suites pass, `annotateStates.test.mjs` and the T527 block of `frontendGuidelines.test.mjs` pass; no live web job run: the reason is a string the web quotes, checked on a derived scenario)

**Feature:** BGC Annotate (runner reason) and web (words) · split off from T497 (annotation pack 2026-10-28, lane EC)

Python + web · effort S · depends on: T497 · spec `docs/bgc_annotate.md` §26.6 · data dictionary §8.O

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md` (the T432 paragraph), the spec section it names and the files under
**Files**. Board protocol as for every card: one task = one branch = one commit in its own worktree; never touch the main checkout; a reason shown to the
user is the producer's own words (T125), never inferred in the page; set this file's `**Status:**` line.

## Why this card exists

T497 gave a web job's launcher a box that turns the default-on `ec_predictor_hitec` annotator off, and checked what the job's BGC Annotate page then says
(a real `funsuite bgc-annotate --annotators antismash_harvest,context_ingest` report on an Af293 tree, served and rendered in headless Chrome): the
annotator is listed under **Not requested** with the reason the runner recorded, which is `runner.NOT_REQUESTED_REASON`: "not in this run's annotator list
(tools.bgc_annotate in the config, --annotators on the CLI)". That is true for every default annotator, but for HIT-EC (and later any default annotator with
its own switch) the person who unticked the launcher box, ran `--no-hitec` or set `bgc_annotate.hitec.enabled: false` is told about two other switches and
none of theirs. The runner cannot tell the switches apart today: the three paths all arrive as an annotator list.

## Task

1. Decide where the knowledge lives: the vocabulary's annotator entry (`annotation_vocab.yaml`, like `default: false` for an opt-in annotator) naming the
   switches of a default annotator that has one (`ec_predictor_hitec`: `--no-hitec`, `bgc_annotate.hitec.enabled: false`, a web job's `hitec: false` / the
   launcher's box), and `runner.not_requested_reason(name)` composing the sentence from it, as it composes the opt-in one.
2. Keep the reason a producer's sentence: no wording in the web (`utils/annotationRecord.ts` / `AnnotatorStates.tsx` print `reason` unchanged).
3. The real records of `web/src/tests/annotateStates.scenarios.json`, `stepStatus.records.json` and `tests/test_annotation_contract.py` quote the current
   sentence for the annotators that have no switch of their own; only a default annotator with a switch changes, so those records should not need to be
   regenerated (verify; if one is, regenerate it from a real run, never edit it by hand).
4. Data dictionary §8.O, spec §26.6 and the T432 paragraph of `CLAUDE.md` follow.

## Files

`src/funsuite_bgc_np/bgc_annotate/runner.py` (`not_requested_reason`) · `src/funsuite_bgc_np/annotation_vocab.yaml` (only if the switches are data) ·
`tests/test_annotation_contract.py` · `web/src/tests/annotateStates.test.mjs` · `docs/data_dictionary.md` · `docs/bgc_annotate.md` §26.6

## Verify

```bash
python -m pytest tests/test_annotation_contract.py tests/test_hitec.py -q
npm --prefix web test
```

## Acceptance

- A report from `funsuite bgc-annotate --no-hitec` and from a web job sent `hitec: false` records `ec_predictor_hitec` `not_requested` with a reason that names
  `--no-hitec`, `bgc_annotate.hitec.enabled: false` and the launcher's box; every other not-requested reason is byte for byte what it was.

Commit: `fix(bgc-annotate): the not-requested reason of a default annotator names its own switch (T527)`

## Outcome

Done together with T436 item 2 (the same function). The knowledge lives in Python, not in the vocabulary: `Annotator.switch` (`AnnotatorSwitch(cli, config, web)`, `bgc_annotate/annotator.py`) on
`EcPredictorHitec` and `Contp`, so `annotation_vocab.yaml` and its version (part of `reconciliation_version`) did not move. `runner.not_requested_reason(name, bgc_mining_tools=None)` keeps the generic
sentence byte for byte for every annotator without a switch and for the opt-in `cupp`, and continues it for the two with one: `, or switched off with funsuite bgc-annotate --no-hitec,
bgc_annotate.hitec.enabled: false in the config, or a web job's hitec: false (the launcher's "Predict EC numbers with HIT-EC" box)` (the ConTP twin for `contp`). The three paths arrive at the runner as one
annotator list, so the sentence names all three (the acceptance asks for exactly that); a test keeps each word equal to the real CLI flag, config section, `job_parameters` argument and launcher label.
`--no-deeptmhmm2` needed nothing (its `DEEPTMHMM2_LEFT_OUT_REASON` already names the three switches, T655), an `--annotators` list is the generic sentence's own wording, and a host-gated annotator's `host_gate_reason`
(T677) is written by the annotator itself and is unchanged. The records `annotateStates.scenarios.json`, `stepStatus.records.json` and the others quote the generic sentence for annotators that have no switch (and
for `ec_predictor_hitec` / `contp` in `resistance.records.json`, real reports written before this card): they are recorded data, not regenerated. The web prints the recorded reason unchanged; its test
(`annotateStates.test.mjs`) reads `annotateStates.switchReasons.json`, which `tests/test_not_requested_reason.py` keeps equal to what the code writes.

## Board review (2026-11-04)

Do together with T436 item 2 (the same function).
