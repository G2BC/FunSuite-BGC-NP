# T583 · starfish's Apptainer image, and the Linux toolkit, on the latest MetaEuk, HMMER and bedtools

**Status:** done (t583-starfish-image-latest-toolkit, this commit; the image was built with Apptainer 1.5.4 in a linux/amd64 Docker container and `funsuite starfish` ran inside it on Af293 with and without gene models, 15 captains identical to the fixture; unverified: a gated Snakemake `--use-apptainer` run against the image and a native Linux host)

**Feature:** Step 0 · Gene Prediction · lane Families

Setup + containers · effort S · depends on: T569

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, `docs/gene_prediction.md` §4.10 and the files under **Files**. Board protocol as for every
card: one task = one branch = one commit in its own worktree; never touch the main checkout, `~/funsuite-demo/`, `third_party/` or port 8080; no download or configuration at
run time (`funsuite setup` does all of it); a missing binary, package, weight or database is a loud pre-flight failure, never a silent fallback; set this file's `**Status:**` line.

## Why this card exists

T569 moved the starfish toolkit of Step 0 and Step 1 to the latest MetaEuk 7.bba0d80, HMMER 3.4 and bedtools 2.31.1 (board decision 65, U28: "try to use the latest version
always, step 0 and 1"). The chain was run with them on this Mac (osx-64 under Rosetta 2) and gave the same captains as with MetaEuk 6 on *A. fumigatus* Af293 and on a
Starbase Starship. Two places still carry the old pins, and the Linux half was not run:

1. **`workflow/containers/starfish.def`** (the optional Apptainer image of the `starfish_mining` rule, `use_container: true`) installs the `egluckthaler::starfish` 1.1.0 package,
   whose run requirements pin MetaEuk 6.a5d39d9, HMMER 3.3.2 and bedtools 2.30.0 exactly. A run that mixes the image (Step 1) with the host toolkit (Step 0) would mix versions,
   which U28 forbids ("never mix versions between the steps"). The image is also unverified (never built here, T81).
2. **The Linux toolkit** (`workflow/envs/starfish_toolkit.yaml` + `starfish_toolkit.post-deploy.sh`) was written by analogy with the macOS one that ran. Only its solve was checked
   (`CONDA_SUBDIR=linux-64 mamba create --dry-run`: 233 packages, MetaEuk 7.bba0d80, HMMER 3.4, bedtools 2.31.1, gxx_linux-64 16.2.0). Its post-deploy script (the recipe's
   `build.sh` with the env's g++) and the chain through it have not been run on a Linux host.
3. **`workflow/envs/starfish.yaml`** (the rule environment of `starfish_mining`) has a header comment that still says the toolkit pins `hmmer=3.3.2` / `bedtools=2.30.0`. It was left
   alone on purpose: a comment-only edit of a `workflow/envs/*.yaml` renames Snakemake's env for every host (`CLAUDE.md`, Setup & preflight; T128). Change it together with a real
   spec change, or never.

## Task

1. Build the toolkit in a linux/amd64 container (Docker, as T31 and T79 did) from `starfish_toolkit.yaml` and run its post-deploy script; run `funsuite starfish` on
   `tests/fixtures/starfish`'s genome (with and without gene models) and compare with the fixture exactly as T569 did on macOS (the `.filt*` files, the BED and the parsed captains;
   `docs/gene_prediction.md` §4.10). Record the result in the spec and in `starfish_toolkit.yaml`'s header. If the chain fails with the latest, the decision is U28's: both steps go back
   to MetaEuk 6.a5d39d9, never mixed.
2. Rebuild `starfish.def` on the same recipe (the toolkit env, not the package), or retire the image; the `%environment` (`FUNSUITE_STARFISH_ENV`), `setup_tools.check_image_health` and
   `tests/test_starfish.py::test_toolkit_env_file_holds_the_package_recipe...` follow. Build it on a Linux host with Apptainer (T81 ran Apptainer 1.5.4 in a privileged container).
3. Update the stale comment of `starfish.yaml` only if this card changes its spec for a real reason.

## Files

`workflow/containers/starfish.def` · `workflow/envs/starfish_toolkit.yaml` · `workflow/envs/starfish_toolkit.post-deploy.sh` · `src/funsuite_bgc_np/setup_tools.py` (image health text) ·
`docs/gene_prediction.md` §4.10 · `README.md`

## Acceptance

- The Linux toolkit env builds from its spec and post-deploy script, and the chain on Af293 gives the fixture's 15 captains.
- The Apptainer image carries the same MetaEuk, HMMER and bedtools as the host toolkit, or is gone.

Commit: `fix(starfish): the Linux toolkit and the Apptainer image on the latest MetaEuk, HMMER and bedtools (T583)`

## Outcome

- **Image.** `workflow/containers/starfish.def` no longer installs the `egluckthaler::starfish` package (it pins MetaEuk 6, HMMER 3.3.2, bedtools 2.30.0). `%files` copies the host's `starfish_toolkit.yaml` and `starfish_toolkit.post-deploy.sh` into the image and `%post` runs `conda env create` (prefix `/opt/conda/envs/starfish`) and the post-deploy script, exactly as `funsuite setup` builds `funsuite-starfish-toolkit`: one spec for host and image. The base is conda-forge's Miniforge3 24.11.3-2 pinned by digest (the old Miniconda "latest" installer was unpinned; conda stays in the image for `--use-conda`). `%environment` still exports `FUNSUITE_STARFISH_ENV`; `source activate` was dropped (not POSIX sh, and PATH plus the variable suffice). Build from the repository root (`%files` is read from the current directory).
- **Health check.** `starfish.STARFISH_TOOLKIT_VERSIONS` / `STARFISH_VERSION_PROBES` (starfish 1.1.0, MetaEuk 7.bba0d80, HMMER 3.4, bedtools 2.31.1); `check_image_health` runs each program in the image (first lines of its version output, `PATH` led by the env's `bin/`, as the chain runs) and refuses a different or unreadable version, naming the program, the version found and the pin; a missing program is still reported as missing. `tests/test_starfish.py` keeps the constant equal to both toolkit specs and the `.def` built from the host spec; `tests/test_tools.py` stand-ins print versions and four parametrised mismatches, an unreadable version and the pinned pass are covered.
- **Real run (2026-10-30).** Docker (OrbStack, linux/amd64) container `--privileged` with conda-forge `apptainer` 1.5.4 (needs `/etc/localtime` to be a real file). `apptainer build starfish.sif workflow/containers/starfish.def`: 4 min 8 s, 875 MB; the spec solved to MetaEuk 7.bba0d80, HMMER 3.4, bedtools 2.31.1 and the post-deploy script (CNEFinder with g++ 16.2.0) ran in it, so the Linux toolkit spec and script, never run before, work. `apptainer exec` of the probe prints starfish 1.1.0, MetaEuk 7.bba0d80, HMMER 3.4, bedtools v2.31.1, `FUNSUITE_STARFISH_ENV=/opt/conda/envs/starfish`, marker commit 37a05449. The real `check_image_health` (python 3.12 env in the container, code of this worktree) returns ready with a host-leaked `FUNSUITE_STARFISH_ENV` set (the image's value wins) and refuses the same image against the old package's pins. `funsuite starfish` inside the image (the container's python bind-mounted, the image's toolkit used) on Af293: with the GenBank (66 s) and from the FASTA alone (50 s), 8 threads, 15 candidate captains each; `.bed`, `.mat`, `.old2new.ids`, `.filt_intersect.gff` (and the FASTA-only `.filt.{fas,gff,ids}`) byte-identical to `tests/fixtures/starfish`, the other annotate files identical up to line order, the `--tblout` data rows identical, `StarfishParser.parse_candidate_captains` output (full model dump) identical, manifest versions as above. Unlike T569's macOS run, no family bit score differed.
- **Not done.** A gated Snakemake run against the image (`--use-conda --use-apptainer`, which creates the `funsuite` env inside it; the probe and `apptainer exec` were run directly) and a native Linux host. The host `check_tool_health("starfish")` still checks only that the four binaries exist, not their versions (the setup fingerprint rebuilds an older env; a follow-up could version-check the host too). `workflow/envs/starfish.yaml`'s stale header comment stays (this card does not change its spec).
- **Rebuild command:** `apptainer build containers/starfish.sif workflow/containers/starfish.def` from the repository root, on a Linux host with Apptainer (during installation).
