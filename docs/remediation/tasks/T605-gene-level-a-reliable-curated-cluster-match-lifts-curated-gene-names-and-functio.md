# T605 · Gene level: a reliable curated cluster match lifts curated gene names and functions to the syntenic orthologue (`syntenic_ortholog` relation)

**Status:** done (branch t605-syntenic-ortholog-names, base t604-profile-curated-compounds; unit tier, web tests and build green; verified live on a copy of results/NC_007199.1 re-derived from cache, no tool run, every input product blanked in the copy; not verified: a tree with eggNOG, HIT-EC and KofamScan (the N1 name beside N1b), the T443c whole-genome split, web rendering of the new rung in a browser, Snakemake beyond the existing dry run)

**Feature:** BGC Annotate · `taxon_relation` / naming ladder (T475, T476) · curated pack 2026-10-30, lane Annotation

Python · effort M · depends on: T600, T437, T476

## Why this card exists

On Af293, gliP reaches E1 because RefSeq's product name is kept (T475). A new strain or a de novo annotation (Step 0) gives "hypothetical protein", and pairwise identity is then the only support for a curated name. Inside an S1/S2 match, a pair is supported by identity and by its position in a collinear, complete locus: positional orthology, which is stronger evidence than a best hit alone. FunBGCs supplies a curated name for every reference gene (5,630 CDS), and MIBiG supplies functions with knock-out or assay evidence for 152 gene annotations.

## Task

1. A `syntenic_ortholog` qualifier on the `ref_hit` rows that are pairs of an S1/S2 match: the match id, label, |τ| and the pair's identity. T437's relation and T438's E1 gating read it.
2. The naming ladder (T476) gains a rung, below an informative input product (T475), for a curated reference name carried by a `syntenic_ortholog` pair. The enzyme name from ENZYME (T489) still wins where the EC consensus holds.
3. MIBiG gene functions with evidence become role evidence for the paired query gene, keeping the original evidence code and reference.

## Acceptance

On a copy of NC_007199.1 with every product set to "hypothetical protein", the 12 gliotoxin genes get names from FBGC00058/BGC0003307 (gliT … gliZ) through `syntenic_ortholog`. An unpaired gene inside the locus is not named by this rung.

Verify: unit tier; T476's remeasure script.


## Outcome

Built on branch `t605-syntenic-ortholog-names` (base `t604-profile-curated-compounds`). Spec `docs/bgc_annotate.md` §31 item 9, §6.2 P18, §29; data dictionary §8.B (the qualifier) and the thresholds line.

- **`bgc_annotate/syntenic_ortholog.py`** (`funsuite-heuristic:syntenic-ortholog`, pure): `syntenic_genes` reads the pairs of one BGC from its BGC-level rows (the `curated_match` record with T601's facts and the entry rows of `reference_homology`): a record counts when it is S1 or S2 and holds the facts, a source record when it decides (D-C3) and its own label is S1 or S2, a pair at `syntenic_min_pair_identity` (new, 0.30 = the pairs' own floor, provisional until T607). `stamp_rows` writes the qualifier `syntenic_ortholog` (record, label, |tau|, identity, loci, the row's own `taxon_relation` and `non_independent`) on the `ref_hit` rows that are pairs.
- **The stamp** is written by the runner (`_stamp_syntenic_evidence`, after every annotator is done, like T493's KO qualifiers), in place, never in a cache; ids do not hash it. T437's relation and T438's E1 gate are unchanged (the stamp carries the relation; no level moves).
- **Rung `N1b_syntenic_curated_name`** (P18 rule version 2): between N1 and N2. Input product (T475) wins, ENZYME's name (N1) wins, an unpaired gene is never named; MIBiG-with-evidence before FunBGCs, then identity. The three naming tables keep their `curation_status`.
- **P1 `syntenic_ortholog` role vote** (policies 1.31.0): MIBiG function categories with evidence of a paired reference gene give a role through the vocabulary's role table, as one vote of kind `syntenic`, at the pair's own row level held to E3, below a class and a core call, no part in P10's contradiction, a P1 conflict where it differs from the winner, P6, P12 and P7's gate as for a reference vote. FunBGCs gives names only. **Can change:** `predicted_product` (and `product` where the input is uninformative) of a paired gene; the `role` of a gene in an S1 or S2 BGC that a class gives none. **Cannot change:** level, class, flags, EC, S3 and S4, unpaired genes.
- **Web:** `PRODUCT_RUNG_LABELS` has the rung ("curated name of the syntenic ortholog"); `geneProduct()` words it from the record (test added).
- **Tests:** `tests/test_syntenic_ortholog.py` (29 tests on tiny synthetic records: pairs, stamp, rung, vote, 5 mutants of the preconditions); the three tests that pinned P18 rule version 1 moved to 2; `annotationRecord.test.mjs` pins seven rungs and the new rung's words.

### Measured (2026-10-31, copy of the user's `results/NC_007199.1`, re-derived from cache with antismash_harvest, context_ingest, reference_homology and curated_match, no tool run; every input product set to `hypothetical protein` in the copy's `consolidated/fungi_bgc_consolidated.json`)

- 59 pairs in the four S1 BGCs (BGC_003, BGC_007a, BGC_008, BGC_009), 59 `ref_hit` rows stamped.
- **Acceptance:** the 12 gliotoxin genes of BGC_007a (AFUA_6G09630 gliZ to 09740 gliT) are all named by N1b from FBGC00058 and BGC0003307 (gliT thioredoxin reductase, gliP nonribosomal peptide synthetase, gliG glutathione S-transferase, gliK gamma-glutamyl cyclotransferase ...); the unpaired genes of the locus (AFUA_6G09600, 09610, 09620, 09745 ...) are not.
- 33 genes of the S1 BGCs take N1b (BGC_003 7, BGC_007a 12, BGC_008 5, BGC_009 9), 19 of them with a name different from before; of the 177 genes the base names 62 (N4 40, N3 11, N2 11) and the branch 66 (N1b 33, N4 26, N2 5, N3 2): four genes with no name before (e.g. AFUA_6G09630, the gliZ transcription factor) get one.
- **No role, level or class moves** on the chromosome, with blanked and with real inputs; the four MIBiG pairs of BGC_008 with Knock-out and Activity-assay evidence do cast the vote (E3), and agree with their class. With the real input products no `product`, role or level changes; only `predicted_product_source` of the 33 genes.
