# T726 · InterProScan runs a chunk again, once, when Nextflow's `splitFasta` cache race kills it (`ERROR ~ Buffer underflow.`)

**Status:** done (t726-interproscan-retry-buffer-underflow, this commit; unit tier 10,149 passed, ruff 0, 18 new tests with mutants; cause read in the Nextflow 26.04.3 bytecode, the exact interleaving of the 4 batch failures stays a hypothesis; no live InterProScan run, the race cannot be triggered on demand)

**Feature:** BGC Annotate `interproscan_ingest` and standalone `funsuite interproscan` / `funsuite smips` (`interproscan.py`, `cassis.py`) · asked by the user on 2026-11-07 ("include the fix") after the curated batch of 368 Starships finished

Python · effort S · depends on: nothing

## Why this card exists

In the EBC batch of the 368 curated Starships (v0.2.0, native InterProScan 6.0.3.0 on Linux, 12 workers x 4 CPUs) four Starships failed in BGC Annotate's `interproscan_ingest`
(SSB0005281.1, SSB0005223.1, SSB000288.1, SSB000665.1): one chunk died about 20 s after it started with Nextflow's `ERROR ~ Buffer underflow.` (one chunk printed it twice),
`-- Check script '.../pipeline/subworkflows/cath/main.nf' at line: 18` and `Join mismatch for the following entries: key=0 values=`. Each of the four completed when the whole
Starship was run again (the first four logs are in `~/funsuite-batch/starbase-curated-ebc-v0.2/failed_reasons.txt`, read only). The step then failed, `localization`,
`transcription_factors`, `catalytic_integrity` (and `p450`) reported `InterProScanRunMissing`, and the web job failed after one to one and a half hours of the other tools.

## What was verified, and what stays a hypothesis

Verified on 2026-11-07 in the Nextflow 26.04.3 jar that `funsuite-smips` holds (`share/nextflow/dist/26.04.3/nextflow-26.04.3-one.jar`; `javap -c` of its classes, no download) and in
the installed pipeline (`third_party/interproscan-6.0.3.0/pipeline`, read only, never edited):

1. **Five subworkflows split the same FASTA with the same call.** `subworkflows/cath/main.nf:19`, `mobidblite/main.nf:12`, `prints/main.nf:11`, `superfamily/main.nf:13` and
   `panther/main.nf:13` each run `fasta.splitFasta( by: batch_size, file: true )` on the channel `scan/main.nf` gives them (the same path, the same `batch_size`).
2. **Identical calls share one folder and one marker file.** For `file: true` (a boolean) `AbstractTextSplitter.getCollectorBaseFile` names the chunk files with
   `Nextflow.cacheableFile([sourceFile, cacheableOptions], name)` = a folder of the run's work directory (`FileHelper.getWorkFolder(session.workDir, hash)`) with
   `hash = CacheHelper.hasher([session.uniqueId, key, 0 or random])`; `cacheableOptions` is the operator's options without `into` / `each`. Within one session the five calls therefore get
   the same folder, the same chunk file names and the same marker file (`.<name>.chunks.<hash>`, `CacheableCollector.getMarkerFile`). A second Nextflow session has another `uniqueId`.
3. **The marker is written and read without a lock, and a half-written marker is not caught.** `AbstractSplitter.apply()` creates the collector and calls `checkCached()`; if it answers false
   it splits and calls `markComplete()`. `markComplete()` is `KryoHelper.serialize(allPaths, markerFile)`, which opens the marker with `Files.newOutputStream` (truncating, no temporary
   file and rename). `checkCached()` is `KryoHelper.deserialize(markerFile)` inside a `try` that catches only `java.io.IOException` (a missing marker is `NoSuchFileException`, so
   "not cached"). A marker that exists but is empty or short makes Kryo's `Input.require` throw `KryoException("Buffer underflow.")`, a `RuntimeException`, so it propagates and Nextflow
   prints `ERROR ~ Buffer underflow.` and stops the run (`WARN: Killing running tasks`).
4. **`Join mismatch ... key=0 values=` is a consequence**, not a second cause: CATH's `ch_split.join(PARSE_CATHGENE3D.out, by: [0, 1], failOnDuplicate: true, failOnMismatch: true)`
   reports the unpaired item when the aborted run closes its channels. The retry therefore does not require it (it is recorded when present).

