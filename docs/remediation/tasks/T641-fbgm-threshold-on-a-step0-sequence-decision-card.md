# T641 · f-BGM on a Step 0 sequence: the relative top-1% threshold calls near-zero single genes as BGCs (decision card)

**Status:** todo (decision needed: D1–D3 below; scientific; blocker for BGC counts of the curated run; proposed by Claude Science 2026-11-01 against `main` `2bfe90fe` (2026-11-01 04:26 CET))

**Feature:** BGC Mining · f-BGM (`fbgm.py`, `defaults.TOOL_DEFAULTS["fbgm"]`)

FunSuite runs f-BGM with `pred_score_top_ratio = 0.01` and no `pred_score_threshold` (`defaults.py`; `fbgm.py` lines 790 and 903-904; the run manifest of SSB000756.1 records the same). Upstream then sets the threshold to the 0.99 quantile of **the input's own** peptide scores (`third_party/fbgm/source/src/model/fbgm/bgc_prediction.py:53`, `np.quantile(l_all_pred_score, 1 - pred_score_top_ratio)`). On a whole genome that is a high bar. On a Starship of 35 genes it sits at the highest-scoring gene, whatever its absolute score. Upstream's README shows the option on whole genomes (`--pred_score_top_ratio 0.05`). Starships are transposons, rich in mobile-element genes.

## Evidence

- SSB000756.1 (run at `main` `2bfe90fe` (2026-11-01 04:26 CET)): the only BGC is f-BGM's `BGC_1` at 19,996-20,978. It is one peptide, g00090, with Pfam `HTH_32`, `HTH_33`, `DDE_3` (a DDE transposase), no putative core enzyme, and confidence mean = max = 0.0006. Consolidation made it `BGC_001_SSB000756.1` (tier Low), counted in `genome_summary.tsv` (`bgcs = 1`).
- SSB000352.1 (earlier code): the only BGC is f-BGM's one-peptide call on g00500, at 93,196-94,068, with Pfam `Ank_2`, `Ank_4`, `Ank_5`, `Ank_3`, `Ank` (ankyrin repeats), no core enzyme, and confidence 0.0022. Consolidation made it `BGC_001_SSB000352.1` (Other, Low).
- SSB000029.1 and SSB000034.1: f-BGM called no BGC.

## Decision

**D1 · What changes.**

- **A (recommended):** for Step 0 inputs only, f-BGM runs with an absolute `--pred_score_threshold` (`TOOL_DEFAULTS["fbgm"]["pred_score_threshold_step0"]`, a versioned policy constant) instead of the top ratio. A peptide score does not depend on the input's size, so an absolute bar treats a 35-gene Starship and a 700 kb one alike. Genome inputs keep `pred_score_top_ratio = 0.01`.
- **B:** f-BGM is unchanged, and consolidation keeps a single-detector f-BGM prediction with no putative core enzyme and maximum confidence below a floor as evidence only, not as a BGC.
- **C:** both A and B.
- **D:** no change; downstream summaries filter such calls. Not recommended, because the outputs and the web would still report the BGC.

**D2 · Where the value comes from (no value is proposed here).**

- **A (recommended): calibrate on whole reference genomes.**
  - On whole-genome f-BGM runs with `pred_score_top_ratio = 0.01`, record the effective threshold of each genome (the 0.99 quantile of its peptide scores, readable from f-BGM's per-peptide output).
  - Genomes: Af293 GCF_000002655.1 plus the benchmark genomes resolved on 2026-10-23 (A. nidulans FGSC A4 GCF_000011425.1, A. terreus NIH2624 GCF_000149615.1, P. rubens Wisconsin GCF_028828025.1, F. graminearum PH-1 GCF_000240135.3, B. cinerea B05.10 GCF_000143535.2).
  - Set the Step 0 threshold to the lowest of these effective thresholds (the most permissive genome-level bar), recorded with the genomes and the f-BGM commit.
  - Check that the characterised Af293 clusters f-BGM calls at `top_ratio 0.01` are still called at that value.
- **B:** a value from the f-BGM publication, if it states one (verify and cite).

**D3 · Scope.**

- **A (recommended):** Step 0 inputs only.
- **B:** every input. This changes genome runs and needs its own re-measurement.

## Task (after the decision)

1. Implement D1 in `fbgm.py` (the Step 0 path chooses the absolute threshold) and/or in consolidation (D1 = B/C), recording `pred_score_threshold` or the floor, and its policy version, in the f-BGM manifest and `metadata`.
2. Run the D2 calibration (integration; whole-genome f-BGM runs are about 40 min each, run by the user). Record the per-genome effective thresholds, the chosen value and the Af293 check in `docs/bgc_mining.md` and in the Outcome.
3. Tests (unit tier, recorded f-BGM outputs): a Step 0 input with scores all below the value gives no f-BGM BGC, so the whole-sequence BGC rule (T589) applies. A score above it gives a call. A genome input still uses the top ratio.

## Files

`src/funsuite_bgc_np/fbgm.py`, `src/funsuite_bgc_np/defaults.py`, `src/funsuite_bgc_np/consolidation/` (for D1 = B/C), `tests/test_fbgm*.py`, `docs/bgc_mining.md`.

## Acceptance

Re-consolidated copies (no other tool re-run) give:

- **SSB000756.1:** no f-BGM BGC; the whole-sequence BGC applies.
- **SSB000352.1:** no f-BGM BGC.
- **SSB000034.1:** unchanged.

The Af293 check is recorded.

Verify: `python -m pytest -m "not integration" -q`; `ruff check src workflow tests`.

## Outcome

(Written by the implementer: what was built, the tests, the live check on a copy, what was not done.)
