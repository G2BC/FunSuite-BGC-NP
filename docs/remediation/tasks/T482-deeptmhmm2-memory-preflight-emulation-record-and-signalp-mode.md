# T482 · DeepTMHMM2 memory pre-flight, emulation record and full-length check; SignalP mode as a constant

**Status:** todo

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
