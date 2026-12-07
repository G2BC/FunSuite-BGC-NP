# Development guide

How the repository is organized, how to test a change and how releases are made. The rules every change follows are in `AGENTS.md` (tool-neutral, the single source of truth).

## Repository layout

```text
FunSuite-BGC-NP/
├── pyproject.toml
├── environment.yml             # Root environment spec (the only one): dev, CLI, web server, the consolidation rule
├── Snakefile                   # Backward-compatible delegate wrapper
├── README.md
├── LICENSE                     # GNU AGPL-3.0 text (the package is AGPL-3.0-or-later)
├── NOTICE                      # Third-party attribution, inherited terms, components with no licence
├── AGENTS.md                   # Project rules for AI coding assistants (single source of truth)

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
│   │   ├── bgc_mining.smk      # BGC Mining: the mining tools and the consolidation
│   │   ├── bgc_annotate.smk    # BGC Annotate: runs on every sample, after BGC Mining, beside Chemical Structure
│   │   ├── chemical_structure.smk # Chemical Structure
│   │   ├── chemical_classification.smk # Chemical Classification
│   │   ├── bioactivity_properties.smk # Bioactivity & Properties
│   │   ├── curated_join.smk    # the join of Chemical Structure and BGC Annotate: the structure of record, after both (`funsuite curated-join`); Chemical Classification waits for it
│   │   └── merged_dataset.smk  # the merged dataset: BGC Mining's report with every step's results merged in, last rule of a sample (`funsuite merge-reports`)
│   │   └── final_output.smk    # the final output: h_final_output/ built from the merged dataset (`funsuite export`)
│   ├── envs/                   # Isolated tool Conda environment definitions (one per rule), each with its `<stem>.<platform>.pin.txt` (the explicit conda package list) and, where it has PyPI packages, `<stem>.post-deploy.sh` (pinned, hash-checked; no spec has a `pip:` section)
│   │   ├── antismash.yaml      # Isolated antiSMASH environment
│   │   ├── fbgm.yaml           # Isolated f-BGM environment
│   │   ├── funbgcex.yaml       # Isolated FunBGCeX environment
│   │   ├── icsbgc.yaml         # Isolated ICS BGC environment
│   │   ├── cassis.yaml         # CASSIS rule environment: perl + cassis.pl modules (+ cassis.post-deploy.sh)
│   │   ├── cassis_linux.yaml, icsbgc_linux.yaml  # the Linux twins of the two rule environments above: the same specs, each with a post-deploy script that sets what perl needs to compile its XS modules on Linux; the rules pick them there
│   │   ├── smips.yaml          # SMIPS rule environment: perl < 5.24 + smips.pl modules (+ smips.post-deploy.sh) + Nextflow 26.04.3 on openjdk 17 for InterProScan 6; the pipeline, its data and images come from `funsuite setup`
│   │   ├── interproscan_native.yaml     # InterProScan 6.0.3.0's member tools WITHOUT containers, Linux x86_64: HMMER 3.3, HMMER 2.3.2, EPA-ng, BLAST+ rpsblast, pftools, Python 3.12, OpenJDK 17 (+ interproscan_native.post-deploy.sh: the files upstream's Dockerfiles download, pinned, and the groovy / rpsbproc launchers), reached through FUNSUITE_INTERPROSCAN_NATIVE_ENV
│   │   ├── interproscan_signalp.yaml    # the runtime of SignalP 6 for that native install (Python 3.8, PyTorch 1.13.1), reached through FUNSUITE_INTERPROSCAN_SIGNALP_ENV
│   │   ├── interproscan_deeptmhmm2.yaml # the runtime of DeepTMHMM2 for that native install (Python 3.12, PyTorch 2.10.0 CPU, the package at its pinned commit, its checkpoints and ESM-2 650M), reached through FUNSUITE_INTERPROSCAN_DEEPTMHMM2_ENV (+ interproscan_deeptmhmm2.post-deploy.sh: every file pinned by size and sha256, and the `dtm2` launcher)
│   │   ├── meme.yaml           # MEME Suite 4.11.2 helper env, the one MEME of every CASSIS run, reached through FUNSUITE_MEME_DIR
│   │   ├── maspr.yaml          # runtime of the upstream maspr_server.py the MASPR batch driver imports (helper env), reached through FUNSUITE_MASPR_ENV
│   │   ├── npclassifier.yaml   # runtime of upstream NP-Classifier's app.py the batch driver imports: RDKit 2021.03.5 + TensorFlow 2.10 (helper env), reached through FUNSUITE_NPCLASSIFIER_ENV
│   │   ├── paras.yaml          # runtime of upstream PARAS / PARASECT the batch driver imports: scikit-learn 1.8.0 + hmmer, hmmer2, muscle (helper env), reached through FUNSUITE_PARAS_ENV; paras.post-deploy.sh installs the hash-checked paras 2.0.2
│   │   ├── eggnog.yaml         # eggNOG-mapper 3.0.0-beta6 helper env: Python 3.12.15 + DIAMOND 2.1.24, reached through FUNSUITE_EGGNOG_ENV; eggnog.post-deploy.sh installs the tag's hash-checked source archive
│   │   ├── kofamscan.yaml      # KofamScan 1.3.0 helper env: bioconda's noarch kofamscan + HMMER 3.4 + Ruby 3.4.8 + GNU parallel, reached through FUNSUITE_KOFAMSCAN_ENV
│   │   ├── dbcan.yaml          # run_dbcan 5.2.9 helper env: bioconda's dbcan + its pyproject pins (pyhmmer 0.11.0) + DIAMOND 2.2.6, reached through FUNSUITE_DBCAN_ENV
│   │   ├── kcb.yaml            # helper env of antiSMASH's KnownClusterBlast builder: python 3.11, biopython, helperlibs, python-mibig from its pinned commit (kcb.post-deploy.sh), reached through FUNSUITE_KCB_ENV
│   │   ├── mmseqs2.yaml        # MMseqs2 18.8cc5c helper env of the p450 annotator's project groups, reached through FUNSUITE_MMSEQS2_ENV
│   │   ├── hitec.yaml          # HIT-EC 2.0.0 helper env of the ec_predictor_hitec annotator: python 3.12, torch 2.14.1 (CPU), pytorch-lightning 2.6.6, keras-preprocessing; reached through FUNSUITE_HITEC_ENV
│   │   ├── hitec_macos.yaml    # the same env on macOS: the same pins + libblas=*=*accelerate (Apple's Accelerate as the BLAS: 4.7 times faster on osx-arm64)
│   │   ├── contp.yaml          # ConTP 1.0.0 helper env of the contp annotator: python 3.12, pytorch 2.5.1 (the Apple GPU through MPS on osx-arm64), numpy, fair-esm 2.0.0 (PyPI); reached through FUNSUITE_CONTP_ENV
│   │   ├── effectorp.yaml      # EffectorP 3.0 helper env of the effector_predict annotator: python 3.12 and OpenJDK 17 (EffectorP.py is standard-library python that starts WEKA 3.8.4); reached through FUNSUITE_EFFECTORP_ENV
│   │   ├── funvfpred.yaml     # FunVFPred helper env of the funvfpred annotator: python 3.12, PyTorch 2.7.0 (CPU), scikit-learn 1.6.1 and the requirements of TAPE; tape-proteins 0.5 comes from funvfpred.post-deploy.sh (hash-checked); reached through FUNSUITE_FUNVFPRED_ENV
│   │   ├── baktfold.yaml       # Baktfold 0.4.0 helper env of `funsuite baktfold`: python 3.13.18, baktfold, pholdlib, foldseek 10.941cd33, CPU pytorch 2.14.1, transformers 5.22.2 (all conda, so baktfold.osx-arm64.pin.txt locks it); reached through FUNSUITE_BAKTFOLD_ENV
│   │   ├── geneml.yaml         # geneML 1.3.2 helper env of Gene Prediction: python 3.13, conda-forge's TensorFlow 2.21.0 CPU build, numba, biopython; geneml.post-deploy.sh installs the hash-checked wheel (GPL-3.0, run only as its own process); reached through FUNSUITE_GENEML_ENV
│   │   ├── tiberius.yaml       # Tiberius v2.0.9 helper env of Gene Prediction: python 3.12, conda-forge's TensorFlow 2.19.1 CPU build; tiberius.post-deploy.sh installs the tag's archive, bricks2marble and hidten hash-checked; reached through FUNSUITE_TIBERIUS_ENV
│   │   ├── helixer.yaml        # Helixer v0.3.7 + HelixerPost v0.3.0 helper env of Gene Prediction: python 3.10, conda-forge's TensorFlow 2.15.0 CPU build, HDF5 1.12.1, rust; helixer.post-deploy.sh installs Helixer and its dependencies hash-checked and builds HelixerPost (helixer_post.Cargo.lock); reached through FUNSUITE_HELIXER_ENV
│   │   ├── annevo.yaml         # ANNEVO v2.3.2 helper env of Gene Prediction: python 3.10.22, conda-forge's CPU pytorch 2.1.0, numpy, h5py, pandas, numba, biopython, bcbio-gff, torchmetrics (no post-deploy script: ANNEVO's files are fetched by `funsuite setup` from the pinned commit); reached through FUNSUITE_ANNEVO_ENV
│   │   ├── vipsania.yaml       # Vipsania 1.1.0 helper env of Gene Prediction: python 3.12, conda-forge's TensorFlow 2.19.1 CPU build, wandb; vipsania.post-deploy.sh installs the wheels of vipsania, bricks2marble and hidten hash-checked; reached through FUNSUITE_VIPSANIA_ENV
│   │   ├── miniprot.yaml       # miniprot 0.18-r281 helper env of Gene Prediction's protein alignment: bioconda's `miniprot` alone (MIT, run only as its own process), no database; reached through FUNSUITE_MINIPROT_ENV
│   │   ├── metaeuk.yaml        # MetaEuk 7.bba0d80 helper env of Gene Prediction's protein search: bioconda's `metaeuk` alone (GPL-3.0, run only as its own process), no database; reached through FUNSUITE_METAEUK_ENV
│   │   ├── minimap2.yaml       # minimap2 2.31 and GenomeTools 1.6.6 helper env of Gene Prediction's host-genome models: bioconda's `minimap2` and `genometools-genometools` (MIT; ISC-style), run only as their own processes, no database; reached through FUNSUITE_MINIMAP2_ENV
│   │   ├── deeploc2.yaml       # runtime of the user's own licensed DeepLoc 2.1 copy the batch driver calls: torch 2.5.1 + fair-esm 2.0.0 + pytorch-lightning 2.4.0 (helper env), reached through FUNSUITE_DEEPLOC2_ENV; created only when that copy is installed
│   │   ├── starfish.yaml       # starfish_mining rule env: funsuite only (the starfish toolkit is a helper env)
│   │   ├── starfish_toolkit.yaml        # starfish 1.1.0 helper env (the package recipe replayed, + post-deploy) with the latest MetaEuk, HMMER and bedtools, reached through FUNSUITE_STARFISH_ENV
│   │   ├── starfish_toolkit_macos.yaml  # the same env on macOS (osx-64, Rosetta 2 on Apple silicon; + post-deploy)
│   │   ├── corefinder.yaml     # Isolated CoreFinder environment (the only env with transformers)
│   │   ├── raichu.yaml         # Isolated RAIChU environment; runs the Chemical Structure rule (+ raichu.post-deploy.sh)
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
│   ├── pipeline_five_steps.md       # The five steps: names, numbers and the renumbering plan
│   ├── gene_prediction.md           # Gene Prediction (opt-in; specification)
│   ├── bgc_mining.md                # Step 1 — BGC Mining
│   ├── bgc_annotate.md              # Step 2 — BGC Annotate (specification)
│   ├── chemical_structure.md        # Step 3 — Chemical Structure
│   ├── chemical_structure_routing*.md # Step 3 — Chemical Structure: the structure routing (design, impact, label mapping)
│   ├── chemical_classification.md   # Step 4 — Chemical Classification
│   ├── bioactivity_properties.md    # Step 5 — Bioactivity & Properties
│   ├── step_0N_*.md                 # One-line stubs at the old paths, naming the new ones
│   ├── features_and_rules.md        # The features and decision rules of every step
│   ├── installation.md, setup_assets.md, linux_host.md   # Installing, the assets and their roots, a Linux host without root
│   ├── cli.md, web_app.md, snakemake.md      # The command line, the web app and its REST API, the workflow
│   ├── tools.md, tool_notes.md      # Every tool: status and references, how it is wrapped
│   ├── results.md, results_layout.md         # The results tree (layout 1, layout 2)
│   ├── development.md               # This guide
│   ├── phibase.md, tf_list_validation.md     # The PHI-base build, the transcription-factor list
│   ├── third_party_licenses.md      # Licences of the components
│   ├── benchmarks/                  # Calibration records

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
│       ├── pipeline_steps.py          # The five steps: id, kebab id, number, title; the one place a step number lives
│       ├── bgc_annotate/              # BGC Annotate: annotator.py (the Annotator interface and registry), runner.py (scope, translations, sequence-key dedup, chunks, cache, evidence tables, report), reconcile.py, export.py (the exports and load_annotation_features, the reader of the steps after it)
│       ├── cli.py                     # Unified CLI entry point across the steps
│       ├── mining.py                  # antiSMASH orchestration & multi-tool coordinator
│       ├── fbgm.py                    # f-BGM orchestration & Figshare asset manager
│       ├── funbgcex.py                # FunBGCeX orchestration & compatibility engine
│       ├── icsbgc.py                  # PF05141 anchor-gene scan for isocyanide synthases + upstream cassis.pl borders per anchor
│       ├── cassis.py                  # CASSIS (upstream cassis.pl per anchor) and SMIPS (InterProScan + upstream smips.pl) wrappers
│       ├── starfish.py                # starfish single-genome Gene Finder wrapper (candidate captains)
│       ├── bigscape.py                # BiG-SCAPE 2 candidate BGC GCF family clustering
│       ├── mibig_blast.py             # MIBiG DIAMOND search + antiSMASH KnownClusterBlast scoring (port)
│       ├── corefinder.py              # CoreFinder/BGC-Finder orchestration
│       ├── chemical_structure.py      # Chemical Structure: structure route, Stachelhaus-NN, RAIChU, BGC-MAP
│       ├── npclassifier.py            # NP-Classifier wrapper: pinned clone + Zenodo models, pre-flight, batch driver launcher
│       ├── npclassifier_driver.py     # file run by path in funsuite-npclassifier: imports upstream's app.py and calls its classification function
│       ├── paras.py                   # PARAS / PARASECT wrapper: Zenodo models (sha256-pinned) in third_party/paras, pre-flight, batch driver launcher, `funsuite paras`
│       ├── paras_driver.py            # file run by path in funsuite-paras: loads the published model and calls upstream's parasect.api run_paras / run_parasect
│       ├── licensed_tools.py          # licensed tools from the user's own copies, used only when the user chooses them at setup: copy + manifest + the recorded choice in third_party/<tool>, "not chosen at setup"
│       ├── interproscan_native.py     # InterProScan without containers: the table of the native tools (versions, Dockerfiles, pins), the pre-flight, the run environment and the SignalP config
│       ├── signalp6.py                # SignalP 6 fast: pre-flight of the installed copy and the directory InterProScan's licensed.conf names
│       ├── phobius.py                 # Phobius 1.01 from the user's licensed copy: pre-flight of the installed copy, the directory InterProScan's licensed.conf names, the host side of a native run
│       ├── targetp.py                 # TargetP 2.0 from the user's licensed copy: pre-flight (it loads the program: `targetp -version`), the run of `bin/targetp` natively or in a pinned container (macOS) and the reader of its summary (BGC Annotate's `localization` runs it)
│       ├── deeploc2.py                # DeepLoc 2.1: pre-flight, ESM-1b fetch at setup, batch driver launcher, `funsuite deeploc2`
│       ├── eggnog.py                  # eggNOG-mapper v3 + eggNOG 7: helper env, the data upstream's downloader fetches at setup (size and sha256-pinned), pre-flight, the emapper.py run and its tables
│       ├── eggnog_fungi.py            # the Fungi-only DIAMOND database eggNOG-mapper searches, derived at setup from the installed eggNOG 7 data and pinned
│       ├── kofamscan.py               # KofamScan 1.3.0 + the KOfam release 2026-09-01: helper env, the two pinned downloads at setup (resumable, size- and sha256-checked, unpacked, the licence notice printed), pre-flight, the exec_annotation run and its detail table
│       ├── dbcan.py                   # run_dbcan 5.2.9 + its pinned dbCAN databases: helper env, upstream's own database command at setup (size and sha256-pinned), pre-flight, the CAZyme_annotation run and its four tables
│       ├── cupp.py                    # CUPP 4.0.0 (the CUPP 2023 release, Zenodo 23248714): the archive at setup (md5- and sha256-pinned), its two x86_64 binaries and 2023.1 library, pre-flight, the run and its table (opt-in)
│       ├── hitec.py                   # HIT-EC 2.0.0: the release asset model.ckpt and four files of the tag archive at setup (size- and sha256-pinned), pre-flight, the driver launcher
│       ├── contp.py                   # ConTP 1.0.0 (non-commercial licence): ten files of the pinned commit and ESM-2 650M at setup (size- and sha256-pinned), pre-flight, the driver launcher
│       ├── effectorp.py               # EffectorP 3.0 + WEKA 3.8.4: the pinned source archive installed at setup (97 files, size- and sha256-pinned), pre-flight, the `python EffectorP.py` run and the reader of its table
│       ├── funvfpred.py               # FunVFPred: the twelve pinned files installed at setup (code, the authors' forest, UniRep babbler-1900 files, the repository's training material: 90 MB, size- and sha256-pinned), the retraining of the forest a run uses, the training-set overlap reader, pre-flight and the driver launcher
│       ├── funvfpred_driver.py        # the batch driver run by path in funsuite-funvfpred: upstream's own feature functions and the random forest
│       ├── funvfpred_train.py         # run by path in funsuite-funvfpred at setup: retrains the forest from the MIT-licensed feature matrix, with the parameters read from the pinned training script, and compares it with the authors' file
│       ├── baktfold.py                # Baktfold (ProstT5 3Di + Foldseek structure search): the database tarball streamed at setup and ProstT5's weights (52 + 7 files, size- and sha256-pinned in resources/baktfold/baktfold_files.tsv), registration of an existing copy, pre-flight, the two offline CPU processes and the `funsuite baktfold` record
│       ├── baktfold_labels.py         # the label tables for Baktfold's hits: InterPro 110.0's protein2ipr.dat.gz streamed (ranges over 8 connections) and filtered to the accessions baktfold.db names, with entry.list and Pfam 38.2's clans, into target_units.tsv.gz and units.tsv (pinned in resources/baktfold_labels/expected_output.json); the offline reader `label_targets` and the pre-flight
│       ├── refhits_db.py              # characterized references: the four pinned sources (MIBiG 5.0rc1 fungal set), their DIAMOND databases and benchmark copies at setup, pre-flight, search
│       ├── deeploc2_driver.py         # file run by path in funsuite-deeploc2: puts the installed copy on sys.path and calls upstream's DeepLoc2.deeploc2.main (Fast model)
│       ├── hitec_driver.py            # file run by path in funsuite-hitec: imports upstream's model.model.Model, loads the checkpoint, scores the proteins (windowing, threshold)
│       ├── contp_driver.py            # file run by path in funsuite-contp: imports upstream's model/ConTP.py, loads the released tensors, embeds with ESM-2 650M, returns the nearest TC prototypes
│       ├── gene_prediction/            # Gene Prediction (opt-in): the input guard, the pinned-download helpers (assets.py), and the setup, pre-flight and local-weights arguments of geneML (geneml.py) and Tiberius (tiberius.py), the shape of a predictor runner (runner.py, candidates.py, strategies.py) and the runners of geneML, Tiberius Vipsania (bricks2marble_log.py reads the log Tiberius and Vipsania both write) Helixer and ANNEVO (its licence notice, opt-out, pinned files and runner);  `evidence_sets.py` (the OrthoDB Pezizomycotina partition, the light set and the MetaEuk database) and `metaeuk.py` (the helper env's pre-flight and `createdb`;  `run_metaeuk_search`) and `evidence.py` (the pre-selection of OrthoDB proteins for miniprot and the EVM protein-alignment track);  the host-genome models from NCBI at run time (`ncbi_fetch.py` the cached, recorded retrieval, `host_lookup.py`, `lift.py`, `host_models.py`, `host_step.py`, `minimap2.py`)
│       ├── chamois.py                 # CHAMOIS wrapper: upstream `chamois predict --cds` in funsuite-chamois, ChemOnt classes from a region's genes
│       ├── chemical_classification.py # Chemical Classification: NPClassifier, ClassyFire, MIBiG-hit class and rule-based class labels (BGC-MAC and CHAMOIS when asked for)
│       ├── bioactivity_properties.py  # Bioactivity & Properties: PIKAChU molecular weight; other fields null (not_computed)
│       └── step_reports.py            # Which report Chemical Classification and Bioactivity & Properties read and the usage error for a missing or unreadable one
├── scripts/
│   ├── local_ci.py             # runs .github/workflows/ci.yml on this machine
│   ├── pip_pins.py             # writes (`block`) and checks (`check`, `check --all`) the pinned PyPI packages of the post-deploy scripts of workflow/envs/
│   ├── linux_host/             # profile and checks for a Linux host with no root (docs/linux_host.md)
│   └── starbase_batch/         # The batch over the 368 curated Starbase Starships: run_batch.sh (bash), batch_driver.py (--workers), README.md, ENVIRONMENT-macos-arm64.md, ENVIRONMENT-linux-x86_64.md (written on the Linux host)
├── tests/
│   ├── conftest.py             # Test tiers: unit (default), heuristic, integration; clears the host's FUNSUITE_* variables for the unit tier
│   ├── test_host_environment.py # Pins that clearing (hostile values, prefix, scan of the variables src/ reads)
│   ├── fixtures/               # Real upstream outputs the parser tests read (README.md: provenance)
│   ├── test_af293_regression.py # Integration: the Af293 results tree (FUNSUITE_AF293_RESULTS) against the 21 characterised clusters of tests/fixtures/af293/; the core extent's own measurement
│   ├── test_core_extent.py     # the core extent rule (three clauses, per contiguous run), the envelope as an extent, the TSV columns, what a step reads
│   ├── test_chemical_structure_gene_scope.py # Chemical Structure's --gene-scope (routing nominations, domains, RAIChU modules, the record, Snakemake)
│   ├── test_consolidator.py    # Unit & integration tests for consensus engine
│   ├── test_consolidation.py   # Full pipeline backward compatibility tests
│   ├── test_chemical_structure.py           # Chemical Structure test suite
│   ├── test_chemical_classification.py           # Chemical Classification test suite
│   ├── test_bioactivity_properties.py           # Bioactivity & Properties test suite
│   └── test_*.py               # Individual tool unit test suites
└── web/                        # FunSuite-BGC-NP React / Vite interactive web studio
    ├── package.json
    ├── src/
    │   ├── pages/              # Studio views: Home, Progress, About, How to Use, Rules, the two dashboards, Clusters, Compounds, Genes, GCF Network, Gene Prediction, a cluster's page
    │   ├── components/         # Dashboard sections and charts, multi-track visualizer, GCF graph, cluster table, context bar and view menu, Footer
    │   ├── types/bgc.ts        # Strict TypeScript interfaces matching Pydantic schemas
    │   └── tests/              # Frontend schema ingestion & export tests
    └── vite.config.ts
```

