# T92 · Riedling et al. 2024 fungal bioactivity model (Step 4)

Phase 3 · effort L · depends on: T02, T04, T45 (antiSMASH region GenBank parsing) · spec: requested by the user on 2026-09-28 (replaces part of T53)

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, and the files listed under **Files**. Do not read the audit report or other task files.

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, and the files the card lists. Do **not** read the audit report, its journals, or other task files. If the card says "spec: C1.3", the task file already embeds that paragraph.
2. Budget: one task = one branch = one commit. A card lists at most ~10 files; if the work grows beyond that, stop, split the remainder into a new card in `docs/remediation/tasks/`, and commit what is done and green.
3. Rules that apply to every card: never reimplement a wrapped tool's algorithm; a missing binary/package/weight is a loud preflight failure; any value not produced by upstream carries `method: funsuite-heuristic:<name>` (T01) or is `null`; anything marked *unverified* in the card is verified against the named upstream source (fetch it) before it is coded, never guessed; a wrapper that cannot run on this host is marked unverified in its docstring and README.
4. Every task ends with: its `Verify` commands run and their output reported honestly; docs touched in the card updated; the Conventional-Commits message printed (commit only when asked); the task's checkbox ticked in `docs/remediation/README.md`.
5. Statuses in `docs/remediation/README.md`: `todo` / `in-progress (branch)` / `done (commit)` / `blocked (why)`.

Dependencies are minimal by design: Phase 1 cards unblock everything; Phase 2 cards (relabel/delete) need only T01; Phase 3 wrappers need T01–T04 and, where noted, T06/T34.

## Standing rules

never reimplement a wrapped tool's core algorithm; a missing binary/package/weight is a loud preflight failure, never a silent fallback; any value not produced by the upstream tool says so in its `method`/provenance field; a wrapper that cannot be exercised on this host is marked **unverified pending an environment where the real tool is present**. Efforts: S < 1 day, M 1–3 days, L 3–7 days, XL > 1 week.

## Background (checked against the upstream sources on 2026-09-28)

**What it is.** Riedling O, Walker AS, Rokas A. "Predicting fungal secondary metabolite activity from biosynthetic gene cluster data using machine learning." *Microbiol Spectr* 2024; 12(2): e03400-23. DOI 10.1128/spectrum.03400-23 (PMC10846162; article CC BY 4.0). It adapts Walker & Clardy's bacterial model (2021, *J Chem Inf Model*, DOI 10.1021/acs.jcim.0c01304) to fungal BGCs.
- **Predicts**, per BGC, three binary activities: antibacterial, antifungal, cytotoxic/antitumor. Each has three scikit-learn classifiers: SVC (SVM), SGDClassifier (logistic regression) and extra-trees random forest.
- **Input features** (binary matrices): from the **antiSMASH 5** region GenBank, the Pfam domains, core genes, cluster-defining CDS features and smCOGs; from **RGI 5** (CARD), resistance-gene hits seen ≥ 5 times in the training set.
- **Training data:** 314 fungal MIBiG 3.0 BGCs (fungal-only model), or those plus 1,003 bacterial BGCs.
- **Balanced accuracy, fungal-only model** (10-fold CV): antifungal SVM 66 %, LR 64 %, RF 68 %; cytotoxic/antitumor 59 / 58 / 61 %; antibacterial 55 / 51 / 58 %. The authors call these low and attribute it to the small data set. 50 % is chance.

**Published files.** Figshare `10.6084/m9.figshare.24129012`, version 2 (2023-12-16), **CC BY 4.0**, named in the paper's Data Availability statement. It holds `readInputFiles.py` (md5 `4cfbde3facc802f3644f2c0c7dd6dcc7`), `readFeatureFiles.py`, `train_model_tools.py`, the prediction notebooks `Running_predictions_fungal_model.ipynb` and `Running_predictions_fungal_and_bacterial.ipynb`, the training notebooks `fungal_only_trained_model.ipynb` and `NP_prediction_bacterial_and_fungal.ipynb`, `Supplementary Tables.xlsx` (training data and bioactivities) and `Supplementary Figures.docx`. The user also gave the private share link https://figshare.com/s/7f688888c9983d592a74.

**Gaps found on 2026-09-28** (each must be closed in stage 1):
1. **Trained models and feature vocabularies are not in the public item.** `Running_predictions_fungal_model.ipynb` loads `trained_models/fungal_updated_training_antibacterial.sav` (joblib: `svm, tree, log`) and the training feature matrices `feature_matrices/PFAM5.csv`, `SMCOG5.csv`, `CDS_motifs.csv` and the CARD features. None is in item 24129012 v2. The private link could not be listed from this host: figshare.com answers with an AWS WAF bot challenge, and the API returns 404 for a private link without a token.
2. **A helper module is missing:** `readInputFiles.py` imports `cluster_function_prediction_tools`, which is not in the item. It presumably comes from Walker & Clardy's published code (location *unverified*).
3. **Version gap.** The models were trained on antiSMASH 5 and RGI 5 features. FunSuite runs antiSMASH 8.0.4, and `readInputFiles.readInputFiles` supports only antiSMASH 4 and 5 (`readAntismash4` / `readAntismash5`) and RGI 3 and 5. Feeding antiSMASH 8 GenBanks through the v5 reader may silently miss features (a newer Pfam release, smCOG and motif labels).
4. **Pickles.** The `.sav` files are scikit-learn objects: they load only with a compatible scikit-learn/numpy (the pickling version is *unverified*), and `joblib.load` executes code, so only a file whose sha256 is pinned may be loaded.
5. **RGI and CARD.** A new tool with its own env (bioconda `rgi`, a 5.x pin to match training), and the CARD database loaded at setup. The CARD data terms (academic vs commercial use) are *unverified*: record them for T65.

