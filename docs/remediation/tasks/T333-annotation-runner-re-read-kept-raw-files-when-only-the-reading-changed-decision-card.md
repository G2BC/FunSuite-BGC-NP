# T333 · Annotation runner: re-read the kept raw files when only an annotator's reading changed? (decision card)

**Status:** todo (decided 2026-10-21, decision 42: option B, a reading key beside the cache key, `interproscan_ingest` first)

**Feature:** BGC Annotate (Step 2)

BGC Annotate (Step 2) · effort M once decided · depends on: T265 (the runner), T316 (raw files kept per chunk), T325 · decisions 31, 41 · spec `docs/bgc_annotate.md` §2.1, §12.6

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, `docs/bgc_annotate.md` §2.1 and §12, and the files listed under **Files**.

## Decided (the user, 2026-10-21, decision 42)

- Option B, limited to `interproscan_ingest` first (the card's recommendation): `AnnotatorDescription` splits `parameters` into
  the tool run's and the reading's (`reading_parameters`); the runner keys chunks and raw files by the tool key, records the
  reading key in each chunk, and calls a new optional `Annotator.reread(proteins, raw_dir, context)` for a chunk whose reading
  key differs; an annotator without it runs again as today. Spec §2.1 and the manifest change, with the tests option B names.
- T332 (decided A the same day) is such a change of reading: run first, this card spares it a full InterProScan run per tree.

## Why this card exists

The runner's cache key (`runner.cache_key_of`: the annotator, its tool, the tool's version, the databases and
`AnnotatorDescription.parameters`) is **one key for the tool run and for the reading of its output**. A change that alters
only how the annotator reads the same tool output (its module version, a FunSuite rule, a pinned table) must change the
key, or rows made by the old reading would be served from the cache; but changing the key also discards the chunks and
their raw files (`_cached_chunks`, `_prune_raw`) and runs the tool again on every protein.

T325 hit it: its pathway rule (MetaCyc and fungal Reactome events only) changes what `interproscan_ingest` makes of the
very same InterProScan run, so it bumps `INGEST_VERSION` to 3 and puts the rule in the parameters. Every tree annotated
before T325 therefore runs InterProScan again on every BGC protein: 82 min on Af293 chromosome 6's 177 proteins (T316,
spec §12.8), hours on a genome with more BGCs, with Docker and the deep-learning members (TMbed peaked at 7.75 GB).
T325 measured its change by replaying T316's chunk instead (spec §12.8). Cards that will change a reading again (T326
PANTHER subfamilies, T329 TMbed or DeepTMHMM2, T332 the E-value scaling, any qualifier fix) pay the same.

`interproscan_ingest` keeps every chunk's raw files (`bgc_annotate/raw/interproscan_ingest/<chunk>/`, from which the run of
the scope is assembled), and its rows are made from them alone (`ingest_run` on the chunk's JSON, `read_smips` on its
`smips/`), so a new reading needs no new tool run.

## Options

- **A. Keep one key (today).** Simple and safe; a change of reading reruns the tool. Document the cost per card.
- **B. A reading key beside the cache key.** `AnnotatorDescription` splits `parameters` into the tool run's and the
  reading's (`reading_parameters`); the runner keys chunks and raw files by the tool key, records the reading key in each
  chunk, and for a chunk whose reading key differs calls a new optional `Annotator.reread(proteins, raw_dir, context)`
  (implemented where the raw files suffice: `interproscan_ingest`; an annotator without it runs again as today). Spec §2.1
  and the manifest change; tests: a reading change re-reads without the tool, a tool change still reruns, a chunk whose raw
  files are gone runs again, rows of the old reading are never served.
- **C. A command that rebuilds the rows from the raw files** (`funsuite bgc-annotate --reread <annotator>`), leaving the
  cache rule as it is; the user decides when.

Recommendation: **B**, limited to `interproscan_ingest` first (the costly run with complete raw files), because every
later change to its reading otherwise costs a full InterProScan run per tree.

## Files

`src/funsuite_bgc_np/bgc_annotate/runner.py`, `src/funsuite_bgc_np/bgc_annotate/annotator.py`,
`src/funsuite_bgc_np/bgc_annotate/interproscan_ingest.py`, `tests/test_annotation_runner.py`,
`tests/test_annotation_interproscan.py`, `docs/bgc_annotate.md` (§2.1, §12.6), `docs/data_dictionary.md` (§8, the cache
manifest).

## Outcome

(empty until the card is run)
