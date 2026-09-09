# FunSuite-BGC-NP

End-to-end Fungal Genome Mining & Chemical Bioactivity Prediction Suite

## Overview

FunSuite-BGC-NP is a four-step, sequential workflow for fungal biosynthetic gene
cluster (BGC) discovery and downstream chemical bioactivity prediction. Each
step is a pipeline stage; a stage may contain multiple tools that run in order.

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
│       ├── corefinder.py
│       ├── annotation.py
│       └── prediction.py
├── tests/
│   └── test_mining.py
└── data/
    └── genomes/
```

## Pipeline architecture

| Pipeline step | Purpose | Sequential tool stages | Current entry point |
| --- | --- | --- | --- |
| 1. BGC Identification | Detect BGCs and assign BGC/gene labels. | 1. antiSMASH → 2. CoreFinder | `funsuite mine` |
| 2. BGC Annotation | Normalize and organize BGC annotations. | Annotation tools (extensible) | `funsuite annotate` |
| 3. Product Prediction | Infer candidate natural-product classes/structures. | Prediction tools (extensible) | Planned stage |
| 4. Bioactivity Prediction | Prioritize predicted products by bioactivity. | Bioactivity models (extensible) | `funsuite predict` |

Step 1 is implemented as a composite command: it always runs antiSMASH first,
then passes antiSMASH region GenBank files to CoreFinder. The remaining stages
are deliberately kept separate so additional tools can be inserted within a
step without changing the order of the four pipeline steps.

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

Every `funsuite mine` run performs a startup preflight before analysis. It checks
that the antiSMASH executable and databases are available, verifies the
CoreFinder Python runtime, and downloads missing CoreFinder source/model assets.
This prevents long antiSMASH jobs from starting when the downstream annotation
tool is not ready.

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
# Step 1: Tool 1 antiSMASH, then Tool 2 CoreFinder
funsuite mine data/genomes/sample_01 --output-dir results/antismash --cpus 8

# Step 2: BGC annotation
funsuite annotate results/antismash --output-dir results/annotations

# Step 4: bioactivity prediction (the Step 3 product-prediction interface is pending)
funsuite predict results/annotations/example.gff3 --output results/predictions/example.tsv
```

The Step 1 command downloads CoreFinder source and model files automatically on
its first run.

Every `mine` run prints compact step/tool status to the terminal and saves a
complete record under `logs/run-<UTC timestamp>-<PID>/`. The run folder contains an
`initialization.log` plus one log per step/tool; each tool log records its exact
command, stdout, stderr, and exit code. Set `--log-dir /path/to/logs` to choose
a different root. The same reporting is available for `corefinder`, `annotate`,
and `predict`.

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

### Step 1 outputs

The result folder uses the input folder name:

```text
results/antismash/sample_01/
├── sample_01.json
├── sample_01.gbk
├── sample_01.zip
└── *.region*.gbk
```

Use a clean output folder for a new antiSMASH run. antiSMASH protects existing
results and may refuse to write into a non-empty directory. FunSuite reuses a
complete existing result directory on repeated runs. If a previous run was
interrupted and left partial files, remove that sample directory before retrying:

```bash
rm -rf results/antismash/sample_01
```

Tool 2 writes its results beside the Tool 1 output tree:

```text
results/corefinder/sample_01/
├── *.region*.gbk_annotations.pkl
└── manifest.tsv
```

### Step 1, Tool 2: CoreFinder

CoreFinder was renamed upstream to [BGC-Finder](https://github.com/HUST-NingKang-Lab/BGC-Finder),
but its model and command-line interface retain the CoreFinder name. FunSuite
automatically clones the upstream source and downloads its model weights on the
first CoreFinder run. They are stored inside this checkout and excluded from Git:

```text
third_party/corefinder/
├── source/                  # BGC-Finder repository
└── model/corefinder_model/  # Hugging Face model snapshot
```

To fetch them before starting a workflow, run `funsuite bootstrap-corefinder`.
FunSuite runs the downloaded repository's `main.py annotate` command
for every `*.region*.gbk` made by antiSMASH (or all GenBank files if no region
files exist). It writes the upstream `*_annotations.pkl` files and a
`manifest.tsv` into `results/corefinder/<sample>/`.

FunSuite disables ESM's unused pooling layer in the managed CoreFinder source.
This avoids the harmless `pooler.dense.* | MISSING` message: CoreFinder uses
ESM hidden states, not pooler output.

`funsuite corefinder` remains available for rerunning Tool 2 against an existing
antiSMASH output. It is normally invoked by `funsuite mine` as part of Step 1.

The Snakemake workflow represents the two tools as separate dependent rules so
their resources and outputs can be tracked independently. No CoreFinder path or
model configuration is required. The optional configuration below overrides the
embedded downloads, for example when using a shared model cache:

```yaml
corefinder_script: /absolute/path/to/BGC-Finder/main.py
corefinder_model_dir: /absolute/path/to/model
```

Run `snakemake --cores 4`, or pass that optional file with
`snakemake --configfile config.yaml --cores 4`. Set `FUNSUITE_COREFINDER_DIR`
to put managed downloads outside the checkout.

## Snakemake workflow

Run the workflow from the project root:

```bash
snakemake -n
snakemake --cores 4
```

Step 1 expects genome inputs under a structure such as:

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

The Step 1 tests cover GenBank precedence, supported FASTA/GFF extensions,
invalid input folders, antiSMASH command construction, CoreFinder input
selection, and the antiSMASH → CoreFinder hand-off.

## Notes

- [rules/bgc_mining.smk](rules/bgc_mining.smk) contains both ordered Tool 1 and Tool 2 rules for Step 1.
- Steps 2–4 are scaffolded interfaces; tool-specific implementations can be added as sequential rules within their corresponding stage files.

## License

MIT

## Contributing

This repository is intended as a research workflow scaffold. Contributions may include improved rule logic, more robust annotation parsing, and expanded prediction models.
