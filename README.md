# FunSuite-BGC-NP

End-to-end Fungal Genome Mining & Chemical Bioactivity Prediction Suite

## Overview

FunSuite-BGC-NP is a four-step, sequential workflow for fungal biosynthetic gene
cluster (BGC) discovery and downstream chemical bioactivity prediction. Each
step is a pipeline stage; a stage contains modular tools that can run in order.

The repository is organized around:

- **Modular, isolated tools**: Each tool (antiSMASH, f-BGM, CoreFinder, etc.) is isolated with its own environment definition and interface, making tools easily replaceable or optional during pipeline execution.
- **Python package with CLI**: Entry points for individual tools or multi-tool stage execution (`funsuite`).
- **Snakemake pipeline**: Dynamic workflow engine with per-rule Conda environment isolation and configurable tool selection.
- **Bioconda & deep learning mining**: Dual mining support for fungal BGCs using profile HMMs (antiSMASH 8) and transformer-based deep learning (f-BGM).

## Project Structure

```text
FunSuite-BGC-NP/
├── pyproject.toml
├── Snakefile
├── README.md
├── .gitignore
├── envs/
│   ├── mamba_env.yaml          # Unified development environment
│   ├── antismash.yaml          # Isolated antiSMASH environment
│   ├── fbgm.yaml               # Isolated f-BGM environment
│   ├── funbgcex.yaml           # Isolated FunBGCeX environment
│   ├── icsbgc.yaml             # Isolated ICS BGC environment
│   └── corefinder.yaml         # Isolated CoreFinder environment
├── rules/
│   ├── common.smk
│   ├── bgc_mining.smk          # Step 1 (antiSMASH, f-BGM, FunBGCeX, icsbgc) & Step 2 (CoreFinder)
│   ├── annotation.smk          # Step 2 (FunSuite annotation normalizer)
│   └── prediction.smk          # Step 4 (bioactivity prediction)
├── src/
│   └── funsuite_bgc_np/
│       ├── __init__.py
│       ├── base.py             # BaseTool abstraction & ToolRegistry
│       ├── cli.py              # CLI entry point
│       ├── mining.py           # antiSMASH orchestration & multi-tool Step 1 coordinator
│       ├── fbgm.py             # f-BGM orchestration & Figshare asset manager
│       ├── funbgcex.py         # FunBGCeX orchestration & compatibility engine
│       ├── icsbgc.py           # Promoter-motif & syntenic pipeline for isocyanide synthases
│       ├── corefinder.py       # CoreFinder/BGC-Finder orchestration
│       ├── annotation.py       # Annotation normalization
│       ├── prediction.py       # Bioactivity scoring
│       └── reporting.py        # Structured logging & progress reporter
├── tests/
│   ├── test_mining.py
│   ├── test_fbgm.py
│   ├── test_funbgcex.py
│   ├── test_icsbgc.py
│   ├── test_tools.py
│   ├── test_corefinder.py
│   └── test_reporting.py
└── data/
    └── genomes/
```

## Pipeline Architecture & Modular Tools

| Pipeline step | Purpose | Available tools | CLI entry points |
| --- | --- | --- | --- |
| **1. BGC Identification** | Detect candidate BGC regions. | • **antiSMASH** (Profile HMMs & ClusterBlast)<br>• **f-BGM** (Deep learning, f-DLC & f-ESM2)<br>• **FunBGCeX** (Curated FunBGCs database & HMMs)<br>• **icsbgc** (Promoter-motif & syntenic pipeline for isocyanide synthases - PF05141) | `funsuite mine`<br>`funsuite antismash`<br>`funsuite fbgm`<br>`funsuite funbgcex`<br>`funsuite icsbgc` |
| **2. BGC Annotation** | Assign BGC product & gene function labels, then normalize annotations. | • **CoreFinder** (ESM2 + RoBERTa)<br>• **FunSuite annotation** | `funsuite corefinder`<br>`funsuite annotate` |
| **3. Product Prediction** | Infer candidate natural-product classes/structures. | • **NRPyS** (NRPS A-domain substrate predictor) | Planned stage |
| **4. Bioactivity Prediction** | Prioritize predicted products by bioactivity. | Bioactivity models (extensible) | `funsuite predict` |

