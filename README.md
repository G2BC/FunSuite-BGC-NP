# FunSuite-BGC-NP

End-to-end fungal genome mining and chemical bioactivity prediction: find the biosynthetic gene clusters (BGCs) of a fungal genome or Starship, annotate their genes with graded evidence, predict what can be predicted of the natural product, and look at all of it in a local web app.

FunSuite-BGC-NP wraps the published tools of each stage (it never reimplements them), merges their answers, and says for every value which tool or rule produced it. It is a hypothesis generator: a similarity to a curated cluster is not an identification and the absence of a match is not a claim of novelty, a structure is predicted only where an assembly line can be modelled, a virulence or resistance observation sits beside a gene's role and never becomes one, and a candidate Starship captain is a distance and an orientation, never a Starship call.

![The Starship dashboard: the element map of a 93 kb Starship of Aspergillus fumigatus with its genes coloured by role, the captain flagged and a terpene cluster bracketed, above the Gene Prediction section](docs/images/starship_dashboard.png)

*The dashboard of one Starship (SSB002279.1 of* Aspergillus fumigatus *CEA10; a real run). From an upload to this page: [`docs/quick_start.md`](docs/quick_start.md).*

## The steps

Five analysis steps, run in this order, plus an opt-in step before them for sequences that carry no gene models. Each step has a command (`funsuite <step>`), a Snakemake rule and a stage in the web app; each ends `complete`, `degraded` or `failed`.

| Step | What it does | Main tools |
| --- | --- | --- |
| Gene Prediction (opt-in) | Predicts the genes of one small sequence (typically a Starship) before BGC Mining and keeps only intact models. | geneML, Tiberius, Vipsania, Helixer, ANNEVO, MetaEuk, miniprot, TSEBRA |
| Step 1 · BGC Mining | Detects candidate BGCs with several tools, merges them into one consensus set, searches MIBiG and clusters them into families. | antiSMASH 8, f-BGM, FunBGCeX, CASSIS, icsBGC, starfish, CoreFinder, BiG-SCAPE 2 |
| Step 2 · BGC Annotate | Annotates every gene of each BGC with an evidence level (E1 to E5) and one role, and matches the BGC to curated clusters. | InterProScan 6, eggNOG-mapper, KofamScan, dbCAN, MEROPS, TCDB, PHI-base and about a dozen more |
| Step 3 · Chemical Structure | Routes each core enzyme and assembles the structure of a collinear NRPS locus. | MASPR, PARAS, Stachelhaus-NN, RAIChU, BGC-MAP |
| Step 4 · Chemical Classification | Classifies each predicted or curated structure and copies the MIBiG class. | NP-Classifier, ClassyFire; opt-in CHAMOIS and BGC-MAC |
| Step 5 · Bioactivity & Properties | Profiles each structure. | PIKAChU, ADMET-AI; opt-in Deep-PK |

BGC Annotate and Chemical Structure start after BGC Mining and run side by side; Chemical Classification waits for both. Every step, tool and decision rule is described in [`docs/features_and_rules.md`](docs/features_and_rules.md); the integration status and reference of every tool are in [`docs/tools.md`](docs/tools.md).

## Requirements

- **Platforms.** macOS on Apple silicon and Linux x86-64 (Ubuntu 22.04), the two hosts the releases are set up and tested on. A few tools have no native macOS build and run under Rosetta 2.
- **Software.** [conda](https://docs.conda.io) or [mamba](https://mamba.readthedocs.io), git and Node.js (24 is what CI uses; the web app is built from source). Python 3.10 or newer comes with the environment. A container engine (Docker, Podman or Apptainer) is needed for InterProScan 6 on macOS; on Linux x86-64 it can be installed natively, with no containers.
- **Disk and memory.** Plan for hundreds of GB of free disk: the eggNOG 7 data alone are 46 GB, InterProScan's member-tool images 28 GB, and KOfam, dbCAN, OrthoDB and BUSCO add 5 to 8 GB each. 16 GB of RAM or more is recommended (Gene Prediction's default strategy asks for it). Every size is listed in [`docs/setup_assets.md`](docs/setup_assets.md).

