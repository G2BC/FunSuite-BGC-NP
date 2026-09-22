# FunSuite-BGC-NP Configuration Guide

This directory contains the central configuration files for FunSuite-BGC-NP.

## Files

- **`config.yaml`**: Main workflow configuration parameters, resource allocations, active tool lists, and strategy selections.
- **`samples.tsv`**: Sample sheet defining sample IDs, genome input paths, and sequence formats (`genbank`, `fasta_gff`).

## Configuration Sections

### `samples`
Path to the tab-delimited sample sheet (default: `config/samples.tsv`).

### `tools`
Defines active tools to run across the four pipeline stages:
- **`step1`**: Candidate cluster discovery and consolidation tools (`antismash`, `fbgm`, `toucan`, `funbgcex`, `icsbgc`, `cassis`, `smips`, `starfish`, `corefinder`, `mibig_blast`, `bigscape`, `consolidate`).
- **`step2`**: Chemical structure prediction (`structure`).
- **`step3`**: Chemotaxonomy classification (`classify`).
- **`step4`**: Bioactivity and ADMET scoring (`bioactivity`).

Every name in these lists is verified by the Snakemake `onstart` pre-flight (`preflight_check_tools`) before any job runs. Step names expand to the real tools they call (`structure` → MASPR + RAIChU + BGC-MAP, `classify` → BGC-MAC, `bioactivity` → `pikachu-chem`, `consolidate` → `biopython` + `pydantic`); a tool is ready only with its binaries, packages and weights present, and an unknown name aborts the run. Nothing is downloaded at this stage: run `funsuite setup` first.

### `consolidation`
Parameters of the `bgc_consolidation` rule (`funsuite consolidate` in the CLI): `min_overlap_bp` (default 1), `min_overlap_fraction` (0.0), `starship_cutoff` (50000, forwarded to the consensus engine as `starship_distance_cutoff`), `skip_bigscape`, `skip_mibig_blast`, `skip_corefinder` (all `false`), and the scheduling keys `threads` (1), `mem_mb` (8000), `time_min` (60). In Snakemake the rule depends on the output directory of every other active `step1` entry, including `corefinder`, `mibig_blast` and `bigscape`, so those run first; `corefinder`, `mibig_blast` and `bigscape` themselves depend only on the mining tools.

### `step2.engine`
Chemical structure prediction strategy:
- `ensemble`: Combines MASPR, RAIChU enzymatic assembly, and rule-based prediction.
- `raichu`: Enzymatic peptide/RiPP assembly.
- `maspr`: Deep-learning BGC-to-SMILES prediction.

### `step3.method`
Chemical classification strategy:
- `bgc_mac` / `npclassifier`: NPClassifier hierarchical chemotaxonomy.
- `chemont`: ChemOnt / ClassyFire ontology matching.

### `step4.model`
Bioactivity prediction strategy:
- `ensemble`: Multi-target propensity, ADMET properties, and cytotoxic scoring.
- `chemprop`: Message-passing graph neural network bioactivity prediction.