Each tool is **optional and isolated**:
- Any tool can be run on its own via its dedicated CLI subcommand (e.g. `funsuite antismash`, `funsuite fbgm`, `funsuite funbgcex`, `funsuite icsbgc`, `funsuite corefinder`).
- Stage execution commands accept `--tools` to select which tools to run (e.g. `funsuite mine --tools antismash,fbgm,funbgcex,icsbgc`).
- In Snakemake, enabled tools are controlled via `config.yaml` or `--config`, and each rule runs inside its dedicated isolated Conda environment (`envs/*.yaml`).

## Installation & Automated Setup

> **Mandatory Rule**: All downloads and configurations must occur during installation and **NOT** during initialization.
> At runtime, FunSuite verifies that all required models and databases are already present on disk; no network downloads occur during analysis.

### Quick Start: Automated Setup

To create the environment and download all required databases and models in a single automated step:

```bash
# 1. Create and activate the conda environment
mamba env create -f envs/mamba_env.yaml
conda activate funsuite-bgc-np

# 2. Run automated setup to download and configure all models & databases
funsuite setup
```

`funsuite setup` automatically:
- Checks and verifies all Python packages and system binaries.
- Configures antiSMASH databases via `download-antismash-databases`.
- Clones and configures CoreFinder and downloads its Hugging Face model weights into `third_party/corefinder/`.
- Clones and configures f-BGM and downloads its Figshare models & Pfam files into `third_party/fbgm/`.
- Clones and configures FunBGCeX repository and verifies database assets in `third_party/funbgcex/`.
- Configures ICS BGC assets (`PF05141.hmm` and curated biosynthetic Pfam database) into `~/.funsuite/icsbgc/`.

You can also audit installation health at any time without downloading:
```bash
funsuite setup --check-only
```

### Isolated Tool Environments (Optional)

For maximum isolation and independence when upgrading tools:

```bash
# antiSMASH environment
mamba env create -f envs/antismash.yaml
conda activate funsuite-antismash
download-antismash-databases

# f-BGM environment (PyTorch, PyHMMER, Augustus)
mamba env create -f envs/fbgm.yaml

# FunBGCeX environment (DIAMOND, HMMER, TensorFlow)
mamba env create -f envs/funbgcex.yaml

# CoreFinder environment (PyTorch, Transformers, ESM2)
mamba env create -f envs/corefinder.yaml
```

## CLI Usage

```bash
funsuite --help
```

### Step 1: BGC Identification

You can run antiSMASH, f-BGM, FunBGCeX, or any combination:

```bash
# Default: antiSMASH mining
funsuite mine data/genomes/sample_01 --output-dir results/antismash --cpus 8

# Run multiple Step 1 tools together
funsuite mine data/genomes/sample_01 --tools antismash,fbgm,funbgcex,icsbgc --output-dir results

# Or run tools individually
funsuite antismash data/genomes/sample_01 --output-dir results/antismash/sample_01
funsuite fbgm data/genomes/sample_01 --output-dir results/fbgm/sample_01
funsuite funbgcex data/genomes/sample_01 --output-dir results/funbgcex/sample_01 -m all
funsuite icsbgc data/genomes/sample_01 --output-dir results/icsbgc/sample_01
```

### Step 2: BGC Annotation

```bash
# Step 2, Tool 1: CoreFinder BGC/gene annotation
funsuite corefinder results/antismash/sample_01 --output-dir results/corefinder/sample_01

# Step 2, Tool 2: normalize annotations
funsuite annotate results/corefinder/sample_01 --output-dir results/annotations
```

### Step 4: Bioactivity Prediction

```bash
funsuite predict results/annotations/example.gff3 --output results/predictions/example.tsv
```

### External Tool Bootstrapping

FunSuite can automatically fetch external code repositories and pre-trained weights into `third_party/` or `~/.funsuite/`:

```bash
# Pre-download CoreFinder (BGC-Finder) source & Hugging Face model
funsuite bootstrap-corefinder

# Pre-download f-BGM source & Figshare model/external files
funsuite bootstrap-fbgm

# Pre-download FunBGCeX source repository into third_party/funbgcex
funsuite bootstrap-funbgcex

# Pre-download & configure ICS BGC assets (PF05141.hmm & biosynthetic domain list)
funsuite bootstrap-icsbgc
```

## Step 1 Tools

### antiSMASH 8
Uses rule-based profile HMMs and ClusterBlast for fungal BGC discovery.
- **Inputs**: Annotated GenBank files (`.gbff`, `.gbk`, `.genbank`) or FASTA (`.fna`, `.fasta`, `.fa`) + GFF3 (`.gff3`, `.gff`) pairs.
- **Outputs**: Complete antiSMASH interactive HTML reports and GenBank region files in `results/antismash/<sample>/`.

