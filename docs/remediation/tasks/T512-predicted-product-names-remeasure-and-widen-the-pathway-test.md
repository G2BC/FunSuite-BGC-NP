# T512 · Predicted product names: re-measure under T437 and T441, widen the pathway-specific test

**Status:** done, part 2 only (branch t512-t507-t510-reference-reading-small-follow-ups, commit `T512` of this branch; the compound list is widened from the curated tables and measured on names and kept trees; part 1 is T441's; three of the five named intermediates are not in any curated table and are card T735)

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

## Outcome (part 2, 2026-11-07)

`mibig_compound_stems.yaml` is version 1.1.0: **828 stems** (404 before, none lost) from 1,842 compound names, written by `build_compound_stems.py` through the typed reader of `curated_bgc` (the
installed `compounds.tsv` and `mibig_entries.jsonl`, whose sha256 the file records, with the builder version and the FunBGCs data commit). The names are the name and synonyms of every
`compounds.tsv` row (MIBiG active and retired fungal entries, FunBGCs: 1,537), of the compounds of the fungal entries of every status, pending ones included (1,356), and of the
products of their `biosynthesis.paths` (46). `antibiotic` joins the generic words. The file stays `curation_status: auto`.

* The card asked for KEGG COMPOUND or NPAtlas as the second source; the instruction of this run was the installed curated tables, so those are the sources. Of the five intermediates the
  card names, **fumitremorgin (FunBGCs) and chanoclavine (the pending entry BGC0003161) are in; tryprostatin, versiconal and fumagillol are not**: no curated table names them (MIBiG lists
  the final compounds and a few pathway products). That, and the acceptance line "no predicted name of the Af293 evaluation carries an intermediate's name", stay open as T735.
* Measured without a pipeline run (`docs/bgc_annotate.md` §29 item 14): the pathway test refuses 74 of ENZYME's 6,939 accepted names (34 before), 197 of the 28,453 KOfam definitions (125) and 467 of the
  38,451 Swiss-Prot Fungi names (276). The Af293 tree of 2026-10-23 re-read with the current code changes no predicted name, and none of the 1,205 names of 138 Starship trees carries a
  new stem. Both kept trees lack the rows rungs N3 and N5 need (Af293) or hold no pathway genes (Starships): the real effect on a complete Af293 set of rows is T441's evaluation.
* `reconciliation_version`: its first part (the policies as applied, which hold the naming tables' sha256) moves; the class map and the vocabulary do not. A reading-only change: no annotator
  tool runs and no cache key changes (the tables are read by reconciliation).
