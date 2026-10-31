# T626 · A real BGC Mining run into a fresh layout-2 tree through the three entry points, and the duplicates T624 left

**Status:** todo (split from T624)

**Feature:** layout 2, fresh run · identical tool files

Python + Snakemake · effort M · depends on: T624

## Remaining
1. A real BGC Mining tool run (antiSMASH, f-BGM, FunBGCeX, icsBGC) into a fresh layout-2 tree on the smallest input through the CLI (`funsuite bgc-mining`), a web job and `snakemake`, compared file by file; T623 and T624 verified each writer by unit tests, `snakemake -n`, a real Snakemake `final_output` job and real `consolidate`, `bgc-annotate`, `merge-reports`, `export` runs on migrated copies. Check on that run that BiG-SCAPE's database, FunBGCeX's `all_clusters/` and f-BGM's staging are moved at the end of the run.
2. The identical files of the tools themselves that `find_duplicates` still lists on NC_007199.1: FunBGCeX's `allBGCs.csv` against `results/<stem>_results/BGCs.csv` and its `data/` viewer assets against `HTMLs/{js,img,css}` (`allBGCs.html` reads `data/`), antiSMASH's FIMO tables of genes with the same hit, two identical hint drawings of different BGCs. Decide which are tool output to keep and which a user should not store twice.
