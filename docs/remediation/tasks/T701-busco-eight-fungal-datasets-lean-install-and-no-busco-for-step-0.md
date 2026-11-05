# T701 · BUSCO: the eight fungal datasets of decision 80, a lean install, and no BUSCO for a Step 0 run

**Status:** todo (decision 80, 2026-11-05; follows T691 and T692)

**Feature:** BGC Annotate (Step 2) · resistance submodule · setup asset `busco_lineages` (T691) and annotator `self_resistance` (T692)

## Why this card exists

T691 installs five BUSCO odb12.2 datasets (four Pezizomycotina classes and `ascomycota_odb12.2` as the fallback: 4.2 GB downloaded, 8.8 GB on
disk), and T692's pre-flight demands them on every BGC Annotate run. The user's answers of 2026-11-05 (decision 80) change three things.

## What was measured (2026-11-05)

From the BUSCO data server's `file_versions.tsv` (`https://busco-data.ezlab.org/v6/data/`, 1,248 lines; 324 lineage datasets), the odb12.2
Eukaryota datasets whose taxon lies under Fungi (NCBI taxid 4751) in the pinned taxdump: **44**, 17.92 GB of archives (`aculeata` and
`drosophila` are insect datasets whose names are also fungal genus names, and are not counted). The eight decision 80 names, archive sizes
read by HEAD request:

| Dataset | Rank | Archive |
| --- | --- | --- |
| `fungi_odb12.2` | kingdom | 995 MB |
| `ascomycota_odb12.2` | phylum | 1,669 MB |
| `basidiomycota_odb12.2` | phylum | 464 MB |
| `eurotiomycetes_odb12.2` | class | 648 MB |
| `sordariomycetes_odb12.2` | class | 946 MB |
| `dothideomycetes_odb12.2` | class | 570 MB |
| `leotiomycetes_odb12.2` | class | 403 MB |
| `agaricales_odb12.2` | order | 362 MB |
| **total** | | **6.06 GB** |

## Task

1. **The set.** `resources/busco/lineages.yaml` pins the eight datasets above (version, md5 from `file_versions.tsv`, size, sha256 computed on
   the download, marker count reproduced from `dataset.cfg`), as T691 pins its five. `fungi_odb12.2` becomes the fallback.
2. **The selection** walks the sample's NCBI lineage upwards and takes the first installed dataset (T691's `select_lineage`): a Pezizomycotina
   class set, else `agaricales`, `basidiomycota` or `ascomycota`, else `fungi`; a lineage outside Fungi, or one that cannot be resolved, takes
   `fungi_odb12.2` with the reason recorded. Rename the fallback statuses so they stay true (no status may say "ascomycota" for the kingdom set).
3. **A lean install.** Keep on disk only what T692 reads: `hmms/`, `scores_cutoff`, `lengths_cutoff`, `dataset.cfg` and
   `links_to_ODB12.2.txt` (check T692's readers for anything else they open). The archive is still downloaded whole and checked by md5 and
   sha256 first; the members kept are extracted from it unchanged (the data are CC BY-ND 4.0: nothing is edited or shipped), the tree
   digests of the manifest are of what is kept, and the docs say what was left out and why. Report the disk size before and after.
4. **No BUSCO for a Step 0 run.** `required_tools_for_step("bgc_annotate", ...)` leaves `busco_lineages` out when the input is a Gene
   Prediction single sequence (`metadata.input_from_step` `gene_prediction`) on every path (CLI, web job, Snakemake `onstart` gate); the
   annotator records `not assessable: single_sequence_input` as T692 built it and opens no BUSCO file. A genome input still requires it.
   Name the function the three paths share, and test each path.
5. **A host that installed T691's five** keeps working: setup installs the three new datasets and leaves the kept ones; a pin that moved is
   re-installed. Say what `funsuite setup --tools busco_lineages` downloads on such a host.
6. Docs: `docs/bgc_annotate.md` §33, `README.md` and `CLAUDE.md` rows, `docs/linux_host.md` (the EBC batch needs no BUSCO for Starships).

## Files

`src/funsuite_bgc_np/busco_lineages.py`, `src/funsuite_bgc_np/resources/busco/lineages.yaml`, `src/funsuite_bgc_np/setup_tools.py`,
`src/funsuite_bgc_np/bgc_annotate/self_resistance.py`, `src/funsuite_bgc_np/server/pipeline_runner.py`, `workflow/rules/common.smk`,
`tests/test_setup_busco_lineages.py`, `tests/test_annotation_self_resistance.py`, `docs/bgc_annotate.md`.

## Decided

Decision 80 (the user, 2026-11-05): "follow recommendation + basidiomycota + ascomycota + agaricales" (the eight datasets above); a Step 0 run
leaves BUSCO out of its pre-flight.

## Outcome

(empty until the card is run)
