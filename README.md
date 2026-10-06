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
├── environment.yml             # Root environment spec (the only one): dev, CLI, web server, consolidation / Step 4 rules
├── Snakefile                   # Backward-compatible delegate wrapper
├── README.md
├── LICENSE                     # GNU AGPL-3.0 text (the package is AGPL-3.0-or-later)
├── NOTICE                      # Third-party attribution, inherited terms, components with no licence
├── AGENTS.md                   # Project rules for AI coding assistants (single source of truth)
├── CLAUDE.md                   # Claude Code entrypoint (imports AGENTS.md, layout, verification commands)
├── .claude/                    # Claude Code project configuration
│   ├── settings.json           # Pre-approved verification commands (tests, lint, dry-run)
│   ├── rules/                  # Path-scoped checklists: frontend.md, backend.md, delivery.md
│   └── skills/                 # Project skills: frontend-mock-data-policy, snakemake-workflow-best-practices
├── .github/workflows/ci.yml    # CI: pytest (unit + heuristic), ruff, snakefmt, snakemake -n, npm test/build
├── .gitignore
├── config/                     # Centralized pipeline configuration & sample sheets
│   ├── config.yaml             # Main configuration (tools, parameters, resources)
│   ├── samples.example.tsv     # Sample-sheet example (tracked): copy it to config/samples.tsv, your own git-ignored list
│   └── README.md               # Configuration reference & schema documentation
├── workflow/                   # Snakemake best-practice workflow root
│   ├── Snakefile               # Canonical Snakemake entrypoint
│   ├── rules/                  # Modular Snakemake rules
│   │   ├── common.smk          # Shared sample ingestion & helper functions
│   │   ├── step_01_bgc_mining.smk                  # Step 1: BGC Identification & Annotation
│   │   ├── step_02_structure_prediction.smk        # Step 2: Chemical Structure Prediction
│   │   ├── step_03_chemical_classification.smk     # Step 3: Chemical Classification
│   │   └── step_04_bioactivity_and_properties.smk  # Step 4: Bioactivity and Properties
│   ├── envs/                   # Isolated tool Conda environment definitions (one per rule)
│   │   ├── antismash.yaml      # Isolated antiSMASH environment
│   │   ├── fbgm.yaml           # Isolated f-BGM environment
│   │   ├── funbgcex.yaml       # Isolated FunBGCeX environment
│   │   ├── icsbgc.yaml         # Isolated ICS BGC environment
│   │   ├── cassis.yaml         # CASSIS rule environment: perl + cassis.pl modules (+ cassis.post-deploy.sh)
│   │   ├── smips.yaml          # SMIPS rule environment: perl < 5.24 + smips.pl modules (+ smips.post-deploy.sh) + Nextflow 26.04.3 on openjdk 17 for InterProScan 6; the pipeline, its data and images come from `funsuite setup`
│   │   ├── meme.yaml           # MEME Suite 4.12.0 helper env for cassis.pl, reached through FUNSUITE_MEME_DIR
│   │   ├── maspr.yaml          # upstream maspr_server.py runtime (helper env, T37), reached through FUNSUITE_MASPR_ENV
│   │   ├── starfish.yaml       # starfish_mining rule env: funsuite only (the starfish toolkit is a helper env)
│   │   ├── starfish_toolkit.yaml        # egluckthaler::starfish 1.1.0 helper env (linux-64), reached through FUNSUITE_STARFISH_ENV
│   │   ├── starfish_toolkit_macos.yaml  # the same env on macOS: the package's pins + its recipe replayed (+ post-deploy)
│   │   ├── corefinder.yaml     # Isolated CoreFinder environment (the only env with transformers)
│   │   ├── raichu.yaml         # Isolated RAIChU environment; runs the Step 2 rule (+ raichu.post-deploy.sh)
│   │   ├── bigscape.yaml       # Isolated BiG-SCAPE environment
│   │   ├── mibig_blast.yaml    # Isolated MIBiG DIAMOND search environment
│   │   └── bgc_mac_map.yaml    # Isolated BGC-MAC/MAP environment
│   └── scripts/                # Python rule runners & design pattern implementations
│       ├── adapters/           # Adapter Pattern: uniform CLI tool execution wrappers
│       │   ├── base.py         # ToolAdapter abstract base class
│       │   └── *.py            # antiSMASH, BiG-SCAPE, CASSIS, CoreFinder, etc.
│       ├── strategies/         # Strategy Pattern: swappable multi-stage algorithms
│       │   ├── base.py         # Strategy abstract base classes
│       │   └── *.py            # ConsensusMining, EnsembleStructure, BgcMac, etc.
│       ├── factory.py          # Factory Pattern: ToolAdapterFactory & StrategyFactory
│       └── run_*.py            # Snakemake script: entrypoints
├── .tests/integration/         # Minimal synthetic integration test suite
│   ├── config/                 # Test config.yaml and samples.tsv
│   └── data/genomes/           # Minimal synthetic GenBank locus
├── data/
│   ├── raw/                    # Immutable raw genomic sequences (FASTA/GFF3)
│   ├── processed/              # Verified, standardized genomic inputs
│   └── genomes/                # Active input genome assemblies
├── docs/
│   ├── step_01_bgc_mining.md                  # Step 1: BGC Mining (Identification and Annotation)
│   ├── step_02_structure_prediction.md        # Step 2: Chemical Structure Prediction
│   ├── step_03_chemical_classification.md     # Step 3: Chemical Classification
│   ├── step_04_bioactivity_and_properties.md  # Step 4: Bioactivity and Properties
│   ├── data_dictionary.md                     # Formal entity and attribute dictionary
│   └── data_management_plan.md                # Research Data Management Plan (DMP) standards
├── src/
│   └── funsuite_bgc_np/
│       ├── __init__.py
│       ├── consolidation/             # Production BGC Consensus Consolidation Package
│       │   ├── consolidator.py        # Pure consensus sweeping window & captain proximity
│       │   ├── etl.py                 # ConsolidationEngine & multi-tool orchestrator
│       │   ├── merger.py              # ConsensusMerger facade
│       │   ├── genome_io.py           # GenBank / FASTA / GFF3 export & synthesis
│       │   ├── models.py              # Pydantic schemas (ConsolidatedBGC, Report, etc.)
│       │   ├── ontology.py            # MIBiG 3.1 product class & coordinate math
│       │   └── parsers/               # Hardened, zero-crash parsers for all 9 tools
│       ├── base.py                    # BaseTool abstraction & ToolRegistry
│       ├── cli.py                     # Unified CLI entry point across all 4 steps
│       ├── mining.py                  # antiSMASH orchestration & multi-tool coordinator
│       ├── fbgm.py                    # f-BGM orchestration & Figshare asset manager
│       ├── funbgcex.py                # FunBGCeX orchestration & compatibility engine
│       ├── icsbgc.py                  # PF05141 anchor-gene scan for isocyanide synthases + upstream cassis.pl borders per anchor (T36)
│       ├── cassis.py                  # CASSIS (upstream cassis.pl per anchor, T32) and SMIPS (InterProScan + upstream smips.pl, T35) wrappers
│       ├── starfish.py                # starfish single-genome Gene Finder wrapper (candidate captains, T30)
│       ├── bigscape.py                # BiG-SCAPE 2 candidate BGC GCF family clustering
│       ├── mibig_blast.py             # MIBiG DIAMOND search + antiSMASH KnownClusterBlast scoring (port)
│       ├── corefinder.py              # CoreFinder/BGC-Finder orchestration
│       ├── step2_structure_predictor.py # Step 2: Chemical Structure Predictor (Tractability Gate, Stachelhaus-NN, RAIChU)
│       ├── chamois.py                 # CHAMOIS wrapper: upstream `chamois predict --cds` in funsuite-chamois, ChemOnt classes from a region's genes (T51)
│       ├── step3_chemical_classifier.py # Step 3: BGC-MAC, CHAMOIS, NPClassifier, ClassyFire, MIBiG-hit class and rule-based class labels
│       ├── step4_bioactivity_properties.py # Step 4: PIKAChU molecular weight; other fields null (not_computed)
│       └── step_reports.py            # Which report Steps 3 and 4 read and the usage error for a missing or unreadable one (T136)
├── tests/
│   ├── conftest.py             # Test tiers: unit (default), heuristic, integration; clears the host's FUNSUITE_* variables for the unit tier
│   ├── test_host_environment.py # Pins that clearing (hostile values, prefix, scan of the variables src/ reads)
│   ├── fixtures/               # Real upstream outputs the parser tests read (README.md: provenance)
│   ├── test_consolidator.py    # Unit & integration tests for consensus engine
│   ├── test_consolidation.py   # Full pipeline backward compatibility tests
│   ├── test_step2.py           # Step 2 structure prediction test suite
│   ├── test_step3.py           # Step 3 chemical classification test suite
│   ├── test_step4.py           # Step 4 bioactivity & properties test suite
│   └── test_*.py               # Individual tool unit test suites
└── web/                        # FunSuite-BGC-NP React / Vite interactive web studio
    ├── package.json
    ├── src/
    │   ├── pages/              # Studio views: Home, Progress, About, Help, Dashboard, Explorer, Visualizer, Network
    │   ├── components/         # Multi-track visualizer, GCF graph, DataGrid, Navbar, Footer
    │   ├── types/bgc.ts        # Strict TypeScript interfaces matching Pydantic schemas
    │   └── tests/              # Frontend schema ingestion & export tests
    └── vite.config.ts
```

### AI Assistant Configuration

Development with AI coding assistants is configured in the repository:

- `AGENTS.md` holds all project rules (installation vs. initialization, documentation, frontend accessibility, testing, mock data, Snakemake standards, commits). It is tool-neutral and is the single source of truth.
- `CLAUDE.md` is the Claude Code entrypoint. It imports `AGENTS.md` and adds the repository layout and verification commands. `AGENTS.md` overrides any skill that conflicts with it.
- `.claude/rules/` holds path-scoped checklists loaded only when matching files are touched: `frontend.md` (`web/**`), `backend.md` (Python package, workflow, config, tests) and `delivery.md` (always).
- `.claude/skills/` holds the project skills `frontend-mock-data-policy` and `snakemake-workflow-best-practices`.
- `.claude/settings.json` pre-approves the verification commands; personal overrides go in the git-ignored `.claude/settings.local.json`.

## Pipeline Architecture & Modular Tools

| Pipeline step | Purpose | Available tools | CLI entry points |
| --- | --- | --- | --- |
| **Step 1 - BGC Mining (Identification and Annotation)** | Detect candidate BGC regions, calculate MIBiG homology, cluster into BiG-SCAPE GCFs, and annotate gene/cluster functions. | • **antiSMASH** (Profile HMMs & ClusterBlast)<br>• **f-BGM** (Deep learning, f-DLC & f-ESM2)<br>• **FunBGCeX** (Curated FunBGCs database & HMMs)<br>• **SMIPS** (PKS/NRPS/DMATS anchor genes from InterProScan 6 domains via the upstream `smips.pl`; InterProScan 6 needs Nextflow and a container engine, a TSV computed elsewhere is accepted)<br>• **CASSIS** (promoter-motif island borders around anchor genes via the upstream `cassis.pl` + MEME/FIMO, one run per anchor; borders come only from `cassis.pl`, output parser pending T33)<br>• **icsbgc** (PF05141 isocyanide synthase anchor-gene scan via pyhmmer, each anchor delimited by the upstream `cassis.pl` with the Fungal_ICSBGCs cut-offs; `--skip-cassis` keeps anchor-only loci)<br>• **Starfish** (candidate Starship captains, their family and `sketch` neighbourhoods in one genome via the upstream starfish Gene Finder chain; no element boundaries; the linux-64 package or, on macOS, its recipe replayed; run for real on Af293 in a linux/amd64 container and on macOS/arm64)<br>• **MIBiG DIAMOND search** (DIAMOND blastp against antiSMASH's KnownClusterBlast MIBiG database for candidate BGCs whose tool gave no MIBiG hit, before consolidation, ranked with antiSMASH 8.0.4's KnownClusterBlast scoring ported line by line, `upstream:antismash-kcb-algorithm@8.0.4`)<br>• **BiG-SCAPE 2** (Gene Cluster Family GCF clustering across all candidate BGCs before consolidation)<br>• **CoreFinder** (Optional ESM-2 + RoBERTa transformer token classifier for core/tailoring annotation run post-consolidation across all consensus BGCs; off by default) | `funsuite mine`<br>`funsuite consolidate`<br>`funsuite antismash`<br>`funsuite corefinder`<br>`funsuite fbgm`<br>`funsuite funbgcex`<br>`funsuite smips`<br>`funsuite cassis`<br>`funsuite icsbgc`<br>`funsuite starfish`<br>`funsuite bigscape`<br>`funsuite mibig-blast` |
| **Step 2 - Chemical Structure Prediction** | Evaluate Tractability Gate (NRPS, T1PKS, Hybrids, RiPPs), harvest A/AT domain specificities & signatures, mine fungal RiPP precursor smORFs & hypothesise cleavage sites, match unassigned A-domain Stachelhaus codes (Stachelhaus-NN heuristic) or call them with the upstream MASPR server, assemble the collinear chemical structure (SMILES), score cross-modal BGC-structure match with BGC-MAP, and render publication-quality SVG diagrams with RAIChU. | • **Stachelhaus-NN** (A-domain code matcher, FunSuite heuristic)<br>• **MASPR** (upstream A-domain substrate predictor, `--engine maspr`; ESM-2 650M via its own server)<br>• **RAIChU** (Collinear assembly-line drawing, RiPP linear core peptide, SVG diagrams; no tailoring or macrocyclisation is declared)<br>• **Fungal RiPP precursor hunter** (FunSuite heuristic, unbenchmarked: smORF discovery, motif cleavage *hypotheses*: MSDIN, dikaritin, borosin)<br>• **BGC-MAP** (Cross-modal BGC-to-SMILES match scoring ensemble)<br>• **AntiSmashHarvester** (A & AT specificities & signatures)<br>• **Tractability Gate** (NRPS, PKS, Hybrid collinear assembly & RiPP precursor routing) | `funsuite structure`<br>`funsuite predict-structure`<br>`funsuite step2`<br>`funsuite maspr`<br>`funsuite bgc-map`<br>`funsuite ripp` |
| **Step 3 - Chemical Classification** | Predict biosynthetic classes with the BGC-MAC deep learning attention ensemble, optionally (opt-in, local) predict ChemOnt classes from the genes of each region with CHAMOIS (no structure needed), classify each predicted SMILES into the NPClassifier natural-product ontology (pathway, superclass, class) through the GNPS2 REST service, classify the same SMILES into the ClassyFire ChemOnt taxonomy (kingdom, superclass, class, subclass, each with its `chemont_id`) through the ClassyFire REST service, copy the chemical class of the Step 1 MIBiG top hit, and attach a FunSuite rule-based class derived from the consensus class. | • **BGC-MAC** (6-class multi-attention ensemble: NRP, Polyketide, Terpene, RiPP, Saccharide, Other)<br>• **NPClassifier** (REST service, one call per unique Step 2 SMILES, cached on disk; `upstream:npclassifier@<date>`, `null` on failure)<br>• **ClassyFire** (REST service: RDKit InChIKey lookup on the Fiehn HTTPS mirror, then the Wishart origin, query submission on a miss; `upstream:classyfire@2.1`, `null` when ClassyFire holds no classification)<br>• **CHAMOIS** (opt-in: `funsuite classify --chamois`, `step3.chamois.enabled: true` or the web launcher's box; upstream `chamois predict --cds` 0.2.2 on the distinct region GenBank files of the sample in one run, locally in `funsuite-chamois` through `FUNSUITE_CHAMOIS_ENV`, nothing is sent anywhere; the ChemOnt classes above upstream's 0.5 call in a `chamois` block, `upstream:chamois@0.2.2`, separate from ClassyFire; a run without it says "not requested")<br>• **MIBiG hit class** (copied from the Step 1 MIBiG top hit)<br>• **FunSuite rule-based class** (`funsuite-heuristic:class-rule`: NRP, Polyketide, Polyketide+NRP, Terpene, Alkaloid) | `funsuite classify`<br>`funsuite classify-chemical`<br>`funsuite step3`<br>`funsuite bgc-mac`<br>`funsuite chamois`<br>`funsuite npclassifier`<br>`funsuite classyfire` |
| **Step 4 - Bioactivity and Properties** | Profile each predicted SMILES: molecular weight with PIKAChU; logP, TPSA, HBD/HBA, QED and Lipinski violations with ADMET-AI (the upstream `admet_predict` command, whose stereo-centre / PAINS-BRENK-NIH alert counts, 41 TDC ADMET endpoints and DrugBank percentiles are kept in `metadata.admet_ai`); and, only if you ask for it (opt-in), the 73 pharmacokinetic and toxicity endpoints of the Deep-PK web service in a separate `deeppk` block (**the SMILES are then sent to the University of Queensland server**; nothing is sent by default, on the CLI, in Snakemake or from the web launcher). Rotatable bonds, the five bioactivity propensity scores and predicted targets are `null` (`not_computed`): no tool produces them; the former hand-written approximations and per-class constants were removed (T11). | • **PIKAChU** (average molecular mass from the predicted SMILES, `upstream:pikachu-chem@<version>`)<br>• **ADMET-AI** (Chemprop ensembles trained on TDC ADMET data + RDKit physicochemical block, `upstream:admet-ai@2.0.1`; runs in `workflow/envs/admet_ai.yaml`, `--skip-admet-ai` to leave its fields `null`)<br>• **Deep-PK** (REST service: one job over the unique SMILES, polled to a deadline, cached on disk, each molecule sent once whatever its spelling; `upstream:deep-pk@<date>`, its own `deeppk` block beside ADMET-AI's fields; **opt-in**: `--deeppk`, `deeppk.enabled: true` or the launcher's box, otherwise nothing is sent) | `funsuite bioactivity`<br>`funsuite predict-bioactivity`<br>`funsuite step4`<br>`funsuite predict`<br>`funsuite admet-ai`<br>`funsuite deeppk` |

Each tool is **optional and isolated**:
- Any tool can be run on its own via its dedicated CLI subcommand (e.g. `funsuite antismash`, `funsuite corefinder`, `funsuite fbgm`, `funsuite funbgcex`, `funsuite smips`, `funsuite cassis`, `funsuite icsbgc`, `funsuite starfish`, `funsuite bigscape`, `funsuite mibig-blast`).
- Stage execution commands accept `--tools` to select which tools to run in canonical order. Candidate BGCs are automatically queried against MIBiG via DIAMOND (ranked with antiSMASH's KnownClusterBlast scoring) and clustered via BiG-SCAPE 2 before consensus consolidation. Post-consolidation CoreFinder is optional (off by default) and can be enabled via `--run-corefinder` or by specifying `corefinder` in `--tools`.
- In Snakemake, enabled tools are controlled via `config.yaml` or `--config`, and each rule runs inside its dedicated isolated Conda environment (`workflow/envs/*.yaml`; see [Rule wiring](#rule-wiring-envs-dag-and-adapter-subprocesses)).

### Tool integration status & references

Every tool named in this README, on the web About page and in the pipeline tool cards carries one of three integration statuses. **wrapped**: the upstream tool runs (subprocess or package call) and produced the value. **heuristic**: FunSuite code stands in for it and every value it emits is labelled `method: funsuite-heuristic:<name>` (or `not_computed`). **not integrated**: nothing runs and the corresponding fields are `null`. Each DOI below was resolved against the Crossref API and points to the paper (or preprint) of the named tool; `web/src/pages/AboutPipelinePage.tsx` holds the same list and must be kept in sync with this table.

| Tool | Step | Status | Reference |
| --- | --- | --- | --- |
| antiSMASH 8 | 1 | wrapped | Blin et al. 2025, *Nucleic Acids Res.* 53(W1): W32–W38, [10.1093/nar/gkaf334](https://doi.org/10.1093/nar/gkaf334) |
| f-BGM | 1 | wrapped | Zhou et al. 2025, *bioRxiv*, [10.1101/2025.07.08.662937](https://doi.org/10.1101/2025.07.08.662937) |
| CoreFinder (BGC-Finder) | 1 | wrapped (optional, off by default) | Kang et al. 2025, *bioRxiv*, [10.1101/2025.04.29.651206](https://doi.org/10.1101/2025.04.29.651206) |
| FunBGCeX | 1 | wrapped | Tang & Matsuda 2024, *Nat. Commun.*, [10.1038/s41467-024-48771-7](https://doi.org/10.1038/s41467-024-48771-7) |
| icsbgc (Fungal_ICSBGCs) | 1 | wrapped: pyhmmer `PF05141` scan (upstream step 1) + upstream `cassis.pl` once per anchor with upstream's cut-offs, borders read from the first row of its prediction table as upstream's `CassisToClusters.py` reads them (steps 2–3, T36; `boundary_method: upstream:cassis@<commit>`). Upstream step 4 (BiG-SCAPE `--anchorfile`) is not wired; `--skip-cassis` leaves `boundary_method: not_computed` | Nickles et al. 2023, *Nucleic Acids Res.* 51(14): 7220–7235, [10.1093/nar/gkad573](https://doi.org/10.1093/nar/gkad573) |
| CASSIS & SMIPS | 1 | both wrapped: upstream `cassis.pl` per anchor gene (T32, parsed since T33) and upstream `smips.pl` on InterProScan 6 output (T35, T80) | Wolf et al. 2016, *Bioinformatics* 32(8): 1138–1143, [10.1093/bioinformatics/btv713](https://doi.org/10.1093/bioinformatics/btv713); InterProScan 6: Blum et al. 2026, *Bioinformatics Advances* 6(1): vbag141, [10.1093/bioadv/vbag141](https://doi.org/10.1093/bioadv/vbag141) |
| Starfish | 1 | wrapped for one genome (T30): upstream `annotate → consolidate → sketch` + the tutorial's captain-family `hmmsearch` via subprocess; element boundaries need other genomes and are not computed; the linux-64 package or, on macOS, its recipe replayed; run for real on Af293 in a linux/amd64 container and on macOS/arm64; the parser reads the candidate captains (T31), consolidation does not use them until T77 | Gluck-Thaler & Vogan 2024, *Nucleic Acids Res.* 52(10): 5496–5513, [10.1093/nar/gkae327](https://doi.org/10.1093/nar/gkae327) |
| MIBiG DIAMOND search | 1 | wrapped DIAMOND + ported scoring (`upstream:antismash-kcb-algorithm@8.0.4`): real DIAMOND blastp with antiSMASH's options against its KnownClusterBlast database; the ranking is antiSMASH 8.0.4's KnownClusterBlast scoring reimplemented line by line (T41), equal to antiSMASH's own ranking on all 44 Af293 regions | antiSMASH 8: Blin et al. 2025, *Nucleic Acids Res.* 53(W1): W32–W38, [10.1093/nar/gkaf334](https://doi.org/10.1093/nar/gkaf334) |
| BiG-SCAPE 2 | 1 | wrapped | Navarro-Muñoz et al. 2020, *Nat. Chem. Biol.* 16: 60–68, [10.1038/s41589-019-0400-9](https://doi.org/10.1038/s41589-019-0400-9) |
| FunSuite Consensus Merger | 1 | heuristic (`funsuite-heuristic:consensus-sweep`) | — |
| MASPR (tool id `maspr`) | 2 | wrapped (T37): the upstream `maspr_server.py` at pinned commit `bf975f7`, launched in the `funsuite-maspr` helper env, `POST /predict` per gene protein (a domain upstream misses is retried on a window of that protein, `--maspr-flank`); `method: upstream:maspr@<commit>`, `confidence: null` (upstream returns a ranking, no probabilities). Verified live on darwin/arm64: 19 of the 28 distinct A domains called on GCA_014839625.1, the rest left `null` with upstream's own reason. x86-64 `aden_predict` binaries only (Rosetta 2 on Apple silicon; no linux-aarch64) | Adduri et al. 2025, *bioRxiv*, [10.1101/2025.01.13.632878](https://doi.org/10.1101/2025.01.13.632878) |
| Stachelhaus-NN (tool id `stachelhaus_nn`) | 2 | heuristic (`funsuite-heuristic:stachelhaus-nn`) | reference table published with MASPR (above), downloaded by `funsuite setup` (T72); the matcher itself is FunSuite code |
| Fungal RiPP precursor hunter | 2 | heuristic, unbenchmarked (`funsuite-heuristic:ripp-hunter (unbenchmarked)`): keyword/Pfam text scan plus regex leader-core guesses; family and boundary are hypotheses (T22). Replacing it with FunBGCeX `-m ripps` output is follow-up work. | — |
| RAIChU | 2 | wrapped | Terlouw et al. 2024, *J. Cheminform.*, [10.1186/s13321-024-00898-x](https://doi.org/10.1186/s13321-024-00898-x) |
| BGC-MAP | 2 | wrapped | Lu et al. 2026, *J. Chem. Inf. Model.* 66(1): 138–151, [10.1021/acs.jcim.5c02082](https://doi.org/10.1021/acs.jcim.5c02082) |
| BGC-MAC | 3 | wrapped | Lu et al. 2026, *J. Chem. Inf. Model.* 66(1): 138–151, [10.1021/acs.jcim.5c02082](https://doi.org/10.1021/acs.jcim.5c02082) |
| ClassyFire | 3 | wrapped (REST service: entity lookup on the Fiehn mirror `cfb.fiehnlab.ucdavis.edu` then the origin `classyfire.wishartlab.com`, query submission on a miss; `null` when unclassified. Query submission is unverified live: the origin answered HTTP 500 to every submission on 2026-09-23) | Djoumbou Feunang et al. 2016, *J. Cheminform.*, [10.1186/s13321-016-0174-y](https://doi.org/10.1186/s13321-016-0174-y) |
| CHAMOIS | 3 | wrapped (T51): upstream `chamois predict --cds` 0.2.2 (bioconda) in `workflow/envs/chamois.yaml`, reached through `FUNSUITE_CHAMOIS_ENV`; model and Pfam 38.0 HMMs ship in the package; FunSuite never imports it (GPL-3.0-or-later). **Opt-in everywhere** (decision 15, T101): `funsuite classify --chamois`, `step3.chamois.enabled: true` or the web launcher's box, off by default; it runs locally and sends nothing anywhere | Larralde & Zeller 2025, *bioRxiv*, [10.1101/2025.03.13.642868](https://doi.org/10.1101/2025.03.13.642868) |
| NPClassifier | 3 | wrapped (REST service at `npclassifier.gnps2.org`, or self-hosted; `null` on failure) | Kim et al. 2021, *J. Nat. Prod.*, [10.1021/acs.jnatprod.1c00399](https://doi.org/10.1021/acs.jnatprod.1c00399) |
| PIKAChU | 4 | wrapped (molecular weight only) | Terlouw et al. 2022, *J. Cheminform.*, [10.1186/s13321-022-00616-5](https://doi.org/10.1186/s13321-022-00616-5) |
| ADMET-AI | 4 | wrapped (upstream `admet_predict` 2.0.1 in `workflow/envs/admet_ai.yaml`; weights ship in the wheel; `null` for a SMILES RDKit rejects) | Swanson et al. 2024, *Bioinformatics*, [10.1093/bioinformatics/btae416](https://doi.org/10.1093/bioinformatics/btae416) |
| Deep-PK | 4 | wrapped (REST service at `biosig.lab.uq.edu.au/deeppk`, no code or weights published; **opt-in everywhere**: `funsuite bioactivity --deeppk`, `deeppk.enabled: true` or the web launcher's box, off by default so nothing is sent; `null` for a molecule the service refuses, an unreachable service stops Step 4) | Myung, de Sá & Ascher 2024, *Nucleic Acids Res.*, [10.1093/nar/gkae254](https://doi.org/10.1093/nar/gkae254) |

No standalone Chemprop model is planned: ADMET-AI already runs Chemprop ensembles.

## Results Directory Hierarchy & Idempotent Reuse

### Sample-Centric Results Organization
For each execution, the pipeline creates **only one result folder named after the input folder (the sample)**, with subfolders for each executed tool:

```text
results/
└── <sample>/                   # Single result folder named after the input sample
     ├── consolidated/          # Step 1 Consensus Merged database (JSON, TSV, GFF3, GBK)
     │   ├── fungi_bgc_consolidated.json
     │   ├── fungi_bgc_consolidated.tsv
     │   ├── fungi_bgc_consolidated.gff3
     │   ├── fungi_bgc_consolidated.gbk
     │   ├── <sample>_mibig_blast.tsv/.json   # the MIBiG search behind the consolidated hits: made here, or reused from mibig_blast/ when that records the same search (T98)
     │   ├── predicted_bgcs/    # the candidate BGCs staged for the consolidation's BiG-SCAPE run (T105)
     │   ├── bigscape/          # the consolidation's BiG-SCAPE run (label funsuite_candidates): bigscape.db, output_files/, funsuite_runs/ (T105)
     │   ├── corefinder/        # the consolidation's CoreFinder run over clusters/ (--run-corefinder), or none when a matching run was reused (T105)
     │   └── clusters/          # Sliced regional GenBank files for each consolidated BGC (--run-corefinder); holds exactly the last export, each file's DEFINITION names its BGC and span (T108)
     │       ├── <sample>_BGC001.gbk
     │       └── ...
     ├── antismash/             # antiSMASH interactive HTML and .region*.gbk records
     ├── corefinder/            # funsuite corefinder / the corefinder_annotation rule: CoreFinder labels of the antiSMASH regions (or genome) + TSV/JSON summaries; consolidation reads its gene roles only (annotations, never candidate BGCs, and only while its run record matches the current antiSMASH regions; T108) and never writes it
     ├── fbgm/                  # f-BGM runs in prediction_result/<unix time>/ (putative_BGC.csv, putative_BGC_detail/), newest linked at the root by relative links (T138), fbgm_manifest.json
     ├── funbgcex/              # FunBGCeX allBGCs.csv and cluster GenBanks
     ├── smips/                 # SMIPS: proteins.fasta + annotation.tsv (inputs), proteins.fasta.tsv (InterProScan), the two smips.pl tables, <sample>_smips_anchors.txt, <sample>_smips_runs.json
     ├── cassis/                # CASSIS: annotation.tsv + genome.fasta (cassis.pl inputs), PROMOTERS/ and <anchor>/{meme,fimo,CLUSTER}/ (written by cassis.pl), <sample>_cassis_runs.json
     ├── icsbgc/                # icsbgc: locus GenBank/FASTA/GFF3 + <sample>_ics_summary.{tsv,json} + funsuite_icsbgc_run.json (mode and cut-off of the run); boundaries/ = the cassis.pl working directory (annotation.tsv, genome.fasta, PROMOTERS/, <anchor>/CLUSTER/, <sample>_cassis_runs.json)
     ├── starfish/              # starfish: input/ (formatted genome, ID maps), geneFinder/ (annotate, sketch, family hmmsearch), funsuite_starfish_run.json
     ├── bigscape/              # funsuite bigscape / the bigscape_clustering rule (label funsuite): bigscape.db, output_files/<label>_<timestamp>_c<cutoff>/<bin>/ (clustering TSV + network), funsuite_runs/ (cache manifests); consolidation never writes it (T105)
     ├── mibig_blast/           # <sample>_mibig_blast.tsv/.json: MIBiG DIAMOND hits ranked with antiSMASH KnownClusterBlast scoring (funsuite mibig-blast / the mibig_blast rule only; consolidation reads it, never writes it)
     └── logs/                  # the run logs of every funsuite command and web job on this sample: run-<timestamp>-<pid>/ (initialization.log, step_*/tool_*.log), and a web job's pipeline_execution.log (T129)
```

- **Preservation of Version Dotted Accessions**: Inputs like `NC_007194.1` or `GCF_000002655.1` retain their full accession version string, preventing double-nested folders (e.g. `results/NC_007194.1/corefinder` instead of `results/NC_007194.1/NC_007194/corefinder`).

### Where the run logs go (T129)

Every `funsuite` command writes its structured run log into a directory of its own, `run-<timestamp>-<pid>/` (`initialization.log` for the pre-flight and `step_<n>_*/tool_*.log` for each tool), and prints its path on the first line (`FunSuite-BGC-NP  •  logs: ...`). Where that directory is made does not depend on where the command is started from. One order, for the CLI, the web server and the Snakemake rules:

1. `--log-dir DIR`, when the command is given it;
2. else the `FUNSUITE_LOG_DIR` environment variable (an empty value is unset);
3. else `logs/` **beside the results the command works on**: `results/<sample>/logs/` for a command that takes a sample (`mine`, `antismash` and the other Step 1 tools, `consolidate`, `bigscape`, `mibig-blast`, `structure`, `maspr`, `classify`, `bioactivity`; for the Step 1 tools, the sample directory their output goes to), `<output-dir>/logs/` for `annotate`, and the directory of `-o` (else of `--workdir`) for the single-tool commands that write one file (`bgc-mac`, `bgc-map`, `ripp`, `npclassifier`, `classyfire`, `deeppk`, `admet-ai`, `chamois`);
4. else `logs/` in the current directory. Only `funsuite setup`, `bootstrap-*` and those single-tool commands when they print their result and name no file or directory (`funsuite npclassifier --smiles ...` without `-o`) reach it. `funsuite view` writes no run log of its own: `--log-dir` / `FUNSUITE_LOG_DIR` reach the web jobs it runs.

`funsuite <command> --help` states the directory of that command. A web job logs into `results/<sample>/logs/run-<timestamp>-<pid>/` from its first line (before T129 into the server's working directory, copied into the sample when the job finished), next to `pipeline_execution.log`, the job's own log, which the ZIP download packs with the rest of the sample. Each Snakemake rule passes `--log-dir <directory of the rule's own log>` (`logs/<sample>/`) to the command it runs, so a workflow run leaves its `run-*` directories next to the rule logs and nothing in Snakemake's working directory. `logs/` of a sample is ignored when a later run reads the sample's predictions (it is in `NON_MINING_RESULT_DIRS`).

```bash
# no logs/ appears where the command is started: the log is in results/NC_007194.1/logs/run-*
cd "$(mktemp -d)" && funsuite consolidate /path/to/results/NC_007194.1 && ls -A .   # empty
# one directory for every run of this shell
export FUNSUITE_LOG_DIR=$HOME/funsuite-logs
```

### Universal Output Reuse (Caching)
All 8 Step 1 tools automatically detect if complete results already exist in `results/<sample>/<tool>/`. When existing results are verified, the tool skips redundant execution and immediately informs the user:
```text
• Reused completed antiSMASH output: /path/to/results/NC_007194.1/antismash
• Reused completed CoreFinder output: /path/to/results/NC_007194.1/corefinder
• Reused completed f-BGM output: /path/to/results/NC_007194.1/fbgm
```
This guarantees fast, idempotent reruns across the entire suite. CoreFinder reuses a completed run only when its `<sample>_corefinder_summary.json` records the same run (the GenBank files read, by name and SHA-256, and the BGC-Finder, classifier and ESM-2 revisions); otherwise it says why (`Not reusing the CoreFinder run in …: its run differs in inputs …`) and runs again (T105). The consolidation reuses a BiG-SCAPE or CoreFinder run the same way, only from its record, never from file names.

### Moving or copying a results tree

A `results/<sample>/` directory can be copied (`cp -a`, `rsync -a`, `tar`), moved, zipped, or served from another location (`funsuite view <other results directory>`): the web app reads the files inside the tree and nothing else. Since T138 f-BGM's two root entries, `fbgm/putative_BGC.csv` and `fbgm/putative_BGC_detail`, are **relative** links (`prediction_result/<unix time>/putative_BGC.csv`), so they still resolve after the tree moves; an absolute link pointed into the tree where the run was made and dangled everywhere else. The consolidation does not read these two links (it takes the newest `prediction_result/<unix time>/putative_BGC.csv` itself), so a dangling one never changed a result.

The path strings inside the reports are of two kinds (the field-by-field lists are in `docs/data_dictionary.md`, *Path fields*):

- **Pointers to a file inside the tree** (the RAIChU SVG paths of `structures/step2_predictions.json` and of every `structure_prediction` in `consolidated/fungi_bgc_consolidated.json`, the `*_tsv_path` fields and `metadata.source_file` of the Step 2-4 reports, `metadata.bigscape.output_dir`, `reused_from` of `<sample>_mibig_blast.json`, `source_genbank` of the CoreFinder summary): absolute, as written. They are left absolute on purpose: the web app displays nothing through them (it takes a diagram's text from the recorded path only when that file exists and otherwise finds it by BGC id in `structures/raichu/`; a copy read while the original still exists at the recorded path therefore shows the same diagram), and changing them would change the data contract for no display benefit.
- **Provenance** (what ran, where): the `command` lists of the f-BGM, FunBGCeX, CASSIS and SMIPS manifests, the `*_script` and `interproscan_install` entries of `tool_version`, starfish's `toolkit.bin` and `tool_version.executables`, `search.database_dir`, CoreFinder's `model_dir`, the Stachelhaus-NN table path. They record the machine the tool ran on and stay as they were.

What compares an absolute string is a reuse check, and it fails safe, by recomputing. **CoreFinder** reuses a run only when its summary's `run` record has the same `model_dir` (the classifier directory under the checkout's `third_party/corefinder/model/`) as the run about to be made, and **BiG-SCAPE** puts the path of the `Pfam-A.hmm` it reads in its cache key. A tree opened by a checkout whose `third_party/` lies elsewhere (another machine, another clone) therefore has both re-run: CoreFinder says why (`Not reusing the CoreFinder run in …: its run differs in model_dir`) and takes about 14 minutes for six regions, BiG-SCAPE seconds. The same checkout, at the same path, reuses both. Default asset roots are resolved paths (T138, like `FUNSUITE_<TOOL>_DIR`): a checkout and its git worktree, or a `third_party/` that is a link to a bigger disk, record the real path, so they agree with each other; a tree made before T138 through such a link recorded the link's path and is recomputed once.

