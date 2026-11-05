# T688 · Calibration: the five measurements, the two evaluation sets, and the release gate

**Status:** todo (imported 2026-11-04 from the Claude Science pack as pack id T678, decision 79)

**Feature:** BGC Annotate (Step 2) · virulence submodule · benchmark (the T282 pattern)

Fixes the numbers that T679–T683 leave as starting values, and states what may not ship until they exist.

## Why this card exists

Every threshold in the E-track is currently a borrowed value. The project's rule 3 requires a threshold to be a
named constant with the measurement that produced it, and the review is explicit that nothing should decide a
role until these are measured (`effector_review.md` §11.3).

## Evidence available for the measurements

- Plant track positives: the Pezizomycotina effector set, **151 proteins over 33 species** (611 interactions).
- Animal track positives: the mammalian-host Pezizomycotina slice, **372 interactions over 258 distinct
  proteins** in 13 species, **182** with `reduced virulence` or `loss of pathogenicity`.
- Negatives, both tracks: `unaffected pathogenicity` — **2,602 interactions** within Pezizomycotina; for
  *A. fumigatus* specifically, **84 interactions over 67 distinct proteins**.
- *A. fumigatus* total slice: **301 interactions over 208 distinct proteins**.
- The genome budget is 3–6 genomes (the project's recorded calibration budget).

## Task

1. **Measurement 1 — PHI-base transfer thresholds.** Identity, coverage and bitscore floors at which a
   `phi_hit` earns E2 versus E3, measured **separately** for plant-track and animal-track references and
   **separately** for within-genus and cross-genus transfer. This is the backbone of both tracks and the only
   defensible machinery on the animal track, so it is the first measurement and the one the others depend on.
2. **Measurement 2 — EffectorP 3.0 precision at fixed recall on held-out species.** Positives: the PHI-base
   effector-labelled Pezizomycotina proteins. Negatives: `unaffected pathogenicity` proteins. Report **MCC and
   PR-AUC, never accuracy**, and declare per protein whether it is in EffectorP's training set.
3. **Measurement 3 — FunVFPred on *A. fumigatus***, against the 208 distinct proteins as positives and the 67
   tested negatives, before it may emit anything above E5 (T683 item 4).
4. **Measurement 4 — the secretome recall penalty on the project's own data**: how many PHI-base reference
   proteins in the benchmark genomes fail FunSuite's secretome gate. The literature value is 8–16 %; FunSuite
   records its own.
5. **Measurement 5 — the false-positive load at the chosen thresholds**, as candidates per megabase, so a user
   can see the cost of the setting.

   *(The Foldseek reference-set coverage measurement is deferred to the later 3D-resources package with T684.)*
6. **Leakage control**, as for the existing gold set (§5 rule 5): benchmark accessions and their ≥ 95 %
   identity neighbours (a DIAMOND self-search) are removed from the searched reference partitions, so no gene
   is scored against itself. For the classifiers, training overlap cannot be removed and is therefore
   **declared per protein** and reported as a separate stratum.
7. Each result is written into `TOOL_DEFAULTS` or `annotation_policies.yaml` as a named constant carrying the
   measurement that produced it and the date, and into a benchmark report under `docs/benchmarks/`.

## Release gate

The annotators may emit evidence rows from first release. **`association: supported` may not be set, and no
classifier may rise above its starting cap, until measurements 1 and 2 exist** (plant track) and **1 and 3
exist** (animal track). Measurement 4 must exist before the secretion gate is allowed to lower any level.

## Files

`tests/benchmark/` (the harness), `docs/benchmarks/virulence_calibration.md`,
`src/funsuite_bgc_np/defaults.py`, `src/funsuite_bgc_np/resources/annotation_policies.yaml`,
`docs/bgc_annotate.md`.

## Acceptance

The five measurements are run and recorded with their dates; every threshold the E-track uses traces to one of
them; the release gate is enforced by a test that fails if `association: supported` can be set while the
required constants are still at their starting values.

Verify: `python -m pytest -m "not integration" -q`; `ruff check src workflow tests`; `npm --prefix web test`; `npm --prefix web run build` (web cards only).

## Board import (2026-11-04)

Imported by the board on 2026-11-04 (decision 79). The pack's provisional ids moved by ten, because T667 and T668 were already board cards: pack T678 is board **T688**, and every pack id in this file is the board's. The pack's README, the two reviews and the measured tables are in [`../claude_science_pack_2026-11-04/`](../claude_science_pack_2026-11-04/README.md); `effector_review.md` and `resistance_review.md` are the reviews the card cites.

**Decision 79, T677 D3 = B (the user, against the recommendation: "Allow > E4 once calibrated").** A classifier row starts at its cap (EffectorP 3.0 E4, FunVFPred E5) and reconciliation raises it, with no further decision, to the level T688's measured constants give for that classifier and host track once they exist; until they exist the starting cap holds, and T688's release-gate test enforces that. A classifier still never sets a role (P3), and nothing on the virulence axis touches the role (D1). This card is where those constants come from: record, for each classifier and host track, the level the measurement supports and the rule that maps a measurement to a level.

Measurements 1 to 4 run on PHI-base's own proteins and need no genome. Measurement 5 (candidates per megabase) needs the 3 to 6 genomes of the calibration budget: share them with T441's held-out benchmark and ask the user before running it (compute).

## Decided

(empty until the user decides)

## Outcome

(empty until the card is run)
