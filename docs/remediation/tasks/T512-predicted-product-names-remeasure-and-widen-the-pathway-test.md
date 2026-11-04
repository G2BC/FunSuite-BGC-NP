# T512 · Predicted product names: re-measure under T437 and T441, widen the pathway-specific test

**Status:** todo

**Feature:** BGC Annotate · naming · split off T476 (annotation pack 2026-10-28, lane Naming)

Python · effort S–M · depends on: T476 (policy P18), T437 (the taxon relation of a reference hit), T441 (leave-own-species-out) · spec `docs/bgc_annotate.md` §6.2 P18, §29

T476 built the ladder with two things it could not measure or finish, both recorded in its Outcome:

1. **The taxon relation and leave-own-species-out are not built.** A reference hit is `not_assessed` and takes the 0.80 identity row of
   `product_ref_min_identity_by_relation`, and the Af293 evaluation emulates leave-own-species-out by deleting the *A. fumigatus* rows from a copy of the cached
   references. When T437 writes the relation (`ec_consensus.reference_relation`, the one function it replaces) and T441 adds `--exclude-reference-taxon`:
   re-run `resources/naming/evaluate_product_names.py` on Af293 and on the held-out genomes of T441 under the real mode, replace the emulation's figures in §29
   item 10, and check that rung N3 names nothing from a same-strain hit when the mode is on. With the relation known, `R4` and `R5` hits transfer no name and
   scaffold classes can reach the N1 scaffold rule through decision 56's four-digit rows.
2. **The compound test is only as good as MIBiG's trivial names.** `mibig_compound_stems.yaml` lacks the intermediates (tryprostatin, fumitremorgin,
   chanoclavine, versiconal, fumagillol); N1 refuses the ECs of pathway-specific KEGG orthologs and N5 refuses flagged KOs to make up for it, but an N3 name at
   R0 and an N6 name can still carry an intermediate's name. Widen the list from a second, recorded source (KEGG COMPOUND names of the secondary-metabolite
   maps the KO specificity table already uses, or NPAtlas, pinned) and measure how many of the 745 Af293 names it changes.

Acceptance: the Outcome gives the Af293 name distribution and the three agreement figures under the real leave-own-species-out mode; the list's source and size are
recorded in `mibig_compound_stems.yaml` (or its successor) and its licence in `docs/third_party_licenses.md`; no predicted name of the Af293 evaluation carries a
compound or intermediate name outside N1's scaffold rule and N3 at R0.

## Board review (2026-11-04)

T437's relation is built (`product_ref_min_identity_by_relation`). Part 1 (re-measure under a hold-out mode) moves to T441; part 2 (widen `mibig_compound_stems.yaml`) can be done now, alone.
