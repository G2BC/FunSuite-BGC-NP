# FunSuite-BGC-NP

End-to-end Fungal Genome Mining & Chemical Bioactivity Prediction Suite

## Overview

FunSuite-BGC-NP is a Python-based bioinformatics workflow for fungal biosynthetic gene cluster (BGC) discovery and downstream chemical bioactivity prediction. The project combines genome mining, BGC annotation, and a lightweight prediction layer to support exploratory fungal secondary metabolite discovery.

The repository is organized around:

- a Python package for CLI-driven workflow entry points,
- a Snakemake pipeline for orchestrating analysis steps,
- a Conda/Mamba environment definition for reproducible computation,
- Bioconda-based antiSMASH execution for fungal BGC mining.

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
├── tests/
│   └── test_mining.py
└── data/
    └── genomes/
```

## Pipeline goals

1. Discover fungal biosynthetic gene clusters from annotated genome inputs.
2. Run antiSMASH-based mining for BGC identification.
3. Annotate and organize BGC outputs.
4. Produce structured prediction outputs for downstream bioactivity prioritization.

## Installation

Using Python and pip for the package alone:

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
download-antismash-databases
```

The workflow requires antiSMASH from Bioconda and its databases. Run
`download-antismash-databases` once after creating the environment. The project
environment includes antiSMASH, Snakemake, and the FunSuite dependencies.

To use a separate antiSMASH environment instead, run:

```bash
conda create -n antismash -c conda-forge -c bioconda antismash
conda activate antismash
download-antismash-databases
```

## CLI usage

The project exposes a lightweight command-line entry point:

```bash
funsuite --help
```

Example commands:

```bash
funsuite mine data/genomes/sample_01 --output-dir results/antismash --cpus 8
funsuite annotate results/antismash --output-dir results/annotations
funsuite predict results/annotations/example.gff3 --output results/predictions/example.tsv
```

### Input folders

`funsuite mine` accepts exactly one genome folder. It supports these layouts:

**Preferred: one annotated GenBank file**

```text
data/genomes/sample_01/
└── sample_01.gbff        # .gbff, .gbk, or .genbank
```

**Fallback: FASTA plus GFF annotation**

```text
data/genomes/sample_02/
├── sample_02.fna         # .fna, .fasta, or .fa
└── sample_02.gff3        # .gff3 or .gff
```

When both layouts are present, the GenBank-family file always wins. When several
files of the same category exist, the preferred extensions are selected in this
order:

```text
GenBank: .gbff, .gbk, .genbank
FASTA:   .fna, .fasta, .fa
GFF:     .gff3, .gff
```

The FASTA and GFF3 files are passed directly to antiSMASH; FunSuite does not
convert GFF3 into GenBank. GenBank inputs use `--genefinding-tool none`, while
FASTA/GFF inputs use antiSMASH's native `--genefinding-gff3` option.

### Output layout

The result folder uses the input folder name:

```text
results/antismash/sample_01/
├── sample_01.json
├── sample_01.gbk
├── sample_01.zip
└── *.region*.gbk
```

Use a clean output folder for a new antiSMASH run. antiSMASH protects existing
results and may refuse to write into a non-empty directory.

## Snakemake workflow

Run the workflow from the project root:

```bash
snakemake -n
snakemake --cores 4
```

The current CLI mining workflow expects genome inputs under a structure such as:

```text
data/
└── genomes/
    ├── strain_01/
    │   ├── strain_01.gbff
    │   └── ...
    └── strain_02/
        ├── strain_02.fna
        └── strain_02.gff3
```

Preview the Snakemake workflow without executing jobs:

```bash
snakemake -n --cores 4
```

## Tests

Install the development dependencies and run the checks from the project root:

```bash
conda activate funsuite-bgc-np
python -m pip install -e '.[dev]'
python -m pytest -q
ruff check src tests
snakefmt --check Snakefile rules
```

The mining tests cover GenBank precedence, all supported FASTA/GFF extensions,
invalid input folders, antiSMASH command construction, and output naming.

## Notes

- The antiSMASH rule in [rules/bgc_mining.smk](rules/bgc_mining.smk) uses the `antismash` executable from the active Bioconda environment.
- The prediction layer is a placeholder framework for integrating ML or rule-based bioactivity models later.

## License

MIT

## Contributing

This repository is intended as a research workflow scaffold. Contributions may include improved rule logic, more robust annotation parsing, and expanded prediction models.
