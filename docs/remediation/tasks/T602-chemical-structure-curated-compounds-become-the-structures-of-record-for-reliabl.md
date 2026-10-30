# T602 · Chemical Structure: curated compounds become the structures of record for reliable matches; predictions are kept for benchmarking

**Status:** todo (pack id T591, renumbered at import; decisions D-C1, D-C2 of T608; supersedes the structure part of the audit's unwritten T440 and decision 56's "beside" wording)

**Feature:** Chemical Structure · `structure_routing.analog_hits` · curated pack 2026-10-30, lane Chemistry

Python · effort L · depends on: T601, T453, T455

## Why this card exists

The run of NC_007199.1 (2026-10-29, current code before T473) shows curated chemistry discarded in all four curated loci:

| BGC | curated compound(s) | Step 3 | Tanimoto (Morgan-2) to curated |
| --- | --- | --- | --- |
| BGC_007a gliotoxin (MIBiG 12/12, FunBGCs 12/12) | C13H14N2O4S2 | assembled cyclic Phe–Trp–Ser, C23H24N4O4 (420.47 Da) | 0.105 |
| BGC_008 fumiquinazolines (5/5, 5/5) | C24H21N5O4 / C24H23N5O4 | assembled peptide C20H25N5O4 | 0.240 |
| BGC_009 pyripyropene A (9/9, 9/9) | C31H37NO10 | none (B_CLASS) | — |
| BGC_003 fumisoquin (FunBGCs 7/7) | (name) | none (A_PARTIAL) | — |

`analog_hit[*].structure` is null by design ("by name only", T229 / decision D4). Steps 4 and 5 then classify the two wrong scaffolds and send them to Deep-PK.

## Task

1. `structure_of_record` on every record: `basis` = `curated` (S1), `curated_analogue` (S2, if D-C2 = A), `predicted` or `none`; the compound ids it holds (T601); the reason.
2. `curated_structures[]`: the T601 compounds with structures, each with `structure_origin: curated:<source>:<accession>` and its label.
3. Prediction is unchanged. RAIChU and the routes still run, and `predicted_structure_smiles` keeps its meaning (constraint 6). For a `curated` record the prediction is `superseded_by_curated: true` and is offered to the benchmark only.
4. **Curated module substrates.** For an S1–S3 NRPS match whose module architecture matches (same module count and order on the paired genes), MIBiG's A-domain substrates enter `predictor_calls` as `curated:mibig` with `score_type: curated`, ranked first. They feed the alternatives on S2–S3 records. Measured on NC_007199.1 after T453: FmqA's first A domain is *called* anthranilic acid (PARAS vote fraction 0.915, `substrate_called`) but *drawn* as Ala (Stachelhaus-NN, `substrate_drawn`, `first_drawable_call`), because RAIChU has no anthranilate unit (`raichu_substrate: null`; open card T469 part 1). For an S1 locus the curated structure supersedes the drawing; for S2–S3 loci the curated module record supplies the substrate with its SMILES (MIBiG BGC0000355 module 1).
5. **Benchmark output** `curated_vs_predicted.tsv`: for every record with both, formula agreement, skeleton agreement and Tanimoto between predicted and curated structures. This is a free structure-engine validation (no threshold claimed).
6. Fix the docstrings that say no structure is downloaded or recorded (`structure_routing.analog_hits`, `chemical_structure.py` module text).

## Acceptance

1. NC_007199.1: BGC_007a, BGC_008 and BGC_009 have `basis: curated` with their MIBiG structures. BGC_003 has `basis: curated` with fumisoquin C's PubChem structure (`structure_source: pubchem_name`, if D-C4 = A). BGC_007b is not gliotoxin.
2. `curated_vs_predicted.tsv` reproduces the 0.105 and 0.240 values for BGC_007a and BGC_008.
3. Every predicted field of the base run is byte-identical except the new ones.

Verify: unit tier; Af293 Step 3 re-run from cached Step 2.
