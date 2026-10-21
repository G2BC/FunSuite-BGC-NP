# Real FunBGCeX fixture: *A. fumigatus* Af293, chromosome 6

Genuine `allBGCs.csv` and per-protein `<genome>_analysis.csv` of the upstream FunBGCeX package
(https://github.com/ydmatsd/funbgcex), written through the FunSuite wrapper (`funsuite funbgcex`, the
`funbgcex_mining` rule of the Snakemake workflow), not a hand-written approximation. `tests/test_consolidation.py`
(T166, T327) binds the FunBGCeX parser to them: the whole output parses with no note, every BGC gets the core
proteins the analysis file calls inside its span (their classes make up its `Core enzymes` exactly), and the tests
that cut or change a file name what they spoiled.

## Provenance

| item | value |
| --- | --- |
| tool | FunBGCeX 1.0.1 (`workflow/envs/funbgcex.yaml`, named env `funsuite-funbgcex`) |
| input | *Aspergillus fumigatus* Af293 chromosome 6, record `NC_007199.1` (4.0 Mb, 1248 proteins), GenBank |
| command | the launcher the wrapper writes into `funbgcex_manifest.json`: `python -m funsuite_bgc_np.funbgcex_launcher <staged gbk dir> <output dir> -m all -g 2500 -bg 15000 -ml 200 -n 20 -mi 50 -ag 0 -w 1 --csv` |
| run date / runtime | 2026-09-30, 16 s, as one rule of the default workflow (`snakemake --use-conda`, 10 cores) |
| result | 10 BGC rows `BGC1`-`BGC10`, all on scaffold `NC_007199` (the GenBank LOCUS name, without the version: T107). Six carry a "Similar BGC" entry of the FunBGCs database (`FBGC00189`, `FBGC00814`, `FBGC00341`, `FBGC00058`, `FBGC00343`, `FBGC00001`), four have `-`. The analysis file calls 14 of the 1,248 proteins core, every one inside a BGC: `BGC8` holds `AFUA_6G09660` (`NRPS`) and `AFUA_6G09770` (`chimeric TS`), `BGC10` three, `BGC9` two, the others one each (`BGC2`'s is a `RiPP PP`) |

## Files

| file | what |
| --- | --- |
| `allBGCs.csv` | verbatim, with upstream's pandas index as its first (unnamed) column |
| `results/NC_007199.1_results/CSVs/NC_007199.1_analysis.csv` | the proteins of every BGC's span (on its scaffold, wholly inside `Start position` .. `End position`) and the protein just before and after each span, 81 of 1,248 rows, with upstream's index and the columns `locus_tag`, `scaffold`, `start` (0-based, as upstream writes it), `end`, `length`, `BP`, `core`, `domain_organization`, `repeated_sequence`, `repeat_count`, `Pfam`, `known_homologue_identity`, `known_homologue full name` and `known_homologue FBGC or FPROT ID` (upstream's order; the RiPP repeat and homologue columns were added in T372, the other columns' values are unchanged); made by `python tests/fixtures/funbgcex/trim_analysis_csv.py <funbgcex output dir> tests/fixtures/funbgcex` (the same input gives the same bytes) from the same run's file (card T269's tree, 2026-10-20). **Tracked with `git add -f`**: `.gitignore` ignores `*.csv` and every directory named `results/` |
| `trim_analysis_csv.py` | the script that made the trimmed analysis file |

Left out: `funbgcex_manifest.json` (its `command` holds the absolute paths of the scratch tree the
run was made in; the tests write a manifest with the version `1.0.1`), `allBGCs.html`,
`all_clusters/`, `data/` (the HTML report's assets), `_staged_gbk.log`, the other 1,167 proteins and the other 17
columns of the analysis file (the `sequence`, `known_homologue`, the homologue's source and metabolite, and the
conservation, duplication and housekeeping columns), its `<genome>_analysis_modified.csv` twin, and the rest of `results/NC_007199.1_results/` (`BGCs.csv`, the BGC GenBank files,
the HTML pages, the log).
