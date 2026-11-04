# T647 · f-BGM: a calibrated absolute prediction-score threshold for Step 0 inputs (follow-up of T641; needs the user's approval of the compute)

**Status:** todo (blocked on the user's approval of about 5 h of compute for Af293 alone and about 30 h for the six genomes; follow-up of T641, whose decision of 2026-11-01 was "Rule now, calibrate later"; written 2026-11-01)

**Feature:** BGC Mining · f-BGM (`fbgm.py`, `defaults.TOOL_DEFAULTS["fbgm"]`, `consolidation/fbgm_evidence.py`)

## Why

FunSuite runs f-BGM with `pred_score_top_ratio = 0.01` and no `pred_score_threshold` (`defaults.py`; `fbgm.py`). Upstream then sets the threshold to the 0.99 quantile of the peptide scores **of the input itself** (`third_party/fbgm/source/src/model/fbgm/bgc_prediction.py:53`, `np.quantile(l_all_pred_score, 1 - pred_score_top_ratio)`). On a Starship of a few dozen genes that bar sits at the highest-scoring gene, whatever its absolute score: SSB000756.1's call was one DDE transposase peptide at confidence 0.0006, SSB000352.1's one ankyrin-repeat peptide at 0.0022.

T641 (the user's decision of 2026-11-01) removed both cases for Step 0 inputs with a **rule that needs no number**: an f-BGM call that no other detector supports and that holds no putative core enzyme is kept as evidence (`metadata.fbgm_evidence_only`), not made a BGC. It does not touch f-BGM's threshold and has no confidence floor, so a call with a core enzyme at confidence 0.0006 is still a BGC. This card is the calibrated threshold the pack's D1 = A / D2 = A proposed.

## Decision this card carries (after the user approves the compute)

**D1 · Which bar.** For Step 0 inputs only, f-BGM runs with an absolute `--pred_score_threshold` (`TOOL_DEFAULTS["fbgm"]["pred_score_threshold_step0"]`, a versioned policy constant) instead of the top ratio. A peptide score does not depend on the input's size, so an absolute bar treats a 35-gene Starship and a 700 kb one alike. Genome inputs keep `pred_score_top_ratio = 0.01`.

**D2 · Where the value comes from.** Calibrate on whole reference genomes: on whole-genome f-BGM runs with `pred_score_top_ratio 0.01`, record the effective threshold of each genome (the 0.99 quantile of its peptide scores) and set the Step 0 value to the lowest of them (the most permissive genome-level bar), recorded with the genomes and the f-BGM commit.

**D3 · What happens to T641's rule.** Whether the evidence-only rule stays beside the threshold (a call above the bar with no core enzyme and no other detector would still be evidence), or is retired once the threshold removes the same cases. Decide from the measurements below.

## Task

1. **Runs (the compute the user approves).** Whole-genome f-BGM runs with `--pred_score_top_ratio 0.01`, one per genome: *A. fumigatus* Af293 GCF_000002655.1 plus the benchmark genomes resolved on 2026-10-23: *A. nidulans* FGSC A4 GCF_000011425.1, *A. terreus* NIH2624 GCF_000149615.1, *P. rubens* Wisconsin GCF_028828025.1, *F. graminearum* PH-1 GCF_000240135.3, *B. cinerea* B05.10 GCF_000143535.2. Cost measured on 2026-09-30: 37.8 min for 1,248 proteins on 10 cores (NC_007199.1), so about 5 h for Af293's 9,823 proteins and about 30 h for the six genomes. At most 4 CPUs per run unless the user says otherwise (AGENTS.md "Fast & Cheap Tests Rule"); keep every run's kept output (the runs are the evidence).
2. **Read the thresholds without a new run.** f-BGM keeps per-contig `genome_mining_result/<contig>.csv` files whose `pred_score` columns are the peptide scores; the effective threshold of a genome is the 0.99 quantile of all of them (upstream `bgc_prediction.py` takes exactly that), recomputed by a maintainer script from the kept files and recorded per genome with the f-BGM commit `1d5430b` and the run directories. No new model run is needed once the genomes' runs exist.
3. **Check Af293.** The characterised Af293 clusters f-BGM calls at `top_ratio 0.01` are still called at the chosen absolute value (list them from the kept run; the gliotoxin, fumitremorgin and fumagillin / pseurotin clusters at least).
4. **Implement** in `fbgm.py` (the Step 0 path passes `--pred_score_threshold`; the genome path is unchanged), `defaults.py` (the constant and its version), the f-BGM manifest (the threshold used and its policy version) and `docs/bgc_mining.md` §4.2.5; extend `tests/test_fbgm*.py` with recorded f-BGM outputs: a Step 0 input with every score below the value gives no f-BGM call (so T589's whole-sequence BGC applies), a score above it gives a call, a genome input still uses the top ratio. Record the per-genome thresholds, the chosen value and the Af293 check in the Outcome.
5. **Decide D3** from the measurements and write it in the Outcome.

## Files

`src/funsuite_bgc_np/fbgm.py`, `src/funsuite_bgc_np/defaults.py`, `src/funsuite_bgc_np/consolidation/fbgm_evidence.py` (D3), `tests/test_fbgm*.py`, `docs/bgc_mining.md`, a maintainer script under `tests/benchmark/` for the per-genome thresholds.

## Acceptance

The six per-genome effective thresholds and the chosen Step 0 value are recorded with the f-BGM commit; the Af293 check passes; a Step 0 input with scores all below the value gives no f-BGM call and one above gives one; a genome input is byte for byte what it was.

Verify: `python -m pytest -m "not integration" -q`; `ruff check src workflow tests`.

## Outcome

(Written by the implementer.)

## Board review (2026-11-04)

Unchanged: `pred_score_threshold` is None. T641 removed the lone-peptide case; a call holding a core enzyme at a low confidence still becomes a BGC. f-BGM runs on every Starship of the batch. Check first whether kept f-BGM per-contig outputs exist (the card's step 2 reads thresholds from them without new runs).