## Install

Everything is downloaded and configured by `funsuite setup`; nothing is downloaded when a step runs, and a step with a missing asset stops at once and says which command fixes it.

```bash
mamba env create -f environment.yml          # the root environment: CLI, web server, tests; no third-party tool
conda activate funsuite-bgc-np
funsuite setup                               # every tool environment, database, model and clone, then a check of each tool
conda deactivate && conda activate funsuite-bgc-np   # setup stored the tools' locations in the environment: re-activate it
funsuite setup --check-only                  # audit at any time: downloads nothing, exits 1 when a tool is not ready
```

- `funsuite setup` first asks which **licensed tools** to use (SignalP 6, DeepLoc 2.1, Phobius, TargetP 2.0). They are never downloaded: you give the files of your own licensed copy. Without a terminal, name them: `funsuite setup --licensed none` or `--licensed signalp6,deeploc2,phobius,targetp`.
- ANNEVO and ConTP have non-commercial licences, printed before their download (`funsuite setup --skip annevo` opts out of ANNEVO).
- Install only some tools: `funsuite setup --tools antismash,bigscape`.
- The structure search `funsuite baktfold` (ProstT5 and Foldseek, on the CPU) needs 17 GB and is **not** part of a plain `funsuite setup` (only the opt-in `--structure-search` of BGC Annotate and `funsuite baktfold` run it; a run that asks for the search checks both tools first and stops naming the command that installs a missing one): `funsuite setup --tools baktfold` streams its database and downloads its weights, or `funsuite setup --tools baktfold --baktfold-from-dir DIR` registers a copy you already have. The tables that give the Pfam, InterPro, CATH and SCOP identifiers of its hits' targets are left out of a plain setup too: `funsuite setup --tools baktfold_labels` streams InterPro's `protein2ipr.dat.gz` (13 GB, never stored) and keeps 35 MB.
- On a Linux host without root and with a full home disk, follow [`docs/linux_host.md`](docs/linux_host.md).

The full description of the setup (phases, readiness checks, platform notes, environment variables) is in [`docs/installation.md`](docs/installation.md).

## Run

**Web app** (upload a genome, watch the steps, explore the results):

```bash
npm --prefix web ci && npm --prefix web run build     # once, and after an update that touches web/
funsuite view --host 127.0.0.1 --port 8080 --no-browser   # then open http://127.0.0.1:8080
```

Open a results folder you copied from another machine by pasting its path in *Open a results folder* on the home page (the field works only while the server listens on this machine, the default). A sample opens on its **dashboard**, a page of charts in numbered sections, one for a genome and one for a Starship; a genome also has its `Clusters`, `Compounds` and `GCF Network` views and a Starship its `Genes` view, and every place has an address, `#/s/<sample>/<cluster or all>/<view>`. Details, the views and the REST API: [`docs/web_app.md`](docs/web_app.md); the rules every page follows are in [`docs/features_and_rules.md`](docs/features_and_rules.md) (the app shows them at `#/rules`).

**Command line**, one sample, each step reading the previous step's results:

```bash
funsuite bgc-mining data/genomes/NC_007194.1 --tools antismash,funbgcex --output-dir results
funsuite bgc-annotate results/NC_007194.1 --cpus 8
funsuite chemical-structure results/NC_007194.1
funsuite curated-join results/NC_007194.1
funsuite chemical-classification results/NC_007194.1
funsuite bioactivity-properties results/NC_007194.1
funsuite merge-reports results/NC_007194.1       # one dataset with every step merged in
funsuite export results/NC_007194.1              # the final output folder
```

Every tool also has its own command (`funsuite antismash`, `funsuite fbgm`, `funsuite eggnog` ...), and every command takes `--help`. All commands: [`docs/cli.md`](docs/cli.md).

