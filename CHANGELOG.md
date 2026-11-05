# Changelog

All notable changes to FunSuite-BGC-NP are listed here. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and versions follow [Semantic Versioning](https://semver.org/spec/v2.0.0.html). Each release is the git tag `vX.Y.Z` and the GitHub release "FunSuite-BGC-NP vX.Y.Z (<platform>)", with the source archive `FunSuite-BGC-NP-vX.Y.Z-<os>-<arch>.zip` and its SHA-256. The platform is the one machine the release was set up and tested on, recorded in `scripts/starbase_batch/ENVIRONMENT-<os>-<arch>.md`.

## [Unreleased]

### Added

- **Reconciliation records the resistance track of every gene and BGC beside the role, never as a role, and checks that guarantee when it loads (T694, board decisions 79 and 80).** Policy P6 (policies 1.37.0, `bgc_annotate/resistance_block.py`) fills the new `GeneAnnotation.self_resistance` and `BgcAnnotationSummary.resistance_candidates` blocks from the rows of `bacterial_amr_model_hit`, `self_resistance_candidate` and `bgc_colocation`: the candidate genes with their BUSCO model, copy counts and distance to the BGC boundary and, where the curated panel (T693) matched, `predicted_target` (its families, compounds, species, evidence type and references lifted verbatim, worded as a configuration documented elsewhere, never this cluster's mode of action). A Step 0 single sequence is `not_assessable` (undefined, not negative). No row of the three types can give `resistance_immunity`: the policies fail to load if one could raise a level or name a class, and a test runs the rows at every hint and mutants of the data and of the code. **Decision 80: antiSMASH's generic rows for a Resfams hit are capped at E5** (on Af293: 2 genes, one support item fewer in their summary, nothing else).
  - New columns and attributes: the BGC table, the `gene_cluster` GFF3 attributes and `bgc_summary.tsv` (`resistance_candidate_state`, `resistance_candidate_count`, `resistance_candidate_genes`); the gene table, the annotated GFF3 and GenBank and `genes.tsv` (`self_resistance_candidate`, `busco_model`, `target_family`; `fs_*` in GFF3/GenBank); `metadata.reconciliation.resistance`. The gene rows endpoint serves the rows the blocks cite.
  - **What you must do:** nothing to install. Re-run `funsuite bgc-annotate <sample dir>` to get the blocks on a tree annotated before; the rows are served from the caches (2 s on Af293).
- **Reconciliation records the virulence axis of every gene beside its role, never as a role (T686, board decision 79).** Policy P19 (policies 1.36.0, `bgc_annotate/virulence_axis.py`) fills the new `GeneAnnotation.virulence` block from the PHI-base, curated-family, classifier and Starship cargo rows: `association` `supported` / `candidate` / `tested_negative` / `none` (`null`: not assessed), its level, the evidence kinds, the host track, the plant-only `effector_candidate`, the strongest family's role name, the strongest PHI-base reference (phenotype, species, host kingdom, PubMed), `conflicts_with_tested_negative`, the independent supports (correlated sources count once) and the rows behind it. **It changes no `role`, `protein_class`, `reaction_class`, `ec` or `level`** (re-run on two real trees against the previous commit: no field outside the block differs). **`supported` is gated by T688's measurements, which are not recorded yet, so a gene that would be supported is a `candidate` and says why**; a classifier starts at its cap and rises only to a measured constant (none yet). A BGC carries `starship_cargo` (its position in the Starship element, copied from T685's row), and a gene with a cargo row and a claim ends its summary with *Lies within Starship element <id> (<family>) and carries <evidence class> at <level>.*
  - New columns and attributes: the gene table, the annotated GFF3 and GenBank and the final output's `genes.tsv` (`virulence_association`, `virulence_level`, `virulence_evidence_kinds`, `effector_candidate`, `predicted_virulence_role`; `fs_*` in GFF3/GenBank); the BGC table, the `gene_cluster` attributes and `bgc_summary.tsv` (`starship_element`, `starship_family`, `starship_containment`); `metadata.reconciliation.virulence` (host context, what became of each annotator of the axis with the reasons of the ones that did not run, the release gate, counts). Reports written before load unchanged.
  - **What you must do:** nothing to install. Re-run `funsuite bgc-annotate <sample dir> --host-context plant` (or `animal`, `both`) to get the block on a tree annotated before; the rows are served from the annotators' caches.
- **BGC Annotate runs a `phibase` annotator: a hit to PHI-base 4.19 is a virulence phenotype of a mutant, never a function (T679, board decision 79).** It is a default annotator (the vocabulary's `phibase`, now built): DIAMOND (`--ultra-sensitive --evalue 1e-5 --max-target-seqs 25 --max-hsps 1 --query-cover 50 --subject-cover 50`, T270's search) of the scope's proteins against the plant-host and animal-host partitions `funsuite setup --tools phibase` builds, chosen by the run's host context (`plant` or `animal` alone; `both` and `unknown`, the default, search both; the partition left out is a tool run `not_requested` with the reason). It writes one `phi_hit` row for each claim of each hit (the hit protein's interactions on the partition's host kingdom grouped by phenotype class and by whether the pathogen is of the genome's genus): `polarity` `positive`, or `negative` for a tested negative (`unaffected pathogenicity`, evidence against, E3 at most), the PHI-base id, pathogen, host, evidence and PubMed id, and a level hint E2 (loss of pathogenicity or an effector phenotype in the genome's genus at identity 0.50 and coverages 0.80), E3 (the same elsewhere, reduced or increased virulence, a tested negative at identity 0.30) or E4, **never E1**.
  - `phi_hit` is in `never_informs_level` and no module that gives a class, an EC number or a product name reads it: a gene's role, level, class, EC and name are the same with and without the rows (tests reconcile a gene both ways). The floors are `TOOL_DEFAULTS["bgc_annotate"]["phibase"]`, T270's values, provisional until T688; they decide only the reading, so a new floor re-reads the cached chunks and runs no search.
  - `funsuite phibase <sample>` or `funsuite phibase --fasta proteins.faa -o out --host-context plant --organism "Fusarium graminearum"` is the standalone search (`phibase.tsv`, `phibase.json`, DIAMOND's tables; `timeouts.phibase`). Real search of 15 proteins against both partitions: 2 s.
  - **What you must do:** `funsuite setup --tools phibase` on each host that runs BGC Annotate, the Starbase batch hosts included: `phibase` and `taxdump` are now in the pre-flight of every path, so a host without them stops at the pre-flight naming the command.
- **TargetP 2.0 is a licensed tool in the secretion class, and the secretion class is a gate on strength, never on existence (T681, board decision 79).** DTU Health Tech's TargetP 2.0 (academic licence, the same terms as SignalP 6's) joins SignalP 6, DeepLoc 2.1 and Phobius as a tool you choose at `funsuite setup` and give your own copy of (`--licensed targetp --licensed-package targetp=<dir that holds targetp-2.0/>`, `FUNSUITE_TARGETP_DIR`, `FUNSUITE_TARGETP_PACKAGE`); a tool not chosen is "not chosen at setup".
  - BGC Annotate's `localization` runs `targetp -org non-pl -format short` on the BGC proteins (one `TargetP` tool run; a `signal_peptide` row `TargetP:SP`, E4, for each protein it calls SP; its summary kept beside the chunk). The secretion class reads it as a second opinion beside SignalP 6: the new class `targetp_only` (SignalP finds no signal peptide, TargetP does) and the new reason `targetp_disagrees_with_signalp`, recorded whenever the two differ; `metadata.reconciliation.secretion.targetp` counts the disagreements. With TargetP not run every secretion class and reason is what it was (policies 1.35.0; localization's cache key is unchanged, so DeepLoc is not run again). **What you must do to use it:** download the Linux or Darwin archive from DTU, `funsuite setup --licensed targetp --licensed-package targetp=<dir>`. **Not yet checked against a real copy** (none was available): `docs/bgc_annotate.md` §14.12 lists what the first run must confirm.
  - `annotation_policies.yaml` states the gate rule (`virulence.secretion_gate`): the secretion class may raise or lower the level of a virulence evidence row and never decides whether it exists. Under `host_context` `animal` or `both`, a positive GPI proxy (while it is usable) also writes the `virulence_family` row `gpi_anchored_cell_wall` (E3); under `plant` it only keeps its effect on the secretion class.

### Changed

- **A BGC's tier is read from detector types, not counted in tools (T443 part d).** `consensus_tier` was `High` (four tools or more, never reached: Af293 had 0), `Medium` or `Low`; it is now `multi_evidence` (the genes of the BGC's core are supported by two or more detector types, CASSIS counted with antiSMASH), `single_evidence`, `anchor_only` (an icsbgc anchor gene or a CASSIS window and nothing else) or `no_detector` (no tool called the BGC: the whole-sequence BGC of a Gene Prediction Starship, which was `Low`; the whole-sequence rule is version 2).
  - Every consolidation writes `tier_rule_version` (`1:m2:aanchor+promoter`), `tier_basis` (the types counted and where they were read), `metadata.tier_rule` and, in the consolidated TSV, `tier_types` and `tier_rule_version` after the core columns. The numbers are constants of the code (`TOOL_DEFAULTS["evidence_tier"]`), provisional until the held-out calibration (T441).
  - The final output's `tier` column carries the new words and `genome_summary.tsv` counts them in `tier_multi_evidence`, `tier_single_evidence`, `tier_anchor_only` and `tier_no_detector` (they were `tier_high`, `tier_medium` and `tier_low`). `compute_consensus_tier` and `CONSENSUS_TIER_MIN_TOOLS` are removed; a web job records `evidence_tier` in place of `consensus_tier_min_tools`.
  - On Af293 (61 BGCs) the result is BGC for BGC the old `Medium` (48 `multi_evidence`) and `Low` (13 `single_evidence`). A report written before this change loads and is shown as recorded (`High`, `Medium`, `Low`, a count of tools); the web shows the new words as codes, with a glossary entry on the Help page.
  - Not built (decision 77): the `curated_match` tier, `donor_relation` and `policy_version` of the original card. BGC Annotate's S1 to S4 label says whether a curated reference matches.

### Setup

- **`funsuite setup --tools phibase` installs PHI-base 4.19, the pathogen-host interaction database of the virulence submodule (T678, board decision 79).** It pins three files of `PHI-base/data` at the commit of the tag `PHIbase_release_v4.19` (the release CSV, PHI-base's protein FASTA, the CC BY 4.0 `LICENSE`; 46 MB), reads the 1,276 sequences the FASTA lacks from UniProt at setup only (UniProtKB, UniParc for deleted entries; every raw answer is kept, so a rebuild is offline and identical), groups the pathogens and hosts with the pinned NCBI Taxonomy and builds three DIAMOND databases: the whole set (10,940 proteins) and its plant-host and animal-host partitions (79 proteins are `host_dual`, in both). Nothing searches it yet: the annotator is T679, and no step's pre-flight lists it.
  - The build refuses files that do not reproduce the pinned counts (`CountMismatch`) and lists every interaction record with no protein, with the reason, in `phibase.skipped.tsv` (3,133 of 24,122: 3,119 say `no data found`, 14 hold something that is not a UniProt accession); reading the 702 that hold a GenBank or EMBL protein id is T700.
  - The review's figures (24,123 interactions, 10,968 protein identifiers, Pezizomycotina 8,523 / 4,447 / 126) reproduce exactly from a lossy reading of the file; the true counts are 24,122 records and Pezizomycotina 8,643 interactions over 4,487 proteins (`docs/phibase.md` §5).
  - **What you must do:** `funsuite setup --tools phibase` on each host (`taxdump` is installed first); the asset root is `FUNSUITE_PHIBASE_DIR` (default `third_party/phibase`, 82 MB). `scripts/linux_host/check_host.sh` also reads `rest.uniprot.org` now.
- **`funsuite setup` asks which licensed tools to use, and each one chosen needs your files (T668, board decisions 77 and 78).** Before it installs anything it asks which of SignalP 6, DeepLoc 2.1 and Phobius you want to use (one line each with the licensor and the licence) and, for each one chosen, the directory you extracted from the licensor's archive. DeepTMHMM2 is not on the list: it is free for academic use and stays installed by default.
  - Without a terminal (a script, the Linux host) give the answer with `--licensed signalp6,deeploc2,phobius` (or `all`, `none`, `ask`); with no choice recorded, no `--licensed` and no terminal, setup stops (exit 2) and names the option. `--licensed-package <tool>=<dir>` (or `FUNSUITE_<TOOL>_PACKAGE`) chooses the tool by naming its files.
  - A tool chosen with no usable files stops setup before anything is installed or recorded (exit 1), naming the tool and the command that gives the files. A chosen tool is required: a missing or broken copy fails the pre-flight of every path, naming `funsuite setup`.
  - The answer is recorded for each tool in `funsuite_licensed_choice.json` beside its assets: a later plain `funsuite setup` keeps it, `funsuite setup --licensed ...` changes it, `funsuite setup --check-only` prints it, and `GET /api/health` (`licensed_tools`) and the launcher say which tools the installation uses.
  - A tool you did not choose is "not chosen at setup": nothing verifies or runs it, InterProScan runs without it, and every record of a run says `not_requested` with that reason (it was "not installed (licensed, optional)"). The install record's `not_installed` list of licensed members is now `not_requested`.
  - An installation made before this change has no recorded choice: an installed SignalP 6 or DeepLoc 2.1 copy keeps counting as chosen until you answer at the next `funsuite setup`, so runs work as before.
- **DeepTMHMM2 runs on Linux without containers (T657, the user's decisions of 2026-11-02 and 2026-11-04), so a native Linux run has a transmembrane source beside Phobius.** `funsuite setup --tools interproscan` creates a third conda environment for a native install, `funsuite-interproscan-deeptmhmm2`, with the software of the image InterProScan 6.0.3.0 runs DeepTMHMM2 in (`interpro/deeptmhmm2:0.1.0-ffccb76`):
  - Python 3.12 and conda-forge's CPU PyTorch 2.10.0 with the versions pip resolved in the image, fair-esm 2.0.0, the DeepTMHMM2 package at the image's commit `ffccb760`, its ten checkpoints and ESM-2 650M (inside the environment: 2.6 GB), each file pinned by size and sha256 and fetched only by setup. About 3 GB are downloaded and the environment takes 4.2 GB.
  - DeepTMHMM2 is free for academic use and is not a licensed tool: it is installed by default and is not on the licensed-tools list. `--no-deeptmhmm2` (T655) still leaves it out.
  - On six *A. fumigatus* proteins the native `dtm2` and the image's give byte-identical topologies, GFF3 and membrane types, and a `predictions.json` that differs only in the tool's own timing record; 13 proteins of 57 to 3,955 residues give identical predictions, and through InterProScan's run function the native route gives the same predictions, TSV rows and JSON as the Docker route. Tested on Linux x86_64 under x86 emulation, so the speed on a real CPU is for you to measure (`docs/linux_host.md` section 4.6).
  - The pre-flight checks the packages, the 30 pinned files, the `dtm2` launcher and runs `dtm2 --help`. Where the container route checks the engine's memory, the native route checks the **host's usable memory** (the smaller of `MemTotal` and the lowest cgroup limit) against the same 7,680 MiB, DeepTMHMM2's measured peak: a smaller host is refused before the run starts.
  - An install made with v0.2.0 (no DeepTMHMM2) asks for `funsuite setup --tools interproscan` again; it creates the environment and rewrites the install record, and keeps the pipeline and the data.
- **Snakemake's cassis and icsbgc rule environments build on Linux (T662), so `cassis_mining` and `icsbgc_mining` run there.** Snakemake runs an environment's post-deploy script itself, with the host's `sh` and none of the variables FunSuite gives the named environments, and conda-forge's perl 5.32.1 then cannot compile `List::Util` (`perl.h: fatal error: sys/types.h: No such file or directory`): `snakemake --use-conda` and `funsuite setup` phase 3 failed at environment creation on Linux.
  - On Linux the two rules take `workflow/envs/cassis_linux.yaml` and `icsbgc_linux.yaml`, each with a `<name>_linux.post-deploy.sh` (the original script with six lines that set `PREFIX` and put a one-line `xlocale.h` on `CPATH` while it runs). The rule picks the file when Snakemake is parsed (`setup_envs.rule_env_file`) and `funsuite setup` phase 3 builds the same file, so a run finds the environment ready.
  - macOS and the named environments (`funsuite-cassis`, `funsuite-icsbgc`) keep the original files, byte for byte: no Mac's Snakemake environment hash moves (checked with `snakemake --list-conda-envs`, the same hash before and after). Nothing to do on a Mac.
  - Checked in a linux/amd64 container (x86 emulation): both twins built by `prebuild_snakemake_env` (1 min 45 s), and one real `snakemake --use-conda` `cassis_mining` job (Af293, 60 kb around the gliotoxin NRPS, one anchor, MEME 4.11.2, 46 s) passed the `onstart` pre-flight and ran `cassis.pl` in the twin. The original spec, built the same way in the same container, fails with the error above.
  - On the Linux host `funsuite setup --skip-snakemake-envs` is no longer a workaround for this; the batch still does not need these environments.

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
