# T625 · Positions for the genes of a MIBiG 5.0rc1 entry, so its Synteny figure can be drawn to scale

**Status:** todo (split from T615)

**Feature:** setup `curated_bgc` · BGC Annotate · web `SyntenyTab`

## Why

T615 draws a `mibig_entry_similarity` match with the entry's gene ORDER only: the curated MIBiG table (`mibig_entries.jsonl`) holds no gene position (gene annotations have protein id, symbol, product and functions; only `genes_to_add` has locations, 74 entries, none of them a protein of the `refhits` database). The positions exist in the KnownClusterBlast 5.0 build (`<antiSMASH databases>/knownclusterblast/5.0/proteins.fasta`: `>BGC0000003.3|c1|12402-21474|-|BAD97694.1|Aft9-1|BAD97694.1`, the `kcb_data` basis) and in the NCBI records the 29 translated entries come from.

## Task

Decide the source (the KCB 5.0 headers, which the `kcb_mibig5` setup tool installs and verifies, or a new pinned column of the curated table built offline from them), add `target_start` / `target_end` / `target_strand` with `position_basis` `kcb_data` (or `genbank`) to the entry's genes, write them on the pairs of `mibig_entry_similarity` rows, and check (on all 452 entries) that the refs.tsv order T615 uses equals the position order. The web already draws to scale when every pair has a position.

## Acceptance

BGC_007a's BGC0003307 entry is drawn to scale on NC_007199.1; a table without positions still gives the order-only figure.
