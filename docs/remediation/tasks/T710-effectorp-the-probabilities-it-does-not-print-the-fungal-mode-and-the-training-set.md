# T710 · EffectorP: the probabilities its table does not print, the fungal mode, and the training set for T688's overlap

**Status:** todo (split from T682, 2026-11-05; no board row)

**Feature:** BGC Annotate (Step 2) · virulence submodule · annotator `effector_predict` (T682)

T682 built the annotator on upstream's own table. Three things it could not settle belong to the calibration (T688) and need either a decision or a small extension.

## 1. The probability of a class EffectorP does not call is not printed

`EffectorP.py -o` prints a class's probability only when it reaches the call threshold of 0.5 (`functions.short_output_file`); a protein under it in a class has `-`, and a non-effector prints the lower of its two non-effector probabilities. T682 therefore records `null` ("not printed by EffectorP"), never 0 and never its own arithmetic. For ranking and for T688's constants (the review: "ranking beats thresholding") the sub-threshold values would help. Upstream's own `functions.get_effector_predictions(ids, seqs, threshold, votes_cyto, votes_apo)` returns every protein's two probabilities when called with threshold 0.0, so a batch driver in `funsuite-effectorp` could import `functions` (as the PARAS, HIT-EC and NP-Classifier drivers import their upstream) and orchestrate the same calls as `EffectorP.py` (about 20 lines) without re-implementing any arithmetic. Decide: keep the table-only reading (current), or add the driver and verify it against the CLI on `Effectors.fasta` and on a few hundred proteins.

## 2. Fungal mode

`EffectorP.py -f` runs the cytoplasmic ensemble trained on fungal effectors only (the repository's `TrainingData_CytoplasmicFungiOnly_*` models). The paper's abstract gives the 3 % and 8 % rates for the default models on fungal and oomycete secretomes and no rate for `-f`, so T682 runs the default mode (`TOOL_DEFAULTS["effectorp"]["fungal_mode"]` false, in the cache key and in every row's `mode`). T688 should run both modes on the held-out Pezizomycotina set and say which one the plant track keeps; the full text of Sperschneider & Dodds 2022 (MPMI 35:146-156) was not available to read for this card.

## 3. The training set, for the overlap T688 must measure

Every row says `training_overlap_unmeasured: true`. The repository holds EffectorP's training sets (`TrainingData_*/*.arff`, `*.txt`, `NEGATIVE_TRAININGSET_*.fasta`, about 27 MB) and `funsuite setup --tools effectorp` keeps none of it. T688 needs the positive sequences to remove from its evaluation set the proteins EffectorP was trained on (and their close homologues, as T441 does for the reference databases). Decide where they are kept (a second pinned asset, or read once by a maintainer script that writes a small table of accessions and sha256 into `resources/`).
