# Starbase curated Starship batch

This folder runs FunSuite-BGC-NP over the 368 curated Starships of Starbase 0.4.0-pre, or over the whole export, all 4,673 records (`--whole-export`, "The whole export" below). v0.1.0 ran the 368 one at a time on one Mac; v0.2.0 ran them again on a Linux workstation, twelve at a time on all its 48 threads (`--workers`, "On a Linux workstation" below). Each Starship's genes are predicted (Gene Prediction) and annotated, and each Starship is searched for biosynthetic gene clusters (BGCs) through the five analysis steps. The run produces the per-Starship results and the batch-wide tables behind the Mycology Nordics 2026 poster.

A Starship that fails is recorded with its reason, and the batch moves on to the next one. Failures are revisited by hand at the end.

| File | What it is |
| --- | --- |
| `run_batch.sh` | A bash script (macOS `/bin/bash` 3.2 and Linux bash 5) that activates the `funsuite-bgc-np` conda environment and starts the driver. This is the command you run. |
| `batch_driver.py` | The batch itself: one job per Starship through private FunSuite web servers (one per worker), failure handling, resume, summaries and the record of the environment. |
| `curated_ids.txt` | The 368 Starbase accessions the batch runs by default. `--ids FILE` names another list (one accession a line); `--whole-export` takes every accession of the export instead. |
| `ENVIRONMENT-macos-arm64.md` | The Mac, tool environments and databases this release was prepared on, written by `run_batch.sh --environment`. |
| `ENVIRONMENT-linux-x86_64.md` | The same record for the Linux workstation, written on that host (see "On a Linux workstation"; present once it has been). |

## Data

The input is Starbase 0.4.0-pre, a pre-release of the Starbase database of fungal Starship transposons. The batch uses two of its files, neither redistributed here.

- **The records status table** `starbase_0.4.0-pre_records_status.tsv`, which picks the Starships. The batch takes the rows with `curated_status` = `curated`, `record_state` = `live` and an SSB accession. Those 371 records collapse to 368 accessions, because a few Starships carry more than one curated record. The 368 accessions are in `curated_ids.txt`.
- **The GenBank export** `starbase-0.4.0-pre-genbank`, which holds the sequences. Each Starship is one record in `genomes/<accession>/<accession>.gbk`, listed with its length and sha256 in `MANIFEST.tsv`. The export used here has `MANIFEST.tsv` sha256 `d00d6d4ac6f6cbecc571281b1b3fab0c9471fa6b326f7f2b157237086fd493c8`, and every run records this hash.

| Measure | Value |
| --- | --- |
| Starships | 368 |
| Total length | 52.7 Mb |
| Median length | 84,040 bp |
| 90th percentile | 336,199 bp |
| Longest (SSB000637.1) | 697,938 bp |
| 100 kb or longer | 151 |

## What runs on each Starship

Each Starship runs as one FunSuite web job, the route the pilot ran. The settings below are fixed in `batch_driver.py` (`JOB_OPTIONS`).

