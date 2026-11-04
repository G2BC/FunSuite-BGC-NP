# T682 · `effector_predict`: EffectorP 3.0, default but host-gated, plant track only, capped at E4

**Status:** todo (imported 2026-11-04 from the Claude Science pack as pack id T672, decision 79)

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

(empty until the user decides)

## Outcome

(empty until the card is run)
