# The results tree: layout 1, logs, step status and reuse

## Sample-Centric Results Organization
For each execution, the pipeline creates **only one result folder named after the input folder (the sample)**, with subfolders for each executed tool:

```text
results/
└── <sample>/                   # Single result folder named after the input sample
     ├── consolidated/          # BGC Mining Consensus Merged database (JSON, TSV, GFF3, GBK)
     │   ├── fungi_bgc_consolidated.json
     │   ├── fungi_bgc_consolidated.tsv
     │   ├── fungi_bgc_consolidated.gff3
     │   ├── fungi_bgc_consolidated.gbk
     │   ├── <sample>_mibig_blast.tsv/.json   # the MIBiG search behind the consolidated hits: made here, or reused from mibig_blast/ when that records the same search
     │   ├── predicted_bgcs/    # the candidate BGCs staged for the consolidation's BiG-SCAPE run
     │   ├── bigscape/          # the consolidation's BiG-SCAPE run (label funsuite_candidates): bigscape.db, output_files/, funsuite_runs/
     │   ├── corefinder/        # the consolidation's CoreFinder run over clusters/ (--run-corefinder), or none when a matching run was reused
     │   └── clusters/          # Sliced regional GenBank files for each consolidated BGC (--run-corefinder); holds exactly the last export, each file's DEFINITION names its BGC and span
     │       ├── <sample>_BGC001.gbk
     │       └── ...
     ├── antismash/             # antiSMASH interactive HTML and .region*.gbk records
     ├── corefinder/            # funsuite corefinder / the corefinder_annotation rule: CoreFinder labels of the antiSMASH regions (or genome) + TSV/JSON summaries; consolidation reads its gene roles only (annotations, never candidate BGCs, and only while its run record matches the current antiSMASH regions) and never writes it
     ├── fbgm/                  # f-BGM runs in prediction_result/<unix time>/ (putative_BGC.csv, putative_BGC_detail/), newest linked at the root by relative links, fbgm_manifest.json
     ├── funbgcex/              # FunBGCeX allBGCs.csv and cluster GenBanks
     ├── interproscan/          # only from the standalone `funsuite interproscan` on a genome: proteins.fasta, interproscan.tsv + .json, trace, <sample>_interproscan_run.json; the pipeline's run is bgc_annotate/interproscan/
     ├── smips/                 # only from the standalone `funsuite smips` on a genome: proteins.fasta + annotation.tsv, proteins.fasta.tsv, the two smips.pl tables, <sample>_smips_anchors.txt, <sample>_smips_runs.json
     ├── cassis/                # CASSIS: annotation.tsv + genome.fasta (cassis.pl inputs), PROMOTERS/ and <anchor>/{meme,fimo,CLUSTER}/ (written by cassis.pl), <sample>_cassis_runs.json
     ├── icsbgc/                # icsbgc: locus GenBank/FASTA/GFF3 + <sample>_ics_summary.{tsv,json} + funsuite_icsbgc_run.json (mode and cut-off of the run); boundaries/ = the cassis.pl working directory (annotation.tsv, genome.fasta, PROMOTERS/, <anchor>/CLUSTER/, <sample>_cassis_runs.json)
     ├── starfish/              # starfish: input/ (formatted genome, ID maps), geneFinder/ (annotate, sketch, family hmmsearch), funsuite_starfish_run.json
     ├── bigscape/              # funsuite bigscape / the bigscape_clustering rule (label funsuite): bigscape.db, output_files/<label>_<timestamp>_c<cutoff>/<bin>/ (clustering TSV + network), funsuite_runs/ (cache manifests); consolidation never writes it
     ├── mibig_blast/           # <sample>_mibig_blast.tsv/.json: MIBiG DIAMOND hits ranked with antiSMASH KnownClusterBlast scoring (funsuite mibig-blast / the mibig_blast rule only; consolidation reads it, never writes it)
     ├── bgc_annotate/          # BGC Annotate: bgc_annotate.json (the report), evidence/<annotator>.tsv and .bgc.tsv, raw/<annotator>/<chunk>/ (InterProScan's and SMIPS's runs of each chunk), interproscan/ (the InterProScan run of the BGC proteins), tables/, exports/ (fungi_bgc_annotated.tsv, .gff3, fungi_bgc_annotated_genes.tsv, clusters/<bgc>.gbk), cache/<annotator>/ (the runner's cache; contract: data dictionary §8)
     ├── merged/                # the merged dataset: fungi_bgc_merged.json, BGC Mining's report with the results of every step that has run merged in (BGC Annotate's gene and BGC summaries, Chemical Structure, Chemical Classification and Bioactivity & Properties); written once after them by `funsuite merge-reports`, the Snakemake rule `merged_dataset` or a web job. consolidated/ is never rewritten
     ├── chemical_structure/    # Chemical Structure: chemical_structure.json, stachelhaus_nn_predictions.tsv, structure_routes.tsv, raichu/, hints/
     ├── chemical_classification/  # Chemical Classification: chemical_classification.json, chemical_classification.tsv, chamois/
     ├── bioactivity_properties/   # Bioactivity & Properties: bioactivity_properties.json, bioactivity_predictions.tsv, admet_ai/
     └── logs/                  # the run logs of every funsuite command and web job on this sample: run-<timestamp>-<pid>/ (initialization.log, <step id>/tool_*.log, e.g. bgc_mining/ or chemical_structure/), and a web job's pipeline_execution.log
```

