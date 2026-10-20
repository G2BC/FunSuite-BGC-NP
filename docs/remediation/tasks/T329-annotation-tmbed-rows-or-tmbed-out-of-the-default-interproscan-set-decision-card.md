# T329 · Annotation: TMbed's predictions give no row anywhere: add TMbed as a localization source, or drop it from the default InterProScan set (decision card)

**Status:** done (t329-tmbed-or-deeptmhmm2-by-measurement, <this commit>; option B: not complementary, DeepTMHMM2 kept and TMbed out of the member set; measured on T256's 1,245 and T316's 177 Af293 chr6 proteins with DeepLoc 2.1 as arbiter; 4,507 unit tests, ruff 0, snakefmt and snakemake -n clean; live pre-flight on the real install and a real 3-protein InterProScan run; not run: a full BGC Annotate InterProScan run after the change, `funsuite setup` to rewrite the install record)

**Feature:** BGC Annotate (Step 2)

BGC Annotate (Step 2) · effort S · depends on: T275 (stacked below) · decisions 32, 39, 40 · related: decision card T316

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, `docs/bgc_annotate.md` §4.1, §12.2 and §14, and
the files listed under **Files**.

## Decided (the user, 2026-10-20, decision 41)

- "TMbed and DeepTMHMM2 are complementary or generate the same kind of output. If the output of both tools are complementary keep both, else keep just one and choose it by the best cost-benefit."
- The card measures, on the BGC proteins of the host samples (after T316 the run covers BGC proteins only): what each outputs (TM helices, beta strands, signal peptides, re-entrant/interfacial segments, membrane type, topology orientation), agreement per protein and per segment, what one finds that the other does not, run time and peak memory per protein, and licence terms. Starting point, T275 on Af293 chromosome 6's 177 BGC genes: 35 proteins with a TM segment from both, 6 from DeepTMHMM2 only, 1 from TMbed only, the same 22 signal peptides; genome-wide on 1,248 proteins TMbed took 181 min and DeepTMHMM2 132 min (T256). It records the call (both, or the one kept and why) in this card's Outcome and implements it: either TMbed rows in the `localization` annotator, or TMbed out of the default InterProScan member set (T255's `MEMBERS`), docs and tests to match.

## Why this card exists

The genome-wide InterProScan 6.0.3.0 run of BGC Mining (T255, T256) runs TMbed (`interpro/tmbed:1.0.2`, Apache-2.0) as a
deep-learning member of the default set. Spec §4.1 names the sources of `signal_peptide` and `tm_topology` as SignalP 6,
DeepTMHMM2 and Phobius only (decision 40), so neither `interproscan_ingest` (T268, which leaves every localization member
to T275) nor `localization` (T275, which follows §4.1) writes a TMbed row: both count its matches in their summaries
(`NOT_A_LOCALIZATION_SOURCE`). Measured by T275 on Af293 chromosome 6 (`NC_007199.1`, 177 BGC genes): TMbed's 243
locations on the scope's proteins (`Signal_peptide`, `TMhelix_in-to-out`, `TMhelix_out-to-in`, `TMbeta_in-to-out`,
`TMbeta_out-to-in`) give no row, while it is one of the costliest members of the run
(T255/T256: the deep-learning members take hours per thousand proteins on a CPU; TMbed peaked at 7.2 GB in its 8 GB
task, `interproscan.executor_memory_mb`'s docstring). On those 177 genes TMbed and DeepTMHMM2 agree closely: a transmembrane segment
on 35 proteins by both, 6 by DeepTMHMM2 only, 1 by TMbed only; a signal peptide on the same 22 proteins.

## The decision

- **A. Add TMbed as a fourth source of `localization`** (a spec §4.1 change): `signal_peptide` rows for `Signal_peptide`,
  `tm_topology` rows for `TMhelix_*` / `TMbeta_*` (`upstream:tmbed@1.0.2`, E3 like DeepTMHMM2), its tool run, the T275
  tests extended with the fixture's real TMbed matches (they are in `tests/fixtures/annotation/localization/`).
  Reconciliation (T279) then sees two topology predictors that may disagree (7 of the 177 proteins above).
- **B. Drop TMbed from the default InterProScan application set** (a decision 32 amendment, beside decision card T316):
  the run is faster and nothing reads TMbed; the localization evidence is DeepTMHMM2's (and SignalP 6's when installed).
- **C. Keep both as they are** (TMbed runs, counted, no row) until T282's benchmark says whether a second topology
  predictor helps.

Recommendation: decide together with T316; A if the deep-learning members stay in the default set, B if T316 keeps only
DeepTMHMM2.

