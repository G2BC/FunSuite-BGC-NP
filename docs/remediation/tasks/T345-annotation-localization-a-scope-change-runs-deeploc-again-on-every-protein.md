# T345 · Annotation: localization runs DeepLoc 2.1 again on every protein when the scope changes

**Status:** done (t345-localization-deeploc-reads-each-protein-once, <this commit>; a per-protein digest in the runner's cache, as the orchestrator ruled; unit tests with mutants, and live on copies of T280's NC_007199.1 tree, base against branch: DeepLoc 2.1 predicted only the gene put back (1 protein, 14 s, the step 22 s against 412 s), every evidence table, derived table, export and InterProScan run file byte-identical to the base's on the same scope; unverified: a real InterProScan run that changes one protein's own result (unit-tested with the stand-in only))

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

**Decided (orchestrator, 2026-10-21):** the card's goal is fixed (DeepLoc does not run again on a protein whose
sequence it already read; the rows from the InterProScan run still follow the run; every evidence table byte-identical
to the base on the same scope), so the option with the least new machinery that fits the runner's per-sequence-key cache
was built without asking the user: a per-protein digest. A DeepLoc cache of its own would have needed a second cache
layout in `cache/localization/` and a way to keep upstream's table for the proteins it served (the runner removes the
raw files of a chunk it no longer uses), so it was not built. Nothing a user reads changes besides the cache's own
files (`cache/localization/manifest.json` loses two parameters, a localization chunk gains `digests`): no report field,
summary or wording changed.

**What was built.**
- `AnnotatorDescription.protein_digests` (`bgc_annotate/annotator.py`): by sequence key, a digest of what a protein's
  rows read besides its sequence and the cache key; not in the cache key. The runner (`bgc_annotate/runner.py`) keeps
  each protein's digest in its chunk file (`digests`, written only for an annotator that gives digests, so every other
  annotator's chunk files are byte for byte what they were and no other cache is invalidated) and serves a cached
  protein only while its digest is the current one (`_Chunk.current`): a protein whose digest changed is searched again,
  alone; a chunk left with no protein of the scope is removed with its raw files, as before.
- `localization` (`bgc_annotate/localization.py`): the cache key no longer holds the sha256 of the run's JSON nor the
  releases met in it (both change with the scope since T316: the run of the scope is rewritten, and a member's release
  is met only while a protein of the scope matches it); it keeps InterProScan's version, the members run and not run,
  the sources, the rules, DeepLoc's state and the versions. Each protein's digest is `run_rows_digest`, the sha256 of
  the rows its own result in the run gives (its matches, their release, InterProScan's version, through this module's
  reading), so those rows follow the run while DeepLoc, which reads the sequence alone, is not run again on a protein it
  read. The unused `_RunReading.json_sha256` went with it. `LOCALIZATION_VERSION` is unchanged (no row changed); the
  key changed anyway, so the first run of this code on an older tree predicts every protein once.
- Docs: `docs/bgc_annotate.md` §2.1 (the cache), §14.4 (rewritten), §14.7 (the measurement), §22.11 (T278's note);
  `docs/data_dictionary.md` §8 (`cache/<annotator>/`); `CLAUDE.md` (the runner's sentence).

**Tests.** `tests/test_annotation_localization.py`: a scope that gains a gene (which carries the run's only SYNTHETIC
SignalP 6 match, so SignalP's release leaves the run with it) runs DeepLoc on that gene alone, a scope that loses it runs
none, and each table is the bytes of a run on that scope from nothing; a protein whose own result in the run changes
(InterProScan run again, a SYNTHETIC SignalP 6 match answered for one gene) is annotated again alone and its rows are a
fresh run's. `tests/test_annotation_runner.py` (`TestADigestPerProtein`): only a protein whose digest changed is
searched, the old chunk keeps serving the others and serves the protein again when its digest comes back (the other
chunk is removed), and a chunk that holds no digest is not served to an annotator that gives digests. Six mutants
(the JSON's identity back in the key, the releases back in the key, no digests, a digest that ignores the rows, a runner
that serves stale proteins, a runner that does not write the digests) each fail at least one of these tests.

**Measured** (2026-10-21, the author's host, 10 CPUs shared with another session's test suite, load average 12 to 21:
the times are slower than T278's). Copies of T280's tree of `NC_007199.1` (`scratchpad/T280/tree`, every annotator
cached, 177 BGC proteins) in `scratchpad/T345/trees/`, the twelve default annotators through T278's environment
(`T278/envrun_all.sh`, network denied but the Docker socket), AFUA_6G13945 left out of BGC_009's genes and put back
(`scratchpad/T345/scope.py`); a first base run on the whole scope served every cache (8.6 s) and its tables equal the
tree's.

| Run | Code | Scope | DeepLoc 2.1 predicted | DeepLoc time | Step time | Peak RSS |
|---|---|---|---|---|---|---|
| B1 | base (`origin/main` 5769ba7) | without the gene (176) | 176 | 374 s | 380 s | 5.8 GB |
| B2 | base | whole (177) | 177 | 406 s | 412 s | 7.6 GB |
| R1 | branch (the key changed: first run on an older tree) | without (176) | 176 | 362 s | 371 s | 6.0 GB |
| R2 | branch | whole (177) | **1** (AFUA_6G13945) | 14 s | 22 s | 7.9 GB |
| R3 | branch | without (176) | 0 | 0 s | 7 s | 0.4 GB |
| R4 | branch | whole (177) | 1 | 14 s | 20 s | 10.3 GB |

InterProScan ran on no protein in any run (`interproscan_ingest`: 0 searched, served from its chunk), nor did
eggNOG-mapper, dbCAN, DIAMOND or MMseqs2 (every annotator's `proteins_searched_now` is 0 but the ones that read the run,
which make their rows again in seconds, and the two ingests). Byte comparison (`scratchpad/T345/compare.py`) of every
evidence table (14), derived table (3), export (12) and file of `bgc_annotate/interproscan/` (4): R1 = B1, R2 = B2,
R3 = B1, R4 = B2 (33 of 33 each), and B2 = T280's tree. The peak RSS is the DeepLoc driver's (ESM-1b loaded even for one
protein). R4 predicted the gene again because its one-protein chunk, made by R2, held no protein of R3's scope and the
runner removes such a chunk (spec §2.1, every annotator): a protein that leaves the scope and comes back is predicted
again unless a chunk with other proteins of the scope kept it (R1's chunk would have, had the gene been in it).

**Not done, noticed.** `transcription_factors`, `catalytic_integrity` and `p450` still put the run's JSON sha256 in
their keys, so a scope change makes their rows again (seconds each, the card's own note: not worth the change). Any
change of InterProScan's release or member set, of this module's version or of the FunSuite version still changes the
key and runs DeepLoc again on every protein (about 6 min on 177 proteins; card T333 is the related proposal for
`interproscan_ingest`).