| Step | What it does | Main tools |
| --- | --- | --- |
| Step 0 · Gene Prediction | Predicts the genes and keeps one intact model per gene; names the Starship captain and its family components | geneML 1.3.2, Tiberius 2.0.9, Vipsania 1.1.0, Helixer 0.3.7, ANNEVO 2.3.2; protein evidence from MetaEuk and miniprot against OrthoDB v13 (Pezizomycotina), Swiss-Prot Fungi and MIBiG; TSEBRA combines them; host-genome models from NCBI where a host assembly holds the sequence; starfish |
| Step 1 · BGC Mining | Calls BGCs; a Starship no detector calls a cluster on has no BGC and its genes are annotated as the sequence's genes | antiSMASH 8.0.4 with KnownClusterBlast on MIBiG 5.0rc1, f-BGM, FunBGCeX 1.0.1, icsBGC, CoreFinder over the cluster GenBank of each BGC |
| Step 2 · BGC Annotate | Gives every Gene Prediction gene one role, evidence level and product name | InterProScan 6.0.3.0 (DeepTMHMM2 left out), eggNOG-mapper 3.0.0-beta6 with eggNOG 7 (Fungi), KofamScan 1.3.0, run_dbcan 5.2.9, CUPP, MEROPS 12.5, TCDB, HIT-EC 2.0.0, ConTP 1.0.0, SignalP 6, DeepLoc 2.1; reference hits against MIBiG 5.0rc1, MITE, Swiss-Prot Fungi and FunBGCs |
| Step 3 · Chemical Structure | Routes each BGC and predicts a structure where its route allows one | RAIChU 1.0.2; A-domain substrates from antiSMASH, Stachelhaus-NN, MASPR and PARAS 2.0.2 |
| Curated join | Ties each BGC to curated MIBiG and FunBGCs compounds | FunSuite |
| Step 4 · Chemical Classification | Classifies each predicted or curated compound | NP-Classifier, ClassyFire (web service), CHAMOIS 0.2.2 |
| Step 5 · Bioactivity & Properties | Predicts properties and bioactivity | PIKAChU 1.1.6, ADMET-AI 2.0.1, Deep-PK (web service) |
| Final output | Writes the Starship's GenBank, GFF3, JSON report and summary tables | FunSuite |

`ENVIRONMENT-macos-arm64.md` gives every package, clone and database version as installed on the Mac. Each run also records them again at its start.

### Settings and why

| Choice | In this batch | Why |
| --- | --- | --- |
| Gene prediction | Gene Prediction on, strategy `combined`, host-genome models from NCBI | Every Starship's genes are predicted the same way, with protein evidence and the host's own models where the host is sequenced |
| BGC detectors | antiSMASH, f-BGM, FunBGCeX, icsBGC, CoreFinder; starfish in Gene Prediction | The detector set of the earlier Starship runs |
| Opt-in tools | PARAS, HIT-EC, ConTP, CUPP, CHAMOIS and Deep-PK on | Each Starship is described as fully as the pipeline allows |
| eggNOG-mapper | Default sensitivity, Fungi-only database | The sensitive search was left off by choice |
| Standalone CASSIS | Not run | It needs the anchor genes' locus tags before the run, and Gene Prediction makes those tags; icsBGC still delimits its own anchors with CASSIS |
| BiG-SCAPE | Not run | BGC Mining never runs it on Gene Prediction output |
| DeepTMHMM2 | Left out of InterProScan (`"deeptmhmm2": false`) | In the pilot it set InterProScan's pace at about 20 s per protein on one core, while nine of ten cores sat idle |
| CPUs | On the Mac: all 10 for each Starship, one Starship at a time. On the Linux workstation: 8 for each of 4 Starships at a time | On the Mac one Starship already kept the cores about 85% busy, and memory use reached 20 GB of 32. The workstation has 48 threads shared with other users: 4 x 8 takes 32 |

Leaving DeepTMHMM2 out has three consequences, as the pipeline's own rules apply them:

- A gene's transmembrane segment count reads "Not assessed", never 0. Phobius, the other topology source, is not installed.
- A transporter keeps its transport role only with a TCDB subfamily, or with ConTP and TCDB agreeing; it is then flagged `tm_unchecked`. Otherwise the role is withheld.
- A secreted protein's class reads `topology_not_assessed` instead of a classical-secretion call.

## Environment

v0.2.0 (linux-x86_64) was set up on the Linux workstation below, where the batch runs; its full record, written there by `run_batch.sh --environment` on 2026-11-04 at commit 8a49cc30, is `ENVIRONMENT-linux-x86_64.md`.

| Item | Value |
| --- | --- |
| Machine | The Linux workstation, a server shared with other users, used without root |
| Operating system | Ubuntu 22.04.5 LTS, Linux 5.15.0-181, glibc 2.35 |
| CPU | 2 Intel Xeon Gold 6126 at 2.60 GHz: 2 sockets x 12 cores x 2 threads, 48 logical CPUs, AVX-512 |
| Memory | 503 GiB |
| Container engine | None: InterProScan's member tools run natively |
| Conda | conda 26.9.4 (Miniforge, installed under the work disk by `scripts/linux_host/install_miniforge.sh`); 37 FunSuite conda environments: the root `funsuite-bgc-np` and one for each tool |
| FunSuite-BGC-NP | v0.2.0 |