The ZIP of `GET /api/results/download` (the web app's download button) archives a link through its target, a link to a directory included, and never fails on a link that points nowhere: that entry is left out and named in a `MISSING.txt` inside the ZIP (and in the server log). The one other absolute link a run leaves is `corefinder/.staged_inputs/<stem>.gbk`, made only when CoreFinder's input is a `.gbff` / `.genbank` file: it points at the input genome, is not a result, and is named in `MISSING.txt` once the tree has moved.

**Repair a tree written before T138** (absolute f-BGM links, now dangling after a copy; nothing else needs repair), from `results/<sample>/fbgm/`:

```bash
cd results/<sample>/fbgm
RUN=$(jq -r .run_dir fbgm_manifest.json)        # prediction_result/<unix time>
ln -sfn "$RUN/putative_BGC.csv" putative_BGC.csv
ln -sfn "$RUN/putative_BGC_detail" putative_BGC_detail
ls -l putative_BGC.csv putative_BGC_detail      # both relative now
```

## Installation & Automated Setup

> **Mandatory Rule**: All downloads and configurations must occur during installation and **NOT** during initialization.
> At runtime, FunSuite verifies that all required models and databases are already present on disk; no network downloads occur during analysis.

### Quick Start: Automated Setup

Two commands install everything; after them nothing is installed, downloaded or configured again:

```bash
# 1. Create and activate the root conda environment (environment.yml is the only root spec).
#    Its pip section installs the FunSuite package in editable mode with the `structure` and
#    `dev` extras (`-e .[structure,dev]`), plus conda-forge rdkit for ClassyFire. It carries no
#    third-party tool: antiSMASH, BiG-SCAPE, DIAMOND, f-BGM, BGC-MAC/BGC-MAP (torch) and the
#    others each get their own env in step 2.
mamba env create -f environment.yml
conda activate funsuite-bgc-np

# 2. Install everything else, from the repository root: the tool conda environments, every
#    database, model and upstream clone (in dependency order), Snakemake's rule environments,
#    then a verification of each tool where it runs. Rerunnable: finished parts are reused.
funsuite setup
# Deactivate, then activate the root environment: setup stored the FUNSUITE_<TOOL>_ENV variables
# in it, and conda sets stored variables when an environment is ACTIVATED. A second plain
# `conda activate funsuite-bgc-np` in the shell where it is already active changes nothing (the
# variables stay unset), so `funsuite view` and `snakemake` would report antiSMASH, CASSIS, SMIPS
# and the rest as missing although setup ended with every tool ready. Opening a new terminal and
# activating there does the same.
conda deactivate && conda activate funsuite-bgc-np

# Audit at any time (nothing is downloaded or installed); exits 1 when a tool is not ready.
funsuite setup --check-only

# Only after moving or re-cloning the checkout: refresh the editable install.
pip install -e ".[structure,dev]"

# Build the web app (web/dist is git-ignored and served from disk: build it once, and again after
# every update that touches web/), then start it from THAT shell: the stored variables must be
# set in it (see below), or the launcher reports antiSMASH, CASSIS and SMIPS as missing.
npm --prefix web ci && npm --prefix web run build
funsuite view --host 127.0.0.1 --port 8080 --no-browser
```

`funsuite setup` and `funsuite setup --check-only` verify each tool inside its own activated environment, so they can pass while the shell you ran them in lacks the stored variables. Then the last lines of their output say `ACTION NEEDED` with the `conda deactivate && conda activate <env>` step; `funsuite view` prints the same as a `WARNING` in its start-up banner, `GET /api/health` returns it as `env_warning`, the launcher shows it in an amber banner above the upload area, and a job that fails its pre-flight for that reason names the variable and the step instead of asking you to run `funsuite setup` again.

**macOS.** Four environments pin a package that has no working osx-arm64 build: `funsuite-meme` (MEME 4.12.0), `funsuite-smips` (perl < 5.24), `funsuite-antismash` (antiSMASH's `nrpys`, whose noarch build wraps a Linux wheel) and `funsuite-starfish-toolkit`. On Apple silicon `funsuite setup` creates them, and Snakemake's copies of `antismash.yaml` and `smips.yaml`, for osx-64, and they run under Rosetta 2, the route bioconda documents for Apple silicon. `egluckthaler::starfish` has no macOS build at all, so on macOS the toolkit comes from `workflow/envs/starfish_toolkit_macos.yaml`, whose post-deploy script builds starfish from the commit the package is built from. Install the two host prerequisites once; setup stops the affected environments with these commands when one is missing:

```bash
softwareupdate --install-rosetta --agree-to-license   # Apple silicon: runs the osx-64 environments
xcode-select --install                                 # macOS SDK: compiles starfish's CNEFinder
```

Useful variants: `funsuite setup --tools icsbgc,maspr` installs (or, with `--check-only`, checks) only those tools plus the tools they require (`icsbgc` pulls in `cassis`); `funsuite setup --tools antismash` also re-runs antiSMASH's database downloader when the databases are complete (a full checksum pass), which a plain setup, and a tool that only requires `antismash` (`--tools bigscape`), skip; the pipeline steps `structure`, `classify` and `bioactivity` expand to their tools. `--skip-snakemake-envs` leaves out phase 3 on hosts that never run the Snakemake workflow (a later `snakemake --use-conda` would then build those environments on its first run). CoreFinder's published checkpoints can additionally be proven to load with no missing or unexpected weight:

```bash
HF_HOME=$PWD/third_party/corefinder/huggingface HF_HUB_OFFLINE=1 conda run -n funsuite-corefinder \
  python -m funsuite_bgc_np.corefinder_driver --verify-checkpoints third_party/corefinder/model
```

#### What `funsuite setup` does

The installation plan is the dependency graph `SETUP_STEPS` in `src/funsuite_bgc_np/setup_tools.py`: a tool that `requires` another is installed after it and is **blocked** when that one fails; a tool that comes `after` another reuses a download of it but installs without it. The default order is `antismash → mibig_blast → bigscape → fbgm → funbgcex → corefinder → cassis → icsbgc → smips → starfish → stachelhaus_nn → raichu → bgc_mac_map → maspr → npclassifier → classyfire → chamois → admet_ai → deeppk`. A failure never stops the other tools: setup finishes, prints a summary of what is ready, not ready, failed or blocked, and exits 1. Logs of every conda and Snakemake command are kept under `logs/run-<timestamp>/` (`env-<name>.log`, `snakemake-envs.log`).

| Tool | Requires (hard) / after (reuse) | Why |
|---|---|---|
| `mibig_blast`, `bigscape` | requires `antismash` | KnownClusterBlast data and the pressed Pfam-A.hmm are antiSMASH database files |
| `icsbgc` | requires `cassis`, after `antismash` | `cassis.pl` delimits every PF05141 anchor (T36); PF05141.hmm is cut from antiSMASH's Pfam-A.hmm (otherwise fetched from InterPro) |
| `maspr` | after `bgc_mac_map` | reads the ESM-2 650M files BGC-MAC/MAP puts in the torch hub cache |

**Phase 1: tool environments.** Every third-party tool is installed in its own named conda environment, never in the root environment, which setup creates from its spec with `mamba env create` (or `conda`), running the spec's `<name>.post-deploy.sh` inside it as Snakemake does. An existing environment is reused and its post-deploy script, which is pinned and idempotent, runs again, so an environment created by hand without it is completed. It is rebuilt instead when it cannot be what the spec describes: setup records a sha256 of what the spec and its post-deploy script install (the parsed spec, the script without its comment lines, so editing their notes changes nothing) in every environment it finishes (`<prefix>/share/funsuite/env-spec.sha256`), so an environment created from an earlier version of either is rebuilt, and on Apple silicon one of the four osx-64 environments that was built for osx-arm64 is rebuilt too. An environment without that record (created before setup kept one, or by hand) is reused and adopted. A post-deploy failure removes an environment created in that run.

| Conda env | Spec | Runs | Notes |
|---|---|---|---|
| `funsuite-meme` | `meme.yaml` | MEME 4.12.0 for `cassis` and `icsbgc` | helper env, no funsuite package; linux-64 or osx-64 (**Rosetta 2** on Apple silicon); `icu=58`, the ICU its binaries link |
| `funsuite-maspr` | `maspr.yaml` | the upstream `maspr_server.py` | helper env; `aden_predict` is x86-64 (Rosetta on Apple silicon) |
| `funsuite-starfish-toolkit` | `starfish_toolkit.yaml`; on macOS `starfish_toolkit_macos.yaml` + post-deploy | `starfish`, `metaeuk`, `hmmsearch`, `bedtools` | helper env; the linux-64 package, or on macOS its recipe replayed on the same commit with its pinned requirements (osx-64, **Rosetta 2** on Apple silicon) |
| `funsuite-chamois` | `chamois.yaml` | `chamois predict --cds` and the anndata read of its HDF5 output (this env's interpreter) for `funsuite classify` (Step 3) and `funsuite chamois`, reached through `FUNSUITE_CHAMOIS_ENV` (T51) | helper env, no funsuite package (FunSuite never imports CHAMOIS, GPL-3.0-or-later); bioconda noarch `chamois=0.2.2`, its model and Pfam HMMs inside the package |
| `funsuite-antismash` | `antismash.yaml` | antiSMASH 8.0.4 (`antismash`, `download-antismash-databases`) for `funsuite antismash`, `funsuite mine` and the web runner, reached through `FUNSUITE_ANTISMASH_ENV` | databases outside the env (`third_party/antismash/databases`); python 3.11, the newest with a native `nrpys` build; osx-64 (**Rosetta 2**) on Apple silicon |
| `funsuite-mibig-blast` | `mibig_blast.yaml` | DIAMOND ≥ 2.1.21 for the MIBiG KnownClusterBlast search, reached through `FUNSUITE_MIBIG_BLAST_ENV` | |
| `funsuite-bigscape` | `bigscape.yaml` | BiG-SCAPE 2.0.3 (upstream's own `big_scape.__main__`, started by a `python -c` launcher that first seeds numpy's global generator, with this env's interpreter), reached through `FUNSUITE_BIGSCAPE_ENV` | `sqlalchemy=2.0.2`, the pin in BiG-SCAPE 2.0.3's own `environment.yml` (bioconda allows `>=2.0.2`, but under SQLAlchemy 2.1 every run fails in `init_run` with `ObjectNotExecutableError`), hence Python 3.11; `numpy=2.4.6`, `scikit-learn=1.9.1`, `scipy=1.17.1` and `pyhmmer=0.12.3` (T135: the versions every measurement ran with; the seeded families depend on scikit-learn's Affinity Propagation and numpy's generator); an env built before either set of pins is rebuilt by `funsuite setup --tools bigscape` (run it once after updating to T135: the edited `bigscape.yaml` also changes the env Snakemake builds for `bigscape_clustering`) |
| `funsuite-fbgm` | `fbgm.yaml` | `f-bgm.py` with this env's interpreter (torch, fair-esm, pyhmmer, pygustus, AUGUSTUS, bokeh, plotly), reached through `FUNSUITE_FBGM_ENV` | |
| `funsuite-cassis` | `cassis.yaml` + post-deploy | the perl of `cassis.pl` for `funsuite cassis`, `funsuite mine`, the web runner and the icsbgc boundary calling, reached through `FUNSUITE_CASSIS_ENV` | perl ≥ 5.30 + the `cassis.pl` modules (four from CPAN, version-pinned) |
| `funsuite-icsbgc` | `icsbgc.yaml` + post-deploy | `funsuite icsbgc` | the same perl stack plus pyhmmer |
| `funsuite-smips` | `smips.yaml` + post-deploy | the perl of `smips.pl` and Nextflow (with this env's Java as `JAVA_HOME`) for `funsuite smips`, `funsuite mine` and the web runner, reached through `FUNSUITE_SMIPS_ENV` | perl < 5.24, Nextflow 26.04.3, openjdk 17; osx-64 (**Rosetta 2**) on Apple silicon |
| `funsuite-corefinder` | `corefinder.yaml` | the CoreFinder driver (`python -m funsuite_bgc_np.corefinder_driver` with this env's interpreter) for `funsuite corefinder`, the consolidation of `funsuite mine` / `mine-consolidate` and the web runner, reached through `FUNSUITE_COREFINDER_ENV`; also the environment of the `corefinder_annotation` rule | transformers 4.41.2 (the BGC-Finder freeze) |
| `funsuite-funbgcex` | `funbgcex.yaml` + post-deploy | the FunBGCeX launcher with this env's interpreter, its `bin/` (DIAMOND, HMMER) first on `PATH`, for `funsuite funbgcex`, `funsuite mine` and the web runner, reached through `FUNSUITE_FUNBGCEX_ENV` | `funbgcex==1.0.1` pinned and hash-checked, TensorFlow 2.21.0 |
| `funsuite-bgc-mac-map` | `bgc_mac_map.yaml` | the BGC-MAC / BGC-MAP batch driver (`python -m funsuite_bgc_np.bgc_mac_map_driver` with this env's interpreter, one process per sample) for Steps 2 and 3 (`funsuite structure`, `funsuite classify`, the web runner), `funsuite bgc-mac` / `bgc-map` and their `--upstream-cli` mode, reached through `FUNSUITE_BGC_MAC_MAP_ENV` (T85); also the environment of the `step3_chemical_classification` rule | pytorch 2.13, fair-esm 2.0.0, rdkit 2026.3.6 (PyPI) and the other packages the upstream code imports, pinned to the stack that reproduces the `tests/fixtures/bgc_mac/` CSVs |
| `funsuite-raichu` | `raichu.yaml` + post-deploy | `funsuite structure` (Step 2), run inside it; the web runner launches it with this env's interpreter, reached through `FUNSUITE_RAICHU_ENV` (T87) | `raichu==1.0.2` pinned and hash-checked (`--no-deps`); no torch (BGC-MAP runs in `funsuite-bgc-mac-map`) |
| `funsuite-admet-ai` | `admet_ai.yaml` | `admet_predict` for `funsuite bioactivity` / `admet-ai` (Step 4) and the web runner, reached through `FUNSUITE_ADMET_AI_ENV`; also the environment of the `step4_bioactivity_and_properties` rule | `admet-ai==2.0.1`, weights inside the wheel |

The variables that locate the environments reached from elsewhere, `FUNSUITE_ANTISMASH_ENV`, `FUNSUITE_MIBIG_BLAST_ENV`, `FUNSUITE_BIGSCAPE_ENV`, `FUNSUITE_FBGM_ENV`, `FUNSUITE_CASSIS_ENV`, `FUNSUITE_SMIPS_ENV`, `FUNSUITE_FUNBGCEX_ENV`, `FUNSUITE_COREFINDER_ENV`, `FUNSUITE_ADMET_AI_ENV`, `FUNSUITE_BGC_MAC_MAP_ENV`, `FUNSUITE_RAICHU_ENV` (each the env's prefix), `FUNSUITE_MEME_DIR` (the `bin/` of `funsuite-meme`), `FUNSUITE_MASPR_ENV`, `FUNSUITE_STARFISH_ENV` and `FUNSUITE_CHAMOIS_ENV`, are stored with `conda env config vars set` in the environment setup runs in and in every tool environment above that carries the funsuite package, so each `conda activate` sets them and nothing has to be exported (run `conda deactivate && conda activate <root env>` after setup: conda sets stored variables on activation only, and `conda activate` of the environment that is already active changes nothing). The wrappers look a tool up only in the environment its variable names; without the variable they look in the environment they run in, which is how the Snakemake rule environments work. A variable that is already set and names another installation (for example `FUNSUITE_MEME_DIR` pointing at a MEME 4.12.0 built from source) is used instead of creating that environment; one that names the environment setup manages (stored by an earlier run) does not skip it, so a rerun still checks and, if needed, rebuilds it. An environment that cannot be created is reported with the solver's reason, and the tools that need it stay not ready. The terminal shows each variable once and the list of environments it was stored in; `logs/run-<timestamp>/initialization.log` keeps one line per environment.

**Phase 2: tool assets**, in the order above:
- Downloads the antiSMASH databases with `funsuite-antismash`'s `download-antismash-databases --database-dir third_party/antismash/databases` (or `FUNSUITE_ANTISMASH_DIR`, which may name an existing antiSMASH database root to reuse it). They live outside every environment: every antiSMASH run passes that root as `--databases`, so `funsuite-antismash` and Snakemake's copy of `antismash.yaml` share one download, and the tools that read it (`mibig_blast`, `bigscape`, `icsbgc`) find it from their own environments. `mibig_blast` downloads nothing more: it reads the KnownClusterBlast `proteins.dmnd` / `clusters.txt` of that download. A rerun does not download them again when they are complete (T137). `download-antismash-databases` fetches `antismash.js` first, a request that fails without a network, and then checksums (sha256) every database file, about 15 s on a complete 9 GB tree, so before it setup asks antiSMASH itself: `antismash --check-prereqs --databases <dir>` (every module's binaries and database files; exit status 0 and "All prerequisites satisfied") and upstream's own lookup of `antismash.js`, which `--check-prereqs` does not do. When both pass it prints `antiSMASH databases complete in <dir> (...); nothing to download` and skips the downloader: a second `funsuite setup` neither contacts the network for antiSMASH nor checksums the files, and run offline it no longer stops at antiSMASH and blocks `mibig_blast` and `bigscape`, which require it. An absent or empty directory, an incomplete one (an interrupted download, a deleted database) or a check that cannot answer (it fails, crashes or cannot be started) runs the downloader exactly as before, with the reason printed before it. **`funsuite setup --tools antismash` always runs the downloader**: naming the tool asks for the checksum pass, which `--check-prereqs` does not do (nor does antiSMASH notice a CompaRiPPson database that is missing altogether, at run time either). `antismash --check-prereqs` is not read-only, like a run it rebuilds a missing or outdated index (DIAMOND, BLAST, pressed HMM), so it runs only here: never in `funsuite setup --check-only`, which keeps checking that the required directories exist, and never in a pre-flight.
- Verifies BiG-SCAPE 2 (in `funsuite-bigscape`) and its `Pfam-A.hmm` (the antiSMASH databases', or the file `FUNSUITE_PFAM_PATH` / `PFAM_PATH` names, which is then the only one considered) and presses that file when its `.h3f/.h3i/.h3m/.h3p` are missing, because BiG-SCAPE 2.0.3 would otherwise press it (about 1.5 GB) at the start of a run.
- Clones f-BGM at the pinned commit `1d5430b` into `third_party/fbgm/source/`, applies its two compatibility edits (IUPAC codes in `precheck.py`, pyhmmer ≥ 0.10.15 API in `generate_pfam_annotation.py`), downloads the Figshare `model.zip` / `external_file.zip`, refuses either archive whose md5 differs from the published one, and links `model/` and `external_file/` next to `f-bgm.py`.
- Downloads nothing for FunBGCeX: its DIAMOND databases, HMMs and signal-peptide model ship in the pinned `funbgcex==1.0.1` wheel that phase 1 installs into `funsuite-funbgcex` (T74). Older setups cloned the upstream repository into `third_party/funbgcex/`; nothing reads that clone, so it can be deleted (`rm -rf third_party/funbgcex`).
- Clones CoreFinder (BGC-Finder), downloads its classifier checkpoint (`KangHuggingface/BGC-Finder`, pinned commit) and prefetches the ESM-2 embedder it hard-codes (`facebook/esm2_t33_650M_UR50D`, pinned commit) into `third_party/corefinder/` (`source/`, `model/`, `huggingface/`); runs are offline.
- Clones the upstream CASSIS repository (`cassis.pl`) into `third_party/cassis/` (or `FUNSUITE_CASSIS_CLONE_DIR`) at commit `aacb854` (the `cassis` step) and SMIPS (`smips.pl`) into `third_party/smips/` (or `FUNSUITE_SMIPS_CLONE_DIR`) at commit `cfbd7fc` (the `smips` step): the commits the consolidation parsers were written against. A clone at another commit is moved to the pin, and a failed clone stops that tool with git's message. The Perl modules and the MEME Suite come from the phase-1 environments.
- Configures the ICS BGC assets in `~/.funsuite/icsbgc/` (or `FUNSUITE_ICSBGC_DIR`): `PF05141.hmm` (extracted from the antiSMASH Pfam, else fetched from InterPro) and upstream's curated list of biosynthetic Pfam accessions, `pfam_biosynthetic.txt` of gnick18/Fungal_ICSBGCs at commit `dd5d13e` ([raw file](https://raw.githubusercontent.com/gnick18/Fungal_ICSBGCs/dd5d13e9b2d31533a92461d53ea9c19af73fdf27/BiosyntheticDomains_List/pfam_biosynthetic.txt), sha256 `68dc4bcb24c5eef9f3ffda798d68685db808d7da9fe44491e22ffb3b5d5db702`). A list already there with that checksum is kept, another one is replaced, and a download with any other checksum is deleted and fails the step. That repository declares no licence, so FunSuite downloads the list for you instead of shipping it (T65).
- Installs InterProScan 6.0.2.2, which `smips.pl` consumes, into `third_party/interproscan-6.0.2.2/` (or `FUNSUITE_INTERPROSCAN_DIR`; T80). InterProScan 6 is a Nextflow pipeline that downloads missing data and pulls member-tool images itself on first use, and has no offline or download-only option, so setup prepares everything a SMIPS run would otherwise fetch: `pipeline/`, a clone of `ebi-pf-team/interproscan6` at tag 6.0.2.2 (refused unless at commit `d431542d`); `data/`, the InterPro **110.0** data of the five SMIPS member databases, after checking that `6.0/versions.json` lists 110.0 — six EBI archives (`interpro`, `prosite`, `superfamily`, `pfam`, `smart`, `ncbifam`; about **1.9 GB** compressed), each md5-pinned in `src/funsuite_bgc_np/cassis.py` and checked against its published `.md5`, unpacked with `tar -C data -zxf` as the pipeline's own `DOWNLOAD` process does; the four member-tool images (`interpro/pftools:3.2.12`, `interpro/hmmer:3.3`, `interpro/smart:1.0`, `interpro/groovy:4.0.27-1`, linux/amd64), pulled with the first usable container engine among Docker, Podman, Apptainer and SingularityCE (Apptainer/Singularity images go to `containers/`, where Nextflow finds them); and `funsuite_install.json`, the record of what was installed and with which engine. The data take **8.2 GB on disk** once unpacked (measured 2026-09-24). A complete install is left untouched. Without a usable container engine nothing is downloaded and `smips` stays not ready; the route that remains is `smips.interproscan_tsv` / `--interproscan-tsv`. The message names every engine with its own reason (`'docker' not found on PATH` is told from `'docker info' failed: <the daemon's error>`), says whether the InterProScan pipeline and data already on disk are intact, and ends with the remedy of the platform (T144; see "A container engine that is not running" under SMIPS). Other member databases are never installed, and the pre-flight refuses them rather than let InterProScan download their data at run time.
- Clones starfish into `third_party/starfish/` (or `FUNSUITE_STARFISH_CLONE_DIR`) and copies its `db/` files into `~/.funsuite/starfish/db/` (or `FUNSUITE_STARFISH_DIR`). The chain reads two of them, the YR profile HMMs `YRsuperfams.p1-512.hmm` and the references `YRsuperfamRefs.faa`, and both must have the sha256 of clone `37a0544` (release 1.1.0) in the clone and in the copy: a copy with another checksum is replaced from the clone, and a clone that fails or holds other files fails the step. They are AGPL-3.0, so FunSuite no longer ships them (T65).
- Downloads the Stachelhaus-NN A-domain reference table: MASPR's `adomain_context_training_data.tsv` at commit `bf975f7` ([raw file](https://raw.githubusercontent.com/abhinadduri/MASPR/bf975f77b379245e0a98dbe17079389da80dbe99/adomain_context_training_data.tsv), 2293 records of 21 fields, sha256 `412e2879d9d92ecf40d08372176acc07b96927349e0cc129f63a7aeb3ed93b31`) into `third_party/stachelhaus_nn/` (or `FUNSUITE_STACHELHAUS_NN_DIR`). A table already there with that checksum is kept; a download with any other is deleted and fails the step. The MASPR repository declares no licence, so FunSuite downloads the table for you instead of shipping it (T72). It needs nothing of the `maspr` step.
- Clones the BGC-MAC & BGC-MAP repository (`third_party/bgc_annotation/`), downloads the two 9-model ensemble checkpoints (`MAC_default.ckpt`, `MAP_default.ckpt`, Zenodo [10.5281/zenodo.20688675](https://doi.org/10.5281/zenodo.20688675)) and the ESM-2 650M weights **plus their contact-regression head** (`esm2_t33_650M_UR50D.pt`, `esm2_t33_650M_UR50D-contact-regression.pt`, Zenodo [10.5281/zenodo.7566741](https://doi.org/10.5281/zenodo.7566741)), links the two ESM files into the clone's `data/` directory where upstream reads them, and **md5-verifies all four files against the Zenodo records**; a mismatching download is deleted and the setup fails. MASPR then reuses the two ESM-2 files, clones its repository at the pinned commit and checks its model and `aden_predict` binaries.
- Probes the two ClassyFire hosts once (informational). RAIChU, NPClassifier, CHAMOIS, ADMET-AI and Deep-PK have nothing to download (CHAMOIS' model and HMMs are inside its conda package).

**Where the assets go.** One helper, `tool_asset_root` in `src/funsuite_bgc_np/tool_assets.py` (T89), resolves each tool's asset root for setup, `funsuite bootstrap-<tool>`, the pre-flight, the CLI, the Snakemake `onstart` gate, the rule scripts and the web runner. When `FUNSUITE_<TOOL>_DIR` is set, the directory it names is the root: setup installs there and every run reads there. A named directory that is missing or incomplete fails the pre-flight with a message that names the variable. The default is never used in its place. Unset, each tool keeps its earlier default.

Two bases are in use and both stay (board decision 23, T131), with one rule that tells them apart:

- `third_party/` of the checkout the package is installed from (every environment installs it editable), whatever the working directory: what is tied to the checkout. These are the pinned upstream code clones and the data, models and databases `funsuite setup` downloads for them.
- `~/.funsuite/`: what belongs to the user and is not tied to a checkout, that is per-user assets and caches. No clone is made there, except the BGC-MAC / BGC-MAP fallback below.

A third place is not a FunSuite base: the ESM-2 weights are read from torch's own cache (`$TORCH_HOME`, else `$XDG_CACHE_HOME/torch`, else `~/.cache/torch`), which setup fills with the same lookup.

No module spells either base itself: every default is built in `tool_assets.py`, and `tests/test_tools.py` fails when a module does (and when a variable below has no row here and in `CLAUDE.md`). The asset roots, each overridable by its variable:

| Tool | Base | Variable | Default root | Holds |
| --- | --- | --- | --- | --- |
| antiSMASH | `third_party/` | `FUNSUITE_ANTISMASH_DIR` | `third_party/antismash/databases` | antiSMASH databases (also read by `mibig_blast`, `bigscape`, `icsbgc`) |
| BGC-MAC / BGC-MAP | `third_party/`, else `~/.funsuite/` | `FUNSUITE_BGC_MAC_MAP_DIR` | `third_party/bgc_annotation` when that directory exists, else `~/.funsuite/bgc_annotation` | BGC-MAC / BGC-MAP clone and checkpoints (T89) |
| CASSIS | `third_party/` | `FUNSUITE_CASSIS_CLONE_DIR` (T131) | `third_party/cassis` | the upstream `cassis.pl` clone at the pinned commit (`cassis`, `icsbgc`) |
| CoreFinder | `third_party/` | `FUNSUITE_COREFINDER_DIR` | `third_party/corefinder` | CoreFinder source, classifier and ESM-2 snapshot |
| f-BGM | `third_party/` | `FUNSUITE_FBGM_DIR` | `third_party/fbgm` | f-BGM clone with its Figshare files |
| ICS BGC | `~/.funsuite/` | `FUNSUITE_ICSBGC_DIR` | `~/.funsuite/icsbgc` | `PF05141.hmm` and `pfam_biosynthetic.txt` |
| InterProScan | `third_party/` | `FUNSUITE_INTERPROSCAN_DIR` | `third_party/interproscan-6.0.2.2` | InterProScan 6 install for SMIPS |
| MASPR | `third_party/` | `FUNSUITE_MASPR_DIR` | `third_party/maspr` | MASPR clone, model and `aden_predict` |
| SMIPS | `third_party/` | `FUNSUITE_SMIPS_CLONE_DIR` (T131) | `third_party/smips` | the upstream `smips.pl` clone at the pinned commit |
| Stachelhaus-NN | `third_party/` | `FUNSUITE_STACHELHAUS_NN_DIR` | `third_party/stachelhaus_nn` | Stachelhaus-NN reference table |
| starfish (profiles) | `~/.funsuite/` | `FUNSUITE_STARFISH_DIR` | `~/.funsuite/starfish` | starfish profile HMMs, copied from the clone below; its `db/` is read, else the directory itself |
| starfish (clone) | `third_party/` | `FUNSUITE_STARFISH_CLONE_DIR` (T131) | `third_party/starfish` | the upstream clone `funsuite setup` copies the profiles from; only setup reads it |

The CASSIS, SMIPS and starfish clones had no variable before T131 (`third_party/` moved with the checkout only). `FUNSUITE_CASSIS_DIR` is **removed**: it named an empty "managed" directory (`~/.funsuite/cassis`) that `funsuite bootstrap-cassis` created and nothing read, never the clones. A shell or conda environment that still sets it is refused by the `cassis`, `smips` and `icsbgc` pre-flights and by `funsuite setup`, with a message naming `FUNSUITE_CASSIS_CLONE_DIR` / `FUNSUITE_SMIPS_CLONE_DIR`; unset it. `funsuite bootstrap-cassis --assets-dir` went with it, and setup no longer creates `~/.funsuite/cassis`. An existing `~/.funsuite/cassis` is left alone and can be deleted by hand, as can `~/.funsuite/toucan` (the models of the Pfam-window classifier removed from Step 1): nothing reads either.

The other locations are not asset roots with a `FUNSUITE_<TOOL>_DIR` of their own: an older option or variable of another meaning already names each one, and only its default comes from `tool_assets` (so they sit under `~/.funsuite/`, from `home_assets_dir()`, exactly where they always were):

| What | Base | Named by | Default |
| --- | --- | --- | --- |
| Pfam-A.hmm for BiG-SCAPE | `~/.funsuite/` | `--pfam-path`, `FUNSUITE_PFAM_PATH`, `PFAM_PATH` (below) | `~/.funsuite/pfam/Pfam-A.hmm`, then the antiSMASH databases' |
| BiG-SCAPE reference directory | `~/.funsuite/` | `FUNSUITE_BIGSCAPE_REFERENCE_DIR` (below) | `~/.funsuite/bigscape/mibig`, then `<env>/share/bigscape/mibig` |
| KnownClusterBlast directory | `~/.funsuite/` | `--mibig-dir`, `FUNSUITE_MIBIG_DIR`, `MIBIG_DB_DIR` (T73) | `~/.funsuite/mibig`, then the antiSMASH databases |
| NPClassifier, ClassyFire and Deep-PK answer caches | `~/.funsuite/` | `--cache-dir` / `cache_dir` | `~/.funsuite/<service>/cache` |
| ESM-2 weights (MASPR, BGC-MAC / BGC-MAP) | torch's cache | `TORCH_HOME`, `XDG_CACHE_HOME` | `~/.cache/torch` |

Variables that locate other things: `FUNSUITE_<TOOL>_ENV` and `FUNSUITE_MEME_DIR` (environments), and `AUGUSTUS_CONFIG_PATH`.

The two BiG-SCAPE inputs follow the same rule as the asset roots (T99): a path named explicitly is used alone and never replaced by a default, and a wrong one fails the `bigscape` pre-flight (and `funsuite setup`, `bootstrap-bigscape`, every run) with a message that names what set it and the default it would otherwise have used. Only when nothing is named are the defaults searched, in their earlier order.

| Input | Named by (first set wins) | Defaults when nothing is named |
| --- | --- | --- |
| Pfam-A.hmm (BiG-SCAPE `-p`) | `funsuite bigscape --pfam-path` (exported as `FUNSUITE_PFAM_PATH` for the pre-flight), `FUNSUITE_PFAM_PATH`, `PFAM_PATH` | `~/.funsuite/pfam/Pfam-A.hmm`, then `<antiSMASH databases>/pfam/<version>/Pfam-A.hmm`, newest version first; none found fails the pre-flight |
| reference GenBank directory (BiG-SCAPE `--reference-dir`: user-defined, non-MIBiG, antiSMASH-processed BGCs; optional) | `run_bigscape(reference_dir=...)`, `FUNSUITE_BIGSCAPE_REFERENCE_DIR` (the retired `FUNSUITE_BIGSCAPE_MIBIG` is refused, naming the new one); a named directory must hold `*.gbk` files | `~/.funsuite/bigscape/mibig`, then `<FUNSUITE_BIGSCAPE_ENV or the running env>/share/bigscape/mibig`, the first holding `*.gbk` (both directory names keep `mibig` from before T130, so a directory an installation already filled is still found); none found means BiG-SCAPE runs without references |

**Phase 3: Snakemake rule environments.** `snakemake --use-conda` creates each rule's environment, and runs its post-deploy script, before the `onstart` pre-flight, so setup builds them now: for every `workflow/envs/*.yaml` a Snakemake rule uses, it runs `snakemake --use-conda --conda-create-envs-only` on a one-rule Snakefile whose `conda:` directive is that file, with the repository root as working directory. Snakemake names a rule environment after the conda prefix directory and the contents of the env file and its post-deploy script, not after the Snakefile, so the environment built there (`<repo>/.snakemake/conda/<hash>`) is the one the real rule uses. Run Snakemake from the repository root with the default `--conda-prefix` to find them. On Apple silicon the rule environments of `antismash.yaml` and `smips.yaml` are built for osx-64 like their named twins (`CONDA_SUBDIR=osx-64`, which conda and mamba read when Snakemake runs them); a later run reuses them as built.

**Phase 4: verification.** Every tool is checked with `check_tool_health` where it runs: inside its phase-1 environment when it runs there (the environment is activated, so its perl, Nextflow, `JAVA_HOME` and stored variables apply), in the root environment otherwise, which reaches antiSMASH, DIAMOND, BiG-SCAPE, f-BGM, the two perl stacks, FunBGCeX, CoreFinder, ADMET-AI and CHAMOIS in their environments through their variables (binaries in the env's `bin/`, packages probed in its interpreter), exactly as the CLI and the web runner do. Only RAIChU and icsbgc are checked inside their environment (the web runner, before each job's Step 2, and the Snakemake `onstart` gate check the three Step 2 tools, `stachelhaus_nn`, `raichu` and `bgc_mac_map`, with the interpreter of `FUNSUITE_RAICHU_ENV`; T87, T93). `funsuite setup --check-only` runs this phase alone.

#### Readiness gates (what "ready" means)

`funsuite setup --check-only`, every `funsuite <tool>` / `funsuite structure|classify|bioactivity` command, the web runner (before each of the four steps) and the Snakemake `onstart` pre-flight all share one gate, `check_tool_health`. A tool is ready **only when its real binaries, Python packages and model weights are present**; nothing is downloaded at run time, and a missing item aborts with a message pointing back to `funsuite setup`:

| Tool / step name | Ready only when |
|---|---|
| `starfish` | `starfish`, `metaeuk`, `hmmsearch` and `bedtools` in `FUNSUITE_STARFISH_ENV` (else on `PATH`): the `egluckthaler::starfish` 1.1.0 package on linux-64, its recipe replayed by `starfish_toolkit_macos.yaml` on macOS + `YRsuperfams.p1-512.hmm` and `YRsuperfamRefs.faa` + `biopython` |
| `cassis` | `perl` loading every module `cassis.pl` / `cassis_meme.pl` import (`workflow/envs/cassis.yaml` + `cassis.post-deploy.sh`) + the clone with both scripts (`third_party/cassis/`, or `FUNSUITE_CASSIS_CLONE_DIR`, which is then the only place looked at) + `meme` and `fimo` (MEME Suite 4.12.0, `workflow/envs/meme.yaml`; found on `PATH` or in `FUNSUITE_MEME_DIR` / `--meme-bin-dir`) + `biopython` |
| `smips` | `perl` < 5.24 loading every module `smips.pl` imports and compiling it (`perl -c`; `workflow/envs/smips.yaml` + `smips.post-deploy.sh`) + the clone `third_party/smips/smips.pl` (or in `FUNSUITE_SMIPS_CLONE_DIR`, which is then the only place looked at) + `biopython` + InterProScan 6 (T80): the install (`--interproscan` / `smips.interproscan`, then `FUNSUITE_INTERPROSCAN_DIR`, then `third_party/interproscan-6.0.2.2/`) at pipeline release **6.0.2.2** (`manifest.version` of its `nextflow.config`); every data directory the pipeline's `FIND_DATABASES` would otherwise download for the requested member databases (`data/interpro/110.0/databases.json`, then `<db>/<version>/` for PROSITE-patterns, SUPERFAMILY, Pfam, SMART, NCBIFAM); every member-tool image present in the engine recorded at setup (so Nextflow pulls nothing; an engine that is not on the `PATH` or whose daemon does not answer is reported with its own error and the remedy, T144); and `nextflow` >= 25.10.4, probed with `nextflow -version`, whose launcher also checks for Java 17–26 (Nextflow 26.04.3 + openjdk 17 in `workflow/envs/smips.yaml`). A member database outside the installed set is refused. `funsuite smips --interproscan-tsv <file>` (or `smips.interproscan_tsv`) needs no InterProScan, Nextflow or container engine: its pre-flight verifies perl, the clone and the TSV instead |
| `icsbgc` | setup assets (`PF05141.hmm`, `pfam_biosynthetic.txt` in `~/.funsuite/icsbgc`) + packages (`pyhmmer`, `biopython`, `pandas`, `numpy`) + the CASSIS stack of the `cassis` row (`workflow/envs/icsbgc.yaml` + `icsbgc.post-deploy.sh` ship the same Perl modules; `meme`/`fimo` from `workflow/envs/meme.yaml` via `FUNSUITE_MEME_DIR` / `--meme-bin-dir`), because `cassis.pl` delimits every anchor (T36); `hmmpress` is reported, not required. `funsuite icsbgc --skip-cassis` needs only the assets and packages and leaves `boundary_method = not_computed` |
| `antismash` | `antismash` and `download-antismash-databases` in the env named by `FUNSUITE_ANTISMASH_ENV` (`funsuite-antismash`; only there once it is set, else in the running env) + `nrpys` importable by that env's interpreter + the `pfam`, `knownclusterblast`, `clusterblast`, `tigrfam` and `nrps_pks` databases in `third_party/antismash/databases` (or `FUNSUITE_ANTISMASH_DIR`) |
| `fbgm` | the f-BGM packages (`torch`, `biopython`, `pandas`, `numpy`, `pygustus`, `pyhmmer`, `fair-esm`, `bokeh`, `plotly`) importable by the interpreter of `FUNSUITE_FBGM_ENV` (`funsuite-fbgm`, else the running env) + the clone at `1d5430b` with its edits, the Figshare files and the AUGUSTUS config of that env |
| `mibig_blast` | `diamond` binary (in `FUNSUITE_MIBIG_BLAST_ENV`, `funsuite-mibig-blast`, else the running env) + `proteins.dmnd` / `clusters.txt` (`blastp` is reported, not sufficient) |
| `funbgcex` | `diamond`, `hmmscan`, `hmmfetch`, `hmmpress` in the `bin/` of the env `FUNSUITE_FUNBGCEX_ENV` names (`funsuite-funbgcex`, `workflow/envs/funbgcex.yaml`; strictly, else on `PATH`) + probed in that env's interpreter: `funbgcex` exactly 1.0.1 with every requirement it declares met, `biopython`, `pandas`, `natsort`, `tensorflow`, the funsuite package (its launcher) and the wheel's `funbgcex/data` files (T86) |
| `corefinder` | probed in the interpreter of the env `FUNSUITE_COREFINDER_ENV` names (`funsuite-corefinder`, `workflow/envs/corefinder.yaml`; else the running one): `torch`, `transformers` < 5, `huggingface_hub`, `tqdm`, `biopython`, `pandas`, `setuptools<81` and the funsuite package (its driver) (T86) + the clone `third_party/corefinder/source/main.py`, the classifier checkpoint and the ESM-2 snapshot |
| `bigscape` | `big-scape` 2.x importable by the interpreter of `FUNSUITE_BIGSCAPE_ENV` (`funsuite-bigscape`, else the running env) + a `Pfam-A.hmm` (the antiSMASH databases', or only the file `FUNSUITE_PFAM_PATH` / `PFAM_PATH` / `--pfam-path` names, T99) **pressed** (`.h3f/.h3i/.h3m/.h3p` next to it: BiG-SCAPE would press an unpressed one at run time) + when `FUNSUITE_BIGSCAPE_REFERENCE_DIR` is set, `*.gbk` files in the directory it names (the reference set itself is optional; a set `FUNSUITE_BIGSCAPE_MIBIG`, the name it had until T130, fails the check naming the new variable); its interpreter must also hold SQLAlchemy `>=2.0.2,<2.1` (T118: 2.1 removed the compiled-statement execution BiG-SCAPE's `DB.init_run` uses, so a `funsuite-bigscape` built before the `sqlalchemy=2.0.2` pin is refused, naming `funsuite setup --tools bigscape`) |
| `stachelhaus_nn` | the Stachelhaus-NN A-domain reference table `funsuite setup` downloads, `third_party/stachelhaus_nn/adomain_context_training_data.tsv` (or `FUNSUITE_STACHELHAUS_NN_DIR`), with the pinned sha256 (MASPR's table at `bf975f7`, 2293 rows) and 21 fields per row; no packages or weights |
| `maspr` | upstream clone `third_party/maspr/` at the pinned commit + `maspr_model.pt` (6,176,124 bytes, sha256-checked) + the platform `aden_predict` binary (executable) + `esm2_t33_650M_UR50D.pt` and its `-contact-regression.pt` in the torch hub cache (`$TORCH_HOME/hub/checkpoints`) + the `funsuite-maspr` helper env named by `FUNSUITE_MASPR_ENV` / `--maspr-env` / `step2.maspr_env` (its `torch`, `fair-esm`, `fastapi`, `uvicorn`, `rdkit`, `scikit-learn`, `pandas`, `numpy` are probed in that interpreter) |
| `raichu` | `raichu`, `pikachu-chem`, `timeout-decorator` packages (present only in `funsuite-raichu`, `workflow/envs/raichu.yaml`) |
| `bgc_mac_map` | upstream clone (`third_party/bgc_annotation/`) + `MAC_default.ckpt`, `MAP_default.ckpt`, `esm2_t33_650M_UR50D.pt` and its `-contact-regression.pt`, each at its published byte size (md5-verified again by the driver before loading) + the packages of the `ml` and `bgcmac` extras and the funsuite package, probed in the interpreter of `FUNSUITE_BGC_MAC_MAP_ENV` (`funsuite-bgc-mac-map`, `workflow/envs/bgc_mac_map.yaml`; strictly, else the running env) (T85) |
| `structure` (Step 2) | `stachelhaus_nn` + `raichu` + `bgc_mac_map` (ensemble engine); `step2.engine: maspr` gates `maspr` alone. The web runner and the Snakemake `onstart` gate check them with the interpreter of `FUNSUITE_RAICHU_ENV` (`funsuite-raichu`), where Step 2 runs, and without it in the running environment (T87, T93) |
| `npclassifier` | the configured endpoint is an `http(s)` URL with a host and the cache directory (default `~/.funsuite/npclassifier/cache`) is writable. Nothing is installed locally and the network is never touched before the run: a service failure at run time leaves the `npclassifier_*` fields `null` with the reason in the report (`--skip-npclassifier` makes no request) |
| `classyfire` | `rdkit` is importable (InChIKeys; conda-forge `rdkit` in `environment.yml`), the configured mirror / origin are `http(s)` URLs with a host and the cache directory (default `~/.funsuite/classyfire/cache`) is writable. Nothing is installed locally and the network is never touched before the run (`funsuite setup` probes both hosts once, at installation time): a structure ClassyFire does not hold or a service failure at run time leaves the `classyfire_*` fields `null` with the reason in the report (`--skip-classyfire` makes no request) |
| `chamois` (Step 3) | `chamois` in the `bin/` of the env `FUNSUITE_CHAMOIS_ENV` names (`funsuite-chamois`, `workflow/envs/chamois.yaml`; strictly, else on `PATH`) + probed in that env's interpreter: `chamois-tool`, `anndata`, `h5py`, `pyhmmer`, `gb-io`, and the model (`predictor/predictor.json`) and Pfam HMMs (`domains/Pfam*.hmm*`) inside the `chamois` package (T51). CHAMOIS is opt-in (T101): a run without `--chamois` / `step3.chamois.enabled: true` / the launcher's box does not gate on it (the removed `--skip-chamois` exits 2 and names `--chamois`), but `funsuite setup` still installs and checks it |
| `classify` (Step 3) | `bgc_mac_map` + `npclassifier` + `classyfire`; `chamois` joins it only when the run asks for CHAMOIS (`funsuite classify --chamois`, `step3.chamois.enabled: true`, the launcher's box), while `funsuite setup --tools classify` installs and checks it. The Snakemake `onstart` gate expands it to these tools and leaves out a service the config disables (`npclassifier.enabled: false` / `classyfire.enabled: false`, the flags the rule turns into `--skip-npclassifier` / `--skip-classyfire`, T118) |
| `bioactivity` (Step 4) | `pikachu-chem` package |
| `deeppk` (Step 4) | `rdkit` is importable (cache keys), `pred_type` is one the service accepts, the endpoint is an `http(s)` URL with a host and the cache directory (default `~/.funsuite/deeppk/cache`) is writable. Nothing is installed locally and the network is never touched before the run; an unreachable service stops Step 4 at run time with an error. The Snakemake `onstart` gate checks it, NPClassifier and ClassyFire with the workflow config's own `deeppk:` / `npclassifier:` / `classyfire:` section (a configured `cache_dir`, `endpoint` or `pred_type`), not the defaults (T119). Deep-PK is opt-in: a run without `--deeppk` / `deeppk.enabled: true` / the launcher's box does not gate on it and sends nothing, but `funsuite setup` still checks it (offline) |
| `admet_ai` (Step 4) | `admet_predict` in the `bin/` of the env `FUNSUITE_ADMET_AI_ENV` names (`funsuite-admet-ai`, `workflow/envs/admet_ai.yaml`; strictly, else on `PATH`) + probed in that env's interpreter: `admet-ai`, `chemprop`, `rdkit`, `torch`, `lightning` and the two Chemprop ensembles and DrugBank data inside the `admet_ai` package (T86); `--skip-admet-ai` drops the gate |
| `consolidate` | `biopython`, `pydantic` packages |

Three further rules apply: an unknown name in a `config/config.yaml` `tools:` list aborts the pre-flight instead of being skipped; a Step 1 tool module that fails to import is recorded as `tool_unavailable`, so `funsuite mine --tools all` (and the web runner) refuse to run a silently shorter tool list; and an option that no Step 1 tool and not the consolidation takes is refused before any tool runs (T104). `funsuite mine` and the web runner hand one set of options to every Step 1 tool through `mining.discover_bgcs`, and each tool picks its own (`BaseTool.run_options`); a key that none of them names, such as a misspelt `pred_score_top_rato`, is a `TypeError` naming it and the closest valid option, instead of being dropped while the tool runs on its default.

With `use_container: true`, the Snakemake gate checks `starfish` in two parts instead: its assets, clones and packages on the host, and its binaries inside the rule's local Apptainer image (T81; see "Container for starfish"). `cassis` and `icsbgc` have no image (T103): they are always checked on the host, in their conda envs.

### Optional dependency groups (extras)

The base package (`pip install -e .`) is deliberately light: BioPython, NumPy, pandas, pyhmmer, pydantic and the other pure-Python dependencies that `funsuite --help`, the CLI dispatcher, consensus consolidation, the web server and the Step 1 wrappers that only shell out to a binary need. The heavy stacks are `[project.optional-dependencies]` extras in `pyproject.toml`:

| Extra | Packages | Needed by |
|---|---|---|
| `ml` | `torch`, `fair-esm`, `hydra-core`, `omegaconf`, `rotary-embedding-torch` | f-BGM, BGC-MAC / BGC-MAP (Steps 2–3); only in `workflow/envs/fbgm.yaml` and `workflow/envs/bgc_mac_map.yaml` (never in the root environment) |
| `bgcmac` | `rdkit`, `scikit-learn`, `tensorboard`, `pytz`, `gradnorm-pytorch` | what the upstream BGC-MAC / BGC-MAP code (`experiment/`, `predict_new.py`) imports on top of `ml`; only in `workflow/envs/bgc_mac_map.yaml` (T85) |
| `corefinder` | `torch`, `transformers>=4.41.2,<5`, `tokenizers`, `huggingface-hub<1`, `safetensors`, `numpy<2`, `pandas` | CoreFinder, only in `workflow/envs/corefinder.yaml` (never in the root environment); the pins follow the upstream BGC-Finder freeze (transformers 4.41.2) |
| `structure` | `pikachu-chem`, `timeout-decorator` | RAIChU drawing (Step 2), PIKAChU properties (Step 4) |
| `web` | `bokeh`, `plotly` | the upstream f-BGM plotting scripts, only in `workflow/envs/fbgm.yaml` (never in the root environment) |
| `all` | `ml` + `structure` + `web` | one environment carrying those three stacks; the root environment (`environment.yml`) installs `structure,dev` instead |
| `dev` | `pytest`, `ruff==0.16.7`, `snakefmt==2.0.3` | the verification commands and CI (lint tools pinned so both apply the same rules) |

```bash
pip install -e ".[ml]"              # one extra
pip install -e ".[ml,structure]"    # several
pip install -e ".[all]"             # everything except the dev tooling
```

`raichu` is not an extra: raichu 1.0.2 pins `biopython==1.76` (and raichu 1.0.4 requires Python < 3.10), which conflicts with the package's own pin, so it lives only in `workflow/envs/raichu.yaml`, where `raichu.post-deploy.sh` installs it pinned and hash-checked with `pip install --no-deps --require-hashes` when the environment is created. `funsuite setup --check-only` reports which packages a tool is missing and which environment spec provides them; `funsuite setup` creates that environment, and nothing is ever downloaded at run time.

### Isolated Tool Environments

Every file in `workflow/envs/` is a self-contained environment spec. Each one that is not a helper env installs the FunSuite package from the repository root through its pip section (`-e ../..`, plus the extra the rule needs, e.g. `-e ../..[corefinder]` for CoreFinder), so `funsuite <tool>` resolves inside the env and the adapters in `workflow/scripts/adapters/` keep shelling out to it. The relative path works for both ways `funsuite setup` builds them: `conda env create -f workflow/envs/<tool>.yaml` runs pip from the env file's directory, and Snakemake copies the file into `<workdir>/.snakemake/conda/` before creating the env. Run Snakemake from the repository root with the default conda prefix; a `--conda-prefix` outside the repository breaks that relative path. Six envs carry a `<name>.post-deploy.sh` script, run inside the env right after it is created: `raichu.yaml` and `funbgcex.yaml` install `raichu==1.0.2` and `funbgcex==1.0.1` pinned and hash-checked (`--require-hashes`) because their biopython pins cannot be resolved together with the package's, `cassis.yaml`, `icsbgc.yaml` and `smips.yaml` install the CPAN-only Perl modules, version-pinned, and `starfish_toolkit_macos.yaml` builds starfish at the pinned commit. Three specs are helper environments without the funsuite package, reached through an environment variable that `funsuite setup` stores: `meme.yaml` (`FUNSUITE_MEME_DIR`), `maspr.yaml` (`FUNSUITE_MASPR_ENV`; the upstream MASPR pins `numpy==1.24.3`, `pandas==1.4.2` and `scikit-learn==1.0.2`, which the package cannot share) and `starfish_toolkit.yaml` (`FUNSUITE_STARFISH_ENV`; `starfish_toolkit_macos.yaml` on macOS).

`funsuite setup` creates two sets from these specs (see "What `funsuite setup` does"): the named environments of the CLI and web paths (phase 1: `funsuite-antismash`, `funsuite-mibig-blast`, `funsuite-bigscape`, `funsuite-fbgm`, `funsuite-cassis`, `funsuite-icsbgc`, `funsuite-smips`, `funsuite-corefinder`, `funsuite-funbgcex`, `funsuite-raichu`, `funsuite-admet-ai`, `funsuite-bgc-mac-map` and the four helpers, `funsuite-meme`, `funsuite-maspr`, `funsuite-starfish-toolkit` and `funsuite-chamois`) and Snakemake's copy of every rule environment under `.snakemake/conda/` (phase 3). RAIChU exists nowhere else (the root `environment.yml` deliberately excludes it), so `funsuite structure` with the RAIChU engine runs inside `funsuite-raichu` (or, in the root environment, with `--skip-raichu` / `--engine maspr`); the web runner, which executes in the root environment, runs Step 2 as `funsuite structure` with that environment's interpreter, reached through `FUNSUITE_RAICHU_ENV`, and checks the Step 2 tools with the same interpreter first (T87). The Snakemake `onstart` gate checks them with that interpreter too, since the root environment it runs in has no RAIChU, while the `step2_structure_prediction` rule runs in Snakemake's copy of `raichu.yaml`: `funsuite setup` builds both from the same spec (phases 1 and 3; T93). `funsuite icsbgc` is verified inside `funsuite-icsbgc` (it is also the `icsbgc_mining` rule's environment) and runs from the root environment too, with the perl of `FUNSUITE_CASSIS_ENV` for `cassis.pl` (below). antiSMASH, DIAMOND, BiG-SCAPE, f-BGM, the two perl stacks of `cassis.pl` and `smips.pl`, FunBGCeX, CoreFinder and ADMET-AI are not installed in the root environment either, but their wrappers only launch a binary or an interpreter, so they run each from its own environment wherever FunSuite runs (CLI, web runner, `bgc_consolidation`, the Snakemake `onstart` gate): `FUNSUITE_ANTISMASH_ENV`, `FUNSUITE_MIBIG_BLAST_ENV`, `FUNSUITE_BIGSCAPE_ENV`, `FUNSUITE_FBGM_ENV`, `FUNSUITE_CASSIS_ENV`, `FUNSUITE_SMIPS_ENV`, `FUNSUITE_FUNBGCEX_ENV`, `FUNSUITE_COREFINDER_ENV` and `FUNSUITE_ADMET_AI_ENV` name the environments, and the tool's `bin/` leads `PATH` for the call. The FunBGCeX launcher and the CoreFinder driver (FunSuite modules that run upstream code) run with their environment's interpreter, and `admet_predict` comes from its environment's `bin/`; their pre-flight probes that interpreter for the packages, pins and bundled data (T86), so `funsuite mine`, `funsuite bioactivity` and a default web launch (antiSMASH + FunBGCeX + icsbgc) pass it from the root environment. The two perl stacks cannot share an environment (`cassis.pl` needs perl ≥ 5.30, `smips.pl` perl < 5.24), so `funsuite mine --tools smips,cassis` and the web launcher run both from the root environment through these variables; the icsbgc boundary calling uses the `cassis.pl` perl of `FUNSUITE_CASSIS_ENV` too. BGC-MAC/BGC-MAP lives only in `funsuite-bgc-mac-map` (T85): Steps 2 and 3 (CLI, web runner, Snakemake), `funsuite bgc-mac` and `funsuite bgc-map` hand every region of a sample to one `python -m funsuite_bgc_np.bgc_mac_map_driver` process run with that environment's interpreter, reached through `FUNSUITE_BGC_MAC_MAP_ENV` (JSON in, JSON out; ESM-2 650M and each ensemble loaded once per sample), and its pre-flight probes that interpreter, so neither the root environment nor `funsuite-raichu` carries torch or the `ml` / `bgcmac` extras. The root environment declares conda-forge `rdkit` itself, for ClassyFire's InChIKeys in Step 3. CHAMOIS lives only in `funsuite-chamois` (T51): Step 3 (`funsuite classify`, the Snakemake rule) and `funsuite chamois` run its `chamois` command from that environment's `bin/` and read its AnnData output with that environment's interpreter, reached through `FUNSUITE_CHAMOIS_ENV`; the environment carries no funsuite package, since FunSuite never imports CHAMOIS.

```bash
conda activate funsuite-raichu && funsuite structure results/<sample>/consolidated/fungi_bgc_consolidated.json
conda run -n funsuite-icsbgc funsuite icsbgc data/genomes/<sample> --cpus 8   # FUNSUITE_MEME_DIR is stored in the env
```

What phase 1 runs for one environment, should an environment ever need to be rebuilt by hand (`funsuite setup` does exactly this and then stores the helper variables):

```bash
mamba env create -f workflow/envs/cassis.yaml                 # name: funsuite-cassis
conda activate funsuite-cassis && sh workflow/envs/cassis.post-deploy.sh
conda env config vars set -n funsuite-cassis FUNSUITE_MEME_DIR="$(conda env list | awk '$1=="funsuite-meme"{print $NF}')/bin"
```

## CLI Usage

```bash
funsuite --help
```

### Step 1: BGC Identification & Annotation (BGC Mining)

Run all Step 1 tools together or select specific tools. By default, **Consensus Consolidation (`mine-consolidate`) runs automatically** when mining completes across tools:

```bash
# Run all Step 1 tools in canonical order with automatic consensus consolidation (CoreFinder off by default)
funsuite mine data/genomes/NC_007194.1 --tools all --output-dir results

# Enable optional CoreFinder post-consolidation analysis
funsuite mine data/genomes/NC_007194.1 --tools all --run-corefinder --output-dir results

# Run selected Step 1 tools
funsuite mine data/genomes/NC_007194.1 --tools antismash,funbgcex --output-dir results

# Skip automatic consensus consolidation
funsuite mine data/genomes/NC_007194.1 --tools all --no-consolidate

# One time limit, in minutes, for each tool run of the command (each Step 1 tool, and the DIAMOND, BiG-SCAPE
# and CoreFinder runs of the consolidation; not one limit for the whole command). Left out, each tool keeps
# its own default (TOOL_TIMEOUTS_MIN in src/funsuite_bgc_np/defaults.py)
funsuite mine data/genomes/NC_007194.1 --tools antismash,funbgcex --output-dir results --timeout-min 720

# Or run tools individually (each writes to results/<sample>/<tool>/ and does not consolidate)
funsuite antismash data/genomes/NC_007194.1 --output-dir results
funsuite corefinder results/NC_007194.1 --output-dir results
funsuite fbgm data/genomes/NC_007194.1 --output-dir results --cpus 8
funsuite funbgcex data/genomes/NC_007194.1 --output-dir results
# SMIPS: InterProScan 6 on the proteome, then the upstream smips.pl (perl 5.22 and Nextflow of funsuite-smips via
# FUNSUITE_SMIPS_ENV + a container engine: the install `funsuite setup` made, or FUNSUITE_INTERPROSCAN_DIR /
# --interproscan; anywhere: --interproscan-tsv <file>)
funsuite smips data/genomes/NC_007199.1 --output-dir results --cpus 8
# CASSIS: upstream cassis.pl once per anchor gene (perl of funsuite-cassis via FUNSUITE_CASSIS_ENV + MEME 4.12.0 via
# FUNSUITE_MEME_DIR; >= 1 anchor: --anchor, --anchors-file, or --anchors-from-smips after `funsuite smips`)
funsuite cassis data/genomes/NC_007199.1 --output-dir results --anchor AFUA_6G09660 --cpus 2
funsuite cassis data/genomes/NC_007199.1 --output-dir results --anchors-from-smips --cpus 8
# Both in one run: smips runs first and cassis takes the anchors it lists
funsuite mine data/genomes/NC_007199.1 --tools smips,cassis --cassis-anchors-from-smips --cpus 8
# icsbgc: PF05141 anchor scan, then the upstream cassis.pl around every anchor (funsuite-icsbgc env + MEME 4.12.0
# via FUNSUITE_MEME_DIR or --meme-bin-dir); --skip-cassis runs the anchor scan alone (boundary_method = not_computed)
funsuite icsbgc data/genomes/NC_007194.1 --output-dir results --cpus 8
# starfish: candidate captains, family hmmsearch and sketch neighbourhoods in one genome, run with the toolkit env
# that FUNSUITE_STARFISH_ENV names (stored by `funsuite setup`: the egluckthaler::starfish 1.1.0 package on linux-64,
# its recipe replayed on macOS); no element boundaries
funsuite starfish data/genomes/NC_007194.1 --output-dir results --threads 8 --sketch-merge-bp 10000
# bigscape reads the mining tools' GenBank files under the directory (antiSMASH region files, FunBGCeX and icsBGC clusters), copied to
# <output-dir>/funsuite_input/: never consolidated/ or another step's directory, nor antiSMASH's combined .gbk of the annotated input, named after the input file, whose regions are the region files' (T108, T147);
# --only names the tool directories to read (the bigscape_clustering rule passes the ones tools.step1 lists, so a leftover
# directory of another tool is not read, T133); a byte-identical copy of a selected file is read once (FunBGCeX writes each BGC twice)
funsuite bigscape results/NC_007194.1 --only antismash,funbgcex --output-dir results/NC_007194.1/bigscape \
  --cutoff 0.30 --classify category --label funsuite   # BiG-SCAPE 2.0.3 `cluster` (seeded launcher, T135)
# mibig-blast writes only <sample>_mibig_blast.tsv/.json into --output-dir (no consolidated/ set) and exits
# non-zero on any MIBiG error; --mibig-dir <dir> names the KnownClusterBlast database, used alone (T73)
funsuite mibig-blast results/NC_007194.1 --output-dir results/NC_007194.1/mibig_blast \
  --evalue 1e-10 --cpus 8
# --only names the tool directories whose predictions are searched (the mibig_blast rule passes the ones tools.step1
# lists, so a leftover directory of another tool is not searched as a current result and consolidation reuses the
# summary, T148); without it every tool directory present is read; a missing directory is an error
funsuite mibig-blast results/NC_007194.1 --only antismash,funbgcex --cpus 8
```

### Step 1 Consensus Merging & Data Consolidation (`mine-consolidate`)

The consolidation engine (`funsuite mine-consolidate` or `funsuite consolidate`) executes an automated pre- and post-consolidation enrichment pipeline:
1. **Pre-Consolidation MIBiG DIAMOND search**: Runs DIAMOND blastp, with antiSMASH's options, against antiSMASH's KnownClusterBlast MIBiG database for every candidate BGC that has no MIBiG hit (antiSMASH's own KnownClusterBlast hit is kept; FunBGCeX BGCs are searched, since its "Similar BGC" is a FunBGCs-database entry kept in `funbgcs_similar_bgc`, not a MIBiG hit; T134), then ranks the reference clusters with antiSMASH 8.0.4's KnownClusterBlast scoring (`similarity`, `score`, `hits`, `core_gene_hits`, `synteny_score`, `blast_score`; `method: upstream:antismash-kcb-algorithm@8.0.4`), reimplemented line by line — see [docs/step_01_bgc_mining.md §5](docs/step_01_bgc_mining.md#5-mibig-knownclusterblast-scoring). Its summary goes to `consolidated/<sample>_mibig_blast.tsv/.json`. `results/<sample>/mibig_blast/`, the output of `funsuite mibig-blast` and the `mibig_blast` rule, is only read: its summary is reused instead of searching again when it records the same search (same query proteins, KnownClusterBlast database content, E-value and hit-record format), and otherwise the reason is reported and the search runs (T98; a summary written before T164, whose gene pairs hold no reference gene positions, is searched again).
2. **Pre-Consolidation BiG-SCAPE 2 Clustering**: Stages every candidate BGC as `consolidated/predicted_bgcs/<tool>_<scaffold>_<original id>.gbk` (LOCUS $\le 16$ characters, only CDS with a declared or derived `/translation` and their exon structure, CDS crossing the candidate's boundary left out and counted in `metadata.bigscape.cds_skipped`, `/gene_kind` only where the source annotation declares it) and runs the upstream BiG-SCAPE 2.0.3 (`python -m big_scape cluster --label funsuite_candidates --classify category --gcf-cutoffs 0.3` by default; `--bigscape-cutoff` / `--bigscape-classify`, or `bigscape.cutoff` / `bigscape.classify` in `config/config.yaml`, set both this run and the `bigscape_clustering` rule). The run goes to `consolidated/bigscape/`, never to `<sample>/bigscape/`, the `bigscape_clustering` rule's output (T105). GCFs and below-cutoff distances are read from that run only (`consolidated/bigscape/output_files/funsuite_candidates_<timestamp>_c<cutoff>/<bin>/`) and recorded in `metadata.bigscape` (`method: upstream:big-scape@2.0.3`); a BiG-SCAPE failure fails the consolidation (use `--skip-bigscape` to consolidate without it). BiG-SCAPE has no seed option, so every run gets `PYTHONHASHSEED=0` (T111), which makes its distances and edges the same from run to run at any core count, and runs through a `python -c` launcher that seeds numpy's global generator with 0 before upstream's own `big_scape.__main__` (T135), which makes the families it calls with an Affinity Propagation that has no `random_state` the same too (FunSuite's reproducibility choice, one tie-breaking outcome among equally valid ones; both seeds are in the manifest and the cache key). See [docs/step_01_bgc_mining.md](docs/step_01_bgc_mining.md) (BiG-SCAPE 2 bullet, *Reproducibility of a run*).
3. **Consensus Merging**: Harmonizes genomic coordinates (every tool's scaffold name is resolved to the assembly's record id, so FunBGCeX's `NC_007199` and antiSMASH's `NC_007199.1` are one scaffold and one locus is one BGC; an ambiguous name is kept and warned about; [docs/step_01_bgc_mining.md §4.1.1](docs/step_01_bgc_mining.md#411-scaffold-names-one-spelling-per-assembly-record-t107)), applies FunSuite's own sweeping-interval window consensus algorithm (no upstream consolidation tool runs; every consolidated BGC carries `method: funsuite-heuristic:consensus-sweep`), inherits assigned GCF IDs and top MIBiG hits, measures each BGC's distance to the nearest starfish candidate captain (`funsuite-heuristic:captain-proximity`; never a Starship link, since one genome delimits no element), and extracts sliced regional GenBank records into `clusters/`.
4. **Post-Consolidation CoreFinder (Optional)**: When explicitly requested (`--run-corefinder`), executes **CoreFinder** (ESM-2 + RoBERTa) across all consolidated BGC clusters (`consolidated/clusters/`) to detect core megasynthases, tailoring enzymes, and fine-grained gene roles, producing an enriched consensus database with zero data loss. The run goes to `consolidated/corefinder/`, never to `<sample>/corefinder/`, the `corefinder_annotation` rule's output; a completed run (its own, or one there) is reused only when its summary records the same cluster files and revisions (T105).

A consolidation error at any of these stages fails `funsuite mine-consolidate`, `funsuite mine` and the web job instead of ending as a warning; see [docs/step_01_bgc_mining.md §6](docs/step_01_bgc_mining.md#6-output-files-specification) (*Failure behaviour*).

```bash
# Consolidate existing Step 1 predictions for a sample (runs MIBiG BLAST and BiG-SCAPE 2; CoreFinder off by default)
funsuite mine-consolidate results/NC_007194.1

# Consolidate with explicit assembly and enable optional CoreFinder post-consolidation
funsuite mine-consolidate results/NC_007194.1 \
  --assembly data/genomes/NC_007194.1/NC_007194.1_sequence.gbk \
  --run-corefinder

# Fine-tune pre- and post-consolidation steps
funsuite mine-consolidate results/NC_007194.1 --skip-bigscape --skip-mibig-blast

# Explicit organism metadata (takes precedence over the GenBank ORGANISM/source fields; required for
# FASTA+GFF3 inputs, which carry none). The same flags exist on `funsuite mine`; in Snakemake use the
# optional `organism`, `strain`, `taxonomy`, `tax_id` columns of your config/samples.tsv (see config/samples.example.tsv).
funsuite mine-consolidate results/NC_007194.1 --organism "Aspergillus fumigatus" --strain Af293 \
  --taxonomy "Eukaryota; Fungi; Dikarya; Ascomycota; Pezizomycotina; Eurotiomycetes; Eurotiales; Aspergillaceae; Aspergillus" \
  --tax-id 330879 --skip-bigscape --skip-mibig-blast

# Alias:
funsuite consolidate results/NC_007194.1
```

Consolidated outputs are written to `results/<sample>/consolidated/`:
- `fungi_bgc_consolidated.json`: Validated Pydantic JSON schema containing complete consensus super-BGCs, assigned BiG-SCAPE GCF family (`gcf_id`), top MIBiG hit (`mibig_top_hit`, a MIBiG accession only: FunSuite-scored or carried through from antiSMASH's KnownClusterBlast), FunBGCeX's own "Similar BGC" (`funbgcs_similar_bgc`, an entry of the FunBGCs database, not a MIBiG hit; T134), raw tool evidence provenance, gene features, and mobilome context. Provenance-bearing records carry an optional `method` label (`upstream:<tool>@<version>`, `funsuite-heuristic:<name>` or `not_computed`; see [docs/data_dictionary.md §0](docs/data_dictionary.md#0-provenance-the-method-field)).
- `fungi_bgc_consolidated.tsv`: High-level summary table with consensus classes, agreement tiers (`High`, `Medium`, `Low`), assigned GCF family (`gcf_id`), the top MIBiG hit as `accession: compound` (the `top_mibig_hit` column carries no percentage; read the JSON for the score), FunBGCeX's FunBGCs entry as `accession: metabolite` (`funbgcs_similar_bgc`), tools present, core genes and the CASSIS-refined bounds (17 columns; the three constant Starship element columns were removed in T127, so a reader that takes columns by position shifts the later ones left by three).
- `fungi_bgc_consolidated.gff3`: Standardized browser-ready annotation track containing `gcf_id`, MIBiG (`mibig_hit`) and FunBGCs (`funbgcs_similar_bgc`) attributes. A gene whose strand the report does not record (`strand` `0`: a CDS with parts on both strands, a GFF3 `.` or `?`) has `.` in column 7, never `+` (T176).
- `fungi_bgc_consolidated.gbk`: Whole-assembly GenBank file enriched with all consolidated BGC annotations including `/gcf_id`, `/mibig_hit` and `/funbgcs_similar_bgc` qualifiers.
- `<sample>_mibig_blast.tsv` / `.json`: the MIBiG search behind the consolidated hits (absent with `--skip-mibig-blast`). The JSON records the search (`search`: E-value, KnownClusterBlast directory, version and SHA-256 of `proteins.dmnd` / `clusters.txt`, number and SHA-256 of the query proteins, `only`: the directories they were read from, when `funsuite mibig-blast --only` was given (provenance, not part of the reuse key; T148), and `diagnostics`: the BGCs skipped and searched, the proteins queried and dropped, the DIAMOND rows and what each filter removed, so "no hit" can be told from "nothing was queried" and "everything was filtered"; T109) and `reused_from`, the `mibig_blast/` summary it was read from (`null` when consolidation searched itself).
- `clusters/`: Sliced regional GenBank files for each consolidated BGC cluster (`<sample>_BGC001.gbk`, etc.), the CoreFinder input, written when CoreFinder runs inside the consolidation. Each file's DEFINITION names its BGC, scaffold and span (Step 3 accepts it as that BGC's region only when they match), and an export removes the `*.gbk` files an earlier one left in `clusters/` and `clusters_excluded/`, so both hold exactly the last run's files (T108). Every CDS carries a `/translation` that was declared by the assembly annotation or derived from the scaffold sequence (exons in transcript order, `/codon_start` applied); translations are never invented. CDS without a derivable translation are removed from the file and listed in its `COMMENT`; BGCs whose scaffold has no sequence, or no translatable CDS, go to `clusters_excluded/` (all-`N` placeholder marked `/note="synthetic placeholder: …"`, CDS `/pseudo`) and are not fed to CoreFinder or BiG-SCAPE.

### Step 1 Data Flow Architecture

```mermaid
flowchart TD
    subgraph INPUTS["Genomic Inputs (data/raw/ & data/genomes/)"]
        FASTA["Assembly FASTA"]
        GFF["Genome GFF3"]
        GBK["Assembly GenBank"]
    end

    subgraph ENSEMBLE["Step 1 Mining Tool Ensemble"]
        AS["antiSMASH 8.0 (Profile HMMs)"]
        FBGM["f-BGM (Deep Learning)"]
        STARFISH["starfish (candidate captains, one genome; not consolidated until T77)"]
        FUNBGCEX["FunBGCeX (Curated DB)"]
        SMIPS["SMIPS (upstream smips.pl on InterProScan output)"]
        CASSIS["CASSIS (upstream cassis.pl per anchor gene)"]
        ICSBGC["icsbgc (PF05141 anchor scan only)"]
    end

    subgraph PRE_ENRICH["Pre-Consolidation Enrichment"]
        MIBIG["MIBiG DIAMOND search (KnownClusterBlast scoring)"]
        BIGSCAPE["BiG-SCAPE 2 (GCF Clustering)"]
    end

    subgraph CONSOLIDATOR["FunSuite Consensus Merger (consolidator.py, merger.py)"]
        SWEEP["Sweeping Window O(N log N)"]
        SPAN["Boundary Calculation (min start, max end)"]
        TIER["Consensus Tiering (High/Med/Low)"]
        MOBILOME["Nearest starfish captain (heuristic distance, no Starship link)"]
    end

    subgraph POST_ENRICH["Post-Consolidation Deep Learning"]
        COREFINDER["CoreFinder (ESM-2 + RoBERTa Classifier)"]
    end

    subgraph OUTPUTS["Consolidated Database (results/<sample>/consolidated/)"]
        JSON_DB["fungi_bgc_consolidated.json"]
        GBK_DB["fungi_bgc_consolidated.gbk"]
        TSV_DB["fungi_bgc_consolidated.tsv"]
        GFF_DB["fungi_bgc_consolidated.gff3"]
    end

    subgraph FRONTEND["Interactive Visualizer Studio (FunSuite-BGC-NP)"]
        VIEW["GenomicTrackCanvas (60fps Pan/Zoom)"]
        GRAPH["GCF Family Network Graph"]
        EXPORT["Publication Figures (Lossless SVG / 300+ DPI PNG)"]
    end

    INPUTS --> ENSEMBLE
    ENSEMBLE --> PRE_ENRICH
    PRE_ENRICH --> CONSOLIDATOR
    CONSOLIDATOR --> POST_ENRICH
    POST_ENRICH --> OUTPUTS
    OUTPUTS --> FRONTEND
```

### Running the Consolidation Alone

`funsuite consolidate` (alias of `funsuite mine-consolidate`) runs the consensus merge over the tool outputs already in a sample results directory (the former `scripts/run_step1_etl.py` was removed in T63):

The sample directory must exist, here and on `funsuite bigscape` and `funsuite mibig-blast`: a path that is not there (a mistyped sample name) or is a file stops the command with exit 2 and one line, `funsuite: error: Input path does not exist: <path>` or `Input path is not a directory: <path>`, before the pre-flight, the run log and any work, so it makes nothing (no `logs/`, no `<sample>/consolidated/`; T160). Before, `consolidate` made `<sample>/consolidated/`, reported "Consolidated 0 BGC(s) across 0 tool(s)." and exited 0, and the other two failed with a traceback after their pre-flight.

```bash
# Run Step 1 consensus merging directly
funsuite consolidate results/NC_007194.1

# With custom overlap thresholds, without the BiG-SCAPE and MIBiG enrichment
funsuite consolidate results/NC_007194.1 --min-overlap-bp 1 --min-overlap-fraction 0.1 --skip-bigscape --skip-mibig-blast

# BiG-SCAPE cutoff/classify and MIBiG E-value of the searches inside consolidation (the `bigscape:` and
# `mibig_blast:` values of config/config.yaml; defaults 0.3, category and 1e-5); metadata.bigscape.cutoff
# records the cutoff that ran
funsuite consolidate results/NC_007194.1 --bigscape-cutoff 0.7 --bigscape-classify category --mibig-evalue 1e-10

# The MIBiG summary of consolidation goes to consolidated/<sample>_mibig_blast.tsv/.json. After
# `funsuite mibig-blast` (or the mibig_blast rule) with the same database and E-value, consolidation
# reuses results/<sample>/mibig_blast/<sample>_mibig_blast.json instead of searching again, and never
# writes there (T98). --mibig-dir names the KnownClusterBlast database (mibig_blast.database_dir).
funsuite mibig-blast results/NC_007194.1 --mibig-dir third_party/antismash/databases
funsuite consolidate results/NC_007194.1 --mibig-dir third_party/antismash/databases --skip-bigscape
# With --only on both (what the mibig_blast and bgc_consolidation rules do with the directories they declare) the two
# searches are the same, so consolidation reuses the summary although a leftover tool directory is on disk (T148)
funsuite mibig-blast results/NC_007194.1 --only antismash,funbgcex --mibig-dir third_party/antismash/databases
funsuite consolidate results/NC_007194.1 --only antismash,funbgcex,mibig_blast --mibig-dir third_party/antismash/databases --skip-bigscape

# By default every tool directory under the sample is read (antismash/, funbgcex/, a leftover icsbgc/ ...).
# --only names the ones to read, as the bgc_consolidation rule does with the directories it declares (T146);
# a missing directory is an error and the names are recorded as metadata.only of the report
funsuite consolidate results/NC_007194.1 --only antismash,funbgcex
```

Every tool threshold has one default, `TOOL_DEFAULTS` in `src/funsuite_bgc_np/defaults.py`: the `funsuite` flags and the package's own function defaults (what a web job runs with) read it, `config/config.yaml` states the same values, and the Snakemake adapters and rules pass a flag only when its key is set (see [`config/README.md`](config/README.md#tool-thresholds-one-default-each-t62)).

**The web app sets no threshold (T126, decision 21).** The launcher offers none of them, so a web job runs the documented defaults above. Each job says which it used: its job log lists them (the `[parameters]` lines, after the pre-flight), and the dataset Step 1 writes carries them as `metadata.parameters` of `results/<sample>/consolidated/fungi_bgc_consolidated.json` (the tool sections are copies of `TOOL_DEFAULTS`, with the CASSIS, icsBGC, MIBiG, BiG-SCAPE seed, consensus-tier, Step 3 and Step 4 settings the steps read, and the tool `method` labels the report already holds; [`docs/data_dictionary.md` §1.C](docs/data_dictionary.md)). A report from `funsuite mine` or Snakemake has no such key: its thresholds are its command line and `config/config.yaml`. To use another value, run the CLI and open the results in the web app:

```bash
funsuite mine data/genomes/NC_007194.1 --tools antismash,funbgcex --bigscape-cutoff 0.5 --mibig-evalue 1e-10 --output-dir results
funsuite view results --host 127.0.0.1 --port 8080 --no-browser
```

### FunSuite-BGC-NP Interactive Web Studio

### Client-Server Web Platform & REST API

`FunSuite-BGC-NP` includes a high-performance, multi-threaded client-server architecture (`funsuite server` / `funsuite serve` / `funsuite view`) pairing a Python standard-library REST API backend (`src/funsuite_bgc_np/server/`) with an interactive React 18 + Vite + TailwindCSS discovery studio.

```bash
# Launch the client-server platform in clean standby mode (ready for uploads at http://127.0.0.1:8080):
funsuite server

# Or launch pointing to an existing results root (each sample lives in results/<sample>/consolidated/):
funsuite server results

# Custom port and staging folder (the host stays 127.0.0.1 unless --host says otherwise):
funsuite server --port 8081 --upload-dir uploads

# A modified version that other people reach through a network must offer them its source
# (AGPL-3.0 section 13, see License below): the footer, GET /api/health and the banner show this address:
funsuite server --host 0.0.0.0 --source-url https://git.example.org/lab/funsuite-bgc-np-fork

# For frontend development with live hot-reloading (the API server must run on 127.0.0.1:8080,
# web/vite.config.ts proxies /api there):
cd web
npm ci          # installs web/node_modules from package-lock.json (not tracked in git, T65)
npm run dev     # Dev server at http://localhost:5173
npm test        # Frontend guideline + schema tests (schema checks skip when no local results/<sample> output exists)
npm run build   # Production bundle compile
```

**Source offer (AGPL-3.0 section 13, T65).** `GET /api/health` answers `{"status": "healthy", "service", "version" (the package version), "commit" (git revision of the checkout, `-dirty` when tracked files differ, `null` outside a git checkout), "license": "AGPL-3.0-or-later", "source_url", "cpus" (the most threads a web job may use and its default: every CPU this server may use, T100; the launcher's slider maximum)}`; `source_url` is `--source-url` (an `http(s)` address; anything else is refused at start-up) and defaults to the project repository. The footer of every page shows a "Source code" link to it, read from that route, and the banner prints it. The route is a plain `GET` behind the same Host guard as the others and sends no CORS header.

**Security.** The server has no authentication. It binds `127.0.0.1` by default, so only this machine reaches it. `--host 0.0.0.0` (or a network address) lets every client that reaches the port upload files and start runs, and the start-up banner warns about it; put an authenticating reverse proxy in front if you need that. The server guards itself as follows (T61):
- **Uploads.** A file is stored under the last component of its name only, and must resolve inside `<upload dir>/<sample>/`. The sample is the file name without its extension and must be a plain name (no `/`, `\`, control character or leading `.`). A request body over 2 GiB is refused with `413` before it is read.
- **Upload memory and files (T123).** The multipart body is read in 1 MiB chunks by a small standard-library reader (`server/multipart.py`; `email.parser`, which held the body whole several times over, is gone) and each file part is written to disk as it arrives, into a private `<upload dir>/.incoming-<pid>-*` folder that is removed when the request ends, however it ends (the answer is sent after it is gone). The server's memory therefore does not grow with the upload: measured on the development Mac (Python 3.12, `funsuite view`, one `curl -F` upload, peak resident set sampled every 50 ms; idle server about 100,000 KiB), a 300 MB upload took the previous reader to about 1.9 GB (1,857,152 to 1,946,720 KiB in three runs, 6.5 times the file) and takes this one to about 0.12 GB (113,232 and 121,248 KiB); a 2.1 GB upload peaks at 123,552 KiB (stored byte-identical). A file's name and extension are checked on its first byte, before anything is kept; a refused upload is answered only after the rest of the body has been read and dropped, so a browser that is still sending gets the message, not a reset connection. A client that goes silent for 60 seconds (`UPLOAD_READ_TIMEOUT_SECONDS`) is answered `408` and its files removed; before T123 such a client held its server thread for ever. A body that is not well-formed multipart (no `boundary`, no closing `--boundary--`, cut short because the client closed the connection, more than 1,000 parts, a part header over 64 KiB) is `400` "Malformed multipart/form-data request: <reason>": before T123 a cut-short body was staged as a truncated genome with `200`. A file part sent with a `Content-Transfer-Encoding` other than `7bit`, `8bit` or `binary` is refused with `400` (RFC 7578 section 4.7 forbids the header; the old reader silently decoded base64 and quoted-printable). A server killed in the middle of an upload leaves its `.incoming-<pid>-*` folder; the next `funsuite view` removes the ones whose process is gone. The refusal for a wrong extension is built from the same table as the allow-list (`STEP1_EXTENSION_GROUPS`: GenBank `.gbk .gbff .gb .genbank`, FASTA `.fasta .fna .fa`, GFF `.gff .gff3`, archive `.zip .tar.gz .tgz`), and the web launcher's file picker, its own check and its own message are built from the same table in `HomePage.tsx` (a frontend test compares the two lists).
- **Archives.** `.zip` and `.tar.gz` are checked against their own index first: at most 10,000 members and 8 GiB uncompressed. `.tar.gz` members go through the `data` extraction filter (PEP 706), so a member that leaves the folder, a link that points outside it and a device file are refused. `zipfile` drops absolute and `..` parts of member names. A refused archive leaves nothing staged. A file that is not an archive, is cut short, holds corrupt data, an encrypted member or a member name the file system cannot store is the archive's fault: `400` "Refused archive '<name>': <reason>". Any other error while unpacking (a full disk, a permission, a bug) is the server's: `500` with the exception type in the body and the traceback in the server log, never a `400` that blames the upload. The same holds for every route: an error a handler does not handle is logged with its traceback and answered `500` (T116).
- **Runs.** `POST /api/pipeline/start` takes `input_folder` only as a genome staged by `POST /api/upload` (a folder directly under the upload folder; a relative name resolves there). `sample_name` must be a plain name, because it names `<results>/<sample>`. `cpus` must be a positive integer and is capped at the server's CPU count, and a request that names none uses every CPU the server may use (`available_cpus()`, affinity and cgroup limits honoured; T100); `GET /api/health` reports that count as `cpus`, and the response and the job log give the value used. No other number is read from the body: a threshold key (`bigscape_cutoff`, `mibig_evalue`, ...) is ignored, the job runs the documented defaults and `metadata.parameters` of its dataset says so (T126). `GET /api/results/download` serves only a plain sample name, so `..` and `.` are 404.
- **Origin.** No CORS header is sent. A `POST` whose `Origin` is not the server's own (its host and port differ from `Host`) is refused with `403`, and so is every request that names the loopback-bound server through a non-loopback `Host` (DNS rebinding). `POST /api/pipeline/start` and `/api/pipeline/stop` need `Content-Type: application/json` (`415` otherwise), so another site cannot send them as a preflight-free `text/plain` request. The Vite dev server proxies `/api` with `changeOrigin: false`, so its requests reach the server as same-origin. Clients that send no `Origin` (curl, scripts) are accepted.

**Tool environments.** The web runner (`server/pipeline_runner.py`) runs Steps 1, 3 and 4 in-process (Step 2 in a subprocess, below), in the environment `funsuite view` was started from: the root environment, deactivated and activated again after `funsuite setup` (`conda deactivate && conda activate funsuite-bgc-np`) so that the `FUNSUITE_<TOOL>_ENV` variables are set: a plain second `conda activate` of the active environment sets nothing, and a server started from such a shell prints a `WARNING` at start-up, returns `env_warning` from `GET /api/health` and shows an amber banner in the launcher. Every Step 1 tool, the MIBiG BLAST / BiG-SCAPE consolidation and ADMET-AI (Step 4) are reached through them, as the CLI reaches them, and the job pre-flight (`check_tool_health` before each step) checks each tool in the environment its variable names (T70 for CASSIS and SMIPS, T86 for FunBGCeX, CoreFinder and ADMET-AI). A default launch (antiSMASH + FunBGCeX + icsBGC) therefore completes Step 1. Step 2 imports RAIChU, which exists only in `funsuite-raichu`, so the runner does not run it in-process: it launches `funsuite structure` (ensemble engine with RAIChU, BGC-MAP and the RiPP hunter, the sample's antiSMASH directory, the output-contract paths) with the interpreter of the environment `FUNSUITE_RAICHU_ENV` names, streams its output into the job log, and fills the five Step 2 tool cards from the `structures/step2_predictions.json` it wrote (T87). Before that, the job pre-flight checks `stachelhaus_nn`, `raichu` and `bgc_mac_map` with the same interpreter; without the variable it checks the root environment, which lacks RAIChU, and the job fails there naming `FUNSUITE_RAICHU_ENV` and `funsuite setup --tools raichu`. BGC-MAP (Step 2) and BGC-MAC (Step 3) run in `funsuite-bgc-mac-map` through its batch driver, one process per step and sample, reached through `FUNSUITE_BGC_MAC_MAP_ENV` (T85), so neither the server process nor `funsuite-raichu` loads torch. Steps 3 and 4 run in-process on the reports of the step before, never on the consolidated JSON, which holds no Step 2 SMILES until the final enrichment: Step 3 reads `structures/step2_predictions.json` (as `funsuite classify` and the Snakemake rule do) and Step 4 `classification/step3_classification.json` (what `funsuite bioactivity <sample>` picks; the Snakemake rule hands it the Step 2 report, which carries the same SMILES), so NPClassifier, ClassyFire, PIKAChU and ADMET-AI receive the predicted structures. Two tools run only when the launcher's boxes are ticked (both unticked by default, decision 15): the runner calls the Deep-PK web service only for `deeppk: true` (T95; otherwise Step 4 runs with `deeppk=False`, no SMILES leaves the machine and every `deeppk` block is `null`), and runs CHAMOIS only for `chamois: true` (T101; otherwise Step 3 runs with `chamois=False`, its pre-flight leaves `chamois` out and every `chamois` block is `null`, reported as "not requested"). CHAMOIS runs in-process from Step 3, as a subprocess of the upstream `chamois` command reached through `FUNSUITE_CHAMOIS_ENV` (from the `funsuite view` process, whose environment must carry that variable, as for ADMET-AI): it reads the sample's antiSMASH region files (a region shared by several BGCs is predicted once), takes seconds, and sends nothing anywhere. The job verifies it before Step 1 starts and shows a CHAMOIS card in Step 3 (`bypassed` "Not requested" when unticked, `completed` with the BGCs and region files predicted, or `failed` with the reason when a requested run predicted no BGC; a failed CHAMOIS card does not stop the rest of the job).

**Key Capabilities & Client-Server Features:**
- **Strict Step 1 Upload Verification** (`#/`): Main page accepts **only** valid Step 1 genome mining formats (`.gbk`, `.gbff`, `.gb`, `.genbank`, `.fasta`, `.fna`, `.fa`, `.gff`, `.gff3`, `.zip`, `.tar.gz`, `.tgz`). Disallows raw JSON or non-sequence files with actionable upfront validation alerts.
- **Full-Canvas Execution Configuration**: Once a valid genome sequence or archive is uploaded, the application opens a spacious, full-canvas configuration studio. Users configure the parallel CPU threads (a slider from 1 to the server's CPU count, which is also its default: every available CPU, T100), define sample naming, and select Step 1 candidate mining engines via interactive checkboxes (`antiSMASH` mandatory/locked, `funbgcex` and `icsBGC` enabled by default; `f-BGM` and `CoreFinder` optional; `SMIPS` and `CASSIS` optional, each selectable only when the server's own pre-flight passes (`GET /api/tools/availability`, the checks a job runs; the Home page asks for it when it opens, so the cards already have their answer when a genome is staged, and the server reuses one run of the checks for 30 s, T140) and started only with its inputs (T70): SMIPS runs InterProScan 6 installed on the server or `smips.pl` on an InterProScan TSV uploaded for the staged genome (`POST /api/upload/interproscan-tsv?sample=<staged sample>`, kept outside the genome folder and dropped when the genome is re-uploaded); CASSIS takes the anchors SMIPS lists in the same run (SMIPS runs first) or anchor gene IDs typed in; **Start Pipeline** stays disabled until those inputs are complete. A separate *Step 3* box, **Predict ChemOnt classes from the BGC sequence with CHAMOIS (runs locally, sends nothing anywhere)**, is unticked by default and reset by *Defaults* (T101, decision 15): only when ticked does the request carry the JSON boolean `chamois: true` and Step 3 run the upstream CHAMOIS command on the antiSMASH regions; its status line comes from `GET /api/tools/availability` (`chamois.ready`, the local binary/packages/model check) and blocks the start while a ticked box could not run. A separate *Step 4* box, **Predict pharmacokinetics/toxicity with Deep-PK (sends predicted structures to an external server)**, is unticked by default and reset by *Defaults* (T95, decision 15): only when ticked does the request carry the JSON boolean `deeppk: true` and Step 4 send the unique predicted SMILES to the Deep-PK server at the University of Queensland (stored data deleted 7 days after the results are ready); its status line comes from `GET /api/tools/availability` (`deeppk.ready`, the offline settings/cache/rdkit check, which never contacts the service) and blocks the start while a ticked box could not run. The job verifies Deep-PK before Step 1 starts, shows a Deep-PK card in Step 4 (`bypassed` "Not requested" when unticked, `failed` with the service's message when unreachable) and the Step 4 views render the 73 endpoints beside ADMET-AI's or a "not requested" state. `icsBGC` delimits every PF05141 anchor with `cassis.pl` unless **Anchor scan only (no cassis.pl)** is ticked (T71; off by default, sent as `icsbgc_skip_cassis: true`, a JSON boolean): the job then pre-flights the PF05141 assets alone, as `funsuite mine --icsbgc-skip-cassis` does, and every icsBGC locus is its anchor gene with `boundary_method = not_computed`. Without the toggle the job's pre-flight requires the CASSIS stack, and the launcher blocks **Start Pipeline** when `GET /api/tools/availability` reports it not ready (`icsbgc.delimit_ready`; `icsbgc.anchor_scan_ready` for the scan alone), so a missing `cassis.pl`/MEME never silently becomes an anchor-only run. The icsBGC progress card counts the loci of `<sample>_ics_summary.json` per `boundary_method` (delimited by `cassis.pl` vs anchor gene only), and the Tool Consensus Matrix shows each evidence's boundaries (`Delimited` + `upstream:cassis@<commit>`, or `Not computed`: the anchor gene alone). The launcher never takes a tool location or a server path: `POST /api/pipeline/start` refuses `smips_interproscan`, `interproscan_tsv`, `cassis_anchors_file`, `cassis_meme_bin_dir`, `icsbgc_meme_bin_dir` and the like with `400`, because the server is unauthenticated and InterProScan, MEME and the perl environments come only from its own installation (`funsuite setup`); `starfish` optional (candidate captains in one genome, no element boundaries; its linux-64 toolkit must be installed, see [Starfish](#starfish), T30/T78); FunSuite interval consensus and BiG-SCAPE 2.0 GCF family networking execute automatically post-discovery across all candidate clusters) before clicking **"Start Pipeline"**. The launcher has no threshold controls: a job runs the documented defaults (`funsuite mine` and Snakemake take other values) and records the ones it used (`metadata.parameters` of the dataset and the job log, T126).
- **Live Progress Telemetry During Execution** (`#/progress`): Real-time telemetry monitor active strictly during pipeline runs (not a static navbar menu item). Tracks active step (1 to 4), tool-level status matrix across all 23 tools (CHAMOIS and Deep-PK included: `bypassed` "Not requested" unless their launcher boxes were ticked), and streaming terminal logs directly from `PipelineReporter`. Automatically redirects to Home if no job is active. **The page keeps no list of its own (T122):** the cards, the stage titles and what each stage runs come from the server (`GET /api/pipeline/tools`, the list a job is built from: `ALL_PIPELINE_TOOLS` and `PIPELINE_STEPS` in `server/job_manager.py`), so a tool added to the runner appears with no change to the page. A card says what is true of it: a tool the job did not select, a skipped search and an opt-in tool that was not asked for are `bypassed` from the start (not "pending" for hours); a running card without a summary reads "Running", a waiting one "Waiting for an earlier stage" (or "...tool of this stage"), a card of a job that ended before it "Did not run", and with no job at all every card "Not run yet". The consolidation's cards turn running and completed with their own stage (T153, T168): the MIBiG DIAMOND search, BiG-SCAPE, the FunSuite Consensus Merger (the merge itself) and CoreFinder each read `running` only while that stage runs, and `completed` with its time, because `consolidate_sample` reports each stage to the reporter as it starts and ends, so a Step 1 card reads `running` for as long as the job is busy (before T168 the search had no card and none ran while DIAMOND searched); the search's card is `bypassed` from the start when it is skipped, and `bypassed` with the reason (`MIBiG search skipped: no candidate BGC to search`) when the consolidation found no candidate; a job that fails marks the card that was running `failed`, never `running` beside a failed job. A finished card shows an `Output:` line with the real file or folder the runner wrote, relative to `results/<sample>/` (the stage's report `structures/step2_predictions.json`, `classification/step3_classification.json`, `bioactivity/step4_bioactivity.json`, a tool's own directory, the BiG-SCAPE cutoff folder). **Times:** a Step 1 mining tool, BiG-SCAPE, the consensus merge and CoreFinder show the time their own run took; the cards of Steps 2-4 show none, because each stage runs as one process or call and its cards would repeat the stage's time, which is shown once, as "Stage time" under the stage's button and in the matrix header (`job.step_durations`). A tab that remembers a job the server no longer has (a restart) says "The server has no record of this job" instead of showing it as running, and offers to open the sample's results. The view follows the job to its next stage and otherwise stays on the stage you picked. A failed job shows its reason in a red alert above the progress bar (the same text as the last `ERROR` line of the log). A job that finished but could not save or read something its results should hold ends `completed` **with warnings** (T116): an amber banner and completion dialog, an amber count beside the status and `WARNING:` lines in the log list each one (a RAIChU diagram that exists and cannot be read, the run logs that could not be written to `results/<sample>/logs/`), and `GET /api/pipeline/status` carries them as `job.warnings`. "All 4 Pipeline Steps Completed Successfully!" appears only when there is none.
- **Open sample key (T122)**: the sample the app has open is identified by the **results directory name** the server answered `GET /api/results?sample=<name>` for (the server matches that name exactly). That name is what `sessionStorage` (`funsuite_active_sample`) keeps and what the sample lists use, so a reload re-opens the same sample even when the directory (`results/renamed_copy/`) and the report's own `sample_id` differ; `sample_id` and the organism are display fields only.
- **Automated Completion Alert & One-Click ZIP Download**: When execution finishes, an interactive completion alert dialog automatically prompts the user to download a full compressed package (`.zip`) containing all output folders (BGC GenBanks, structures, 2D SVGs, classification tables, ADMET predictions) and detailed execution logs via `/api/results/download`.
- **Sequential Pipeline Results Tabs**: Upon completion, results are organized in the exact order of pipeline execution. **Dashboard** tabs (Steps 1–4) and **Additional** pages (BGC Explorer, BGC Visualizer, GCF Network) are shown in the navigation only after a completed run is loaded:
  1. **Step 1: BGC Mining** (`#/dashboard`): Population metrics, tool overlap matrix, class distribution, starfish candidate captains by captain family. A loaded dataset in which no tool called a BGC (a starfish-only run, a very small genome or slice) shows "No consolidated BGCs in <sample>" with the tools that reported (and, here, the candidate-captains panel), not the "no dataset" screen. The same notice (`components/common/NoBgcNotice.tsx`, T140) replaces that screen on Steps 2-4, the BGC Explorer, the BGC Visualizer and the GCF Network, and the navigation to all of them stays, since the dataset is loaded; "No Consolidated Dataset Loaded" is shown only when no dataset is loaded; a tool that reports no product class (CASSIS) shows "Not reported" in the BGC inspector's consensus table.
  2. **Step 2: Chemical Structures** (`#/step2`): Tractability Gate, A-domain specificity ribbons (antiSMASH / Stachelhaus-NN), RiPP precursor smORF hunter (family and cleavage shown as hypotheses), RAIChU 2D synthesized structures & SVG diagrams, and BGC-MAP cross-modal match scores.
  3. **Step 3: Chemotaxonomy** (`#/step3`): BGC-MAC multi-attention 6-class ensemble, the NPClassifier pathway/superclass/class of each predicted SMILES (GNPS2 REST service), the ClassyFire ChemOnt kingdom/superclass/class/subclass of the same SMILES (REST service, each label with its `chemont_id`; a long class name and its identifier wrap inside their chip, and below 640 px the level name sits above its chip, so the tab fits a 390 or 320 px phone, T165), plus MIBiG-hit and rule-based class labels. A cluster's Step 3 tab also carries the **CHAMOIS** card (T101): the ChemOnt classes above upstream's 0.5 call with their probabilities, information content and `upstream:chamois@0.2.2` provenance, apart from ClassyFire's labels (a different input: the genes, not the SMILES), or a "not requested" state (the default), a "requested, but no prediction for this BGC: <reason>" alert (no region file located, a failed run) or a note that the report predates the opt-in; the Step 3 table gets a one-line summary of the same states.
  4. **Step 4: Bioactivity** (`#/step4`): PIKAChU molecular weight and the ADMET-AI logP/TPSA/HBD/HBA/QED/Lipinski profile per predicted SMILES and, beside them, the Deep-PK block: its 73 endpoints grouped by Deep-PK's own categories with their probabilities and interpretations, or a "not requested" state when the run did not opt in (the default), a failure or a cluster without a structure, each in its own words (T95); no bioactivity-propensity predictor is wired, so the bioactivity radars, the funnel's bioactivity stage and the top-bioactivity cells show "Not computed: no bioactivity predictor is wired." (`not_computed`), and a QED, Lipinski or chemical-space panel without ADMET-AI values shows its own "Not computed" state: no null is drawn as 0 (T67).
- **Additional Pages** (run-gated):
  - **BGC Explorer** (`#/bgcs`): Filterable data grid with all consolidated BGC clusters.
  - **BGC Visualizer** (`#/bgcs/:id`): Per-BGC genomic track canvas (the gene arrows are keyboard-operable: Tab to the first, Left / Right / Home / End move along the cluster, Enter or Space selects; a gene is an arrow only in a direction the report records, `strand` `1` or `-1`: a gene with any other strand (`0`, none; consolidation writes `0` for a CDS with parts on both strands and for a GFF3 `.` / `?`, T176) is a plain box with "strand not recorded" in its tooltip, accessible name and gene table, never a forward gene (T165); Track 3 draws an anchor-only span, such as an icsBGC locus without `cassis.pl` borders or a SMIPS anchor gene, as a dashed "anchor gene only" marker, never as a cluster bar; the words sit beside the marker, at its right or at its left when another mark of the row is in the way, and never cover another mark or label; the tool names own the left of Track 3: the bars are cut at the data area's edge, right of the longest name of the BGC's rows, and at the canvas's right edge, so a name is never drawn under a bar, the default view keeps that room on its left so no bar is cut in it, and the class text of a bar is centred on the part of the bar in view and left out when it does not fit there; the CASSIS island's dashed box starts below the Track 1 title and its caption sits under the box, inside the canvas, T169; the ruler's tick labels never overlap, repeat (`2.325 Mb`, not `2.33 Mb` three times in a row) or leave the canvas, and the gene arrows, captain markers and island box of Tracks 1 and 2 are cut at the canvas's edge when the view is zoomed in or panned, with each locus tag kept inside the part of its arrow in view, T178) with inspection tabs (Structure & Assembly, Chemotaxonomy, Bioactivity & ADMET, Gene & Domain Features, starfish Mobilome Deep-Dive, Tool Consensus Matrix (one "Tool score" column: each value under the caption of its own tool, f-BGM's mean confidence or icsBGC's HMM bit score, `none recorded` otherwise), MIBiG Synteny: the MIBiG hit's scored gene pairs, one row each in KnownClusterBlast scoring order (the query gene at its real coordinates and strand, the DIAMOND identity and the reference gene). A report that records the reference genes' positions (`target_start` / `target_end` / `target_strand` of each pair, upstream's own: antiSMASH's `subject` or the DIAMOND subject id; T164) shows the matched reference genes at those positions on a ruler of their own, in bases of the reference cluster counted from its first gene (not MIBiG record coordinates), with their strand, and says that only the matched genes are drawn and that the two scales differ; an older report, or a hit with only some positions, shows the ladder of pairs, not to scale. A pair whose query gene is not in the BGC is listed as such, never drawn against another gene, and, in its own card apart from it, FunBGCeX's FunBGCs entry with a link to its page on the FunBGCs site; a BGC with only that entry is a novel candidate, and a report written before T134 shows its FunBGCs-shaped `mibig_top_hit` the same way).
  - **GCF Network** (`#/gcf-network`): the Gene Cluster Families of the consolidation's BiG-SCAPE 2.0.3 run (`metadata.bigscape`), in orbit or grid layout. Every edge is BiG-SCAPE's own distance (one edge per pair of consolidated BGCs, the smallest of their record pairs), and the caption shows the run's cutoff with BiG-SCAPE's `distance < cutoff` rule. A family with no recorded edge, or a dataset consolidated without BiG-SCAPE, is drawn without edges and the page says so (T64). Every node is a keyboard-operable button (Tab to the graph, the arrow keys move between nodes, Enter or Space opens the drawer, Escape closes it and returns the focus to the node, with a 24 px hit target and a two-tone focus ring in both themes), and a collapsible list under the graph reaches every node without it. The node drawer lists the BGC's distances and its reference-cluster hit; a BGC without one is a *novel candidate*, the single novelty definition shared with the dashboard and the explorer (`web/src/utils/novelty.ts`, data dictionary §5).
- **Lossless Publication Export**: Vector SVG and 300+ DPI PNG figure export with embedded titles, coordinates, and full legends, always on a white sheet in the light palette whatever the theme of the page it is taken from (T165: the figure's styles are read with the page switched to its light theme for the instant of the export, and every text is checked at 4.5:1 against the sheet); a title or subtitle wider than the sheet wraps, and the figure tag moves to its own line under a long title.
- **Phone header and keyboard-reachable scroll regions (T154)**: below 768 px the sticky header is two compact rows, the brand and the theme toggle (and the running-job pill) over the navigation tabs, 110 px high at every width from 320 to 767 px (199 px at 390 px and 253 px at 320 px before; 125 px in a 320 px window with a classic scrollbar and a running job, where the title wraps), and it scrolls away instead of sticking in a window under 500 px high (a phone held sideways); "About Pipeline" and "How to Use" are the last two tabs of the strip there and the two buttons of the first row from 768 px. The running-job pill is named "Executing Steps: the pipeline is running, open the live progress" (its visible words come first, WCAG 2.2 SC 2.5.3 Label in Name; the same suite fails any other button or link whose `aria-label` omits its visible words). A table, log or list that scrolls and holds no control (the tool-consensus and captain tables, the About page's tool table, the Step 3 and Step 4 tables, the Progress page's log and error text, the node drawer's distance list) is a named region with a keyboard tab stop and the focus ring, like the dashboard's three; the scan in `frontendGuidelines.test.mjs` fails a scroll container that is neither a named region nor the holder of a control.
- **Keyboard focus ring inside clipping containers (T161)**: a focused control inside a box that clips (`overflow-hidden`, `overflow-auto`, `overflow-scroll`) showed its ring on one side or none, because a ring and an outline are painted outside the control's box. The launcher's run list and the dashboard's class list, the Help accordions and the BGC page's tab strip now draw the T143 ring inside (`focus-visible:ring-inset`); the explorer, domain and gene tables' rows, the gene table's chips and the gene panel's GO links draw the focus outline inside (`focus-visible:-outline-offset-2`), which also paints over a scrollbar, so the Progress log's outline reads on its scrollbar side (its scrollbar is dark in both themes); a navbar tab on a phone, or an About-page reference link, that a scroller leaves partly outside is brought wholly in when the keyboard focuses it. `frontendGuidelines.test.mjs` fails a control that draws its indicator outside a same-file clipper that gives it no room. Nothing moves: every bounding box is the same as before.
- **A focused control is never left under the sticky header (T170)**: the browser scrolls a control that takes the keyboard focus into view "nearest", so Shift+Tab up a page left it at the top edge of the viewport, behind the header (WCAG 2.2 SC 2.4.11 Focus Not Obscured: on the demo sample, 678 of 14 744 Tab / Shift+Tab stops had their whole box behind the header and 312 more were partly covered, over 15 page-state and viewport configurations from 320 to 1280 px, light and dark, with and without the running-job pill). The page's `scroll-padding-top` is now the header's own height plus 0.5 rem: `Navbar` writes `--header-height` from a `ResizeObserver` on the `<header>` (110 px below 768 px, 155-177 px above it, more with the running-job pill), `index.css` adds the gap that clears the 4 px focus ring. The padding is 0 in a window under 500 px high (the header is not sticky there) and while a control of the header itself has the keyboard focus (otherwise the page would scroll up to bring a nav tab "below" its own header). The gene table's own sticky header row (64 px) gets the same room inside its scroller (4 of 26 stops wholly hidden behind it before: `--thead-height`). The skip link's focus of `<main>` (T179) and every `#` route use the same padding. After the change no stop is wholly behind the header; the 23 that still overlap it are scroll regions or cards taller than the visible area (a 555 px molecule card in a 450 px window at 320 px), which no scroll can fit. Nothing moves: every bounding box is the same as before. `frontendGuidelines.test.mjs` pins the padding, its gap over the ring, the one-number short-window query, the observer and the list of sticky / fixed bars.
- **Focus-indicator gaps after T161 (T173)**: four places where a keyboard-focused control's indicator was cut or hidden, measured on the demo sample (28 page states, real Tab / Shift+Tab, 320, 390 and 1280 px, light and dark). (1) Room at the bottom edge: Chrome stops scrolling the moment the focused box touches the viewport edge, which left the 4 px of ring beyond the screen (19, 20 and 26 of 860 stops at 1280, 390 and 320 px had a card, button or field that fits and sat flush with the bottom). `scroll-padding-bottom: calc(0.5rem + 6px)` joins `scroll-padding-top` in the root rule; the 6 px is the horizontal scrollbar of a scroll region, which Chrome aligns without (with 0.5rem alone a table that scrolls sideways at 390 and 320 px stopped 2 px above the edge, the cyan part of its ring off screen). After it 0 such stops at 1280 and 390 px and 1 at 320 px (a card 448 px high in a 458 px visible area, which cannot keep both its edges clear). (2) The Progress terminal's header at 320 px did not wrap: `Autoscroll: ON` took two lines (99 x 45 px) and pushed the copy button wholly outside the console panel's `overflow-hidden` edge (invisible at rest; focusing it scrolled the whole panel 35 px sideways), 16 stops under 3:1. The row now wraps (`flex-wrap`, title block `min-w-0`, label `whitespace-nowrap`): the buttons sit under the title below about 700 px, and nothing moves from 700 px up (below it the header is 10 to 31 px taller). (3) The About page's tool table (a scroll region) drew its ring with `ring-inset`, a box-shadow painted under the table head's fill: 1.0:1 on its top side at 320, 390 and 1280 px. It now uses the global outline moved inside the box, painted over its content. (4) SVG shapes, read from zoomed crops along rays from their centre (the box edges of the pixel sweep cannot read a circle): a scatter point's ring was covered by a neighbour drawn later (1.7:1 and 3.0:1 for 2 of 5 points in light mode, 2.4:1 for 1 in dark mode), so the ring is now drawn in a layer after every point (6.0:1 light, 7.0:1 dark at worst); the GCF nodes and the track shapes already read 4.9:1 (light) and 13:1 (dark) at worst and are unchanged; the 71 atom labels of the structure drawings (`<a xlink:href="N_7" target="_blank">`, no name, a link to nothing) were Tab stops whose 2 px outline a bond or the `<svg>` edge cut (1 of 71 under 3:1 at 1280 px) and are now plain groups (`utils/structureSvg.ts`; the downloaded SVG is unchanged). No stop reads under 3:1 in any of the six configurations (17 at 320 px before), the console stays empty, and every bounding box at 700 px and up is the same as before. `frontendGuidelines.test.mjs` pins the padding (and its tie to the scrollbar height), the header classes, the About region, the scatter's ring layer and the structure-link rule. Left for T180: the BGC inspector's tab strip leaves a focused tab up to 240 px beyond the screen edge.
- **The skip link keeps the route (T179)**: the app routes by `location.hash`, so the "Skip to main content" link (`href="#main-content"`) used to set the hash to `#main-content`, which no route matches, and the app showed the Home page (the launcher) instead of skipping the header: Tab to the link on any page, Enter, and the person landed on the launcher (on every page; a reload on `#main-content` does the same). Activating it now moves the keyboard focus to `<main id="main-content" tabIndex={-1}>` and leaves the hash alone (`preventDefault()` + `focus()` in `App.tsx`; the page scrolls to `<main>` by itself, below the sticky header by the T170 padding), so the next Tab enters the page's own content. A typed or reloaded `#main-content` still shows the launcher (the route table and its Home fallback are unchanged), and so does a middle-click on the link. `frontendGuidelines.test.mjs` pins the handler, the target, the route table and the fallback.
- **The Progress page of a finished job fits every width (T171)**: a completed job was wider than the page at 768 px in desktop mode (24 px past it with no warning, 112 px with one: the actions row, "Overall Progress" + "Download .zip" + "View Results", was `shrink-0` and could not wrap beside the title) and at 320 px with a warning (38 px past: the Monitor, status and "1 warning" chips sat in a row that could not wrap), and a long unbroken sample name, which is an uploaded file's name, widened every state at every width (1022 px for 87 characters; also inside the completion alert and the unknown-job button). The header block now wraps from 768 px (`md:flex-wrap`: the actions drop under the title when the two do not fit in one row, and stay beside it when they do, which they still do at 1280 px, pixel for pixel), its chips wrap (`flex-wrap`), and the sample name breaks anywhere (`[overflow-wrap:anywhere]`); nothing is hidden or clipped. Where the title and the actions no longer fit in one row (the running job at exactly 768 px with a classic scrollbar, a job with warnings at 1024 px) the actions go under the title, and a phone's status chip goes under the Monitor chip instead of squeezing it onto three lines; everything below the header block only shifts. `frontendGuidelines.test.mjs` (T171) pins the classes and fails any element that is both `flex-wrap` and `shrink-0`.
- **Selected-state colours at 3:1 (T162)**: the border, ring or fill that marks a component as the selected, pressed, viewed, checked or drag-over one was a `cyan-500` (2.43:1 on white, 2.32:1 on the page; or a 1.3-1.6:1 translucent edge) and is now `cyan-700` in light mode and `cyan-500` in dark mode (5.36:1 on white / 6.87:1 on dark-800): the active BGC inspector tab's top bar (it was missing altogether in dark mode: `dark:border-slate-800` overrode it), the selected funnel stage, the viewed Progress step, the assembly-ribbon module (wired to the BGC page's selection by T175, below), the GCF network's class filter, the launcher's drop zone while a file is dragged over it, the About and How-to pills, the selected gene row, the active navigation tab and the chosen isomer button (a `cyan-600` fill, 3.68:1 against its surface, with the same dark label), and the accent of the launcher's and explorer's checkboxes and sliders. Left as they were, with the reason in the code: a checked launcher option's tinted card edge (its native checkbox carries the state) and the GCF network's selected-node halo (the node is also larger, labelled and opens a drawer; an SVG attribute colour, card T174, which also covers the Track canvas's selected gene, whose slate-900 outline is invisible on the dark canvas). Nothing moves: only colours change. `frontendGuidelines.test.mjs` fails a selected-state border, ring or native-input accent under 3:1, and a side border colour that `dark:border-<colour>` overrides in dark mode, with file:line and ratio.
- **Selected-state cues of the SVG figures at 3:1 in both themes (T174)**: the two selected-state cues that were colour attributes, which the T162 scan cannot read, now hold 3:1 on their canvas. The Visualizer track's selected gene was outlined slate-900 (`#0f172a`), 17.9:1 on the white canvas but 1.12:1 on the dark one (`#06090e`), so in dark mode only a faint cyan glow told it from its neighbours; it is `stroke-slate-900 dark:stroke-white` (measured from the render on the demo sample at 1280 px: 1.12 to 19.94:1 in dark mode, 17.85:1 in light mode, unchanged; five role colours). The GCF network's selected-node halo, the active family's glow and circle were cyan-500 (2.32:1 on the light canvas) and are `stroke-cyan-700 dark:stroke-cyan-500` (2.32 to 5.12:1 in light mode, 8.2:1 in dark mode, unchanged); the legend swatch, the minimap's viewport window and the tool-overlap matrix's connector (`cyan-600` / `cyan-400`, the colour of the dots it joins) follow. The SVG export carries the same outline and ring on its white sheet whatever the theme of the page it is taken from. `npm --prefix web test` (`frontendGuidelines.test.mjs`, T174) parses every component and fails a selected-state SVG stroke or fill under 3:1 with file:line and ratio; three separating outlines whose state is carried by another cue are listed with the reason.
- **The assembly ribbon and the domain table share one selected domain (T175)**: on the BGC page's Step 2 tab the ribbon said "Click any module to inspect catalytic specificity" and drew every module as a button with a tab stop, but `VisualizerPage` passed neither `onSelectDomain` nor `selectedDomainId`, so a click or Enter did nothing and the selected style of T162 was drawn by no page (the domain table had no selection either). The page now holds one selected domain id, reset when the BGC changes, and gives it to both `AssemblyRibbon` and `CatalyticDomainTable`: a click, Enter or Space on a module selects it and its table row, and the same on a row selects its module (`aria-current` on both; the selection survives a visit to another tab). The picked row is brought into view, only as far as it needs and below the sticky header (a click on a row that is already visible moves nothing), and the strip of modules scrolls sideways to a module picked in the table, never the page. The selected row's tint measured 1.03:1 (1.11:1 in dark mode), so it also draws a 4 px bar down its left edge in cyan-700 / dark cyan-500 (5.36:1 on white and 7.96:1 on the dark card, read from pixels), an inset shadow that moves nothing; the selected module keeps the T162 border (5.36 / 7.96:1). A module with no domain record (the ribbon has more monomers than `a_domains`: a RiPP core peptide has residues and no A/AT domain) is a plain box labelled "No domain record" instead of a button that does nothing wearing a guessed "A Domain" badge and a `mod_N` locus, and the hint is shown only while a module can be clicked. A key pressed on a row's own "N Alts" button is no longer swallowed by the row's key handler (Enter on it did nothing). Both selection props are required, so a caller that forgets them fails `tsc`; `npm --prefix web test` (`frontendGuidelines.test.mjs`, T175) pins the wiring in the page and in `ChemicalDiscoveryCockpit`, the plain box, the hint, the bar and the reveal, and runs its scan over mutated sources.
- **Unified Typography Scale & Accessible Design Standards**: Built with an explicit 12.33px minimum legibility floor (`calc(11px + 1pt)` / `text-caption`) across all UI components, badges, and SVG charts (with `12px` / `text-nav` dedicated to menu items), maintaining complete dark/light parity, WCAG 2.2 AA contrast compliance, and full keyboard accessibility. Accent text on a light surface is the `-700` shade (cyan, emerald, amber, teal and the rest: `-600` is 3.7:1 on white), a lucide icon keeps `-600` (3:1), and a label drawn on a class, role or tool colour takes its ink (white or slate-950) from `readableTextColor` in `web/src/utils/colorScales.ts`; `npm --prefix web test` computes every colour pair of the class strings from Tailwind's hex table and fails under 4.5:1 for text (3:1 for an icon) in either theme, and the same for the skip link. The keyboard focus ring is cyan-700 on light surfaces (5.36:1 on white) and cyan-400 on dark ones (10.62:1 on dark-900), one `focus` colour token in `web/tailwind.config.js` shared by the ring classes, the global outline and the SVG ring, and the same test fails any ring or focus border under 3:1 on its surface (WCAG 2.2 SC 1.4.11). An element has one focus indicator: the ring, with `focus-visible:outline-none` (Tailwind 3's transparent outline, which forced-colours mode still draws), or the global outline when it declares no ring; the same suite also runs the installed Tailwind engine over the class strings and fails a Tailwind 4-only name (`outline-hidden`, `shadow-xs`, `backdrop-blur-xs`, ...) that the Tailwind 3.4 build draws nothing for.

#### Results & Directory Storage During `funsuite serve` Execution

When running `funsuite serve` and executing the 4-step pipeline via the web interface:

```text
FunSuite-BGC-NP/
├── uploads/                                  # Default staging directory (--upload-dir uploads)
│   └── <sample_name>/                        # Unpacked genome sequences (.gbk, .fasta, .gff3)
├── results/                                  # Default results root directory (funsuite serve results/)
│   └── <sample_name>/                        # Per-sample analysis tree
│       ├── antismash/                        # Step 1: antiSMASH regional GenBanks, JSON, HTML
│       ├── smips/                            # Step 1: proteome, InterProScan TSV, the smips.pl tables, <sample>_smips_anchors.txt, <sample>_smips_runs.json
│       ├── cassis/                           # Step 1: cassis.pl inputs, one upstream output tree per anchor gene, <sample>_cassis_runs.json
│       ├── starfish/                         # Step 1: starfish single-genome run (input/, geneFinder/, funsuite_starfish_run.json)
│       ├── consolidated/                     # Step 1 Consolidated Consensus Dataset
│       │   ├── fungi_bgc_consolidated.json   # ★ Master dataset (Step 1; a web job also embeds Steps 2–4 & SVGs, once, at its end)
│       │   ├── fungi_bgc_consolidated.tsv    # Delimited tabular cluster summary
│       │   ├── predicted_bgcs/ + bigscape/   # Step 1: staged candidates and the BiG-SCAPE 2.0 run (Gene Cluster Family networks)
│       │   ├── corefinder/                   # Step 1: CoreFinder gene roles (upstream pickles + <sample>_corefinder_summary.{tsv,json})
│       │   └── clusters/*.gbk                # Per-BGC standardized GenBank records
│       ├── structures/                       # Step 2: Chemical Structure Prediction
│       │   ├── step2_predictions.json        # Tractability report, A-domains, SMILES
│       │   ├── stachelhaus_nn_predictions.tsv # A/AT-domain substrate specificities with producer and method
│       │   ├── raichu/*.svg                  # Synthesized 2D chemical structure diagrams & pathways
│       │   └── ripp_precursors.json          # Fungal RiPP smORF precursor cleavage hypotheses
│       ├── classification/                   # Step 3: Chemical Classification
│       │   ├── step3_classification.json     # Structured taxonomy report
│       │   ├── chemical_classification.tsv   # BGC-MAC scores, CHAMOIS classes, MIBiG-hit and rule-based class, provenance
│       │   └── chamois/                      # CHAMOIS run: staged input, chamois_predictions.hdf5 (all 539 class probabilities) and its JSON export
│       ├── bioactivity/                      # Step 4: Bioactivity & Properties
│       │   ├── step4_bioactivity.json        # PIKAChU molecular weight, ADMET-AI profile, Deep-PK block, per-field provenance
│       │   └── bioactivity_predictions.tsv   # 17 columns; MW and the ADMET-AI fields when computed, rest N/A; last = structure_completeness
│       └── logs/                             # The job's logs from its first line (T129): run-<timestamp>-<pid>/ (initialization.log, step_*/tool_*.log) and pipeline_execution.log
```

> [!NOTE]
> When a web job's 4-step pipeline finishes, it writes its dataset one last time: `results/<sample_name>/consolidated/fungi_bgc_consolidated.json` is enriched in place with all Step 2–4 payloads and embedded RAIChU SVGs (the job's own dataset: a finished run keeps its Steps 2–4 in that one file, and the ZIP download carries it). **Opening a sample writes nothing (T151).** The Web UI loads the dataset via `/api/results?sample=<sample_name>` to render all tabs seamlessly, and the server merges the Step 2–4 reports into it **in memory** before serving, from `structures/step2_predictions.json`, `classification/step3_classification.json` and `bioactivity/step4_bioactivity.json`: the names the web runner, `funsuite structure` / `classify` / `bioactivity` and the Snakemake rules all write, so a sample produced by the CLI or by Snakemake opens with its Step 2–4 data too (T84), and no file under `results/<sample_name>/` changes when it is opened. Before T151 an open rewrote `fungi_bgc_consolidated.json`, which is the input of Snakemake's Steps 2–4: it became newer than their outputs, and the next `snakemake` run over the same tree would have redone RAIChU, BGC-MAC/BGC-MAP, Step 3 and Step 4. The Step 1 product also keeps its checksum, two concurrent opens no longer race on one file, and a read-only results tree (a shared or archived one) opens like any other. Web runs before T84 wrote `step3_chemical_classifications.json`, `step4_bioactivity_properties.json` and `step4_bioactivity.tsv` instead; those names are not read. A finished older web run keeps showing its data, which is already embedded in its consolidated JSON; for one stopped before the end, rename the two JSON files to the names above. Nothing is merged silently (T116). A Step 2–4 report that **exists** and cannot be merged (unreadable, not JSON, not a list of records) ends the web job `failed`: "Steps 1-4 ran, but their results did not all reach the dataset ...: Step 3 classifications report <path> exists but cannot be merged into the dataset: <reason>" (the dataset file is then left as Step 1 wrote it, never half-merged), and `GET /api/results` answers `500` with the same words instead of serving the step as empty; a report that does not exist is a step that has not run, and is skipped. A consolidated JSON that cannot be read is `500` for that sample and `failed` for a job (before, `404`, "no consolidated results", or a job that ended "completed"). A RAIChU diagram that exists and cannot be read is only a warning (the predicted structure stays in the dataset): a job warning, a server-log `WARNING` when a sample is opened. The job's write is atomic (a temporary file, then a rename), so a concurrent `GET` never reads a cut file, and a write that fails ends the web job `failed`; opening a sample never writes, so it has no save to fail. `GET /api/samples` lists a sample whose consolidated JSON cannot be read with `"unreadable": true` and the reason in `error` (`false` / `null` otherwise), and the web lists it as "Unreadable dataset: <reason>" instead of as a sample without an organism. The server matches `sample` against the exact directory name under the results root and answers 404 for anything else: no prefix or suffix matching and no fallback to the most recently modified run. A web job likewise carries into Steps 2–4 only the consolidated JSON its own Step 1 wrote in `results/<sample_name>/consolidated/`; a failed or missing consolidation ends the job `failed` with the consolidation's message, never with an older or another sample's dataset. No demo dataset ships with the UI (`web/public/data/` is git-ignored), so only genuine pipeline output can ever be displayed; an unknown sample shows an explicit empty state.

### Documentation & Specifications

- **[Step 1 Mining Architecture & Guide](docs/step_01_bgc_mining.md)**: Exhaustive architectural documentation of Step 1 BGC mining, 8 initial mining engines, pre-consolidation MIBiG homology (antiSMASH KnownClusterBlast scoring) & BiG-SCAPE GCF clustering, post-consolidation CoreFinder, FunSuite interval consensus mathematics, and FASTA+GFF3 input processing.
- **[Step 2 Structure Prediction & Guide](docs/step_02_structure_prediction.md)**: Biological foundation of the Tractability Gate, Tier A assembly-line routing (NRPS, T1PKS, Hybrid PKS-NRPS), Stachelhaus-NN A-domain code-matching heuristic, the wrapped upstream MASPR deep-learning A-domain predictor (`--engine maspr` / `funsuite maspr`), and plugin architecture.
- **[Step 3 Chemical Classification & Taxonomy](docs/step_03_chemical_classification.md)**: BGC-MAC biosynthetic class ensemble, CHAMOIS ChemOnt classes from the genes, MIBiG-hit class, the FunSuite rule-based class, and which taxonomy fields are deliberately left `not_computed`.
- **[Step 4 Bioactivity & Properties](docs/step_04_bioactivity_and_properties.md)**: PIKAChU molecular weight, ADMET-AI physicochemical/ADMET profile and the Deep-PK web service's pharmacokinetic and toxicity endpoints of the predicted SMILES; rotatable bonds and the bioactivity fields are `null` (`not_computed`) because no tool produces them.
- **[Data Dictionary](docs/data_dictionary.md)**: Formal specification of every entity, attribute, data type, and validation constraint in `fungi_bgc_consolidated.json`, Step 2 structure predictions, Step 3 chemical classifications, and Step 4 bioactivity predictions.
- **[Data Management Plan (DMP)](docs/data_management_plan.md)**: FAIR data stewardship guidelines, directory standards (`data/raw/`, `data/processed/`, `results/`), and data governance policies.
- **[Remediation task board](docs/remediation/README.md)**: outcome of the 2026-09 tool-integration audit. Several tool integrations described in this README are currently under remediation (see the board's status column before relying on a tool's output); each task is a self-contained file under `docs/remediation/tasks/`.

### Step 2: Chemical Structure Prediction (Tier A Tractability Gate, Stachelhaus-NN, RAIChU & BGC-MAP)

```bash
# Route consolidated BGCs through the Tractability Gate, predict specificities, synthesize SMILES, score BGC-MAP match, and render SVG diagrams (Ensemble mode)
funsuite structure results/GCA_014839625.1

# Select specific prediction engine (ensemble, maspr = upstream MASPR server for every A domain [needs FUNSUITE_MASPR_ENV], antismash, raichu):
funsuite structure results/GCA_014839625.1 --engine ensemble
funsuite structure results/GCA_014839625.1 --engine maspr --maspr-k 5 --maspr-flank 250
funsuite structure results/GCA_014839625.1 --engine antismash
funsuite structure results/GCA_014839625.1 --engine raichu

# Skip RAIChU chemical structure synthesis / SVG rendering:
funsuite structure results/GCA_014839625.1 --skip-raichu

# Skip RiPP precursor discovery and structure synthesis:
funsuite structure results/GCA_014839625.1 --skip-ripp

# Standalone Fungal RiPP precursor hypothesis & 2D linear structure assembly on a regional GenBank:
funsuite ripp results/GCA_014839625.1/antismash/WIWV01000006.1.region001.gbk

# Standalone RiPP mining saving rendered SVGs and JSON output:
funsuite ripp results/GCA_014839625.1/antismash/WIWV01000006.1.region001.gbk \
    --svg-dir results/GCA_014839625.1/structures/raichu \
    -o results/GCA_014839625.1/structures/ripp_prediction.json

# Skip BGC-MAP cross-modal structure matching:
funsuite structure results/GCA_014839625.1 --skip-bgc-map

# Standalone BGC-MAP cross-modal matching score between a BGC and candidate SMILES:
funsuite bgc-map results/GCA_014839625.1/antismash/WIWV01000006.1.region001.gbk "CC([C@H](NC(=O)CNC(=O)[C@@H](N2)Cc1ccccc1)C2=O)C"

# Custom SVG directory for RAIChU pathway and product diagrams:
funsuite structure results/GCA_014839625.1 --svg-dir results/GCA_014839625.1/figures/raichu

# With an external A/AT-domain specificity predictions file (TSV/CSV/JSON):
funsuite structure results/GCA_014839625.1 --maspr-output path/to/external_specificity_predictions.tsv

# MASPR calls combined with the ensemble: standalone `funsuite maspr` (upstream server, one POST /predict per gene)
# writes structures/maspr_predictions.json, which --maspr-output feeds first into any engine (T37):
funsuite maspr results/GCA_014839625.1 --k 5
conda run -n funsuite-raichu funsuite structure results/GCA_014839625.1 --maspr-output results/GCA_014839625.1/structures/maspr_predictions.json
# Install-time assets of MASPR alone (pinned clone + ESM-2 650M prefetch; `funsuite setup` does the same):
funsuite bootstrap-maspr
# Install-time asset of the ensemble's Stachelhaus-NN matcher alone (the sha256-pinned MASPR table, T72):
funsuite setup --tools stachelhaus_nn --skip-snakemake-envs
```

### Step 3: Chemical Classification (BGC-MAC, CHAMOIS, NPClassifier, ClassyFire, MIBiG-hit & rule-based class)

```bash
# BGC-MAC deep learning ensemble, NPClassifier taxonomy of each predicted SMILES (GNPS2 REST service,
# one request per unique SMILES, cached in ~/.funsuite/npclassifier/cache), ClassyFire ChemOnt taxonomy
# of the same SMILES (REST service, RDKit InChIKey lookup cached in ~/.funsuite/classyfire/cache),
# MIBiG-hit and FunSuite rule-based class labels. CHAMOIS is opt-in: it does not run (every chamois
# block stays null, the report says "not requested" and funsuite-chamois is not checked):
funsuite classify results/GCA_014839625.1

# Opt in to CHAMOIS: ChemOnt classes of every region predicted from its genes (upstream chamois predict
# --cds through FUNSUITE_CHAMOIS_ENV; install it with `funsuite setup --tools chamois`). It runs
# locally and sends nothing anywhere; a region shared by several BGCs is predicted once:
funsuite classify results/GCA_014839625.1 --chamois

# CHAMOIS alone besides the offline labels (about 2 s for the 30 regions of GCA_014839625.1):
funsuite classify results/GCA_014839625.1 --chamois --skip-bgc-mac --skip-npclassifier --skip-classyfire

# --skip-chamois no longer exists (off is the default): it exits 2 and names --chamois.

# Skip BGC-MAC deep learning ensemble inference:
funsuite classify results/GCA_014839625.1 --skip-bgc-mac

# Offline host: make no NPClassifier / ClassyFire request (fields stay null, provenance not_computed):
funsuite classify results/GCA_014839625.1 --skip-npclassifier --skip-classyfire

# ClassyFire lookup only (never submit a query: the origin answered HTTP 500 to every submission on
# 2026-09-23), skip the mirror, and a shared cache:
funsuite classify results/GCA_014839625.1 --classyfire-lookup-only --classyfire-mirror "" \
    --classyfire-cache-dir /shared/funsuite/classyfire-cache

# Self-hosted NPClassifier (mwang87/NP-Classifier docker-compose) and tuned rate/cache:
funsuite classify results/GCA_014839625.1 --npclassifier-endpoint http://npclassifier.internal:6541 \
    --npclassifier-rate 4 --npclassifier-cache-dir /shared/funsuite/npclassifier-cache

# Standalone NPClassifier: one SMILES (aspirin -> pathway "Shikimates and Phenylpropanoids") or every
# unique SMILES of a Step 1/2/3 report or a one-SMILES-per-line text file:
funsuite npclassifier --smiles "CC(=O)Oc1ccccc1C(=O)O"
funsuite npclassifier --input results/GCA_014839625.1/structures/step2_predictions.json --output npclassifier_results.json

# Standalone ClassyFire: one SMILES (aspirin -> kingdom "Organic compounds" [CHEMONTID:0000000], direct parent
# "Acylsalicylic acids" [CHEMONTID:0004577]) or every unique SMILES of a report; results and failures in one JSON:
funsuite classyfire --smiles "CC(=O)Oc1ccccc1C(=O)O"
funsuite classyfire --input results/GCA_014839625.1/structures/step2_predictions.json --output classyfire_results.json --lookup-only

# Standalone BGC-MAC 6-class biosynthetic prediction on any regional GenBank:
funsuite bgc-mac results/GCA_014839625.1/antismash/WIWV01000005.1.region001.gbk

# Standalone CHAMOIS on region GenBank files (every record one BGC; results and failures in one JSON,
# the staged input, HDF5 output and its export kept in --workdir):
funsuite chamois results/GCA_014839625.1/antismash/*.region*.gbk --output chamois_results.json --workdir chamois_run

# Ground truth: the same file through upstream's unmodified experiment/predict_new.py (parses its MAC_*.csv):
funsuite bgc-mac results/GCA_014839625.1/antismash/WIWV01000005.1.region001.gbk --upstream-cli

# Input: a sample directory (structures/step2_predictions.json, else the Step 1 consolidated report) or a
# report file. A directory with no report, a file that is not JSON and JSON of another shape exit 2 with a
# one-line message naming the file and `funsuite structure <dir>`; a Step 1 report read without a Step 2
# report beside it logs a WARNING saying what stays null; a report with 0 BGCs says "0 BGCs in <file>:
# nothing to classify" and exits 0 (a genome with no BGC is a result).

# Outputs:
# - results/<sample>/classification/step3_classification.json
# - results/<sample>/classification/chemical_classification.tsv
```

### Step 4: Bioactivity and Properties

```bash
# PIKAChU molecular weight and the ADMET-AI profile (through FUNSUITE_ADMET_AI_ENV). Nothing leaves
# the machine: Deep-PK is opt-in, so every deeppk block stays null and the report says "not requested":
funsuite bioactivity results/GCA_014839625.1

# Opt in to Deep-PK: its 73 pharmacokinetic and toxicity endpoints. This SENDS the unique predicted
# SMILES to the University of Queensland server (biosig.lab.uq.edu.au/deeppk), which deletes stored
# data 7 days after the results are ready; one job, 1-5 min:
funsuite bioactivity results/GCA_014839625.1 --deeppk

# Only the toxicity endpoints, a private cache and a longer job deadline (the --deeppk-* options
# need --deeppk; --skip-deeppk no longer exists, since off is the default):
funsuite bioactivity results/GCA_014839625.1 --deeppk --deeppk-pred-type toxicity \
    --deeppk-cache-dir /scratch/deeppk-cache --deeppk-job-timeout 3600

# Standalone Deep-PK on one SMILES or on any Step 1/2/3 report (JSON to stdout or --output):
funsuite deeppk --smiles "CC(=O)Oc1ccccc1C(=O)O"
funsuite deeppk --input results/GCA_014839625.1/structures/step2_predictions.json \
    --output results/GCA_014839625.1/bioactivity/deeppk_results.json

# Input: a sample directory (classification/step3_classification.json, else the Step 2 or Step 1 report) or a
# report file. A directory with no report, a file that is not JSON and JSON of another shape exit 2 with a
# one-line message naming the file and `funsuite classify <dir>`; a report read while Step 3's is missing
# logs a WARNING; a report with 0 BGCs says "0 BGCs in <file>: nothing to profile" and exits 0.

# Outputs:
# - results/<sample>/bioactivity/step4_bioactivity.json
# - results/<sample>/bioactivity/bioactivity_predictions.tsv
```

### External Tool Bootstrapping

FunSuite can automatically fetch external code repositories and pre-trained weights into `third_party/` or `~/.funsuite/`, or into the directory `FUNSUITE_<TOOL>_DIR` names (see "Where the assets go" under Installation):

```bash
# Pre-download BGC-MAC & BGC-MAP checkpoints and the ESM-2 650M weights + contact-regression head (md5-verified)
funsuite bootstrap-bgc-annotation

# Pre-download CoreFinder (BGC-Finder) source, classifier checkpoint and ESM-2 embedder
funsuite bootstrap-corefinder

# Pre-download f-BGM source & Figshare model/external files
funsuite bootstrap-fbgm

# FunBGCeX has no bootstrap command (T74): nothing to download, its databases ship in the
# pinned wheel; `funsuite setup --tools funbgcex` creates its environment

# Pre-download & configure ICS BGC assets (PF05141.hmm & biosynthetic domain list)
funsuite bootstrap-icsbgc

# Clone the upstream CASSIS & SMIPS repositories (cassis.pl / smips.pl) into third_party/ (or into
# FUNSUITE_CASSIS_CLONE_DIR / FUNSUITE_SMIPS_CLONE_DIR); it creates nothing else
# (InterProScan 6 itself is installed by `funsuite setup` with a container engine, see "CASSIS & SMIPS")
funsuite bootstrap-cassis

# Copy the starfish db/ assets and clone the upstream repository (the binaries come from the
# funsuite-starfish-toolkit env that `funsuite setup` creates, not from here)
funsuite bootstrap-starfish
```

## Step 1 Tools

### antiSMASH 8
antiSMASH 8 (Blin et al., *Nucleic Acids Research*, 2025, 53(W1): W32–W38, DOI: [10.1093/nar/gkaf334](https://doi.org/10.1093/nar/gkaf334)) uses rule-based profile HMMs and ClusterBlast for fungal BGC discovery and comprehensive automated annotation. Beyond detecting core megasynthases, FunSuite-BGC-NP automatically annotates all surrounding cluster genes (tailoring enzymes, transporters, transcription factors), catalytic active sites, MIBiG homology, and smCOGs.

- **Inputs**: Annotated GenBank files (`.gbff`, `.gbk`, `.genbank`) or FASTA (`.fna`, `.fasta`, `.fa`) + GFF3 (`.gff3`, `.gff`) pairs.
- **Outputs**: Complete antiSMASH interactive HTML reports, GenBank region files (`.region*.gbk`) with rich Pfam, smCOG, GO, and MIBiG annotations in `results/antismash/<sample>/`.
- **Environment**: antiSMASH 8.0.4 lives only in `workflow/envs/antismash.yaml` (conda env `funsuite-antismash`); the root environment does not carry it. The wrapper runs that env's `antismash` binary, with its `bin/` first on `PATH`, from any funsuite environment through `FUNSUITE_ANTISMASH_ENV` (stored by `funsuite setup`), and passes `--databases third_party/antismash/databases` (or `FUNSUITE_ANTISMASH_DIR`). The pre-flight probes `nrpys` (the NRPS/PKS predictor) with that env's interpreter. The spec pins python 3.11 because bioconda builds `nrpys` natively only up to 3.11; its python 3.12 builds are noarch packages wrapping the Linux x86-64 wheel. There is no osx-arm64 build, so on Apple silicon `funsuite setup` creates the env for osx-64 and antiSMASH runs under Rosetta 2 (bioconda's osx-64 `nrpys` loads there).
- **Automated Annotation Profiles**:
  - `comprehensive` (**default**): Activates full automated annotation suite:
    - `--clusterhmmer`: HMMER3 Pfam domain annotation of every CDS feature in every detected BGC.
    - `--asf`: Active Site Finder for PKS/NRPS catalytic residues, catalytic triads (KS, AT, TE), and phosphopantetheine binding sites.
    - `--cb-knownclusters`: KnownClusterBlast comparison against the MIBiG database of characterized BGCs.
    - `--cb-subclusters`: SubClusterBlast for precursor and tailoring subclusters.
    - `--cb-general`: General ClusterBlast against antiSMASH database of predicted clusters.
    - `--pfam2go`: Mapping detected Pfam domains to Gene Ontology (GO) terms.
    - `--smcog-trees`: Secondary Metabolism COG classification and FastTree phylogenetic tree inference.
    - `--tigrfam`: TIGRFAM profile search across all cluster genes.
    - `--cc-mibig`: ClusterCompare against MIBiG reference clusters.
  - `standard`: Runs all above annotations except general ClusterBlast (`--cb-general`), saving runtime by skipping the 4.7 GB database search while retaining complete gene, domain, active site, and MIBiG annotations.
  - `minimal`: Bare cluster detection only without automated annotation flags.
- **CLI Options**:
  ```bash
  # Run antiSMASH with default comprehensive annotation. This single-tool command runs
  # antiSMASH only: no consensus merge, and therefore no MIBiG BLAST or BiG-SCAPE either.
  # Use `funsuite mine` or `funsuite consolidate` for those.
  funsuite antismash data/genomes/NC_007194.1 --output-dir results --cpus 8

  # Run with standard profile (faster, full gene/domain/MIBiG annotations, skips general blast)
  funsuite antismash data/genomes/NC_007194.1 --annotation-profile standard

  # Run whole-genome Pfam scanning
  funsuite antismash data/genomes/NC_007194.1 --fullhmmer
  ```

### CoreFinder / BGC-Finder
[BGC-Finder](https://github.com/HUST-NingKang-Lab/BGC-Finder) (Kang et al., *bioRxiv* 2025, DOI: [10.1101/2025.04.29.651206](https://doi.org/10.1101/2025.04.29.651206)) is a context-aware deep learning framework leveraging **ESM-2** protein embeddings and a **RoBERTa** transformer token classifier. In FunSuite Step 1, CoreFinder is an **optional tool (not executed by default)** that runs post-consolidation (after BiG-SCAPE 2 GCF networking) across **all consolidated BGC clusters** (extracted into `results/<sample>/consolidated/clusters/`). When enabled via `--run-corefinder`, it performs deep-learning functional gene role classification (core enzyme vs. tailoring enzyme vs. regulatory vs. transport) and BGC product typing across candidate BGCs identified by any tool (f-BGM, FunBGCeX, antiSMASH, etc.).

- **Inputs**: Sliced consolidated cluster GenBank files (`results/<sample>/consolidated/clusters/*.gbk`, inside the consolidation), annotated GenBank files (`.gbff`, `.gbk`), or antiSMASH region files (`.region*.gbk`). Run on a sample directory, `funsuite corefinder` (and the `corefinder_annotation` rule) annotates the sample's antiSMASH regions, else its whole-genome GenBanks, also when the sample was consolidated: it no longer re-runs the consolidation into `consolidated/` (T105). CoreFinder over the consolidated clusters is `funsuite consolidate <sample> --run-corefinder` (or `funsuite mine --run-corefinder`), which writes its run into `consolidated/corefinder/`.
- **Source, checkpoint & embedder** (installed by `funsuite setup`, never at run time): the upstream source is cloned into `third_party/corefinder/source/` and left untouched; the classifier checkpoint `KangHuggingface/BGC-Finder` (commit `3fd913a`) goes to `third_party/corefinder/model/corefinder_model/`; the ESM-2 embedder `facebook/esm2_t33_650M_UR50D` (commit `08e4846`) that upstream `annotate.py` hard-codes is prefetched into the Hugging Face cache `third_party/corefinder/huggingface/`. Runs set `HF_HOME` to that cache and `HF_HUB_OFFLINE=1`; a missing file is a pre-flight failure (`funsuite setup --check-only` reports `source`, `model` and `esm2`).
- **Pinned runtime, strict loading**: `workflow/envs/corefinder.yaml` pins `transformers==4.41.2`, the upstream freeze (a transformers 5 build renames checkpoint keys and would silently re-initialise weights); `funsuite corefinder` refuses to run with transformers ≥ 5. The wrapper runs upstream `main.py` through `python -m funsuite_bgc_np.corefinder_driver` with the interpreter of `FUNSUITE_COREFINDER_ENV` (`funsuite-corefinder`, whose packages and transformers pin the pre-flight probes; T86), so consolidation in the root environment and the web runner run CoreFinder; unset, the running environment must carry it. The driver loads both checkpoints with `output_loading_info=True` and aborts on any missing, mismatched or unexpected weight (only ESM-2's masked-LM head `lm_head.*`, which `EsmModel` never executes, is tolerated), builds the embedder without its absent pooler (`add_pooling_layer=False`) and resolves ESM-2 at the pinned revision. These are run-time kwargs: the checkout is no longer patched. Verify with the `--verify-checkpoints` command in the installation section.
- **Input cap**: the published classifier has `max_position_embeddings = 128` with relative (`relative_key_query`) position embeddings, so a cluster is scored as at most 128 positions (one CLS row plus one per CDS). Inputs with more than 127 CDS, or with a CDS lacking `/locus_tag` or `/translation`, are rejected before the run with an explicit message; nothing is truncated or split.
- **Gene Role Annotations**:
  - `Core`: Primary megasynthase or catalytic enzyme driving the pathway.
  - `Tailoring`: Auxiliary enzymes (oxidoreductases, methyltransferases, halogenases, glycosyltransferases, etc.) modifying the scaffold.
  - `Regulatory`: Transcription factors and pathway-specific regulators.
  - `Transport`: Efflux pumps and ABC/MFS transporters.
  - `Other`: Structural, housekeeping, or uncharacterized flanking genes.
- **Outputs**:
  - `manifest.tsv`: input GenBank → upstream `<input>_annotations.pkl` (what BGC-Finder writes: `product`, `gene_function`, `gene_name`). A pickle that is unreadable, uses labels outside the upstream vocabulary or has a different number of labels than CDS aborts the run; nothing is padded or defaulted.
  - `<sample>_corefinder_summary.tsv`: one row per CDS with the upstream role (`biosynthetic`, `biosynthetic-additional`, `regulatory`, `transport`, `other`) and the cluster product type. Upstream emits labels only, so there is no confidence score.
  - `<sample>_corefinder_summary.json`: the same per-region data plus provenance: `method: upstream:bgc-finder@<source commit>`, `model_revision`, `esm_revision`, `max_cds_per_input`, and the `run` record (T105: the name and SHA-256 of every GenBank file read, the BGC-Finder commit, classifier revision and directory, ESM-2 revision) that decides whether a completed run is reused. Consolidation copies the label into the CoreFinder `ToolEvidence.method` of `fungi_bgc_consolidated.json` and records `metadata.corefinder` (`status`: `completed` / `skipped` / `failed`, with the error message when the upstream run fails or its summary cannot be read, T114: a truncated summary is `failed`, never `completed` with nothing enriched).
- **CLI Options**:
  ```bash
  # Run CoreFinder on the antiSMASH regions of a sample (results/NC_007194.1/antismash) into results/NC_007194.1/corefinder
  funsuite corefinder results/NC_007194.1 --output-dir results

  # Run CoreFinder directly on input genome GenBank files
  funsuite corefinder data/genomes/NC_007194.1 --output-dir results

  # Run CoreFinder across the consolidated clusters (into results/NC_007194.1/consolidated/corefinder)
  funsuite consolidate results/NC_007194.1 --run-corefinder
  ```

### f-BGM
[f-BGM](https://github.com/bingozhyr/f-BGM) (Zhou et al., *bioRxiv* 2025, *f-BGM enables fungi-specific genome mining in high accuracy and interpretability*, DOI: [10.1101/2025.07.08.662937](https://doi.org/10.1101/2025.07.08.662937)) is a deep learning framework designed specifically for fungal genomes. It leverages a self-attention pretrained model (f-DLC) capturing inter-domain co-occurrence relationships and protein language model embeddings (f-ESM2).

- **Inputs**: a GenBank file (`.gbk`, `.gb`, `.gbff`) or a FASTA (`.fa`, `.fasta`, `.fna`) + GFF (`.gff`, `.gff3`) pair, the suffixes `f-bgm.py` accepts; a `.genbank` file is refused before the run. FunSuite always hands f-BGM a gene annotation, so f-BGM's own AUGUSTUS gene prediction is not used; pygustus is still imported at start-up and needs `AUGUSTUS_CONFIG_PATH` (set by the bioconda `augustus` package, checked by the pre-flight).
- **Environment**: f-BGM's stack (torch, fair-esm, pyhmmer, pygustus, AUGUSTUS, bokeh, plotly) lives only in `workflow/envs/fbgm.yaml` (conda env `funsuite-fbgm`). `f-bgm.py` runs with that env's interpreter, found through `FUNSUITE_FBGM_ENV` (stored by `funsuite setup`) from any funsuite environment; its `bin/` leads `PATH` and `AUGUSTUS_CONFIG_PATH` is set to its `config/`. The pre-flight probes the packages in that interpreter.
- **Source**: `funsuite setup` / `funsuite bootstrap-fbgm` clones [bingozhyr/f-BGM](https://github.com/bingozhyr/f-BGM) into `third_party/fbgm/source/` and checks out the pinned commit `1d5430b`. Two edits are applied there at installation, never at run time: `precheck.py` also accepts the IUPAC ambiguity codes (`n`, `RYSWKMBDHV`) that upstream rejects, and `generate_pfam_annotation.py` reads `TopHits.query` / `str` names of pyhmmer ≥ 0.10.15 as well as the `query_name` / `bytes` of upstream's pinned 0.8.1.
- **Models & Pfam data**: Figshare record [10.6084/m9.figshare.29396423.v1](https://doi.org/10.6084/m9.figshare.29396423.v1): `model.zip` (md5 `845fc143111f71503a3e7e3f8e2cc499`) and `external_file.zip` (md5 `7537632b8fa5d3a6cdee9b37552200e0`), downloaded into `third_party/fbgm/model/` and `third_party/fbgm/external_file/` and linked beside `f-bgm.py`. An archive with another md5 is deleted and nothing is extracted.
- **Pre-flight** (no downloads): clone at `1d5430b` with both edits, the model files (`model/f-BGM/` configs and submodels `0`–`15`), the pressed Pfam-A files and the AUGUSTUS config. Any gap fails before the run with the `funsuite setup` hint.
- **Key Options**:
  - `--pred-score-top-ratio`: Ratio of top-scoring candidate loci retained as putative BGCs (default: `0.01`).
  - `--pred-score-threshold`: Absolute probability score threshold (overrides top-ratio if set).
  - `--n-submodel`: Number of ensemble submodels evaluated (default: `16`).
  - `--cpus`: CPUs for f-BGM's HMMER and AUGUSTUS steps (`--n_thread_hmmer` / `--n_thread_augustus`) and its torch pools (default: every available CPU, T100). `funsuite mine --cpus` and the Snakemake rule's `threads` (`--cores`, or a `fbgm.threads` override) are passed the same way.
  - `--fbgm-script`: Custom path to `f-bgm.py` (it must be a checkout at `1d5430b` with the edits applied and `model/` / `external_file/` beside it).
- **Outputs**: `f-bgm.py` writes every run to `results/<sample>/fbgm/prediction_result/<unix time>/`, and a re-run adds a newer directory. FunSuite reads only the newest one:
  - `putative_BGC.csv`: columns `BGC_id, contig, start, end, #pep, pep_id, putative_core_enzyme, pfam_description, confidence_score (mean), confidence_score (max)` (1-based inclusive coordinates). The parser refuses any other header.
  - `putative_BGC_detail/`: BGC nucleotide FASTA, Pfam JSON, and interactive attention weight HTML visualizers.
  - `putative_BGC.csv` and `putative_BGC_detail` at `results/<sample>/fbgm/` link to the run the wrapper last completed, and `fbgm_manifest.json` records that run: clone commit, Figshare DOI and md5s, run directory, command and parameters. `pfam_description` holds the Pfam names (for example `ketoacyl-synt`) of each member gene.
  - `f-bgm.py` catches its own exceptions and exits 0 (for example "No BGC identified", or a failure after the CSV was written). FunSuite fails the run when the newest run directory has no `putative_BGC.csv` or the output contains an `Exception:` line, and never falls back to an older run.
  - Consolidated evidence carries `method: upstream:f-bgm@<clone commit>` (`upstream:f-bgm@1d5430b`), `score` = `confidence_score (mean)` and `metadata.confidence_score_max`.

### FunBGCeX
[FunBGCeX](https://github.com/ydmatsd/funbgcex) (*Fungal Biosynthetic Gene Cluster eXtractor*, Tang & Matsuda, *Nat. Commun.* 2024, DOI: [10.1038/s41467-024-48771-7](https://doi.org/10.1038/s41467-024-48771-7)) detects biosynthetic proteins and clusters using profile HMMs and DIAMOND alignments against the manually curated [FunBGCs](http://staffweb1.cityu.edu.hk/ymatsuda/funbgcs/funbgcs.html) fungal natural product BGC database.

- **Inputs**: Annotated GenBank file (`.gbff`, `.gbk`, `.genbank`) with CDS features. FunSuite automatically isolates the GenBank file into a clean staging directory to prevent parser collisions.
- **Source**: the `funbgcex==1.0.1` package only, installed in `workflow/envs/funbgcex.yaml` (conda env `funsuite-funbgcex`) by `funbgcex.post-deploy.sh`: PyPI sha256-checked, requirements resolved against the env file, then `pip check`. The env carries upstream's own bounds (biopython ≥ 1.85, < 2; pandas ≥ 2.2.3, < 3; natsort ≥ 8.4, < 9) plus TensorFlow 2.21.0. The DIAMOND databases, HMMs and signal-peptide model ship in the wheel's `funbgcex/data`, so setup downloads nothing else and there is no `funsuite bootstrap-funbgcex` (T74). A `third_party/funbgcex/` clone left by an older setup (an unpinned HEAD newer than 1.0.1) is never run or read and can be deleted.
- **Environment and pre-flight**: `funsuite setup` stores `FUNSUITE_FUNBGCEX_ENV` (the prefix of `funsuite-funbgcex`) in every funsuite environment (T86). When it is set, the launcher runs with that env's interpreter and its `bin/` first on `PATH` (upstream calls `diamond` and `hmmscan` by name), so `funsuite funbgcex`, `funsuite mine` and the web runner run FunBGCeX from the root environment; unset, the running environment must carry it (inside `funsuite-funbgcex` or the `funbgcex_mining` rule env). Before every run, including one that reuses an earlier output, the wrapper requires `diamond`, `hmmscan`, `hmmfetch` and `hmmpress` in that env's `bin/` (on `PATH` when the variable is unset; never both), and, probed in its interpreter, `funbgcex` at exactly 1.0.1 with every requirement it declares satisfied, its other packages and the wheel's data files. Anything missing fails the run, says where it looked and names `funsuite setup --tools funbgcex`.
- **Query check before the run (T117)**: upstream 1.0.1 answers an unknown `-p` name with "does not exist in the database." and then loops on `input("Do you want to check the available protein family names? y/n: ")`, which at a terminal waits for an answer that FunSuite's captured log never shows. The wrapper therefore reads the same `NAME` lines from the installed package (in the FunBGCeX env; the package is not imported and nothing is downloaded) and, for a `pfam` run with a name that is not one of them, raises `ValueError` before anything starts, naming the value and the closest names (`difflib`, case-insensitive) and the `grep '^NAME' <fungalSM.hmm>` that lists all of them; a `pfam` run without `--pfam` and a `target` run without an existing `--fasta` are refused the same way. `funsuite mine` makes the check in its pre-flight, before the tools that run ahead of FunBGCeX. A user-supplied `--funbgcex-script` has its own database, so its names are not checked. Independently of this check, FunBGCeX runs with a closed standard input, so any other question upstream might ask ends in an `EOFError` at once.
- **Execution**: `python -m funsuite_bgc_np.funbgcex_launcher` runs upstream's `funbgcex.main.main()` with runtime guards only: PyArrow is masked (pandas loading it next to TensorFlow's protobuf crashes macOS arm64) and pandas string inference stays off. No upstream file is patched.
- **Search Modes** (`-m, --mode`):
  - `all` (default): Comprehensive genome-wide mining across all known fungal BGC classes.
  - `ripps`: Ribosomally synthesized and post-translationally modified peptides.
  - `target`: Clusters harboring homologues of a query protein FASTA (`-f, --fasta`).
  - `pfam`: Clusters harboring a specific protein family domain (`-p, --pfam`): the name must be one of the `NAME` lines of the package's `data/hmm/fungalSM/fungalSM.hmm` (623 names in 1.0.1, for example `PKS_KS`; the name is case-sensitive).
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
  - Workers: there is no `-w` option. Upstream's `-w` is the number of genomes analysed concurrently and FunSuite stages one GenBank file, so the wrapper always passes `-w 1`. It must: with `-w` > 1 FunBGCeX 1.0.1 (`BGCeXtractorMain`) hands the genomes to `ProcessPoolExecutor.map` without reading the results, so a genome whose analysis raises is dropped silently and the header-only `allBGCs.csv` written afterwards reads as "no BGC found" (`-w 0` analyses nothing at all). With `-w 1` the exception ends the run with a non-zero exit, which fails the FunSuite run (T74; checked on the real 1.0.1 on a truncated GenBank file).
- **Outputs**:
  - `allBGCs.csv`: Cluster boundary coordinates, core enzymes, duplicated proteins, and Pfam domain annotations.
  - `allBGCs.html`: Interactive, searchable HTML browser displaying gene cluster architectures.
  - `all_clusters/`: Individual GenBank files for each extracted cluster.
  - `funbgcex_manifest.json`: FunSuite's run record (`version`, `pinned_version`, `command`, `bgc_count`).
- **Completeness**: a run counts as complete, and is reused, only when `allBGCs.csv` exists and is non-empty; upstream writes it last (header only when no BGC was found), while `all_clusters/` fills earlier. A run that exits without it fails. Before a rerun in an incomplete output directory, the entries upstream and the wrapper write there (`temp/`, `results/`, `all_clusters/`, `data/`, `allBGCs.html`, `allBGCs.csv`, `_staged_gbk/`, `_staged_gbk.log`, the manifest) are removed: upstream merges every `**/BGCs.csv` below the output directory into `allBGCs.csv`, so an interrupted earlier run's per-genome files would otherwise enter the new summary. Other files there are left alone.
- **Unreadable rows (T166)**: a row of `allBGCs.csv` whose `Start position` / `End position` is not an integer, or that is cut short, is not a prediction and is named in `metadata.tool_runs["FunBGCeX"].notes` (and on stderr as `FunBGCeX: ...`), never skipped silently; a file read whole has no note (`docs/step_01_bgc_mining.md` §2.1).
- **Provenance**: consolidated evidence and its `Similar BGC` entry (`funbgcs_similar_bgc`: an entry of the FunBGCs database FunBGCeX ships, `FBGC#####` / `FPROT#####`, not a MIBiG hit, so the MIBiG search still covers the BGC; T134) carry `method: upstream:funbgcex@1.0.1`, read from the manifest; an output without a manifest, or from a user-supplied `--funbgcex-script`, is labelled `upstream:funbgcex@unknown`.

### icsbgc (Fungal_ICSBGCs)
[Fungal_ICSBGCs](https://github.com/gnick18/Fungal_ICSBGCs) (Nickles, Oestereicher, Keller & Drott, *Nucleic Acids Research*, 2023, 51(14):7220–7235, DOI: [10.1093/nar/gkad573](https://doi.org/10.1093/nar/gkad573)) is a purpose-built pipeline for isocyanide synthase (ICS) BGCs.
Isocyanide synthases represent a chemically distinct natural product family (e.g. xanthocillin, trichovirins) whose core catalytic enzyme contains the `PF05141` domain (DIT1_PvcA / isocyanide synthase). **Because antiSMASH does not detect isocyanide synthases as a core rule**, FunSuite reproduces upstream's steps 1–3: the `PF05141` anchor-gene scan, one run of the upstream `cassis.pl` per anchor, and the cluster borders read from its prediction table.

- **Inputs**: Annotated GenBank file (`.gbff`, `.gbk`, `.genbank`) or FASTA (`.fna`, `.fasta`) + GFF3 (`.gff3`, `.gff`) pair.
- **Anchor scan (upstream step 1)**: In-memory PyHMMER profile HMM search of every CDS translation against `PF05141.hmm` at a user-configurable E-value threshold (default: `1e-4`). Provenance: `anchor_method = upstream:pyhmmer-PF05141@<pyhmmer version>`.
- **Cluster boundaries (upstream steps 2–3, T36)**: every anchor is delimited by the real `cassis.pl` (the T32 wrapper, `funsuite_bgc_np.cassis.run_cassis`) with the exact cut-offs of upstream's `GetAnchor_RunCassis.sh` (`--meme 1.0e+005 --fimo 0.00006 --frequency 14 --gap-length 2 --prediction`; not configurable), working in `results/<sample>/icsbgc/boundaries/` (`annotation.tsv`, `genome.fasta`, `PROMOTERS/`, one `<anchor>/` tree, `<sample>_cassis_runs.json`; the directory is deliberately not named `cassis`, so consolidation never reads it as a second CASSIS run). The borders are taken exactly as upstream's `CassisToClusters.py` takes them: the **first row** of `<anchor>/CLUSTER/<anchor>_all_predictions.csv` ("the best hit", the motif with the lowest MEME E-value), `first gene` / `last gene` reduced to the outer gene when two divergent genes share one promoter (`A+B`), and the locus spanning from the first gene's start to the last gene's end of the annotation `cassis.pl` read; anchors whose loci coincide are merged into one locus (`co_anchor_locus_tags`). Such loci carry `boundary_method = upstream:cassis@<clone commit>`, `boundary_motif` / `boundary_motif_score` (that motif's MEME E-value) and `cassis_predictions` (rows of the table). `cassis.pl`'s own results step reports the *most abundant* borders instead, which is what `funsuite cassis` and the `CASSIS` parser use (T33); on the gliotoxin fixture the two rules differ by one gene. Nothing in FunSuite scores a motif, counts a binding site or moves a border.
- **What stays `boundary_method = not_computed`** (the locus is then the anchor CDS alone, `gene_count = 1`, and `boundary_note` says why): `--skip-cassis` (an explicit opt-out; otherwise the CASSIS stack is a pre-flight requirement of this tool, see the readiness table), an anchor that is not a gene ID of the `cassis.pl` annotation (gene features), an anchor for which `cassis.pl` wrote no prediction table or an empty one, and borders lying on different contigs (upstream concatenates the contigs into one pseudo-contig; FunSuite does not).
- **Not reproduced**: upstream step 4 (BiG-SCAPE with `--anchorfile anchor_domainsNEW.txt`); upstream's GFF/FASTA slicing scripts (`GffFilterer.py`, `FastaFilterer.py`) are replaced by the CDS features of the input inside the span. The former in-house MEME/FIMO re-implementation and the intergenic-distance "synteny heuristic" were removed (T19): neither reproduced upstream and the latter invented boundaries.
- **Biosynthetic flags**: every anchor (and co-anchor) CDS carries `/gene_kind="biosynthetic"`, `/gene_functions="biosynthetic (rule-based-clusters) isocyanide: PF05141"` and its own `/sec_met_domain` E-value and bitscore; a flanking gene is tagged `/gene_kind="biosynthetic"` only when a Pfam accession in its input annotation (`db_xref`, `inference`, `sec_met_domain`, ...) appears in upstream's curated `pfam_biosynthetic.txt`; product names are never used.
- **Unreadable summaries (T166)**: a `<sample>_ics_summary.json` / `.tsv` that cannot be read (cut, corrupt, empty) and a record whose `start` / `end` is not an integer are named in `metadata.tool_runs["icsbgc"].notes` (and on stderr as `icsbgc: ...`), so a run whose summary is lost is told apart from one whose scan found no anchor gene (`docs/step_01_bgc_mining.md` §2.1).
- **Standardized Export**: BiG-SCAPE and clinker-compatible GenBank files, with `/anchor_method`, `/boundary_method`, `/boundary_motif` (and `/boundary_note` when a locus was not delimited) on the `region` feature.
- **Key Options**:
  - `--evalue`: E-value threshold for `PF05141` anchor detection (default: `1e-4`, `TOOL_DEFAULTS["icsbgc"]["evalue"]`). `funsuite mine` spells it `--icsbgc-evalue` (T104); the Snakemake key is `icsbgc.evalue`.
  - `--cpus`: `cassis.pl --num-cpus`, parallel MEME/FIMO processes per anchor (default: every available CPU, T100).
  - `--meme-bin-dir`: the `bin/` of the `funsuite-meme` env when `meme`/`fimo` are not on `PATH` (same setting as `FUNSUITE_MEME_DIR`).
  - `--skip-cassis`: anchor scan only (`boundary_method = not_computed`; perl, the CASSIS clone and MEME are then not required). `funsuite mine` spells it `--icsbgc-skip-cassis`; the Snakemake key is `icsbgc.skip_cassis`.
- **Outputs**:
  - `<sample>_<cluster_id>.gbk` / `.fna` / `.gff`: locus GenBank, nucleotide FASTA and GFF3 (every CDS inside the CASSIS span; the anchor CDS alone when the locus was not delimited).
  - `<sample>_ics_summary.tsv` / `.json`: one row per locus with 1-based inclusive coordinates: `anchor_locus_tag`, `anchor_score` / `anchor_evalue` / `anchor_method`, `boundary_start_gene` / `boundary_end_gene` / `boundary_method` / `boundary_motif` / `boundary_motif_score` / `cassis_predictions` / `boundary_note`, `co_anchor_locus_tags`, `gene_count`, `gene_locus_tags` (lists are JSON arrays, comma-joined in the TSV) and `gbk_file`.
  - `boundaries/`: the `cassis.pl` working directory described above (`<anchor>/cassis.log` holds the driver's verbose output).
  - `funsuite_icsbgc_run.json`: the run manifest, written last: the options that produced the loci (`skip_cassis`, the PF05141 `evalue_threshold`, the `cassis.pl` cut-offs or `null`), the summary file names and the loci counted per `boundary_method`.
- **Reuse (T71)**: a later run of the same sample returns the existing output only when its manifest records the same options. Asking for the other mode (with or without `--skip-cassis`, the web toggle) or another `--evalue` reruns the tool after its pre-flight, removing the previous summaries and locus files first; an output written before the manifest existed is always rerun. `boundaries/` is kept, and the `cassis.pl` wrapper reuses its runs there only for the same anchors and cut-offs.
- **Verified on this host (2026-09-23)**: `funsuite icsbgc` with the real `cassis.pl` (clone `aacb854`, perl 5.32.1 from the `cassis.yaml` stack) and a MEME 4.12.0 built from source delimited the xanthocillin anchor `AFUA_5G02660` on *A. fumigatus* Af293 chromosome 5 (`NC_007198.1`, 1,407 genes) in 3 min 36 s with 8 CPUs: 83 predictions, first row motif `+0_-3` (E = 0.36), locus `AFUA_5G02610`–`AFUA_5G02670` (685,654–700,845, 8 genes), `boundary_method = upstream:cassis@aacb854`. There is no container route for `icsbgc` or `cassis` (retired in T103): both run from their conda envs.
- **Consolidation** (`consolidation/parsers/icsbgc.py`): one `icsbgc` evidence per row; `method` is the row's `boundary_method` when `cassis.pl` delimited the locus and the anchor scan's `upstream:pyhmmer-PF05141@<version>` otherwise; `core_genes` = anchor + co-anchors, `all_genes` = `gene_locus_tags`; `metadata` keeps the boundary fields plus `boundary_rule`.

### CASSIS & SMIPS
[CASSIS / SMIPS](https://sbi.hki-jena.de/cassis) (Wolf et al., *Bioinformatics*, 2016, 32(8): 1138–1143, DOI: [10.1093/bioinformatics/btv713](https://doi.org/10.1093/bioinformatics/btv713); GPL-3.0; [lu-p-us/cassis](https://github.com/lu-p-us/cassis), [lu-p-us/smips](https://github.com/lu-p-us/smips)) is a secondary metabolite gene cluster prediction suite for fungal genomes. **SMIPS** (Secondary Metabolites from InterProScan) classifies anchor genes (PKS, NRPS, DMATS and hybrids) from InterProScan domain annotations; **CASSIS** (Cluster Assignment by Islands of Sites) delimits the cluster around one anchor gene from shared promoter motifs found by MEME and located genome-wide by FIMO.

**Status: CASSIS wrapped (T32) and parsed into consolidation (T33); SMIPS wrapped and parsed (T35).** FunSuite previously shipped a Python reimplementation and presented its output as SMIPS and CASSIS: a PyHMMER scan of 18 Pfam-A profiles in place of InterProScan, a consensus k-mer "motif" in place of MEME, plain substring counting in place of FIMO, a syntenic fallback window and a pseudo-score `1 - frequency`. That engine was removed in T18: none of its anchors or clusters were produced by the upstream tools. `funsuite cassis` shells out to the real driver, `funsuite smips` to InterProScan and the real `smips.pl`, and `funsuite consolidate` reads what both report (below).

- **What the wrapper does** (`src/funsuite_bgc_np/cassis.py`): reads the genome (GenBank, or FASTA + GFF3), writes the two upstream inputs into `results/<sample>/cassis/` — the five-column TAB annotation `annotation.tsv` (`gene, contig, start, stop, strand`; `gene` features, or `CDS` when the file has none; 1-based inclusive; one row per gene ID, isoforms merged into their outer span; sorted by contig and position) and the genome multi-FASTA `genome.fasta` — and runs, from that directory and once per anchor gene, `perl third_party/cassis/cassis.pl --annotation annotation.tsv --genome genome.fasta --dir . --anchor <id> --cluster <id> --prediction --meme 1.0e+005 --fimo 0.00006 --frequency 14 --gap-length 2 --num-cpus <n> --verbose`. `cassis.pl` itself extracts the promoters, runs MEME (`-dna -nostatus -mod anr -nmotifs 1 -minw 6 -maxw 12 -revcomp -evt <e>`) around the anchor, FIMO genome-wide, counts binding sites per promoter and delimits the cluster. Nothing in FunSuite scores a motif or computes a border.
- **Anchors are required.** `cassis.pl` predicts the cluster around one anchor gene per run and has no genome-wide mode: pass `--anchor <locus_tag>` (repeatable, comma-separated lists allowed), `--anchors-file` (one ID per line) and/or `--anchors-from-smips` (below), or `cassis.anchors` / `cassis.anchors_file` / `cassis.anchors_from_smips` in `config/config.yaml`; in the web launcher, typed IDs or "the anchors SMIPS lists in this run". A run with CASSIS and no anchor source is refused before any tool runs (`funsuite mine`, the web runner, and Snakemake when the workflow is parsed). Anchors must exist in the annotation (checked before the ~40 min/anchor run) and match the upstream ID rule `[-\w.:]+`. SMIPS supplies them: `results/<sample>/smips/<sample>_smips_anchors.txt` lists the anchor genes of the types the upstream `smips2cassis.pl` forwards to `cassis.pl`; `--anchors-from-smips` (`funsuite mine --cassis-anchors-from-smips`, `cassis.anchors_from_smips: true`, which makes `cassis_mining` wait for `smips_mining`) reads that file for the sample, fails if SMIPS has not run, and fails if it lists no anchor and nothing else was given. The manifest records the files the anchors came from (`anchor_sources`). The icsbgc PF05141 scan (T36) runs `cassis.pl` on its own anchors.
- **Options map one-to-one onto `cassis.pl`** and default to the upstream values: `--gap-length` 0–5 (2), `--frequency` integer percentage 1–99 (14; the legacy fraction `--max-frequency 0.14` is converted and wins when given), `--meme-evalue` (1.0e+005, written as `d.de±ddd`), `--fimo-pvalue` (0.00006, written as a plain decimal), `--cpus` → `--num-cpus`. Runtime upstream: about 40 min per anchor with 2 CPUs.
- **Outputs** (`results/<sample>/cassis/`): `annotation.tsv`, `genome.fasta`, `PROMOTERS/all_promoter_positions.csv` + `all_promoter_sequences.fasta` (written by `cassis.pl`, shared by all anchors), one `<anchor>/` directory per anchor with `cassis.log` (the driver's stdout/stderr) and the upstream `meme/`, `fimo/` and `CLUSTER/<anchor>_all_predictions.csv` trees, and `<sample>_cassis_runs.json` (tool, citation, clone commit with `cassis_commit_error` saying why it is `null` when it could not be read, perl/MEME versions, parameters, and per anchor the exact command, exit code, log and predictions file). A non-zero exit of `cassis.pl` aborts the run with the log tail; an exit 0 without predictions (no motif, contig with fewer than 3 promoters) is recorded as such. A directory is reused only when the manifest records a successful run for every requested anchor with identical options; stale `results/<sample>/cassis/` directories of the removed engine (`<sample>_cassis_summary.tsv/.json`, `<sample>_cassis_cluster_<NNN>.gbk`) have no manifest and are never reused.
- **Parsed by consolidation (T33)** (`consolidation/parsers/cassis.py`, every column pinned to `cassis.pl` clone `aacb854`): for each anchor the parser reads `<anchor>/CLUSTER/<anchor>_all_predictions.csv` (`# motif, motif score, first promoter, last promoter, first gene, last gene, length`: one row per motif that passed the frequency filter; the score is the MEME E-value; the promoter numbers index `PROMOTERS/all_promoter_positions.csv`; a promoter ID reads `A+B` when two divergent genes share it; the length counts promoters) and takes the cluster `cassis.pl` reported from the `CLUSTER/<first>_to_<last>/` directory the driver materialises for its most abundant borders (holding `<motif>/`, or `upstream_border_<motif>/` + `downstream_border_<motif>/`, each with that motif's `bs_per_promoter_fimo.csv`, whose header is sniffed as FIMO or SiTaR). Gene coordinates come from the `annotation.tsv` the wrapper wrote, so the evidence spans the start of `<first>` to the end of `<last>` (1-based inclusive); `core_genes` is the anchor, `all_genes` the genes of the promoter range, `method` is `upstream:cassis@<clone commit>` from the run manifest, `score` is `null` (an E-value is not a confidence) and `metadata` keeps the border motifs and E-values, promoter numbers, the binding sites per promoter inside the cluster and the full prediction table. The consolidated cluster's `cassis_boundaries` is that span. A header-only table (no motif passed the filter) yields no record; a table with rows but no result directory, a promoter table from another run or a missing annotation abort consolidation with a message instead of guessing. Verified on a real run (`tests/fixtures/cassis`: *A. fumigatus* Af293 chromosome 6, anchor `AFUA_6G09660`, 79 predictions → `AFUA_6G09630`–`AFUA_6G09785`, 17 genes, the exact table `cassis.pl` printed). `cassis` stays out of the default `tools.step1` list and locked in the web launcher because anchors are required: run `funsuite cassis <genome dir> --anchor <id>` and then `funsuite consolidate results/<sample> --assembly <genome dir>`.
- **Environments** (created during installation, never at run time): `workflow/envs/cassis.yaml` (`funsuite-cassis`: funsuite + perl ≥ 5.30 with the conda-packaged modules `cassis.pl` imports; `cassis.post-deploy.sh` installs the four CPAN-only ones, `List::AllUtils`, `Roman`, `Sys::CpuAffinity`, `Text::Autoformat`, version-pinned) and `workflow/envs/meme.yaml` (`funsuite-meme`: MEME Suite **4.12.0**, the version the upstream web server ran). MEME is a separate env because `cassis.pl` reads FIMO's `fimo.txt`, which only MEME < 5 writes, and bioconda builds those versions on Python 3.6 / Perl 5.26 (linux-64 only); point `FUNSUITE_MEME_DIR`, `--meme-bin-dir` or `cassis.meme_bin_dir` at its `bin/`. `funsuite setup` stores `FUNSUITE_CASSIS_ENV` (the prefix of `funsuite-cassis`) in every funsuite environment: when it is set, `cassis.pl` runs with that env's perl (its `bin/` first on `PATH`) and nothing else, so the root environment (CLI, web runner, Snakemake gate) runs CASSIS; unset, the `perl` on `PATH` is used. In Snakemake the `cassis_mining` rule uses `cassis.yaml` and reads `meme_bin_dir` from the config.
- **Pre-flight** (`funsuite setup --check-only`, every command, the Snakemake `onstart` block): `cassis` is ready only with `perl` loading all eleven modules, the clone holding `cassis.pl` and `cassis_meme.pl`, and `meme` + `fimo` resolvable; anything missing aborts with the env file that provides it. `funsuite setup` runs in the root env, which holds neither the modules nor MEME: it creates `funsuite-cassis`, `funsuite-icsbgc` (both with their post-deploy script) and `funsuite-meme` (osx-64 under Rosetta 2 on Apple silicon), stores `FUNSUITE_MEME_DIR` and `FUNSUITE_CASSIS_ENV` in every funsuite environment, installs the CASSIS clone in the `cassis` step (which `icsbgc` requires), checks `cassis` from the root env through those variables and `icsbgc` inside `funsuite-icsbgc`. `smips` is ready only with a `perl` that loads the six modules `smips.pl` imports **and compiles the script** (`perl -c`: `smips.pl` uses `keys $hashref`, which perl 5.24 removed, so only perl 5.14–5.22 qualifies, hence `workflow/envs/smips.yaml`), the clone holding `smips.pl`, and InterProScan 6 (T80): the install at release 6.0.2.2, the InterPro 110.0 data directories and member-tool images of the requested databases (everything the pipeline would otherwise download), and Nextflow >= 25.10.4 on a Java its launcher accepts; `--interproscan-tsv` (or `smips.interproscan_tsv`, also at the Snakemake `onstart`) drops the whole InterProScan requirement.

#### SMIPS: the upstream `smips.pl` on InterProScan 6 output (T35, T80)

- **What the wrapper does** (`src/funsuite_bgc_np/cassis.py`, `run_smips`): reads the genome (GenBank, or FASTA + GFF3), writes the proteome to `results/<sample>/smips/proteins.fasta` (one protein per gene ID — `locus_tag`, `gene`, `ID`, `Name` or `protein_id`, the CASSIS rule, so SMIPS anchors are valid `cassis.pl` anchors — from the CDS `/translation` or the translation derived from the sequence; the longest isoform; `*` stripped as `smips.pl` does; pseudo genes skipped) and the CDS outer spans to the five-column `annotation.tsv`, then runs InterProScan 6 offline (`NXF_OFFLINE=true nextflow -log interproscan_nextflow.log run <install>/pipeline/main.nf -profile <engine> -work-dir interproscan_work --input proteins.fasta --datadir <install>/data --interpro 110.0 --skip-interpro-version-check --applications PROSITE-patterns,SUPERFAMILY,Pfam,SMART,NCBIFAM --formats tsv --outdir . --outprefix proteins.fasta --max-workers <n> --no-matches-api`) and `perl third_party/smips/smips.pl proteins.fasta.tsv`. The application list is the one of `smips.pl` line 305 (`PrositePatterns,SuperFamily,PfamA,SMART,TIGRFAM`, the names of InterProScan 5.19–5.33) in the spellings of the InterProScan 6 analyses table (NCBIFAM includes TIGRFAMs); InterProScan 6 matches names case-insensitively and ignores hyphens, underscores and spaces, so an older config's `ProSitePatterns` or `NCBIfam` still resolves. `--formats tsv` only, because the `html` output of that line no longer exists and the upstream README calls it optional; `--interpro 110.0` pins the data release, and `--skip-interpro-version-check` / `--no-matches-api` keep the run off the network (`--precalc-lookup` re-enables the Matches API lookup of precalculated matches); `--cpus` maps to `--max-workers`, the InterProScan 6 docs' equivalent of InterProScan 5 `-cpu`. There is no `-iprlookup`: InterPro entries always come from the data directory. InterProScan 6 writes the same 15 TSV columns as InterProScan 5, without a header; only column 10 changed (the match source instead of `T`), and `smips.pl` reads columns 1, 7, 8, 12 and 13 of 11–15. Nothing in FunSuite assigns a domain or an anchor type.
- **Bring your own InterProScan output.** `--interproscan-tsv <file>` (or `smips.interproscan_tsv`) skips InterProScan and runs `smips.pl` on a TSV computed elsewhere for the same proteins (IDs must be the locus tags; the wrapper drops rows of other proteins and refuses a TSV that matches none). This is the upstream script's own primary input mode and the only one that needs no InterProScan, Nextflow or container engine; TSVs of InterProScan 5 and 6 are both accepted.
- **A container engine that is not running (T144).** `funsuite setup` and `funsuite setup --check-only` tell the three states apart, per engine of Docker, Podman, Apptainer and SingularityCE: *not installed* (`'docker' not found on PATH`: install it, or put it on the `PATH` of the shell that runs `funsuite`), *installed but not answering* (`'docker info' failed: <the daemon's own error>`) and *usable*. For the engine `funsuite setup` recorded in `funsuite_install.json` the message also says that the InterProScan pipeline and data on disk are intact (only the images, which live in the engine, cannot be checked until it answers), that nothing was downloaded, and what to run. macOS: start Docker Desktop (`open -a Docker`) and wait until `docker info` answers; Linux: `sudo systemctl start docker`; Podman: `podman machine start` on macOS, its service on Linux; a `DOCKER_HOST` set in the shell is named, because starting Docker does not help when it points at another daemon. Then rerun `funsuite setup` (installing) or `funsuite setup --check-only --tools smips` (verifying; it downloads nothing). A running engine is never reported as a problem: with Docker answering, the verdict is `smips: ready`.
- **Outputs** (`results/<sample>/smips/`): `proteins.fasta`, `annotation.tsv`, `proteins.fasta.tsv` (InterProScan's TSV, or the filtered copy of the supplied one), `interproscan.log` (stdout/stderr of Nextflow) + `interproscan_nextflow.log` (InterProScan run only; Nextflow's `interproscan_work/` task directories are removed after a successful run and kept after a failed one), `smips.log`, the two upstream tables `proteins.fasta.tsv.anchor_gene_domains.csv` (every anchor-domain hit) and `proteins.fasta.tsv.anchor_genes.csv` (the anchor genes with type, domain arrangement and merged domains), `<sample>_smips_anchors.txt` (the anchors of the types `smips2cassis.pl` forwards to CASSIS: `PKS`, `NRPS`, `DMATS`, `NRPS-like`, `NRPS-like*`, `PKS-like`, `PKS-like*`, `NRPS-PKS hybrid`, `NRPS-PKS hybrid-like*`) and `<sample>_smips_runs.json` (tool, citation, clone commit and the InterProScan pipeline commit, each read from `git` or, where `git` cannot run (the Xcode shim under Rosetta 2 with a minimal PATH), from the clone's own `.git`, and each with a `*_commit_error` that says why when it is `null`, perl version, the InterProScan release, the InterPro data release and the version of each member database, the container engine and Nextflow version, parameters, both commands with exit codes, result counts). A non-zero exit of either program aborts with the log tail; a directory is reused only when the manifest records a successful run with identical options (including the InterProScan and InterPro releases) and the tables are present; stale directories of the removed substitute (`<sample>_smips_summary.tsv/.json`) have no manifest and are never reused.
- **Parsed by consolidation** (`consolidation/parsers/smips.py`, every column pinned to `smips.pl` clone `cfbd7fc`): one single-gene locus per row of `anchor_genes.csv`, spanning the gene's CDS from `annotation.tsv`, `raw_class` the upstream type verbatim (`NRPS-PKS hybrid` → `Hybrid PKS-NRPS`, `DMATS` → `Alkaloid`, `…-like*` → the base class, `KS-only` / `C-only` / `trans-AT` → `Other`), `domains` the merged domains of the row (label, class, positions, InterPro accessions and descriptions), `metadata` the unmerged hits, the arrangement string (`-` distinct, `:` overlapping), `boundary_method: not_computed`, and the manifest's versions; `method` is `upstream:smips@<commit>`, `score` `null`. A directory with tables but no `annotation.tsv`, or an anchor missing from it, aborts consolidation.
- **Environments and InterProScan** (installation time only): `funsuite setup` stores `FUNSUITE_SMIPS_ENV` (the prefix of `funsuite-smips`) in every funsuite environment; when it is set, `smips.pl` runs with that env's perl and InterProScan with its `nextflow`, with `JAVA_HOME` set to the env's openjdk (`lib/jvm`, which conda exports only on activation), so the root environment runs SMIPS; unset, `perl` and `nextflow` come from `PATH`. `workflow/envs/smips.yaml` (`funsuite-smips`: funsuite + conda-forge perl 5.22 with bioconda's perl-5.22 builds of `Bio::SeqIO`, `Text::CSV`, `File::Which`, `IPC::System::Simple`, `Sort::Naturally`, plus **Nextflow 26.04.3** (the release InterProScan 6's own CI tests; the pipeline requires >= 25.10.4) on **openjdk 17** (Nextflow accepts Java 17–26); `smips.post-deploy.sh` installs `Text::Autoformat` from CPAN; solved for linux-64 in a dry run, 2026-09-23, and again with nextflow 26.04.3 + openjdk 17.0.11 on 2026-09-24, 242 packages). **InterProScan 6 itself is installed by `funsuite setup`** (T80, see "Setup" above) into `third_party/interproscan-6.0.2.2/`: the pipeline clone, the InterPro 110.0 data of the five member databases (about 1.9 GB compressed) and the four member-tool images. InterProScan 5 is end of life upstream ("InterProScan 5.78-109.0 is the final release of InterProScan 5. To annotate sequences with future InterPro releases, please upgrade to InterProScan 6"); FunSuite no longer installs or runs it. InterProScan 6 is not tied to linux-64: Nextflow runs wherever Java does, and the member tools run in linux/amd64 images under the host's Docker, Podman, Apptainer or SingularityCE (on Apple silicon, Docker Desktop emulates amd64). Lookup order: `--interproscan` / `smips.interproscan`, then `FUNSUITE_INTERPROSCAN_DIR` (an install made by `funsuite setup`, which also installs into it), then `third_party/interproscan-6.0.2.2/`. In Snakemake the `smips_mining` rule uses `smips.yaml` and no `container:` (InterProScan 6 starts its own containers), and the `onstart` pre-flight exports `smips.interproscan` into `FUNSUITE_INTERPROSCAN_DIR` and verifies SMIPS with `smips.applications`, or without InterProScan when `smips.interproscan_tsv` is set.
- **Verification status.** Verified for real on this macOS/arm64 host with Docker Desktop 29.7.2 (amd64 emulation), 2026-09-24:
  - **`funsuite setup`'s InterProScan step:** it cloned the pinned commit and downloaded the six pinned archives. Four of them were fetched from upstream's Globus mirror because the EBI FTP gave about 0.35 MB/s here; their md5s equal the pins, so they are byte-identical. It then unpacked the data (**8.2 GB on disk**), pulled the four images and wrote the install record.
  - **Pre-flight:** `funsuite setup --check-only` reports `smips: ready` inside an env built from `workflow/envs/smips.yaml`.
  - **End-to-end run:** `funsuite smips data/genomes/NC_007199.1 --cpus 8` ran InterProScan 6 offline on the 1248 proteins of Af293 chromosome 6 in **551–623 s**, with no download task and no network lookup, then `smips.pl` on its TSV. It found 10 anchor genes, including gliP, fmqA/fmqC, fsqF and pyr2.
  - **Fixture:** that run is `tests/fixtures/smips/interproscan6` (README there). Only its manifest, anchors list and README are committed: the TSV, the tables, `annotation.tsv` and the log are not tracked (PROSITE and SMART terms), so the four tests that read them are integration tests that skip on a checkout without them.
  - **What stays unverified:** the Apptainer/Singularity route (images pulled into `containers/` under the file names of Nextflow's `SingularityCache`; there is no Apptainer here), Podman, and native linux-64 runtimes.
  - **The earlier `smips.pl` fixture:** the older `tests/fixtures/smips` (nine proteins on a hand-assembled InterProScan-layout table, plus a synthetic table covering every other anchor type) is still reproduced byte for byte by `tests/test_cassis.py::test_real_smips_pl_reproduces_the_fixture_tables` (one case per fixture directory) wherever a perl < 5.24 with the modules is on `PATH` (or `FUNSUITE_SMIPS_ENV` names one).
  - **Stale InterPro accessions:** the upstream InterPro table of `smips.pl` (44 accessions, 2019) has three entries that no longer exist in InterPro (`IPR020801`, `IPR020842`, `IPR013624`), so current InterProScan releases never emit them.
- **Verification status.** Both env specs solve in a linux-64 dry run (2026-09-23). On this macOS/arm64 host the real `cassis.pl` was run through steps 0–3 (settings, annotation, sequence, promoters) on the generated inputs for `NC_007194.1` (1697 genes → 1267 promoter regions, exit 0) with a Perl env built from `cassis.yaml` + the post-deploy script; `tests/test_cassis.py::test_cassis_pl_accepts_generated_inputs` repeats that check wherever such a perl exists. The full `--prediction` run (MEME and FIMO 4.12.0 compiled from the upstream source tarball, since bioconda's build is linux-64 only) completed on the same host for `NC_007199.1` / anchor `AFUA_6G09660` in under 3 minutes with 8 CPUs; its output is the committed fixture `tests/fixtures/cassis` (README there). On 2026-09-25 `funsuite setup` created the `meme.yaml` env itself on that host, for osx-64 under Rosetta 2 (MEME 4.12.0 build 2 with the `icu=58` pin), and `tests/test_icsbgc.py::test_run_icsbgc_real_cassis_on_a_chromosome` ran the real `cassis.pl` with it on Af293 chromosome 5 in 4 minutes with 8 CPUs: the same xanthocillin locus as with the source build (AFUA_5G02610–AFUA_5G02670, 8 genes, motif `+0_-3`, 83 predictions). Without the pin, `meme` and `fimo` fail to start (`Library not loaded: @rpath/libicui18n.58.dylib`), and the linux-64 build links `libicu*.so.58` the same way.
- **No bundled data**: the real `smips.pl` applies its own InterPro → domain table. The transcribed copy (`src/funsuite_bgc_np/data/cassis/smips_domains.json`, GPL-3.0, read by nothing) was deleted in T65, the former `smips_pfam.hmm` in T18.

### Starfish
[Starfish](https://github.com/egluckthaler/starfish) (Gluck-Thaler & Vogan, *Nucleic Acids Research*, 2024, 52(10): 5496–5513, DOI: [10.1093/nar/gkae327](https://doi.org/10.1093/nar/gkae327); AGPL-3.0) is a modular toolkit for annotating giant eukaryotic mobile elements (**Starships**, typically 20 kb to >500 kb) that mobilise secondary metabolite BGCs as **cargo** across fungal lineages.

**Status: wrapped for one genome (T30), parsed (T31), run for real on Af293 in a linux/amd64 container and on macOS/arm64.** `funsuite starfish` runs the upstream per-genome Gene Finder commands through `subprocess` and records every command in a run manifest. The parser turns that run into candidate-captain records. FunSuite's former Python reimplementation (PyHMMER captain/accessory screening, k-mer direct-repeat search, product-keyword cargo classification) was removed in T17: none of its Starship calls came from starfish. Consolidation copies the captains into the report and gives each BGC its nearest-captain distance (T77). The web (T78) shows them on the dashboard (candidate captains by captain family), in Track 2 of the visualizer and in the BGC inspector's starfish Mobilome tab, labels the distance "FunSuite heuristic: distance only", and shows one "Not computed" empty state wherever an element boundary, DR/TIR, target site, cargo, navis or haplotype would go. `starfish` is an optional engine in the web launcher.

**Scope: one genome.** starfish is a comparative tool. It delimits a Starship by aligning the element's flanks against the same site left *empty* in another genome. The starfish Manual defines an empty/insertion site as "a site that is missing an element in one genome but contains an element in at least 1 other genome", and `starfish insert` never uses the captain's own genome as the comparison. FunSuite analyses one genome per sample and has no comparison genomes, so it runs only the per-genome part of starfish:

| Goal | What FunSuite reports | starfish step |
|---|---|---|
| Find | **Candidate captains**: tyrosine-recombinase (YR) genes that metaeuk predicts and the starfish YR profile HMMs confirm, with coordinates and the `sketch` neighbourhood they fall in | `annotate` → `consolidate` → `sketch` |
| Classify | **Captain family**: the best hit among the 14 profiles of `YRsuperfams.p1-512.hmm` (11 families plus `clade1`–`clade3`), reported by its profile name, or none | the `hmmsearch` step of the upstream tutorial |
| Delimit | **Nothing.** Element boundaries are `null` with `boundary_method: not_computed` | `insert`, `flank` and `summarize` need at least one other genome and are never run |

A single-genome run never produces element boundaries, direct repeats, TIRs, target sites, cargo gene lists, naves, haplotypes or homologous regions, and FunSuite does not approximate them:

- A `sketch` neighbourhood groups candidate captains that lie within `sketch_merge_bp` (default 10 kb) of each other, with the genes between them. It is not an element.
- A candidate captain does not show that an element exists. starfish calls a captain with no element "unaffiliated".
- Each BGC gets the distance and side to the nearest candidate captain on its contig (`mobilome.nearest_captain`), labelled as a FunSuite heuristic (`funsuite-heuristic:captain-proximity`, T77), not a "Starship-linked" verdict. A single-genome run delimits no element, so `mobilome` has no element field (T127).
- No command, flag, config key or web option runs `insert`, `flank`, `summarize`, `extend`, `dereplicate`, `sim`, `group`, `cargo`, the `*-viz` commands, `makeblastdb` or navis clustering, or accepts comparison genomes or a BLAST database. The wrapper refuses to launch any command outside the chain below.

**What runs.** From `results/<sample>/starfish/`, with `{ome}` the genomeID and `{db}` the bundled `db/` directory (command lines from the upstream step-by-step tutorial, wiki commit `1bc06f1`):

```
starfish annotate -T {threads} -x {ome}_tyr -a input/ome2assembly.txt -g input/ome2gff.txt -p {db}/YRsuperfams.p1-512.hmm -P {db}/YRsuperfamRefs.faa -i tyr -o geneFinder/
starfish consolidate -o ./ -g input/{ome}.gff3 -G geneFinder/{ome}_tyr.filt_intersect.gff
starfish sketch -m {sketch_merge_bp} -q geneFinder/{ome}_tyr.filt_intersect.ids -g input/ome2consolidatedGFF.txt -i s -x {ome} -o geneFinder/
hmmsearch --noali --notextw -E 0.001 --max --cpu {threads} --tblout geneFinder/{ome}_tyr_vs_YRsuperfams.out {db}/YRsuperfams.p1-512.hmm geneFinder/{ome}_tyr.filt_intersect.fas
```

- **Inputs** (FunSuite-side formatting only, per the Manual's *Formatting requirements*): the genome folder must hold one genome, either one GenBank file, or one FASTA with an optional GFF3. FASTA/GFF3 files next to a GenBank file are ignored and listed in the manifest; more than one assembly is refused. The genomeID is the sample name without non-alphanumeric characters (`GCF_000002655.1` → `GCF0000026551`). The separator is `_`. Contig and gene names lose `_`, `:`, `;` and `|`, as `starfish format` does (`NC_007194.1` → `GCF0000026551_NC007194.1`, `AFUA_1G00100` → `GCF0000026551_AFUA1G00100`); two names that collide after that are refused. `input/` holds the renamed FASTA, a GFF3 with one `mRNA` line per gene model (outer CDS span, read through `consolidation/genome_io.py`), `ome2assembly.txt`, `ome2gff.txt`, and `contig_map.tsv` / `gene_map.tsv` to map the IDs back. `--noCheck` is never passed, so upstream's format checks run.
- **Which files are used.** `annotate` writes `.filt_intersect.*` only when at least one YR gene overlapped an existing gene model, and `.filt.*` otherwise. The chain uses whichever set exists and fails if neither does. A genome without gene models (a FASTA alone, or a GenBank file without CDS features) runs `annotate` without `-g`, skips `consolidate`, and gives `sketch` annotate's `.filt.gff` (`input/ome2filtGFF.txt`). If `sketch` rejects that file, the run stops and asks for an annotated genome. Zero candidate captains is a valid result: `sketch` and the family `hmmsearch` are then skipped and the manifest says why.
- **Failure detection.** `bin/starfish` runs each subcommand with Perl `system()` and discards its exit status, so a subcommand that dies still exits 0. Each command therefore runs with `check=True`, and each starfish step must also print its closing `[<date>] done` line and leave its outputs, or the run fails with the log tail. `bin/starfish` also re-joins its arguments into a shell command, so an output or database path containing whitespace or shell metacharacters is refused up front.
- **Outputs** under `results/<sample>/starfish/`: `input/`, `geneFinder/` (`<ome>_tyr.<set>.{gff,fas,ids}`, `<ome>.bed`, `<ome>.mat`, `<ome>_tyr_vs_YRsuperfams.out`), `<ome>_tyr.<set>.consolidated.gff`, and `funsuite_starfish_run.json`. The manifest is written last, only after every command succeeded. It records `scope: "single-genome"`, the `element_finder` reason, the genomeID and map files, the argv of every command, skipped steps, the candidate-captain count, and the starfish/metaeuk/HMMER/bedtools versions (`method: upstream:starfish@<version>`). A directory counts as complete only with that manifest, and is reused only when it records the same `sketch_merge_bp`. Command output goes to the run's tool log (`logs/…`), or to `starfish.log` when no reporter is attached. A genome in which MetaEuk predicts no protein similar to the YR reference set (a very small genome or a slice) is a valid answer, not a failure: upstream `annotate` then dies at its `hmmsearch` on the empty FASTA while `bin/starfish` exits 0, and the wrapper, which recognises exactly that state (empty `<prefix>.fas`/`.gff` plus annotate's own hmmsearch error), writes a manifest with `candidate_captains: 0`, every `outputs` entry null, a `warnings` entry naming the cause and `consolidate`/`sketch`/`hmmsearch` under `skipped`; consolidation reads it as no captains. Any other way for `annotate` to die still fails the run.
- **Installation.** `egluckthaler::starfish` 1.1.0 is published for linux-64 only (python 3.8) and pins `metaeuk=6.a5d39d9`, `hmmer=3.3.2` and `bedtools=2.30.0`. It is never added to a FunSuite env (bioconda's `starfish` is an unrelated tool). It lives in its own helper env, `workflow/envs/starfish_toolkit.yaml` (conda env `funsuite-starfish-toolkit`, the package alone), and `FUNSUITE_STARFISH_ENV` names that env's prefix or its `bin/` (T79). `FUNSUITE_STARFISH_DIR` keeps naming the directory of the profile HMMs. On macOS, where the package has no build, `funsuite setup` creates the same env from `workflow/envs/starfish_toolkit_macos.yaml` instead: the package's run requirements as its recipe pins them (osx-64 builds, run under Rosetta 2 on Apple silicon), then `starfish_toolkit_macos.post-deploy.sh` runs the recipe's `build.sh` on the commit the package was built from (`37a0544`): it compiles CNEFinder (`bin/cnef`) with the env's clang and copies `bin/`, `main/`, `aux/`, `db/` and `lib/` into the env. That commit's `main/`, `lib/` and `bin/starfish` are byte-identical to the package's. The build needs the Xcode Command Line Tools (`xcode-select --install`).

  ```bash
  funsuite setup --tools starfish     # creates funsuite-starfish-toolkit (package, or its recipe on macOS), stores FUNSUITE_STARFISH_ENV
  funsuite setup --check-only --tools starfish                    # starfish: ready
  funsuite starfish data/genomes/GCF_000002655.1 --output-dir results --threads 8
  jq '.toolkit, .scope, .element_finder, .candidate_captains' results/GCF_000002655.1/starfish/funsuite_starfish_run.json
  # the Snakemake rule (add "starfish" to tools.step1 so the onstart gate checks it too)
  snakemake results/GCF_000002655.1/starfish --use-conda --cores 8 --configfile config/config.yaml
  ```

  When the variable is set, `funsuite starfish`, `funsuite mine`, `funsuite view` and the `starfish_mining` rule look for `starfish`, `metaeuk`, `hmmsearch` and `bedtools` in that env only. `PATH` is not searched, so no other `hmmsearch` or `bedtools` can replace the package's pins. If one is missing, the pre-flight fails and names the variable. Every chain command and version probe runs with that `bin/` first on `PATH`, because `annotate` calls `metaeuk`, `hmmsearch` and `bedtools` by name and `bin/starfish` runs on the env's `perl` (`#!/usr/bin/env perl`). The manifest's `toolkit` field records the `bin/` used and whether it came from the variable or from `PATH`. The variable is how the rule reaches the toolkit: its adapter rebuilds `PATH` from the rule's own env (`workflow/envs/starfish.yaml`, the funsuite package only) but keeps the `FUNSUITE_*` variables. Without the variable, the four binaries are looked up on `PATH` as before (T30). Putting the toolkit's `bin/` on `PATH` still works for the CLI, but not for the rule.
- **Pre-flight** (`funsuite setup --check-only`, every CLI command, the web runner and the Snakemake `onstart` gate): `starfish` is ready only with `starfish`, `metaeuk`, `hmmsearch` and `bedtools` (what `annotate` checks for, `main/annotate:85`) in `FUNSUITE_STARFISH_ENV` when it is set, else on `PATH`, plus `biopython` and the two assets below. `cnef` (used only by `flank`) and `blastn` (only `insert`/`extend`) are no longer checked. `funsuite setup` installs the assets and, as for MASPR's helper env, reports the missing toolkit as "not configured here" instead of aborting.
- **Assets** (not shipped since T65: they are AGPL-3.0): `funsuite bootstrap-starfish` (a step of `funsuite setup`) clones the upstream repository into `third_party/starfish/` (or `$FUNSUITE_STARFISH_CLONE_DIR`) and copies its `db/` files into `~/.funsuite/starfish/db` (or `$FUNSUITE_STARFISH_DIR/db`). The chain uses only `YRsuperfams.p1-512.hmm` and `YRsuperfamRefs.faa`; their sha256 must be those of clone `37a0544` (`STARFISH_ASSET_SHA256` in `src/funsuite_bgc_np/starfish.py`), in the clone and in the copy, or the step fails. The chain reads `~/.funsuite/starfish` (its `db/`, else the directory itself), or only the directory `FUNSUITE_STARFISH_DIR` names, and a directory without the two assets fails the pre-flight with a message that names the variable (T89). It no longer builds CNEFinder.
- **Verification status.** The chain ran for real on 2026-09-24 through `funsuite starfish`, in a linux/amd64 container (`condaforge/miniforge3`, Ubuntu 24.04) emulated by Rosetta on the macOS/arm64 development machine, with the package installed by the command below: starfish 1.1.0, metaeuk 6.a5d39d9, HMMER 3.3.2, bedtools 2.30.0. On *A. fumigatus* Af293 (`GCF_000002655.1`, 8 contigs, 9,823 gene models) it found 15 candidate captains in 44 s with 8 threads. On the same FASTA without gene models it found the same 15 in 37 s. The outputs are the fixture `tests/fixtures/starfish/` (provenance in its README). That run settled T30's open points. The 1.1.0 package accepts every flag of the chain. `sketch` accepts annotate's `.filt.gff` for a genome without gene models. `starfish version`, `conda-meta/starfish-1.1.0-py38_0.json`, `metaeuk version`, `hmmsearch -h` and `bedtools --version` all report their versions. `hmmsearch` exits 1 on an empty FASTA, which is why the chain skips it at zero captains. The three integration tests of `tests/test_starfish.py` pass in that container. No native Linux host was used. The Snakemake route (T79) was checked on 2026-09-24 in the same kind of container. `workflow/envs/starfish_toolkit.yaml` created the `funsuite-starfish-toolkit` env. With `FUNSUITE_STARFISH_ENV` unset, or pointing at an empty directory, the `onstart` gate stopped the run before any job and printed the messages above. With it set, `snakemake results/GCF_000002655.1/starfish --use-conda --cores 8` built the rule env from `workflow/envs/starfish.yaml` and ran the whole chain in 64 s. It found the same 15 candidate captains, and the manifest records `toolkit.source: FUNSUITE_STARFISH_ENV` and all four binaries from that env. That run needed one change outside T79: Snakemake 9.27 writes its `script:` preamble before `run_mining_tool.py`'s `from __future__ import annotations`, which is then a `SyntaxError` at job start. The line was removed in the scratch copy only, and T82 then removed it from all seven rule scripts. On 2026-09-25 the chain also ran on the macOS/arm64 development machine itself, through the toolkit env `funsuite setup` builds there (`starfish_toolkit_macos.yaml`, osx-64 under Rosetta 2: starfish 1.1.0, metaeuk 6.a5d39d9, HMMER 3.3.2, bedtools 2.30.0, CNEFinder compiled with clang 18). The same command (`funsuite starfish data/genomes/GCF_000002655.1 --threads 8 --sketch-merge-bp 10000`) found the same 15 candidate captains in 49 s. Its `.bed`, `.mat`, `.filt.old2new.ids`, `.filt_intersect.gff` and input maps are byte-identical to the fixture's, the other `annotate` tables differ only in line order (Perl hash order), and the family `hmmsearch` table holds the same 183 hits, with one bit score differing in its last digit (554.1 against 554.2, same E-values). The manifest records `starfish_package: null` there (no conda package record) and takes `method: upstream:starfish@1.1.0` from `starfish version`.
- **Upstream outputs the parser reads (T31)**: `StarfishParser.parse_candidate_captains()` (`consolidation/parsers/starfish.py`) follows the paths in the manifest. It reads `annotate`'s `<ome>_tyr.<set>.ids` and its rename tables `.filt.old2new.ids` / `.filt_intersect.new2overlap.ids` (gene origin), `sketch`'s `<ome>.bed`, the family `hmmsearch --tblout` table, and `input/contig_map.tsv` / `input/gene_map.tsv`. It returns one `RawStarfishCaptain` per `tyr` row of the BED, with:
  - `gene_id`, `contig`, `start`, `end` and `strand`, back in the input's IDs. The `sketch` BED copies the GFF coordinates, so it is 1-based inclusive, unlike UCSC BED.
  - `neighbourhood_id` (`s00001`), and `neighbourhood_start` / `neighbourhood_end` as the span of that neighbourhood's BED rows. This is a sketch neighbourhood, not element boundaries.
  - `gene_origin`: `predicted` for a metaeuk gene, `existing` for an input gene model it was renamed to.
  - `captain_family` with `family_evalue` and `family_bitscore`: the tutorial's `perl | cut | grep | sort -k3,3g | awk` pick, the lowest full-sequence E-value per captain, ties broken as `LC_ALL=C sort` does.
  - `method: upstream:starfish@1.1.0`, and always `boundaries: null`, `boundary_method: not_computed` and `scope: single-genome`.

  The family fields are `null` for a captain without a profile hit at E ≤ 0.001. `parse()` always returns `[]`: starfish calls no BGC. The parser has no element reader, because element records need at least two genomes. The element files of `summarize`, `insert` and `flank` (`.elements.*`, `.insert.*`, `.flank.*`) are never read. A directory holding them without a single-genome manifest makes consolidation fail with "multi-genome starfish element calls are outside FunSuite's single-genome scope". Consolidation copies every record into the report's `starfish_captains` and gives each BGC `mobilome.nearest_captain`: the distance to the nearest captain on its contig (`0` on overlap, else the 1-based gap), and whether the BGC lies on the captain's `3prime` side (downstream, where cargo would lie if an element existed), its `5prime` side, or `overlaps` it. No cutoff, no link (T77, [docs/data_dictionary.md §4](docs/data_dictionary.md#4-sub-entity-mobilomecontext)).

## Step 2 Tools: Chemical Structure Prediction

### Tractability Gate, Stachelhaus-NN, RAIChU Chemoinformatics, RiPP precursor hunter & BGC-MAP
The Tractability Gate evaluates consolidated BGCs and routes collinear assembly-line pathways (NRPS, Type I PKS, and Hybrid PKS-NRPS) as well as fungal RiPP precursor smORF clusters into deterministic chemical monomer assemblies, 2D stereochemically resolved SMILES, vector diagrams, and cross-modal BGC-to-chemical structure match scoring.
- **Inputs**: `results/<sample>/consolidated/fungi_bgc_consolidated.json` and regional GenBank files (`antismash/*.region*.gbk` or `consolidated/clusters/*.gbk`).
- **Engines**:
  - `MASPR` (upstream, `method: upstream:maspr@<commit>`; Adduri et al., *bioRxiv* 2025, DOI: [10.1101/2025.01.13.632878](https://doi.org/10.1101/2025.01.13.632878)): the unmodified `maspr_server.py` (ESM-2 650M embeddings of the ten Stachelhaus residues, `maspr_model.pt`, ranked labels of `substrate_smiles.py`) launched from the `funsuite-maspr` helper env and queried once per gene protein; a domain upstream's `aden_predict` misses in the whole protein is retried on that protein's window around the antiSMASH feature (`--maspr-flank`, default 250, because upstream aligns only a complete ~550 aa adenylation domain). `--engine maspr` relabels every A domain, `funsuite maspr` writes the calls for `--maspr-output`. `confidence` is always `null` because upstream returns a ranking, not probabilities, and a domain upstream declined stays `null` with its message. See the Step 2 guide §4.3.
  - `Stachelhaus-NN` (FunSuite heuristic, `method: funsuite-heuristic:stachelhaus-nn`): nearest-neighbour matching of NRPS A-domain Stachelhaus codes against the 2293-record reference table published with MASPR (`adomain_context_training_data.tsv` at commit `bf975f7`), which `funsuite setup` downloads and sha256-checks into `third_party/stachelhaus_nn/` (exact match, else minimum Hamming distance; the similarity is not a calibrated probability). Until T72 FunSuite shipped only its first 891 rows. It is the ensemble's fallback for A domains antiSMASH left unassigned; see the Step 2 guide §4.2. The reference table is the one published with MASPR; the matcher is FunSuite code and is never credited to MASPR.
  - `antiSMASH Harvester`: Fallback extraction of antiSMASH NRPS/PKS domain annotations (A-domain specificities, Stachelhaus 10-aa codes, and AT-domain acyl-CoA specificities).
  - `Fungal RiPP precursor hunter` (FunSuite heuristic, `method: funsuite-heuristic:ripp-hunter (unbenchmarked)`): six-frame smORF extraction (15–140 aa) plus regex leader/core boundary guesses (MSDIN amatoxins/phallotoxins, dikaritins/ustiloxins, borosins) and a keyword/Pfam **text** scan for tailoring machinery (POPB `PF00326`, DUF3328/UstYa `PF11807`, UstH, lanthipeptide `PF04738`/`PF05147`/`PF13575`, RRE `PF05402`, radical SAM `PF04055`; accessions verified against InterPro). No published RiPP predictor is consulted and nothing is benchmarked, so the family and cleavage values are hypotheses (`ripp_family_hypothesis`, `cleavage_hypothesis`) and are `null` when no motif matches. Its RAIChU product is the **linear** core peptide: no macrocyclisation is inferred. See the Step 2 guide §4.7.
  - `RAIChU` (*Reaction Analysis through Illustrating Chemical Units*; Terlouw et al., *J. Cheminform.* 2024, DOI: [10.1186/s13321-024-00898-x](https://doi.org/10.1186/s13321-024-00898-x), pinned to `raichu==1.0.2`): Draws collinear catalytic domain modules and RiPP core precursors as chemical structures (SMILES) and publication-quality vector diagrams. RAIChU performs only the reactions it is given, and **FunSuite declares no tailoring reaction and no macrocyclisation** (`tailoring_reactions_declared: 0`, `macrocyclisations_declared: 0` in `raichu_details`), because no tool here localises those atoms — what is drawn is the collinear assembly line plus the release RAIChU's own rules support. A module nothing called keeps RAIChU's `**Unknown**` / `WILDCARD` sentinel and is drawn with a wildcard atom: no alanine and no malonyl-CoA is substituted, no thioesterase is injected, and `raichu_details.modules` gives every module's `substrate_source`. **A SMILES with a wildcard atom is a fragment, not a compound** (T113): Step 2 keeps it visible and flags it (`structure_completeness`: `partial`, FunSuite's own check, `funsuite-heuristic:wildcard-atom`), and BGC-MAP, NPClassifier, ClassyFire, the PIKAChU mass, ADMET-AI and Deep-PK are not run on it; each record says why under `metadata.withheld` and the web shows "Withheld" / "Not scored", never a number. Reports written before T113 have no flag: every consumer checks the SMILES itself, so nothing is scored retroactively. See the Step 2 guide §4.4 item 6.
  - `BGC-MAP` (Lu et al., *J. Chem. Inf. Model.* 2026, 66(1): 138–151, DOI: [10.1021/acs.jcim.5c02082](https://doi.org/10.1021/acs.jcim.5c02082); weights Zenodo [10.5281/zenodo.20688675](https://doi.org/10.5281/zenodo.20688675); `method: upstream:bgc-map@zenodo-20688675`): 9-model cross-attention ensemble scoring $P(\text{SMILES} \mid \text{BGC}) \in [0.0, 1.0]$ from ESM-2 650M layer-33 representations and a 138-token SMILES vocabulary. FunSuite runs the **upstream code itself** (T43): the clone's `Bgc(gbk, database="new").get_enzyme_list()` featurisation (an aSDomain replaces its parent CDS), its datasets, collate functions, ensemble loader (strict `load_state_dict`) and predictor, with RDKit canonicalisation as in `predict_new.py`; `funsuite bgc-map --upstream-cli` runs `experiment/predict_new.py` unchanged as the ground truth (`tests/fixtures/bgc_mac/`). A cluster upstream cannot score gets `bgc_map_match_score: null` and a warning in `metadata.bgc_map_warnings`, never a 0.0.
  - `Ensemble`: antiSMASH values when harvested, Stachelhaus-NN for A domains antiSMASH left unassigned, plus the RiPP hunter, RAIChU and BGC-MAP; every value names its single producer (`tool`) and carries a `method` label.
- **Outputs**:
  - `step2_predictions.json`: Structured predictions with tractability tiers, monomer chains, synthesized SMILES, cyclic product SMILES, `bgc_map_match_score`, and SVG paths.
  - Failures are recorded, never only logged at DEBUG (T115): an antiSMASH file that cannot be read, a region RAIChU cannot parse, a failed RAIChU assembly, a diagram that is not drawn and a RiPP search that cannot read its GenBank are listed with their reason in the report's `metadata.step2_warnings` (and counted per stage in `step2_warnings_by_stage`, `raichu_structures_failed`), in the `metadata.step2_warnings` and `raichu_details.error` / `svg_error` of the BGC they concern (still predicted, never dropped), in the job log at WARNING and above the structure in the web view; `funsuite ripp` stops with the reason on an unreadable GenBank. See `docs/step_02_structure_prediction.md` §4.8.
  - `stachelhaus_nn_predictions.tsv`: Tabular report of all detected catalytic domains (A and AT), predicted substrates, Stachelhaus codes, confidence scores, producer (`tool`) and `method`; `N/A` + `not_computed` where no producer made a call.
  - `structures/raichu/*_raichu_pathway.svg`: Visual schematic of multi-modular enzymatic assembly lines.
  - `structures/raichu/*_raichu_product.svg` / `*_ripp_product.svg`: Publication-ready 2D chemical structure diagrams.

## Step 3 Tools: Chemical Classification

### BGC-MAC Attention Ensemble, CHAMOIS, NPClassifier, ClassyFire, MIBiG-hit Class & Rule-Based Class
Step 3 attaches six kinds of class labels per BGC; the two chemical taxonomies of the predicted SMILES come from REST services, CHAMOIS predicts ChemOnt classes from the genes, and none is derived from the consensus class.
- **Inputs**: the Step 2 report `results/<sample>/structures/step2_predictions.json` (or a consolidated report), the Step 1 report `results/<sample>/consolidated/fungi_bgc_consolidated.json` and the antiSMASH region files `results/<sample>/antismash/*.region*.gbk`. BGC-MAC and CHAMOIS read the region each BGC's coordinates fall in (its consolidated record: the region its antiSMASH evidence names, else the region of its scaffold it overlaps most; never a scaffold's first region; T102), recorded in each record's `metadata.region_genbank_file`; a BGC outside every region gets no BGC-MAC or CHAMOIS value and a warning that says why.
- **Labels**:
  - `chamois`: **CHAMOIS** (Larralde & Zeller, *bioRxiv* 2025, DOI: [10.1101/2025.03.13.642868](https://doi.org/10.1101/2025.03.13.642868); https://github.com/zellerlab/CHAMOIS, GPL-3.0-or-later; `method: upstream:chamois@0.2.2`). `src/funsuite_bgc_np/chamois.py` (T51) writes the region GenBank record of every BGC into one file, each renamed to a unique key (CHAMOIS indexes its rows by record name, and antiSMASH gives every region of a contig the contig's name), runs `chamois --no-color predict --cds --input <staged.gbk> --output <out.hdf5>` once from the `bin/` of `FUNSUITE_CHAMOIS_ENV`, and reads the AnnData output with that environment's interpreter. `--cds` makes CHAMOIS take the CDS `/translation`s as genes (its default, Pyrodigal, is a prokaryotic gene finder), so a record with a CDS lacking a `/translation` is not submitted. The block lists every ChemOnt class whose probability is above 0.5 (upstream's own call in `predict` and `render`) with its id, name and probability, plus the record's information content; all 539 probabilities stay in `classification/chamois/chamois_predictions.hdf5`. It is a separate producer from ClassyFire and needs no SMILES; misses (no region file located by the BGC's coordinates, host not ready, failed run) leave it `null` with the reason in `metadata.chamois_warnings` and in the record's `metadata.chamois_error`. **CHAMOIS is opt-in** (decision 15, T101): it runs only with `funsuite classify --chamois`, `step3.chamois.enabled: true` in `config/config.yaml` (default `false`; the `onstart` gate checks `chamois` only then) or the web launcher's *Predict ChemOnt classes from the BGC sequence with CHAMOIS* box (unticked by default; a JSON boolean `chamois` in the start request); it is local and sends nothing anywhere. A report where it did not run says so (`metadata.chamois_skipped: true`, `metadata.chamois_reason: "not requested ..."`, each record's `metadata.chamois_requested: false`) and the web views show "not requested", never a zero. `--skip-chamois` was removed (it exits 2 and names `--chamois`). A region file shared by several BGCs (an antiSMASH region and a FunBGCeX BGC inside it) is staged and predicted once; every BGC of it gets the same prediction.
  - `npclassifier_pathway` / `npclassifier_superclass` / `npclassifier_class`: **NPClassifier** (Kim et al., *J. Nat. Prod.* 2021, DOI: [10.1021/acs.jnatprod.1c00399](https://doi.org/10.1021/acs.jnatprod.1c00399); `method: upstream:npclassifier@<retrieval date>`, the API exposes no version). `NPClassifierClient` (`src/funsuite_bgc_np/npclassifier.py`, T38) sends one `GET https://npclassifier.gnps2.org/classify?smiles=` per unique Step 2 `predicted_structure_smiles` (or to a self-hosted [mwang87/NP-Classifier](https://github.com/mwang87/NP-Classifier)), checks the status and body shape (a `500` HTML page means an unparseable SMILES or an overloaded service), retries a bounded number of times, caches every answer under `~/.funsuite/npclassifier/cache`, and spaces requests at 1/s (GNPS publishes no limit). The fields are the `"; "`-joined `pathway_results` / `superclass_results` / `class_results`; the verbatim answer with `isglycoside` is in `metadata.npclassifier`. A BGC without SMILES, `--skip-npclassifier`, or a service failure leaves them `null` (`not_computed`) with the reason in `metadata.npclassifier_warnings`; nothing is ever derived from the consensus class.
  - `classyfire_kingdom` / `classyfire_superclass` / `classyfire_class` / `classyfire_subclass`: **ClassyFire** (Djoumbou Feunang et al., *J. Cheminform.* 2016, 8:61, DOI: [10.1186/s13321-016-0174-y](https://doi.org/10.1186/s13321-016-0174-y); `method: upstream:classyfire@<classification_version>`, `2.1` today). `ClassyFireClient` (`src/funsuite_bgc_np/classyfire.py`, T39) computes the standard InChIKey of each unique Step 2 SMILES with RDKit, asks `GET https://cfb.fiehnlab.ucdavis.edu/entities/{InChIKey}.json` (Fiehn lab HTTPS mirror), then `GET http://classyfire.wishartlab.com/entities/{InChIKey}.json` (origin; it refuses HTTPS), and, when neither holds the structure, `POST http://classyfire.wishartlab.com/queries.json` (`{label, query_input, query_type: "STRUCTURE"}`) polled through `GET /queries/{id}.json` until `Done` (bounded). The fields are the ChemOnt label names; `metadata.classyfire` keeps every level with its `chemont_id`, the `direct_parent`, intermediate and alternative parents, `molecular_framework`, `substituents`, `classification_version`, the host that answered and whether it came from the on-disk cache (`~/.funsuite/classyfire/cache`, keyed by InChIKey). A BGC without SMILES, `--skip-classyfire`, a SMILES RDKit cannot parse, a structure ClassyFire does not hold (lookup-only mode, or the origin refusing submissions) or a service failure leaves them `null` (`not_computed`) with the reason in `metadata.classyfire_warnings`. The query-submission path follows the published API but is unverified against a live acceptance: on 2026-09-23 the origin answered HTTP 500 to every submission.
  - `mibig_chemical_class`: the Step 1 MIBiG top hit's `cluster_type` copied verbatim (T106): MIBiG's *biosynthetic* class as KnownClusterBlast writes it (`PKS`, `NRPS:Type I`, `terpene`, ...), not a ChemOnt or NPClassifier class. `null` without a MIBiG hit (FunBGCeX's FunBGCs entry is not one: it is kept in `funbgcs_similar_bgc` and never read here); `metadata.mibig_chemical_class_reason` says why.
  - `funsuite_rule_based_class`: FunSuite string rule over the consensus class (`NRP`, `Polyketide`, `Polyketide+NRP`, `Terpene`, `Alkaloid`), labelled `method: funsuite-heuristic:class-rule`.
  - `BGC-MAC` (Lu et al., *J. Chem. Inf. Model.* 2026, 66(1): 138–151, DOI: [10.1021/acs.jcim.5c02082](https://doi.org/10.1021/acs.jcim.5c02082); weights Zenodo [10.5281/zenodo.20688675](https://doi.org/10.5281/zenodo.20688675); `method: upstream:bgc-mac@zenodo-20688675`): 9-model multi-attention ensemble over ESM-2 650M representations giving probabilities for `NRP`, `Other`, `Polyketide`, `RiPP`, `Saccharide`, `Terpene`. FunSuite runs the upstream code itself (featurisation, datasets, collate, strict ensemble loading, predictor; T43), in conda env `funsuite-bgc-mac-map` through one batch-driver process per sample (`FUNSUITE_BGC_MAC_MAP_ENV`, T85), and reproduces upstream's `experiment/predict_new.py` output on the same GenBank file (`tests/fixtures/bgc_mac/`, `funsuite bgc-mac --upstream-cli`). A cluster upstream cannot score (no CDS translation, no region file, parser error) has `bgc_mac_prediction: null`, provenance `not_computed` and a warning in `metadata.bgc_mac_warnings`; no `Other`/0.0 default is ever written.
- **Outputs**:
  - `step3_classification.json`: Enriched classification schema linked to BGC clusters, containing `bgc_mac_prediction` and `bgc_mac_probabilities`.
  - `chemical_classification.tsv`: 18-column tabular summary of the ClassyFire and NPClassifier labels, MIBiG-hit and rule-based classes, BGC-MAC predictions, the CHAMOIS classes (`chamois_classes`) and the `structure_completeness` of the SMILES (T113).

## Step 4 Tools: Bioactivity and Properties

### PIKAChU molecular weight
Step 4 parses each predicted SMILES with PIKAChU (`pikachu-chem`; Terlouw et al., *J. Cheminform.* 2022, DOI: [10.1186/s13321-022-00616-5](https://doi.org/10.1186/s13321-022-00616-5)) and reports its average molecular mass (sum of PIKAChU's `element_to_amu` table over the explicit-hydrogen graph), labelled `upstream:pikachu-chem@<version>`.

### ADMET-AI physicochemical and ADMET profile (T40)
ADMET-AI (Swanson et al., *Bioinformatics* 2024, DOI: [10.1093/bioinformatics/btae416](https://doi.org/10.1093/bioinformatics/btae416); PyPI `admet_ai` 2.0.1) is a set of Chemprop ensembles trained on the Therapeutics Data Commons ADMET datasets whose weights ship inside the wheel (nothing is downloaded). Step 4 writes the unique predicted SMILES to `bioactivity/admet_ai/admet_ai_input.csv`, runs the upstream command `admet_predict --data_path … --save_path … --smiles_column smiles` once per sample and parses `admet_ai_predictions.csv`: its RDKit physicochemical block fills `logp`, `tpsa`, `hbd`, `hba`, `qed` and `lipinski_violations` (`4 - Lipinski`, ADMET-AI counting the rule-of-five conditions satisfied), labelled `upstream:admet-ai@2.0.1`; stereo-centre and PAINS/BRENK/NIH alert counts, ADMET-AI's own molecular weight, the 41 TDC ADMET endpoint predictions and the DrugBank-approved percentiles are kept verbatim in `metadata.admet_ai`. A SMILES RDKit rejects leaves those fields `null` with the reason in `metadata.admet_ai_error`. ADMET-AI's stack (torch ≥ 2.8, chemprop, lightning, PyPI rdkit) lives only in `workflow/envs/admet_ai.yaml` (conda env `funsuite-admet-ai`), where the Snakemake rule and `funsuite bioactivity` run; a missing `admet_predict` is a pre-flight failure, and `--skip-admet-ai` (`step4.admet_ai.enabled: false`) is the only way to run without it. `funsuite admet-ai --smiles …` / `--input <report>` runs the same command standalone.

### Deep-PK pharmacokinetic and toxicity endpoints (T91)
Deep-PK (Myung, de Sá & Ascher, *Nucleic Acids Res.* 2024, 52(W1): W469-W475, DOI: [10.1093/nar/gkae254](https://doi.org/10.1093/nar/gkae254)) predicts 73 endpoints, 64 ADMET and 9 general properties, with graph neural networks. It is published only as a web service (<https://biosig.lab.uq.edu.au/deeppk/>, "free for all users"; no code or weights), so `DeepPKClient` (`src/funsuite_bgc_np/deeppk.py`) only calls it: `funsuite bioactivity` submits the unique predicted SMILES of the sample as one job (`POST https://biosig.lab.uq.edu.au/deeppk/api/predict`, `pred_type=admet`), polls it every 30 s (a `GET` whose form body carries the job id) until the answer or a 30-minute deadline, and stores each molecule's answer in the record's `deeppk` block: per endpoint its category, name, prediction, probability (classification endpoints) and interpretation, verbatim, with `method: upstream:deep-pk@<retrieval date>` (the API exposes no version, unit or task field). **The SMILES leave the machine**; the Deep-PK privacy page says submitted molecules are deleted 7 days after the results are ready. Deep-PK sits beside ADMET-AI: where both predict a property (BBB penetration, hERG, solubility, ...) both values are kept, each with its own provenance, and Deep-PK never fills an ADMET-AI field. Answers are cached under `~/.funsuite/deeppk/cache` by RDKit canonical SMILES, so a molecule is sent once, in a run as well as across runs (T119: two spellings of one molecule in a sample are submitted as the first spelling seen, and both BGCs get the answer; `deeppk.submitted_smiles` names the one that was sent). A molecule the service refuses or cannot process keeps `deeppk: null` with the service's reason in `metadata.deeppk_error` (one bad molecule fails the whole job upstream, so the job's molecules are then re-submitted one at a time to name it); an unreachable service, a persistent HTTP error, a job past its deadline or an answer off the verified shape stops Step 4 with an error, never a silent gap. **Deep-PK is opt-in** (T95, decision 15): nothing is sent unless you pass `funsuite bioactivity --deeppk`, set `deeppk.enabled: true` in `config/config.yaml` (default `false`, and the `onstart` gate checks Deep-PK only then) or tick the launcher's *Predict pharmacokinetics/toxicity with Deep-PK (sends predicted structures to an external server)* box (unticked by default; a JSON boolean `deeppk` in the start request). A report where it did not run says so (`metadata.deeppk.enabled: false`, `reason: "not requested ..."`, each record's `metadata.deeppk_requested: false`) and the web views show "not requested", never a zero. `--skip-deeppk` was removed (it exits 2 and names `--deeppk`). A web job that opted in shows a Deep-PK card in Step 4 and fails loudly if the service is unreachable. `funsuite deeppk --smiles …` / `--input <report>` runs the same client standalone.
- **Not computed**: rotatable bonds (ADMET-AI has no such column), the five bioactivity propensity scores and predicted targets are `null` and declared `not_computed` in `metadata.provenance`. The former ad-hoc formulas (presented as Wildman-Crippen logP, Ertl TPSA and QED), the monomer/class fallbacks and the per-class constant scores were removed in T11 because no upstream tool produced them.
- **Outputs**:
  - `step4_bioactivity.json`: one record per BGC with per-field provenance, the raw ADMET-AI row and the Deep-PK block.
  - `bioactivity_predictions.tsv`: 17 columns; `molecular_weight`, `logp`, `tpsa`, `hbd`, `hba`, `qed` and `lipinski_violations` can hold a value, the rest are `N/A` (and all of them for a partial structure, flagged in the last column, `structure_completeness`).
  - `admet_ai/admet_ai_input.csv`, `admet_ai/admet_ai_predictions.csv`: the upstream input and output.

## Snakemake Workflow (Best-Practice Architecture)

The workflow adheres strictly to the canonical [Snakemake Workflow Template](https://github.com/snakemake-workflows/snakemake-workflow-template) structure and applies idiomatic Python design patterns (Adapter, Strategy, Factory) to ensure full modularity, swappability, and testability.

### Canonical Workflow Execution

Run the workflow from the project root:

```bash
# Check the installation first: every tool is verified where it runs, no job starts, nothing is downloaded
funsuite setup --check-only

# Dry-run execution against default configuration: the plan only, no tool check (see below)
snakemake -n --snakefile workflow/Snakefile --configfile config/config.yaml

# Execution with 4 parallel cores and per-rule isolated Conda environments
snakemake --snakefile workflow/Snakefile --configfile config/config.yaml --cores 4 --use-conda

# Execution with starfish inside its Apptainer image (optional; Linux/HPC hosts with Apptainer)
snakemake --snakefile workflow/Snakefile --configfile config/config.yaml --cores 4 \
  --use-conda --use-apptainer --config use_container=true
```

> **A dry run shows the plan, not the tool check.** Snakemake does not run the `onstart` pre-flight in a dry run (`-n`) or with `--no-hooks`, so `snakemake -n` passes with a tool missing or with every `FUNSUITE_*` variable unset, and a shell that predates `funsuite setup` only finds out in a real run. A dry run does fail on what the workflow verifies when it is parsed: a broken sample sheet, a `containers:` entry it refuses (below), `corefinder` without `antismash`. A real run stops at the pre-flight, before the first job, when a tool of your configuration is not ready. `funsuite setup --check-only` runs the same readiness check (`check_tool_health`) on every tool (`--tools a,b` on some), starts no job and ends with `ACTION NEEDED` when this shell lacks the variables setup stored (`conda deactivate && conda activate funsuite-bgc-np`): run it from the shell that will run Snakemake.

> **Backward Compatibility**: Invocations using `snakemake -n` or `snakemake -s Snakefile` continue to work transparently via the root delegate wrapper. Snakemake restores the default target after an `include:`, so the root `Snakefile` declares its own `rule root_all` (`default_target: True`) with the same targets as `rule all` in `workflow/Snakefile`; both entry points therefore list the same jobs.

### Sample sheet (`config/samples.tsv`)

The workflow runs the samples listed in the tab-separated sheet that `samples:` names (default `config/samples.tsv`). That file is your own list and is git-ignored (`*.tsv`), so a fresh clone has none: copy the tracked example and edit it.

```bash
cp config/samples.example.tsv config/samples.tsv   # then replace the example rows with your genomes
```

The columns are `sample_id` and `path` (required), `format` (`genbank` or `fasta_gff`; the workflow does not read it) and the optional `organism`, `strain`, `taxonomy` and `tax_id` (see [`config/README.md`](config/README.md)). A `path` is a GenBank file or a folder holding the genome, relative to the directory Snakemake runs in (the project root).

The sheet is checked when the workflow is parsed, `snakemake -n` included, and the line it logs says what will run:

```text
Samples (2): GCF_000002655.1, NC_007194.1 (from config/samples.tsv)
```

- A sheet that exists but cannot be used stops the workflow before any job, naming the file and the problem: unreadable, empty, no `sample_id` or `path` column, a row without a `sample_id` or a `path`, a `sample_id` listed twice, or a `path` that does not exist. It never falls back to `data/genomes/`, neither to discover every folder nor to read `data/genomes/<sample_id>` in place of a missing `path`.
- With no file at that path at all, every folder under `data/genomes/` is a sample, and the log line says so, for example `No sample sheet at config/samples.tsv: processing every genome folder under data/genomes/: a, b, c`. A genome folder that you do not want to run needs a sheet that leaves it out.

### Container for starfish (`use_container`)

The `starfish_mining` rule can run inside an Apptainer image on a Linux/HPC host. It no longer needs one: `funsuite setup` builds its conda environment on Linux and on macOS alike (the starfish toolkit from its recipe; see "macOS" under Quick Start), and without `use_container` the rule runs on that. **Only starfish has an image.** `cassis_mining` and `icsbgc_mining` always run from their conda envs (`funsuite-cassis`, `funsuite-icsbgc`, `funsuite-meme`) on Linux and on macOS: their container route was retired in T103 (board decision 18), because the published `gnick18/cassis2` image lacks every Perl module `cassis.pl` imports and ships MEME 4.11.2 without conda, and `containers.cassis` / `containers.icsbgc` are refused when the workflow is parsed (below). `smips_mining` has no image either (T80): InterProScan 6 is a Nextflow pipeline that starts every member tool in its own container, so the rule runs on its conda env and drives the host's container engine; the former `interproscan.def` (InterProScan 5.78-109.0) and the T76 route were removed.

| Rule | Tool | Upstream image | Image definition |
| --- | --- | --- | --- |
| `starfish_mining` | starfish | `egluckthaler::starfish` is published for `linux-64` only (1.0.0–1.1.0, all py3.8), which is what the image installs | `workflow/containers/starfish.def` (adapted from the upstream `third_party/starfish/apptainer/starfish.def`, pinned to 1.1.0) |

Switching the container on is a config toggle, off by default:

```yaml
use_container: true            # attaches the image below to starfish_mining
containers:
  starfish: "containers/starfish.sif"
```

Build the image **during installation**, never during a run (AGENTS.md mandatory rule):

```bash
apptainer build containers/starfish.sif      workflow/containers/starfish.def
```

`containers/` is git-ignored; the definition in `workflow/containers/` is tracked. While `starfish` is listed in `tools.step1`, the workflow stops when it is parsed (so `snakemake -n` reports it too) if its `containers:` entry is missing, is a URI such as `docker://…` (Snakemake would pull it when the run starts, before any pre-flight), or names a `.sif` that does not exist; each message names the entry and its `apptainer build` command. An empty entry is an explicit "no container for this rule". A `containers.cassis` or `containers.icsbgc` entry stops the workflow at parse time with or without `use_container`, naming the key and the conda envs the two rules run in: delete it.

Run with `--use-apptainer` (add `--use-conda` so the rule's conda env — and with it the `funsuite` package — is created inside the image; that requires conda in the image, which `starfish.def` provides):

```bash
snakemake --snakefile workflow/Snakefile --configfile config/config.yaml --cores 4 \
  --use-conda --use-apptainer --config use_container=true
```

**Pre-flight inside the image (T81).** With `use_container: true` the `onstart` gate splits the check of `starfish` in two. On the host it verifies what the job reads from the host: the assets (`YRsuperfams.p1-512.hmm` / `YRsuperfamRefs.faa`) and the packages of the environment Snakemake runs in. Inside the image it verifies the programs, by running the local `.sif` once as Snakemake runs the job (`apptainer exec --home <workdir> <--apptainer-args> <image> sh -c <probe>`, or `singularity` when that is the engine on `PATH`), with the environment the job inherits, under a fixed 120 s limit:

| Tool | Required inside the image |
| --- | --- |
| `starfish` | `starfish`, `metaeuk`, `hmmsearch`, `bedtools` in the `bin/` of `$FUNSUITE_STARFISH_ENV`, which the image must export (`starfish.def` sets `/opt/conda/envs/starfish`): the rule's adapter rebuilds `PATH`, so the toolkit is not looked up there |

Nothing is pulled or built at this stage. A host without `apptainer` or `singularity`, a probe that cannot start the image, or a missing program stops the run before any job, naming the image and its build command; the host's own toolkit is never checked in its place. `use_container: true` without `--use-apptainer` stops the run as well, because Snakemake would then ignore the `container:` directive and run the rule on the host. A containerized job inherits the launching shell's `FUNSUITE_*` variables, which `funsuite setup` stores for the host's own environments; the image replaces `FUNSUITE_STARFISH_ENV` in its `%environment` (Apptainer lets it override a host variable of the same name, while an `unset` there does not stop the host value), as `starfish.def` does.

> **Verification status.** The development host is macOS/arm64 without Apptainer. On 2026-09-29 the gate ran with Apptainer 1.5.4 and Snakemake 9.27.0 inside a privileged Docker `linux/amd64` container (conda-forge `apptainer`), against trivial stand-in images (`busybox` plus four stub executables under `/opt/tk/bin` and the `%environment` of `starfish.def`): with a leaked host `FUNSUITE_STARFISH_ENV` and no toolkit on the host, a stand-in carrying the four binaries passed and Snakemake started the job in it (the stand-in has no `bash`, so that job itself failed); one without `metaeuk` stopped the run naming the image and the binary; a `docker://` entry and a missing `.sif` stopped even `snakemake -n` at parse time, with nothing pulled; the same run without `--use-apptainer` stopped in `onstart`. **Unverified pending a Linux/HPC host with Apptainer**: building `starfish.def` (it has not been built anywhere) and a gated run against the image it produces. `cassis` and `starfish` stay out of the default `tools.step1` list (`cassis` needs anchor genes, `starfish` the toolkit env or its image); `icsbgc` is in it and runs from its conda env whatever `use_container` says.

### Rule wiring: envs, DAG and adapter subprocesses

- **Every rule declares `conda:`.** Mining rules use their tool env (`workflow/envs/<tool>.yaml`), `mibig_blast` uses `workflow/envs/mibig_blast.yaml` (DIAMOND), `step2_structure_prediction` uses `workflow/envs/raichu.yaml` (RAIChU is imported in-process; extra `structure`; BGC-MAP runs in `funsuite-bgc-mac-map` through `FUNSUITE_BGC_MAC_MAP_ENV`), `step3_chemical_classification` uses `workflow/envs/bgc_mac_map.yaml` (extras `ml,bgcmac`), `step4_bioactivity_and_properties` uses `workflow/envs/admet_ai.yaml` (the upstream `admet_predict` command must be on PATH; extra `structure` for PIKAChU), and `bgc_consolidation` references the root environment by name (`conda: "funsuite-bgc-np"`, created from `environment.yml`) because its strategy runs the `funsuite consolidate` command (the script imports no package code, T96). A root-level env file cannot carry the `-e ../..` line that Snakemake's copy into `.snakemake/conda/` resolves, hence the name: that environment must already exist when `snakemake --use-conda` runs, which the `onstart` pre-flight requires anyway. Every `workflow/envs/*.yaml` installs the `funsuite` package from the repository root (`pip: -e ../..[<extras>]`, see [Optional dependency groups](#optional-dependency-groups-extras)), so `funsuite <tool>` resolves inside the rule's env; `tests/test_workflow_patterns.py` checks the extras each env declares against the rules that use it and that `environment.yml` stays the only root spec and carries no third-party tool (no antiSMASH, BiG-SCAPE, DIAMOND, HMMER, AUGUSTUS, bokeh, plotly, raichu, funbgcex, tensorflow, transformers, admet-ai, nor BGC-MAC/BGC-MAP's torch, fair-esm, tensorboard or gradnorm-pytorch).
- **Step 1 DAG.** `corefinder_annotation`, `mibig_blast` and `bigscape_clustering` consume the active mining directories (`get_primary_mining_dirs` in `workflow/rules/common.smk`). `bgc_consolidation` consumes those plus `results/{sample}/corefinder`, `mibig_blast` and `bigscape` when they are enabled (`get_sample_mining_dirs`), so annotation and GCF clustering always run before consolidation. `bgc_consolidation` only reads `mibig_blast/`, reusing its summary when it records the same search, and writes its own MIBiG summary under `consolidated/` (T98). It reads `corefinder/` only as gene roles (annotations that add no candidate BGC, and only while the run record matches the current antiSMASH regions), and `bigscape_clustering` reads the GenBank files of the mining directories it declares only (`funsuite bigscape --only`, T133; each distinct file once), so its input is the same before and after a consolidation (T108) and a leftover directory of a tool no longer in `tools.step1` is not read. `bgc_consolidation` reads the directories it declares the same way: its script passes their names to `funsuite consolidate --only` (T146), so a leftover `icsbgc/` is not consolidated as a current result, and `mibig_blast` passes the mining directories it declares to `funsuite mibig-blast --only` (T148), so the leftover is not searched against MIBiG either and its summary is the search consolidation would make (consolidation reuses it), while `funsuite consolidate <dir>`, `funsuite mine` and the web runner, which pass no `--only`, read every tool directory present. It runs the Step 1 strategy named by `consolidation.strategy` (`consensus`, the only one registered; an unknown name stops the workflow when it is parsed), resolved through `StrategyFactory` like `step2.engine`, `step3.method` and `step4.model` for Steps 2-4: `ConsensusMiningStrategy` runs `funsuite consolidate` with every option the rule holds (thresholds, skip switches, BiG-SCAPE and MIBiG settings, sample metadata, `--cpus`, `--timeout-min`), while `funsuite consolidate`, `funsuite mine` and the web runner keep calling `consolidate_sample` in-process (T96); the same run, reproduced with `python workflow/scripts/run_consolidation.py results/<sample> --strategy consensus`, is byte-identical to the previous in-process rule apart from timestamps, paths and BiG-SCAPE's own family numbering. `bgc_consolidation` honours `consolidation.mem_mb` and `consolidation.time_min` (defaults 8000, 60) and the optional `consolidation.threads` override; its `threads` are the cores of the BiG-SCAPE run, the DIAMOND threads of the MIBiG search and the thread pools of CoreFinder made inside it (T88, T100).
- **Every available core by default (T100).** No rule carries a thread number: a rule's `threads` is `workflow.cores`, the cores Snakemake was given, so `snakemake --cores 8` runs every heavy rule on 8 and `--cores all` on every core of the host; cap a run with `--cores N`. The only rule that does not take them all is `funbgcex_mining`, which reserves one core (FunBGCeX analyses one genome per process, `-w 1`, T74, and upstream pins its TensorFlow model to one thread). A `threads:` key under a tool's section of `config/config.yaml` is an optional override of that rule (absent by default; it is how rules are made to run side by side, or how a cluster job gets a node's cores). The same default holds for every `funsuite` command (`--cpus`, `--threads` for `starfish`), for a web job (the launcher's slider goes up to the server's CPU count, `GET /api/health` `cpus`) and for the library functions (`cpus=None`); it is defined once, in `available_cpus()` (`src/funsuite_bgc_np/defaults.py`), and a test fails on any new thread-count literal. **Memory is the trade-off**: more threads do not raise a job's peak, but jobs that run side by side add up, so give Snakemake the host's memory (`--resources mem_mb=<RAM in MB>`; each rule declares its `mem_mb`; `step3.mem_mb` and `step2.mem_mb` are the measured BGC-MAC/BGC-MAP peaks, which the driver bounds by limiting the memory of each ESM-2 batch, `FUNSUITE_BGC_MAC_MAP_ESM_MB`, T112) and see `config/README.md`, "Threads", for the measured peaks. Results do not change with the thread count (compared at 1 and at the default count in `config/README.md`).
- **Two rules side by side (T100).** With `--cores 10` the default tool list gives f-BGM all ten cores, so FunBGCeX, which needs one, cannot start while f-BGM runs. `threads: 9` under `fbgm:` in `config/config.yaml` (or in a copy passed with `--configfile`) leaves it the tenth: `snakemake -n -p --cores 10 --snakefile workflow/Snakefile --configfile config/config.yaml` then prints `threads: 9` for `fbgm_mining` (`threads: 10` without the key) and no `threads:` line for `funbgcex_mining`, which Snakemake omits when it is 1. Add `--resources mem_mb=24000` (your host's RAM in MB, less what the system needs) to the real run: the two rules declare `mem_mb: 8000` each in `config.yaml`, so 16000 or more lets both start together and less makes Snakemake run them one after the other. Every other rule still takes all ten threads, so only these two overlap; the worked example is in `config/README.md`, "Threads".
- **Threads reach the tool.** Snakemake's `threads` become each tool's own CPU option: antiSMASH `--cpus`, f-BGM `--n_thread_hmmer`/`--n_thread_augustus`, `cassis.pl --num-cpus` (CASSIS and icsBGC), InterProScan `--max-workers`, starfish `annotate -T` and `hmmsearch --cpu`, DIAMOND `--threads`, BiG-SCAPE `--cores` (in `bigscape_clustering` and inside `bgc_consolidation`), CHAMOIS `--jobs`. The torch-based tools have no such option, so the count sets their thread pools instead: `OMP_NUM_THREADS`, `MKL_NUM_THREADS`, `OPENBLAS_NUM_THREADS` (and the Accelerate and NumExpr variables) of the tool's process are set to it before the libraries load, and the BGC-MAC/BGC-MAP driver also calls `torch.set_num_threads`; that covers f-BGM, CoreFinder, BGC-MAP (Step 2), MASPR, BGC-MAC (Step 3) and ADMET-AI (Step 4). FunBGCeX (always `-w 1`, T74) takes no count; RAIChU and the Stachelhaus-NN matcher are single-threaded Python. `funsuite mine --cpus`, `funsuite structure|classify|bioactivity --cpus` and the web job's CPU setting reach the same options, the consolidation searches included. The per-tool table is in `config/README.md`.
- **Every tool run has a time limit (T88).** `timeouts.<tool>` in `config/config.yaml` (minutes; defaults in `src/funsuite_bgc_np/defaults.py`, `TOOL_TIMEOUTS_MIN`) is passed to the `funsuite` command as `--timeout-min` and stops the job past it. Commands run in their own process group, so a stopped tool takes its workers with it (SIGTERM, SIGKILL after a grace period), and the job fails naming the tool, the limit and the key to raise; see `config/README.md` for what each key covers. `funsuite mine --timeout-min N` (T117) gives each Step 1 tool run and each consolidation search N minutes, and has no `timeouts.` key (Snakemake and the web runner bound each tool by its own key). Version probes, the probes of another interpreter and the health checks (`funsuite setup --check-only`, the pre-flight of a web run) have fixed limits (120 s and 600 s); the interpreter probes and the health checks run in their own process group too. Every child process starts with a closed standard input (`/dev/null`; `run_process` and `PipelineReporter.run_command` in `src/funsuite_bgc_np/reporting.py`), so a tool that asks a question on the terminal meets end-of-file at once instead of waiting for an answer its captured log never shows (FunBGCeX's protein-family prompt was the case that made it visible). `tests/test_workflow_patterns.py` fails on a new `subprocess` call without a limit and on a new `Popen` in `src/` that does not say what its input is.
- **Run logs beside the rule log (T129).** Every adapter and strategy passes `--log-dir <directory of the rule's log>` (`logs/<sample>/`) to the `funsuite` command it runs (`log_dir_options` in `workflow/scripts/adapters/base.py`, added to the command by each adapter and by `run_step_command` for the strategies), so the command's `run-<timestamp>-<pid>/` log directory is made next to `logs/<sample>/<rule>.log` and not in Snakemake's working directory; `tests/test_workflow_patterns.py` runs every registered adapter and strategy and fails for a command line without it. The `onstart` gate makes no run directory (it only verifies). See *Where the run logs go*.
- **Adapter subprocesses run in the rule's environment only.** `ToolAdapter._execute_command` (`workflow/scripts/adapters/base.py`) builds the subprocess environment from the activated prefix (`CONDA_PREFIX`, else `sys.prefix`): `PATH` is `<prefix>/bin` followed by the system directories, the launching shell's `PATH` is never merged, and `PYTHONPATH`/`PYTHONHOME` are dropped. A binary missing from that environment aborts with `binary '<name>' is not present in environment '<env>'` instead of being picked up from another environment; nothing is downloaded at run time. Other variables, including the `FUNSUITE_*` overrides, are kept. A tool whose runtime lives in a helper env is reached that way: `FUNSUITE_MEME_DIR` (CASSIS), `FUNSUITE_MASPR_ENV` (MASPR) and `FUNSUITE_STARFISH_ENV` (starfish, T79).
- **Rule scripts run behind Snakemake's preamble.** `script:` writes its preamble above the script source, so no `workflow/scripts/run_*.py` may start with `from __future__ import ...` (a `SyntaxError` at job start that `snakemake -n` never shows), and the wiring test compiles every `script:` target with a statement prepended (T82).
- **Wiring test.** `tests/test_workflow_patterns.py` checks that every rule's `script:` and `conda:` file exists, that every `tool_name=` / `get_adapter(...)` is registered in `ToolAdapterFactory`, that the annotation rules do not depend on their own output, and that the consolidation strategy emits only flags that `funsuite consolidate`'s real parser accepts, each option once and with the configured value (an empty config passes just the mandatory arguments, so the command's own defaults apply; the package's `consolidate_sample` names every option and has no `**kwargs`, so an unknown keyword there is a `TypeError`), that `consolidation.strategy` names a registered strategy in both shipped configs and that an unknown name stops the workflow when it is parsed.

### Integration Test Suite

Verify the pipeline on the minimal synthetic test dataset:

```bash
snakemake -n --snakefile workflow/Snakefile --configfile .tests/integration/config/config.yaml
```

### Centralized Configuration (`config/config.yaml`)

Tools, computational resources, and stage parameters are configured in `config/config.yaml`:

```yaml
samples: "config/samples.tsv"   # your copy of config/samples.example.tsv (git-ignored); see "Sample sheet" above

tools:
  step1:
    - antismash
    - fbgm          # Optional: include f-BGM in Step 1
    - funbgcex      # Optional: include FunBGCeX in Step 1
    # - smips       # Wired (T35, T80): InterProScan 6 + upstream smips.pl; needs a container engine + `funsuite setup`, or smips.interproscan_tsv
    # - cassis      # Wired (T32, T33): upstream cassis.pl per anchor; set cassis.anchors, cassis.anchors_file or cassis.anchors_from_smips (with smips) first
    - icsbgc        # Optional: include ICS BGC pipeline in Step 1
    # - starfish    # Single-genome Gene Finder chain (T30); needs the toolkit env and FUNSUITE_STARFISH_ENV that `funsuite setup` creates (T79)
    - corefinder    # Post-consolidation: annotate all consolidated BGC clusters
    - consolidate   # Step 1 consensus consolidation
  step2:
    - structure     # Chemical Structure Prediction (Tractability Gate, Stachelhaus-NN, RAIChU, BGC-MAP)
  step3:
    - classify      # Chemical Classification (BGC-MAC, MIBiG-hit and rule-based class)
  step4:
    - bioactivity   # Bioactivity and Properties (PIKAChU molecular weight only)

step2:
  engine: "ensemble" # Options: ensemble, raichu, maspr (upstream MASPR server; set maspr_env or FUNSUITE_MASPR_ENV)

step3:
  method: "bgc_mac"  # Options: bgc_mac (any other name aborts the run)

step4:
  model: "ensemble"  # Options: ensemble (any other name aborts the run)

timeouts:            # Minutes one run of a tool may take (T88); past it the job fails
  antismash: 2880
  step3: 1440        # ... one key per tool and step, see config/README.md
```

Enable specific tools dynamically on the command line:

```bash
snakemake -n --config 'tools={"step1": ["antismash", "fbgm", "consolidate"]}'
```
```

## Running Tests

Activate the `funsuite-bgc-np` environment (or prefix each command with `conda run -n funsuite-bgc-np`) and run the gates:

```bash
python -m pytest -m "not integration" -q   # unit + heuristic tiers (what CI runs)
python -m pytest tests -q                  # all tiers; integration tests skip, naming what is missing
ruff check src workflow tests              # the selection pinned in pyproject.toml; must be clean
snakefmt --check workflow Snakefile
snakemake -n --configfile .tests/integration/config/config.yaml
npm --prefix web test
npm --prefix web run build
```

**Test tiers.** Every pytest test is in one tier, defined in `tests/conftest.py` and selected with `-m`:

| tier | runs where | selects |
| --- | --- | --- |
| `unit` (default) | a fresh checkout in the root environment, with git and perl on PATH: no `funsuite setup` assets, `third_party/` clones, per-tool envs, network, `results/` or `data/`, and none of the variables the host exports for the package (every `FUNSUITE_*` variable, `PFAM_PATH`, `MIBIG_DB_DIR`, `AUGUSTUS_CONFIG_PATH`, `FBGM_SCRIPT`, `COREFINDER_SCRIPT`, `TORCH_HOME`, `XDG_CACHE_HOME` are removed before each test) | `-m unit` |
| `heuristic` | same as `unit`; pins a FunSuite heuristic (`method: funsuite-heuristic:<name>`) | `-m heuristic` |
| `integration` | needs an upstream clone, weights or databases from `funsuite setup`, a per-tool env (RAIChU, the CASSIS perl), the network, real genomes or results, or an opt-in variable | `-m integration` |

A skip outside the integration tier fails the run, so a green `-m "not integration"` run means every selected test ran. Parser tests read genuine upstream output from `tests/fixtures/` (see [its README](tests/fixtures/README.md)). Those files and `.tests/integration/config/samples.tsv` are tracked with `git add -f`, because `.gitignore` excludes their extensions.

**CI.** `.github/workflows/ci.yml` runs on every pull request and push to `main`. One job builds the root environment from `environment.yml` and runs the unit and heuristic tiers, ruff, snakefmt and the Snakemake dry run. Ruff blocks on the selection pinned in `pyproject.toml` (`[tool.ruff.lint] select = ["E9", "F", "B", "PLE"]`: syntax errors, pyflakes, bugbear, pylint errors; T63) and reports ruff's built-in default rules (`ruff check --isolated`) as advisory. A second job runs `npm ci`, `npm test` and `npm run build` under Node 24. The integration tier is not run in CI.

## License

FunSuite-BGC-NP is licensed under the **GNU Affero General Public License, version 3 or (at your option) any later version** (SPDX `AGPL-3.0-or-later`): the full text is in [`LICENSE`](LICENSE), the third-party attribution and terms in [`NOTICE`](NOTICE), and the analysis behind the choice in [`docs/third_party_licenses.md`](docs/third_party_licenses.md) (board decision 13, 2026-09-29). Copyright (C) 2026 FunSuite-BGC-NP contributors. AGPL-3.0 was chosen because `src/funsuite_bgc_np/mibig_blast.py` contains antiSMASH's KnownClusterBlast scoring ported from its AGPL-3.0-or-later source, `classify_smips_anchor` in `src/funsuite_bgc_np/cassis.py` transliterates GPL-3.0-or-later code of `smips.pl` and `workflow/containers/starfish.def` adapts starfish's AGPL recipe: each of those three carries its upstream notice in its header. This is the project's reading of the licences, not legal advice.

**Network use (AGPL-3.0 section 13).** Running an unmodified copy on your own machine (`funsuite view` binds `127.0.0.1` by default) asks nothing more of you. If you modify FunSuite-BGC-NP and let other people use that version through a network (`funsuite view --host 0.0.0.0`, a reverse proxy), the licence requires you to offer them the source of your version. The app carries the offer for you: the footer of every page links "Source code", `GET /api/health` returns `source_url`, `version`, `commit` (the git revision, with `-dirty` when tracked files were changed) and `license`, and the start-up banner prints the address. It defaults to this project's repository (`https://github.com/G2BC/FunSuite-BGC-NP`), which is the source of an unmodified version only; a modified version must point it to where its own source is published:

```bash
funsuite view results --host 0.0.0.0 --port 8080 --source-url https://git.example.org/lab/funsuite-bgc-np-fork
curl -s http://127.0.0.1:8080/api/health
```

Every third-party tool, model and database keeps its own licence and is installed by `funsuite setup` for you, not shipped: several are copyleft (antiSMASH, BiG-SCAPE, starfish, CASSIS/SMIPS, CHAMOIS, DIAMOND), some carry non-commercial terms (MEME Suite, which CASSIS and ICS-BGC run; the PROSITE and SMART data InterProScan uses for SMIPS; ClassyFire's classifications), and MASPR, BGC-MAC/MAP's code, BGC-Finder's code and Fungal_ICSBGCs declare no licence. MIBiG data (test fixtures, KnownClusterBlast) are CC BY 4.0. Licensing FunSuite under AGPL-3.0-or-later gives none of the components that declare no licence one; [`NOTICE`](NOTICE) lists them with the pinned commit and the open follow-up (ask each author for a licence). Details and sources: [`docs/third_party_licenses.md`](docs/third_party_licenses.md).
