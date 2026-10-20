# T329 · Annotation: TMbed's predictions give no row anywhere: add TMbed as a localization source, or drop it from the default InterProScan set (decision card)

**Status:** todo (decided 2026-10-20, decision 41: measure TMbed against DeepTMHMM2; keep both if complementary, else keep the one with the better cost-benefit)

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
