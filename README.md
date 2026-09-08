# Fungal BGC Discovery Pipeline

End-to-end Fungal Genome Mining & Chemical Bioactivity Prediction Suite

## Overview

FunSuite-BGC-NP is a Python-based bioinformatics workflow for fungal biosynthetic gene cluster (BGC) discovery and downstream chemical bioactivity prediction. The project combines genome mining, BGC annotation, and a lightweight prediction layer to support exploratory fungal secondary metabolite discovery.

The repository is organized around:

- a Python package for CLI-driven workflow entry points,
- a Snakemake pipeline for orchestrating analysis steps,
- a Conda/Mamba environment definition for reproducible computation,
- containerized antiSMASH execution for fungal BGC mining.

## Project Structure

```text
FunSuite-BGC-NP/
├── pyproject.toml
├── Snakefile
├── README.md
├── .gitignore
├── envs/
│   └── mamba_env.yaml
├── rules/
│   ├── common.smk
│   ├── bgc_mining.smk
│   ├── annotation.smk
│   └── prediction.smk
├── src/
│   └── funsuite_bgc_np/
│       ├── __init__.py
│       ├── cli.py
│       ├── mining.py
│       ├── annotation.py
│       └── prediction.py
└── data/
    └── genomes/
```

## Pipeline goals

1. Discover fungal biosynthetic gene clusters from genome FASTA inputs.
2. Run antiSMASH-based mining for BGC identification.
3. Annotate and organize BGC outputs.
4. Produce structured prediction outputs for downstream bioactivity prioritization.

## Installation

Using Python and pip:

```bash
python -m venv .venv
source .venv/bin/activate
pip install -U pip
pip install -e .
```

Using Conda/Mamba:

```bash
mamba env create -f envs/mamba_env.yaml
conda activate funsuite-bgc-np
```

## CLI usage

The project exposes a lightweight command-line entry point:

```bash
funsuite --help
```

Example commands:

```bash
funsuite mine data/genomes/*.fasta --output-dir results/antismash
funsuite annotate results/antismash --output-dir results/annotations
funsuite predict results/annotations/example.gff3 --output results/predictions/example.tsv
```

## Snakemake workflow

Run the workflow from the project root:

```bash
snakemake -n
snakemake --cores 4
```

This project expects genome inputs under a structure such as:

```text
data/
└── genomes/
    ├── strain_01.fasta
    └── strain_02.fasta
```

## Notes

- The current scaffold is intentionally minimal and designed as a solid foundation for extension.
- The antiSMASH rule in [rules/bgc_mining.smk](rules/bgc_mining.smk) uses a containerized antiSMASH execution pattern.
- The prediction layer is a placeholder framework for integrating ML or rule-based bioactivity models later.

## License

MIT

## Contributing

This repository is intended as a research workflow scaffold. Contributions may include improved rule logic, more robust annotation parsing, and expanded prediction models.
