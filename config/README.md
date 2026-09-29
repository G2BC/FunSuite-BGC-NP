# FunSuite-BGC-NP Configuration Guide

This directory contains the central configuration files for FunSuite-BGC-NP.

## Files

- **`config.yaml`**: Main workflow configuration parameters, resource allocations, active tool lists, and strategy selections.
- **`samples.tsv`**: Sample sheet defining sample IDs, genome input paths, and sequence formats (`genbank`, `fasta_gff`). Optional columns `organism`, `strain`, `taxonomy` (`;`-separated lineage) and `tax_id` (`taxon:NNN` or a bare integer) are forwarded to the `bgc_consolidation` rule as explicit taxonomic metadata; they override the GenBank `ORGANISM`/`source` fields and are the only way a FASTA+GFF3 sample gets organism metadata (nothing is scraped from FASTA or GFF3 headers). Blank cells are ignored.

## Configuration Sections

### Tool thresholds: one default each (T62)

Every tool threshold has one default, in `src/funsuite_bgc_np/defaults.py` (`TOOL_DEFAULTS`): `antismash.annotation_profile`; `fbgm.pred_score_top_ratio`, `pred_score_threshold`, `n_submodel`; `funbgcex.mode`, `gap`, `bgc_gap`, `min_length`, `num_checked`, `min_identity`, `additional_genes`; `icsbgc.evalue`; `mibig_blast.evalue`; `bigscape.cutoff`, `classify`; `consolidation.min_overlap_bp`, `min_overlap_fraction`. `config.yaml` states the same values under the same names (a test keeps them equal), and the `funsuite` flags take their defaults from that table. The value flows config → rule params → adapter → `funsuite` flag → package: an adapter or rule passes a flag only when its key is set, so a key removed from `config.yaml` (or set to `null`) runs with the table's default, exactly as the CLI does. The web runner reads no `config.yaml` and passes none of these values, so it runs with the package's own function defaults (`run_fbgm`, `run_funbgcex`, `consolidate_sample`, ...), which read the same table (T97; a test imports the package against a table of sentinels to prove that no signature keeps a literal copy). `mibig_blast.evalue` is antiSMASH KnownClusterBlast's fixed 1e-5 (`mibig_blast.KCB_EVALUE`, the upstream reference; a test keeps the table equal to it). The CASSIS, starfish and MASPR thresholds keep their single constant in their own module (`CASSIS_DEFAULT_*`, `STARFISH_DEFAULT_SKETCH_MERGE_BP`, `MASPR_DEFAULT_K`/`_FLANK`), which the same test compares with `config.yaml`.

Snakemake reruns a rule whose params changed: after updating to this layout, `fbgm_mining` and `funbgcex_mining` (new keys in their sections) and `bgc_consolidation` (new `bigscape_cutoff`, `bigscape_classify` and `mibig_evalue` params) are reported as `Params have changed since last execution` once, although no value changed. Add `--rerun-triggers mtime input code software-env` to that one run to keep existing outputs.

### `timeouts`: one time limit per tool (T88)

The longest one run of a tool or step may take on one sample, in minutes. Every key has one default, in `src/funsuite_bgc_np/defaults.py` (`TOOL_TIMEOUTS_MIN`), which `config.yaml` states (a test keeps them equal): `antismash` 2880; `fbgm`, `funbgcex`, `smips`, `starfish`, `corefinder`, `mibig_blast`, `bigscape` 1440; `icsbgc` and `cassis` 2880 (every `cassis.pl` anchor of the sample together); `consolidation` 2880 (the DIAMOND, BiG-SCAPE and CoreFinder runs made inside `bgc_consolidation`); `step2`, `step3`, `step4` 1440 (the BGC-MAP, BGC-MAC + CHAMOIS and ADMET-AI runs of Steps 2–4); `bgc_mac_map`, `admet_ai` and `chamois` 1440 (the standalone `funsuite bgc-mac`/`bgc-map`, `funsuite admet-ai` and `funsuite chamois`). They are hang guards, far above the slowest runs measured (a 30-BGC genome takes about 1 h in Step 2 and in Step 3 on a laptop; `cassis.pl` about 40 min per anchor upstream).

The value flows config → rule script → adapter or strategy → `funsuite <command> --timeout-min` → package, like the thresholds above. Each rule script reads its key from the Snakemake config (not as a rule param, so changing a limit never reruns a finished job), stops the job's command past it and passes it on as `--timeout-min`; the `funsuite` command bounds every external program it runs by it (one budget for the whole run: the anchors of `cassis`, the steps of the starfish chain, InterProScan then `smips.pl`). Past the limit the running program and every process it started (its process group) get SIGTERM, then SIGKILL 10 s later, and the job fails with an error naming the tool, the limit and the key to raise; a stopped run never yields a partial result. The one exception is CoreFinder inside consolidation: as for any CoreFinder failure (T42), the consolidated report is written with `metadata.corefinder.status: failed` and the error. A key left out (or `null`) adds no job limit and the command applies the table default; an unknown key or a value that is not a positive number stops the workflow when it is parsed (`TIMEOUT_CONFIG_KEYS` in `workflow/rules/common.smk`). The CLI takes the same limit as `--timeout-min` on each of these commands; the web runner uses the table defaults. These limits are separate from each section's `time_min`, which only reserves time with a cluster scheduler.

