# T624 · Results tree, what T623 left: the remaining `z_work/` moves, the SO names, a hashed manifest and the chromosome-sized check

**Status:** todo, decided (split from T623 on 2026-10-31; T612's D-O1 to D-O5 and board decision 70 apply)

**Feature:** `z_work/` · GFF3 type names · manifest · `funsuite export` on a chromosome

Python + Snakemake · effort M · depends on: T623 (see its Outcome)

## Remaining
1. **Working data still in the step folders** (T623 item 2, the part not done): BiG-SCAPE's `bigscape.db` and `*_full.network` (`consolidation/etl.py`, `bigscape.py`: what reads the network is `metadata.bigscape.edges`, check before moving), MetaEuk's and miniprot's intermediates in Step 0's `raw/` (decide which files are raw output, kept, and which are working data), FunBGCeX's second cluster folder (`all_clusters/` against `results/<stem>_results/BGCs/`, the parser and `bigscape_input_files` read one of them), and the layout-1 writers of these moves (a layout-1 tree keeps them where they are). Each: stash through `results_layout.stash_in_work`, record the move in the tool's run record, a migration rule like `BGC_ANNOTATE_WORK_NAMES`, `find_duplicates(tree) == []` on a copy of SSB000082.1 with the tool's real output.
2. **SO type names**: `gene_cluster` (the consolidation's BGC lines, `consolidation/etl.py` and `final_output.py`) and `protein_hmm_match` (Step 0's `pfam_scan.py`, `family_loci.py`) are not terms of SO release v3.1 (`resources/schema/so_terms.tsv`; `so.obo` sha256 `c10313d4...`). Decide the names (`region` SO:0000001 with an attribute for the BGC kind, `protein_match` SO:0000349 with the method in the source column) and change the writers, the GenBank-to-GFF3 readers, the web and the tests together; `gt gff3validator` stays valid.
3. **A hashed manifest** at the end of a run: `refresh_manifest` writes sizes only (`hashed: false`) because a run's caches are large; hash everything outside `z_work/` and `trash_to_review/`, and let `funsuite results manifest` verify.
4. **Chromosome-sized check** of `funsuite export` (and of a layout-2 Snakemake/web run) on a copy of `results/NC_007199.1`: time and the size of the GBK and GFF3 (needs the user's permission: Fast & Cheap Tests Rule).
5. A real BGC Mining tool run into a fresh layout-2 tree through the three entry points (CLI `funsuite bgc-mining`, a web job, `snakemake`) on the smallest input, compared file by file: T623 verified each writer by unit tests, `snakemake -n` of both configs, a real Snakemake `final_output` job and real `consolidate`, `bgc-annotate`, `merge-reports` and `export` runs on a migrated copy of SSB000082.1, but did not re-run antiSMASH, f-BGM, FunBGCeX or icsBGC.