The batch uses all 48 threads: twelve Starships at a time, four threads each (a Starship of a few dozen genes spends most of its time loading models and databases, which more threads barely shorten, and the 490 GiB of page cache hold those databases once for every worker). The machine is shared, so other users' jobs slow it down. Home and `/tmp` are on a full disk there, so `scripts/linux_host/funsuite-host.sh` puts every cache and temporary file on the work disk (`docs/linux_host.md`). SignalP 6 and DeepLoc 2.1 are the user's licensed copies, installed from the Mac's.

v0.1.0 (macos-arm64) was prepared on the Mac below; its full record is `ENVIRONMENT-macos-arm64.md`.

| Item | Value |
| --- | --- |
| macOS | 27.2 (26B123) |
| Mac model | Mac17,2, Apple M5 |
| CPU cores | 10 (4 performance, 6 efficiency) |
| Memory | 32 GiB |
| Container engine | Docker Engine 29.8.2 under OrbStack (10 CPUs, 23.5 GiB); InterProScan runs in it |
| Conda | conda 26.7.3 (Miniforge); 37 FunSuite conda environments: the root `funsuite-bgc-np` and one for each tool |
| FunSuite-BGC-NP | v0.1.0 |

Some environments have no osx-arm64 build and run as osx-64 under Rosetta 2: antiSMASH, MEME, SMIPS and the starfish toolkit. SignalP 6 and DeepLoc 2.1 are licensed tools, installed from the user's own copies.

## Requirements

1. FunSuite-BGC-NP installed with `funsuite setup` (repository `README.md`, "Installation & Automated Setup"). `funsuite setup --check-only` must end with every tool ready.
2. Where InterProScan runs in a container (its install record, `third_party/interproscan-6.0.3.0/funsuite_install.json`, names `docker` or `podman`: the Mac), that engine running (OrbStack or Docker Desktop). With DeepTMHMM2 left out, the engine needs no 8 GB memory floor. Where InterProScan runs natively (the Linux workstation), no container engine is needed or checked.
3. The Starbase GenBank export on disk, named in `STARBASE_EXPORT`.
4. Free disk for the results: about 17 GB for the 368 curated Starships, about 110 GB for the whole export (see "The whole export"). The script refuses to start with less free space than the Starships still to run are expected to need, and never with less than 40 GB free.
5. Network access for the NCBI host-genome lookup (cached), ClassyFire and Deep-PK.

## How to run it

Run from the repository root in bash or zsh. Never put a `#` comment on a command line: an interactive shell passes the words after it to the script, which then refuses them.

Set the export folder once per shell:

```bash
export STARBASE_EXPORT=/path/to/starbase-0.4.0-pre-genbank
```

Run one Starship first, as a check (about 20 minutes):

```bash
scripts/starbase_batch/run_batch.sh --only SSB000003.1
```

Then start the whole batch in the background and follow its log:

```bash
nohup scripts/starbase_batch/run_batch.sh > ~/funsuite-batch/batch.out 2>&1 &
tail -f ~/funsuite-batch/starbase-curated/logs/driver.log
```

Results go to `~/funsuite-batch/starbase-curated` (`~/funsuite-batch/starbase-whole-export` with `--whole-export`); `--batch-dir DIR` names another folder. Other options are listed by `scripts/starbase_batch/run_batch.sh --help`.

### Stopping and resuming

- `touch ~/funsuite-batch/starbase-curated/STOP`: the running Starship finishes, then the batch stops. Nothing is lost.
- `kill $(cat ~/funsuite-batch/starbase-curated/batch.pid)`, or Ctrl-C in the terminal: the batch stops at once. The running Starship is cancelled and recorded as interrupted. The next run moves its partial results to `attempts/` and runs it again from the start.
- Running the script again resumes it. Completed and failed Starships are skipped.

At the end, run the failed Starships again, or rebuild the tables without running anything:

```bash
scripts/starbase_batch/run_batch.sh --retry-failed
scripts/starbase_batch/run_batch.sh --collect-only
```

