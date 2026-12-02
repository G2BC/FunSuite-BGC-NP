# Snakemake workflow

The workflow adheres strictly to the canonical [Snakemake Workflow Template](https://github.com/snakemake-workflows/snakemake-workflow-template) structure and applies idiomatic Python design patterns (Adapter, Strategy, Factory) to ensure full modularity, swappability, and testability.

## Canonical Workflow Execution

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

> **Where a run writes.** `results/`, `logs/` and `tmp/` of the directory Snakemake runs in. To run elsewhere, add Snakemake's `--directory <dir>`, and with `--use-conda` also `--conda-prefix "$PWD/.snakemake/conda"` so that the rule environments `funsuite setup` built are the ones used; the relative paths of the config (`samples`, the sheet's `path` column) are then read from `<dir>`. No config key moves them: the `dirs:` section, which nothing ever read, was removed and a config that still has it stops when it is parsed. See [`config/README.md`](../config/README.md), "Where a run writes".

> **A dry run shows the plan, not the tool check.** Snakemake does not run the `onstart` pre-flight in a dry run (`-n`) or with `--no-hooks`, so `snakemake -n` passes with a tool missing or with every `FUNSUITE_*` variable unset, and a shell that predates `funsuite setup` only finds out in a real run. A dry run does fail on what the workflow verifies when it is parsed: a broken sample sheet, an unknown or removed config key (a `dirs:` section included), a `containers:` entry it refuses (below), `corefinder` without `antismash`. A real run stops at the pre-flight, before the first job, when a tool of your configuration is not ready. `funsuite setup --check-only` runs the same readiness check (`check_tool_health`) on every tool (`--tools a,b` on some), starts no job and ends with `ACTION NEEDED` when this shell lacks the variables setup stored (`conda deactivate && conda activate funsuite-bgc-np`): run it from the shell that will run Snakemake.

> **Backward Compatibility**: Invocations using `snakemake -n` or `snakemake -s Snakefile` continue to work transparently via the root delegate wrapper. Snakemake restores the default target after an `include:`, so the root `Snakefile` declares its own `rule root_all` (`default_target: True`) with the same targets as `rule all` in `workflow/Snakefile`; both entry points therefore list the same jobs.

## Sample sheet (`config/samples.tsv`)

The workflow runs the samples listed in the tab-separated sheet that `samples:` names (default `config/samples.tsv`). That file is your own list and is git-ignored (`*.tsv`), so a fresh clone has none: copy the tracked example and edit it.

```bash
cp config/samples.example.tsv config/samples.tsv   # then replace the example rows with your genomes
```

The columns are `sample_id` and `path` (required), `format` (`genbank` or `fasta_gff`; the workflow does not read it) and the optional `organism`, `strain`, `taxonomy` and `tax_id` (see [`config/README.md`](../config/README.md)). A `path` is a GenBank file or a folder holding the genome, relative to the directory Snakemake runs in (the project root).

The sheet is checked when the workflow is parsed, `snakemake -n` included, and the line it logs says what will run:

```text
Samples (2): GCF_000002655.1, NC_007194.1 (from config/samples.tsv)
```

- A sheet that exists but cannot be used stops the workflow before any job, naming the file and the problem: unreadable, empty, no `sample_id` or `path` column, a row without a `sample_id` or a `path`, a `sample_id` listed twice, or a `path` that does not exist. It never falls back to `data/genomes/`, neither to discover every folder nor to read `data/genomes/<sample_id>` in place of a missing `path`.
- With no file at that path at all, every folder under `data/genomes/` is a sample, and the log line says so, for example `No sample sheet at config/samples.tsv: processing every genome folder under data/genomes/: a, b, c`. A genome folder that you do not want to run needs a sheet that leaves it out.

## Container for starfish (`use_container`)

