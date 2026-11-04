# Changelog

All notable changes to FunSuite-BGC-NP are listed here. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and versions follow [Semantic Versioning](https://semver.org/spec/v2.0.0.html). Each release is the git tag `vX.Y.Z` and the GitHub release "FunSuite-BGC-NP vX.Y.Z (<platform>)", with the source archive `FunSuite-BGC-NP-vX.Y.Z-<os>-<arch>.zip` and its SHA-256. The platform is the one machine the release was set up and tested on, recorded in `scripts/starbase_batch/ENVIRONMENT-<os>-<arch>.md`.

## [Unreleased]

### Changed

- **A BGC's tier is read from detector types, not counted in tools (T443 part d).** `consensus_tier` was `High` (four tools or more, never reached: Af293 had 0), `Medium` or `Low`; it is now `multi_evidence` (the genes of the BGC's core are supported by two or more detector types, CASSIS counted with antiSMASH), `single_evidence`, `anchor_only` (an icsbgc anchor gene or a CASSIS window and nothing else) or `no_detector` (no tool called the BGC: the whole-sequence BGC of a Gene Prediction Starship, which was `Low`; the whole-sequence rule is version 2).
  - Every consolidation writes `tier_rule_version` (`1:m2:aanchor+promoter`), `tier_basis` (the types counted and where they were read), `metadata.tier_rule` and, in the consolidated TSV, `tier_types` and `tier_rule_version` after the core columns. The numbers are constants of the code (`TOOL_DEFAULTS["evidence_tier"]`), provisional until the held-out calibration (T441).
  - The final output's `tier` column carries the new words and `genome_summary.tsv` counts them in `tier_multi_evidence`, `tier_single_evidence`, `tier_anchor_only` and `tier_no_detector` (they were `tier_high`, `tier_medium` and `tier_low`). `compute_consensus_tier` and `CONSENSUS_TIER_MIN_TOOLS` are removed; a web job records `evidence_tier` in place of `consensus_tier_min_tools`.
  - On Af293 (61 BGCs) the result is BGC for BGC the old `Medium` (48 `multi_evidence`) and `Low` (13 `single_evidence`). A report written before this change loads and is shown as recorded (`High`, `Medium`, `Low`, a count of tools); the web shows the new words as codes, with a glossary entry on the Help page.
  - Not built (decision 77): the `curated_match` tier, `donor_relation` and `policy_version` of the original card. BGC Annotate's S1 to S4 label says whether a curated reference matches.

### Fixed

- **TCDB is pinned to its state of 2026-11-04, and the transport calibration was run again on it (T665).** `funsuite setup --tools tcdb` failed on a new host because TCDB, which has no numbered release, had changed the family and substrate tables FunSuite pinned on 2026-10-21 and 2026-10-22 (the EBC workstation, 2026-11-02; the substrate script then answered 404, and answers 200 again).
  - The pins of the family table, the substrate table and the TC-System page are renewed in `tcdb_db.py`; the protein FASTA is byte for byte the file pinned before. A scratch `funsuite setup` against tcdb.org built the new snapshot in 33 s.
  - The database built from the new pins has the same `tcdb.faa`, `tcdb.dmnd` and benchmark copy as before; `tcdb.refs.tsv` differs in the 29 proteins of family `9.B.62`, which TCDB no longer lists in its family table (class 9, no transport vote). DIAMOND finds the same hits.
  - Both calibration scripts (`tests/benchmark/tcdb_floor_calibration.py`, `tcdb_transport_calls.py`) were run again with their rules unchanged: every floor, interval and entry of `floor_calibration.json`, `transport_call_calibration.json` and `transport_calls.yaml` is what T538 and T539 recorded (the file `transport_calls.yaml` is byte for byte the same, so the reconciliation version does not move). On Af293 (1,066 genes) no gene changes its TC family, transport vote or role.
  - **What you must do:** `funsuite setup --tools tcdb` on each host. An installation of the older snapshot fails the TCDB pre-flight naming that command, and the `tcdb` annotator's cache key changes, so each results tree searches TCDB again at its next BGC Annotate run (10 s for Af293's 1,065 BGC proteins; the same rows, with `db_version` 2026-11-04). `docs/linux_host.md` §4.1 says how to copy the new installation to a Linux host.
  - The four pinned files are prepared, unmodified, for a Zenodo record with their source, date and licence (CC BY-SA 3.0 Unported, as tcdb.org states it); setup will fall back to the record once it is published (T673).
