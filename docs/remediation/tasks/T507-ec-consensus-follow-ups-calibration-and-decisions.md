# T507 · EC consensus follow-ups: the calibration measurements and the open decisions

**Status:** item 4 done (branch t512-t507-t510-reference-reading-small-follow-ups, commit `T507` of this branch): no edit, the `7.` prefix stays; T539 removed the cause and the pinned ENZYME class 7 and the TCDB data confirm the prefix. Item 1 lives in T441, items 2 and 3 are done and item 5 is void (see the Board review)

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

## Outcome (item 4, 2026-11-07)

**The `7.` EC prefixes of `tcdb_transport_system` (and `tcdb_putative_transport_system`) stay.** The class map, and so `reconciliation_version`, is not touched; the reasons are tests now.

* The cause is gone. T474's two oxidoreductase vetoes were on proteins that TCDB class 5 (transmembrane 1-electron carriers) named `tcdb_transport_system`. T539 (class map 1.6.0) lets only the solute subclasses
  1.A, 1.B, 2.A and 3.A cast the vote that names the class (`transport_calls.yaml`: `non_solute_subclasses` 1.C, 1.I, 3.D, 4, 5), so a class 5 row names no class and the gene has nothing to contradict its EC.
  A re-read of the Af293 tree of 2026-10-23 with the current code has no class veto (a); the pre-T539 run had two.
* The pinned ENZYME release (02-Sep-2026) numbers the transporters the voting subclasses hold in class 7: 98 active ECs (7.1 15, 7.2 32, 7.3 7, 7.4 14, 7.5 14, 7.6 16), and 77 transferred entries
  point into it, so an EC written with its pre-2018 number reaches the veto already normalised (T489: 3.6.3.8 to 7.2.2.10, 3.6.3.14 to 7.1.2.2).
* The data agree: of the 438 Swiss-Prot Fungi entries TCDB lists in a voting family (not on T539's exclusion list), 27 carry an EC of class 7 (14 in 7.2, 7 in 7.6, 4 in 7.1, 2 in 7.4) and 6 carry another:
  P17255 (V-ATPase VMA1, the intein's `3.1.-.-`), P32839 (BCS1) and P36016 (LHS1) `3.6.1.-`, and P38993, P43561, Q09920 (the multicopper oxidases FET3, FET5, fio1; 1.16.3.1 and `1.-.-.-`). A `1.` prefix would
  let an oxidoreductase EC through on every porter (the case `test_an_oxidoreductase_ec_on_a_porter_is_still_vetoed` pins); the six are handled, if they ever matter, by T539's list of entries that hold an enzyme
  (`resources/tcdb/transport_calls.yaml`, written by `tests/benchmark/tcdb_transport_calls.py`), not by the prefix. That change is not made: it is a case to take up if a genome ever shows one.
* Tests: `tests/test_ec_transport_class.py` (5, synthetic rows and a synthetic ENZYME release that holds three translocase numbers).
