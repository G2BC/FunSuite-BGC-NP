# T507 · EC consensus follow-ups: the calibration measurements and the open decisions

**Status:** todo

**Feature:** BGC Annotate · reconciliation P17 · split off T474 (annotation pack 2026-10-28, lane EC)

Python · effort M · depends on: T441 (leave-own-species-out), T460 (minimum n), T437 (taxon relation), T445 (claim-level ECO) · spec §6.2 P17, §23 item 13

T474 built the EC consensus (policy P17, policies 1.15.0, `bgc_annotate/ec_consensus.py`) and the code path that calibrates it (`bgc_annotate/ec_calibration.py`: `calibrate`, `sweep`).
What it could not do, because the cards it depends on are not built:

1. **Measure it.** Run `ec_calibration.calibrate` and `sweep` on T441's held-out Swiss-Prot Fungi set (ECs with an experimental `CATALYTIC ACTIVITY` line, T445's rule; `Truth(gene, ecs, identity)` is the
   input) for the consensus and each family, by identity bin (< 0.30, 0.30-0.50, 0.50-0.70, >= 0.70) and EC depth, with `min_n` from T460, and the HIT-EC sweep `ec_ml_min_probability` 0.4, 0.5, 0.7, 0.9.
   Then set `ec_consensus_min_families`, `ec_consensus_min_depth`, `ec_ml_min_probability`, `ec_ref_min_coverage` and the family rows of `ec_depth_by_relation` from the numbers (a policy-version bump each).
2. **Replace `reference_relation()`** with T437's taxon relation of a reference hit; until then every hit takes the R4 row (a self-hit at identity 1.0 proposes three fields, so a complete EC needs two other families).
3. **Decide whether REF reads only experimental ECs.** It reads every EC of the best Swiss-Prot Fungi hit (3,470 of 38,451 entries have an experimental EC, T490); the evidence codes are in each source's note.
   T441's measurement says what an `ec_experimental` restriction does to precision and recall.
4. **The class map and the class-prefix veto.** Two of the three class vetoes on Af293 are oxidoreductases on proteins whose only class is `tcdb_transport_system` (TCDB class 5, redox carriers): its `ec_prefixes`
   (`7.`) leave no room for them. Whether the class takes `1.` (or the veto skips a class that only a TCDB family row gives) is part of the class-map curation (card T348).
5. CLEAN and DeepECtransformer (T286) join the ML family when they exist: one member each, no change to the rule.

Acceptance: the Outcome tabulates, per family and for the consensus, precision and recall in each cell (or "not assessed"), the sweep, and the settings changed with the numbers that moved them.

## Board review (2026-11-04)

Item 2 is done (T437: `ec_consensus.reference_relation`); item 3 is decided (decision 63, T526: `ec_ref_require_shown_activity` False). Item 1 (calibration) moves to T441. Item 5 is void: T286 was closed. Item 4 (the `7.` `ec_prefixes` of `tcdb_transport_system` in the class map) stays here.
