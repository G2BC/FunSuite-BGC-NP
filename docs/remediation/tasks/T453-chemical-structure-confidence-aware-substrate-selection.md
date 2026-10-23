# T453 · Chemical Structure: confidence-aware, fungal-aware A-domain substrate selection with explicit score types

**Status:** todo (imported 2026-10-23 from the scientific audit; card text unchanged)

**Feature:** Chemical Structure (A-domain predictor reconciliation)

Python · effort M · essential · audit issues C25, C29 (CHEM-01, CHEM-02) · depends on T243 (PARAS integration)

## Why this card exists
`first_drawable_call` (`chemical_structure.py:3110`) takes the first call in a fixed rank order that RAIChU can draw, and PARAS is appended last (`:4405`, `:2301-2318`). Measured on Af293:
* FmqA (AFUA_6G12080, BGC_045, fumiquinazoline): antiSMASH `4clBza` confidence 1.0 (RAIChU: `**Unknown**`), Stachelhaus-NN `Ala` used in the assembly, PARAS `anthranilic acid` 0.915 kept only in `structure_alternatives` rank 2. Published chemistry: anthranilate + L-Trp + L-Ala.
* Across 18 A domains, PARAS differs from the chosen substrate at 10; at 8 its confidence is 0.10-0.26, where the current order is reasonable. Two are not: FmqA anthranilic acid 0.915 and BGC_035_NC_007198.1 alanine 0.653 against the chosen Pro.
* `confidence` is 1.0 for antiSMASH at 10 domains and for Stachelhaus-NN at 5, while PARAS reports a vote fraction.

Literature: Terlouw et al. 2026 (JACS Au, doi:10.1021/jacsau.5c01636) report about 70% (PARAS) and 66% (PARASECT) observed accuracy on fungal A domains versus about 23% for AdenPredictor, and a drop on taxonomy-stratified splits.

## Task
1. Add `score_type` to every predictor call: `vote_fraction` (PARAS), `interaction_probability` (PARASECT), `match_rank` / `none` (Stachelhaus-NN, antiSMASH, MASPR). Never compare across types implicitly.
2. Selection rule (config `chemical_structure.substrate_selection`, default documented as a numbered decision):
   * among drawable calls, prefer the one with the highest calibrated score when a calibrated score exists above a configurable floor (proposed 0.60, to be calibrated);
   * otherwise keep the present rank order;
   * record `selection_basis` per domain.
3. Emit a warning when the substrate used in the assembly differs from the headline call, and when a non-drawable call outranks a drawable one.
4. Plausibility flag: substrates absent from fungal NRPS chemistry (halogenated benzoates and similar) are marked `implausible_for_taxon` and never silently win.

## Acceptance criteria
* On Af293, BGC_045 module 1 resolves to anthranilate, or the run records why not; the diff of all 4 assembled SMILES is reviewed in the PR.
* Every predictor call carries `score_type`; no code path compares a constant with a probability.

## Validation / tests
Fixtures from the four assembled Af293 loci; a regression asserting selection on the FmqA call set. Against characterised fungal NRPS products, report how many assembled cores match the literature monomer set.