- **Preservation of Version Dotted Accessions**: Inputs like `NC_007194.1` or `GCF_000002655.1` retain their full accession version string, preventing double-nested folders (e.g. `results/NC_007194.1/corefinder` instead of `results/NC_007194.1/NC_007194/corefinder`).

## Where the run logs go

Every `funsuite` command writes its structured run log into a directory of its own, `run-<timestamp>-<pid>/` (`initialization.log` for the pre-flight and `<step id>/tool_*.log` for each tool: `bgc_mining/`, `chemical_structure/`, `chemical_classification/`, `bioactivity_properties/`), and prints its path on the first line (`FunSuite-BGC-NP  •  logs: ...`). The second line of `initialization.log` is the FunSuite code that ran (`FunSuite code: version 0.1.0, commit <40 hex>, no uncommitted changes in tracked files`, or `UNCOMMITTED CHANGES in N tracked file(s)`, which the terminal also prints once; `not_available` with the reason where there is no git checkout), and the same commit and dirty flag are in `results_manifest.json`, `h_final_output/README.txt`, the final JSON's `final_report` and its genome and Starship summaries; `python -m funsuite_bgc_np.build_stamp` prints them for the checkout you run from. Where that directory is made does not depend on where the command is started from. One order, for the CLI, the web server and the Snakemake rules:

1. `--log-dir DIR`, when the command is given it;
2. else the `FUNSUITE_LOG_DIR` environment variable (an empty value is unset);
3. else `logs/` **beside the results the command works on**: `results/<sample>/logs/` for a command that takes a sample (`bgc-mining`, `antismash` and the other BGC Mining tools, `consolidate`, `bigscape`, `mibig-blast`, `chemical-structure`, `maspr`, `paras`, `chemical-classification`, `bioactivity-properties`; for the BGC Mining tools, the sample directory their output goes to), `<output-dir>/logs/` for `deeploc2` (its `--output`), and the directory of `-o` (else of `--workdir`) for the single-tool commands that write one file (`bgc-mac`, `bgc-map`, `ripp`, `npclassifier`, `paras` given a GenBank file or a FASTA, `classyfire`, `deeppk`, `admet-ai`, `chamois`);
4. else `logs/` in the current directory. Only `funsuite setup`, `bootstrap-*` and those single-tool commands when they print their result and name no file or directory (`funsuite npclassifier --smiles ...` without `-o`) reach it. `funsuite view` writes no run log of its own: `--log-dir` / `FUNSUITE_LOG_DIR` reach the web jobs it runs.

