# T605 · Gene level: a reliable curated cluster match lifts curated gene names and functions to the syntenic orthologue (`syntenic_ortholog` relation)

**Status:** todo (pack id T594, renumbered at import)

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