The `starfish_mining` rule can run inside an Apptainer image on a Linux/HPC host. It no longer needs one: `funsuite setup` builds its conda environment on Linux and on macOS alike (the starfish toolkit from its recipe; see "macOS" under Quick Start), and without `use_container` the rule runs on that. **Only starfish has an image.** `cassis_mining` and `icsbgc_mining` always run from their conda envs (`funsuite-cassis`, `funsuite-icsbgc`, `funsuite-meme`) on Linux and on macOS: their container route was retired, because the published `gnick18/cassis2` image lacks every Perl module `cassis.pl` imports and ships MEME 4.11.2 without conda, and `containers.cassis` / `containers.icsbgc` are refused when the workflow is parsed (below). `smips_mining` has no image either: InterProScan 6 is a Nextflow pipeline that starts every member tool in its own container, so the rule runs on its conda env and drives the host's container engine.

| Rule | Tool | Upstream image | Image definition |
| --- | --- | --- | --- |
| `starfish_mining` | starfish | `egluckthaler::starfish` is published for `linux-64` only (1.0.0–1.1.0, all py3.8) and pins MetaEuk 6, HMMER 3.3.2 and bedtools 2.30.0 exactly, so the image does not install it: it builds the host's own toolkit spec (`starfish_toolkit.yaml` and `starfish_toolkit.post-deploy.sh`, copied in by `%files`), i.e. starfish 1.1.0 with MetaEuk 7.bba0d80, HMMER 3.4 and bedtools 2.31.1, on a Miniforge base pinned by digest | `workflow/containers/starfish.def` (adapted from the upstream `third_party/starfish/apptainer/starfish.def`) |

Switching the container on is a config toggle, off by default:

```yaml
use_container: true            # attaches the image below to starfish_mining
containers:
  starfish: "containers/starfish.sif"
```

Build the image **during installation**, never during a run (AGENTS.md mandatory rule), from the repository root (`%files` reads `workflow/envs/starfish_toolkit.yaml` and its post-deploy script from the current directory; the build takes about 4 minutes and downloads the base image, the conda packages and one commit of the starfish repository):

```bash
apptainer build containers/starfish.sif      workflow/containers/starfish.def
```

`containers/` is git-ignored; the definition in `workflow/containers/` is tracked. While `starfish` is listed in `tools.bgc_mining`, the workflow stops when it is parsed (so `snakemake -n` reports it too) if its `containers:` entry is missing, is a URI such as `docker://…` (Snakemake would pull it when the run starts, before any pre-flight), or names a `.sif` that does not exist; each message names the entry and its `apptainer build` command. An empty entry is an explicit "no container for this rule". A `containers.cassis` or `containers.icsbgc` entry stops the workflow at parse time with or without `use_container`, naming the key and the conda envs the two rules run in: delete it.

Run with `--use-apptainer` (add `--use-conda` so the rule's conda env — and with it the `funsuite` package — is created inside the image; that requires conda in the image, which `starfish.def` provides):

```bash
snakemake --snakefile workflow/Snakefile --configfile config/config.yaml --cores 4 \
  --use-conda --use-apptainer --config use_container=true
```

**Pre-flight inside the image.** With `use_container: true` the `onstart` gate splits the check of `starfish` in two. On the host it verifies what the job reads from the host: the assets (`YRsuperfams.p1-512.hmm` / `YRsuperfamRefs.faa`) and the packages of the environment Snakemake runs in. Inside the image it verifies the programs, by running the local `.sif` once as Snakemake runs the job (`apptainer exec --home <workdir> <--apptainer-args> <image> sh -c <probe>`, or `singularity` when that is the engine on `PATH`), with the environment the job inherits, under a fixed 120 s limit:

| Tool | Required inside the image |
| --- | --- |
| `starfish` | `starfish`, `metaeuk`, `hmmsearch`, `bedtools` in the `bin/` of `$FUNSUITE_STARFISH_ENV`, which the image must export (`starfish.def` sets `/opt/conda/envs/starfish`): the rule's adapter rebuilds `PATH`, so the toolkit is not looked up there. Each program is run for its version and an image whose versions are not `starfish.STARFISH_TOOLKIT_VERSIONS` (starfish 1.1.0, MetaEuk 7.bba0d80, HMMER 3.4, bedtools 2.31.1: the host toolkit's pins) is refused, naming the program, the version found and the pin: an older image would mix versions with the host toolkit of Gene Prediction |

