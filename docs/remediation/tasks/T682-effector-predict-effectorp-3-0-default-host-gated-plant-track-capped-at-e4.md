# T682 · `effector_predict`: EffectorP 3.0, default but host-gated, plant track only, capped at E4

**Status:** done (t682-effectorp-annotator; the annotator, its setup step, helper env and standalone command, the wiring on the CLI, Snakemake and the web job, the docs and 56 new tests (1.4 s); checked live with the real EffectorP 3.0 and WEKA 3.8.4 on macOS arm64 and, in a linux/amd64 container, on Linux; unit tier 11,747 passed and 2 failed (tests/test_starbase_batch.py ctrl-c tests, which fail identically on the base vr-pack-wave5); web 2,699 passed, build ok; unverified: the real EBC host, the paper's full text, and any run of the web job end to end)

**Feature:** BGC Annotate (Step 2) · virulence submodule · annotator `effector_predict` (default; host-gated)

The one effector classifier worth wiring, with the three constraints the evidence requires: host-gated, capped,
and reported with its own false-positive rates attached.

## Why this card exists

EffectorP 3.0 is the field's reference classifier and the only one that is current, licence-clean and pinnable.
It is also plant-pathogen trained, unbenchmarked by any independent party, and built on the same features as the
SSCP heuristic. It belongs in FunSuite as corroborating evidence, not as a decision-maker.

## Evidence

Verified 2026-11-04 (`effector_review.md` §4.1, §10.1, §10.2, §11.2):

- **There is no EffectorP 4.** EffectorP 3.0 (Sperschneider & Dodds 2022, *Molecular Plant-Microbe
  Interactions*, doi:10.1094/MPMI-08-21-0201-R) is current. GPL-3.0-or-later, pinnable as a GitHub tarball plus
  the WEKA 3.8.4 zip, CPU-only, osx-arm64-capable — no Rosetta, no GPU, no multi-GB weights.
- It reports its own false-positive rates: **3 % apoplastic, 8 % cytoplasmic**. At realistic prevalence those
  give **sub-25 % precision** — good rates, poor precision, which is the normal consequence of class imbalance
  and the reason for the cap.
- **No independent third-party benchmark of fungal effector predictors exists.** The only comparison is
  Predector's, by an author group overlapping the tools compared.
- Its positive set contains **no human-pathogen proteins**; of the 372 mammalian-host Pezizomycotina PHI-base
  interactions, 0 are effector-labelled.
- Its training positives overlap the PHI-base effector set FunSuite would evaluate it against (151 proteins
  over 33 species), so an uncorrected local evaluation would be optimistic.
- **Rejected alternatives**, with reasons, so the choice is not revisited blindly: Predector as a package
  (duplicates tools FunSuite already wraps and re-imports licence-gated downloads — adopt its *model*, which
  this card does); deepredeff (**removed from CRAN 2025-12-16**); EffectorO and POOE (oomycete); EffHunter,
  FunEffector-Pred, Effector-GAN (no verifiable licensed distribution); DeepEffector (best 2026 science, but
  **no licence and no release** — watch item); TOXIFY (animal venom proteins, not fungal effectors);
  ApoplastP 1.0.2 and LOCALIZER 1.0.5 (GPL-3.0-or-later, both last released 2020-06-25, both plant-host-specific
  *by construction* — not wired by this card).

## Task

1. **Default on all three paths** (T677 D4, the user, 2026-11-04): wired in the CLI, the Snakemake adapter and
   `ToolAdapterFactory`, and the web runner, verified at pre-flight like any default annotator, and listed in
   the default table of `docs/bgc_annotate.md` §8. `funsuite setup` installs its assets unconditionally.
   It can still be switched off explicitly by an `--annotators` / `tools.bgc_annotate` list that omits it.
2. **Gated on `host_context` ∈ {`plant`, `both`} (T677 D2).** Under `animal` or `unknown` the annotator does not
   run and the tool-run record says `not_requested`, "host context is <x>; EffectorP's positive class does not
   occur in this input". This message is the card's main scientific content and must be exactly as explicit —
   and because the annotator is now default (T677 D4), that sentence appears in **every** animal-track and
   undeclared-host run, which is the point: the absence is stated, not silent.
3. Setup step pinning the EffectorP 3.0 tarball and the WEKA 3.8.4 zip by size and sha256, its own conda env
   `funsuite-effectorp`, licence recorded in `docs/third_party_licenses.md` and `NOTICE`.
4. New feature type **`effector_prediction`** (owner: this card), gene scope, evidence class `ml_prediction`,
   **`level_hint` E4, never higher**, under the existing P3. `qualifiers` carry `apoplastic_probability`,
   `cytoplasmic_probability`, `non_effector_probability`, the tool's **own stated false-positive rate for the
   called class**, `training_overlap_unmeasured: true` until T688 measures it, and the model version.
   The apoplastic and cytoplasmic probabilities are reported **separately** and never summed into one score.
5. **The row is written for every protein in scope that the secretome gate did not exclude from candidacy** —
   i.e. the gate sets the level, not the existence (T681 item 3).
6. **Correlated-source rule.** The row carries `correlated_with: [sscp_features]` so that reconciliation (T686)
   never counts an EffectorP call and a size/cysteine/charge observation as two independent supports
   (`effector_review.md` §11.5 items 4 and 5).

## Files

`src/funsuite_bgc_np/effectorp.py`, `src/funsuite_bgc_np/bgc_annotate/effector_predict.py`,
`src/funsuite_bgc_np/setup_tools.py`, `workflow/envs/effectorp.yaml`,
`workflow/scripts/adapters/effector_predict.py`, `workflow/scripts/factory.py`,
`src/funsuite_bgc_np/server/pipeline_runner.py`, `src/funsuite_bgc_np/annotation_vocab.yaml`,
`docs/bgc_annotate.md`, `tests/test_annotation_effector_predict.py`.

## Acceptance

With `host_context: plant`, a 5-protein fixture gets one `effector_prediction` row each at E4 with both
probabilities and the stated FPR, and `effector_predict` appears in the genes' `tools_run`; with
`host_context: animal` the annotator records `not_requested` with the explicit reason and writes no row. No
row ever carries a level above E4, asserted in the contract test.

Verify: `python -m pytest -m "not integration" -q`; `ruff check src workflow tests`; `npm --prefix web test`; `npm --prefix web run build` (web cards only).

## Board import (2026-11-04)

Imported by the board on 2026-11-04 (decision 79). The pack's provisional ids moved by ten, because T667 and T668 were already board cards: pack T672 is board **T682**, and every pack id in this file is the board's. The pack's README, the two reviews and the measured tables are in [`../claude_science_pack_2026-11-04/`](../claude_science_pack_2026-11-04/README.md); `effector_review.md` and `resistance_review.md` are the reviews the card cites.

EffectorP 3.0 runs WEKA 3.8.4, a Java program: the environment carries its own Java runtime (this Mac has no system Java), and the pre-flight checks it.

**Decision 79, T677 D3 = B (the user, against the recommendation: "Allow > E4 once calibrated").** A classifier row starts at its cap (EffectorP 3.0 E4, FunVFPred E5) and reconciliation raises it, with no further decision, to the level T688's measured constants give for that classifier and host track once they exist; until they exist the starting cap holds, and T688's release-gate test enforces that. A classifier still never sets a role (P3), and nothing on the virulence axis touches the role (D1).

## Decided

Nothing is the user's to decide for this card; decision 79 (T677 D2, D3 = B, D4) was given. Two choices of the build, open to the PI and recorded in T710: the default mode of EffectorP (no `-f`), because the paper's abstract states the 3 % and 8 % rates for the default models and none for the fungal mode, and the table-only reading of EffectorP's output.

## Outcome

**Built.** `src/funsuite_bgc_np/effectorp.py` (the pins, the installation, the pre-flight, the process and the reader of upstream's table), `src/funsuite_bgc_np/bgc_annotate/effector_predict.py` (the annotator, `funsuite effectorp`), `resources/effectorp/effectorp_files.tsv` (97 files, size and sha256), `workflow/envs/effectorp.yaml`, `workflow/scripts/adapters/effectorp.py` and the factory entry; registered in `bgc_annotate/__init__.py`, its `built: false` line deleted from `annotation_vocab.yaml` (**no vocabulary or policies bump**: the type, the annotator and the caps were the foundation's), `SetupStep("effectorp", helpers=("effectorp",))`, `TOOL_ENVS`, `TOOL_DEFAULTS["effectorp"]` (`fungal_mode` false, a `FIXED_SECTIONS` constant), `timeouts.effectorp`, the Snakemake default lists and the shipped configs, the web job's `metadata.parameters.bgc_annotate.effector_predict` and the web's `ANNOTATORS` list. 55 unit tests (1.3 s) and one integration test.

**The upstream facts that shaped it (verified 2026-11-05).**

* EffectorP 3.0 is a python 3 script (standard library only) that starts `java -cp weka-3-8-4/weka.jar` once for each of its 60 models (default mode; 60 more in `-f`), so the environment is python and an OpenJDK, nothing else; conda-forge's OpenJDK puts the JVM in `lib/jvm` (not `bin/`), so the wrapper puts `lib/jvm/bin` on `PATH` and sets `JAVA_HOME`. No EMBOSS `pepstats` is needed (the review's register listed it; `functions.py` computes its own features and the docstring's pepstats remark is stale).
* The repository has one tag, `v3.0.0-beta` (2021-03-22), and later commits; the later ones fix stop codons and duplicate identifiers. The pin is the source archive of commit `157a99d54c` (66,917,368 bytes), of which 97 files (14 MB) are kept; the WEKA zip ships inside it and is pinned by size and sha256 (its 2,186 members are byte-identical to SourceForge's official zip, which differs only in the zip container).
* The licence is "CSIRO Open Source Software License Agreement (GPLv3)" (GPL v3 plus clause-7 warranty terms), headers "or any later version"; WEKA is GPL. The GitHub API reports `NOASSERTION`.
* **EffectorP prints a class's probability only from its call threshold of 0.5**, and a non-effector prints the lower of its two non-effector probabilities. The card's three separate probabilities are therefore the ones EffectorP printed; a class it did not call is `null` ("not printed by EffectorP"), never 0 and never FunSuite's arithmetic (T710 item 1: upstream's `functions.get_effector_predictions` returns both with threshold 0.0, if the PI wants a driver).
* The 3 % and 8 % rates are the paper's, verified in the abstract (Europe PMC, PMID 34698534): "low estimated false-positive rates of 3 and 8%, respectively" for the apoplastic and cytoplasmic models on fungal and oomycete secretomes. The full text was not available; the fungal mode (`-f`) has no stated rate there, so the default mode runs (T710 item 2).

**Checked live** (scratch env `-p`, assets installed by the card's own setup code from the real URL into a scratch directory, 13 MB; at most 3 CPUs): `bootstrap_effectorp` 11.8 s (67 MB downloaded), idempotent in 0 s; the real `funsuite effectorp --fasta` on three PHI-base 4.19 plant effectors (Avr5 of *Fulvia fulva*, AvrPiz-t of *Magnaporthe oryzae*, ToxA of *Pyrenophora tritici-repentis*): all three called (Avr5 apoplastic 0.997 and cytoplasmic 0.639; AvrPiz-t apoplastic 0.807; ToxA apoplastic 0.702 and cytoplasmic 0.504), 3.7 s; 1,000 PHI-base proteins 10.5 s (317 effector calls: they are effectors' neighbours and unsecreted proteins alike); the upstream self-test table reproduces exactly (same labels, one probability 0.78 where the upstream README shows 0.779). `funsuite bgc-annotate --annotators effector_predict` on the 178 BGC proteins of chromosome 6 of NC_007199.1 (9 BGCs): under `plant` 7.2 s, 40 effector calls (32 cytoplasmic, 6 apoplastic, 2 both: an 18 % cytoplasmic rate on proteins that are mostly enzymes, which is the authors' own warning and the reason for the cap), a second run served from the cache (0 proteins run), `both` re-read the kept tables and ran no model, and `animal` and `unknown` ran nothing, wrote no row and recorded the two reasons. **Platforms:** `workflow/envs/effectorp.yaml` solves for linux-64, linux-aarch64, osx-64 and osx-arm64 (`CONDA_SUBDIR` dry runs); native on osx-arm64 (a Mach-O arm64 `java`); on a `linux/amd64` container of this Mac (Rosetta, `docker run --init`) the env builds in 14 s, the JVM answers `17.0.18-internal`, and the upstream self-test took 33 s and wrote a table byte-identical to the one recorded on macOS.

**Follow-ups.** T710 (the probabilities the table does not print, the fungal mode, and the training set that T688 needs for the overlap). T686 reads the rows by `polarity`, `score`, `correlated_with` and `track`, all written here. The Starbase batch hosts (EBC) and every host that runs BGC Annotate must run `funsuite setup --tools effectorp`: `effectorp` is in the pre-flight of every path now, so a host without it stops naming the command; the Java comes with the env, no system Java.

**Gates.** `ruff check src workflow tests` 0 findings; unit tier `python -m pytest -m "not integration" -q`: 11,747 passed, 2 failed, 226 deselected, 818 subtests (12 min); the 2 failures are `tests/test_starbase_batch.py::test_ctrl_c_with_two_starships_running_cancels_both_and_they_run_again_on_the_next_start` and `::test_ctrl_c_still_works_when_a_library_replaced_pythons_handler_below_python`, which fail the same on the base branch (checked in a clean worktree); `snakefmt==2.0.3 --check` and `snakemake -n --configfile .tests/integration/config/config.yaml` clean; `npm --prefix web test` 2,699 passed, 18 skipped, 0 failed; `npm --prefix web run build` ok. The new tests were mutation-checked (16 mutants of the annotator and the wrapper, 14 killed; the two survivors are a cache-key entry that the database record also changes and a defensive branch of `reread` for a gated chunk). No UI changed beyond the web's list of annotators, so no browser render was made.

**Unverified.** The real EBC host; a web job end to end (the job record's entry is unit-tested); the full text of the EffectorP paper (only its abstract was read, for the two stated rates); a run of the annotator with `funsuite setup --tools effectorp` itself (the setup code was run through `bootstrap_effectorp` in a scratch root, the conda env was created by hand from the same spec with `-p`).
