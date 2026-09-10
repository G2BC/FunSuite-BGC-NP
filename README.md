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
│   └── corefinder.yaml         # Isolated CoreFinder environment
├── rules/
│   ├── common.smk
│   ├── bgc_mining.smk          # Step 1 (antiSMASH, f-BGM) & Step 2 (CoreFinder)
│   ├── annotation.smk          # Step 2 (FunSuite annotation normalizer)
│   └── prediction.smk          # Step 4 (bioactivity prediction)
├── src/
│   └── funsuite_bgc_np/
│       ├── __init__.py
│       ├── base.py             # BaseTool abstraction & ToolRegistry
│       ├── cli.py              # CLI entry point
│       ├── mining.py           # antiSMASH orchestration & multi-tool Step 1 coordinator
│       ├── fbgm.py             # f-BGM orchestration & Figshare asset manager
│       ├── corefinder.py       # CoreFinder/BGC-Finder orchestration
│       ├── annotation.py       # Annotation normalization
│       ├── prediction.py       # Bioactivity scoring
│       └── reporting.py        # Structured logging & progress reporter
├── tests/
│   ├── test_mining.py
│   ├── test_fbgm.py
│   ├── test_tools.py
│   ├── test_corefinder.py
│   └── test_reporting.py
└── data/
    └── genomes/
```

## Pipeline Architecture & Modular Tools

| Pipeline step | Purpose | Available tools | CLI entry points |
| --- | --- | --- | --- |
| **1. BGC Identification** | Detect candidate BGC regions. | • **antiSMASH** (HMM-based)<br>• **f-BGM** (Deep learning, f-DLC) | `funsuite mine`<br>`funsuite antismash`<br>`funsuite fbgm` |
| **2. BGC Annotation** | Assign BGC product & gene function labels, then normalize annotations. | • **CoreFinder** (ESM2 + RoBERTa)<br>• **FunSuite annotation** | `funsuite corefinder`<br>`funsuite annotate` |
| **3. Product Prediction** | Infer candidate natural-product classes/structures. | • **NRPyS** (NRPS A-domain substrate predictor) | Planned stage |
| **4. Bioactivity Prediction** | Prioritize predicted products by bioactivity. | Bioactivity models (extensible) | `funsuite predict` |

Each tool is **optional and isolated**:
- Any tool can be run on its own via its dedicated CLI subcommand (e.g. `funsuite antismash`, `funsuite fbgm`, `funsuite corefinder`).
- Stage execution commands accept `--tools` to select which tools to run (e.g. `funsuite mine --tools antismash,fbgm`).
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

# CoreFinder environment (PyTorch, Transformers, ESM2)
mamba env create -f envs/corefinder.yaml
```

## CLI Usage

```bash
funsuite --help
```

### Step 1: BGC Identification

You can run antiSMASH, f-BGM, or both:

```bash
# Default: antiSMASH mining
funsuite mine data/genomes/sample_01 --output-dir results/antismash --cpus 8

# Run both antiSMASH and f-BGM in Step 1
funsuite mine data/genomes/sample_01 --tools antismash,fbgm --output-dir results

# Or run f-BGM individually
funsuite fbgm data/genomes/sample_01 --output-dir results/fbgm/sample_01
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

FunSuite can automatically fetch external code repositories and pre-trained weights into `third_party/`:

```bash
# Pre-download CoreFinder (BGC-Finder) source & Hugging Face model
funsuite bootstrap-corefinder

# Pre-download f-BGM source & Figshare model/external files
funsuite bootstrap-fbgm
```

## Step 1 Tools

### antiSMASH 8
Uses rule-based profile HMMs and ClusterBlast for fungal BGC discovery. Supports annotated GenBank inputs (`.gbff`, `.gbk`, `.genbank`) and FASTA + GFF3 pairs natively.

### f-BGM
[f-BGM](https://github.com/bingozhyr/f-BGM) (*f-BGM enables fungi-specific genome mining in high accuracy and interpretability*, bioRxiv DOI: [10.1101/2025.07.08.662937](https://doi.org/10.1101/2025.07.08.662937)) is a deep learning framework designed specifically for fungal genomes. It leverages a novel self-attention pretrained model (f-DLC) capturing inter-domain co-occurrence relationships and protein language model embeddings (f-ESM2).

- **Source**: Cloned automatically into `third_party/fbgm/source/`
- **Models & Pfam data**: Hosted on Figshare ([10.6084/m9.figshare.29396423.v1](https://doi.org/10.6084/m9.figshare.29396423.v1)). `funsuite bootstrap-fbgm` fetches `model.zip` and `external_file.zip` automatically. Alternatively, extract them into `third_party/fbgm/model/` and `third_party/fbgm/external_file/`.
- **Outputs**:
  - `prediction_result/<task_id>/putative_BGC.csv`: BGC loci, member ORFs, core enzymes, Pfam domains, and confidence scores.
  - `prediction_result/<task_id>/putative_BGC_detail/`: BGC nucleotide FASTA, Pfam JSON, and interactive attention weight HTML visualizers.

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
