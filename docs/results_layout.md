# The results tree, layout 2 (T612, board decision 70)

`results/<sample>/` has two layouts. **Layout 1** is what every tree written before T623 has (`consolidated/`, `bgc_annotate/`, `antismash/`, `merged/` ...; the names are the constants of `step_reports.py`). **Layout 2** names the same things by the step that makes them, lettered so a directory listing sorts in pipeline order:

| Folder | Holds | Layout 1 name |
| --- | --- | --- |
| `a_input/` | `input_record.json`: what the run was given (name, size, sha256 and a pointer to each file, the step that wrote it when it is another step's output, the entry point); the input itself is never copied (T623) | |
| `b_step0_gene_prediction/` | Step 0 report, GBK/GFF3/FAA | `gene_prediction/` |
| `c_step1_bgc_mining/` | `bgc_mining.json|tsv|gff3|gbk`, `tools/<tool>/` | `consolidated/` (`fungi_bgc_consolidated.*`), and `antismash/`, `fbgm/`, `funbgcex/`, `cassis/`, `icsbgc/`, `starfish/` at the root |
| `d_step2_bgc_annotate/` | BGC Annotate | `bgc_annotate/` |
| `e_step3_chemical_structure/` | Chemical Structure | `chemical_structure/` |
| `f_step4_chemical_classification/` | Chemical Classification | `chemical_classification/` |
| `g_step5_bioactivity_properties/` | Bioactivity & Properties | `bioactivity_properties/` |
| `h_final_output/` | the deliverables of `funsuite export` (T620, below) and the merged dataset `fungi_bgc_merged.json` | `merged/` |
| `i_logs/` | run logs | `logs/` |
| `z_work/` | working data a step left, kept by default (T621, T623, below) | |

`results_manifest.json` records `layout_version`, every file with its step, size and (outside `z_work/` and `trash_to_review/`, which are listed by size only) sha256, and, for a migrated tree, `legacy_map` (the layout-2 path to the layout-1 path it came from).

## One resolver

`results_layout.py` holds the names. A reader never spells a folder: it asks `ResultsLayout(sample_dir).locate(<step_reports constant>)` (or the function `locate`), which returns the file of the tree it is given, layout 2 first when the tree is one, else layout 1 unchanged. The CLI readers (`first_report`, `pre_five_step_problem`, `curated-join`, `load_annotation_features`, `merge-reports`), the web server (`GET /api/results`, the sample list, `annotation_rows`, `annotation_exports`, the Step 0 file endpoints, the drawings a report names) and `base.extract_sample_name` go through it, so **every older tree loads unchanged** and so does a migrated one.

## Migrating a finished tree

```bash
funsuite results migrate results/NC_007199.1 --dry-run   # the moves, nothing changed
funsuite results migrate results/NC_007199.1             # move into layout 2, write results_manifest.json
funsuite results manifest results/NC_007199.1            # (re)write the manifest only (hashed)
funsuite results manifest results/NC_007199.1 --verify   # compare the tree with it: missing, changed and added files, exit 1 on any (T624)
```

Nothing is deleted: a second copy of a file (`consolidated/<sample>_consolidated.gbk` equal to `fungi_bgc_consolidated.gbk`) goes to `trash_to_review/` with a list. A target that exists stops the migration before any move. Since T623 every writer follows the tree (below), so a migrated tree is re-run in layout 2 and a layout-1 tree in layout 1. A migration also moves BGC Annotate's `cache/` and `raw/`, f-BGM's `seq/`, `tmp_result/`, `log.pkl`, FunBGCeX's `all_clusters/` and BiG-SCAPE's `<dir>.db` and `*_full.network` to `z_work/`, so a migrated SSB000082.1 has no duplicate file (`find_duplicates` is empty).

## Writers follow the tree (T620)

A step WRITES through `ResultsLayout.write_path` / `write_path(sample_dir, <step_reports constant>)`: a layout-1 tree is written in layout 1, a layout-2 tree (a migrated one) in layout 2, so re-running Chemical Structure, BGC Annotate, Chemical Classification, Bioactivity & Properties, `funsuite curated-join` or `funsuite merge-reports` on a migrated tree never makes a layout-1 folder beside it. Readers of a BGC Mining tool's folder (antiSMASH's region files) go through the resolver too. A fresh tree is layout 1 until BGC Mining's writers, Step 0's and the Snakemake rules follow (T621).