Stays a hypothesis: that exactly this interleaving (one operator's `checkCached()` reading the marker while another's `markComplete()` is writing it) happened in each of the four
failures. The window is a few milliseconds and cannot be triggered on demand, so no live InterProScan run could show it; the four logs are consistent with it (the error at
20 s, in the CATH subworkflow's `splitFasta` closure, once with two operators failing) but the interleaving itself was not observed. The fix does not depend on it being
the only cause: any run that dies with that exact error is run again once in a new session, and the record says so.

## Task

1. `TOOL_DEFAULTS["interproscan_schedule"]["buffer_underflow_retries"] = 1` (speed and robustness, never a result: in no cache key, no reuse test).
2. `interproscan.nextflow_buffer_underflow(log, start)`: the signature is the line `ERROR ~ Buffer underflow.` of the current attempt's part of the run log, with a non-zero exit status;
   it returns the line, the `-- Check script` line that follows, whether `Join mismatch` was printed and the last lines of the attempt's log. No other failure matches.
3. `interproscan.run_with_buffer_underflow_retry(...)`: runs the command (a callable, so `run_interproscan_on_proteins` and the standalone SMIPS run share it); on a match, and while
   retries remain, records the failed attempt, removes the failed session's work directory, `.nextflow/`, stale outputs and trace, keeps the failed attempt's Nextflow log as
   `<name>.attempt<N><suffix>`, says so in the progress and the run log, and runs the command again in a NEW Nextflow session (same output directory, no `-resume`).
   Both attempts share the run's one `TimeLimit`. A timeout, a cancel and every other failure propagate / fail exactly as before.
4. The run record gains `retries` (only when there was one): per failed attempt `attempt`, `reason` (`nextflow_buffer_underflow`), `signature`, `check_script`, `join_mismatch`, `returncode`,
   `started` / `finished` / `seconds`, `log` (the run log, which holds both attempts), `nextflow_log` (the kept copy) and `log_tail`. `runs` keeps the attempt that made the outputs (or the last,
   failed one), so `interproscan_run_problems` (any `returncode != 0` in `runs`) is unchanged. A second matching failure raises the usual `RuntimeError` and says that the first attempt also
   died of it; the manifest then holds both.
5. `assemble_run` carries `retries` (each with its `chunk`) into the assembled record; `interproscan_ingest` says in the progress, its step log line, `summary.run.retries` and a note
   "retried once after Nextflow's Buffer underflow". Nothing changes for a run without a retry (no key written).
6. Tests (`tests/annotation_interproscan_testkit.py` stand-in): one failure with the signature then success (one retry, recorded, rows equal to a clean run's); another error (no retry);
   two failures with the signature (fails, both recorded); the standalone `run_interproscan`; the standalone SMIPS run; the detector on real log text (the four logs' lines).
7. Docs: `docs/bgc_annotate.md` section 12, `docs/data_dictionary.md` section 0d, `docs/linux_host.md` if its batch section names the failure, `CHANGELOG.md` [Unreleased], one sentence in `CLAUDE.md`.

## Acceptance

- A chunk whose Nextflow run dies with `ERROR ~ Buffer underflow.` is run again once in a new session; the second run's rows are the rows of a clean run; the record, the annotator summary
  and the step's log line say that it was retried and why.
- The cache key of `interproscan_ingest` and the reuse test of a standalone run do not change (a tree annotated before is served as it was).
- Any other failure (another Nextflow error, a time limit, a cancel) is not retried and fails with the same message as before; two matching failures fail with both recorded.
- No live InterProScan run was made (the race cannot be triggered on demand).

## Outcome

Built on branch `t726-interproscan-retry-buffer-underflow` (2026-11-07).

- `interproscan.py`: `nextflow_buffer_underflow` (the detector), `run_with_buffer_underflow_retry` / `UnderflowRetryOutcome` (the one retry, shared), `buffer_underflow_retries`, `underflow_retry_words`;
  `run_interproscan_on_proteins` runs its Nextflow command through it (so every BGC Annotate chunk, `funsuite interproscan`, native and container), and `cassis.run_smips` does the same for the InterProScan run of
  the standalone `funsuite smips`. `TOOL_DEFAULTS["interproscan_schedule"]["buffer_underflow_retries"]` = 1.
- Decision from the evidence: the signature is the line `ERROR ~ Buffer underflow.` in the attempt's own part of the log with a non-zero exit status. `Join mismatch` is NOT required (it is Nextflow's report of CATH's
  `join(failOnMismatch: true)` when the aborted run closes its channels, a consequence, recorded when present); the `-- Check script` line is recorded and not required either (it names whichever of the five members read
  the marker first).
- A failed attempt is not a `runs` entry (so `interproscan_run_problems`, which fails on any `returncode != 0` in `runs`, is unchanged) but an entry of the new `retries`; the final attempt is `runs[-1]` with `attempt`.
  The failed session's work directory, `.nextflow/`, outputs and trace are removed before the new session, so nothing of it is reused; its Nextflow log is kept as `interproscan_nextflow.attempt<N>.log`.
- `interproscan_ingest`: `assemble_run` carries `retries` with each chunk; `summary.run.retries` and the step's log line; no report warning (the user, 2026-11-07: 'only log'). Cache key, rows and every run without a retry are unchanged.
- Tests: 9 in `tests/test_annotation_interproscan.py` (`TestARunThatDiedOfNextflowsBufferUnderflow`, through the annotator and the runner, with the kit's `fail_first` / `fail_text`), 8 in `tests/test_interproscan.py` (the
  detector on the real log lines, the helper, `run_interproscan_on_proteins` and the standalone `run_interproscan` against a shell stand-in of Nextflow), 1 in `tests/test_cassis.py` (standalone SMIPS). Mutants of the
  detector, the cleanup, the count of retries and the recording each fail a test.
- Docs: `docs/bgc_annotate.md` §12 item 14, `docs/data_dictionary.md` §0d, `docs/bgc_mining.md` (the SMIPS record), `docs/linux_host.md` §6, `CHANGELOG.md` [Unreleased], `CLAUDE.md`.
- **Not verified live**: no real InterProScan or Nextflow run was made (the race cannot be triggered on demand; the unit tests use stand-ins of the Nextflow process only). That the observed failures were this exact
  interleaving stays a hypothesis (above).