To print the environment record without running anything:

```bash
scripts/starbase_batch/run_batch.sh --environment
```

## On a Linux workstation

The same scripts run on the Linux workstation (Ubuntu 22.04, 2 x Xeon Gold 6126, 48 threads and 503 GiB of memory shared with other users) with 12 Starships at a time and 4 threads each, which takes all 48 threads. Memory is not the limit: the Mac ran one Starship at a time in 32 GB, so twelve fit easily in the 487 GiB the workstation had available (not measured there per Starship). What differs from the Mac:

| | Mac | Linux workstation |
| --- | --- | --- |
| Shell | bash 3.2 or zsh | bash |
| InterProScan | In Docker or Podman, as its install record names | Native: no container engine is needed or checked, and the log says so |
| Starships at a time | One (`--workers 1`, the default) | `--workers 12 --cpus 4` |
| FunSuite servers | One, on 127.0.0.1:8710 | One for each worker, on 127.0.0.1:8710 to 8721, each with its own folders under `uploads/` and `server_cwd/` and its own log in `logs/` |
| Environment record | `ENVIRONMENT-macos-arm64.md` | `ENVIRONMENT-linux-x86_64.md`: the operating system, kernel, glibc, CPU and AVX-512, memory, load, the free space of the batch folder and of `TMPDIR`, the open files limit, how InterProScan runs, conda and the FunSuite commit |

The workers take Starships from one queue, the shortest first (with `--longest-first`, the longest first: then the long Starships do not run together at the end while the other workers wait, so the batch ends sooner; the workstation command uses it), and each worker runs one Starship at a time. `--cpus` is the threads of each Starship, not of the batch. A worker's server that stops fails only the Starship it was running and is started again; the other workers go on. The state files (`status.tsv`, `summary.tsv`, `failed.tsv`) are written one at a time and every Starship is recorded the moment it ends; `summary.tsv` shows a Starship that is running as `running`. The time-left estimate in the log divides the work left by the workers.

The servers listen on 127.0.0.1 only, but the FunSuite server has no authentication and the workstation has other users logged in: any of them can reach those ports while the batch runs.

The workers share one IP address. Each server asks NCBI for host-genome annotations at most 2.5 times a second and retries a refused request (HTTP 429) four times, so twelve of them together can pass NCBI's 3 requests a second for an address with no API key, and its 10 with one when several Starships start at once. Setting `FUNSUITE_NCBI_API_KEY` (and `FUNSUITE_NCBI_EMAIL`) before the run keeps the refusals rare, and the retries absorb them. A lookup NCBI still refuses is recorded by the step (`host_models: unavailable`, the step `degraded`), never a failed Starship.

Before the first run:

1. `funsuite setup` has finished on the host, and `funsuite setup --check-only` ends with every tool ready (`docs/linux_host.md`).
2. The host profile is sourced with the work root, so that `HOME`, `TMPDIR` and the caches are off the full system disk: `source scripts/linux_host/funsuite-host.sh /data/funsuite`. The batch refuses to start with under 5 GB free in `TMPDIR` (or `/tmp` when it is unset) and says so.
3. The Starbase export is on the work disk, and the results go there too, with 40 GB or more free.

Run from the repository root. Check one Starship first, with the workers' thread count:

```bash
export STARBASE_EXPORT=/data/funsuite/starbase-0.4.0-pre-genbank
scripts/starbase_batch/run_batch.sh --only SSB000003.1 --cpus 8 --batch-dir /data/funsuite/funsuite-batch/check
```

Then start the whole batch in the background and follow its log (`--workers 12` starts twelve servers, so the first lines take a few minutes):

```bash
mkdir -p /data/funsuite/funsuite-batch
nohup scripts/starbase_batch/run_batch.sh --workers 12 --cpus 4 --longest-first --batch-dir /data/funsuite/funsuite-batch/starbase-curated > /data/funsuite/funsuite-batch/batch.out 2>&1 &
tail -f /data/funsuite/funsuite-batch/starbase-curated/logs/driver.log
```

`tmux` works as well: run the `nohup` command without `nohup`, `&` and the redirection, inside a tmux session, so that the log stays on the screen.