## One copy of each file (T620, T612 part b, first slice)

Done: antiSMASH runs with `--no-zip-output` (its own `<sample>.zip` repackaged the output folder; the option is `--zip-output, --no-zip-output` of antiSMASH 8.0.4's `--help-showall`); the consolidation writes no second `<input stem>_consolidated.gbk`; one drawing file for each distinct hint SMILES of a run; `results_layout.find_duplicates(tree)` lists any two non-empty files of `a_`-`i_` with the same sha256 (zero-byte files, header-only tables, `z_work/` and `trash_to_review/` exempt). Measured on a layout-2 copy of SSB000082.1 after the changes: 3 groups left (the input FASTA staged for f-BGM, f-BGM's own FASTA twins, InterProScan's TSV copy), all T621.

## `h_final_output/` and `funsuite export` (T620, T612 part c)

```bash
funsuite export results/SSB000082.1      # no tool runs; needs merged/fungi_bgc_merged.json (funsuite merge-reports)
gt gff3validator results/SSB000082.1/h_final_output/SSB000082.1.gff3   # "input is valid GFF3"
```

A web job runs it after the merge (a failure is a job warning) and Snakemake's rule `final_output` (`workflow/rules/final_output.smk`) is a target of every sample. It writes, in `h_final_output/`: `<sample>.json` (the merged report, a `starship` block when there is one and `final_report`: schema version 1, layout, step statuses, the other files with sha256; `resources/schema/final_report.schema.json`), `<sample>.gbk` (BGC Mining's GenBank with each BGC's region and every step's qualifiers; the input's structured comments kept, a `##FunSuite-Data##` comment added), `<sample>.gff3` (the BGCs and every gene of the sequence with its `mRNA`, `exon` and phased `CDS` lines from the final GenBank's gene models, `fs_*` attributes and `bgc=<ids>` on a BGC gene; `gt gff3validator` accepts it), `<sample>.bgc_summary.tsv` (one row per BGC across Steps 1-5, the curated label and compounds included), `<sample>.compounds.tsv` (curated and predicted structures), `<sample>.genes.tsv` (the BGC genes), `<sample>.genome_summary.tsv` (one wide row), `<sample>.starship_summary.tsv` (below), `README.txt` (every column) and `manifest.tsv`. Every value is read from the report; `tests/test_final_output.py` checks the round trip. The web server offers the files through `GET /api/results/final-output?sample=<s>[&file=<name>]` (`server/final_output_files.py`): the listing is the manifest's, a file is served only when its name is a row of `manifest.tsv` (or `README.txt` / `manifest.tsv` themselves), it is a regular file inside `h_final_output/` and its sha256 is the manifest's (400, 404, 403, 409); no page links to it yet (T621).

## Starship elements (T620, T612 part d, first slice)

`starship.py` reads the input's `##Starbase-Data##` comment (curated values; no boundary row is chosen as canonical; a row is marked when its span equals the record length), Step 0's per-gene `family` and `evidence/pfam_domain_hits.tsv`: a `tyr`-family gene is a **captain candidate** whose `source` is `family_domain` (Pfam only: "captain-family domain, not a captain call"), `starfish` or `both`, with each Pfam hit (accession, bit score, i- and c-E-value, frame) and `split_across_frames`. The final GenBank gets a `mobile_element` over the record and a `misc_feature` for each hit, the GFF3 a `transposable_element` and `protein_hmm_match` lines, the JSON a `starship` block and the summary one row. Not done (T621): the Step 2 role `starship_machinery` and the K01673 contradiction, DR and TIR as features, the `starfish_captains` list of the JSON carrying the candidates.

## T621: what is done and what moved to T622