## Releases

Versions follow [Semantic Versioning](https://semver.org): a release is the git tag `vX.Y.Z`, published on GitHub as "FunSuite-BGC-NP vX.Y.Z (<platform>)" with the source archive `FunSuite-BGC-NP-vX.Y.Z-<os>-<arch>.zip` and its SHA-256. The platform names the one machine the release was set up and tested on, whose record is `scripts/starbase_batch/ENVIRONMENT-<os>-<arch>.md`: v0.1.0 (2026-11-01) is `macos-arm64` (an Apple M5 Mac), and v0.2.0 (2026-11-04) and v0.2.1 (2026-11-06, v0.2.0 with one fix) are `linux-x86_64` (the Linux workstation, Ubuntu 22.04). The version is `pyproject.toml`'s and `funsuite_bgc_np.__version__`, and every run records it with its commit. `CHANGELOG.md` lists what each release holds.

## Batch runs

`scripts/starbase_batch/` runs the pipeline over the 368 curated Starbase
Starships through the web job API: one at a time on a Mac, or several at once on a Linux
workstation (`--workers`). Its `README.md` gives the goal, the data, the settings, the
environment records and the tool versions, and the exact commands for both.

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

A skip outside the integration tier fails the run, so a green `-m "not integration"` run means every selected test ran. Parser tests read genuine upstream output from `tests/fixtures/` (see [its README](../tests/fixtures/README.md)). Those files and `.tests/integration/config/samples.tsv` are tracked with `git add -f`, because `.gitignore` excludes their extensions.

**Web tests.** `npm --prefix web test` runs `node --test src/tests/*.test.mjs`: one process per file, all at once, and many of those files walk `web/src` and read what they list. So no test writes under `web/src` (or `web/dist`). A test that needs a mutated copy of a module writes it in a temporary directory of its own (`fs.mkdtempSync(path.join(os.tmpdir(), ...))`), with the module's relative imports rewritten to the real modules' file URLs, and `web/src/tests/testWrites.test.mjs` fails when a test file writes to any place that does not start from such a directory.

**CI.** `.github/workflows/ci.yml` runs on every pull request and push to `main`. One job builds the root environment from `environment.yml` and runs the unit and heuristic tiers, ruff, snakefmt and the Snakemake dry run. Ruff blocks on the selection pinned in `pyproject.toml` (`[tool.ruff.lint] select = ["E9", "F", "B", "PLE"]`: syntax errors, pyflakes, bugbear, pylint errors) and reports ruff's built-in default rules (`ruff check --isolated`) as advisory. A `python310` job runs the unit and heuristic tiers on Python 3.10, the declared minimum (`requires-python`; the root environment pins 3.11, so the job rewrites that one line; its environment has no Snakemake, which needs 3.11, so `tests/test_workflow_patterns.py` runs only in the first job). A further job runs `npm ci`, `npm test` and `npm run build` under Node 24. The unit tier is hermetic: `~` is an empty directory of each test, so no test reads or writes `~/.funsuite`, and the licensed tool copies a developer installed in `third_party/` are hidden. A fixture set up once for a module, a class or the session gets the same isolation while it is made for a unit test (`pytest_fixture_setup` in `tests/conftest.py`), so a unit test gives the same result in a developer's checkout as in CI. The integration tier is not run in CI.

**Local CI (November 2026).** GitHub Actions has no minutes left for the project in November 2026, so every pull request is checked on this machine with `scripts/local_ci.py`, which reads `.github/workflows/ci.yml` and runs its jobs, in CI's order, each in a fresh worktree of one commit:

```bash
python scripts/local_ci.py                         # every job, on HEAD of this checkout
python scripts/local_ci.py --ref my-branch         # a branch or commit
python scripts/local_ci.py --jobs python310,web     # some jobs
```

Each Python job's environment is built from that commit's `environment.yml` (the Python 3.10 job's after its own rewrite) with `conda env create`, cached in `~/.cache/funsuite-local-ci/envs/` (`--cache-dir` or `FUNSUITE_LOCAL_CI_DIR`) while the file is unchanged; the first run downloads and solves both (a few GB). A step sees a clean environment (no `FUNSUITE_*`, `PYTHON*` or `CONDA_*` variable, no login profile, `CI=true`); a failed step ends its job; a construct of the workflow the runner does not reproduce stops it (exit 2) instead of being skipped. The logs and `summary.md` are under `~/.cache/funsuite-local-ci/runs/`; the exit code is 0 only when every blocking step passed. It differs from GitHub in the platform (this host's, not `ubuntu-latest`).


## AI assistant configuration

Development with AI coding assistants is configured in the repository:

- `AGENTS.md` holds all project rules (installation vs. initialization, documentation, frontend accessibility, testing, mock data, Snakemake standards, commits). It is tool-neutral and is the single source of truth.
- `AGENTS.md` overrides any skill that conflicts with it.
- `.claude/rules/` holds path-scoped checklists loaded only when matching files are touched: `frontend.md` (`web/**`), `backend.md` (Python package, workflow, config, tests) and `delivery.md` (always).
- `.claude/skills/` holds the project skills `frontend-mock-data-policy` and `snakemake-workflow-best-practices`.
- `.claude/settings.json` pre-approves the verification commands; personal overrides go in the git-ignored `.claude/settings.local.json`.