To stop or resume:

- `touch /data/funsuite/funsuite-batch/starbase-curated/STOP`: every worker finishes the Starship it runs and takes no new one.
- `kill $(cat /data/funsuite/funsuite-batch/starbase-curated/batch.pid)`, or Ctrl-C in the terminal: every running job is cancelled at once and recorded as interrupted; the next run moves its partial results to `attempts/` and runs it again.
- Run the `nohup` command again to resume. Completed and failed Starships are skipped, and `--workers` and `--cpus` may differ from the earlier run.

Once `funsuite setup` has finished, write the Linux environment record (the folder named in `--batch-dir` is the one whose disk it describes) and commit it beside the Mac's:

```bash
scripts/starbase_batch/run_batch.sh --environment --batch-dir /data/funsuite/funsuite-batch/starbase-curated > scripts/starbase_batch/ENVIRONMENT-linux-x86_64.md
```

## The whole export

`--whole-export` runs every accession of the export's `MANIFEST.tsv` instead of a list. It cannot be given with `--ids`. Everything else is the same as for the curated batch: the options of each job, the failure handling, the stop and resume files and the outputs. The log's line `N Starships listed from ...` and the `Starships run` row of `logs/environment-*.md` (the `input` entry of the `.json`) say which list was run and how many records it holds.

The export of Starbase 0.4.0-pre is a superset of the curated batch: the same `MANIFEST.tsv` (sha256 `d00d6d4ac6f6cbecc571281b1b3fab0c9471fa6b326f7f2b157237086fd493c8`) holds the 368 curated accessions among all its records. Results go to `~/funsuite-batch/starbase-whole-export` unless `--batch-dir` names another folder, so that they never share a folder with the curated batch's (a re-run resumes whatever its folder holds).

| Measure | Value |
| --- | --- |
| Records | 4,673 (4,670 distinct sequences) |
| Total length | 329.7 Mb |
| Shortest, longest | 7,466 bp, 795,053 bp |
| 100 kb or longer | 715 |

What it takes on the Linux workstation. These figures were measured on the 368 curated Starships of v0.2.0 (twelve at a time, four threads each, `summary.tsv` and the results folders of that batch) and are scaled to the 329.7 Mb of the export; a later version can differ.

| | The 368 curated Starships (52.7 Mb) | The whole export (329.7 Mb), scaled |
| --- | --- | --- |
| Results on disk | 17.1 GB, 0.325 GB per Mb (17.4 GB counted in disk blocks) | about 107 GB at that rate; 119 GB by a straight-line fit of size on length, which adds 5 MB for every Starship (in disk blocks: 109 GB and 123 GB) |
| Time of one Starship (4 threads, twelve at a time) | 46.5 min plus 36.8 min for every 100 kb | the longest, 795 kb, about 5.7 h, inside the 12 h of `--max-hours` |
| Time of all of them | 609 h of Starship time, about 2 days at twelve at a time | about 5,640 h of Starship time: about 20 days at twelve at a time |

The disk guard follows from this. Before the first Starship it asks for the greater of 40 GB and the results the Starships still to run are expected to take: 0.33 GB per Mb with a 25% margin (`RESULTS_GB_PER_MB` and `RESULTS_MARGIN` in `batch_driver.py`), rounded up: 137 GB free for the whole export, and less on a resume, when completed Starships no longer count. The refusal says how much is needed and how much is free, and the temporary folder still needs its own 5 GB. The machine is shared, so other users' jobs can make the time longer; the log's time-left estimate is re-fitted after every Starship.

The NCBI host-genome lookup of every Starship comes from one address, and 4,673 Starships make roughly 13 times the requests the 368 did: set `FUNSUITE_NCBI_API_KEY` (and `FUNSUITE_NCBI_EMAIL`) before the run, as for the curated batch ("On a Linux workstation").

Run from the repository root on the workstation, after `funsuite setup --check-only` ends with every tool ready (`docs/linux_host.md`). Check one Starship first, as for the curated batch:

