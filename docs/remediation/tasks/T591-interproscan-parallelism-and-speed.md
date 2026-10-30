# T591 · InterProScan's embedded tools run one after the other: schedule them in parallel, with identical results

**Status:** done (t591-interproscan-parallel-speed, this commit; 27-protein run 2,745 s to 1,222 s on a saturated host with identical results; unverified: DeepTMHMM2 thread scaling, a 1,000-protein chunk, other engines)

**Feature:** BGC Annotate · `interproscan_ingest` and the standalone `funsuite interproscan` · performance

Pipeline · effort M · depends on: T255, T256, T316, T332, T482

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, `docs/bgc_annotate.md` §12 and the files under **Files**. Board protocol as for every card: one task = one
branch = one commit in its own worktree; never touch the main checkout, `results/`, `third_party/` or port 8080; no download or configuration at run time; set this file's `**Status:**`
line.

## The request

The user, 2026-10-30, verbatim: "verify interproscan call to check if embedded tools are running in parallel mode and using all cores. adjust parameters to ensure that
interproscan run as fast as possible". Context: the user's real BGC Annotate run on the 27 proteins of Starship SSB000029.1 spent 45.8 minutes in InterProScan.

## Findings (verified on the code, the pipeline's sources and real traces)

1. **FunSuite passed `--cpus N --max-workers N`.** InterProScan 6.0.3.0 (`pipeline/conf/profiles/base.config`): `executor.cpus = params.maxWorkers` and every process is `cpus = 1`
   except the `dynamic` label, which gets `params.cpus`. Upstream's docs (`docs/options.md`, `docs/interproscan5.md`) say it plainly: `--cpus` is the threads of ONE task and
   `--max-workers` the number of tasks that run at once. With `--cpus` = `--max-workers` = 10 every HMMER, PANTHER, CATH, DeepTMHMM2, MobiDB-lite and pftools task asked for the
   whole executor, so **they ran one at a time**: in the user's run the Nextflow task directories give Pfam 81-323 s, HAMAP 324-431, SMART 431-443, PROSITE profiles 443-508, PIRSF
   508-571, NCBIfam 571-856, PIRSR 856-899, DeepTMHMM2 899-1506, CATH 1506-2131 ... and the run's wall time (2,745 s) equals the sum of those tasks (2,631 s).
2. **The threads they were given were not used.** The same trace: `hmmsearch --cpu 10` ran at 105-117 % CPU in every member, because HMMER threads over blocks of 1,000 target
   sequences and a chunk holds fewer. The cost of such a task is the parse of the member's HMM file (Pfam 2.2 GB, NCBIfam 2.9 GB), the same for 1 protein and for 1,000 (Pfam on
   1 and on 5 proteins, one thread: 303 s and 300 s; in the Af293 trace 226 s for 65 proteins, 365 s for 1,001). DeepTMHMM2 and MobiDB-lite do use their threads (700-830 % CPU).
3. **Emulation.** All 14 member images are `linux/amd64` single-platform manifests (no arm64 build of any pinned tag exists: `docker buildx imagetools inspect` shows no manifest
   list) and run under Rosetta 2 on this Apple-silicon host (OrbStack, `rosetta: true`, `VirtualApple` CPU). The fixed Pfam cost, one protein, one thread: 229-303 s in the
   pinned `interpro/hmmer:3.3` image (the HMM file copied to `/dev/shm`: still 229 s, so it is not I/O) against 20 s for a native arm64 HMMER 3.4 on the same file. That is a
   factor of about 11-15, outside this card's reach (the images are pinned, decision 39; an arm64 build of the members is a separate proposal).
4. `params.subBatchSize` (500) splits only DeepTMHMM2 (`subBatchSize / 5` proteins a task), PANTHER, CATH, SUPERFAMILY, MobiDB-lite, PRINTS and (x10) SignalP; Pfam, NCBIfam,
   PIRSF, PIRSR, SMART, SFLD, HAMAP, PROSITE, CDD and AntiFam search the whole `params.batchSize` (5,000) batch, which no change may touch: PIRSF and PIRSR run `hmmsearch` with no `-Z`
   so their E-values scale with the proteins of the batch (T332). Pfam, NCBIfam, PANTHER, CATH, SUPERFAMILY and SFLD pin `-Z`.

## Decided

