# Real FunBGCeX fixture: *A. fumigatus* Af293, chromosome 6

Genuine `allBGCs.csv` of the upstream FunBGCeX package (https://github.com/ydmatsd/funbgcex),
written through the FunSuite wrapper (`funsuite funbgcex`, the `funbgcex_mining` rule of the
Snakemake workflow), not a hand-written approximation. `tests/test_consolidation.py` (T166) binds
the FunBGCeX parser to it: the whole file parses with no note, and the tests that cut it name the
row they drop.

## Provenance

| item | value |
| --- | --- |
| tool | FunBGCeX 1.0.1 (`workflow/envs/funbgcex.yaml`, named env `funsuite-funbgcex`) |
| input | *Aspergillus fumigatus* Af293 chromosome 6, record `NC_007199.1` (4.0 Mb, 1248 proteins), GenBank |
| command | the launcher the wrapper writes into `funbgcex_manifest.json`: `python -m funsuite_bgc_np.funbgcex_launcher <staged gbk dir> <output dir> -m all -g 2500 -bg 15000 -ml 200 -n 20 -mi 50 -ag 0 -w 1 --csv` |
| run date / runtime | 2026-09-30, 16 s, as one rule of the default workflow (`snakemake --use-conda`, 10 cores) |
| result | 10 BGC rows `BGC1`-`BGC10`, all on scaffold `NC_007199` (the GenBank LOCUS name, without the version: T107). Six carry a "Similar BGC" entry of the FunBGCs database (`FBGC00189`, `FBGC00814`, `FBGC00341`, `FBGC00058`, `FBGC00343`, `FBGC00001`), four have `-` |

## Files

| file | what |
| --- | --- |
| `allBGCs.csv` | verbatim, with upstream's pandas index as its first (unnamed) column |

Left out: `funbgcex_manifest.json` (its `command` holds the absolute paths of the scratch tree the
run was made in; the tests write a manifest with the version `1.0.1`), `allBGCs.html`,
`all_clusters/`, `data/` (the HTML report's assets) and `_staged_gbk.log`.
