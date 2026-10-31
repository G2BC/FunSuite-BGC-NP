# The results tree, layout 2 (T612, board decision 70)

`results/<sample>/` has two layouts. **Layout 1** is what every tree written before T612 has and what the writers still make (`consolidated/`, `bgc_annotate/`, `antismash/`, `merged/` ...; the names are the constants of `step_reports.py`). **Layout 2** names the same things by the step that makes them, lettered so a directory listing sorts in pipeline order:

| Folder | Holds | Layout 1 name |
| --- | --- | --- |
| `a_input/` | the input as given (not written yet, T620) | |
| `b_step0_gene_prediction/` | Step 0 report, GBK/GFF3/FAA | `gene_prediction/` |
| `c_step1_bgc_mining/` | `bgc_mining.json|tsv|gff3|gbk`, `tools/<tool>/` | `consolidated/` (`fungi_bgc_consolidated.*`), and `antismash/`, `fbgm/`, `funbgcex/`, `cassis/`, `icsbgc/`, `starfish/` at the root |
| `d_step2_bgc_annotate/` | BGC Annotate | `bgc_annotate/` |
| `e_step3_chemical_structure/` | Chemical Structure | `chemical_structure/` |
| `f_step4_chemical_classification/` | Chemical Classification | `chemical_classification/` |
| `g_step5_bioactivity_properties/` | Bioactivity & Properties | `bioactivity_properties/` |
| `h_final_output/` | the deliverables (T620) and, until then, the merged dataset `fungi_bgc_merged.json` | `merged/` |
| `i_logs/` | run logs | `logs/` |
| `z_work/` | caches and working data (T620) | |

`results_manifest.json` records `layout_version`, every file with its step, size and sha256, and, for a migrated tree, `legacy_map` (the layout-2 path to the layout-1 path it came from).

## One resolver

`results_layout.py` holds the names. A reader never spells a folder: it asks `ResultsLayout(sample_dir).locate(<step_reports constant>)` (or the function `locate`), which returns the file of the tree it is given, layout 2 first when the tree is one, else layout 1 unchanged. The CLI readers (`first_report`, `pre_five_step_problem`, `curated-join`, `load_annotation_features`, `merge-reports`), the web server (`GET /api/results`, the sample list, `annotation_rows`, `annotation_exports`, the Step 0 file endpoints, the drawings a report names) and `base.extract_sample_name` go through it, so **every older tree loads unchanged** and so does a migrated one.

## Migrating a finished tree

```bash
funsuite results migrate results/NC_007199.1 --dry-run   # the moves, nothing changed
funsuite results migrate results/NC_007199.1             # move into layout 2, write results_manifest.json
funsuite results manifest results/NC_007199.1            # (re)write the manifest only
```

Nothing is deleted: a second copy of a file (`consolidated/<sample>_consolidated.gbk` equal to `fungi_bgc_consolidated.gbk`) goes to `trash_to_review/` with a list. A target that exists stops the migration before any move. The step writers (CLI, Snakemake, web job) still write layout 1, so migrate a tree after its run: running a step on a migrated tree writes layout-1 folders beside it.

Not done yet (card T620): the writers writing layout 2, one copy of each file and `z_work/`, `h_final_output/` with the final GBK/GFF3/JSON/TSVs and `funsuite export`, and the Starship elements.