- **`z_work/`** (`results_layout.work_dir`, `stash_in_work`, `clean_work`): `z_work/<step folder>/<tool>/` holds the working data a tool leaves (nothing a later step or the deliverables read). Kept by default; `funsuite results clean-work <sample dir>` and `funsuite export --clean-work` empty it; the ZIP download, `find_duplicates` and the export leave it out, and a folder named `z_work` never makes a tree layout 2. BiG-SCAPE's SQLite database and each run's `<label>_full.network` move to `z_work/c_step1_bgc_mining/bigscape/` when a run ends (`bigscape.stash_bigscape_working_files`; nothing reads the full network, the per-bin `<bin>_c<cutoff>.network` stays, `find_bigscape_db` finds the database in `z_work/` for the reuse check and `run_bigscape` puts it back beside its output before BiG-SCAPE runs in the folder again), FunBGCeX's `all_clusters/` (a second copy of `results/<stem>_results/BGCs/`) moves to `z_work/c_step1_bgc_mining/funbgcex/` (`funbgcex_manifest.json` `working_data`; a layout-1 tree keeps all of these where they are, `stash_tool_working_data`). Step 0's `raw/metaeuk/` and `raw/miniprot/` hold only each tool's own output and console (their `work/` index and database are removed when the run ends) and stay, because an evidence row traces to them. f-BGM's own staging (`seq/` with a second copy of the input and its protein tables, `tmp_result/`, `log.pkl`) moves to `z_work/c_step1_bgc_mining/fbgm/` when the run ends and `fbgm_manifest.json` says so (`working_data`).
- **Starship repeats**: the direct repeats and terminal inverted repeats of the curated boundary row whose span equals the record are `repeat_region` features in the GenBank (`/rpt_type`) and `direct_repeat` (SO:0000314) / `inverted_repeat` (SO:0000294) lines in the GFF3 (`gt gff3validator`: valid), placed only where the record's own sequence holds the recorded string exactly once within 200 bp of the end it belongs to (the downstream TIR is on the minus strand); a repeat that is not found is not drawn.
- **Step 2 role `starship_machinery`** from a Pfam captain-family call (policies 1.32.0, vocabulary 1.22.0; `docs/bgc_annotate.md` §4): the consolidated report carries `starship_captain_candidates` (data dictionary §4.B2), `context_ingest` writes a `starship_captain` row (`captain_source` `pfam`) for a candidate whose domain coverage reaches `TOOL_DEFAULTS["bgc_annotate"]["starship_min_domain_coverage"]` (provisional 0.5), the role is E3 from one source and E2 when starfish agrees, and a primary-metabolism KO on the gene is a recorded P5 conflict. SSB000082.1's `g00010` is `starship_machinery` E3 (live check on a copy: `bgc-annotate --annotators context_ingest`).
- **Web**: the dashboard's "Final output" card lists `GET /api/results/final-output` (the files of `h_final_output/`'s manifest), each a plain download link; `?bgc=<region id>` returns one BGC's GenBank cut from `<sample>.gbk` on request, never stored.

Not done (card T622): BGC Mining's, Step 0's and the Snakemake rules' writers in layout 2 and a fresh tree in layout 2, the other `z_work/` moves (the BGC Annotate `cache/` and `raw/`, BiG-SCAPE's database and network, MetaEuk and miniprot intermediates, FunBGCeX's second cluster folder, InterProScan's assembled run against its single raw chunk), `fungi_bgc_consolidated_with_structures.json`, the domains as `protein_match` lines in genome coordinates, a link to the per-BGC GenBank on the BGC page, the schema over the step blocks, and the chromosome-size check of `funsuite export`.

## T623: a fresh run writes layout 2, for every step at once

**The layout of a tree is decided once, by what it holds** (`ResultsLayout.version`): `results_manifest.json` with `layout_version` 2 or any layout-2 step folder says 2, any layout-1 folder (`consolidated/`, `antismash/`, `bgc_annotate/` ... `logs/`) says 1, and a tree with nothing of either is layout 2 (`FRESH_TREE_LAYOUT`). Every writer asks the tree (`write_path`, `tool_dir`, `sample_root_of`), so a run is one layout from its first file to its last and **a mixed tree is never made**: the CLI, the web job and Snakemake write the same tree.

