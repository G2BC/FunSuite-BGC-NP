# T701 · BUSCO: the eight fungal datasets of decision 80, a lean install, and no BUSCO for a Step 0 run

**Status:** done (branch t701-busco-eight-datasets-lean-step0, tip of the branch; the eight datasets are pinned from archives downloaded from the real server, the lean install and the T691-host path ran with the real setup code (a local `file://` mirror for all eight, the real HTTPS server for Agaricales), the selection ran against the real taxdump, Af293 reproduced 145 of 145 rows on the lean Eurotiomycetes set; unit tier 11,923 passed and 2 failed (the two Ctrl-C tests of `test_starbase_batch.py`, which pass alone); not verified: the web and Snakemake paths end to end (their pre-flight lists are tested through the real `onstart` body and the worker with a recording stand-in), Linux, the three new archives over the setup code's HTTP for all eight)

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

Built 2026-11-05 on `vr-pack-wave6`. Decision 80 (the user): eight BUSCO datasets, only what the test reads on disk, and no BUSCO check for a Step 0 run.

**What changed.**

- `src/funsuite_bgc_np/resources/busco/lineages.yaml`: eight pins (`fungi_odb12.2` is the fallback; `basidiomycota_odb12.2` and `agaricales_odb12.2` are new; `ascomycota_odb12.2` stays as a phylum set), each with the dated version and md5 of the server's `file_versions.tsv` (re-read 2026-11-05: the same bytes as 2026-11-04), size, a sha256 computed on the download, the marker count reproduced from `dataset.cfg` (`fungi` 1,019, `basidiomycota` 1,811, `agaricales` 3,186), `archive_files` / `archive_bytes` (the whole archive) and `files` / `bytes` / `listing_sha256` / `content_sha256` of the KEPT files. The five old pins were re-derived from the T691 archives with the module's own `tree_report`: archive size, md5 and sha256 equal T691's.
- `src/funsuite_bgc_np/busco_lineages.py`: `is_kept` (the five members the package reads), `tree_digests(keep=)`, a lean `unpack_dataset` (every member of the archive checked, only the kept ones written, the archive's file and byte counts asserted against the pin), `Unpacked`, `BUILDER_VERSION` 2, the manifest's `kept` record, the bootstrap announcement (how many datasets, which, how many GB), and the selection: `LINEAGE_MATCH` (`lineage_match`) and `FALLBACK_KINGDOM_SET` / `FALLBACK_OUTSIDE_FUNGI` / `FALLBACK_NO_LINEAGE`, `in_fungi` in place of `in_ascomycota`. No status or reason names a phylum for a sample outside it.
- `Annotator.required_tools_for(input_from_step)`, `annotator_tools(names, input_from_step)`, `tools_left_out_for_input`, `required_tools_for_step(..., input_from_step=)`; `SelfResistance.required_tools_for` is `()` for `gene_prediction`. The CLI passes `scope.input_from_step` (the report's `metadata.input_from_step`), the web job whether it runs Gene Prediction, and the Snakemake `onstart` gate `gene_prediction.enabled`, which decides the input kind of the whole run (Snakemake cannot read a report that does not exist when the gate runs). The CLI and the job log say what they left out.
- Docs: `docs/bgc_annotate.md` §33.5, §33.7 and the new §33.9 (wave 8: T693 holds §33.8); `README.md` (four rows and the setup bullet), `CLAUDE.md`, `NOTICE`, `docs/third_party_licenses.md`, `docs/data_dictionary.md` (§8.J5 lineage status), `docs/linux_host.md`, `config/README.md`, `config/config.yaml`, the `--annotators` help.
- Tests: `tests/test_setup_busco_lineages.py` (69 unit tests, about 7 s in all), `tests/busco_lineages_testkit.py` (five lineages, the pins computed over the kept files), `tests/self_resistance_testkit.py`, `tests/test_annotation_self_resistance.py` (41, a new class for the Step 0 pre-flight: the shared function, the CLI, a real `funsuite bgc-annotate` of a Step 0 tree with no dataset and no taxonomy installed, and a run that fails if any BUSCO reader or the taxonomy is touched), `tests/test_server_gene_prediction.py` (the web worker, ticked and unticked) and `tests/test_workflow_patterns.py` (the real `onstart` body with and without `gene_prediction.enabled`).

**Disk (measured, the real eight).** Archives 6.056 GB. Whole unpacked 12.07 GB; kept 5.47 GB (`du` of the install: 5.52 GB). T691's five: 8.85 GB whole, 4.20 GB kept (-52.6 %). Per dataset, kept against whole (MB): fungi 202 / 1,215; ascomycota 584 / 2,300; basidiomycota 371 / 869; eurotiomycetes 846 / 1,578; sordariomycetes 894 / 1,932; dothideomycetes 918 / 1,574; leotiomycetes 955 / 1,463; agaricales 705 / 1,135. (T691's estimate of 68 % saved was too high: the profiles are the bulk.)

**What `funsuite setup --tools busco_lineages` downloads on a host that installed T691's five.** The three missing archives, `fungi_odb12.2`, `basidiomycota_odb12.2` and `agaricales_odb12.2`: 1.82 GB, 1.28 GB kept. The five whole datasets pass the same checks (the pins describe the kept members, and a whole tree holds them) and are kept as they are; the manifest is rewritten. A dataset whose kept files differ from the pin is installed again, lean. Taking back the unread 4.65 GB of the five is a manual `rm -r` of a dataset directory and a rerun of setup (that archive is then downloaded again).

**Verified live (scratch only, `$SCRATCH/t701/`, never the main checkout).** (a) The three archives came from the real server (`curl -C -`, about 22 min together); md5 equals the server's for each; the maintainer function `tree_report` gave the pins. (b) The real `bootstrap_busco_lineages` over all eight archives through a local `file://` mirror: 43 s, every assertion held (archive file and byte counts, markers, 17,000-odd profiles opened with pyhmmer, digests), run-time pre-flight 0.6 s, deep sha256 5.3 s, `funsuite setup --check-only --tools busco_lineages` `ready`, exit 0. (c) A `cp -cR` of T691's five whole datasets and its builder-1 manifest: the pre-flight failed naming the builder version and the setup command; the real bootstrap fetched exactly the three new archives (19.8 s), printed `present ... every file this package reads` for the five, left their `prfl/` in place, and the pre-flight and the deep check then passed; the original install was untouched (manifest sha1 equal). (d) One dataset (Agaricales) through the real HTTPS server and the setup code: 502 s, the same md5 and sha256 as the first download, lean unpack, deep check clean. (e) Selection against `third_party/taxdump` (2026-10-01, read-only): Af293 Eurotiomycetes; *Fusarium graminearum* Sordariomycetes; *Botrytis cinerea* Leotiomycetes; *Zymoseptoria tritici* Dothideomycetes; *Agaricus bisporus* and *Coprinopsis cinerea* Agaricales; *Puccinia graminis*, *Ustilago maydis*, *Cryptococcus neoformans* Basidiomycota; *Saccharomyces cerevisiae* and *Candida albicans* Ascomycota (`lineage_match`, phylum); *Rhizopus delemar* and *Batrachochytrium dendrobatidis* `fungi_odb12.2` (`fallback_kingdom_set`); *Escherichia coli* `fungi_odb12.2` (`fallback_outside_fungi`); no taxid or an unknown one `fallback_lineage_not_resolved`; the integration test of the card passes against the same taxdump. (f) T692's Af293 tree (copied, 53 BGCs, 9,823 proteins) re-run with the lean Eurotiomycetes set on 3 CPUs: choice unchanged (`eurotiomycetes_odb12.2`, `lineage_match`), 140.6 s, 17 candidate genes in 14 BGCs and 128 co-location genes as before, and **145 of 145 rows identical** to the kept run's (evidence ids, scores, copies, boundary distances) once T692's later rename of `busco_description` to `orthodb_group_description` and `class_level` to `lineage_match` are mapped; a second run with a new constant re-read the kept hits in 1.8 s and searched nothing. That the search ran again is the one side effect: the cache key holds the pin's `content_sha256`, which now digests the kept files, so a tree annotated under T692's pins is searched once more.

**Gates.** `ruff check src workflow tests` 0; `uvx snakefmt==2.0.3 --check workflow Snakefile` clean; `snakemake -n --configfile .tests/integration/config/config.yaml` plans the jobs; unit tier `python -m pytest -m "not integration" -q` 11,923 passed, 2 failed: `tests/test_starbase_batch.py::test_ctrl_c_with_two_starships_running_cancels_both_and_they_run_again_on_the_next_start` and `::test_ctrl_c_still_works_when_a_library_replaced_pythons_handler_below_python` (signal timing under a loaded machine with another agent's test run; both pass alone, 3 passed with the third Ctrl-C test). No `web/` file and no model changed, so the web gates were not run.

**Not verified.** The web job and the Snakemake gate end to end (a real job needs BGC Mining and Step 0 to run): both are tested through their real code (the worker with a recording `_preflight`, the real `onstart` body with a recording gate), and the CLI through the real command. A Linux or Intel Mac run of the installer.

**Follow-ups noticed.** (1) The data server gives a single connection 0.3 to 1.5 MB/s (measured again: 502 s for 362 MB): a segmented download is still not built and was not asked. (2) A plain `funsuite setup` still installs the 6 GB on a host that only runs Starships; an opt-out like ANNEVO's (`--skip busco_lineages`) is possible but was not asked (the doc names `--tools` without it).