- **ExPASy ENZYME needed no re-pin on 2026-11-04, and its two pinned files are prepared for the Zenodo record (T495 part 1).** ExPASy still serves the release of 02-Sep-2026 (`enzyme.dat` 9,595,340 bytes and `enzclass.txt` 20,806 bytes, `Last-Modified` 2026-09-02, the same sha256 as the pins), so no EC changes its status and no gene its `ec`, `ec_votes` or product name, and no installation fails its pre-flight. ExPASy replaces the files in place and keeps no archive, so the pin outlives the release only until the next one.
  - The two files, unmodified, with their source URLs, download date, headers, CC BY 4.0 licence (as ExPASy states it) and citation, are prepared beside TCDB's in the folder for a Zenodo record; setup will fall back to the record when ExPASy serves a later release (T673, which now covers ENZYME as well as TCDB).
  - **What you must do:** nothing. `funsuite setup --tools enzyme` keeps a complete installation.

## [0.2.0] - 2026-11-04 (linux-x86_64)

Set up and tested on the EBC workstation: Ubuntu 22.04.5 LTS, glibc 2.35, two Intel Xeon Gold 6126 (48 logical CPUs, AVX-512), 503 GiB, without root and with no container engine (InterProScan's member tools run natively). The record is `scripts/starbase_batch/ENVIRONMENT-linux-x86_64.md`, written there at commit 8a49cc30; this release adds to that commit only its version, the record and this entry. It reruns the 368 curated Starbase Starships there, twelve at a time with four threads each (all 48 threads), with DeepTMHMM2 left out as in v0.1.0.

### Setup

- **InterProScan 6 runs without containers on Linux x86_64 (T656).** `funsuite setup` installs the member tools of InterProScan 6.0.3.0 natively by default on Linux x86_64, with no Docker, Podman or Apptainer, at the versions of upstream's own Dockerfiles:
  - They live in the conda environments `funsuite-interproscan-native` (HMMER 3.3, HMMER 2.3.2, EPA-ng, BLAST+ `rpsblast`, pftools, Python 3.12, OpenJDK 17 and the files the images download, pinned by size and sha256) and `funsuite-interproscan-signalp` (the runtime of your SignalP 6 copy).
  - The same pipeline clone runs with no `-profile`; the run's Nextflow home and temporary directory stay inside the run, never in `HOME` or `/tmp`.
  - `funsuite setup --interproscan-engine {auto,native,docker,podman,apptainer,singularity}` chooses; macOS keeps the container route and refuses `native`.
  - A native install does not include DeepTMHMM2 (T657): run BGC Annotate with `--no-deeptmhmm2`.
  - The install record and every run record say `execution: native`.

### Changed

- The Starbase batch (`scripts/starbase_batch/`) runs on Linux and can run several Starships at a time (T659):
  - `run_batch.sh` is a bash script (macOS `/bin/bash` 3.2 and Linux bash 5) and finds conda through `$CONDA_EXE`, `PATH` or `$HOME/miniforge3`.
  - `--workers N` starts N FunSuite servers on consecutive ports and runs one Starship on each at the same time, from one queue, with `--cpus` threads each. The default, 1, is the v0.1.0 behaviour.
  - The container engine is waited for only where InterProScan's install record names docker or podman; on Linux, where InterProScan runs natively, none is checked.
  - The pre-flight also refuses a `TMPDIR` (or `/tmp`) with under 5 GB free, and on Linux raises the soft open files limit.
  - The environment record describes a Linux host (operating system, glibc, CPU, memory, disks, limits) without calling docker, `sw_vers` or `sysctl`. `ENVIRONMENT.md` is now `ENVIRONMENT-macos-arm64.md`, and the Linux record is `ENVIRONMENT-linux-x86_64.md`.

### Added

- A Linux workstation without root, whose home and `/tmp` are small (T658; `docs/linux_host.md`): `scripts/linux_host/check_host.sh` (platform, free space, limits, every server `funsuite setup` talks to), `install_miniforge.sh` (a pinned Miniforge3 under a work root, no root, no shell-profile edits, refuses a disk with under 500 GB free) and `funsuite-host.sh` (a profile to source: every cache, temporary directory and `HOME` itself under the work root, the open-files limit raised, and `private.env`, your NCBI API key and e-mail, sourced only at mode 600 and never printed).

### Fixed

- Linux: `funsuite setup` builds `funsuite-cassis` and `funsuite-icsbgc` (conda-forge's perl 5.32 could not compile `List::Util` and `Sys::CpuAffinity` under the `/bin/sh` of Debian and Ubuntu: no compiler root, no `xlocale.h`; the post-deploy runner now sets `PREFIX` and `CPATH` for the scripts that run `cpanm`) and `funsuite-helixer` (rust 1.99.1 and HDF5 1.12.1 cannot share an environment on linux-64, and HelixerPost's `hdf5` crate cannot compile against conda-forge's Linux HDF5: `workflow/envs/helixer_linux.yaml` and `helixer_linux.post-deploy.sh`). ANNEVO's pre-flight no longer calls conda-forge's linux-64 `pytorch` 2.1.0 (which reports `2.1.0.post3`) a wrong version. macOS builds the environments from the same files as before.
- **eggNOG's Fungi-only database installs on Linux (T664).** `funsuite setup --tools eggnog` required the bytes `diamond makedb` wrote on macOS arm64, and the linux-64 build of the same DIAMOND 2.1.24 writes another file of the same size from the same FASTA (the EBC workstation, 2026-11-02). The database is now checked by its content: the pinned FASTA (sha256, proteins, letters), what `diamond dbinfo` reads in the built file (sequences, letters) and its size; the manifest records the file's sha256 as this host built it (`sha256_basis`). Nothing changes for an installation already made, and no search cache key moves.
- **TCDB on a new host:** TCDB no longer serves the snapshot FunSuite pins (2026-10-21; its family table changed, its substrate script answers 404), so `funsuite setup --tools tcdb` fails naming the file. `docs/linux_host.md` §4.1 copies an installation built from the pinned files, which setup keeps; card T665 asks how a new installation gets the snapshot.
- **f-BGM runs on a Linux host built from scratch (T666).** pygustus, which `f-bgm.py` imports at start, imports `pkg_resources`, and setuptools 82 and later ship none: the `funsuite-fbgm` environment built on the EBC workstation took a newer setuptools and every f-BGM run exited 1 (`ModuleNotFoundError: No module named 'pkg_resources'`), 22 minutes into a Starship. `workflow/envs/fbgm.yaml` pins `setuptools<81` (linux-64 solves to 80.10.2), and the f-BGM pre-flight looks for `pkg_resources` itself (it finds modules without importing them, so it found pygustus and passed): an environment without it now fails `funsuite setup --check-only` naming setuptools.

## [0.1.0] - 2026-11-01 (macOS arm64)

Set up and tested on macOS 27.2, Apple M5, 32 GiB, with InterProScan in Docker (OrbStack); the asset was renamed `FunSuite-BGC-NP-v0.1.0-macos-arm64.zip` on 2026-11-02 (same bytes, SHA-256 `19d05821b518c0eb0153e594316f957a073e42b4df87d347b10c1ba3f13990a1`).

This is the first formal release. It is the version run on the 368 curated Starbase Starships for the Mycology Nordics 2026 poster (`scripts/starbase_batch/`).

### Pipeline

- **Step 0 · Gene Prediction (opt-in):**
  - Five gene predictors: geneML, Tiberius, Vipsania, Helixer and ANNEVO.
  - Protein evidence from MetaEuk and miniprot, combined with TSEBRA.
  - Host-genome models from NCBI, where a host assembly holds the sequence.
  - An intact-model gate.
  - starfish always runs, and Starship components are recorded with their state.
  - BGC Mining then runs CoreFinder over every whole sequence and never runs BiG-SCAPE.
- **Step 1 · BGC Mining:**
  - Detectors: antiSMASH 8.0.4, f-BGM, FunBGCeX, icsBGC, CASSIS, SMIPS and starfish.
  - Annotators: CoreFinder, BiG-SCAPE 2.0.3, and KnownClusterBlast on MIBiG 5.0rc1.
  - The detectors' calls are merged into a consensus with a core extent, and BGCs that hold independent anchors are split.
- **Step 2 · BGC Annotate:**
  - Gives every gene one role, evidence level, protein class and product name, reconciled from the annotators.
  - Annotators include InterProScan 6.0.3.0, eggNOG-mapper 3.0.0-beta6, KofamScan, run_dbcan, CUPP, MEROPS, TCDB, HIT-EC, ConTP and DeepLoc 2.1.
  - Reference homology against MIBiG, MITE, Swiss-Prot Fungi and FunBGCs.
  - Curated MIBiG and FunBGCs matches.
- **Step 3 · Chemical Structure:**
  - Structure routing per core enzyme.
  - RAIChU assembly with A-domain substrates from antiSMASH, Stachelhaus-NN, MASPR and PARAS.
  - Assembly alternatives, and antiSMASH's core structure hint.
- **Curated join:** ties each BGC to its curated compounds before classification.
- **Step 4 · Chemical Classification:** NP-Classifier, ClassyFire, CHAMOIS, and the rule-based and MIBiG classes. BGC-MAC is opt-in.
- **Step 5 · Bioactivity & Properties:** PIKAChU, ADMET-AI and Deep-PK.
- **Final output:** each sample's annotated GenBank and GFF3, a JSON report and TSV summary tables, written by `funsuite export`.
- **Step status:** every step reports `complete`, `degraded` or `failed`. Every run records the FunSuite commit and the tool and database versions.

### Interfaces

- The `funsuite` command line (`funsuite setup`, one command per step and per tool).
- Snakemake workflow (`workflow/`).
- Web server and app (`funsuite view`), whose job runs BGC Annotate and Chemical Structure side by side.
- All three run the same package code and pre-flight checks. Every download happens in `funsuite setup`, never during a run; the NCBI host-genome lookup of Step 0 is the one exception.

### Added in this release

- `scripts/starbase_batch/`: the batch over the 368 curated Starbase Starships. It holds the README (goal, data, settings, environment, tool versions), the environment record and its unit test.
- BGC Annotate can leave DeepTMHMM2 out of its InterProScan run: `funsuite bgc-annotate --no-deeptmhmm2`, `bgc_annotate.deeptmhmm2.enabled: false` in Snakemake, or `"deeptmhmm2": false` on a web job (T655).

### Known limitations

- MIBiG 5.0rc1 and the eggNOG-mapper 3.0.0 beta are pre-releases, and so is Starbase 0.4.0-pre, the data of the batch.
- Several thresholds are provisional until calibrated: the core extent, the labels of curated matches, the ConTP distance cut-off and the f-BGM evidence-only rule on Step 0 input.
- ClassyFire and Deep-PK are web services: their answers cannot be reproduced, and each response's SHA-256 is recorded.

[0.1.0]: https://github.com/G2BC/FunSuite-BGC-NP/releases/tag/v0.1.0
