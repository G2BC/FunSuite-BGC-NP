# T345 · Annotation: localization runs DeepLoc 2.1 again on every protein when the scope changes

**Status:** todo

**Feature:** BGC Annotate (Step 2)

BGC Annotate (Step 2) · effort S-M · depends on: T275 (localization), T316 · helps: every re-run of a sample whose BGCs gained
or lost a gene (a new BGC Mining run, a consolidation with other tools)

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, `docs/bgc_annotate.md` §2.1 (the cache), §12.6
and §14 (the localization annotator).

## Why this card exists

The runner caches an annotator's rows per protein (sequence key) under one cache key, so a scope that gains proteins runs the
tool on the new ones alone (spec §2.1). `localization` (T275) puts the sha256 of the InterProScan run's JSON in its cache key
(`interproscan_json_sha256` in `Localization.describe`), and since T316 that JSON is the run of the scope
(`bgc_annotate/interproscan/`, assembled by `interproscan_ingest` from the chunks of the scope's proteins), so any change of the
scope (one gene more or less) changes the key and every protein is annotated again, **DeepLoc 2.1 included**, although DeepLoc
reads only the protein's sequence and its rows for the unchanged proteins are the same. `catalytic_integrity` (T277),
`transcription_factors` (T276) and `p450` (T278) key the same way, but they only read the run and align or match in seconds.

Measured by T278 on 2026-10-21 (Af293 chromosome 6, `NC_007199.1`, a copy of T274's tree with every annotator cached; 10
CPUs): a run of `interproscan_ingest`, `reference_homology`, `eggnog_mapper`, `localization`, `catalytic_integrity` and `p450`
on the scope without one gene (AFUA_6G13945) and then on the whole scope: InterProScan ran on no protein (its chunks are cached
per protein), but `localization` searched 177 of 177 proteins each time (0 chunks reused): DeepLoc 2.1 predicted 177 proteins
in 335 s, the whole step about 345 s against about 9 s with every cache served.

## Task (to propose to the user before coding)

Key DeepLoc's part of `localization` so a protein whose sequence DeepLoc already read is not run again, while the rows made from
the InterProScan run (SignalP 6, DeepTMHMM2, Phobius) follow the run: for example a per-protein digest of what the rows read
(the protein's own result in the run, as `interproscan_ingest`'s rows depend on its sequence only) in place of the whole JSON's
sha256, or DeepLoc's rows kept in a cache of their own. Measure on the same two runs: DeepLoc predicts only the gene added, and
every evidence table is byte-identical to the base's.

## Files

`src/funsuite_bgc_np/bgc_annotate/localization.py`, `tests/test_annotation_localization.py`, `docs/bgc_annotate.md` §14.

## Outcome

(empty until the card is run)
