# T761 · A failed annotator chunk keeps its files, and its reason points at them

**Status:** done (t760-deeptmhmm2-memory-floor-doubled, with T760, T762 and T763; `tests/test_annotation_runner.py` 89 passed, ruff 0)

**Feature:** BGC Annotate

BGC Annotate · effort S · depends on: T265 (the runner's cache) · found by T760 · the user, 2026-11-08: "Problems to be addressed"

## The problem

`bgc_annotate/runner.py` `_run_chunk` removed the chunk's work directory (`raw/<annotator>/.tmp-<chunk>-<pid>-<thread>/`) on any failure. InterProScan's failure message nevertheless said "task directories kept in <that directory>/interproscan_work". On the *Rickiella edulis* run that left no Nextflow log, no trace (`peak_rss` of every task) and no `.command.err` / `.exitcode` of the failed DeepTMHMM2 task. The cause had to be read from Docker Desktop's VM log (T760).

## What changed

- `_run_chunk` and `_run_bgc_chunk` keep a failed chunk's work directory under `raw/<annotator>/.failed-<chunk id>/` (`FAILED_WORK_PREFIX`; an older failure of the same chunk is replaced). The failure is raised as `ChunkFailed`, whose text is the original type and message:
  - every path into the temporary directory is pointed at the kept one, under either spelling (macOS's `/tmp` and `/private/tmp`);
  - "(the chunk's files are kept in <dir> until the next run of this annotator)" is appended.
  The tool run's `reason` and the annotator's warning therefore name files that exist.
- A chunk that wrote nothing keeps nothing. A chunk the job stopped (`CommandStopped`: a cancel, or the other branch's failure) keeps nothing either, as before. A failure is still never a cache entry.
- No new cleanup: `_prune_raw` already removes, when the annotator next runs, every entry of `raw/<annotator>/` that is not a kept chunk.
- Tests: the failed-chunk test checks the kept file, the rewritten path in the reason, the wording once, and removal by the next run; a new test checks that a stopped chunk keeps no files.
- Docs: `bgc_annotate.md` §2 (`raw/`, `cache/`), `features_and_rules.md` BA-3, `CLAUDE.md`, `CHANGELOG.md`.

A kept InterProScan chunk holds Nextflow's task directories (the member databases are mounted, not copied). It is kept only until the annotator runs again.
