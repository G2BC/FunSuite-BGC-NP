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
| `h_final_output/` | the deliverables of `funsuite export` (T620, below) and the merged dataset `fungi_bgc_merged.json` | `merged/` |
| `i_logs/` | run logs | `logs/` |
| `z_work/` | working data a step left, kept by default (T621, below) | |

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

- **`z_work/`** (`results_layout.work_dir`, `stash_in_work`, `clean_work`): `z_work/<step folder>/<tool>/` holds the working data a tool leaves (nothing a later step or the deliverables read). Kept by default; `funsuite results clean-work <sample dir>` and `funsuite export --clean-work` empty it; the ZIP download, `find_duplicates` and the export leave it out, and a folder named `z_work` never makes a tree layout 2. f-BGM's own staging (`seq/` with a second copy of the input and its protein tables, `tmp_result/`, `log.pkl`) moves to `z_work/c_step1_bgc_mining/fbgm/` when the run ends and `fbgm_manifest.json` says so (`working_data`).
- **Starship repeats**: the direct repeats and terminal inverted repeats of the curated boundary row whose span equals the record are `repeat_region` features in the GenBank (`/rpt_type`) and `direct_repeat` (SO:0000314) / `inverted_repeat` (SO:0000294) lines in the GFF3 (`gt gff3validator`: valid), placed only where the record's own sequence holds the recorded string exactly once within 200 bp of the end it belongs to (the downstream TIR is on the minus strand); a repeat that is not found is not drawn.
- **Step 2 role `starship_machinery`** from a Pfam captain-family call (policies 1.32.0, vocabulary 1.22.0; `docs/bgc_annotate.md` §4): the consolidated report carries `starship_captain_candidates` (data dictionary §4.B2), `context_ingest` writes a `starship_captain` row (`captain_source` `pfam`) for a candidate whose domain coverage reaches `TOOL_DEFAULTS["bgc_annotate"]["starship_min_domain_coverage"]` (provisional 0.5), the role is E3 from one source and E2 when starfish agrees, and a primary-metabolism KO on the gene is a recorded P5 conflict. SSB000082.1's `g00010` is `starship_machinery` E3 (live check on a copy: `bgc-annotate --annotators context_ingest`).
- **Web**: the dashboard's "Final output" card lists `GET /api/results/final-output` (the files of `h_final_output/`'s manifest), each a plain download link; `?bgc=<region id>` returns one BGC's GenBank cut from `<sample>.gbk` on request, never stored.

Not done (card T622): BGC Mining's, Step 0's and the Snakemake rules' writers in layout 2 and a fresh tree in layout 2, the other `z_work/` moves (the BGC Annotate `cache/` and `raw/`, BiG-SCAPE's database and network, MetaEuk and miniprot intermediates, FunBGCeX's second cluster folder, InterProScan's assembled run against its single raw chunk), `fungi_bgc_consolidated_with_structures.json`, the domains as `protein_match` lines in genome coordinates, a link to the per-BGC GenBank on the BGC page, the schema over the step blocks, and the chromosome-size check of `funsuite export`.
