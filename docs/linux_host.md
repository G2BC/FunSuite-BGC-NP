# FunSuite-BGC-NP on a shared Linux workstation without root

This guide is for a Linux host where you are an ordinary user, nothing is installed for you (no conda, no Docker, no Apptainer) and **your home directory and `/tmp` are on a disk that is full or small**, while a big data disk is yours to use. The worked example is a Linux workstation (Ubuntu 22.04.5, glibc 2.35, x86_64, 48 threads, 503 GB of memory, no GPU, home and `/tmp` on a 109 GB root disk with 727 MB free, `/data/funsuite` on a 50 TB RAID with 36 TB free, a soft limit of 1,024 open files, no job scheduler). Every command below is copy-pasteable with that host's real paths; for another host change `W`.

Nothing here replaces the README's installation section: `funsuite setup` does the installing. This guide gets a bare host to the point where `funsuite setup` can run, makes sure that nothing it does touches the small disks, and lists what is different on Linux.

## 1. The rules

- **No root, no sudo, no containers.** Everything is installed under one directory, the *work root* (`W=/data/funsuite`): Miniforge, the conda environments, the package caches, the checkout, `third_party/` and the results.
- **Nothing is written to `$HOME` or `/tmp`.** `scripts/linux_host/funsuite-host.sh` sets `HOME` and every location that would default under it or under `/tmp` to a directory of the work root. The real home is only read.
- **The work root's path stays short.** ANNEVO's PyTorch shared-memory socket must fit in 108 bytes: `TMPDIR` (`<work root>/tmp`) must be at most 60 characters or `annevo.py` falls back to `/tmp`. The profile refuses a work root over 56 characters (`/data/funsuite` is 29).
- **Downloads happen only in `funsuite setup`** (the repository's mandatory rule, unchanged). A run never installs or downloads anything.

## 2. What a full installation needs

Measured: `third_party/` and torch's cache on the development Mac (the same downloads), the environments, conda's and pip's caches in the linux/amd64 container (35 environments built).

| What | Where | Size |
|---|---|---|
| `third_party/` (eggNOG 25 GB once setup has deleted the whole protein database, 46 GB while the `eggnog` step runs; InterProScan 34 GB, antiSMASH 9 GB, gene-evidence 9 GB, OrthoDB 8 GB, KOfam 7 GB, run_dbcan 7 GB, CoreFinder 3 GB, f-BGM 3 GB, the rest 8 GB) | `<checkout>/third_party` | 112 GB (134 GB while the `eggnog` step runs) |
| torch's hub cache (ESM-1b, ESM-2 650M and 150M) | `<work root>/cache/torch` | 10 GB |
| 35 conda environments (`funsuite-maspr` 5.5 GB: pip's CUDA build of torch 2.2.0; `funsuite-helixer` 4.0 GB; `funsuite-funbgcex` 2.6 GB; antiSMASH 1.6 GB; the rest are under 1.1 GB) | `<work root>/miniforge3/envs` | 37 GB |
| conda's package cache | `<work root>/conda-pkgs` | 33 GB (`conda clean --all --yes` gives it back once setup is done) |
| pip's cache (the CUDA wheels of `funsuite-maspr`) | `<work root>/cache/pip` | 4 GB (`pip cache purge`) |
| NCBI cache, FunSuite's caches | `<work root>/cache/funsuite` | 2 GB |

So **at most 220 GB at the peak (the `eggnog` step holds 22 GB more until it has derived its Fungi-only database) and about 158 GB after the two cleanings**, and the results of the batch come on top. (The BUSCO lineage datasets of the resistance submodule are not in the table: `third_party/busco_lineages` is **6.06 GB to download and 5.5 GB on disk**, in a plain `funsuite setup`. **The Starship batch needs them too**: the two-allele test searches each element's own proteins, so an element whose BGC genes carry no marker copy is assessed, and the pre-flight of a Gene Prediction run verifies the datasets and the taxonomy as a genome's does. A host that skipped them gets the pre-flight's message naming `funsuite setup --tools busco_lineages`.) The environments of a native InterProScan install are counted apart: `funsuite-interproscan-native` 2.5 GB and `funsuite-interproscan-deeptmhmm2` 4.2 GB (measured 2026-11-04; 2.5 GB of it is that environment's own copy of ESM-2 650M, section 4.6), plus about 1 GB of conda packages in the cache.

## 3. What is different on Linux

Every `workflow/envs/*.yaml` solves for linux-64 with glibc 2.35, but one, and the builds were checked in a linux/amd64 `ubuntu:22.04` container (section 7). Four things differ from macOS and are handled by the code, not by you:

1. **`funsuite-helixer` is created from `workflow/envs/helixer_linux.yaml`** and runs `helixer_linux.post-deploy.sh` (`CondaEnvSpec.linux_file`). Solving `helixer.yaml` for linux-64 fails, and building HelixerPost fails after that, for three separate reasons found in the container: (a) HDF5 1.12.1, the newest that HelixerPost's `hdf5-sys 0.8.1` accepts, depends on `zlib <1.3` there, while every rust build since 1.78 and conda-forge's `matplotlib` (through pyside6 and qt6) need `libzlib >=1.3`: the Linux file pins `rust=1.77.2` (the newest that allows zlib 1.2.13) and `matplotlib-base=3.10.1` (the same matplotlib without the Qt metapackage); (b) cargo 1.77 cannot read the `version = 4` Cargo.lock that macOS builds with: the Linux script uses `helixer_post_linux.Cargo.lock`, the same 43 crates at the same versions with `version = 3`; (c) conda-forge's Linux HDF5 is built with the Direct VFD, which the `hdf5 0.8.1` crate cannot compile against (`unresolved import hdf5_sys::h5p::H5Pget_fapl_direct`): the Linux script builds HelixerPost against a private root of links to the environment's headers and libraries whose `H5pubconf.h` does not define `H5_HAVE_DIRECT` (HelixerPost never asks for the Direct VFD; the library it links is the real one). macOS keeps `helixer.yaml` and `helixer.post-deploy.sh` byte for byte.
2. **The post-deploy scripts that run `cpanm` get `PREFIX` and a one-line `xlocale.h`** (`setup_envs.perl_xs_build_environment`, for `funsuite-cassis`, `funsuite-icsbgc` and `funsuite-smips`). conda-forge's perl 5.32.1 finds its compiler root in `$CC`, else `$PREFIX`, else the directory of `$_`, and dash, the `/bin/sh` of Ubuntu that runs the `#!/bin/sh` scripts, exports no `$_`: the compile then passes `--sysroot=/x86_64-conda-linux-gnu/sysroot` (`sys/types.h: No such file or directory`). Past that, `perl.h` includes `<xlocale.h>`, which glibc dropped in 2.26 and conda-forge's glibc 2.34 sysroot does not have, so `List::Util` and `Sys::CpuAffinity` could not be compiled either. The scripts themselves are unchanged, so no environment fingerprint and no Snakemake environment hash moves. **Snakemake's own copies of the cassis and icsbgc rule environments take Linux twins.** Snakemake runs an environment's post-deploy script itself (`sh <spec>.post-deploy.sh` in the activated environment, with the `sh` of the host and no variable of FunSuite's), so `perl_xs_build_environment` cannot reach it: built from the original spec, the rule environment failed on Linux with `perl.h:822:10: fatal error: sys/types.h: No such file or directory` while installing `List::Util`, and `cassis_mining` / `icsbgc_mining` could not run. On Linux the two rules resolve `workflow/envs/cassis.yaml` and `icsbgc.yaml` to `cassis_linux.yaml` and `icsbgc_linux.yaml` when Snakemake is parsed (`setup_envs.rule_env_file`), each beside a `<name>_linux.post-deploy.sh`: the original script with six lines after `set -eu` that do what `perl_xs_build_environment` does (`PREFIX` from `$CONDA_PREFIX`, a one-line `xlocale.h` on `CPATH`, removed when the script ends). `funsuite setup` phase 3 builds the same file, so `snakemake --use-conda` finds the environment ready (the same hash; `snakemake --list-conda-envs` shows which file a rule resolves to). The specs are the originals byte for byte below a note, the named environments still come from the originals, and on macOS the rules resolve to the original files, so no Mac's Snakemake environment hash moves. The batch does not need these environments (it runs through the web job API), so `--skip-snakemake-envs` stays an option, but it is no longer a workaround.
3. **ANNEVO's pre-flight accepts `torch 2.1.0.post3`** (`annevo.same_release`): conda-forge's linux-64 `pytorch-2.1.0` is build 3 and reports `2.1.0.post3`, its macOS build 0 reports `2.1.0`; the exact comparison made the pre-flight call a correct environment wrong ("torch 2.1.0.post3 ... but 2.1.0 is pinned"), which would have stopped Gene Prediction's default strategy on the host. A post-release of the pinned release passes; every other difference still fails.
4. **CUPP and MASPR** pick their Linux x86_64 binaries (`bin/x86_64-unknown-linux-gnu/cupp`, `aden_predict`) and `starfish` is built from `starfish_toolkit.post-deploy.sh` with conda's `gxx_linux-64`; nothing to do.

## 4. Step by step on the Linux workstation

`W=/data/funsuite` below. Run the Mac part first.

### 4.1 On the Mac: send the checkout, the web build and the copies that cannot be downloaded

```bash
cd ~/Documents/work/dev/FunSuite-BGC-NP          # the checkout that holds the merged work
git status --short                                # clean: every run records the commit and whether the tree was dirty
npm --prefix web ci && npm --prefix web run build # web/dist is git-ignored and `funsuite view` refuses to start without it
REMOTE=<user>@<linux-host>
W=/data/funsuite
ssh "$REMOTE" "mkdir -p $W/licensed"
rsync -a --exclude .DS_Store --exclude '/third_party' --exclude '/results' --exclude '/data' --exclude '/uploads' \
      --exclude '/logs' --exclude '/.snakemake' --exclude '/web/node_modules' ./ "$REMOTE:$W/FunSuite-BGC-NP/"
# the licensed tools: your own copies, installed on the Mac by `funsuite setup --licensed-package` (Phobius: section 4.5). The
# rsync also carries each tool's manifest and `funsuite_licensed_choice.json`; the host ignores both (they are no file of the package) and
# you make the choice again there (section 4.3)
rsync -a --exclude .DS_Store third_party/signalp6/  "$REMOTE:$W/licensed/signalp6/"
rsync -a --exclude .DS_Store third_party/phobius/  "$REMOTE:$W/licensed/phobius/"
rsync -a --exclude .DS_Store third_party/deeploc2/ "$REMOTE:$W/licensed/deeploc2/"
# optional (10 GB): the ESM weights; without them `funsuite setup` downloads them from dl.fbaipublicfiles.com
rsync -a ~/.cache/torch/ "$REMOTE:$W/cache/torch/"
# TCDB as pinned on 2026-11-04: only for a host whose code predates the Zenodo fallback (below); setup builds it on the host
rsync -a --exclude .DS_Store third_party/tcdb/ "$REMOTE:$W/FunSuite-BGC-NP/third_party/tcdb/"
```

**TCDB needs no copying.** `funsuite setup --tools tcdb` on the host reads each pinned file from tcdb.org and, when tcdb.org fails or serves other bytes, from the Zenodo record of the pinned data (10.5281/zenodo.23954803), checked against the same pin; `manifest.json`'s `downloaded` names the source of each file (on 2026-11-06 the family table came from the record). The rest of this paragraph is for a host whose code predates the Zenodo fallback. TCDB has no numbered release: FunSuite pins the four files the site served on 2026-11-04 (`tcdb_db.py`), and tcdb.org rewrites its generated tables from week to week (the pins of 2026-10-21 and 2026-10-22 had stopped matching within two weeks: by 2026-11-02 the family table had grown, and on 2026-11-03 the substrate script answered 404), so `funsuite setup --tools tcdb` on the host works only while TCDB still serves those bytes, and otherwise fails naming the file that changed. An installation built from the pinned files (its `manifest.json` records the snapshot and the sizes) is kept by setup as it is, so the sure way is to run `funsuite setup --tools tcdb` on the Mac (it rebuilds `third_party/tcdb` for the 2026-11-04 snapshot in about a minute, 15 MB to download: `tcdb.faa`, `tcdb.dmnd` and the benchmark copy come out byte for byte as before, only `tcdb.refs.tsv` differs, in the 29 proteins of family 9.B.62) and then copy its `third_party/tcdb/` (58 MB) to the host. On the host that is the same pinned TCDB, the one the transport floors were calibrated on (re-run on this snapshot with the same result). The `.dmnd` files are DIAMOND's own format, read the same on Linux, and the pre-flight keeps them only with the DIAMOND that built them (the manifest's `diamond_version`, 2.2.8 on the Mac): on the host, `$FUNSUITE_MIBIG_BLAST_ENV/bin/diamond version` must print `diamond version 2.2.8` (bioconda's newest linux-64 build on 2026-11-03). **A host that already holds the installation of the older snapshot (2026-10-22) fails the TCDB pre-flight once it runs this code**, naming `funsuite setup --tools tcdb`: copy the Mac's new `third_party/tcdb/` over it before the code is updated, and never update the code of a host under a running batch. The four raw files of 2026-11-04 are in the Zenodo record (the maintainers published it on 2026-11-04), and setup reads it, which ends the copying.

**ENZYME needs no copying.** The pin is ExPASy's release of 04-Nov-2026 (it replaces its files in place and keeps no archive): `funsuite setup --tools enzyme` on the host downloads the two files (9.6 MB) from ftp.expasy.org and, when ExPASy fails or serves a later release, from version 2 of the Zenodo record of the pinned data (10.5281/zenodo.24010963), checked against the same pin. **A host that holds the installation of the release of 02-Sep-2026 fails the ENZYME pre-flight once it runs this code**, naming `funsuite setup --tools enzyme`, which replaces the two files; the Mac's copy cannot be copied over it, the Mac needs the same command.

The host needs no access to GitHub: `rsync` carries the `.git` directory, which is what lets every run record the FunSuite commit, and `web/dist`, which is built on the Mac. The licensed copies are the directories `--licensed-package` expects: the one that holds `signalp-6-package/` for SignalP 6, the one that holds `DeepLoc2/` for DeepLoc 2.1 (checked with `licensed_tools.resolve_source` on the Mac's installed copies: no layout problem) and the one that holds `phobius/` for Phobius 1.01. Which of the three the host uses is your choice at `funsuite setup` (section 4.3). SignalP 6 and DeepLoc 2.1 are covered by DTU's academic licence and Phobius by Stockholm University's ("academic users only", "private study, education or nonprofit research"): they stay on machines you are licensed for.

### 4.2 On the host: check, install Miniforge, source the profile

```bash
ssh <user>@<linux-host>
tmux new -A -s funsuite        # everything below runs for hours: tmux keeps it alive when ssh drops (`tmux attach -t funsuite` to come back)
W=/data/funsuite
cd $W/FunSuite-BGC-NP
bash scripts/linux_host/check_host.sh $W            # platform, space, limits, commands and every server `funsuite setup` talks to
bash scripts/linux_host/install_miniforge.sh $W     # pinned Miniforge3 26.9.4-1 into $W/miniforge3; touches nothing outside $W
source scripts/linux_host/funsuite-host.sh $W       # in EVERY shell you use for FunSuite; sourcing twice is harmless
```

`check_host.sh` reads one byte of a real file from every server (conda channels including `repo.anaconda.com`, which twelve environment specs list as `defaults`, PyPI, CPAN, GitHub, crates.io for HelixerPost's cargo build, Zenodo, the ESM weights, eggNOG, KOfam, dbCAN, OrthoDB, EBI, UniProt (its FTP, and its REST API for PHI-base's sequences), NCBI, ExPASy, GO, TCDB, PubChem, and the run-time services of Gene Prediction, 4 and 5). A failed line only matters for the tools in its last column. Fix the proxy or the firewall before going on; the workstation inventory did not test `repo.anaconda.com`, `index.crates.io` or `dl.secondarymetabolites.org`.

### 4.3 The root environment, then `funsuite setup`

```bash
mamba env create -f environment.yml                # the root environment: the CLI, the web server, the package in editable mode
conda activate funsuite-bgc-np
funsuite setup --skip-snakemake-envs --log-dir $W/logs --licensed signalp6,phobius,deeploc2 \
    --licensed-package signalp6=$W/licensed/signalp6 --licensed-package phobius=$W/licensed/phobius \
    --licensed-package deeploc2=$W/licensed/deeploc2     # add targetp (the Linux build, run natively here) as section 4.7 says
```

- **The licensed tools are your choice, and setup needs it before it installs anything.** In tmux setup has a terminal and would ask which of SignalP 6, DeepLoc 2.1 and Phobius to use and, for each one chosen, the directory; the command above gives the whole answer (`--licensed` lists the tools you use, `--licensed none` uses none, `--licensed all` all three) so it never waits and a script can run it. Naming a copy with `--licensed-package` chooses that tool by itself. With no terminal (a script, `nohup`, output piped to a file), no `--licensed` and no choice recorded, `funsuite setup` **stops, exit 2, naming `--licensed`**; a tool you chose with no usable files stops it before anything is installed, exit 1, naming the tool and the command. The answer is recorded in `funsuite_licensed_choice.json` in each tool's directory under `third_party/`, so the later plain `funsuite setup` and `funsuite setup --tools ...` runs keep it, and `funsuite setup --check-only` prints it. A tool you did not choose is "not chosen at setup": no run checks or runs it.

- A new tmux window, or any other shell, starts without the profile's variables and without the `conda` function: `source` the profile and `conda activate` again there (the window you started in keeps them when you re-attach).
- `--skip-snakemake-envs` leaves out phase 3, the pre-built copies of the Snakemake rule environments (on Linux the cassis and icsbgc ones are built from their Linux twins, section 3 item 2): the batch runs through the web job API, which never runs Snakemake, so it needs none of them. Leave the option out if you want to run `snakemake --use-conda` there.
- Reading what `funsuite setup` prints: a failure never stops the other tools; the summary at the end lists what is ready, not ready, failed or blocked, and the command exits 1 when a tool is not ready. Rerun it: finished parts are reused.
- Opt out of ANNEVO (non-commercial licence) with `--skip annevo` if your use is not academic.

When it ends, **open a fresh shell**: setup stored the `FUNSUITE_<TOOL>_ENV` variables in the root environment, and conda sets stored variables only when an environment is *activated* in a shell where it was not active.

```bash
exit                                                # or open a new tmux window
source $W/FunSuite-BGC-NP/scripts/linux_host/funsuite-host.sh $W
conda activate funsuite-bgc-np
funsuite setup --check-only                         # audits every tool where it runs; downloads nothing; exits 1 when a tool is not ready
conda clean --all --yes && pip cache purge          # gives the caches back (about 37 GB)
```

### 4.4 Your NCBI API key and e-mail (once, kept out of the checkout and out of the shell history)

Gene Prediction asks NCBI (Datasets and E-utilities) for the host genome of every Starship, and `funsuite setup` reads MIBiG's records from NCBI nuccore. NCBI allows **3 requests a second without an API key and 10 with one**, and the batch runs **twelve workers at the same time** (`--workers 12`): without a key they exceed the limit together and NCBI answers HTTP 429; with one, refusals are rare and FunSuite retries them. FunSuite reads the key from `FUNSUITE_NCBI_API_KEY` (and an optional contact address from `FUNSUITE_NCBI_EMAIL`) and sends them only when they are set.

Keep them in `$W/private.env`, which `funsuite-host.sh` sources **only when it is a regular file (not a link) that you own and that group and others cannot read (mode 600)**; any other file is refused with the `chmod` that fixes it, and the profile never prints a value (its summary says `loaded FUNSUITE_NCBI_API_KEY from private.env` or `FUNSUITE_NCBI_API_KEY not set`). Create it with hidden typing, so that no value is on a command line, in `ps` or in the shell history (`printf` and `read` are shell builtins; the history keeps the text `$val`, not the key):

```bash
W=/data/funsuite
( umask 077 && printf "Enter FUNSUITE_NCBI_API_KEY (typing hidden): " && read -rs val && echo \
  && printf 'export FUNSUITE_NCBI_API_KEY=%q\n' "$val" >> $W/private.env && echo "Saved." )
# optional: the address NCBI may write to if a client misbehaves
( umask 077 && printf "Enter FUNSUITE_NCBI_EMAIL (typing hidden): " && read -rs val && echo \
  && printf 'export FUNSUITE_NCBI_EMAIL=%q\n' "$val" >> $W/private.env && echo "Saved." )
chmod 600 $W/private.env                  # the work root has an ACL: this also clears its mask, and the profile refuses anything else
ls -l $W/private.env                      # -rw-------
source $W/FunSuite-BGC-NP/scripts/linux_host/funsuite-host.sh $W   # its summary says: loaded FUNSUITE_NCBI_API_KEY from private.env
```

The file lives in the work root, outside the checkout: the `rsync` of section 4.1 never carries it, `git` never sees it, and no key is in this repository (code, tests, documentation or commits). To replace a key, delete the line (or the file) with an editor and run the commands again.

### 4.5 Phobius, the transmembrane source (for the next release)

A run with DeepTMHMM2 left out (`--no-deeptmhmm2`; v0.2.0's native route had to, until it got its runtime, section 4.6) has **no transmembrane source** unless Phobius is installed: `tm_count` is null, transport roles are withheld or flagged `tm_unchecked` and the secretion class is `topology_not_assessed` for every gene. Phobius 1.01 is your own licensed copy, run by InterProScan on the host without containers. Three facts of the native route, all checked by `funsuite setup --check-only`:

- **`/usr/bin/perl` must be the full Perl.** `phobius.pl` starts `#!/usr/bin/perl -w` and loads `IPC::Open2`, `Fcntl`, `POSIX` and `FindBin`; a minimal Ubuntu 22.04 has the interpreter from `perl-base` and no `FindBin` (`Can't locate FindBin.pm`, measured). The conda Perl of `funsuite-interproscan-native` does not help: the shebang is fixed and FunSuite never edits your copy.
- **The decoder is the 64-bit one.** InterProScan copies the `phobius/` directory into each task and rewrites the copy's `phobius.pl` to call `decodeanhmm.64bit`, a static x86-64 executable; the 32-bit `decodeanhmm` runs on no host without 32-bit libraries. The pre-flight starts the 64-bit decoder and reads its banner (`decodeanhmm 1.2211d`) because `phobius.pl` sends the decoder's errors to `/dev/null` and a decoder that cannot start ends as "Could not read provided fasta sequence".
- **The directory must not be mounted `noexec`** (`$W/FunSuite-BGC-NP/third_party/phobius`).

Phobius is one of the licensed tools you choose at setup (section 4.3). To add Phobius to a host that is already installed: it needs the code of the release that has `phobius` (send the checkout again, section 4.1) and **no batch job may be running**, because setup rewrites InterProScan's `licensed.conf` and install record and a job that starts in between fails its pre-flight. A tree annotated before is not re-run by this: the application list is in the cache key of `interproscan_ingest`, so only a new run (or a re-run you ask for) runs InterProScan again, with Phobius.

```bash
# on the Mac
REMOTE=<user>@<linux-host>; W=/data/funsuite
rsync -a --exclude .DS_Store third_party/phobius/ "$REMOTE:$W/licensed/phobius/"
# on the host, in a shell that sourced the profile and activated funsuite-bgc-np
cd $W/FunSuite-BGC-NP
funsuite setup --tools phobius,interproscan --licensed phobius --licensed-package phobius=$W/licensed/phobius --skip-snakemake-envs --log-dir $W/logs
funsuite setup --check-only --tools phobius,interproscan --log-dir $W/logs     # phobius ready; interproscan ready (the native checks include Phobius's perl and decoder)
```

### 4.6 DeepTMHMM2, the other transmembrane source (for the next release)

DeepTMHMM2 is **free for academic use and no licensed tool** (confirmed 2026-11-04): it is not on the list of section 4.3, needs no copy from you and is installed by default. `funsuite setup --tools interproscan` creates a third conda environment for a native install, `funsuite-interproscan-deeptmhmm2`, with the software of the image InterProScan runs it in: conda-forge's CPU PyTorch 2.10.0, the DeepTMHMM2 package at the image's commit, its ten checkpoints and ESM-2 650M, every file pinned by size and sha256 (`docs/bgc_annotate.md` section 12.13). What to know on this host:

- **Disk and downloads.** About 3 GB are downloaded (0.4 GB of conda packages, 0.13 GB of the package and checkpoints from `raw.githubusercontent.com`, 2.6 GB of ESM-2 650M from `dl.fbaipublicfiles.com`; `check_host.sh` tests both servers) and the environment takes 4.2 GB, **2.5 GB of it its own copy of ESM-2 650M**: it does not read or change `$W/cache/torch` (the launcher points `TORCH_HOME` at the environment), so a second copy exists if ConTP is installed.
- **Memory.** One DeepTMHMM2 task asks Nextflow for 8 GiB and peaked at 7.4 GB in the run measured on the container route (natively, 5.6 GB for 13 proteins of 57 to 3,955 residues). The pre-flight reads what the process can use (the smaller of `MemTotal` and the lowest cgroup limit, for instance a systemd `MemoryMax`) and **refuses a host below 15,360 MiB** (7,680 MiB before it was doubled after DeepTMHMM2 passed 8.3 GiB on the 514 BGC proteins of *Rickiella edulis*, the longest 5,677 residues); the 503 GB of this host are far above it. A run holds about two such tasks at once (half of `--cpus` each), so a run in its DeepTMHMM2 phase holds up to about 15 GB and **twelve runs at once up to about 180 GB**, against the 384 GB available when the batch was started (`free -g` while the runs are in BGC Annotate's InterProScan, the heaviest part).
- **Time.** Measured under x86 emulation on a Mac (so only an upper bound for your CPU): 5.2 seconds a protein on 4 threads for proteins of 76 to 558 residues, 16.5 seconds a protein on average for 13 proteins of 57 to 3,955 residues (223 s in all), the same for the native environment and the container image, whose predictions are identical. Measure it on the host with the commands below before choosing the batch's `--cpus`.
- **The running batch.** `funsuite setup --tools interproscan` rewrites InterProScan's install record: **no batch job may be running** (as for Phobius, section 4.5). v0.2.0's record lists one application fewer than the new release expects, so after the new code is in place the pre-flight of every run says so and names the command; nothing is lost, the pipeline and the data are kept and the trees already annotated are not touched (the application list is in the cache key of `interproscan_ingest`, so a new run runs InterProScan again, now with DeepTMHMM2).

```bash
# 1. Without touching the running batch: measure DeepTMHMM2 on its own, in a prefix of its own (3 GB), from the release's two files
#    (on the Mac, from the checkout that holds the release: rsync workflow/envs/interproscan_deeptmhmm2.yaml and interproscan_deeptmhmm2.post-deploy.sh to $W/trial/)
W=/data/funsuite; source $W/FunSuite-BGC-NP/scripts/linux_host/funsuite-host.sh $W
mamba env create -y -p $W/trial/dtm2 -f $W/trial/interproscan_deeptmhmm2.yaml
conda run -p $W/trial/dtm2 sh $W/trial/interproscan_deeptmhmm2.post-deploy.sh      # fetches and checks every pinned file; stops on any difference
# 2. Seven proteins of A. fumigatus chromosome 6, on 4 threads; prints the exit status, the seconds and the peak resident memory
cd $W/FunSuite-BGC-NP
python3 - "$W/trial/dtm2" "$W/trial/out" <<'PY'
import resource, subprocess, sys, time
prefix, out = sys.argv[1:3]
t = time.time()
rc = subprocess.run([prefix + "/bin/dtm2", "--model-dir", "/opt/deeptmhmm2", "--device", "cpu", "--threads", "4", "--simplify-io",
                     "tests/fixtures/annotation/localization/interproscan/proteins.fasta", out]).returncode
print("exit", rc, round(time.time() - t), "s", resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss // 1024, "MiB peak")
PY
```

```bash
# 3. After the batch has ended (or in a window with no job running), the normal way; then a fresh shell as in section 4.3
funsuite setup --tools interproscan --skip-snakemake-envs --log-dir $W/logs --licensed <your answer of section 4.3>
funsuite setup --check-only --tools interproscan --log-dir $W/logs     # interproscan ready; its record lists DeepTMHMM2 and the native checks include dtm2 --help
```

### 4.7 TargetP 2.0, the second opinion of the secretion class

TargetP 2.0 is the fourth licensed tool of section 4.3 (DTU's academic licence, the same terms as SignalP 6's; `docs/third_party_licenses.md` section 3.8). **It is a platform binary, and FunSuite runs DTU's Linux x86-64 build everywhere**
: natively on this host (no container, no image), in a pinned `linux/amd64` container on a Mac. The Darwin build is refused at setup, whichever host. Download DTU's Linux archive (`targetp-2.0.Linux.tar.gz`, from the page
`https://services.healthtech.dtu.dk/services/TargetP-2.0/`: an academic e-mail address; the link and the licence `targetp-2.0_license.txt` are emailed), extract it on the Mac or on the host, put the emailed licence beside `targetp-2.0/` (setup copies
a file there whose name holds `licen` and `targetp` and records its sha256 in the manifest's `licence_files`) and give setup the directory that holds `targetp-2.0/`:

```bash
mkdir -p $W/licensed/targetp && tar -xzf ~/Downloads/targetp-2.0.Linux.tar.gz -C $W/licensed/targetp      # makes $W/licensed/targetp/targetp-2.0/bin/targetp
cp ~/Downloads/targetp-2.0_license.txt $W/licensed/targetp/                                                # DTU's emailed licence, beside targetp-2.0/ (recorded, never published)
funsuite setup --tools targetp --licensed targetp --licensed-package targetp=$W/licensed/targetp --skip-snakemake-envs --log-dir $W/logs
funsuite setup --check-only --tools targetp --log-dir $W/logs        # targetp 2.0: ready: bin/targetp is the Linux build, every file's size and sha256, and `targetp -version` loads natively
python -c "import json,sys; m=json.load(open(sys.argv[1])); print(m['licence_files'], m['version'])" third_party/targetp/funsuite_licensed_manifest.json     # the licence file recorded
```

With `--tools targetp` the plan holds TargetP alone, so the choices recorded for the other licensed tools are left as they are (`--licensed` is the whole answer only for the tools in the plan). The directory must not be mounted `noexec`: the pre-flight
runs `targetp -version` and fails naming the loader error (`error while loading shared libraries ...`, `Permission denied`, a signal) when the program cannot load. **Check the native route against DTU's own run** (three proteins, a few seconds; DTU's
`test/example_short_summary.targetp2` was made by its native Linux run, and the Mac's container run reproduced it byte for byte but for the timestamp line):

```bash
T=$W/licensed/targetp/targetp-2.0; D=$(mktemp -d $W/tmp/targetp-check.XXXXXX); mkdir $D/tmp
$T/bin/targetp -fasta $T/test/example.fsa -org non-pl -format short -prefix $D/example -tmp $D/tmp
diff <(grep -v '^# TargetP' $D/example_summary.targetp2) <(grep -v '^# TargetP' $T/test/example_short_summary.targetp2) && echo "native run == DTU's shipped summary"
```

Then the first run with the copy is the check of what was read from other pipelines' code and not from the program (`docs/bgc_annotate.md` §14.12): run `funsuite bgc-annotate` on one small Starship and read `bgc_annotate/raw/localization/*/targetp_summary.targetp2`,
`targetp_run.json` (`"kind": "native"`) and the tool run `TargetP` of the report (`metadata.annotator_summaries.localization.targetp.route`). A host without Phobius has TargetP as an additional signal-peptide source, not as a transmembrane source: the
secretion class still needs one.

### 4.8 EffectorP and its Java environment (for the next release)

BGC Annotate's `effector_predict` annotator is a default annotator, so the pre-flight of every run now names `effectorp`: the host needs `funsuite setup --tools effectorp` once (67 MB downloaded from `github.com/JanaSperschneider/EffectorP-3.0`, 14 MB kept in `third_party/effectorp`, plus the conda environment `funsuite-effectorp`: python 3.12 and OpenJDK 17, about 170 MB; no system Java is needed). The curated-Starship batch passes no host context, so the annotator records `not_requested`, "host context undeclared", for every Starship and runs no model; the pre-flight asks for EffectorP only under a host context that runs it (`plant` or `both`), so the batch needs **no** EffectorP installation (a plain `funsuite setup` still installs it). Checked on a `linux/amd64` container of the Mac (Rosetta): the environment solves for linux-64 and builds in 14 s, the JVM is `lib/jvm/bin/java` (`17.0.18-internal`) and EffectorP's own self-test (`Effectors.fasta`, 9 proteins, 60 WEKA runs) took 33 s and wrote a table byte-identical to the one recorded on macOS.

### 4.9 FunVFPred and its PyTorch environment (for the next release)

BGC Annotate's `funvfpred` annotator (the animal / human-track virulence classifier) is a default annotator that runs only under `--host-context animal` or `both`. The pre-flight asks for its files and environment only under such a host context, so **the curated-Starship batch (no host declared) needs nothing of it**: it records `not_requested`, "host context undeclared", for every Starship. A plain `funsuite setup` installs it anyway (74 MB downloaded into `third_party/funvfpred`: FunVFPred's code and trained forest and the two UniRep files TAPE would otherwise fetch at run time; plus the conda environment `funsuite-funvfpred`: python 3.12, PyTorch 2.7.0 CPU, scikit-learn 1.6.1 and `tape-proteins` 0.5 installed by `funvfpred.post-deploy.sh`, about 1.5 GB); `funsuite setup --tools funvfpred` installs it alone, and a host that will annotate animal- or human-pathogen genomes needs it. The environment solves for linux-64 (and linux-aarch64); at about 7 ms a residue on one CPU, give `--cpus` to run chunks side by side.

### 4.10 Before the batch

`ulimit -n` must read the hard limit (the profile prints it). Start the server and the batch from a shell that sourced the profile and activated `funsuite-bgc-np` (`scripts/starbase_batch/README.md`).

### 4.11 Locked environments: check the PyPI lists and export the Linux pins (once, on the host, after `funsuite setup --check-only` is green)

Every environment of `workflow/envs/` is built from two pins. **The conda packages**: `<spec stem>.<platform>.pin.txt` beside the spec, the explicit package list (`conda list --explicit --md5`) of an environment that passed the check; Snakemake builds from it when it finds one, and `funsuite setup` creates a named environment from it (`conda create --file`). The Mac's pins are in the repository (`osx-arm64`, and `osx-64` for the Rosetta environments `antismash`, `smips`, `meme` and `starfish_toolkit_macos`). **The Linux ones can only come from the environments of this host**, which is why they are not in the release yet: nobody else can say what linux-64 resolved. **The PyPI packages**: `<spec stem>.post-deploy.sh` installs them, each `name==version` with the sha256 of every file PyPI lists for it, `--no-deps --require-hashes`, then the funsuite package editable. Those lists were made from the Mac's environments and already hold the Linux x86-64 wheel (or the sdist) of every package; each list was resolved for Linux x86-64 with `uv pip compile --python-platform x86_64-manylinux_2_28` and needs nothing more there than it holds, except `maspr`'s, which lists with a Linux marker the 13 CUDA wheels and triton that torch 2.2.0's Linux wheel pulls in (about 5.5 GB of wheels). So there is nothing to make for the PyPI packages on this host, only to check that they came out as listed.

On the host, from the checkout, in a shell that sourced the profile and with the environment `funsuite-bgc-np` activated. Nothing below activates, installs, creates or removes an environment: the exporter runs `conda list -n <environment> --explicit --md5` for each spec (and `conda list -p <directory>` for the one rule environment no named environment shares, starfish's), and `check` reads each environment's installed packages.

```bash
cd $W/FunSuite-BGC-NP
funsuite setup                                              # builds every environment from the specs; the post-deploy scripts install the hash-checked PyPI packages
funsuite setup --check-only                                 # must be green: a pin is made from an environment that passed it
python scripts/pip_pins.py check --all                      # one line per environment (the named one and Snakemake's copy); exit 1 and a list of packages on any difference
scripts/linux_host/export_env_pins.sh --out $W/env-pins      # --list shows what it will decide without running conda
less $W/env-pins/manifest.tsv                                 # one row per spec: exported, or skipped and why (pip section, twin, no environment built from it)
ls $W/env-pins/*.linux-64.pin.txt | wc -l                    # 43 to 47, depending on what this host built (not DeepLoc 2.1's, the native InterProScan ones or classyfire.yaml unless it built them)
```

A line of `check --all` that is not "the packages pip installed are the script's" means this host's pip installed something the list of the script does not hold (or another version): keep the output, do not export, and send it back. The Linux twins `cassis_linux.yaml` and `icsbgc_linux.yaml`, which the rules build there, are exported from the named environments `funsuite-cassis` and `funsuite-icsbgc` (the same packages) under their own names.

Bring the pins back to the Mac, add them to the repository and run the checks (on the Mac, in the repository root):

```bash
rsync -a "$REMOTE:$W/env-pins/" env-pins-linux/
cp env-pins-linux/*.linux-64.pin.txt workflow/envs/ && git add -f workflow/envs/*.linux-64.pin.txt
python -m pytest -m "not integration" -q tests/test_env_pins.py tests/test_pip_pins.py
git commit -m "feat(envs): linux-64 pins of the environments built on the Linux host" -m "- one <spec stem>.linux-64.pin.txt per spec the host built, exported with scripts/linux_host/export_env_pins.sh"
```

`tests/test_env_pins.py` fails a pin that is not the explicit list of its spec (a package of another platform, a bad md5, a package twice, a version the spec does not allow, a pin beside a spec with a `pip:` section), and a rule environment left without a pin once the repository has Linux pins at all. Pull the commit on the host and run `funsuite setup` once more: an environment that already holds exactly the pinned packages and was built from the same spec and script is kept, and only Snakemake's rule environments are built again (their names now include the pin).

## 5. What the profile sets, and why `HOME` is redirected

`source scripts/linux_host/funsuite-host.sh <work root>` exports each variable below, set to the directory shown under the work root (the table `FUNSUITE_HOST_VARIABLES` in the script, which `tests/test_linux_host_profile.py` reads), creates the directories, puts the work root's Miniforge on `PATH` with the `conda` shell function, and raises the soft open-files limit to the hard limit.

| Variable | Directory | Who reads it |
|---|---|---|
| `HOME` | `home` | everything that has no variable of its own (below) |
| `TMPDIR` | `tmp` | Python's `tempfile`, `mktemp` in the post-deploy scripts, conda, Snakemake |
| `XDG_CACHE_HOME`, `XDG_CONFIG_HOME`, `XDG_DATA_HOME`, `XDG_STATE_HOME` | `cache`, `config`, `data`, `state` | torch's hub cache (with `TORCH_HOME`), the NCBI cache, matplotlib, anything XDG-aware |
| `CONDA_PKGS_DIRS` | `conda-pkgs` | conda and mamba's package cache |
| `PIP_CACHE_DIR` | `cache/pip` | pip (the post-deploy scripts and `funsuite-maspr`'s torch wheel: 3 GB) |
| `TORCH_HOME` | `cache/torch` | ESM-1b / ESM-2 weights (BGC-MAC/MAP, MASPR, ConTP, DeepLoc 2.1, f-BGM) |
| `HF_HOME` | `cache/huggingface` | CoreFinder (transformers) |
| `KERAS_HOME`, `NUMBA_CACHE_DIR`, `TRITON_CACHE_DIR`, `MPLCONFIGDIR` | `cache/keras`, `cache/numba`, `cache/triton`, `config/matplotlib` | the Python stacks |
| `PERL_CPANM_HOME` | `cache/cpanm` | `cpanm` in the cassis / icsbgc / smips post-deploy scripts |
| `PARALLEL_HOME` | `config/parallel` | GNU parallel (KofamScan) |
| `NXF_HOME`, `NXF_TEMP` | `cache/nextflow`, `tmp` | Nextflow (SMIPS, InterProScan) |
| `FUNSUITE_NCBI_CACHE_DIR` | `cache/funsuite/ncbi` | Gene Prediction's NCBI retrieval cache |

**Why `HOME` too (measured).** In the linux/amd64 container, with every variable above set and `HOME` left alone, building the root environment and 30 tool environments (their post-deploy scripts included: pip, cargo, cpanm, make) and running each tool's pre-flight left exactly one file in the real home: `~/.conda/environments.txt` (1.6 KB; conda registers every environment there and has no variable to move it). That is small, but it is a write, and FunSuite's own defaults are the other half of the answer: its home-based asset roots (`tool_assets.home_assets_dir()`, `~/.funsuite/`: the pre-flights of `starfish` and `icsbgc` name `~/.funsuite/starfish/db` and `~/.funsuite/icsbgc` as where `funsuite setup` installs their profile HMMs, and those of `bigscape` and `mibig_blast` also look in `~/.funsuite/pfam` and `~/.funsuite/mibig`; 0.3 GB on the development Mac), the ClassyFire and Deep-PK REST caches (`default_cache_dir()`: `~/.funsuite/<service>/cache`, no variable) and torch's and the NCBI cache's fallback `~/.cache`. Redirecting `HOME` catches all of those and the tools nobody listed (`~/.nextflow`, `~/.parallel`, `~/.cpanm`, `~/.java`, `~/.keras`, `~/.triton`, `~/.config/*`) without a list that has to be kept complete; the variables above stay as a second line and name the big caches explicitly. The cost: the FunSuite shell does not see your `~/.gitconfig`, `~/.ssh` or `~/.bashrc` (already read by the time you source the profile). Your real home is in `FUNSUITE_REAL_HOME`; use another shell for anything that needs it.

`TMUX_TMPDIR` is not set: tmux's socket is a few bytes in `/tmp`, and a variable would make `tmux attach` fail from a shell that did not source the profile. Java's own `java.io.tmpdir` ignores `TMPDIR`; Nextflow takes `NXF_TEMP`.

## 6. When something goes wrong

- **`install_miniforge.sh` says too little free space**: the work root is on the wrong disk; `df -h <work root>`.
- **`funsuite setup` fails on an environment**: the log is `<log dir>/run-*/env-<name>.log`; `funsuite setup --tools <tool>` redoes one tool and the tools it needs.
- **An environment fails its post-deploy script's `pip check`** ("pandas 3.1.1 has requirement numpy>=2.0.2 ... but you have numpy 1.26.4", "... requires six, which is not installed"): until this host's pins are in the repository (section 4.11), each spec is the only lock on Linux, and it must state what its PyPI list takes from conda. Setup removes the environment it could not complete and creates it again on the next run; report the line, which names the package the spec has to state.
- **A tool is "not ready"**: `funsuite setup --check-only --tools <tool>` names the missing file, binary or package and the command that fixes it; nothing is downloaded by a run.
- **`Too many open files`**: the profile was not sourced in that shell (`ulimit -n`).
- **A server is unreachable**: `check_host.sh` names which tools need it; configure the proxy (`https_proxy`) and run it again.
- **Something wrote to the home or `/tmp` anyway**: that is a bug of this guide; the proof in section 7 shows how it was looked for.
- **A Starship failed in BGC Annotate with `ERROR ~ Buffer underflow.` in the InterProScan log** (4 of the 368 curated Starships of the v0.2.0 batch, each completed when run again): a race inside Nextflow between InterProScan members that split the same FASTA (`docs/bgc_annotate.md` §12 item 14). The run starts that InterProScan run again once, in a new Nextflow session, and says so in the job log ("retried once after Nextflow's Buffer underflow"), and in the chunk's run record (`retries`), never as a report warning; a Starship that still fails names both attempts, and only then is it run again by hand (`run_batch.sh --retry-failed`).

## 7. How this was checked

**Where.** A linux/amd64 `ubuntu:22.04` container (glibc 2.35, run by Rosetta on an Apple-silicon Mac, 4 CPUs, 12 GB) whose userland is what the workstation inventory lists and nothing more (git, curl, wget, rsync, perl, python3: no compiler, no conda, no root), an ordinary user account, the work root `/data/funsuite` on a volume, and Miniforge 26.9.4-1 installed by `install_miniforge.sh`. Everything below ran through the package's own code (`setup_envs.ensure_tool_env`, `funsuite setup`).

**Solves.** `mamba env create --dry-run` for linux-64 with glibc 2.35 and Miniforge's default channel configuration, for `environment.yml` and all 37 files of `workflow/envs/`: every one solves except `helixer.yaml` (section 3, item 1; `helixer_linux.yaml` solves and builds) and `hitec_macos.yaml` (`libblas=*=*accelerate`: a macOS file, not used on Linux).

**Builds** (35 environments, all with their post-deploy scripts and then each tool's pre-flight, seconds on a warm package cache): `meme` 43, `cassis` 72-102, `icsbgc` 89, `smips` 63, `kcb` 8-12, `eggnog` 15, `paras` 18, `mibig_blast` 19, `mmseqs2` 29, `metaeuk` 7, `minimap2` 14, `miniprot` 5, `tsebra` 8, `evm` 7, `kofamscan` 8, `maspr` 333 (5.5 GB of CUDA wheels), `dbcan` 22, `funbgcex` 139, `raichu` 25, `helixer` 92 (HelixerPost compiled: 49 s of cargo), `starfish_toolkit` 131 (CNEFinder compiled with conda's g++), `antismash` 91, `bigscape` 84, `chamois` 36, `hitec` 46, `annevo` 35, `contp` 44, `geneml` 90, `tiberius` 82, `vipsania` 24, `fbgm` 69, `corefinder` 81, `admet_ai` 44, `bgc_mac_map` 43, `npclassifier` 91 (seconds). Not built: `deeploc2` (a licensed tool's environment, built only when your copy is given; its spec solves), and the two rule-only specs `classyfire.yaml` and `starfish.yaml` (Snakemake's, solved). With every helper's variable set, each tool's pre-flight reported only missing assets (`funsuite setup` downloads them) except the two findings of section 3 (the ANNEVO torch version, since fixed) and the MEME / FIMO checks, which passed. `geneml`, `admet_ai`, `chamois`, `raichu`, `funbgcex`, `mmseqs2`, `metaeuk`, `minimap2`, `miniprot`, `tsebra` and `evm` report **ready**; `hitec` and `contp` do once `funsuite setup` has installed their assets.

**Re-checked on 2026-12-09, after the first `funsuite setup` on the host.** Five environments that built in November failed there: their post-deploy scripts' `pip check` refused what the conda solve of that day gave (numpy 1.26.4 from biopython 1.78 of the `defaults` channel, and no `six` once conda-forge's python-dateutil 4.0.0 stopped depending on it). In the same container (Miniforge 26.9.4-1, mamba 2.9.0, the host's) the specs as they now are built and passed `pip check`: `mibig_blast` (numpy 2.5.5, DIAMOND 2.2.8), `funbgcex` (python 3.12.16, numpy 2.5.5), `admet_ai` (python 3.12.16, numpy 2.5.5, pytorch 2.15.0), `cassis_linux` and `icsbgc_linux` (python 3.12.16, numpy 2.5.5, every Perl module loaded) and `interproscan_native`, whose download of `sfld_postprocess` met one cut TLS handshake of the EBI FTP and passed on its second attempt.

**Snakemake's rule environments of cassis and icsbgc.** In the same kind of container (`snakemake --use-conda` 9.27.0, an environment of the root spec's Python, MEME 4.11.2 from `meme.yaml`, the CASSIS clone at its pinned commit): the original `cassis.yaml` built through Snakemake failed in its post-deploy script (`Installing List::Util failed`, `perl.h:822:10: fatal error: sys/types.h: No such file or directory`, 37 s); `prebuild_snakemake_env` (what `funsuite setup` phase 3 runs) built `cassis_linux.yaml` and `icsbgc_linux.yaml` (1 min 45 s together, 1.6 GB and 339 MB), `snakemake --list-conda-envs` showed the rules resolve to those two files and to the same hashes, every perl module of `cassis.pl` and `Sys::CpuAffinity` loads in both, and `snakemake results/<sample>/c_step1_bgc_mining/tools/cassis --use-conda` with the real `onstart` pre-flight ran one job in 46 s (a 60 kb fragment of *A. fumigatus* Af293 chromosome 6 around `gliP`, 21 genes, anchor `AFUA_6G09660`, 4 CPUs): `cassis.pl` ran in the twin's perl 5.32.1 with MEME 4.11.2 and, the contig having 15 promoter regions only, reported no cluster for the anchor (the point was the perl stack, not a prediction). The unit tests of the change (and of `test_setup.py`, `test_workflow_patterns.py`, `test_workflow_config.py`, `test_helixer_runner.py`) passed in the container but for two tests that need rdkit, which that environment did not carry.

**CUPP.** The archive of Zenodo record 23248714 (373,084,597 bytes), its `x86_64-unknown-linux-gnu/cupp` (6,734,088 bytes, sha256 `9f24e07f...`, equal to the pin in `cupp.py`) runs in the container (`CUPP 4.0.0`; it links glibc and libgcc only) and `cupp.platform_binary("Linux", "x86_64")` selects it.

**The profile, with the home read-only and `/tmp` a 1 MB tmpfs** (`docker run --read-only --tmpfs /tmp:size=1m`; a write to either fails with `Read-only file system` or fills it): after sourcing `funsuite-host.sh`, `funsuite setup --check-only` and a real `funsuite setup --tools geneml,chamois,admet_ai,raichu,funbgcex,mmseqs2,metaeuk,miniprot,minimap2,tsebra,evm,hitec,contp --skip-snakemake-envs` ran (13 of 13 ready; it downloaded the HIT-EC checkpoint, the ConTP files and ESM-2 650M, 3 GB, into the work root and checked their sizes and sha256), a fresh activation then passed `funsuite setup --check-only` (11 of 11, exit 0), `kcb` (pip) and `cassis` (CPAN, compiled) were built again from scratch, and `funsuite gene-prediction --check-input` stopped at the starfish pre-flight with its log in the work root. Afterwards the real home held `.bash_logout`, `.bashrc` and `.profile` and nothing else, `/tmp` was empty, and the profile's `HOME` held conda's `environments.txt` (and Rosetta's own cache, which exists only under emulation).

**The unit tier on Linux** (`python -m pytest -m "not integration"` in the container, before the last edits): 11,073 passed and 20 failed, all of them artefacts of the container: 17 tests that kill a process group (the container has no init process, so the killed workers stay zombies; the same tests pass in a container started with `--init`, 742 tests of the touched files and the process-group files passed there with the final code), one that read a temporary file a concurrent environment build had left in the copy, one that predates the `CPATH` declaration and one that counted Rosetta's cache in a home.

**Not verified.** The real workstation host (its ACLs on the work root, whether `repo.anaconda.com`, `index.crates.io` and the ESM server answer: `check_host.sh` asks them); the full `funsuite setup` (134 GB of downloads: the 13 tools above stand for it); any prediction on Linux (only pre-flights ran: HelixerPost was built with rust 1.77.2 and prints its usage, but no gene was predicted with it); an `icsbgc_mining` job on Linux (the `cassis_mining` job was run; the icsbgc twin was built and loads every perl module and pyhmmer, but its job needs the antiSMASH databases); the other Snakemake rule environments on Linux (only the two perl ones were built); `funsuite-deeploc2`'s build; the speed of anything (the container is emulated).