### f-BGM
[f-BGM](https://github.com/bingozhyr/f-BGM) (*f-BGM enables fungi-specific genome mining in high accuracy and interpretability*, bioRxiv DOI: [10.1101/2025.07.08.662937](https://doi.org/10.1101/2025.07.08.662937)) is a deep learning framework designed specifically for fungal genomes. It leverages a self-attention pretrained model (f-DLC) capturing inter-domain co-occurrence relationships and protein language model embeddings (f-ESM2).

- **Inputs**: GenBank file or FASTA + GFF3 pair. When only a FASTA file is supplied, f-BGM executes Augustus for *de novo* gene prediction.
- **Source**: Cloned automatically into `third_party/fbgm/source/`.
- **Models & Pfam data**: Figshare repository ([10.6084/m9.figshare.29396423.v1](https://doi.org/10.6084/m9.figshare.29396423.v1)). `funsuite setup` or `funsuite bootstrap-fbgm` fetches `model.zip` and `external_file.zip` automatically into `third_party/fbgm/model/` and `third_party/fbgm/external_file/`.
- **Key Options**:
  - `--pred-score-top-ratio`: Ratio of top-scoring candidate loci retained as putative BGCs (default: `0.01`).
  - `--pred-score-threshold`: Absolute probability score threshold (overrides top-ratio if set).
  - `--n-submodel`: Number of ensemble submodels evaluated (default: `16`).
  - `--fbgm-script`: Custom path to `f-bgm.py`.
- **Outputs**:
  - `putative_BGC.csv`: Summary of predicted BGC boundaries, constituent ORFs, core enzymes, Pfam domains, and confidence metrics.
  - `putative_BGC_detail/`: BGC nucleotide FASTA, Pfam JSON, and interactive attention weight HTML visualizers.

### FunBGCeX
[FunBGCeX](https://github.com/ydmatsd/funbgcex) (*Fungal Biosynthetic Gene Cluster eXtractor*, Tang & Matsuda, *Nat. Commun.* 2024, DOI: [10.5281/zenodo.8126796](https://doi.org/10.5281/zenodo.8126796)) detects biosynthetic proteins and clusters using profile HMMs and DIAMOND alignments against the manually curated [FunBGCs](http://staffweb1.cityu.edu.hk/ymatsuda/funbgcs/funbgcs.html) fungal natural product BGC database.

- **Inputs**: Annotated GenBank file (`.gbff`, `.gbk`, `.genbank`) with CDS features. FunSuite automatically isolates the GenBank file into a clean staging directory to prevent parser collisions.
- **Source**: Managed clone in `third_party/funbgcex/source/` and/or `funbgcex` Python package.
- **Execution & Apple Silicon Compatibility**: Launched via a Python entrypoint guard that isolates PyArrow C extensions from TensorFlow, preventing native Protobuf symbol collisions and segfaults on macOS Apple Silicon.
- **Search Modes** (`-m, --mode`):
  - `all` (default): Comprehensive genome-wide mining across all known fungal BGC classes.
  - `ripps`: Ribosomally synthesized and post-translationally modified peptides.
  - `target`: Clusters harboring homologues of a query protein FASTA (`-f, --fasta`).
  - `pfam`: Clusters harboring a specific protein family domain (`-p, --pfam`).
  - `sre`: Self-resistance enzyme-guided BGC discovery.
  - `human`: Clusters encoding duplicated homologues of human disease target proteins.
- **Key Options**:
  - `-g, --gap`: Maximum allowed gap between adjacent cluster genes without correlation (default: `2500` bp).
  - `-bg, --bgc-gap`: Maximum allowed gap with weak correlation (default: `15000` bp).
  - `-ml, --min-length`: Minimum protein length for core enzyme detection (default: `200` aa).
  - `-n, --num-checked`: Flanking genes inspected around core enzymes (default: `20`).
  - `-mi, --min-identity`: Minimum identity percentage for duplicated protein detection (default: `50`%).
  - `-ag, --additional-genes`: Additional flanking genes included outside the predicted cluster (default: `0`).
  - `--no-core`: Allow cluster extraction without a detected core enzyme (target and pfam modes).
  - `-w, --workers`: Number of concurrent worker processes (default: `1`).
- **Outputs**:
  - `allBGCs.csv`: Cluster boundary coordinates, core enzymes, duplicated proteins, and Pfam domain annotations.
  - `allBGCs.html`: Interactive, searchable HTML browser displaying gene cluster architectures.
  - `all_clusters/`: Individual GenBank files for each extracted cluster.

### icsbgc (Fungal_ICSBGCs)
[Fungal_ICSBGCs](https://github.com/gnick18/Fungal_ICSBGCs) (Nicholas et al., *Nucleic Acids Research*, 2023, DOI: [10.1093/nar/gkad513](https://doi.org/10.1093/nar/gkad513)) is a purpose-built pipeline for isocyanide synthase (ICS) BGCs.
Isocyanide synthases represent a chemically distinct natural product family (e.g. xanthocillin, trichovirins) whose core catalytic enzyme contains the `PF05141` domain (DIT1_PvcA / isocyanide synthase). **Because antiSMASH does not detect isocyanide synthases as a core rule**, this specialized tool scans genomes for `PF05141` anchor enzymes and predicts cluster boundaries using promoter motif co-occurrence and fungal syntenic heuristics.

- **Inputs**: Annotated GenBank file (`.gbff`, `.gbk`, `.genbank`) or FASTA (`.fna`, `.fasta`) + GFF3 (`.gff3`, `.gff`) pair.
- **Scanning Engine**: In-memory PyHMMER profile HMM search against `PF05141.hmm` at user-configurable E-value threshold (default: `1e-4`).
- **Cluster Boundary Prediction**:
  - *CASSIS promoter motif co-occurrence*: Extracts 1,000 bp upstream promoter regions and identifies shared regulatory cis-elements using MEME (`anr`, 6–12 nt width) and FIMO island boundaries (`gap-length <= 2`).
  - *Syntenic distance fallback*: If MEME/FIMO are not available or produce 0 motif islands, cluster boundaries are predicted using an intergenic distance heuristic calibrated to fungal BGC architectures (max gap: 8 kb, max flanking: 6 genes).
- **Standardized Export**: Generates BiG-SCAPE and clinker-compatible GenBank files with `/gene_kind="biosynthetic"` and `/gene_functions="biosynthetic (rule-based-clusters) isocyanide: PF05141"` qualifiers.
- **Key Options**:
  - `--evalue`: E-value threshold for `PF05141` anchor detection (default: `1e-4`).
- **Outputs**:
  - `<sample>_<cluster_id>.gbk`: Standardized GenBank cluster files ready for BiG-SCAPE clustering and annotation.
  - `<sample>_<cluster_id>.fna`: Cluster nucleotide FASTA.
  - `<sample>_<cluster_id>.gff`: GFF3 feature coordinates.
  - `<sample>_ics_summary.tsv`: Tabular summary of detected ICS anchor loci, E-values, bitscores, boundary genes, and prediction method.
  - `<sample>_ics_summary.json`: JSON summary data.

## Step 2 Tools

### CoreFinder / BGC-Finder
[BGC-Finder](https://github.com/HUST-NingKang-Lab/BGC-Finder) (Ning Kang Lab) uses ESM2 protein embeddings and a RoBERTa token classifier to label genes as biosynthetic, regulatory, transport, or other, and classifies the cluster product type.

## Snakemake Workflow

Run the workflow from the project root:

```bash
snakemake -n
snakemake --cores 4
```

### Configuring Optional Tools

Tools can be selectively enabled or disabled via `config.yaml`:

```yaml
tools:
  step1:
    - antismash
    - fbgm          # Optional: include f-BGM in Step 1
    - funbgcex      # Optional: include FunBGCeX in Step 1
    - icsbgc        # Optional: include ICS BGC pipeline in Step 1
  step2:
    - corefinder
    - annotate
  step4:
    - predict

# Optional custom paths:
corefinder_script: /path/to/BGC-Finder/main.py
corefinder_model_dir: /path/to/model
fbgm_script: /path/to/f-BGM/f-bgm.py
fbgm_pred_score_top_ratio: 0.01
funbgcex_script: /path/to/funbgcex
funbgcex_mode: all
```

Run with configuration:

```bash
snakemake --configfile config.yaml --cores 4 --use-conda
```

Or enable specific tools on the command line:

```bash
snakemake -n --config 'tools={"step1": ["fbgm"]}'
```

## Running Tests

Install development dependencies and run the tests:

```bash
pytest -q
ruff check src tests
snakefmt --check Snakefile rules
```

## License

MIT
