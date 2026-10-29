# T543 · Step 0 predictors, the default strategy, ANNEVO's licence, hardware and threads (decision card)

**Status:** todo (decided 2026-10-29: D1 = all five in the default; D2 = the combined default (T561); D3 = default install with notice; D4 = A; D5 = A)

**Feature:** Step 0 · Gene Prediction · gene prediction pack 2026-10-29 · blocks T548–T550, T555–T557, T559

This is a decision card. Nothing in it is decided until the user answers. The orchestrator records the answer in a `## Decided`
section of this file (date, the user's words, the option per item), sets the `**Status:**` line to `todo (decided <date>: …)` and
adds the board decision to `docs/remediation/README.md`. A decision card changes no code.

## Decided (the user, 2026-10-29)

The user's words: "all as default, including miniprot and metaeuk".

- **D1 = C, extended.** All five predictors are wrapped, and all five run in the default strategy:
  - geneML 1.3.2, Tiberius v2.0.9, ANNEVO v2.3.2, Vipsania 1.1.0 and Helixer v0.3.7 (+ HelixerPost v0.3.0);
  - miniprot 0.18-r281 and MetaEuk 7-bba0d80 also run by default, as protein evidence (T545, T561).
- **D2 = C.** The default is the combined strategy `combined`, defined in T561. There is no provisional single-predictor
  default, and T560 (default switch after benchmark v2) is withdrawn.
- **D3: ANNEVO in the default**, a new option that follows from the answer. Licence handling uses the KOfam pattern
  (decision 61):
  - `funsuite setup` installs ANNEVO by default, and prints the licence's grant sentence before the download;
  - users outside the grant (academic institutions and non-profit organisations) opt out with
    `funsuite setup --skip annevo`;
  - `combined` then runs without ANNEVO and records the absent member in the report. An opted-out member is not a failure;
  - FunSuite never redistributes ANNEVO (it is cloned from upstream at the pinned commit).
- **D4, D5:** the answer did not comment on them, so they are recorded as **A**: CPU only; all cores, with thread-count
  invariance tested. The user can reopen them.

**Consequences, from measurements** (Claude Science, 2026-10-25/26; sequential runs on the 10-core Mac):

- the five predictors took 324.8 s wall in total for one 81,849-bp Starship, and 1,157.7 s for a 1,058,974-bp batch
  (ANNEVO under the sandbox shim, not representative);
- peak RSS reached 13.9 GB (Vipsania, benchmark v1). Step 0 therefore runs its tools one after the other and needs a
  machine with 16 GB of RAM or more. Its `mem_mb` resource says so (T552).

## Why this card exists

Which predictors Step 0 wraps, and which one runs by default, decides gene completeness for every downstream step. A missed
core gene cannot be recovered by BGC Mining. Claude Science benchmarked five ab initio predictors on Starships
(2026-10-26). An evidence-weighted combination has not been measured.

## Evidence

**Starship benchmark v1** (Claude Science, 2026-10-26).

- **Data:** truth set v3, 108 independent Starship loci on 153 Starships and 55 reference assemblies. The reference
  annotation is RefSeq/GenBank lifted to the Starship: 43 of the 55 assemblies are submitter models propagated by NCBI, and
  12 are GCA submitter annotation.
- **Scoring:** gene-level F1 in gffcompare semantics on CDS, with 95% bootstrap CIs over loci, and the missed-gene rate on
  1,999 gene-level genes.

| Predictor (version) | Gene F1 [95% CI] | Missed genes | CPU-s/Mb | Peak RSS |
| --- | --- | --- | --- | --- |
| Tiberius v2.0.9 (`fungi`) | 0.421 [0.383–0.457] | 17.8% (356/1,999) | 328.99 | 10.3 GB |
| ANNEVO v2.3.2 (`Fungi`) | 0.413 [0.377–0.445] | 19.2% (384/1,999) | 579.97 (under a sandbox shim; not representative) | 7.7 GB |
| geneML 1.3.1 (per ship) | 0.388 [0.353–0.421] | 6.9% (137/1,999) | 287.65 | 2.5 GB |
| Vipsania 1.1.0 (`fh1kg88z`, pretrained) | 0.390 [0.353–0.426] | 13.4% (267/1,999) | 2,777.43 | 13.9 GB |
| Helixer v0.3.7 (`fungi_v0.3_a_0100`) | 0.232 [0.204–0.258] | 13.8% (275/1,999) | 124.68 | 6.2 GB |

- **Paired differences.**
  - Tiberius − ANNEVO = +0.009 [-0.004, +0.021], p = 0.186.
  - On the 62 loci held out from Tiberius' training: Tiberius − ANNEVO = +0.002 [-0.013, +0.016], and Tiberius − geneML
    (pooled) = +0.022 [+0.001, +0.044].
  - 50 of the 55 hosts are in at least one predictor's training or validation data. ANNEVO's list is not public.
- **Combination.**
  - EVidenceModeler 2.1.0 with equal weights and no evidence missed 13.7% (Tiberius + ANNEVO + geneML): no gain over
    geneML alone.
  - Descriptive unions miss 6.1% (Tiberius + ANNEVO + geneML) and 4.3% (all five).
- **Captain (YR) completeness:** 0.67–0.71 for every tool, with overlapping CIs.
- **geneML 1.3.2** (PyPI and GitHub, 2026-10-27): the release notes list only a fix to float parsing of `--min-gene-score`.

**ANNEVO Non-Commercial License v1.0** (read at tag v2.3.2).

- The grant goes "to academic institutions and non-profit organizations", to "use, copy, and modify" for non-commercial
  research.
- Commercial use needs a separate licence.
- Redistributions must keep the licence file.

**Precedents for restricted licences.**

- KOfam (KEGG terms): a default download, with the notice printed before it (decision 61).
- SignalP 6 and DeepLoc 2.1: installed from the user's own copy (decision 40).
- The package is AGPL-3.0-or-later (decision 13), with a pre-release licence review still open.

## Options (as offered on 2026-10-29; the Decided section above records the answer)

**D1 · Predictors wrapped.**

- **A (recommended):**
  - geneML 1.3.2 and Tiberius v2.0.9 as the core;
  - Vipsania 1.1.0 and Helixer v0.3.7 as opt-in predictors, available to the rescue pool of the combination strategies
    (T559);
  - ANNEVO according to D3.
- B: geneML and Tiberius only.
- C: all five as equals.

**D2 · Default strategy until benchmark v2** (provisional; T560 replaces it).

- **A (recommended): `geneml`.** geneML misses 2–3× fewer genes (6.9–7.3%) than Tiberius (17.8%) or ANNEVO (19.2%), at a
  precision cost (gene-level precision 0.312–0.318 vs 0.394). For BGC mining a missed gene is unrecoverable, while an extra
  gene is filtered by the detectors.

  This rationale is a judgement, not a measurement. The report labels the default "provisional (benchmark v2 pending)".
- B: `tiberius`, for the best structure F1 (0.421) with more missed genes.
- C: a combination from day one. Unmeasured; equal-weight EVM measured no gain.

**D3 · ANNEVO.**

- **A (recommended):**
  - an opt-in predictor, installed only when named (`funsuite setup --tools annevo`), with the licence's grant sentence
    printed first (the KOfam pattern);
  - never part of a default strategy (a test asserts it);
  - listed in `NOTICE` and `docs/third_party_licenses.md`.

  Its structure F1 is tied with Tiberius, which is MIT-licensed.
- B: installed from the user's own copy (the SignalP pattern).
- C: not wrapped.

**D4 · Hardware.**

- **A (recommended):** CPU only. A Metal GPU (Helixer, TensorFlow-based tools) only after an identity test on the regression
  fixtures shows the same models as the CPU run.
- B: allow Metal where documented.

**D5 · Threads** (decision 17: use every core).

- **A (recommended):** each predictor takes the step's cores, but results must not change with the thread count. Every
  adapter tests 1 vs N threads for identical models. A tool that fails the test gets a fixed thread count, recorded in the
  report.
- B: always single-threaded.

## Task

1. `## Decided` is written (2026-10-29).
2. T548–T550 and T555–T557 follow D1, D3, D4 and D5.
3. T552 and T559 make `combined` the config default.