- **BGC Mining**: the tools' folders are `c_step1_bgc_mining/tools/<tool>/` (`base.tool_output_path`; `mining.discover_bgcs`, every tool wrapper and the Snakemake adapters, whose `sample_root_of` also tells the sample from a tool folder), the consolidation reads them there (`etl.extract_predictions` scans `tools/` of a layout-2 tree; BiG-SCAPE's selection leaves every other layout-2 folder out, `outside_mining_tools`) and writes `c_step1_bgc_mining/bgc_mining.json|tsv|gff3|gbk`; it records the input in `a_input/input_record.json` (a layout-2 tree only).
- **Step 0, the web runner and the logs**: the web runner's paths are `write_path` of the same constants the readers `locate`; `resolve_log_root` gives `i_logs/` in layout 2.
- **Snakemake**: every path below `results/<sample>/` of the rules, the targets and the input functions is written as its layout-1 relative path and passed through `L()` (`common.smk`, `results_layout.snakemake_path`), which gives the layout a fresh run writes. The rules never write into a layout-1 tree: a sample whose `results/<sample>/` is one stops the workflow when it is parsed and names `funsuite results migrate results/<sample>` (`_check_results_layout`, `results_layout.layout1_samples`; `snakemake -n` shows it too).
- **The manifest**: `results_layout.refresh_manifest` writes `results_manifest.json` at the end of BGC Mining and of `funsuite export` (hence of a web job and of the Snakemake rule `final_output`), for a layout-2 tree only (T624: the sha256 of every file outside `z_work/` and `trash_to_review/`, `hashed: true`; `funsuite results manifest <tree> --verify` checks a tree against it): a manifest never turns a layout-1 tree into layout 2.
- **`z_work/`**: BGC Annotate keeps its caches and each annotator's raw files in `z_work/d_step2_bgc_annotate/{cache,raw}/` in a layout-2 tree (`runner.working_base`; `reread` still reads them, `funsuite results clean-work` empties them and a later run searches again, p450's stable group table is in the cache); `fungi_bgc_consolidated_with_structures.json` is written in a layout-1 tree only (a layout-2 reader takes `chemical_structure.json` first).
- **Final GFF3**: antiSMASH's `aSDomain` and `PFAM_domain` features are `protein_match` lines (source `antiSMASH`, `Target`, `Dbxref=Pfam:...`, E-value) through the CDS segments, beside InterProScan's. The SO type names the final GFF3 and the Starship repeats use are checked against SO release 2026-08-07 (`resources/schema/so_terms.tsv`: the `so.obo` of the SO-Ontologies repository at commit `4340c143`, data-version 2026-08-07, sha256 `22a8f3ec...`; the user's decision of 2026-10-31): the BGC lines are `biosynthetic_gene_cluster` (SO:0002357, `consolidation.etl.BGC_GFF3_TYPE`; a GFF3 written before T624 has `gene_cluster`, which is no SO term, and is still read) and every other name keeps its id (`protein_hmm_match` SO:0001831 is a term of that release too).
- **Schema**: `resources/schema/final_report.schema.json` pins the step blocks (each step's status, Step 0's summary, the Starship block, each BGC's records) and `json_schema_lite.validate` checks it (`jsonschema` is not a dependency).
- **Web**: a BGC's BGC Annotate tab offers its GenBank, cut on request from the final GenBank (`GET /api/results/final-output?sample=&bgc=<id>`).
- **Tests**: tests marked `layout2` (`tests/test_results_layout2_writers.py`) run with the real fresh layout; every other test runs with a fresh tree as layout 1 (`tests/conftest.py`), which is the migration period's other supported case.

Done in T624: the BiG-SCAPE and FunBGCeX moves, the SO names, the hashed manifest and the chromosome-sized check (card T624's Outcome has the numbers). Not done (card T626): a real BGC Mining run into a fresh layout-2 tree through the three entry points.
