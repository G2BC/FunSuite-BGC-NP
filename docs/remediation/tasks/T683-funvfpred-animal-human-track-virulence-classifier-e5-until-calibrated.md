# T683 · `funvfpred`: the animal/human-track virulence classifier, default but E5 until locally calibrated

**Status:** done (t683-funvfpred-annotator; the annotator, its setup step, helper env and driver, the standalone command, the wiring on the CLI, Snakemake and the web job, the host-aware pre-flight (`required_tools_for(input_from_step, host_context)`: EffectorP and FunVFPred are verified only under a host context that runs them), the docs, 96 new unit tests (1.9 s) and one integration test; checked live with the real FunVFPred on macOS arm64 (assets installed by the card's own setup code, 74 MB) and in a linux/amd64 container (identical probabilities); unit tier 12,239 passed and 2 failed (tests/test_starbase_batch.py ctrl-c tests, which fail identically on the base); web 2,699 passed, build ok; unverified: the real EBC host, a web job end to end, and the licence of the trained forest (no licence stated: card T715))

**Feature:** BGC Annotate (Step 2) · virulence submodule · annotator `funvfpred` (default; host-gated)

The counterpart of T682 for the human/animal track, with a stricter starting cap because its training clade is
not the clade it will be applied to.

## Why this card exists

The user's scope includes human pathogens. For that half of the scope there is **no validated, host-matched
effector predictor** at all (`effector_review.md` §5.7). FunVFPred is the single most relevant new tool, and it
is still one step removed from the target organisms.

## Evidence

Verified 2026-11-04 (`effector_review.md` §5.3, §10.3, §11.1):

- **FunVFPred (2026)** is the most relevant new tool for the animal-pathogen half. MIT-licensed, CPU-feasible,
  pinnable by commit sha.
- It is **trained on *Candida* virulence factors — Saccharomycotina, not Pezizomycotina** — and independently
  evaluated on one Pezizomycotina species, *A. fumigatus*.
- **FungalRV** (2011) is the only other predictor with human-pathogen training material, and it predicts
  **adhesins**, not effectors. It is a Tier-3 item here: wire it only if its distribution and licence can be
  verified from a primary source, and label its output `adhesin`, **never** `effector`.
- Local evaluation material exists and is small: the *A. fumigatus* PHI-base slice is **301 interactions over
  208 distinct proteins**, with **84 interactions over 67 distinct proteins** carrying `unaffected
  pathogenicity` as tested negatives.

## Task

1. **Default on all three paths** (T677 D4, the user, 2026-11-04), **gated on `host_context` ∈ {`animal`,
   `both`}**; under `plant` or `unknown` the run records `not_requested` with the reason. Because it is default
   and starts at E5, every animal-track run carries its rows visibly and none of them can move a level — the
   intended behaviour until measurement 3 of T688 exists.
2. Setup step pinning the repository at a commit sha plus its model weights by size and sha256; its own conda
   env; MIT licence recorded in `docs/third_party_licenses.md` and `NOTICE`.
3. New feature type **`virulence_prediction`** (owner: this card), gene scope, evidence class `ml_prediction`.
4. **`level_hint` is `E5` at first release** — recorded, visible, informing no level and no role. It is raised
   to E4 by a policy bump only after T688 measurement 3 reports precision at fixed recall on the *A. fumigatus*
   set above, against the 67 tested negatives, with MCC and PR-AUC (never accuracy). Rationale: T682's E4 cap
   rests on a classifier evaluated in its own clade; FunVFPred is not, and a cross-subphylum transfer with no
   local number attached is weaker than that.
5. `qualifiers` carry the probability, the model version, `training_clade: Saccharomycotina`,
   `evaluated_on: Aspergillus fumigatus` and `locally_calibrated: false` until T688 flips it.
6. **FungalRV is not wired by this card.** It is listed in the pack README as a conditional follow-up with its
   licence check as the precondition.

## Files

`src/funsuite_bgc_np/funvfpred.py`, `src/funsuite_bgc_np/bgc_annotate/funvfpred.py`,
`src/funsuite_bgc_np/setup_tools.py`, `workflow/envs/funvfpred.yaml`,
`workflow/scripts/adapters/funvfpred.py`, `workflow/scripts/factory.py`,
`src/funsuite_bgc_np/annotation_vocab.yaml`, `docs/bgc_annotate.md`,
`tests/test_annotation_funvfpred.py`.

## Acceptance

Under `host_context: animal`, rows are written at E5 with `locally_calibrated: false`; a
contract test asserts no `virulence_prediction` row can carry a level above E5 while that qualifier is false.

Verify: `python -m pytest -m "not integration" -q`; `ruff check src workflow tests`; `npm --prefix web test`; `npm --prefix web run build` (web cards only).

## Board import (2026-11-04)

Imported by the board on 2026-11-04 (decision 79). The pack's provisional ids moved by ten, because T667 and T668 were already board cards: pack T673 is board **T683**, and every pack id in this file is the board's. The pack's README, the two reviews and the measured tables are in [`../claude_science_pack_2026-11-04/`](../claude_science_pack_2026-11-04/README.md); `effector_review.md` and `resistance_review.md` are the reviews the card cites.

**Decision 79, T677 D3 = B (the user, against the recommendation: "Allow > E4 once calibrated").** A classifier row starts at its cap (EffectorP 3.0 E4, FunVFPred E5) and reconciliation raises it, with no further decision, to the level T688's measured constants give for that classifier and host track once they exist; until they exist the starting cap holds, and T688's release-gate test enforces that. A classifier still never sets a role (P3), and nothing on the virulence axis touches the role (D1). Item 4's "raised to E4 by a policy bump" is replaced by this rule.

## Decided

Nothing is the user's to decide for the build; decision 79 (T677 D2, D3 = B, D4) was given. The orchestrator's addition to this card (the host-aware pre-flight, following the user's rule for Step 0 in decision 80) is built. Three choices are open to the PI and recorded in T715: the licence of the trained forest (no licence stated by its authors), where FunVFPred's training accessions are kept for T688's overlap measurement, and whether to keep the authors' forest or retrain from their MIT-licensed feature matrix.

## Outcome

**Built.** `src/funsuite_bgc_np/funvfpred.py` (the pins, the installation, the pre-flight and the driver launcher), `src/funsuite_bgc_np/funvfpred_driver.py` (the batch driver run by path in the helper env), `src/funsuite_bgc_np/bgc_annotate/funvfpred.py` (the annotator and `funsuite funvfpred`), `resources/funvfpred/funvfpred_files.tsv` (five files: size, sha256, URL), `workflow/envs/funvfpred.yaml` and `funvfpred.post-deploy.sh`, `workflow/scripts/adapters/funvfpred.py` and the factory entry; registered in `bgc_annotate/__init__.py`, its `built: false` line deleted from `annotation_vocab.yaml` (**no vocabulary or policies bump**: the type, the annotator and the E5 cap were the foundation's), `SetupStep("funvfpred", helpers)`, `TOOL_ENVS`, `TOOL_DEFAULTS["funvfpred"]` (`unirep_max_residues` 1024, a fixed section), `timeouts.funvfpred`, the Snakemake default lists and shipped configs, the web job's `metadata.parameters.bgc_annotate.funvfpred` and the web's `ANNOTATORS` list. README, CLAUDE.md (`FUNSUITE_FUNVFPRED_DIR`, `_ENV`), `config/README.md` (the annotator bullet is now in code order and names `ec_predictor_hitec`, `contp`, `virulence_families`, `funvfpred`, `self_resistance` and `curated_match`), NOTICE, `docs/third_party_licenses.md`, `docs/linux_host.md` (4.9), `docs/bgc_annotate.md` (section 32.13, 32.3, 32.12), `docs/data_dictionary.md` (8.J8, 1.C) and CHANGELOG follow. README's "Built annotators" list gains `contp` and `curated_match`, which it omitted.

**The pre-flight reads the host context (the orchestrator's addition).** `Annotator.required_tools_for(input_from_step, host_context=None)` (T701's function) and `annotator_tools(names, input_from_step, host_context)`, `required_tools_for_step(..., host_context=)`: `effector_predict` returns `()` under `animal` and `unknown`, `funvfpred` under `plant` and `unknown`; `None` (a library call that names no host) narrows nothing. `tools_left_out_for_host` words what was left out (`effectorp: not verified, effector_predict does not run: host context undeclared (...)`). All three paths pass their host: `funsuite bgc-annotate --host-context`, the web job's `host_context`, the Snakemake `onstart` gate's `bgc_annotate.host_context`; each is tested. The curated-Starship batch (no host declared) therefore needs neither EffectorP nor FunVFPred installed (docs/linux_host.md 4.8 no longer says EffectorP is required for it).

**The upstream facts that shaped it (verified 2026-11-05).**

* The code repository `ekjotkaurm/FunVFPred` is MIT (`LICENSE`, GitHub API `MIT`), has no tag or release (head `1909ded170`, 2025-06-12) and **publishes no weights**: `predict_virulence.py` loads `rf_model.joblib`, which is not in it. The authors publish that file (1,343,417 bytes, scikit-learn 1.6.1, 100 trees, 2,320 features) only in their `FunVFPred-GUI` repository (commit `c3baf5d739`), which has **no licence**. The paper (Kaur & Acharya, *iScience* 29(9):117217, doi:10.1016/j.isci.2026.117217) states none for the software.
* Upstream's `predict_virulence.py` prints the label only. The probability is the forest's own `predict_proba`, read through the same joblib object; it is not a probability at natural prevalence (trained at 1:1 on 616 positives against 616 of 57,841 negatives).
* TAPE 0.5's `UniRepModel.from_pretrained("babbler-1900")` resolves two `s3.amazonaws.com/songlabdata` URLs through a HEAD request for the ETag and a download on a miss: a run-time download, which AGENTS.md forbids. Setup installs the two files (285 and 72,879,855 bytes) and the driver sets TAPE's own two dictionary entries to the local paths (TAPE's `cached_path` takes a local path as it is): no request is made (the CLI run repeated under `sandbox-exec (deny network*)` gave the same answers; a control `curl` failed there).
* A character outside TAPE's UniRep vocabulary (`*`, `-`, lower case) raises `KeyError` and would fail the batch, and an empty sequence divides by zero in `compute_aac`: the driver answers such a protein `skipped` with the reason and the annotator writes a `not_assessed` row, never a score on an altered sequence.

**Checked live** (scratch env `-p` from the committed `funvfpred.yaml` and post-deploy script; assets installed by `bootstrap_funvfpred` into `$SCRATCH/t683/assets-live`, 74,228,187 bytes in 95.7 s, a second run 0.1 s, `check_funvfpred_health` ready; at most 3 CPUs): (1) *The environment reproduces the authors' features:* six proteins of the shipped training matrix, AAC and DDE to 1e-16, UniRep to 8e-7. (2) *The shipped forest is the model the paper evaluates:* on the authors' own split (`split_aac.py`, seed 42, reproduced) it fits the 862 training rows perfectly and scores 0.6911 (MCC 0.3826) on the 246 test rows and 0.7742 (MCC 0.5510) on the 124 validation rows, the paper's Table 2 headline (0.7741, 0.5509); a forest retrained from the training rows with the repository's script agrees with it on 90.2 % and 91.9 % of the test and validation rows (the pickle records `n_jobs=None`: it was not made by the committed script as it stands). (3) `funsuite funvfpred --fasta` on 8 *A. fumigatus* proteins of PHI-base 4.19 (187 to 410 residues): 14.7 s at 3 CPUs; 2 of 5 reduced-virulence proteins were called virulent (0.57, 0.71) and all 3 tested negatives were non-virulent; a smoke test, not an evaluation. About 7 ms a residue on one CPU; 3 threads 1.7 times as fast; probabilities identical for 1 and 3 threads. (4) `funsuite bgc-annotate --annotators funvfpred --host-context animal` on 10 Af293 BGC proteins (three BGCs of chromosome 6): 40.9 s, 4 virulent and 6 non-virulent, each virulent gene a P19 virulence block `candidate` at E5 and every role `unknown`; `both` after other runs searched again, `animal` after `both` re-read the kept answers and ran no model (0 proteins run now). (5) `plant` and `unknown` ran nothing and recorded the exact `not_requested` reasons. (6) With neither EffectorP nor FunVFPred installed: `unknown` passed the pre-flight, named both as not verified and ran; `plant` stopped naming `effectorp` only; `animal` stopped naming `funvfpred` only. (7) **A `linux/amd64` container** (OrbStack, Rosetta; `condaforge/miniforge3`, `--init`, 3 CPUs): the committed `funvfpred.yaml` built in 30 s (warm cache) and the post-deploy script installed `tape-proteins` (`pip check` clean); the driver gave **identical labels and probabilities** to macOS arm64 for the same 8 proteins (17.7 s at 3 CPUs). The spec also solves for osx-arm64, osx-64, linux-64 and linux-aarch64.

**Gates.** `ruff check src workflow tests` 0 findings; `snakefmt==2.0.3 --check` clean; `snakemake -n --configfile .tests/integration/config/config.yaml` clean; unit tier `python -m pytest -m "not integration" -q`: 12,239 passed, 2 failed, 227 deselected, 825 subtests (13.5 min), the 2 failures being `tests/test_starbase_batch.py::test_ctrl_c_with_two_starships_running_cancels_both_and_they_run_again_on_the_next_start` and `::test_ctrl_c_still_works_when_a_library_replaced_pythons_handler_below_python`, which fail the same on the base branch (T682 reported the same two); the files touched after that run began (`test_pipeline_runner.py`, `test_annotation_funvfpred.py`, the web test) were rerun: 1,018 passed with the neighbouring suites. The one integration test (`-m integration`, the real driver on three proteins, one with a stop character and one empty) passes (35 s). `npm --prefix web test` 2,699 passed, 18 skipped, 0 failed; `npm --prefix web run build` ok. No UI changed beyond the web's list of annotators, so no browser render was made. The new tests were mutation-checked: 29 mutants of the annotator, the launcher, the driver and the three pre-flight paths (CLI, web job, Snakemake gate), 29 killed.

**Unverified.** The real EBC host (native Linux, not Rosetta); a web job end to end (the job record's entry and the pre-flight are unit-tested with the runner's stubs); the licence of the trained forest (no licence stated: T715); the precision of the call on the Pezizomycotina (T688 measurement 3).

**Follow-ups.** T715 (the forest's provenance and licence review, FunVFPred's training accessions for T688's overlap, throughput). T687 (the web panel) and T688 (calibration; the policies' `classifier_calibration.virulence_prediction.animal` is where its constant goes) read the rows written here. FungalRV is not wired. A host that annotates animal- or human-pathogen genomes runs `funsuite setup --tools funvfpred` (74 MB and the `funsuite-funvfpred` env, about 1 GB).
