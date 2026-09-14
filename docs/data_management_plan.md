# Data Management Plan (DMP): Fungal Biosynthetic Gene Cluster Pipeline

This document outlines the Research Data Management Plan (DMP) for the Step 1 BGC Mining, Consensus Merging, and Visualization suite, complying with international bioinformatics FAIR (Findable, Accessible, Interoperable, Reusable) data stewardship standards.

---

## 1. Project Organization & Directory Standards

```text
FunSuite-BGC-NP/
├── data/
│   ├── raw/                  # Immutable raw genomic FASTA, GFF3, and input reads
│   ├── processed/            # Standardized FASTA/GFF3 pairs and verified inputs
│   └── genomes/              # Active working genome directories
├── results/
│   └── <sample_id>/
│       ├── antismash/        # Raw antiSMASH 8.0 output artifacts
│       ├── fbgm/             # Raw f-BGM deep learning predictions (putative_BGC.csv)
│       ├── starfish/         # Raw Starfish mobile element predictions & cargo
│       ├── corefinder/       # Raw CoreFinder enzyme annotations
│       ├── toucan/           # Raw TOUCAN ML predictions
│       ├── funbgcex/         # Raw FunBGCeX predictions
│       ├── cassis/           # Raw CASSIS motif co-regulation islands
│       ├── icsbgc/           # Raw ICSBGC isocyanide predictions
│       ├── smips/            # Raw SMIPS anchor predictions
│       └── consolidated/     # Final consolidated consensus outputs
│           ├── fungi_bgc_consolidated.json  # Primary database schema for FungiBGC-View
│           ├── fungi_bgc_consolidated.gbk   # Full multi-record GenBank with comBGC annotations
│           ├── fungi_bgc_consolidated.tsv   # Tabular summary for downstream statistical analysis
│           └── clusters/                    # Extracted per-BGC GenBank records for BiG-SCAPE 2
├── scripts/
│   └── run_step1_etl.py      # Standalone reproducible CLI execution script
├── docs/
│   ├── data_dictionary.md    # Formal JSON schema entity & attribute dictionary
│   └── data_management_plan.md # This DMP document
└── tests/
    ├── test_consolidator.py  # Unit & integration tests for consensus engine
    └── test_consolidation.py # Full pipeline backward compatibility tests
```

---

## 2. FAIR Compliance & Data Stewardship

### A. Findability
- **Standard Identifiers**: Every consolidated BGC is assigned a deterministic, human-readable identifier: `BGC_{cluster_index:03d}_{scaffold}` (e.g., `BGC_001_scaffold_1`).
- **Standardized Sample Naming**: Sample identifiers are sanitized against NCBI/GenBank naming conventions.

### B. Accessibility
- All primary outputs are stored in open, machine-readable formats:
  - **JSON (`fungi_bgc_consolidated.json`)**: Structured, schema-validated for programmatic access and web visualization.
  - **GenBank (`fungi_bgc_consolidated.gbk`)**: Standard bioinformatics exchange format compatible with Artemis, Geneious, and IGV.
  - **TSV (`fungi_bgc_consolidated.tsv`)**: Delimited tabular representation for R / Python data science workflows.

### C. Interoperability
- **Ontology Standardization**: Product classes from disparate tools are standardized against the MIBiG 3.1 ontology (`PKS`, `NRPS`, `Hybrid PKS-NRPS`, `Terpene`, `RiPP`, `Saccharide`, `Alkaloid`, `Isocyanide`, `Other`).
- **Coordinate System**: All internal coordinates and boundary spans are mapped to 1-based, inclusive coordinates adhering to GenBank/GFF3 conventions.

### D. Reusability & Provenance
- **Zero Data Loss Policy**: Individual tool predictions, scores, and candidate regions are never discarded during consensus merging; they are preserved losslessly inside `tool_predictions`.
- **Reproducibility**: Environment definitions are pinned in `environment.yml` and `web/package.json` to guarantee bit-for-bit reproducible runs across platforms.