Files (A): `src/funsuite_bgc_np/bgc_annotate/localization.py` (`MEMBER_SOURCES`), `interproscan_ingest.py`
(`LOCALIZATION_SOURCE_MEMBERS`), `annotation_vocab.yaml` (sources text), `docs/bgc_annotate.md` §4.1 and §14,
`tests/test_annotation_localization.py`. Files (B): `src/funsuite_bgc_np/interproscan.py` (the default set),
`docs/bgc_mining.md`, `config/config.yaml`, tests of T255/T256.

Verify: `python -m pytest -m "not integration" -q && ruff check src workflow tests`; for A, `funsuite bgc-annotate` on
T275's tree (TMbed rows per feature type, the summary's `other_localization_members` empty).

Commit (A): `feat(annotation): read TMbed's signal peptides and topology as localization evidence`

## Outcome

**The call: option B. DeepTMHMM2 is kept; TMbed leaves the member set** (decision 41's rule: the two outputs are not
complementary, so one is kept, chosen by cost-benefit). Measured 2026-10-20 on both tools' own outputs as InterProScan
6.0.3.0 writes them (TMbed 1.0.2, DeepTMHMM2 0.1.0), *A. fumigatus* Af293 chromosome 6 (`NC_007199.1`), no tool run again
for the comparison: T256's genome-wide run (1,248 proteins, 1,245 distinct sequences, 625,234 residues) and T316's run of
the 177 BGC proteins (92,348 residues). Each tool's predictions of those 177 proteins are identical in the two runs
(177 of 177 for TMbed, DeepTMHMM2 and SignalP 6), so every difference below is between the tools, not run-to-run noise.
The one independent arbiter run for the card is DeepLoc 2.1 (Fast, the user's licensed copy) on the 48 genome-wide
proteins where the two tools disagree (97 s; the 177 BGC proteins already had T316's DeepLoc answers).

### "Complementary", defined before the call

A tool complements the other when (K) it reports a kind of output the other has no equivalent for, on at least one
protein, or (C) its own calls that the other lacks (proteins with a transmembrane segment; segments; signal peptides) reach
**5 %** of its calls of that kind **and** most of them are supported by an independent predictor (DeepLoc 2.1's membrane
type "Transmembrane" for a TM protein, SignalP 6 for a signal peptide). Why 5 %: the rows are E3 hints that never decide a
role (spec §5 rule 1); below one call in twenty a tool changes at most one or two of the 36 to 41 TM proteins of a
177-protein BGC scope, which is within what two predictors of one quantity disagree on anyway (the orientation of the
segments both call differs on 2.8 %, the segment count of the proteins both call TM on 18 %). Why the support test: no
experimental topology exists for these proteins, so a call one tool alone makes is information only if a third predictor
backs it. The tools are complementary when each complements the other.

### What each outputs (kinds)

| | TMbed (InterProScan's `PARSE_TMBED`) | DeepTMHMM2 (`PARSE_DEEPTMHMM2`, `--simplify-io`) |
| --- | --- | --- |
| TM helix | `TMhelix_in-to-out`, `TMhelix_out-to-in` (orientation per segment) | `TM_HELIX`, orientation from the `INSIDE` / `OUTSIDE` regions around it |
| TM beta strand | `TMbeta_in-to-out`, `TMbeta_out-to-in` | `TM_BETA` |
| signal peptide | `Signal_peptide` | `SIGNAL_PEPTIDE` |
| re-entrant / interfacial | none | `REENTRANT` (genome-wide 16 on 12 proteins), `INTERFACIAL` (101 on 71) |
| transit peptide | none | `TRANSIT_PEPTIDE` (79 proteins) |
| inside / outside regions | none (implied by the orientation) | `INSIDE` (1,055 on 265), `OUTSIDE` (877 on 265), membrane proteins only |
| membrane type | none (upstream predicts none) | none reaches FunSuite (upstream predicts 17 membrane types; InterProScan's parser drops them) |
| score | none (upstream can write probabilities; InterProScan keeps none) | none |

TMbed has no kind DeepTMHMM2 lacks; DeepTMHMM2 has three TMbed lacks.

### Agreement and what one finds that the other does not

| | genome-wide (1,245 sequences) | the 177 BGC proteins |
| --- | --- | --- |
| proteins with a TM segment: both / DeepTMHMM2 only / TMbed only / neither | 223 / 42 / 2 / 978 | 35 / 6 / 1 / 135 |
| same number of segments, of the proteins both call | 182 of 223 (81.6 %) | 31 of 35 (88.6 %) |
| TM segments: TMbed / DeepTMHMM2 / overlapping one-to-one | 1,473 / 1,551 / 1,450 | 221 / 230 / 219 |
| segments of one tool only: TMbed / DeepTMHMM2 | 23 (1.6 %) / 101 (6.5 %) | 2 (0.9 %) / 11 (4.8 %) |
| same orientation, of the overlapping segments | 1,409 of 1,450 (97.2 %) | 216 of 219 |
| median boundary difference (start / end) | 2 / 1 residues | 2 / 1 |
| beta strands | the same 19 of the one barrel (AFUA_6G05110, Tom40/porin); TMbed adds 2 lone strands on AFUA_6G04470 | none |
| signal peptides: both / TMbed only / DeepTMHMM2 only | 100 / 4 / 0 (SignalP 6: 96, 92 of them shared by all three) | 22 / 0 / 0 (SignalP 6 calls 19 of them and 2 others) |

- **TMbed's own calls** (complement test C for TMbed): TM proteins 2 of 225 (0.9 %), neither supported: AFUA_6G00480
  (one 12-residue helix at residues 1-12 of a 107-residue protein) and AFUA_6G04470 (two lone 5- and 6-residue beta
  strands, which cannot make a barrel), both DeepLoc "Soluble" (the BGC set's one TMbed-only protein is AFUA_6G00480);
  segments 23 of 1,473 (1.6 %; one over a DeepTMHMM2 re-entrant region, one over an interfacial helix); signal
  peptides 4 of 104 (3.8 %): three are residues 1-5 in front of an N-terminal helix (AFUA_6G00196, AFUA_6G08030,
  AFUA_6G10030; SignalP 6 calls none), one (AFUA_6G00570, 1-21) SignalP 6 also calls (1-19). Under 5 % on every count and
  not supported: **TMbed does not complement DeepTMHMM2.**
- **DeepTMHMM2's own calls**: TM proteins 42 of 265 (15.8 %), 32 of them DeepLoc "Transmembrane" (76 %; BGC set 6 of 41,
  5 supported: AFUA_6G08460 P450, AFUA_6G13970 FAD-binding, AFUA_6G14040 glycosyltransferase, AFUA_6G14050 FAD oxidase,
  AFUA_6G09700; AFUA_6G03500 is Soluble). They are mostly single anchors near a terminus that TMbed misses: the
  ER-anchored cytochromes P450 (AFUA_6G03090, AFUA_6G08460, AFUA_6G14360), FAD monooxygenases with a C-terminal anchor,
  type II glycosyltransferases and mannosidases (GH47, Alg14, DXD), mitochondrial proteins with a transit peptide. Its 101
  own segments include helices split in two around one residue (39 such pairs genome-wide; 6 of the 42 proteins have only
  split pairs, 3 of them supported). Over 5 % and supported, plus three kinds: **DeepTMHMM2 complements TMbed.**
- Calibration of the arbiter on the BGC set: DeepLoc 2.1 says "Transmembrane" for 35 of the 35 proteins both tools call
  TM and for 1 of the 135 neither calls.

So the outputs are not complementary: TMbed's is, to within 1-4 % of unsupported calls, a subset of DeepTMHMM2's.

### Cost

| | TMbed | DeepTMHMM2 |
| --- | ---: | ---: |
| genome-wide task time (T256, `--cpus 4`, 13 chunks each) | 180.9 min (8.70 s/protein) | 132.0 min (6.35 s/protein) |
| genome-wide CPU time | 699 CPU-min | 501 CPU-min |
| BGC run task time (T316, 10 CPUs, 2 chunks each) | 23.8 min (8.08 s/protein) | 16.0 min (5.42 s/protein) |
| BGC run CPU time | 219 CPU-min | 122 CPU-min |
| peak memory of one task (genome / BGC) | 7.73 / 7.75 GB | 7.41 / 6.99 GB |
| image: pulled / on disk / pull time (T255) | 6.03 GB / 16.5 GB / 555 s | 6.05 GB / 16.7 GB / 579 s |
| licence | Apache-2.0 (GitHub API `BernhoferM/TMbed` `spdx_id`, read 2026-10-20; ProtTrans encoder repository MIT) | "free for academic use. Please inquire for commercial licensing." (README, read 2026-10-20; no LICENSE file) |

(Task times from the runs' Nextflow traces; T256's TMbed chunk 1 less the 103 min the run was paused. Docker Desktop VM of
8.3 GB, images linux/amd64 under emulation.) TMbed costs 1.4-1.5 times DeepTMHMM2's time and 1.4-1.8 times its CPU, for
fewer kinds and no supported call DeepTMHMM2 lacks. The licence is the one point in TMbed's favour: decision 40 admitted
DeepTMHMM2 into the default set with that licence flagged for decision 13's AGPL review; if that review excludes an
academic-only member, TMbed is the licence-clean replacement and the tables above are what it would lose (three kinds and
32 supported TM proteins genome-wide).

### What was implemented (option B)

- `interproscan.py`: TMbed is no `Member` (`MEMBERS`, `DEFAULT_APPLICATIONS`: the 19 free members FunSuite runs) and is
  in `NOT_OFFERED` with the reason, so every run record and install record lists it as "not run by FunSuite" with why;
  its image digest is no longer pinned and setup no longer pulls it (an image a host pulled stays; nothing is deleted);
  `--applications TMbed` (`funsuite interproscan`) is refused at the pre-flight with that reason (`interproscan_data_problems`
  now tells an application FunSuite does not run from an unknown name). `LARGEST_TASK_MEMORY_MB` (8 GB) is DeepTMHMM2's
  `mem_high`, unchanged.
- An install set up before T329 keeps working: its record lists TMbed, which no run asks for, so the pre-flight is
  ready (verified on the author's install, below); `interproscan_install_problems` sees the record differ from the set, so
  the next `funsuite setup --tools interproscan` rewrites it (the clone, data and images are kept: no download, no pull).
- Stale rows are impossible: `interproscan_ingest`'s cache key holds the members asked for and their images, so a chunk
  made with TMbed is never served (a test runs a chunk with TMbed, then without: another key, InterProScan again, no
  TMbed match in the run of the scope). A tree annotated before T329 runs InterProScan once more on every protein (about
  59 min of tasks on the 177 BGC proteins). TMbed gave no row before, so no evidence table changes.
- The readers keep `tmbed` in `MEMBER_USES` (a localization member, like DeepTMHMM 1.0 and SignalP-Prok): a TMbed match
  in a JSON (a run made before T329) is counted, never a `domain` or localization row. `localization`'s
  `other_localization_members` is empty in a run now.
- Tests: `tests/annotation_interproscan_testkit.py`'s stand-in InterProScan serves only the matches of the members a run
  asks for, as InterProScan does (its source runs were made before T329 and hold TMbed's matches; `serve_unasked` for the
  tests of a JSON that holds a member not asked for). Tests updated or added in `test_interproscan.py` (the set, the
  refusal, the images, the not-run reason, an install from before T329), `test_annotation_interproscan.py` (asked
  members, the run's record, the summary, the cache key) and `test_annotation_localization.py` (TMbed not run; a TMbed
  match in a JSON counted without a row), plus two test rows that named TMbed as a current member
  (`test_workflow_patterns.py`, `test_cassis.py`).
- Docs: `docs/bgc_annotate.md` §4.1, §9, §12.1, §12.2, §12.6, §12.8, §14.1, §14.5, §14.7 and the new §14.8 (this
  measurement, short); `docs/bgc_mining.md` §2.1.1 / §2.1.2; `docs/third_party_licenses.md` (TMbed moved to the members
  FunSuite does not run, licence recorded); `docs/data_dictionary.md` (`other_localization_members`); `README.md`;
  `CLAUDE.md`; `NOTICE`; the localization fixture's README; the CLI help and the InterProScan adapter's docstring.

### Verified

- `python -m pytest -m "not integration" -q` (root env, `PYTHONPATH` the branch): 4,507 passed, 66 deselected, 533
  subtests; `ruff check src workflow tests`: 0 findings; `uvx snakefmt==2.0.3 --check workflow Snakefile`: 8 files
  unchanged; `snakemake -n --configfile .tests/integration/config/config.yaml`: the DAG builds (dry run).
- Live, branch code, the author's install (`third_party/interproscan-6.0.3.0`, whose record, written by T293's setup,
  lists TMbed): `check_tool_health("interproscan")` ready, no error; `interproscan_install_problems` names the record's
  extra TMbed (the next `funsuite setup --tools interproscan` rewrites it); the command of a run asks for 20 members
  (19 free + SignalP-Euk), no TMbed, and 13 images. `funsuite interproscan --applications Pfam,TMbed` is refused at the
  pre-flight with the reason. `funsuite interproscan --applications Pfam,DeepTMHMM2` on three Af293 proteins
  (AFUA_6G13780, AFUA_6G14060, AFUA_6G08480; a three-CDS GenBank in the scratchpad) ran for real in 228 s (Docker
  Desktop): 50 matches, the record's `members.not_run.TMbed` the reason, DeepTMHMM2's segments identical to T256's for
  the three proteins.
- Not run: a full BGC Annotate run with InterProScan after the change (about 59 min of tasks on the 177 BGC proteins;
  the command differs from T316's only by the member list, which the unit tests and the live run above cover); no
  `funsuite setup` (the protocol forbids it): the user's install record still lists TMbed until they rerun setup, which
  no run needs. The `interpro/tmbed:1.0.2` image (16.5 GB) stays in Docker; `docker image rm interpro/tmbed:1.0.2`
  frees it if the user wants the space (not done here).