`funsuite <command> --help` states the directory of that command. A web job logs into `results/<sample>/logs/run-<timestamp>-<pid>/` from its first line, next to `pipeline_execution.log`, the job's own log, which the ZIP download packs with the rest of the sample. Each Snakemake rule passes `--log-dir <directory of the rule's own log>` (`logs/<sample>/`) to the command it runs, so a workflow run leaves its `run-*` directories next to the rule logs and nothing in Snakemake's working directory. `logs/` of a sample is ignored when a later run reads the sample's predictions (it is in `NON_MINING_RESULT_DIRS`).

```bash
# no logs/ appears where the command is started: the log is in results/NC_007194.1/logs/run-*
cd "$(mktemp -d)" && funsuite consolidate /path/to/results/NC_007194.1 && ls -A .   # empty
# one directory for every run of this shell
export FUNSUITE_LOG_DIR=$HOME/funsuite-logs
```

## Step status levels: `complete`, `degraded`, `failed`

Every step ends with one word for itself, written to its report as `step_status` and printed where it ends:

```text
⚠ Step 4/5 degraded — Chemical Classification: ClassyFire answered 0 of 4 BGCs (ClassyFire gave no usable answer ...). Answered every eligible item: NP-Classifier. Not requested: BGC-MAC, CHAMOIS.
```

`complete`: every asked tool returned a result for every eligible item. `degraded`: the output was made, but at least one eligible item lacks a result from an asked tool, with counts and the reasons the step recorded. `failed`: no output was made, or a required tool failed (Chemical Structure's structure routing, BGC Annotate's reconciliation) or no asked tool answered anything. A tool you did not ask for (an opt-in tool left off, `--skip-<tool>`) is `not_requested` and never degrades a step. Exit codes are unchanged: a degraded step is not a failure. The level reaches the web (the Progress stage cards and the page of each step); a report written by an older version has none and the web says "not recorded". ClassyFire and Deep-PK are REST services: each answer carries `reproducible: false` and the SHA-256 of the response as received. See `docs/pipeline_five_steps.md` §5.1 and `docs/data_dictionary.md` §13.

## Results written before the five steps

The results tree names every step's directory and report by the step's function (`docs/pipeline_five_steps.md` §3.6): `chemical_structure/chemical_structure.json`, `chemical_classification/chemical_classification.json`, `bioactivity_properties/bioactivity_properties.json` and, for the new BGC Annotate step, `bgc_annotate/`. A tree written before the renumbering (with `structures/step2_predictions.json`, `classification/step3_classification.json` or `bioactivity/step4_bioactivity.json` and not the new report) is **not read**: `funsuite chemical-classification`, `funsuite bioactivity-properties`, `funsuite view` (`GET /api/results` and the ZIP download, 409) all stop with one message, `<sample dir>: this results tree predates the five-step layout (<old file> found, <new file> missing); re-run the pipeline on this sample.`, and the web's sample lists show the sample as unreadable with its sentence alone. Nothing is converted or renamed on disk. Re-run the steps after BGC Mining on the sample (its `consolidated/` is unchanged and is read as it is): Snakemake asks for the new names only, so it re-runs exactly the steps whose new outputs are missing and leaves the old directories where they are (they are never read; delete them when you no longer need them).

**A fresh run writes layout 2 (`docs/results_layout.md`):** `a_input/`, `b_step0_gene_prediction/`, `c_step1_bgc_mining/` (`bgc_mining.json`, `tools/<tool>/`) ... `h_final_output/`, `i_logs/`, `z_work/`, the same tree from the CLI, a web job and Snakemake. A tree written before keeps its layout-1 names and is read and re-run as it is; `funsuite results migrate results/<sample>` converts it (Snakemake asks for that first). Try it: `funsuite results migrate results/SSB000082.1 --dry-run`.

```bash
snakemake --use-conda --cores 8 --configfile config/config.yaml        # re-runs Chemical Structure onwards on an old tree
# or one sample from the CLI
funsuite bgc-annotate results/<sample> && funsuite chemical-structure results/<sample> && funsuite curated-join results/<sample> && funsuite chemical-classification results/<sample> && funsuite bioactivity-properties results/<sample> && funsuite merge-reports results/<sample>
```

## Universal Output Reuse (Caching)
All 8 BGC Mining tools automatically detect if complete results already exist in `results/<sample>/<tool>/`. When existing results are verified, the tool skips redundant execution and immediately informs the user:
```text
• Reused completed antiSMASH output: /path/to/results/NC_007194.1/antismash
• Reused completed CoreFinder output: /path/to/results/NC_007194.1/corefinder
• Reused completed f-BGM output: /path/to/results/NC_007194.1/fbgm
```
This guarantees fast, idempotent reruns across the entire suite. CoreFinder reuses a completed run only when its `<sample>_corefinder_summary.json` records the same run (the GenBank files read, by name and SHA-256, and the BGC-Finder, classifier and ESM-2 revisions); otherwise it says why (`Not reusing the CoreFinder run in …: its run differs in inputs …`) and runs again. The consolidation reuses a BiG-SCAPE or CoreFinder run the same way, only from its record, never from file names.

## Moving or copying a results tree

A `results/<sample>/` directory can be copied (`cp -a`, `rsync -a`, `tar`), moved, zipped, or served from another location (`funsuite view <other results directory>`): the web app reads the files inside the tree and nothing else. F-BGM's two root entries, `fbgm/putative_BGC.csv` and `fbgm/putative_BGC_detail`, are **relative** links (`prediction_result/<unix time>/putative_BGC.csv`), so they still resolve after the tree moves; an absolute link pointed into the tree where the run was made and dangled everywhere else. The consolidation does not read these two links (it takes the newest `prediction_result/<unix time>/putative_BGC.csv` itself), so a dangling one never changed a result.

The path strings inside the reports are of two kinds (the field-by-field lists are in `docs/data_dictionary.md`, *Path fields*):

- **Pointers to a file inside the tree** (the RAIChU SVG paths of `chemical_structure/chemical_structure.json` and of every `structure_prediction` in `consolidated/fungi_bgc_consolidated.json`, the `*_tsv_path` fields and `metadata.source_file` of the Chemical Structure, Chemical Classification and Bioactivity & Properties reports, `metadata.bigscape.output_dir`, `reused_from` of `<sample>_mibig_blast.json`, `source_genbank` of the CoreFinder summary): absolute, as written. They are left absolute on purpose: the web app displays nothing through them (it takes a diagram's text from the recorded path only when that path is a `.svg` file inside the tree it serves, and otherwise finds it by BGC id in the tree's own `chemical_structure/raichu/`;  a copy read while the original still exists shows its own diagrams, and the server logs that the recorded path, which names the original's file, was not read), and changing them would change the data contract for no display benefit.
- **Provenance** (what ran, where): the `command` lists of the f-BGM, FunBGCeX, CASSIS and SMIPS manifests, the `*_script` and `interproscan_install` entries of `tool_version`, starfish's `toolkit.bin` and `tool_version.executables`, `search.database_dir`, CoreFinder's `model_dir`, the Stachelhaus-NN table path. They record the machine the tool ran on and stay as they were.

What compares an absolute string is a reuse check, and it fails safe, by recomputing. **CoreFinder** reuses a run only when its summary's `run` record has the same `model_dir` (the classifier directory under the checkout's `third_party/corefinder/model/`) as the run about to be made, and **BiG-SCAPE** puts the path of the `Pfam-A.hmm` it reads in its cache key. A tree opened by a checkout whose `third_party/` lies elsewhere (another machine, another clone) therefore has both re-run: CoreFinder says why (`Not reusing the CoreFinder run in …: its run differs in model_dir`) and takes about 14 minutes for six regions, BiG-SCAPE seconds. The same checkout, at the same path, reuses both. Default asset roots are resolved paths (like `FUNSUITE_<TOOL>_DIR`): a checkout and its git worktree, or a `third_party/` that is a link to a bigger disk, record the real path, so they agree with each other; a tree made by an older version through such a link recorded the link's path and is recomputed once.

The ZIP of `GET /api/results/download` (the web app's download button) archives a link through its target, a link to a directory included, and never fails on a link that points nowhere: that entry is left out and named in a `MISSING.txt` inside the ZIP (and in the server log). The one other absolute link a run leaves is `corefinder/.staged_inputs/<stem>.gbk`, made only when CoreFinder's input is a `.gbff` / `.genbank` file: it points at the input genome, is not a result, and is named in `MISSING.txt` once the tree has moved.

**Repair a tree written by an older version** (absolute f-BGM links, now dangling after a copy; nothing else needs repair), from `results/<sample>/fbgm/`:

```bash
cd results/<sample>/fbgm
RUN=$(jq -r .run_dir fbgm_manifest.json)        # prediction_result/<unix time>
ln -sfn "$RUN/putative_BGC.csv" putative_BGC.csv
ln -sfn "$RUN/putative_BGC_detail" putative_BGC_detail
ls -l putative_BGC.csv putative_BGC_detail      # both relative now
```

