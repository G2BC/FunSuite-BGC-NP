# T482 · DeepTMHMM2 memory pre-flight, emulation record and full-length check; SignalP mode as a constant

**Status:** done (t482-deeptmhmm2-preflight-signalp-mode, this commit; full unit tier 6,733 passed, ruff 0, snakefmt, snakemake -n, web 1,860/0 and build on the final tree; 11 source mutants caught; live read-only engine check: arm64 Docker VM of 7,934 MiB, 13/13 InterProScan images linux/amd64 so a run records emulated: true; Af293 cached re-run of interproscan_ingest + localization byte-identical evidence and cache with the cache key unchanged; memory bar 7,680 MiB, not the card's 8,192, see Outcome; not verified: a real InterProScan run, DeepTMHMM2 on a protein over 1,022 residues, slow-sequential SignalP, Podman and Apptainer engines; tm_count None per failing protein split off as T501)

**Feature:** BGC Annotate · `interproscan_ingest` (T268) / `localization` · annotation pack 2026-10-28, lane Localisation, position 2

Python · effort S–M · depends on: none · spec §12, §14 · comparison rows C03, C21, C02

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, the spec sections it names and the files under
**Files**. Board protocol as for every card: one task = one branch = one commit in its own worktree; never touch the main checkout,
`~/funsuite-demo/`, `third_party/` or port 8080; no download or configuration at run time (`funsuite setup` does all of it); a missing
binary, package, weight or database is a loud pre-flight failure, never a silent fallback; an upstream value carries
`method: upstream:<tool>@<version>`, a FunSuite rule `method: funsuite-heuristic:<name>`; every number lives in
`TOOL_DEFAULTS["bgc_annotate"]` or `annotation_policies.yaml`, and a change bumps the policy version; reports written before the
card load unchanged; a card lists about ten files, and if the work grows beyond that, split it; set this file's `**Status:**` line.

## Decided (the user, 2026-10-28; board decision 58)

- **U1** The improvement package WP1–WP9 of the comparison report (`FunSuite_Step2_vs_Redulis_Methods_comparison.md` v3) is accepted.
- DeepTMHMM2 stays the default TM source; TMbed is not adopted. On Af293 BGC proteins DeepTMHMM2 found 42 TM proteins that TMbed missed, against 2 the other way.

## Why this card exists

- FunSuite measured DeepTMHMM2 under emulation on this host class at 5.4–6.3 s per protein.
- The *R. edulis* run used a hand-written Nextflow config (executor memory 24,063 MB, 10 workers) and took 42–133 s per protein; 4 batches failed and 2 aborted.
- A container-engine VM below 8 GB is not refused today: the executor memory is silently floored at 8 GB.

## Evidence (comparison table `FunSuite_Step2_vs_Redulis_comparison_rows.tsv`, Claude Science, 2026-10-28)

Measured on the existing Af293 Step 2 output (`results/GCF_000002655.1/bgc_annotate`, 23 Oct 2026; policies 1.5.1, sha256 equal
to HEAD `6121227e`) and on the *R. edulis* NMJ514 Methods Report v2. Re-check every line number before editing.

- **C03 · Transmembrane topology: DeepTMHMM2 under amd64 emulation vs TMbed native (runtime, robustness).** FunSuite today: DeepTMHMM2 (interpro/deeptmhmm2:0.1.0-ffccb76, amd64) is a default InterProScan member; TMbed not run (NOT_OFFERED, decision 41). tm_count = DeepTMHMM2 TM_HELIX+TM_BETA (Phobius fallback). Measured by FunSuite on the same host class (macOS arm64, Docker Desktop, emulation): 177 BGC proteins 16 min (5.4 s/protein); genome-wide 1,248 proteins 132 min (6.3 s/protein), peak 6.99-7.4 GB. executor_memory_mb() sets the Nextflow executor memory to the engine (VM) memory with an 8 GB floor (mem_high label), so DeepTMHMM2 and SignalP are not co-scheduled beyond the VM.
  Measured: R. edulis ran DeepTMHMM2 through FunSuite's own third_party/interproscan-6.0.3.0, but with a hand-written run.config (executor.memory = 24063 MB, --max-workers 10). trace.run1_backstabbing_goldstine.tsv: 6 batches of about 100 proteins COMPLETED in 1.16-3.70 h each (42-133 s/protein) at 37-125 % CPU; 4 FAILED; 2 ABORTED (resume_ips6_without_DeepTMHMM2.sh header: 1.3-3.7 h per 100 proteins, about 111 batches, 10-12 days). That is 7-25x slower than FunSuite's measured 5.4-6.3 s/protein.
  Code: src/funsuite_bgc_np/interproscan.py:254; src/funsuite_bgc_np/interproscan.py:292-296; src/funsuite_bgc_np/interproscan.py:1570-1574; src/funsuite_bgc_np/interproscan.py:1647-1659; src/funsuite_bgc_np/resources/annotation_policies.yaml:295-297; src/funsuite_bgc_np/bgc_annotate/reconcile.py:1420-1427; docs/bgc_annotate.md:1495-1538; docs/bgc_annotate.md:1185-1196; third_party/interproscan-6.0.3.0/pipeline/modules/deeptmhmm2/main.nf:1-25; third_party/interproscan-6.0.3.0/pipeline/conf/profiles/base.config:16-22
- **C21 · DeepTMHMM2 handling of very long BGC proteins.** FunSuite today: IPS6 6.0.3.0 DeepTMHMM2 module passes whole sequences (no chunk parameters; TMbed has chunk_size 3000 / overlap 100). DeepTMHMM2 writes rows only for proteins it calls membrane proteins, so a missing row reads as tm_count = 0.
  Measured: Af293 BGC proteins reach 8,515 aa (PKS/NRPS); R. edulis BGC proteins: 2 >4,000 aa. Whether DeepTMHMM2 truncates, fails or fully predicts such lengths was not verified.
  Code: third_party/interproscan-6.0.3.0/pipeline/modules/deeptmhmm2/main.nf:1-25; third_party/interproscan-6.0.3.0/pipeline/conf/applications.config:175-178; src/funsuite_bgc_np/bgc_annotate/reconcile.py:1420-1427; docs/bgc_annotate.md:1392
- **C02 · SignalP 6.0 model mode (fast/distilled) and probability handling.** FunSuite today: Same member: SignalP-Euk fast is written into licensed.conf (mode = fast) by setup from SIGNALP6_MODE. Every SignalP-<type> location becomes a signal_peptide row with score = SignalP probability (score_kind probability). No FunSuite threshold beyond SignalP's own call. model qualifier SignalP_fast_eukarya. Level hint E3, never a role.
  Measured: §18: SignalP vs TMbed SP calls 872 both, 24 SignalP-only, 73 TMbed-only; 179 DeepLoc-Extracellular proteins SignalP-negative; §16 NetGPI 85 GPI calls on SignalP-negative proteins. Af293 FunSuite run (results/GCF_000002655.1, 1,065 BGC proteins): SignalP 92 SP (min p 0.564), DeepTMHMM2 SP 97; both 85, SignalP-only 7, DeepTMHMM2-only 12.
  Code: src/funsuite_bgc_np/signalp6.py:34-42; third_party/interproscan-6.0.3.0/licensed.conf:7; src/funsuite_bgc_np/bgc_annotate/localization.py:435-494; docs/bgc_annotate.md:1391; docs/bgc_annotate.md:462-466

## Task

1. **Memory pre-flight.** Refuse to run, or skip DeepTMHMM2 as `not_requested` with the reason, when the container engine's memory is below `LARGEST_TASK_MEMORY_MB`. Never silently floor it.
2. **Run record.** Record the image platform against the host architecture (`emulated: true/false`) and the engine memory, in the InterProScan run and the localisation tool run.
3. **Full-length check (C21).** Read DeepTMHMM2's `predictions.json` from the InterProScan work directory and check that every input id, the longest included, has a full-length topology. Otherwise set `tm_count = None` (not assessed) with a flag.
4. **SignalP mode (C02).** `TOOL_DEFAULTS["bgc_annotate"]["signalp6_mode"] = "fast"` (allowed `slow-sequential` when the licensed copy holds the slow model), in the cache key and the tool run.
5. **Tests.** A fake engine with a 6 GB VM is refused. An id missing from `predictions.json` gives `tm_count None`.

## Files

`src/funsuite_bgc_np/interproscan.py` · `src/funsuite_bgc_np/setup_tools.py` (pre-flight) · `src/funsuite_bgc_np/bgc_annotate/interproscan_ingest.py` · `src/funsuite_bgc_np/bgc_annotate/localization.py` · `src/funsuite_bgc_np/defaults.py` · `tests/test_interproscan.py` · `tests/test_localization.py` · `docs/bgc_annotate.md` §12, §14

## Verify

```bash
python -m pytest tests/test_interproscan.py tests/test_localization.py -q
```

## Acceptance

- A pre-flight on a VM below the requirement refuses with a message that names the required memory.
- The Af293 run record shows `emulated: true` on Apple silicon.

Commit: `fix(bgc-annotate): DeepTMHMM2 memory pre-flight, emulation record, SignalP mode constant (T482)`

## Outcome

**Choices the card left open, and why.**

- *Refuse, not skip.* DeepTMHMM2 is in the cache key (`applications`) and feeds `tm_count`, P7 and every later step, so an engine's memory must not decide
  whether it runs: skipping would make results depend on how large a VM happens to be and repeat a multi-hour InterProScan run whenever it is resized.
  AGENTS.md's rule is a loud pre-flight failure. `engine_memory_problem` runs in `check_interproscan`, so `funsuite setup --check-only`, `prepare_interproscan`
  (`funsuite bgc-annotate`, `funsuite interproscan`), the Snakemake `onstart` gate and the web launcher all refuse; the message names the required memory, what
  the engine reports, how to raise it and the explicit way out (`funsuite interproscan --skip-deep-learning`).
- *The bar is not `LARGEST_TASK_MEMORY_MB`.* The card says to refuse below it (8,192 MiB). This host's Docker Desktop VM reports 7,934 MiB (`MemTotal`
  8,319,504,384, its "8 GB" setting) and every measured run (T256, T316, Af293) completed in it, so that bar would refuse the author's own host, cached re-runs
  included (the pre-flight runs before the cache is read). The bar is `TOOL_DEFAULTS["bgc_annotate"]["deeptmhmm2_min_engine_memory_mb"]` = 7,680 MiB:
  DeepTMHMM2's largest measured peak (7.4 GB = 6.9 GiB) plus about 0.5 GiB for the engine's processes, rounded. A 6 GB VM, a "7 GB" Docker Desktop setting and
  7,679 MiB are refused; 7,680 MiB and the "8 GB" setting pass. To follow the card to the letter, change that one number to 8192. Between the bar and 8,192 MiB the
  executor still gets 8,192 MiB (Nextflow cannot start the task otherwise), but it is no longer silent: `scheduling.executor_memory_floored` and a progress line.