Not covered by these keys: the MASPR server (its `step2.maspr_startup_timeout` and a 900 s request timeout), the NPClassifier, ClassyFire and Deep-PK web services (their own `timeout_s` / `poll_timeout_s` / `job_timeout_s`), version and health probes (a fixed 120 s, or the probe's own shorter limit) and installation commands of `funsuite setup` (a fixed 6 h per clone, download, extraction, image pull or environment build: `INSTALL_TIMEOUT_S`). Containers that Nextflow starts for InterProScan belong to the container engine, not to the process group: Nextflow stops them when it is terminated.

### `samples`
Path to the tab-delimited sample sheet (default: `config/samples.tsv`).

### `tools`
Defines active tools to run across the four pipeline stages:
- **`step1`**: Candidate cluster discovery and consolidation tools (`antismash`, `fbgm`, `funbgcex`, `icsbgc`, `cassis`, `smips`, `starfish`, `corefinder`, `mibig_blast`, `bigscape`, `consolidate`). `starfish` runs the single-genome Gene Finder chain of the upstream toolkit (`T30`: `annotate → consolidate → sketch` + the captain-family `hmmsearch`; candidate captains only, no element boundaries). Its only option is `starfish.sketch_merge_bp` (`starfish sketch -m`, default 10000); any other key is refused, and no key can add comparison genomes or a BLAST database. The `egluckthaler::starfish` 1.1.0 package is linux-64 only, so `starfish` is not in the default list. It lives in the helper env `workflow/envs/starfish_toolkit.yaml` (conda env `funsuite-starfish-toolkit`). Export `FUNSUITE_STARFISH_ENV` (that env's prefix or `bin/`) before running `snakemake`, `funsuite starfish` or `funsuite mine` (`T79`). The variable survives the adapter's `PATH` rebuild, so the `starfish_mining` rule and the `onstart` gate both find the toolkit there. The `starfish.def` image sets the variable itself. There is no config key for it. `cassis` runs the upstream `cassis.pl` once per anchor gene (`T32`; consolidation reads its clusters since `T33`): set `cassis.anchors` / `cassis.anchors_file` and `cassis.meme_bin_dir` (or `FUNSUITE_MEME_DIR`) first; it needs anchor genes, so it is not in the default list. `icsbgc` (in the default list) runs the PF05141 anchor scan and then the upstream `cassis.pl` around every anchor it finds (`T36`): it needs the same Perl stack (`workflow/envs/icsbgc.yaml` + `icsbgc.post-deploy.sh`) and MEME location (`icsbgc.meme_bin_dir` / `FUNSUITE_MEME_DIR`) as `cassis`, or `icsbgc.skip_cassis: true` for the anchor scan alone. `smips` runs InterProScan 6 on the proteome and the upstream `smips.pl` on its TSV (`T35`, `T80`): InterProScan 6.0.2.2 is a Nextflow pipeline (Nextflow 26.04.3 + Java 17 from `workflow/envs/smips.yaml`) whose member tools run in linux/amd64 containers under the host's Docker, Podman, Apptainer or SingularityCE. `funsuite setup` installs the pipeline, the InterPro 110.0 data of the five SMIPS member databases (about 1.9 GB compressed) and the member-tool images into `third_party/interproscan-6.0.2.2/`, and downloads nothing on a host without a container engine. `smips.interproscan` (an install directory made by `funsuite setup`) names another install and overrides `FUNSUITE_INTERPROSCAN_DIR` and that default; `smips.interproscan_tsv` (a TSV computed elsewhere for the same proteins; InterProScan 5 and 6 layouts both work) skips InterProScan, so its install, Nextflow and a container engine are not required; `smips.applications` (the `--applications` member databases, default the set `smips.pl` uses; InterProScan 5 spellings still resolve; databases outside the installed set are refused because InterProScan 6 would download their data at run time) and `smips.precalc_lookup` (`true` re-enables the online Matches API lookup; default off, `--no-matches-api`) are passed to the rule. The Snakemake `onstart` pre-flight honours all of them exactly as the CLI does. `smips` is not in the default list; its `<sample>_smips_anchors.txt` is a ready-made `cassis.anchors_file`.
- **`step2`**: Chemical structure prediction (`structure`).
- **`step3`**: Chemotaxonomy classification (`classify`).
- **`step4`**: Bioactivity and ADMET scoring (`bioactivity`).

Every name in these lists is verified by the Snakemake `onstart` pre-flight (`preflight_check_tools`) before any job runs. Step names expand to the real tools they call (`structure` → Stachelhaus-NN matcher + RAIChU + BGC-MAP, `classify` → BGC-MAC, `bioactivity` → `pikachu-chem`, `consolidate` → `biopython` + `pydantic`); a tool is ready only with its binaries, packages and weights present, and an unknown name aborts the run. Nothing is downloaded or pip-installed at this stage: run `funsuite setup` first, and create the environments below.

Each name maps to a **wrapped** upstream tool, a **FunSuite heuristic** that stands in for one (its values carry `method: funsuite-heuristic:<name>`) or a tool that is **not integrated** yet (its fields stay `null`). The per-tool status and the reference paper of every tool are listed in the root `README.md` under "Tool integration status & references".

### `cassis`

Options of the upstream `cassis.pl` (Wolf et al. 2016), passed verbatim by the `cassis_mining` rule through `funsuite cassis`; every value defaults to the upstream default. `anchors` (list of gene IDs as in the annotation, e.g. locus tags), `anchors_file` (one ID per line; `#` comments) and/or `anchors_from_smips: true` (the anchors SMIPS lists in `results/<sample>/smips/<sample>_smips_anchors.txt`, per sample; needs `smips` in `tools.step1`, and `cassis_mining` then takes the sample's `smips_mining` output as input so SMIPS runs first) are **required**: `cassis.pl` predicts the cluster around one anchor gene per run and has no genome-wide mode, so an active `cassis` without any of them stops the workflow when it is parsed, before any job runs. `cassis.pl` runs with the perl of the `funsuite-cassis` environment named by `FUNSUITE_CASSIS_ENV` (stored by `funsuite setup` and inherited by the rule), else with the perl of the rule environment. `gap_length` is `--gap-length` (0–5), `frequency` is `--frequency` (integer percentage of promoters, 1–99; the former fraction key `max_frequency` is still accepted and converted), `meme_evalue` is `--meme` and `fimo_pvalue` is `--fimo`. `meme_bin_dir` names the `bin/` directory of the `funsuite-meme` environment (`workflow/envs/meme.yaml`, MEME Suite 4.12.0) when `meme`/`fimo` are not on `PATH`; it is the same setting as `FUNSUITE_MEME_DIR`. `threads` becomes `--num-cpus`. Runtime is about 40 min per anchor with 2 CPUs upstream. Consolidation (`funsuite consolidate`, the `bgc_consolidation` rule) reads the cluster `cassis.pl` reported for each anchor (`results/<sample>/cassis/<anchor>/CLUSTER/<first>_to_<last>/`) into `cassis_boundaries` and a `CASSIS` evidence record (T33).

### `fbgm`

Options of the upstream `f-bgm.py` (f-BGM, Zhou et al. 2025; clone pinned at `1d5430b` by `funsuite setup`, `T46`), passed by the `fbgm_mining` rule through `funsuite fbgm`.

| Key | Default | Meaning |
| --- | --- | --- |
| `pred_score_top_ratio` | `0.01` | `--pred_score_top_ratio`: peptides ranking in this top ratio are BGC members. Upstream sets no default for either score option; this is FunSuite's. |
| `pred_score_threshold` | `null` | `--pred_score_threshold`: peptides scoring above it are BGC members; when set it takes precedence over `pred_score_top_ratio`. `null` leaves it unset. |
| `n_submodel` | `16` | `--n_submodel` (1–16). |
| `fbgm_script` | `""` | Path to another `f-bgm.py` checkout (it must be at `1d5430b` with the setup edits and `model/` / `external_file/` beside it); empty uses `third_party/fbgm/source/`. |
| `threads` | `4` | Rule threads, passed as `--cpus` and from there to `--n_thread_hmmer` and `--n_thread_augustus`. |

The rule runs in `workflow/envs/fbgm.yaml` (`funsuite-fbgm`). Only the newest `results/<sample>/fbgm/prediction_result/<unix time>/putative_BGC.csv` is consolidated; see the f-BGM section of the root `README.md`.

### `funbgcex`

Options of the upstream `funbgcex` 1.0.1 CLI (Tang & Matsuda 2024; the pinned wheel that `workflow/envs/funbgcex.yaml` installs), passed by the `funbgcex_mining` rule through `funsuite funbgcex`. The numeric defaults are upstream's own (`funbgcex/main.py`).

| Key | Default | Meaning |
| --- | --- | --- |
| `mode` | `"all"` | `-m`: `all`, `ripps`, `target`, `pfam`, `sre` or `human`. |
| `gap` | `2500` | `-g`: maximum gap (bp) between two adjacent genes of a cluster without detected correlation. |
| `bgc_gap` | `15000` | `-bg`: maximum gap (bp) between two adjacent genes with only a weak correlation. |
| `min_length` | `200` | `-ml`: minimum protein length for biosynthetic protein detection. |
| `num_checked` | `20` | `-n`: genes checked around the core/target genes. |
| `min_identity` | `50` | `-mi`: minimum identity (%) for a duplicated protein. |
| `additional_genes` | `0` | `-ag`: genes added outside a predicted BGC. |
| `funbgcex_script` | `""` | `--funbgcex-script`: another FunBGCeX entrypoint, not version-checked, so its evidence is labelled `upstream:funbgcex@unknown`; empty runs the pinned package. |
| `threads` | `2` | Rule threads only (a reservation). There is no workers key: one GenBank file is staged and upstream always runs with `-w 1`, because FunBGCeX 1.0.1 drops a genome whose analysis crashes when `-w` > 1 and then reports "no BGC found" (`T74`). |

The rule runs in `workflow/envs/funbgcex.yaml` (`funsuite-funbgcex`). An incomplete `results/<sample>/funbgcex/` (no `allBGCs.csv`) has upstream's and the wrapper's entries removed before the rerun, so stale per-genome `BGCs.csv` files are not merged into the new summary.

### `icsbgc`

The PF05141 anchor scan followed by the upstream `cassis.pl` around every anchor (Fungal_ICSBGCs, Nickles et al. 2023; `T36`), through `funsuite icsbgc`. The `cassis.pl` cut-offs are upstream's (`--meme 1.0e+005 --fimo 0.00006 --frequency 14 --gap-length 2 --prediction`) and are not configurable; the borders are the first row of each `<anchor>_all_predictions.csv`, as upstream's `CassisToClusters.py` reads them.

| Key | Default | Meaning |
| --- | --- | --- |
| `evalue` | `1.0e-4` | pyhmmer E-value threshold of the `PF05141` anchor scan. |
| `skip_cassis` | `false` | `true` passes `--skip-cassis`: the anchor scan runs alone, every locus is its anchor CDS with `boundary_method = not_computed`, and perl, the CASSIS clone and MEME/FIMO are dropped from the pre-flight (the Snakemake `onstart` gate honours it). |
| `meme_bin_dir` | `""` | `bin/` of the `funsuite-meme` environment (`workflow/envs/meme.yaml`) when `meme`/`fimo` are not on `PATH`; the same setting as `FUNSUITE_MEME_DIR`. |
| `threads` | `2` | `cassis.pl --num-cpus` (parallel MEME/FIMO processes per anchor). |

The rule runs in `workflow/envs/icsbgc.yaml` (`funsuite-icsbgc`: pyhmmer plus the same Perl modules as `cassis.yaml`; `icsbgc.post-deploy.sh` installs the four CPAN-only ones at environment creation) or in the `containers.icsbgc` image. Output: `results/<sample>/icsbgc/` with the locus files, `<sample>_ics_summary.{tsv,json}` and `boundaries/`, the `cassis.pl` working directory (deliberately not named `cassis`, so consolidation never reads it as a second CASSIS run).

### `use_container` and `containers`

Off by default (`use_container: false`). Set it to `true` to run starfish and CASSIS inside Apptainer images on a Linux/HPC host: starfish (the image installs `egluckthaler::starfish`, published for `linux-64` only) and CASSIS (`gnick18/cassis2`, `linux/amd64` only). Without it those rules run on the conda envs `funsuite setup` builds, on Linux and on macOS (osx-64 under Rosetta 2 on Apple silicon; the starfish toolkit from its package recipe on macOS). The affected rules are `starfish_mining`, `cassis_mining` and `icsbgc_mining` (`cassis.pl` delimits every PF05141 anchor, `T36`); every other rule keeps its conda env. `smips_mining` has no container entry (`T80`): InterProScan 6 starts each member tool in its own container, so the rule runs on its conda env and drives the host's container engine.

`containers:` maps each of those three tool names to an image. The shipped values are local `.sif` paths, because the images are built during installation and never downloaded during a run (AGENTS.md mandatory rule):

```bash
apptainer build containers/starfish.sif      workflow/containers/starfish.def
apptainer build containers/cassis2.sif       workflow/containers/cassis2.def
```

For a tool listed in `tools.step1`, the workflow stops when it is parsed (a dry run included) if its entry is a URI such as `docker://…` (Snakemake would pull it when the run starts, before any pre-flight) or a `.sif` that does not exist; the message names the entry and its `apptainer build` command. An **empty** entry means "this rule needs no container" and keeps it on its conda env (set `containers.icsbgc: ""` together with `icsbgc.skip_cassis: true` to run the pure-pyhmmer anchor scan on the host). A **missing** entry for a tool listed in `tools.step1` aborts the run with a diagnostic rather than silently falling back to the host binary. With an image, `cassis.meme_bin_dir` / `icsbgc.meme_bin_dir` must be empty: the job would otherwise use that host directory instead of the image's MEME.

**Pre-flight (T81).** The `onstart` gate verifies these tools in two parts: their assets, clones and packages on the host, and their programs inside the image, by running the local `.sif` once with `apptainer exec` (or `singularity exec`) as Snakemake runs the job: `starfish`, `metaeuk`, `hmmsearch` and `bedtools` in `$FUNSUITE_STARFISH_ENV/bin` for starfish; for cassis and icsbgc a `perl` (`$FUNSUITE_CASSIS_ENV`, else `PATH`) that loads the modules `cassis.pl` imports, plus `meme` and `fimo` (`$FUNSUITE_MEME_DIR`, then `PATH`). Nothing is pulled or built. A host without `apptainer` or `singularity`, an image that does not start or lacks a program, and `use_container: true` without `--use-apptainer` all stop the run before any job; the host's own toolkit is never checked instead. Snakemake's `--apptainer-args` reach the probe as they reach the job.

Run the workflow with `--use-apptainer`, adding `--use-conda` so the rule's environment (and the `funsuite` package it installs) is created inside the image:

```bash
snakemake --snakefile workflow/Snakefile --configfile config/config.yaml --cores 4 \
  --use-conda --use-apptainer --config use_container=true
```

The images are **unverified**: neither definition has been built with Apptainer, and the macOS development host has none (the gate itself ran with Apptainer 1.5.4 inside a Docker container, against stand-in images). The published `gnick18/cassis2` image lacks every Perl module `cassis.pl` imports (inspected with Docker, T81), so the gate refuses `cassis` and `icsbgc` in `cassis2.sif` until an image that carries them exists (T103). See the header of each `workflow/containers/*.def` and the README section "Containers for starfish and CASSIS" for what still has to be confirmed on a Linux/HPC host.

### Environments

Python packages are installed only when an environment is created from its spec, which `funsuite setup` does during installation (the named tool environments, then Snakemake's copy of every rule environment), and never at run time. The root spec is `environment.yml` (conda env `funsuite-bgc-np`: biopython 1.81, pyhmmer ≥ 0.12, conda-forge rdkit for ClassyFire, Python ≥ 3.11, the funsuite package; no third-party tool and no torch); it is the environment Snakemake itself runs in, and the `bgc_consolidation` rule references it by name. Every other rule runs in its own `workflow/envs/<tool>.yaml`, created by `snakemake --use-conda`. antiSMASH 8.0.4, DIAMOND, BiG-SCAPE 2.0.3 and f-BGM (with AUGUSTUS) live only in their own environments (`antismash.yaml`, `mibig_blast.yaml`, `bigscape.yaml`, `fbgm.yaml`), which `funsuite setup` also creates as `funsuite-antismash`, `funsuite-mibig-blast`, `funsuite-bigscape` and `funsuite-fbgm` and records in `FUNSUITE_ANTISMASH_ENV`, `FUNSUITE_MIBIG_BLAST_ENV`, `FUNSUITE_BIGSCAPE_ENV` and `FUNSUITE_FBGM_ENV` in the root environment: the `onstart` pre-flight and `bgc_consolidation` (which runs MIBiG BLAST and BiG-SCAPE) reach them through those variables, so start `snakemake` from the root environment activated after `funsuite setup`. The antiSMASH databases are in `third_party/antismash/databases` (or `FUNSUITE_ANTISMASH_DIR`), outside every environment, and every antiSMASH run passes them as `--databases`. Four tools exist only in their own environment because their pins conflict with antiSMASH's biopython or carry their own heavy stack: `structure` (Step 2) runs in `workflow/envs/raichu.yaml` (`raichu==1.0.2` via `raichu.post-deploy.sh`), `funbgcex` in `workflow/envs/funbgcex.yaml` (`funbgcex==1.0.1` via `funbgcex.post-deploy.sh`, with its requirements resolved against the env file: biopython ≥ 1.85, pandas < 3, TensorFlow 2.21.0), `corefinder` in `workflow/envs/corefinder.yaml` (transformers pinned to 4.41.2, the BGC-Finder freeze; the ESM-2 embedder is prefetched by `funsuite setup` and runs use `HF_HUB_OFFLINE=1`) and `bioactivity` (Step 4) in `workflow/envs/admet_ai.yaml` (`admet-ai==2.0.1` from pip, weights inside the wheel; PyPI rdkit because chemprop's `cuik_molmaker_pin` links against it). BGC-MAC / BGC-MAP (torch, fair-esm, the `ml` / `bgcmac` extras) lives only in `workflow/envs/bgc_mac_map.yaml`, the `step3_chemical_classification` rule environment, which `funsuite setup` also creates as `funsuite-bgc-mac-map` and records in `FUNSUITE_BGC_MAC_MAP_ENV`: the Step 2 rule (in `raichu.yaml`, which no longer carries torch) scores its SMILES with the BGC-MAP batch driver run with that environment's interpreter (T85). CHAMOIS (T51) lives only in the helper environment `workflow/envs/chamois.yaml` (`funsuite-chamois`, bioconda `chamois=0.2.2`, no funsuite package), recorded in `FUNSUITE_CHAMOIS_ENV`: the Step 3 rule's `funsuite classify` runs `chamois` from its `bin/` and reads its output with its interpreter, so the variable must be set in the shell that starts `snakemake` (the rule environment inherits it). The `onstart` pre-flight runs in the root environment: it reaches FunBGCeX, CoreFinder, ADMET-AI, BGC-MAC/BGC-MAP and CHAMOIS through `FUNSUITE_FUNBGCEX_ENV`, `FUNSUITE_COREFINDER_ENV`, `FUNSUITE_ADMET_AI_ENV`, `FUNSUITE_BGC_MAC_MAP_ENV` and `FUNSUITE_CHAMOIS_ENV`, which `funsuite setup` stores there too (binaries in the env's `bin/`, packages probed in its interpreter; T86, T85), while RAIChU's packages are verified inside its own env (`conda run -n funsuite-raichu funsuite setup --check-only --tools raichu`). `cassis` needs two more environments created during installation: `workflow/envs/cassis.yaml` (`funsuite-cassis`: perl and the modules `cassis.pl` imports; run `conda run -n funsuite-cassis sh workflow/envs/cassis.post-deploy.sh` once after a manual create for the four CPAN-only modules) and the helper env `workflow/envs/meme.yaml` (`funsuite-meme`: MEME Suite 4.12.0, linux-64 only, no funsuite package), whose `bin/` is named by `cassis.meme_bin_dir` or `FUNSUITE_MEME_DIR`.

### `mibig_blast`
Parameters of the `mibig_blast` rule (`funsuite mibig-blast` in the CLI): `evalue` (1.0e-5, antiSMASH's DIAMOND E-value; another value makes the ranking differ from antiSMASH's; `bgc_consolidation` passes the same value to the search it makes itself, `funsuite consolidate --mibig-evalue`), `database_dir` (`""`) and the scheduling keys `threads`, `mem_mb`, `time_min`. The rule runs DIAMOND from `workflow/envs/mibig_blast.yaml` against antiSMASH's KnownClusterBlast database and writes only `<sample>_mibig_blast.tsv` and `<sample>_mibig_blast.json` into its output `results/<sample>/mibig_blast`; it never writes `results/<sample>/consolidated/`, the output of `bgc_consolidation` (T73). A MIBiG error fails the job. `database_dir` names the database (a `knownclusterblast/<version>` directory or an antiSMASH database root, as `--mibig-dir`); empty keeps the antiSMASH databases `funsuite setup` downloaded (`third_party/antismash/databases`, or `FUNSUITE_ANTISMASH_DIR`). When set, the `onstart` block exports it as `FUNSUITE_MIBIG_DIR`, so the pre-flight gate verifies that directory (jobs started by the local executor inherit it, including the search inside `bgc_consolidation`), and the adapter passes it to the rule as `--mibig-dir`. An explicit directory is used alone, never replaced by the default, and nothing is downloaded into it.

### `bigscape`
Parameters of the `bigscape_clustering` rule (`funsuite bigscape` in the CLI): `cutoff` (0.30, BiG-SCAPE `--gcf-cutoffs`), `classify` (`category`, the upstream default; `class` or `legacy`: BiG-SCAPE `--classify`), and the scheduling keys `threads`, `mem_mb`, `time_min`. The rule runs BiG-SCAPE 2.0.3 in `workflow/envs/bigscape.yaml` with the run label `funsuite`; the pre-consolidation run inside `bgc_consolidation` uses its own label `funsuite_candidates` and the same `cutoff` and `classify` (`funsuite consolidate --bigscape-cutoff` / `--bigscape-classify`), and the report records the cutoff it ran in `metadata.bigscape.cutoff`. Before T62 that run was always at 0.30 and `category`, whatever this section said.

### `consolidation`
Parameters of the `bgc_consolidation` rule (`funsuite consolidate` in the CLI): `min_overlap_bp` (default 1), `min_overlap_fraction` (0.0), `skip_bigscape`, `skip_mibig_blast`, `skip_corefinder` (all `false`), `threads` (4: the cores of the BiG-SCAPE run and the DIAMOND threads of the MIBiG search that consolidation makes itself, `funsuite consolidate --cpus`; T88, before which the rule reserved 1 thread and both ran with a fixed 4), and the scheduling keys `mem_mb` (8000), `time_min` (60). The rule also passes `bigscape.cutoff`, `bigscape.classify` and `mibig_blast.evalue` to the BiG-SCAPE run and the MIBiG search that consolidation makes itself; they stay in their own sections, not here. Any other key in the `consolidation:` section stops the workflow when it is parsed, naming the key, so a typo or a removed setting is never ignored silently (`CONSOLIDATION_CONFIG_KEYS` in `workflow/rules/common.smk`). The Starship element distance cutoff was removed in T90: a single-genome starfish run has no element to link, and the nearest candidate captain is reported with no cutoff (T77). In Snakemake the rule depends on the output directory of every other active `step1` entry, including `corefinder`, `mibig_blast` and `bigscape`, so those run first; `corefinder`, `mibig_blast` and `bigscape` themselves depend only on the mining tools.

### `step2.engine`
Chemical structure prediction strategy:
- `ensemble`: antiSMASH A/AT-domain specificities (Stachelhaus-NN code matching for A domains antiSMASH left unassigned), RAIChU enzymatic assembly and BGC-MAP scoring.
- `raichu`: Enzymatic peptide/RiPP assembly.
- `maspr`: every A domain from the upstream MASPR server (`maspr_server.py` at its pinned commit, launched from the `funsuite-maspr` helper env; `docs/step_02_structure_prediction.md` §4.3, T37); AT domains from antiSMASH; no RAIChU synthesis and hence no BGC-MAP score. The `onstart` gate then verifies the `maspr` tool alone.

### `step2.maspr_env`, `step2.maspr_k`, `step2.maspr_flank`, `step2.maspr_startup_timeout`
Settings of the `maspr` engine, forwarded by the `step2_structure_prediction` rule to `funsuite structure` as `--maspr-env`, `--maspr-k`, `--maspr-flank` and `--maspr-startup-timeout`: `maspr_env` is the prefix (or `bin/`) of the `funsuite-maspr` helper environment (`workflow/envs/maspr.yaml`; same setting as `FUNSUITE_MASPR_ENV`, which is used when the key is empty), `maspr_k` the ranked substrate labels requested per A-domain (upstream default 5; the first is the call, the rest are `alternative_substrates`), `maspr_flank` the residues appended to an antiSMASH `AMP-binding` feature when a domain is retried on its own window of the parent protein (default 250, because upstream's `aden_predict` aligns only a complete ~550 aa adenylation domain), `maspr_startup_timeout` the seconds allowed for the server to load ESM-2 650M on start-up (default 900). To combine MASPR calls with the ensemble engine instead, run `funsuite maspr <sample>` and pass its JSON to `funsuite structure --maspr-output` (guide §5.8).

### `step3.method`
Chemical classification strategy. The only registered value is `bgc_mac`, which runs `funsuite classify` (BGC-MAC multi-attention ensemble, the CHAMOIS ChemOnt classes of every region, the NPClassifier and ClassyFire REST taxonomies of each predicted SMILES, and the MIBiG-hit and FunSuite rule-based class labels). The former `npclassifier` and `chemont` names were aliases of the same code and were removed: any name other than `bgc_mac` now aborts the run with a `ValueError` listing the valid choices. NPClassifier and ClassyFire are not strategies but services the `bgc_mac` strategy calls; they are configured by the `npclassifier` and `classyfire` sections below.

### `step3.chamois`
CHAMOIS settings (T51; Larralde & Zeller 2025, [10.1101/2025.03.13.642868](https://doi.org/10.1101/2025.03.13.642868)). `funsuite classify` runs the upstream `chamois predict --cds` 0.2.2 once over the regional GenBank records of every BGC and records the ChemOnt classes above upstream's 0.5 call in each record's `chamois` block (`upstream:chamois@0.2.2`, a producer separate from ClassyFire). Its model and HMMs ship inside the conda package: nothing is downloaded. The Snakemake pre-flight verifies it with the `classify` gate, through `FUNSUITE_CHAMOIS_ENV`.

| Key | Default | Meaning |
| --- | --- | --- |
| `enabled` | `true` | `false` passes `--skip-chamois` to `funsuite classify` and drops `chamois` from the pre-flight: every `chamois` block stays `null` (`not_computed`). |

### `npclassifier`
Settings of the NPClassifier REST adapter (Step 3, T38; Kim et al. 2021, [10.1021/acs.jnatprod.1c00399](https://doi.org/10.1021/acs.jnatprod.1c00399)). The `step3_chemical_classification` rule forwards them to `funsuite classify` as `--npclassifier-*` flags; nothing is installed locally, and a failed call leaves the `npclassifier_*` fields `null` with the reason in the report's `metadata.npclassifier_warnings`.

| Key | Default | Meaning |
|---|---|---|
| `enabled` | `true` | `false` passes `--skip-npclassifier`: no request is made (air-gapped clusters). |
| `endpoint` | `https://npclassifier.gnps2.org` | Base URL of the service (`GET {endpoint}/classify?smiles=`). Point it at a self-hosted [mwang87/NP-Classifier](https://github.com/mwang87/NP-Classifier) started from its `docker-compose.yml`. The pre-flight requires an `http(s)` URL with a host. |
| `timeout_s` | `30` | Per-request timeout in seconds. |
| `max_retries` | `3` | Total attempts per SMILES (transport errors, `5xx`, `429` and non-JSON `200` bodies are retried with 1 s / 2 s / 4 s back-off; a `500` is also what an unparseable SMILES gets). |
| `requests_per_second` | `1.0` | FunSuite's own spacing between requests (`0` = none). GNPS publishes no rate limit (checked 2026-09-23). |
| `cache_dir` | `~/.funsuite/npclassifier/cache` | On-disk cache of answers, one JSON file per `(endpoint, SMILES)`, written atomically so concurrent jobs can share it; a SMILES is sent once across samples and runs. Must be writable (pre-flight). |

The integration config (`.tests/integration/config/config.yaml`) sets `enabled: false` so the test workflow never touches the network.

### `classyfire`
Settings of the ClassyFire REST adapter (Step 3, T39; Djoumbou Feunang et al. 2016, [10.1186/s13321-016-0174-y](https://doi.org/10.1186/s13321-016-0174-y)). The `step3_chemical_classification` rule forwards them to `funsuite classify` as `--classyfire-*` flags; nothing is installed locally beyond RDKit (InChIKeys), and a structure ClassyFire does not hold or a failed call leaves the `classyfire_*` fields `null` with the reason in the report's `metadata.classyfire_warnings`.

| Key | Default | Meaning |
|---|---|---|
| `enabled` | `true` | `false` passes `--skip-classyfire`: no request is made (air-gapped clusters). |
| `mirror` | `https://cfb.fiehnlab.ucdavis.edu` | Fiehn lab HTTPS cache of ClassyFire entities, asked first (`GET {mirror}/entities/{InChIKey}.json`; a miss is HTTP 200 with an `error: Not Found` body). `""` skips it. |
| `endpoint` | `http://classyfire.wishartlab.com` | ClassyFire origin (HTTP only: it refuses HTTPS): entity fallback (`404` on a miss) and the only host that accepts query submissions (`POST {endpoint}/queries.json`, polled through `GET {endpoint}/queries/{id}.json`). `""` skips it (then `submit_queries` must be `false`). |
| `submit_queries` | `true` | `false` passes `--classyfire-lookup-only`: a structure neither host holds is reported as unclassified instead of being submitted. Useful while the origin refuses submissions (it answered HTTP 500 to every submission on 2026-09-23); after a submission fails with `5xx` the client stops submitting for the rest of the run anyway. |
| `timeout_s` | `30` | Per-request timeout in seconds. |
| `max_retries` | `3` | Total attempts per request (transport errors, `5xx`, `429` and non-JSON `200` bodies are retried with 1 s / 2 s / 4 s back-off; other `4xx` answers and unexpected shapes are not). |
| `requests_per_second` | `1.0` | FunSuite's own spacing between requests (`0` = none), a tenth of the limit ClassyFire states in its own `429` answer (10 GET requests per second, 12 POST requests per minute; seen 2026-09-23). Two query submissions are additionally 5 s apart; a `429` is retried with back-off. |
| `poll_interval_s` | `10` | Seconds between two polls of a submitted query. |
| `poll_timeout_s` | `600` | Seconds after which a submitted query is given up (the structure stays unclassified). |
| `cache_dir` | `~/.funsuite/classyfire/cache` | On-disk cache of answers, one JSON file per InChIKey, written atomically so concurrent jobs can share it; a structure is looked up once across samples and runs. Must be writable (pre-flight). |

The integration config sets `enabled: false` as well.

### `step4.model`
Bioactivity prediction strategy. The only registered value is `ensemble`, which runs `funsuite bioactivity` (ADMET-AI physicochemical/ADMET profile, the Deep-PK web service's endpoints and PIKAChU molecular weight per predicted SMILES; no bioactivity-propensity model is wired). The former `chemprop` name was an alias of the same code and was removed: any name other than `ensemble` now aborts the run with a `ValueError` listing the valid choices.

### `step4.admet_ai`
ADMET-AI settings (T40). The rule runs in `workflow/envs/admet_ai.yaml`, where the upstream `admet_predict` command (PyPI `admet_ai` 2.0.1, weights inside the wheel) is on PATH; the Snakemake pre-flight verifies it together with `bioactivity`, from the root environment through `FUNSUITE_ADMET_AI_ENV` (T86).

| Key | Default | Meaning |
| :--- | :--- | :--- |
| `enabled` | `true` | `false` passes `--skip-admet-ai` to `funsuite bioactivity` and drops `admet_ai` from the pre-flight: `logp`, `tpsa`, `hbd`, `hba`, `qed` and `lipinski_violations` stay `null` (`not_computed`) and only the PIKAChU molecular weight is computed. |

### `deeppk`
Settings of the Deep-PK REST adapter (Step 4, T91; Myung, de Sá & Ascher 2024, [10.1093/nar/gkae254](https://doi.org/10.1093/nar/gkae254)). The `step4_bioactivity_and_properties` rule forwards them to `funsuite bioactivity` as `--deeppk-*` flags. Nothing is installed locally (the pre-flight checks the settings, the cache directory and rdkit, without touching the network). **The unique Step 2 SMILES of each sample are sent to the University of Queensland server** (<https://biosig.lab.uq.edu.au/deeppk/>, "free for all users"; its privacy page says submitted molecules are deleted 7 days after the results are ready). One job per sample is submitted and polled; each BGC gets the service's own prediction, probability and interpretation per endpoint in `deeppk` (`upstream:deep-pk@<retrieval date>`), beside the ADMET-AI fields, never over them. A molecule the service refuses or cannot process keeps `deeppk: null` with the reason in `metadata.deeppk_error` (when a job of several molecules fails, they are re-submitted one at a time to name them); an unreachable service, an HTTP error that persists after the retries, a job past `job_timeout_s` or an answer that does not follow the verified shape stops Step 4 with an error.

| Key | Default | Meaning |
|---|---|---|
| `enabled` | `true` | `false` passes `--skip-deeppk` and drops `deeppk` from the pre-flight: nothing is sent and every `deeppk` block stays `null`. |
| `endpoint` | `https://biosig.lab.uq.edu.au/deeppk/api/predict` | Job URL: `POST` (multipart: `smiles` or a `smiles_file` with a `SMILES` header line, and `pred_type`) answers a `job_id`; `GET` with the form body `job_id=<id>` answers `{"status": "running"}` until the records are ready. The pre-flight requires an `http(s)` URL with a host. |
| `pred_type` | `admet` | Prediction mode. The service accepts only `absorption`, `distribution`, `metabolism`, `excretion`, `toxicity` and `admet` (lower case: the documented `ADMET` is refused with HTTP 400, 2026-09-28); `admet` returns all 73 endpoints (Absorption 8, Distribution 5, Metabolism 13, Excretion 3, Toxicity 35, General Properties 9). |
| `timeout_s` | `60` | Per-request timeout in seconds. |
| `max_retries` | `3` | Attempts per HTTP request on a network error, `5xx` or `429` (5 s / 10 s back-off); other answers are not retried. |
| `poll_interval_s` | `30` | Seconds between two polls of a job. Jobs took 66-110 s for one or two molecules on 2026-09-28; the service publishes no rate limit, so requests are sequential and two submissions are at least 5 s apart. |
| `job_timeout_s` | `1800` | Deadline of one job from submission to answer; past it Step 4 stops (the service is considered unavailable). A job whose input holds one molecule the service cannot process ended in error after about 3.5 minutes. |
| `cache_dir` | `~/.funsuite/deeppk/cache` | On-disk cache of answers, one JSON file per `(endpoint, pred_type, RDKit canonical SMILES)`, written atomically so concurrent jobs can share it; a molecule is sent once across samples and runs. Must be writable (pre-flight). |

The integration config sets `enabled: false`, so the test workflow never touches the network. The web runner does not call Deep-PK yet (it runs Step 4 with `skip_deeppk=True`; T95).