```bash
source scripts/linux_host/funsuite-host.sh /data/funsuite
export STARBASE_EXPORT=/data/funsuite/starbase-0.4.0-pre-genbank
export FUNSUITE_NCBI_API_KEY=<your NCBI API key>
export FUNSUITE_NCBI_EMAIL=<your e-mail address>
scripts/starbase_batch/run_batch.sh --whole-export --only SSB000003.1 --cpus 8 --batch-dir /data/funsuite/funsuite-batch/check
```

Then start all 4,673 in the background and follow the log (`--longest-first` starts the longest Starships, each of several hours, so the first results come late; the check above is what shows a problem early):

```bash
mkdir -p /data/funsuite/funsuite-batch
nohup scripts/starbase_batch/run_batch.sh --whole-export --workers 12 --cpus 4 --longest-first --batch-dir /data/funsuite/funsuite-batch/starbase-whole-export > /data/funsuite/funsuite-batch/whole-export.out 2>&1 &
tail -f /data/funsuite/funsuite-batch/starbase-whole-export/logs/driver.log
```

Stop and resume as for the curated batch, with the whole-export folder:

- `touch /data/funsuite/funsuite-batch/starbase-whole-export/STOP`: every worker finishes the Starship it runs and takes no new one.
- `kill $(cat /data/funsuite/funsuite-batch/starbase-whole-export/batch.pid)`, or Ctrl-C in the terminal: every running job is cancelled at once and runs again from the start on the next run.
- Run the `nohup` command again, with the same `--whole-export` and `--batch-dir`, to resume. Completed and failed Starships are skipped; `--retry-failed` runs the failed ones again, and `--collect-only` rebuilds `summary.tsv`, `failed.tsv` and `collected/` without running anything.

## How the batch handles problems

The driver starts its own FunSuite server on 127.0.0.1:8710 (one server for each worker, on the next ports, with `--workers`) and submits one Starship at a time to each, the shortest first, so a problem shows early. It checks each job every 30 s. No failure stops the batch:

| What happens | What the script does |
| --- | --- |
| The job fails | Records the Starship as failed, with the job's error and the step that failed |
| The server refuses the Starship | Records it as failed, with the server's message |
| The server stops during a job | Records the Starship as failed and restarts that server; the other workers' Starships run on |
| A job runs longer than 12 h (`--max-hours`) | Cancels it and records it as failed |
| Docker or Podman stops, where InterProScan runs in one | Waits for the engine; no Starship is failed for it |
| The script itself hits an error | Fails that Starship only |

Before the first Starship, the script refuses to start if:

- InterProScan's install record names docker or podman and that command is missing;
- a port is taken (8710 for one worker, 8710 to 8721 for twelve);
- the results disk has less free space than the Starships still to run are expected to need (never under 40 GB; the whole export asks for 137 GB, see "The whole export"), or less than 5 GB is free in `TMPDIR` (`/tmp` when it is unset), where the tools put their temporary files;
- the server's environment lacks the variables `funsuite setup` stored;
- an `--only` accession is not in the list (`curated_ids.txt`, the file named by `--ids`, or `MANIFEST.tsv` with `--whole-export`).

The Mac is kept awake while the batch runs. On Linux the soft limit of open files is raised from the stock 1,024 to 8,192, at most the hard limit, for the servers and their tools, and the log says so.

## Outputs

Under the batch folder (default `~/funsuite-batch/starbase-curated`, `~/funsuite-batch/starbase-whole-export` with `--whole-export`):