- **2026-10-30, the user, via the coordinator:** "this is not a problem" about PIRSF and PIRSR E-values changing with the number of proteins per run (T332). The identity
  requirement therefore does not block a faster sub-batch setting; a difference in those E-values, or in matches near their thresholds, that comes from the sub-batch size is
  acceptable, but must be reported. Applied: it was not needed. `--subBatchSize` does not touch PIRSF and PIRSR (they search the whole `--batchSize` batch, 5,000, which stays);
  the one sub-batch run made (15) gave identical results and was slower, so the default stays the pipeline's 500. A sub-batch that IS set is in the cache key (so a cached chunk is
  re-run once if someone sets it), the default adds nothing to the key.

## Task

1. Verify the call (`--cpus`, `--max-workers`) against InterProScan 6.0.3.0's sources and traces: done, Findings 1-4.
2. Schedule the members in parallel: `interproscan.scheduling_settings` (`--max-workers` the CPUs, `--cpus` 1, `withName` threads for DeepTMHMM2 and MobiDB-lite in
   `funsuite_run.config`, `--subBatchSize` optional), `build_interproscan_command(sub_batch_size=)`, `run_config_text(process_cpus=)`, the same for the standalone `funsuite
   interproscan` and BGC Annotate's `interproscan_ingest` (both are `run_interproscan_on_proteins`); recorded in the run record's `scheduling`.
3. `TOOL_DEFAULTS["interproscan_schedule"]` (a fixed section): `task_cpus` 1, `threaded_processes` `{RUN_DEEPTMHMM2_CPU: 0.5 (share of the CPUs), RUN_MOBIDBLITE: 2}`,
   `sub_batch_size` None.
4. Cache key: none of it (speed only); a set sub-batch only. Tests in `tests/test_interproscan.py` and `tests/test_annotation_interproscan.py`.
5. Docs: `docs/bgc_annotate.md` §12 item 11, `docs/data_dictionary.md` §0d, `docs/bgc_mining.md`, `README.md`, `config/README.md`, `CLAUDE.md`.

## Files

`src/funsuite_bgc_np/interproscan.py`, `src/funsuite_bgc_np/defaults.py`, `src/funsuite_bgc_np/bgc_annotate/interproscan_ingest.py`, `tests/test_interproscan.py`,
`tests/test_annotation_interproscan.py`, the docs above.

## Outcome

Measured on the 27 proteins of Starship SSB000029.1 (the user's real run is the baseline; the host was saturated by other jobs during both new runs, load average 35-47 against
about 9, so each task ran 1.5-2.2 times slower than in the baseline), through FunSuite's own `run_interproscan_on_proteins`:

| run | schedule | wall | note |
|---|---|---|---|
| baseline (user's) | `--cpus 10 --max-workers 10` | 2,745 s | tasks one after the other, sum 2,631 s; hmmsearch members 97-117 % CPU |
| e1 | `--cpus 1 --max-workers 10`, DeepTMHMM2 4 threads, MobiDB-lite 2 | **1,222 s** | critical path Gene3D (852 s) then FunFam (219 s); Pfam 450, NCBIfam 476, DeepTMHMM2 642, PANTHER 524 concurrent |
| e2 | e1 + `--subBatchSize 15` | 1,443 s | DeepTMHMM2 in 9 tasks, PANTHER/CATH/SUPERFAMILY/MobiDB-lite/PRINTS split in 2: slower, each split task pays the HMM parse |

Quiet-host estimate of e1: the baseline's own critical path, Gene3D 623 s + FunFam 182 s, about 820-900 s, 3 times faster. **Identical results**: `interproscan.tsv` has the
same 135 rows in baseline, e1 and e2 (sorted rows equal); the JSON has the same matches for every protein (9 proteins list the same matches in another order: task completion
order); `interproscan_ingest.ingest_run` on the three gives identical rows, order included; no PIRSF/PIRSR E-value, no match gained or lost. Emulation: all 14 member images are
`linux/amd64` single-platform manifests (`docker buildx imagetools inspect`: no manifest list) under Rosetta 2; Pfam `hmmsearch`, 1 protein, 1 thread: 303 s (bind mount) /
229 s (HMM in `/dev/shm`) in `interpro/hmmer:3.3`, 20 s with native arm64 HMMER 3.4. The images are pinned; an arm64 build of the members is a separate proposal, not made.

Not verified: DeepTMHMM2's thread scaling (the new runs' DeepTMHMM2 ran at about 100 % CPU, host saturated; on a quiet host the Af293 trace of T538 shows 730-830 % at 10 threads,
which is why it gets half the CPUs); a 1,000-protein chunk (hours; the Af293 trace says 15,464 s serial, about 46,000 CPU-s of DeepTMHMM2 alone, so DeepTMHMM2 then bounds the run
at about 4,600 s on 10 cores); other CPU counts or engines (Apptainer, Podman).
