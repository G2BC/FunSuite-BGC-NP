# Quick start

A first run from a fresh checkout to a dashboard: install, start the web app, analyse one Starship, analyse one genome, and find the files. Each part links to the reference that has the detail.

## 1. Install

```bash
git clone https://github.com/G2BC/FunSuite-BGC-NP.git && cd FunSuite-BGC-NP
mamba env create -f environment.yml
conda activate funsuite-bgc-np
funsuite setup
conda deactivate && conda activate funsuite-bgc-np
funsuite setup --check-only
npm --prefix web ci && npm --prefix web run build
```

`funsuite setup` downloads and configures every tool, model and database (hundreds of GB; it asks first which licensed tools you have a copy of, and prints the notice of each component with restricted terms). Nothing is downloaded later: a run with a missing asset stops at once and names the command that installs it. `funsuite setup --check-only` lists what is ready. Platforms, disk sizes, the licensed tools and a Linux host without root: [`installation.md`](installation.md), [`setup_assets.md`](setup_assets.md), [`linux_host.md`](linux_host.md).

## 2. Start the web app

```bash
funsuite view --host 127.0.0.1 --port 8080 --no-browser
```

Open <http://127.0.0.1:8080>. The server has no authentication and listens on this machine only unless you say otherwise. The home page is the launcher (upload a file, choose the options, start a run) and lists the completed runs.

## 3. Starship mode: one Starship, from sequence to dashboard

A Starship is a giant cargo-carrying transposon of a fungal genome. Starship mode takes **one sequence with no gene models** (one GenBank or FASTA record of at most 1,192,580 bp, for example a record exported from [Starbase](https://github.com/FungAGE/starbase)), predicts its genes, and then runs the five analysis steps on them.

In the launcher:

1. Drop the file (GenBank `.gbk` / `.gbff` / `.gb`, or FASTA `.fasta` / `.fna` / `.fa`).
2. Tick **Predict the genes of the sequence first with Gene Prediction (opt-in)**. Without it, BGC Mining reads the genes the file already has, and a Starship record has none.
3. Optionally declare the **host context** (plant, animal, both, or not declared): it decides which virulence tools run.
4. Press **Start Pipeline**. The Progress page shows each step and each tool as it runs; when the run ends, open its results.

What happens: Gene Prediction combines five gene predictors with protein evidence, keeps only intact gene models and finds the Starship's own machinery (the captain and the other starfish gene families); BGC Mining looks for biosynthetic gene clusters on the element; BGC Annotate annotates **every** gene of the element, in a cluster or not; the three chemistry steps run for each cluster a detector called. A Starship with no cluster is a complete result: its genes are annotated and its dashboard has no cluster sections.

The run opens on the **Starship dashboard**:

![The Starship dashboard of SSB002279.1, a Prometheus-family Starship of Aspergillus fumigatus CEA10: the head with the element's Starbase family, navis and haplotype, the map of the 93,334 bp element with its 46 genes coloured by role, the captain and two other machinery genes flagged and the terpene cluster bracketed, and the start of the Gene Prediction section](images/starship_dashboard.png)

*The top of the dashboard of SSB002279.1 (a Prometheus-family Starship of* Aspergillus fumigatus *CEA10, 93,334 bp; a real run, light theme). The whole page is in [`images/starship_dashboard_full.png`](images/starship_dashboard_full.png).*

- **The head** names the element (with the family, navis and haplotype of its Starbase record), the organism and lineage, the day of the run and the host context, and holds the `Files` menu with every file of the final output.
- **The element map** draws the whole element to scale: every gene as an arrow coloured by its role, the captain and the other Starship machinery flagged with their state (intact, disrupted, truncated), and each detected cluster bracketed.
- **Seven numbered sections** follow the analysis: 1 Gene Prediction (what each predictor and evidence source proposed and how each kept gene is supported), 2 Gene Annotation (roles, evidence levels, protein classes, localization, GO terms), 3 BGC Prediction (what each detector called), and, where a cluster was detected, 4 BGC Annotation, 5 Chemical Structures, 6 Chemical Classification and 7 Bioactivities, Pharmacokinetics and ADMET. A section with nothing to show is not drawn.
- **The view menu** under the header has `Dashboard`, `Genes` (one table of every gene, with its evidence one click away) and `Gene Prediction`; the cluster picker opens a cluster's own page, one view for each step.

Every place has an address (`#/s/<sample>/<cluster or all>/<view>`), so a view can be bookmarked or sent to a colleague who has the same results. A rule a page rests on is linked by its id to the rules page (`#/rules`), which shows [`features_and_rules.md`](features_and_rules.md).

The same analysis on the command line:

```bash
funsuite gene-prediction data/genomes/SSB002279.1 --output-dir results/SSB002279.1/gene_prediction --cpus 4
funsuite bgc-mining data/genomes/SSB002279.1 --from-gene-prediction --output-dir results
funsuite bgc-annotate results/SSB002279.1 --cpus 4
funsuite chemical-structure results/SSB002279.1
funsuite curated-join results/SSB002279.1
funsuite chemical-classification results/SSB002279.1
funsuite bioactivity-properties results/SSB002279.1
funsuite merge-reports results/SSB002279.1
funsuite export results/SSB002279.1
```

`data/genomes/SSB002279.1` is the folder that holds the one GenBank or FASTA file. Many Starships in a row (the curated set of Starbase, one worker or several): [`scripts/starbase_batch/README.md`](../scripts/starbase_batch/README.md). The specification of the step: [`gene_prediction.md`](gene_prediction.md).

## 4. Genome mode: an annotated genome

Upload a genome **with gene models**: a GenBank file, or a FASTA file together with its GFF3. Leave the Gene Prediction box unticked and press **Start Pipeline**. The run opens on the genome dashboard (the same numbered sections, for all clusters at once); the view menu adds `Clusters` (one filterable table of every cluster in three sets of columns), `Compounds` (the structures of record with their chemical space) where a cluster has a structure, and `GCF Network` where the run holds gene cluster families.

On the command line the steps are the ones above without `gene-prediction` and `--from-gene-prediction` (the README has the block); for many genomes use the Snakemake workflow ([`snakemake.md`](snakemake.md)).

## 5. Open results made elsewhere

Copy a results folder (one sample, or a folder of many) to this machine and paste its path into **Open a results folder** on the home page. The field works only while the server listens on this machine.

## 6. The files

Each run ends with `results/<sample>/h_final_output/`: the merged report (`<sample>.json`), the annotated GenBank and GFF3, TSV summaries of the clusters, the compounds, the genes, the genome and the Starship, a `README.txt` and a `manifest.tsv` with the size and sha256 of every file. The web app offers the same files in the dashboard's `Files` menu. The whole results tree: [`results_layout.md`](results_layout.md); every field: [`data_dictionary.md`](data_dictionary.md).

## 7. Read a result with care

FunSuite-BGC-NP generates hypotheses. A similarity to a curated cluster is not an identification and no match is not novelty; a structure is predicted only for a collinear NRPS assembly line and is a core scaffold; an evidence level (E1 to E5) says how a gene's annotation is supported; a tool that did not run is said to have not run, never shown as an empty result. The rules behind every value are in [`features_and_rules.md`](features_and_rules.md), and the tools and databases to cite are in [`tools.md`](tools.md).