Nothing is pulled or built at this stage. A host without `apptainer` or `singularity`, a probe that cannot start the image, or a missing program stops the run before any job, naming the image and its build command; the host's own toolkit is never checked in its place. `use_container: true` without `--use-apptainer` stops the run as well, because Snakemake would then ignore the `container:` directive and run the rule on the host. A containerized job inherits the launching shell's `FUNSUITE_*` variables, which `funsuite setup` stores for the host's own environments; the image replaces `FUNSUITE_STARFISH_ENV` in its `%environment` (Apptainer lets it override a host variable of the same name, while an `unset` there does not stop the host value), as `starfish.def` does.

> **Verification status.** The development host is macOS/arm64 without Apptainer. On 2026-09-29 the gate ran with Apptainer 1.5.4 and Snakemake 9.27.0 inside a privileged Docker `linux/amd64` container (conda-forge `apptainer`), against trivial stand-in images (`busybox` plus four stub executables under `/opt/tk/bin` and the `%environment` of `starfish.def`): with a leaked host `FUNSUITE_STARFISH_ENV` and no toolkit on the host, a stand-in carrying the four binaries passed and Snakemake started the job in it (the stand-in has no `bash`, so that job itself failed); one without `metaeuk` stopped the run naming the image and the binary; a `docker://` entry and a missing `.sif` stopped even `snakemake -n` at parse time, with nothing pulled; the same run without `--use-apptainer` stopped in `onstart`. `starfish.def` was built with that Apptainer 1.5.4 (linux/amd64 container on the macOS host, 4 minutes), `check_image_health` accepted the image (and refused it against the old package's pins), and `funsuite starfish` ran inside it on *A. fumigatus* Af293 with and without gene models and gave the 15 candidate captains of `tests/fixtures/starfish`, identical to the fixture's parsed records. **Still unverified**: a gated Snakemake run against the real image (`--use-conda --use-apptainer`, which creates the `funsuite` env inside it) and a native Linux/HPC host. `cassis` and `starfish` stay out of the default `tools.bgc_mining` list (`cassis` needs anchor genes, `starfish` the toolkit env or its image); `icsbgc` is in it and runs from its conda env whatever `use_container` says.

## Rule wiring: envs, DAG and adapter subprocesses

- **Every rule declares `conda:`, and its environment is built from a pin.** Snakemake creates it from the explicit conda package list beside the spec (`workflow/envs/<spec stem>.<platform>.pin.txt`) and then runs the spec's `<spec stem>.post-deploy.sh`, which installs the PyPI packages (pinned, hash-checked) and the funsuite package, editable, from the repository root two directories above the copy of the script it runs in `.snakemake/conda/`: run Snakemake from the repository root with the default `--conda-prefix` (`funsuite setup` builds these environments; `docs/installation.md`, “Locked environments”). Mining rules use their tool env (`workflow/envs/<tool>.yaml`), `mibig_blast` uses `workflow/envs/mibig_blast.yaml` (DIAMOND), `chemical_structure` uses `workflow/envs/raichu.yaml` (RAIChU is imported in-process; extra `structure`; BGC-MAP runs in `funsuite-bgc-mac-map` through `FUNSUITE_BGC_MAC_MAP_ENV`), `chemical_classification` uses `workflow/envs/bgc_mac_map.yaml` (extras `ml,bgcmac`), `bioactivity_properties` uses `workflow/envs/admet_ai.yaml` (the upstream `admet_predict` command must be on PATH; extra `structure` for PIKAChU), and `bgc_consolidation` and `bgc_annotate` reference the root environment by name (`conda: "funsuite-bgc-np"`, created from `environment.yml`; BGC Annotate's annotators reach their tools through their `FUNSUITE_<TOOL>_ENV` variables) because its strategy runs the `funsuite consolidate` command (the script imports no package code). A root-level env file cannot carry the `-e ../..` line that Snakemake's copy into `.snakemake/conda/` resolves, hence the name: that environment must already exist when `snakemake --use-conda` runs, which the `onstart` pre-flight requires anyway. Every `workflow/envs/*.yaml` installs the `funsuite` package from the repository root (`pip: -e ../..[<extras>]`, see [Optional dependency groups](installation.md#optional-dependency-groups-extras)), so `funsuite <tool>` resolves inside the rule's env; `tests/test_workflow_patterns.py` checks the extras each env declares against the rules that use it and that `environment.yml` stays the only root spec and carries no third-party tool (no antiSMASH, BiG-SCAPE, DIAMOND, HMMER, AUGUSTUS, bokeh, plotly, raichu, funbgcex, tensorflow, transformers, admet-ai, nor BGC-MAC/BGC-MAP's torch, fair-esm, tensorboard or gradnorm-pytorch).
- **BGC Mining DAG.** `corefinder_annotation`, `mibig_blast` and `bigscape_clustering` consume the active mining directories (`get_primary_mining_dirs` in `workflow/rules/common.smk`). `bgc_consolidation` consumes those plus `results/{sample}/corefinder`, `mibig_blast` and `bigscape` when they are enabled (`get_sample_mining_dirs`), so annotation and GCF clustering always run before consolidation. `bgc_consolidation` only reads `mibig_blast/`, reusing its summary when it records the same search, and writes its own MIBiG summary under `consolidated/`. It reads `corefinder/` only as gene roles (annotations that add no candidate BGC, and only while the run record matches the current antiSMASH regions), and `bigscape_clustering` reads the GenBank files of the mining directories it declares only (`funsuite bigscape --only`, each distinct file once), so its input is the same before and after a consolidation and a leftover directory of a tool no longer in `tools.bgc_mining` is not read. `bgc_consolidation` reads the directories it declares the same way: its script passes their names to `funsuite consolidate --only`, so a leftover `icsbgc/` is not consolidated as a current result, and `mibig_blast` passes the mining directories it declares to `funsuite mibig-blast --only`, so the leftover is not searched against MIBiG either and its summary is the search consolidation would make (consolidation reuses it), while `funsuite consolidate <dir>`, `funsuite bgc-mining` and the web runner, which pass no `--only`, read every tool directory present. It runs the BGC Mining strategy named by `consolidation.strategy` (`consensus`, the only one registered; an unknown name stops the workflow when it is parsed), resolved through `StrategyFactory` like `chemical_structure.engine`, `chemical_classification.method` and `bioactivity_properties.model` for Chemical Structure, Chemical Classification and Bioactivity & Properties: `ConsensusMiningStrategy` runs `funsuite consolidate` with every option the rule holds (thresholds, skip switches, BiG-SCAPE and MIBiG settings, sample metadata, `--cpus`, `--timeout-min`), while `funsuite consolidate`, `funsuite bgc-mining` and the web runner keep calling `consolidate_sample` in-process; the same run, reproduced with `python workflow/scripts/run_consolidation.py results/<sample> --strategy consensus`, is byte-identical to the previous in-process rule apart from timestamps, paths and BiG-SCAPE's own family numbering. `bgc_consolidation` honours `consolidation.mem_mb` and `consolidation.time_min` (defaults 8000, 60) and the optional `consolidation.threads` override; its `threads` are the cores of the BiG-SCAPE run, the DIAMOND threads of the MIBiG search and the thread pools of CoreFinder made inside it.
- **Every available core by default.** No rule carries a thread number: a rule's `threads` is `workflow.cores`, the cores Snakemake was given, so `snakemake --cores 8` runs every heavy rule on 8 and `--cores all` on every core of the host; cap a run with `--cores N`. The only rule that does not take them all is `funbgcex_mining`, which reserves one core (FunBGCeX analyses one genome per process, `-w 1`, and upstream pins its TensorFlow model to one thread). A `threads:` key under a tool's section of `config/config.yaml` is an optional override of that rule (absent by default; it is how rules are made to run side by side, or how a cluster job gets a node's cores). The same default holds for every `funsuite` command (`--cpus`, `--threads` for `starfish`), for a web job (the launcher's slider goes up to the server's CPU count, `GET /api/health` `cpus`) and for the library functions (`cpus=None`); it is defined once, in `available_cpus()` (`src/funsuite_bgc_np/defaults.py`), and a test fails on any new thread-count literal. **Memory is the trade-off**: more threads do not raise a job's peak, but jobs that run side by side add up, so give Snakemake the host's memory (`--resources mem_mb=<RAM in MB>`; each rule declares its `mem_mb`; `chemical_classification.mem_mb` and `chemical_structure.mem_mb` are the measured BGC-MAC/BGC-MAP peaks, which the driver bounds by limiting the memory of each ESM-2 batch, `FUNSUITE_BGC_MAC_MAP_ESM_MB`) and see `config/README.md`, "Threads", for the measured peaks. Results do not change with the thread count (compared at 1 and at the default count in `config/README.md`).
- **Two rules side by side.** With `--cores 10` the default tool list gives f-BGM all ten cores, so FunBGCeX, which needs one, cannot start while f-BGM runs. `threads: 9` under `fbgm:` in `config/config.yaml` (or in a copy passed with `--configfile`) leaves it the tenth: `snakemake -n -p --cores 10 --snakefile workflow/Snakefile --configfile config/config.yaml` then prints `threads: 9` for `fbgm_mining` (`threads: 10` without the key) and no `threads:` line for `funbgcex_mining`, which Snakemake omits when it is 1. Add `--resources mem_mb=24000` (your host's RAM in MB, less what the system needs) to the real run: the two rules declare `mem_mb: 8000` each in `config.yaml`, so 16000 or more lets both start together and less makes Snakemake run them one after the other. Every other rule still takes all ten threads, so only these two overlap; the worked example is in `config/README.md`, "Threads".
- **Threads reach the tool.** Snakemake's `threads` become each tool's own CPU option: antiSMASH `--cpus`, f-BGM `--n_thread_hmmer`/`--n_thread_augustus`, `cassis.pl --num-cpus` (CASSIS and icsBGC), InterProScan `--max-workers`, starfish `annotate -T` and `hmmsearch --cpu`, DIAMOND `--threads`, BiG-SCAPE `--cores` (in `bigscape_clustering` and inside `bgc_consolidation`), CHAMOIS `--jobs`. The torch-based tools have no such option, so the count sets their thread pools instead: `OMP_NUM_THREADS`, `MKL_NUM_THREADS`, `OPENBLAS_NUM_THREADS` (and the Accelerate and NumExpr variables) of the tool's process are set to it before the libraries load, and the BGC-MAC/BGC-MAP driver also calls `torch.set_num_threads`; that covers f-BGM, CoreFinder, BGC-MAP (Chemical Structure), MASPR, BGC-MAC (Chemical Classification) and ADMET-AI (Bioactivity & Properties). FunBGCeX (always `-w 1`) takes no count; RAIChU and the Stachelhaus-NN matcher are single-threaded Python. `funsuite bgc-mining --cpus`, `funsuite chemical-structure|classify|bioactivity --cpus` and the web job's CPU setting reach the same options, the consolidation searches included. The per-tool table is in `config/README.md`.
- **Every tool run has a time limit.** `timeouts.<tool>` in `config/config.yaml` (minutes; defaults in `src/funsuite_bgc_np/defaults.py`, `TOOL_TIMEOUTS_MIN`) is passed to the `funsuite` command as `--timeout-min` and stops the job past it. Commands run in their own process group, so a stopped tool takes its workers with it (SIGTERM, SIGKILL after a grace period), and the job fails naming the tool, the limit and the key to raise. A `funsuite` command that is itself stopped (the time limit of the rule or web step that runs it, a web job's cancel) first stops the tools it runs, whatever thread started them, and refuses to start another (`reporting.stop_commands_on_sigterm`, which `cli.main` holds for every command): it gives them 10 s (`TERMINATE_GRACE_S`) and is given 30 s itself (`FUNSUITE_COMMAND_GRACE_S`; the Snakemake adapters' own 30 s); see `config/README.md` for what each key covers. The standalone `funsuite maspr` has its own key, `timeouts.maspr`, and so has `funsuite paras`, `timeouts.paras`; `funsuite chemical-structure --engine maspr` runs its MASPR driver under `timeouts.chemical_structure`. `funsuite bgc-mining --timeout-min N` gives each BGC Mining tool run and each consolidation search N minutes, and has no `timeouts.` key (Snakemake and the web runner bound each tool by its own key). Version probes, the probes of another interpreter and the health checks (`funsuite setup --check-only`, the pre-flight of a web run) have fixed limits (120 s and 600 s); the interpreter probes and the health checks run in their own process group too. Every child process starts with a closed standard input (`/dev/null`; `run_process` and `PipelineReporter.run_command` in `src/funsuite_bgc_np/reporting.py`), so a tool that asks a question on the terminal meets end-of-file at once instead of waiting for an answer its captured log never shows (FunBGCeX's protein-family prompt was the case that made it visible). `tests/test_workflow_patterns.py` fails on a new `subprocess` call without a limit and on a new `Popen` in `src/` that does not say what its input is.
- **The join of Chemical Structure and BGC Annotate, before Chemical Classification.** The rule `curated_join` (`workflow/rules/curated_join.smk`, script `run_curated_join.py`) is the one rule with an edge from both `chemical_structure` and `bgc_annotate`: it runs `funsuite curated-join results/<sample>` when both have ended and writes `chemical_structure/structure_of_record.json` (the structure of record of each BGC: the curated compound set of an S1 match, the reference compound of an S2 match as an analogue, else the prediction) and the benchmark `chemical_structure/curated_vs_predicted.tsv` (formula, skeleton and Morgan Tanimoto of the prediction against the curated compounds). `chemical_classification` takes the join as an input, so Chemical Classification (and Bioactivity & Properties) wait for BGC Annotate; the predicted scaffold of a curated BGC is classified locally and never sent to ClassyFire or Deep-PK. **The join also re-assembles a matched BGC's structure with MIBiG's A-domain substrates as a ranked alternative** (one subprocess of `funsuite-raichu` through `FUNSUITE_RAICHU_ENV`, only for a BGC whose curated architecture matched, pre-flighted; `funsuite curated-join results/<sample> --skip-reassembly` leaves it out; `curated_reassembly` in `structure_of_record.json`, never the headline, never scored). **Chemical Classification then classifies each curated compound (`curated_classification.py`, `docs/chemical_classification.md` §2.4f):** NP-Classifier (local), ClassyFire (a curated compound is a known, published compound, so it may be sent; stereo-free rule applies) and the backbone rule class, one record per compound in `curated_compounds` beside MIBiG's own `curated_classes`; the BGC's class is the set (`class_set`, `class_disagreement`, no headline compound); the superseded prediction's NP-Classifier classes are only in `predicted_benchmark`; `mibig_chemical_class` of a joined run is MIBiG's `class:subclass` of the S1/S2 donor (empty, with the reason, for an S3/S4 or FunBGCs-only donor) and KnownClusterBlast's `cluster_type` is `kcb_cluster_type`; Bioactivity & Properties profiles each curated compound (one `CuratedCompoundProfile`: PIKAChU, ADMET-AI and Deep-PK on the curated structure, unique SMILES sent once, MIBiG's curated bioactivities beside them as `observed (curated)`, `contradicts_curated` only under an explicit rule: none ships; the superseded prediction's local properties are only in `predicted_benchmark`; `docs/bioactivity_properties.md` §2.4, join rule version 3). Chemical Structure's own report is never rewritten and `chemical_structure` and `bgc_annotate` stay independent in the DAG. Dry run: `snakemake -n --configfile .tests/integration/config/config.yaml`.
- **The merged dataset, last.** The rule `merged_dataset` (`workflow/rules/merged_dataset.smk`, script `run_merged_dataset.py`, a target of every sample) waits for `consolidated/fungi_bgc_consolidated.json` and the report of each step the run makes (`bgc_annotate/bgc_annotate.json` always; `chemical_structure`, `chemical_classification` and `bioactivity_properties` when their `tools:` list names them) and runs `funsuite merge-reports`, which writes `results/{sample}/merged/fungi_bgc_merged.json`. No rule rewrites `consolidated/fungi_bgc_consolidated.json`, because `chemical_structure` and `bgc_annotate` take it as an input: measured with a real dry run on a five-step tree (default rerun triggers), rewriting it plans those two rules, `chemical_classification`, `bioactivity_properties` and `merged_dataset` again ('updated input files'); rewriting the merged dataset, or running the rule again, plans nothing. The rule has no config section, runs no tool (the `onstart` gate has nothing to verify for it) and uses one core.
- **Run logs beside the rule log.** Every adapter and strategy passes `--log-dir <directory of the rule's log>` (`logs/<sample>/`) to the `funsuite` command it runs (`log_dir_options` in `workflow/scripts/adapters/base.py`, added to the command by each adapter and by `run_step_command` for the strategies), so the command's `run-<timestamp>-<pid>/` log directory is made next to `logs/<sample>/<rule>.log` and not in Snakemake's working directory; `tests/test_workflow_patterns.py` runs every registered adapter and strategy and fails for a command line without it. The `onstart` gate makes no run directory (it only verifies). See *Where the run logs go*.
- **Adapter subprocesses run in the rule's environment only.** `ToolAdapter._execute_command` (`workflow/scripts/adapters/base.py`) builds the subprocess environment from the activated prefix (`CONDA_PREFIX`, else `sys.prefix`): `PATH` is `<prefix>/bin` followed by the system directories, the launching shell's `PATH` is never merged, and `PYTHONPATH`/`PYTHONHOME` are dropped. A binary missing from that environment aborts with `binary '<name>' is not present in environment '<env>'` instead of being picked up from another environment; nothing is downloaded at run time. Other variables, including the `FUNSUITE_*` overrides, are kept. A tool whose runtime lives in a helper env is reached that way: `FUNSUITE_MEME_DIR` (CASSIS), `FUNSUITE_MASPR_ENV` (MASPR) and `FUNSUITE_STARFISH_ENV` (starfish).
- **Rule scripts run behind Snakemake's preamble.** `script:` writes its preamble above the script source, so no `workflow/scripts/run_*.py` may start with `from __future__ import ...` (a `SyntaxError` at job start that `snakemake -n` never shows), and the wiring test compiles every `script:` target with a statement prepended.
- **Wiring test.** `tests/test_workflow_patterns.py` checks that every rule's `script:` and `conda:` file exists, that every `tool_name=` / `get_adapter(...)` is registered in `ToolAdapterFactory`, that the annotation rules do not depend on their own output, and that the consolidation strategy emits only flags that `funsuite consolidate`'s real parser accepts, each option once and with the configured value (an empty config passes just the mandatory arguments, so the command's own defaults apply; the package's `consolidate_sample` names every option and has no `**kwargs`, so an unknown keyword there is a `TypeError`), that `consolidation.strategy` names a registered strategy in both shipped configs and that an unknown name stops the workflow when it is parsed.

## Integration Test Suite

Verify the pipeline on the minimal synthetic test dataset:

```bash
snakemake -n --snakefile workflow/Snakefile --configfile .tests/integration/config/config.yaml
```

## Centralized Configuration (`config/config.yaml`)

Tools, computational resources, and stage parameters are configured in `config/config.yaml`:

```yaml
# Every key is checked when the workflow is parsed: an unknown one, at the top level or inside any
# section (`chemical_structure.engin`), stops the run, naming its path and the keys its section takes
samples: "config/samples.tsv"   # your copy of config/samples.example.tsv (git-ignored); see "Sample sheet" above

tools:             # one list per step, named by its function
  bgc_mining:
    - antismash
    - fbgm          # Optional: include f-BGM in BGC Mining
    - funbgcex      # Optional: include FunBGCeX in BGC Mining
    # InterProScan and SMIPS are no BGC Mining tools: interproscan_ingest below runs them on the BGC proteins
    # - cassis      # Wired: upstream cassis.pl per anchor; set cassis.anchors or cassis.anchors_file first
    - icsbgc        # Optional: include ICS BGC pipeline in BGC Mining
    # - starfish    # Single-genome Gene Finder chain; needs the toolkit env and FUNSUITE_STARFISH_ENV that `funsuite setup` creates
    - corefinder    # Post-consolidation: annotate all consolidated BGC clusters
    - consolidate   # BGC Mining consensus consolidation
  bgc_annotate:     # BGC Annotate's annotators (it runs on every sample; [] runs none)
    - antismash_harvest        # every annotation of the BGC Mining antiSMASH run, no tool runs (needs antismash above)
    - interproscan_ingest      # InterProScan 6 (every installed member, GO terms, pathways) and SMIPS on the BGC proteins; needs `funsuite setup --tools interproscan,smips` and a container engine that answers
    - context_ingest           # the CoreFinder, BiG-SCAPE, MIBiG, FunBGCeX, core-gene and starfish captain context of the consolidated report
    - reference_homology       # DIAMOND against MIBiG, MITE, Swiss-Prot Fungi and FunBGCs on the BGC proteins, the E1 path (needs `funsuite setup --tools refhits`)
    - eggnog_mapper            # eggNOG-mapper v3 with eggNOG 7 on the BGC proteins: orthologous groups, KEGG, COG, GO and EC by orthology (needs `funsuite setup --tools eggnog`, about 46 GB; searched on its Fungi-only database, `bgc_annotate.eggnog_mapper.sensitive: true` asks for the sensitive search)
    - kofamscan                # KofamScan 1.3.0 on the BGC proteins: the KEGG orthologs each profile's own score threshold assigns (needs `funsuite setup --tools kofamscan`, 1.5 GB download, 7.2 GB installed; KEGG data, see NOTICE)
    - dbcan                    # run_dbcan 5.2.9 on the BGC proteins: CAZy families two of its three methods name, dbCAN-sub subfamilies and substrates (needs `funsuite setup --tools dbcan`, about 7.4 GB)
    - localization             # signal peptides and topology of interproscan_ingest's run, PTS1/PTS2 rules, DeepLoc 2.1 when your licensed copy is installed (needs interproscan_ingest)
    - transcription_factors    # the project's TF domain list on interproscan_ingest's run, Zn2Cys6 subtypes, DIAMOND against known regulators (needs interproscan_ingest and `funsuite setup --tools tf_known_regulators`)
    - catalytic_integrity      # the integrity check: cited residue rules on hmmalign alignments of interproscan_ingest's Pfam domains (catalytic integrity for an enzyme, domain integrity for the others), one label per domain (needs interproscan_ingest and `funsuite setup --tools catalytic_integrity`)
    - p450                     # P450 PANTHER clades, MMseqs2 project groups with stable ids, CYP51/CYP61 housekeeping classes, reductase fusions (needs interproscan_ingest and `funsuite setup --tools mmseqs2`)
    - ec_predictor_hitec       # EC numbers predicted by HIT-EC 2.0.0, the ML voter of the EC consensus (`bgc_annotate.hitec.enabled: false` removes it; needs `funsuite setup --tools hitec`)
    - contp                    # ConTP 1.0.0 (a non-commercial licence): the nearest TC prototype and substrates, a vote of the role transport (`bgc_annotate.contp.enabled: false` removes it; needs `funsuite setup --tools contp`)
    # cupp is opt-in: `bgc_annotate.cupp.enabled: true` adds it (or list it here); needs `funsuite setup --tools cupp`
  chemical_structure:
    - chemical_structure       # Chemical Structure Prediction (structure route, Stachelhaus-NN, RAIChU, BGC-MAP)
  chemical_classification:
    - chemical_classification  # Chemical Classification (NP-Classifier, ClassyFire, MIBiG-hit and rule-based class; BGC-MAC and CHAMOIS are opt-in, see chemical_classification.bgc_mac / .chamois)
  bioactivity_properties:
    - bioactivity_properties   # Bioactivity and Properties (PIKAChU molecular weight, ADMET-AI)

chemical_structure:
  engine: "ensemble" # Options: ensemble, raichu, maspr (upstream MASPR, local batch driver; set maspr_env or FUNSUITE_MASPR_ENV)

chemical_classification:
  method: "bgc_mac"  # Options: bgc_mac (any other name aborts the run)

bioactivity_properties:
  model: "ensemble"  # Options: ensemble (any other name aborts the run)

timeouts:            # Minutes one run of a tool may take; past it the job fails
  antismash: 2880
  chemical_classification: 1440  # ... one key per tool and step, see config/README.md
```

Enable specific tools dynamically on the command line:

```bash
snakemake -n --config 'tools={"bgc_mining": ["antismash", "fbgm", "consolidate"]}'
```
