# T333 · Annotation runner: re-read the kept raw files when only an annotator's reading changed? (decision card)

**Status:** done (t333-reading-key-remakes-rows-from-kept-raw-files, this commit; option B built: `AnnotatorDescription.reading_parameters` make a reading key kept beside the tool run's cache key, `Annotator.reread` re-makes a chunk's rows from its kept raw files, a cache written before T333 is re-read when its manifest shows the same tool run; only `interproscan_ingest` opts in; verified by 17 new or rewritten unit tests (14 mutants caught), the full unit suite and a live re-read of a copy of T280's NC_007199.1 tree cached by main before T332: no InterProScan task or smips.pl, 7.4 s, evidence table byte-identical to T332's replayed run, 90/94 files identical, the rest cache bookkeeping; unverified: a real InterProScan run, a tree of more than one chunk live)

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

Built on `t333-reading-key-remakes-rows-from-kept-raw-files` (off `origin/t332-pirsf-rows-record-their-search-size`
716d7341, T332's open PR #273, so the two can merge together).

- **Runner** (`bgc_annotate/runner.py`, `annotator.py`): `AnnotatorDescription.reading_parameters` (what decides only
  the reading) make `reading_key_of` (sha256 of the annotator and those values); `cache_key_of` keeps its formula over
  the rest, so it is the tool run's key and still keys the chunks and their raw directories. Each chunk file and the
  manifest record `reading_key` (and the manifest `reading_parameters`) only for an annotator that has one. A cached
  chunk of the cache key whose reading key differs is re-read (`Annotator.reread(proteins, raw_dir, context)`, new and
  optional; `annotator.rereads`) from `raw/<annotator>/<chunk>/` and written again; one with no raw files, or of an
  annotator without `reread`, runs again with a log line saying so; a failed re-read fails the annotator and keeps the
  chunk, its raw files and (for a pre-T333 cache) its manifest, so the next run reads them again. A chunk some of whose
  proteins left the scope is re-read for those it still holds and moves to that chunk id. BGC rows are never re-read
  (another reading runs them again; no annotator with a reading key writes them). `metadata.cache.<annotator>` gains
  `reading_key`, `chunks_reread`, `proteins_reread` for such an annotator only.
- **Caches written before T333** (one key): `_AnnotatorRun._legacy_key` reads the annotator's `manifest.json`, checks
  that its own values give the key it records, and that without the current reading parameters they give the current
  cache key; then that cache's chunks are re-read and moved (chunk file and raw directory) to the current key's chunk
  ids. Another tool version, member data or parameter, a manifest whose values do not give its key, or no manifest:
  the tool runs again as before.
- **`interproscan_ingest`**: `parameters` keep the tool run (members, GO/pathways, install commit, member data, image
  digests, licensed modes, SMIPS commit, FunSuite version); `reading_parameters()` hold `ingest_version` (4),
  the architecture and pathway rules, the fungal Reactome codes and, new, the vocabulary's version (rows carry the
  vocabulary's evidence class; until now no key held it). `reread` loads the chunk's own record and reads its JSON,
  `proteins.fasta` (T332's search size) and `smips/` through `_rows_of_run`, the code `annotate` now uses too.
- **Every other annotator** keeps its cache key (pinned in a test against the T265 formula written out), chunk files
  and manifest byte for byte; in the live run each of the eleven others was served from the tree's cache.
- **Tests**: `test_annotation_runner.py::TestAReadingKey` (13 items: a reading change re-reads with no tool and gives a fresh
  run's table byte for byte; a tool change runs; raw files gone runs and logs; a failed re-read keeps everything; an
  annotator without `reread` runs; scope shrink; the pre-T333 cache re-read and four ways it is not; a failed pre-T333
  re-read keeps its manifest; an annotator without a reading key unchanged); `test_annotation_interproscan.py`: the
  pathway-rule test and T332's search-size test now assert a re-read (no InterProScan, no smips.pl, the table byte for
  byte a run's), plus a pre-T333 cache of another install and a reading change with its raw files gone (both run
  InterProScan). 14 mutants of the runner and the annotator, each caught.
- **Live** (`$SCRATCH/T333`): a copy of `T332/trees/base` (T280's NC_007199.1 tree, every default annotator cached by
  main b1bac33a, `interproscan_ingest` key `e2490cf...`, which main 9815f9a6 computes too), the branch's code with
  InterProScan's and `smips.pl`'s runs replaced by functions that raise, in a no-network sandbox: exit 0, 0 tool calls,
  7.4 s, 0.40 GB; the cache recognised as pre-T333, its one chunk re-read and moved to `54ea648dec38dba9d91a`; every
  other annotator from its cache. Against T332's replay (`T332/trees/branch`, the rows a run of InterProScan gives
  T332's reading): 90 of 94 files byte-identical (the evidence table, 8,149 rows with the 252 PIRSF/PIRSR rows
  carrying `search_proteins` 177, every derived table, the exports, the run of the scope's JSON/TSV/FASTA); the report,
  the chunk file, the manifest and the run's record differ only by keys, chunk id and cache counters. A second run
  served the chunk (93/94 identical, the report by date and counters).
- **Follow-up note (not a card):** other annotators whose rows come from their chunks' kept raw files could opt in
  the same way, each after checking that its reading needs nothing but those files and its databases: `localization`
  (DeepLoc 2.1's output, about 6 min a chromosome; its digests of the run of the scope already handle the IPS part),
  `catalytic_integrity` (the hmmalign alignments; its rule table, which T365 changes, is a reading), `eggnog_mapper`,
  `dbcan`, `reference_homology`, `merops` and `tcdb` (their tools' tables). `p450` keeps a project-group state across
  runs and needs design first. The FunSuite version stays in `interproscan_ingest`'s cache key (it runs the tools), so
  a version bump still runs InterProScan.
- Not run: a real InterProScan run (none needed: the reading is the code `annotate` uses, tested on the fixture run),
  a live tree of more than one chunk, the web (nothing of `web/` or the data contract changed), snakemake/snakefmt (no
  workflow file changed).
