# Data Management Plan (DMP): Fungal Biosynthetic Gene Cluster Pipeline

This document outlines the Research Data Management Plan (DMP) for the FunSuite-BGC-NP pipeline (five steps: BGC Mining with its consensus merging, BGC Annotate, Chemical Structure, Chemical Classification, and Bioactivity & Properties) and its visualization suite, complying with international bioinformatics FAIR (Findable, Accessible, Interoperable, Reusable) data stewardship standards.

---

## 1. Project Organization & Directory Standards

```text
FunSuite-BGC-NP/
├── data/
│   ├── raw/                  # Immutable raw genomic FASTA, GFF3, and input reads
│   ├── processed/            # Standardized FASTA/GFF3 pairs and verified inputs
│   └── genomes/              # Active working genome directories
├── uploads/                  # Web platform staging directory (funsuite serve --upload-dir)
│   └── <sample_id>/          # Unpacked uploaded genome sequence files
├── results/
│   └── <sample_id>/
│       ├── antismash/        # Raw antiSMASH 8.0 output artifacts
│       ├── fbgm/             # Raw f-BGM deep learning predictions (putative_BGC.csv)
│       ├── starfish/         # funsuite starfish / the starfish_mining rule, single-genome scope (T30): input/ (ID maps), geneFinder/ (candidate captains, the family hmmsearch table, sketch neighbourhoods) and funsuite_starfish_run.json; no Starship element boundaries or cargo (they need other genomes)
│       ├── corefinder/       # funsuite corefinder / the corefinder_annotation rule: CoreFinder labels of the antiSMASH regions (consolidation reads its gene roles only, never as candidate BGCs; T108)
│       ├── bigscape/         # funsuite bigscape / the bigscape_clustering rule: BiG-SCAPE 2 run (label funsuite) on the GenBank files of the declared mining directories only, each distinct file once, copied to funsuite_input/ (T108, T133)
│       ├── funbgcex/         # Raw FunBGCeX predictions
│       ├── cassis/           # Raw CASSIS motif co-regulation islands
│       ├── icsbgc/           # Raw ICSBGC isocyanide predictions
│       ├── smips/            # only from a standalone `funsuite smips` (since T316 SMIPS runs in BGC Annotate, bgc_annotate/raw/interproscan_ingest/<chunk>/smips/)
│       ├── mibig_blast/      # funsuite mibig-blast / the mibig_blast rule: <sample_id>_mibig_blast.tsv/.json only, from the declared mining directories (--only)
│       ├── consolidated/     # BGC Mining: final consolidated consensus outputs
│       │   ├── fungi_bgc_consolidated.json  # Primary database schema for FungiBGC-View (BGC Mining; a web job also embeds the structure, classification and bioactivity reports, the web server merges them in memory when it serves a sample)
│       │   ├── fungi_bgc_consolidated.gbk   # Full multi-record GenBank with consensus annotations
│       │   ├── fungi_bgc_consolidated.tsv   # Tabular summary for downstream statistical analysis
│       │   ├── <sample_id>_mibig_blast.tsv/.json  # The MIBiG search behind the consolidated hits (searched here, or reused from mibig_blast/)
│       │   ├── predicted_bgcs/ + bigscape/  # The consolidation's staged candidates and BiG-SCAPE 2 run (T105)
│       │   ├── corefinder/                  # The consolidation's CoreFinder run over clusters/ (--run-corefinder; T105)
│       │   └── clusters/                    # Extracted per-BGC GenBank records (the CoreFinder input, --run-corefinder); exactly the last export, each file's DEFINITION names its BGC (T108)
│       ├── chemical_structure/      # Chemical Structure predictions (chemical_structure.json, stachelhaus_nn_predictions.tsv, structure_routes.tsv, raichu/*.svg, hints/*.svg: PIKAChU's drawings of antiSMASH's core structure hints, T245)
│       ├── chemical_classification/ # Chemical Classification labels (chemical_classification.json, chemical_classification.tsv, chamois/ = the CHAMOIS run)
│       ├── bioactivity_properties/  # Bioactivity & Properties: bioactivity & physicochemical properties (bioactivity_properties.json, bioactivity_predictions.tsv)
│       └── logs/                    # Structured execution logs of this sample (T129): run-<timestamp>-<pid>/ per command or web job (initialization.log, <step id>/tool_*.log, e.g. bgc_mining/ or chemical_structure/) and pipeline_execution.log of a web job
├── logs/                     # Snakemake's rule logs (logs/<sample>/<rule>.log, with the run-<timestamp>-<pid>/ of each command) and the logs of funsuite setup
├── docs/
│   ├── bgc_mining.md                # Step 1 — BGC Mining
│   ├── bgc_annotate.md              # Step 2 — BGC Annotate (specification; the step is not built yet)
│   ├── chemical_structure.md        # Step 3 — Chemical Structure (and chemical_structure_routing*.md, its routing design)
│   ├── chemical_classification.md   # Step 4 — Chemical Classification
│   ├── bioactivity_properties.md    # Step 5 — Bioactivity & Properties
│   ├── data_dictionary.md                     # Formal JSON schema entity & attribute dictionary
│   └── data_management_plan.md                # This DMP document
└── tests/
    ├── test_consolidator.py  # Unit & integration tests for consensus engine
    ├── test_consolidation.py # Full pipeline backward compatibility tests
    ├── test_chemical_structure.py         # Chemical Structure tests
    ├── test_chemical_classification.py         # Chemical Classification tests
    └── test_bioactivity_properties.py         # Bioactivity & Properties tests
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
- **Relocatable results (T138)**: a `results/<sample_id>/` tree can be copied, moved, zipped or served from another location. f-BGM's root entries `fbgm/putative_BGC.csv` and `fbgm/putative_BGC_detail` are relative links (`prediction_result/<unix time>/...`); the path strings inside the JSON reports are either *pointers* to a file of the tree (left absolute, nothing displayed depends on them) or *provenance* of what ran and where (absolute by design), listed in `data_dictionary.md` (*Path fields*). CoreFinder and BiG-SCAPE compare an absolute path (the classifier directory, the Pfam file) when deciding whether to reuse a run, so a tree opened by a checkout whose `third_party/` is elsewhere has them re-run. The web app's ZIP download follows links and names any link that points nowhere in a `MISSING.txt` inside the archive. The README (*Moving or copying a results tree*) has the repair for a tree written before T138.

