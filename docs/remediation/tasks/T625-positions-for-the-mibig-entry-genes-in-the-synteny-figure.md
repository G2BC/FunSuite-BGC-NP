# T625 · Positions for the genes of a MIBiG 5.0rc1 entry, so its Synteny figure can be drawn to scale

**Status:** done (t625-mibig-entry-positions; unit tier, ruff, web tests+build, live build of the table into a scratch root and BGC_007a's BGC0003307 drawn to scale in headless Chrome at 1280/390 px, light/dark; not run: a full `funsuite setup` rebuild in the main checkout)

**Feature:** setup `curated_bgc` · BGC Annotate · web `SyntenyTab`

## Why

T615 draws a `mibig_entry_similarity` match with the entry's gene ORDER only: the curated MIBiG table (`mibig_entries.jsonl`) holds no gene position (gene annotations have protein id, symbol, product and functions; only `genes_to_add` has locations, 74 entries, none of them a protein of the `refhits` database). The positions exist in the KnownClusterBlast 5.0 build (`<antiSMASH databases>/knownclusterblast/5.0/proteins.fasta`: `>BGC0000003.3|c1|12402-21474|-|BAD97694.1|Aft9-1|BAD97694.1`, the `kcb_data` basis) and in the NCBI records the 29 translated entries come from.

## Task

Decide the source (the KCB 5.0 headers, which the `kcb_mibig5` setup tool installs and verifies, or a new pinned column of the curated table built offline from them), add `target_start` / `target_end` / `target_strand` with `position_basis` `kcb_data` (or `genbank`) to the entry's genes, write them on the pairs of `mibig_entry_similarity` rows, and check (on all 452 entries) that the refs.tsv order T615 uses equals the position order. The web already draws to scale when every pair has a position.

## Acceptance

BGC_007a's BGC0003307 entry is drawn to scale on NC_007199.1; a table without positions still gives the order-only figure.

## Decided

User, 2026-10-31: **Pinned column at setup (Recommended).** The positions are a pinned column of the curated MIBiG table (`protein_positions`, `position_basis` `kcb_data`), built by `funsuite setup --tools curated_bgc` from the KnownClusterBlast 5.0 files of `kcb_mibig5` (which `curated_bgc` now requires). One reader at run time (the curated table), rebuilt offline.

## Outcome

- KCB `proteins.fasta` header (verified on the installed file, 42,928 records): `>BGC0003307.1|c1|1211-2273|-|AAW03299.1|GliT|AAW03299.1`. Field 5 is the protein id for some entries and the locus tag for 223 of 451, so the genes are tied to the `refhits` proteins **by sequence** within the entry: 451 of 451 entries with proteins tie completely, 0 without positions (`curated_bgc/mibig_positions.py`).
- The refhits order is not the cluster order for 103 of the 451 entries (T615's `target_order` was wrong for them); with positions `target_order` is the place by start.
- Builder version 3 -> 4 (the pre-flight asks for setup again; its manifest records `kcb`, the installed build must match). `mibig_entry_similarity` writes `target_start`/`target_end`/`target_strand`, `position_basis` `kcb_data`, `entry_position_basis` `kcb_data`; a table row without positions keeps `mibig_protein_order`. The web needed no new reader: `utils/syntenyPairs.ts` draws to scale; only the caption names the frame.
- Live: BGC_007a_NC_007199.1 to BGC0003307, 12 of 12 pairs positioned, |tau| 1.00 (reference lies the other way round), 12 polygons drawn to scale.