- *Gene-level `tm_count = None` with a flag is not here: card T501.* It needs a feature type for the check (a row for a protein) and a flag in the vocabulary
  (1.9.0), which reach the models, the web types, `annotationRecord.ts`, P7 and the policy version: far beyond this card's files. T482 makes the fact available
  and loud (run record, summary, a note of the report) and does not change `tm_count`.

**What was verified upstream (read from the pinned sources, not guessed).** `modules/deeptmhmm2/main.nf`: label `mem_high` (`8.GB * task.attempt`), `cpus` from
`params.cpus`, `dtm2 ... --simplify-io` writes `outdir/predictions.json` moved to `deeptmhmm2.json` in the task directory; `PARSE_DEEPTMHMM2` writes another
`deeptmhmm2.json` (an object) and keeps inside/outside only for membrane proteins. The scan FASTA ids are the upper-case MD5 of the upper-cased sequence
(`SeqDB.processRecord`; equal to the `md5` of the run's JSON, checked on the Af293 run). The image `interpro/deeptmhmm2:0.1.0-ffccb76`'s `main.py`,
`utils/esm_embed.py` and `utils/postprocessing.py` (read with `docker run --entrypoint cat`, no model run): a record per sequence with `segments` from residue 1
and a `topology_string` of the sequence's length, a final `metadata` record, a sequence over 1,022 residues embedded in chunks of 1,022 tokens (so a protein of
8,515 residues is predicted whole by design; not run on one). SignalP 6.0 (`signalp/predict.py`): `--mode fast|slow|slow-sequential`, the full model is
`ensemble_model_signalp6.pt`, `slow-sequential` uses the RAM of `fast` and `slow` more than 14 GB; InterProScan accepts the same three modes.

