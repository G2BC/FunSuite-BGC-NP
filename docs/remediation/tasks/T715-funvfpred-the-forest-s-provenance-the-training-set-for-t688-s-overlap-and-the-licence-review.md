# T715 · FunVFPred: the forest's provenance, the training set for T688's overlap, and the licence review

**Status:** todo (split from T683, 2026-11-05; no board row)

**Feature:** BGC Annotate (Step 2) · virulence submodule · annotator `funvfpred` (T683)

T683 built the annotator on upstream's own feature functions and the forest its authors publish. Three things it could not settle belong to the calibration (T688), to the PI's licence review (decision 13) and to a choice only the PI can make.

## 1. The forest is a pickle with no licence of its own

The repository `ekjotkaurm/FunVFPred` (MIT) publishes no weights: `predict_virulence.py` loads a `rf_model.joblib` that is not in it. The authors publish that file (1,343,417 bytes, scikit-learn 1.6.1) only in a second repository, `ekjotkaurm/FunVFPred-GUI`, which states no licence (the GitHub API reports none). T683 downloads it at setup, pinned by size and sha256, never redistributes it, prints a notice first and records the situation in `NOTICE` and `docs/third_party_licenses.md`. The PI decides (decision 13):

* **A.** keep the authors' file (current): fastest, and it is the model the paper evaluates (T683 reproduced the paper's Table 2 headline from it: validation accuracy 0.7742, MCC 0.5510);
* **B.** retrain the forest from the repository's own MIT-licensed feature matrix (`FILES/merged_AAC_DDE_UNIREP.csv.gz`, 14.6 MB, 1,232 proteins) with the repository's script (`Classifier/RF_AAC_DDE_UNIREP.py`: 100 trees, seed 42, the authors' 70 / 20 / 10 split), recorded as a FunSuite training (`method` `funsuite-heuristic:...`), not as upstream's answer. T683 measured that a forest retrained from the training split agrees with the shipped one on 90.2 % of the test and 91.9 % of the validation rows, so B is not the same model; it would replace the paper's numbers with FunSuite's own.
* **C.** ask the authors for a licence statement for the file (an issue on `FunVFPred-GUI`), and keep A meanwhile.

## 2. The training set, for the overlap T688 must measure

Every row says `training_overlap_unmeasured: true` and `correlated_with: [phibase, ...]`. The repository holds the training sequences (`DATA/input.fasta`, 710 KB, the 616 positives and 616 balanced negatives; `DATA/labels.csv`) and the feature matrix; `funsuite setup --tools funvfpred` keeps neither. The shipped forest was trained on the 862 rows of the authors' training split (reproduced with their `split_aac.py` and seed 42; T683 Outcome), so the proteins of the 370 test and validation rows are held out of it and the proteins of the 862 are not. T688's measurement 3 (FunVFPred on the *A. fumigatus* slice of PHI-base 4.19 against its 67 tested negatives) must remove from its evaluation set every protein FunVFPred was trained on **and their close homologues** (as T441 does for the reference databases), and must not reuse the paper's own *A. fumigatus* set (73 virulent and 73 non-virulent proteins), which was drawn from PHI-base, Victors and DFVF too. Decide where the training accessions are kept: a second pinned asset (the FASTA and the labels, 0.7 MB), or a table of accessions and sha256 written once by a maintainer script into `resources/`.

## 3. Throughput

About 7 ms a residue on one CPU, from the sequential UniRep recurrence (3 threads gave 1.7 times the speed of 1, so chunks run side by side). A genome-wide scope (a Step 0 input with thousands of genes) is hours of CPU. Upstream calls its UniRep function one protein at a time; batching padded sequences would be faster and would change the numerics (the mean embedding includes the padding unless masked), so T683 did not do it. If the cost matters, measure the batched variant against the 8e-7 agreement T683 holds, before adopting it.

## Decided

The user, 2026-11-05 (board decision 81), on item 1: **A and B, with B as the default.** Keep the authors' file, and retrain a forest from
the repository's own MIT-licensed feature matrix with its own script; **a run uses the retrained forest**, so the default model is
licence-clean, while the authors' file stays installed and setup records whether the two agree on the held-out proteins. Option C (ask the
authors for a licence statement) is put to them as well and changes nothing meanwhile.

## Not in this card

FungalRV (2011, adhesins) stays the pack's conditional follow-up; its distribution and licence must be verified from a primary source first, and its output would be labelled `adhesin`, never `effector`.