**Starship mode** (one sequence with no gene models, typically a Starship of [Starbase](https://github.com/FungAGE/starbase)): in the web app tick *Predict the genes of the sequence first with Gene Prediction* before you start the run; on the command line run Gene Prediction first and hand its genes to BGC Mining, then the steps above:

```bash
funsuite gene-prediction data/genomes/SSB002279.1 --output-dir results/SSB002279.1/gene_prediction --cpus 4
funsuite bgc-mining data/genomes/SSB002279.1 --from-gene-prediction --output-dir results
```

The run opens on the Starship dashboard shown above. A walk through both modes, with what each part of the dashboard shows: [`docs/quick_start.md`](docs/quick_start.md).

**Snakemake** (many samples, per-rule conda environments):

```bash
cp config/samples.example.tsv config/samples.tsv     # list your samples
snakemake -n --snakefile workflow/Snakefile --configfile config/config.yaml                 # the plan
snakemake --snakefile workflow/Snakefile --configfile config/config.yaml --cores 8 --use-conda
```

Configuration: [`config/README.md`](config/README.md); the workflow: [`docs/snakemake.md`](docs/snakemake.md).

## What you get

`funsuite export` (run by a web job and by Snakemake at the end) writes `results/<sample>/h_final_output/`: the merged report as JSON, the annotated GenBank and GFF3, and TSV summaries of the BGCs, the compounds, the genes, the genome and the Starship, with a `README.txt` and a `manifest.tsv` (size and sha256 of every file). Each run records the FunSuite version and commit that made it. The layout of the whole results tree is in [`docs/results_layout.md`](docs/results_layout.md) (trees written by older versions: [`docs/results.md`](docs/results.md)).

## Documentation

| Read | For |
| --- | --- |
| [`docs/quick_start.md`](docs/quick_start.md) | a first run: install, the web app, one Starship, one genome, the files |
| [`docs/features_and_rules.md`](docs/features_and_rules.md) | the features and decision rules of every step (the web app shows it at `#/rules`) |
| [`docs/installation.md`](docs/installation.md), [`docs/setup_assets.md`](docs/setup_assets.md), [`docs/linux_host.md`](docs/linux_host.md) | installing, the assets and where they go, a Linux host without root |
| [`docs/cli.md`](docs/cli.md), [`docs/web_app.md`](docs/web_app.md), [`docs/snakemake.md`](docs/snakemake.md), [`config/README.md`](config/README.md) | the command line, the web app and its REST API, the workflow and its configuration |
| [`docs/tools.md`](docs/tools.md), [`docs/tool_notes.md`](docs/tool_notes.md) | every tool, database and underlying model: status, terms, reference to cite, how it is wrapped |
| [`docs/gene_prediction.md`](docs/gene_prediction.md), [`docs/bgc_mining.md`](docs/bgc_mining.md), [`docs/bgc_annotate.md`](docs/bgc_annotate.md), [`docs/chemical_structure.md`](docs/chemical_structure.md), [`docs/chemical_classification.md`](docs/chemical_classification.md), [`docs/bioactivity_properties.md`](docs/bioactivity_properties.md) | the guide of each step; [`docs/pipeline_five_steps.md`](docs/pipeline_five_steps.md) names and orders them |
| [`docs/data_dictionary.md`](docs/data_dictionary.md), [`docs/data_management_plan.md`](docs/data_management_plan.md) | every field of every report, the data management plan |
| [`docs/results_layout.md`](docs/results_layout.md), [`docs/results.md`](docs/results.md) | the results tree |
| [`docs/chemical_structure_routing.md`](docs/chemical_structure_routing.md), [`docs/phibase.md`](docs/phibase.md), [`docs/tf_list_validation.md`](docs/tf_list_validation.md), `docs/benchmarks/` | the structure-routing design, the PHI-base build, the transcription-factor list, calibration records |
| [`docs/development.md`](docs/development.md) | repository layout, tests, local CI, releases |
| [`docs/third_party_licenses.md`](docs/third_party_licenses.md), [`NOTICE`](NOTICE), [`CHANGELOG.md`](CHANGELOG.md) | licences of the components, release notes |

## Tests

```bash
python -m pytest -m "not integration" -q     # unit and heuristic tiers: no assets, network or setup needed
ruff check src workflow tests
npm --prefix web test
python scripts/local_ci.py                   # every CI job on this machine, as .github/workflows/ci.yml defines them
```

The tiers, the checks CI runs and the local CI runner are described in [`docs/development.md`](docs/development.md). Rules for contributors and for AI coding assistants: [`AGENTS.md`](AGENTS.md) and [`CLAUDE.md`](CLAUDE.md).

## Licence

FunSuite-BGC-NP is licensed under the **GNU Affero General Public License, version 3 or any later version** (`AGPL-3.0-or-later`; text in [`LICENSE`](LICENSE)). If you modify it and let other people use that version through a network, the licence requires you to offer them your source: the web app's footer, `GET /api/health` and the start-up banner carry the address, and `funsuite view --source-url <address>` sets it.

**The AGPL covers FunSuite's own code, not the tools it runs.** Every third-party tool, model and database keeps its own licence. None is shipped: `funsuite setup` installs each one on your machine, as a separate program or data set, and prints the notice of those with restricted terms. What you may do with a result therefore depends on the components that produced it:

| Terms | Components |
| --- | --- |
| Non-commercial or academic use only | ANNEVO, ConTP, DeepTMHMM2, MEME Suite (under antiSMASH's and FunSuite's CASSIS), the PROSITE and SMART data of InterProScan, ClassyFire's classifications |
| KEGG data: commercial users need KEGG's authorization | the KOfam profiles KofamScan searches |
| Used only from your own licensed copy (academic licences) | SignalP 6, DeepLoc 2.1, TargetP 2.0, Phobius |
| No licence declared by the authors | MASPR, BGC-MAP and BGC-MAC, the CoreFinder code, the Fungal_ICSBGCs Pfam list, the fungal weights of Tiberius and Vipsania, the eggNOG 7 data, the dbCAN databases |
| Copyleft (GPL or AGPL), run as separate programs | antiSMASH, BiG-SCAPE, starfish, CASSIS and SMIPS, CHAMOIS, DIAMOND, eggNOG-mapper, PARAS, MetaEuk, EffectorP |

**Commercial use.** The AGPL allows it for FunSuite's code, but a default installation includes components that do not. As installed by default, FunSuite-BGC-NP is for academic and non-commercial research; a commercial user must hold the licences those components need or leave them out (`funsuite setup --skip annevo`, `--licensed none`, `funsuite bgc-annotate --no-contp --no-deeptmhmm2` and the choice of annotators, `--skip-classyfire`; Deep-PK, CHAMOIS and CoreFinder run only when asked for). [`NOTICE`](NOTICE) and [`docs/third_party_licenses.md`](docs/third_party_licenses.md) give the terms and the source of each component. This is the project's reading of those licences, not legal advice.

## How to cite

FunSuite-BGC-NP has no publication of its own yet: cite the repository with the version and commit your run records (the `README.txt` of the final output and the web app's footer show both). [`CITATION.cff`](CITATION.cff) holds the same reference, and GitHub's *Cite this repository* reads it:

> Lenz AR, Vogan AA. FunSuite-BGC-NP: end-to-end fungal genome mining and chemical bioactivity prediction. https://github.com/G2BC/FunSuite-BGC-NP, version X.Y.Z (commit).

FunSuite-BGC-NP only wraps and combines other people's work, so **cite the tools and databases whose results you report** as well: [`docs/tools.md`](docs/tools.md) gives the reference of every tool, database and underlying model, and `results_manifest.json` of a run lists the tools, versions and database releases it used.