## Task card

**T92 · Riedling et al. 2024 fungal bioactivity model** — L · depends T02, T04, T45

### Stage 0 (the user, in a browser)
Open https://figshare.com/s/7f688888c9983d592a74 and record in this card its title, version and file list (names, sizes), or download it into `third_party/riedling/private_link/` for the session to inspect. Stage 1 cannot start without it.

### Stage 1: feasibility (no production code; stop and report if blocked)
Answer, with evidence, in this card's report:
- Are the trained `.sav` models (antibacterial, antifungal, cytotoxic; fungal-only and fungal + bacterial) and the `feature_matrices/*.csv` vocabularies in the private item? Their sha256, and the scikit-learn/numpy versions they unpickle with (try pinned versions in a scratch env).
- Where `cluster_function_prediction_tools` comes from (Walker & Clardy's repository or figshare), at which commit, under which licence.
- Feature coverage with antiSMASH 8: run antiSMASH 8.0.4 (the `funsuite-antismash` env) on a few fungal MIBiG 3.0 training BGCs and compare the features `readInputFiles` extracts with those the training matrices hold for the same BGCs. Report the fraction recovered per feature family, and whether the predictions on those BGCs match the paper's.
- The RGI 5.x version, CARD database version and CARD terms of use.

Then one of:
- **Feasible:** go to stage 2 with the chosen versions.
- **Blocked** (no trained models, or feature coverage too low): stop, report, and hand the choice back to the user. The options are asking the authors for the models; training them at setup with the authors' own notebook and a fixed seed (then the output is a FunSuite-trained model and must be labelled so, not `upstream:`); or running antiSMASH 5 in its own env only for this model.

### Stage 2: implementation (only if stage 1 says feasible)
Files: new `src/funsuite_bgc_np/riedling.py` (runtime lookup through `FUNSUITE_RIEDLING_ENV`; the authors' `readInputFiles`/`readFeatureFiles` run unmodified inside that env through a small driver; parser), new `workflow/envs/riedling.yaml` (python, the scikit-learn/numpy pin from stage 1, biopython, joblib) and `workflow/envs/rgi.yaml`, `src/funsuite_bgc_np/setup_envs.py` (`TOOL_ENV_SPECS` for both, with variables) and `src/funsuite_bgc_np/setup_tools.py` (`SetupStep`s; `bootstrap_riedling` downloads the scripts, models and vocabularies by pinned URL and sha256; `bootstrap_rgi` loads CARD; health checks), `src/funsuite_bgc_np/step4_bioactivity_properties.py` (per BGC with an antiSMASH region GenBank; others get `null` with the reason), the data contract all three together (`consolidation/models.py`: a `riedling` block with the three classifiers' probabilities per activity and `method: upstream:riedling-2024@figshare-24129012v2` or the item stage 1 found → `web/src/types/bgc.ts` → `docs/data_dictionary.md`, plus `web/src/tests/dataIngestion.test.mjs`), `src/funsuite_bgc_np/cli.py`, `config/config.yaml` + `config/README.md`, `tests/test_riedling.py` (a real fixture: an antiSMASH 8 region GenBank, its RGI output and the upstream predictions), `docs/step_04_bioactivity_and_properties.md`, `README.md`.
Do:
- Never reimplement the feature extraction or the classifiers: the authors' scripts and models run as published.
- Scores: keep the three classifiers' probabilities per activity in the `riedling` block. Filling `antibacterial_score`, `antifungal_score` and `cytotoxic_anticancer_score` from them is a user decision to confirm first. Recommendation: the random-forest probability, the best classifier in every class in the paper, named in the method label. Never an average: that would be a FunSuite heuristic. `antiviral_score` and `immunosuppressive_score` stay `not_computed`.
- Every consumer shows the paper's balanced accuracy (51–68 %) next to the value.
- The docs state that a BGC matching a MIBiG 3.0 training BGC gets an optimistic prediction.
- This is over the file budget: split the RGI env/wrapper and the web display into their own cards at the start of stage 2 if needed.
Verify: `python -m pytest tests/test_riedling.py tests/test_step4.py tests/test_setup.py -q`; `python -m pytest -m "not integration" -q`; `npm --prefix web test`; `funsuite setup --tools riedling,rgi` then `funsuite setup --check-only`; a real `funsuite bioactivity` run on a sample with antiSMASH regions, reporting how many BGCs were scored and why the others were not.
Done when: Step 4 records the upstream model's own probabilities for every BGC with an antiSMASH region, with provenance and the published accuracy, or stage 1 reports exactly why it cannot.
Commit: `feat(step4): add the Riedling et al. 2024 fungal bioactivity model`

## Reporting

End with: the `Verify` output (honest, including failures), the docs you updated, the Conventional Commits message, and the status update in `docs/remediation/README.md`.
