# T683 · `funvfpred`: the animal/human-track virulence classifier, default but E5 until locally calibrated

**Status:** in progress (wip checkpoint 2026-11-05, branch t683-funvfpred-annotator: the annotator, its setup step, helper env, driver, standalone command, the wiring on the CLI, Snakemake and the web job, the host-aware pre-flight (T701's required_tools_for extended with host_context for effector_predict and funvfpred), the docs and 96 new tests are written and green in targeted runs; left: the full unit tier, the mutation check, the Outcome section and the final commit)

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

(empty until the user decides)

## Outcome

(empty until the card is run)