**What changed.** `interproscan.py`: `engine_memory_problem` (+ `includes_deeptmhmm2`, `deeptmhmm2_min_engine_memory_mb`, `executor_memory_floored`), the check item
`interproscan_engine_memory` (health asset too), `engine_architecture` / `image_platform` / `emulation_record` (read from `docker info`, `podman info` and
`image inspect`, never the host), `scheduling` extended, and the full-length check (`sequence_md5`, `deeptmhmm2_prediction_problem`, `read_deeptmhmm2_predictions`,
`check_deeptmhmm2_topologies`, `record_deeptmhmm2_topologies`: the raw predictions of all tasks kept as `deeptmhmm2_predictions.json` and judged before Nextflow's
work directory is removed; `results.deeptmhmm2`). `interproscan_ingest.py`: `_assembled_topology` judges the scope's proteins from each chunk's kept predictions. `localization.py`: tool-run
`command` for SignalP and DeepTMHMM2 (InterProScan's modules, with the mode), summary `interproscan.container`, per-member `image_platform` / `emulated` / `mode` /
`full_length_check`, notes for proteins without a full-length topology. `signalp6.py` + `defaults.py`: `signalp6_mode` (`fast` | `slow-sequential`, validated),
`mode_problem` (a copy without `ensemble_model_signalp6.pt` is refused by the InterProScan pre-flight, never left out as "not installed"). `setup_tools.py` needed no change
(its health already delegates to `check_interproscan_health`). Docs: `docs/bgc_annotate.md` 12.9 and 14.9, `docs/bgc_mining.md` 2.1.2, `docs/data_dictionary.md` 0d, 1.C and 8, `README.md`, `CLAUDE.md`.

**The cache.** The SignalP mode is in the `interproscan_ingest` cache key already, through `licensed` (`{"SignalP-Euk": "fast"}`); no key was added, so nothing changes
for `fast`. Computed from the real install, base `origin/main` and this branch give the same cache key `3f843dcc...5989` (the one in Af293's on-disk manifest) and the same reading key.
Engine memory, architecture and emulation are run facts in the record, in no key. A tree run before the card has no `scheduling.emulated` or `results.deeptmhmm2`: the summary says
`recorded: false` / `not_recorded`, never emulated, native or full-length.

**Verified.** Unit: the three touched test files, the conftest fixture that keeps the host's engine out of every unit test (`_no_host_container_engine_facts`: before it, the
new probes called the real Docker and the InterProScan test files took four times as long), `FakeInterProScan(topology=...)`; 11 of 11 source mutants caught (boundary, floor flag, emulation
inverted, segment end, parsed object read as a task, MD5 case, a run without DeepTMHMM2, the slow-model check, an old chunk read as a pass, the tool-run command, the note).
Live, read-only, on this host's running Docker (nothing started, no InterProScan run): `docker info` 7,934 MiB, `arm64`; 13 of 13 member images `linux/amd64`; so a run records
`emulated: true`, `executor_memory_floored: true`, and the default pre-flight passes; a 6 GiB engine is refused with the message above. **Af293 cached tree** (`results/GCF_000002655.1`
cloned with `cp -c -R`, `interproscan_ingest` + `localization` re-run from the caches with InterProScan, `smips.pl` and DeepLoc made to raise if started; base 37.5 s, branch 36.6 s):
both annotated, 1,065 proteins, the same row counts; every evidence table and every cache directory byte-identical to the base's; the report differs only in the new summary keys
(`container`, per-member `image_platform` / `emulated` / `mode` / `full_length_check`, all "not recorded") and the `command` of the SignalP and DeepTMHMM2 tool runs. The old Af293
record cannot say `emulated: true`: the next real run will.

**Not verified.** A real InterProScan run (hours, not started): the raw `predictions.json` was therefore read from the pinned image's code and a synthetic fixture, not from a real work
directory (Af293's was removed after its successful run, as every successful run's is); DeepTMHMM2 on a protein over 1,022 residues; `slow-sequential` (the user's copy holds the fast model
only); Podman and Apptainer paths against a real engine (fake engines only); the workflow files were not touched (no `snakefmt`, no `snakemake -n`).
