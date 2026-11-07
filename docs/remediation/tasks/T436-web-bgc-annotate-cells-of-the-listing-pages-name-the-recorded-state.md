# T436 · Web: the BGC Annotate cells of the listing pages name the recorded state, and a web job says why it left a default annotator out

**Status:** partly done (t527-t436-t730-t736-small-follow-ups): item 2 done (commit 1, with T527) and item 3 done (commit 2); items 1 and 4 stay open (item 1 waits for the user's confirmation of decision 73's narrowing, item 4 is a design choice about a test hook)

**Feature:** Five steps (web)

Web + a small producer record, phase 1 · effort S · depends on: T432 (`metadata.bgc_annotate`, `utils/annotationRecord.ts` `bgcAnnotateStates`, `components/annotation/AnnotatorStates.tsx`) · decision 52

## Why this card exists

T432 made the BGC Annotate step page, a cluster's BGC Annotate tab, the tab's gene table, its evidence drawer, the Genes tab's gene table, the
dashboard's BGC Annotate card and the track's colour legend name an annotator that failed or was not requested, with the reason the report records.
Four things it did not do, found while doing it:

1. **The BGC Annotate cell of the listing pages** (`components/annotation/BgcAnnotateCell.tsx`: the BGC Explorer, the dashboard's top hits, the two
   Discovery tables, and `BgcAnnotateLine` in the GCF network's drawer) still says `Not computed: no summary in the loaded dataset` for a cluster whose
   dataset records why (reconciliation failed: `annotationAbsenceNote` / `annotationShortCause` give the recorded cause) and, per row, says nothing of the
   annotators. T432 left them because T430, T431 and T433 edit the same pages (`DiscoveryPage`, `ExplorerPage`, `NetworkPage`, `BgcDataGrid`) in
   parallel. The cell is `annotationCell(bgc)`; it needs the digest (`useBgcData().report.metadata`) and a short cause.
2. **A default annotator a web job leaves out has the generic reason.** `antismash_harvest` is dropped when antiSMASH is not among the job's BGC Mining
   tools (`annotators_for_bgc_mining`), and the report then records `not in this run's annotator list (tools.bgc_annotate in the config, --annotators on the
   CLI)`, which does not say that the annotator's BGC Mining input is missing. A producer-side `reason` that says so (decided by the producer, never
   inferred in the web) would make the page say it. The same for an annotator the web job does not list for any other reason.
3. **README.md line of T429's bullet** ("BGC Mining, BGC Annotate and Chemical Structure still draw some components with nothing in them: cards T431, T432
   and T430") is stale for BGC Annotate once T432 is merged: it needs one pass when the four cards are merged.
4. **No real reconciliation failure tree exists.** `reconcile_failed` of `annotateStates.scenarios.json` is derived from a real failed-annotator tree by
   editing the report (validated by `BgcAnnotateReport`, the shape `runner._reconcile` writes). A real one needs a resource that breaks its rules
   (`load_reconcile_resources` has no override); decide whether that is worth a test hook.

## Task

1. Give `BgcAnnotateCell` / `BgcAnnotateLine` the recorded cause for a cluster with no summary (a short sentence from `annotationShortCause`), keeping the
   pinned words of `annotationCell` for a dataset that records none, and extend `annotateStates.test.mjs` and the T368 scan.
2. Decide and write the producer reason for item 2 (Python: `annotators_for_bgc_mining` / the web job's `--annotators` list; `AnnotationToolRun.reason`), then
   the web says it unchanged.
3. Fix the README sentence after T430-T433 merge.

Verify: `npm --prefix web test`, `npm --prefix web run build`, `python -m pytest -m "not integration" -q`, `ruff check src workflow tests`, and render
`#/bgc-explorer` on the `failed` and `reconcile_failed` trees of T432.

## Outcome

Partly done (branch `t527-t436-t730-t736-small-follow-ups`). Item 2 is done with T527 (commit 1): `runner.not_requested_reason` names the missing BGC Mining input of `antismash_harvest` in a web job
whose recorded `metadata.parameters.bgc_mining.mining_tools` lacks antiSMASH, and the switch of `ec_predictor_hitec` / `contp`; the web quotes the recorded reason. Item 3 is done (commit 2): the sentence of
`README.md` (T429's bullet) and the same sentence in the T429 paragraph of `CLAUDE.md` that said BGC Mining, BGC Annotate and Chemical Structure "still draw some components with nothing in them" now point at the
T430-T432 bullets. **Open:** item 1 (the BGC Annotate cell of the listing pages: decision 73 narrowed it to a failed reconciliation's recorded cause and no "Not computed" sentence otherwise, which waits for
the user's confirmation) and item 4 (no real reconciliation-failure tree: a design choice about a test hook in `load_reconcile_resources`).

## Board review (2026-11-04)

Decision 73 (T629, T630) narrows item 1: only a failure keeps a line, so the listing cells should name a failed reconciliation's recorded cause and otherwise draw no 'Not computed' sentence; confirm with the user. Item 2 is the same code as T527 (`bgc_annotate/runner.py` `not_requested_reason`): do them together. Item 3's stale README sentence (the one naming cards T430-T432) and item 4 are open.
