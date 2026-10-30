# T604 · Bioactivity & Properties: profile curated compounds; show MIBiG's curated bioactivities as observations beside predictions

**Status:** todo (pack id T593, renumbered at import; decisions D-C1, D-C6 of T608)

**Feature:** Bioactivity & Properties · Deep-PK client · curated pack 2026-10-30, lane Chemistry

Python · effort M · depends on: T602

## Why this card exists

Step 5 profiled the predicted cyclic peptide of BGC_007a (MW 420.47, QED 0.41, Deep-PK ADMET job) in place of gliotoxin. Deep-PK is an external service, so FunSuite sent it a molecule the curated record contradicts. MIBiG holds curated bioactivities for 272 fungal compounds, with references; FunSuite reads none of them.

## Task

1. Properties, ADMET-AI and Deep-PK run on the structures of record (T602), one record per compound, each with `structure_origin`. Unique SMILES are sent once. Superseded predictions are never sent to an external service, and local property calculation for them is benchmark-only.
2. `curated_bioactivities[]` per compound: MIBiG `bioactivities` (name, observed true/false, references), labelled `observed (curated)`. Predicted activity scores stay `predicted`, and the web shows both. A predicted activity that contradicts a curated observation gets `contradicts_curated`.
3. Docs and data dictionary.

## Acceptance

NC_007199.1: no Deep-PK job is submitted for the predicted structures of BGC_007a and BGC_008. Gliotoxin and the three fumiquinazolines are profiled. Any MIBiG bioactivities of these entries are listed with their references.

Verify: unit tier with a recorded Deep-PK response; Step 5 re-run from cached Step 4.