| Path | What it holds |
| --- | --- |
| `results/<accession>/` | The Starship's FunSuite results tree. `h_final_output/` holds the annotated GenBank and GFF3, the JSON report and the summary tables. |
| `summary.tsv` | Every Starship's state, run time and detail |
| `failed.tsv` | The failed Starships, with their reasons |
| `status.tsv` | One line per event (started, completed, failed, interrupted) |
| `collected/batch_*.tsv` | Each final-output table of every completed Starship under one header, rewritten at every end |
| `logs/driver.log` | The batch log, with a time-left estimate after each Starship (the workers' lines name their worker) |
| `logs/jobs/<accession>.log` | Each job's own log |
| `logs/server-*.log` | Each FunSuite server's log (`server-worker-N-*.log` with `--workers`) |
| `logs/environment-*.md`, `.json` | The environment as recorded at each start |
| `attempts/` | Results trees of interrupted or retried attempts |

These are the collected tables:

| Batch table | One row per | What it holds |
| --- | --- | --- |
| `batch_genome_summary.tsv` | Starship | Genes kept, annotated and CoreFinder-labelled; whether gene coverage is complete; BGCs detected or `no_bgc_detected`; step status; the FunSuite commit |
| `batch_starship_summary.tsv` | Starship | The Starbase element, its captains, and its components by family and state |
| `batch_bgc_summary.tsv` | BGC | Span, class, tier, detecting tools, nearest captain, MIBiG or FunBGCs match |
| `batch_genes.tsv` | Gene | Role, evidence level, product name, protein class, EC, localization, CoreFinder label |
| `batch_compounds.tsv` | Compound | Predicted or curated structure, formula and mass |
| `batch_starship_components.tsv` | Starship component | Family, state (intact, truncated, disrupted, remnant), domain coverage |

## Pilot

Six Starships, one per case of host availability, ran on 2026-11-01 with these settings, but with DeepTMHMM2 still in. All six completed, with every kept gene annotated and exported and every step complete.

| Starship | Case | Length | Genes kept and annotated | BGC detected | Host-genome models | Run time |
| --- | --- | --- | --- | --- | --- | --- |
| SSB000003.1 | Truth-set Starship, RefSeq host | 39,936 bp | 26 of 26 | No | Used | 24 min |
| SSB000599.1 | Host only in the JGI portal | 81,412 bp | 51 of 51 | No | Used (host found by organism name) | 35 min |
| SSB000909.1 | No host assembly | 84,038 bp | 44 of 44 | No | None: no assembly of the organism holds the Starship | 31 min |
| SSB000475.1 | GenBank host, near the median length | 84,347 bp | 43 of 43 | No | None: the named host assembly has no annotation | 30 min |
| SSB000235.1 | RefSeq host, 100 kb or longer | 140,069 bp | 79 of 79 | No | Used | 50 min |
| SSB000637.1 | The longest | 697,938 bp | 365 of 365 | One hybrid PKS-NRPS, 39 genes | Used | 186 min |

On SSB000637.1, BGC Annotate took 128 of the 186 min, most of it DeepTMHMM2. On SSB000003.1, InterProScan took 783 s without DeepTMHMM2 against about 1,200 s with it.

At the pilot's pace, run time fitted against length gives about 295 h (12 days) for the 368 Starships. Leaving DeepTMHMM2 out shortens this by an amount the batch itself will measure. The driver re-fits the estimate after every Starship.

## Reproducibility and limitations

- Every Starship's results name the FunSuite commit and every tool and database version. Each batch start writes the environment record to `logs/`.
- Each tool runs in its own pinned conda environment. Models and databases are installed by `funsuite setup` and checked by size and sha256; nothing is downloaded during a run.
- Two lookups during a run are the exceptions. The NCBI host-genome lookup is cached and recorded fetch by fetch. ClassyFire and Deep-PK are web services whose answers cannot be reproduced; the sha256 of each response is recorded.
- Starbase 0.4.0-pre and MIBiG 5.0rc1 are pre-releases.
- Transmembrane topology is not assessed in this batch.
- A Starship with no detected BGC has no BGC (a BGC exists only when a detector called it): its genes are annotated as the sequence's genes, the later steps run on zero BGCs and end `complete`, and `no_bgc_detected` says `yes`. The v0.2 batch of the earlier code kept such a Starship as one whole-sequence BGC; those results are kept as they were written.
- On Gene Prediction input, an f-BGM call that no other detector supports and that holds no core enzyme is kept as evidence only. Its threshold is not calibrated yet.
- Several thresholds are provisional, including a BGC's core extent and the labels of curated matches.
- A match to MIBiG or FunBGCs is similarity, never an identification, and a missing match is not a claim of novelty.
- Run times are the machine's own: the Mac's in the pilot; the Linux workstation's are in its own record and log.
