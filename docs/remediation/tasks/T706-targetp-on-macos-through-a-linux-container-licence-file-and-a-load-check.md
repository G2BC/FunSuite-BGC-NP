# T706 · TargetP 2.0 on macOS through a linux/amd64 container, its licence file recorded, and a pre-flight that refuses a program that cannot load

**Status:** done (branch `t706-targetp-container-route-macos`, off `vr-pack-wave7`, one commit; unit tier, ruff and the live checks on this Mac with the user's real Linux build through Docker Desktop below; NOT verified: a native run on a Linux x86-64 host, rootless Podman, a Linux arm64 host, and a macOS where the scratch directory is not shared with the engine)

**Feature:** BGC Annotate (Step 2) · `localization` · the licensed tool TargetP 2.0 (T681, T668's rule)

## Why this card exists

T681 was built before any copy of TargetP was available. On 2026-11-05 the user downloaded both DTU builds (`targetp-2.0.Linux.tar.gz`,
556,899,939 bytes, sha256 `d99d8390a7a47641095c1ff24624295ae42534b53a9196f49051848244de3ae1`; `targetp-2.0.Darwin.tar.gz`, 565,314,719 bytes,
sha256 `56b55f501614d12f77acfbeb3d5c4d0e502be9a7e0c916d009f809bd07caee8c`; the licence `targetp-2.0_license.txt`, 10,739 bytes, sha256
`f889f6a2c0d38bd90b2ee5ff4fb297edab6d991fd434196e4dede841de127b8c`, the same for both builds). What they showed (spec §14.12, commit `d7ae4eb0`):

- **Linux build:** an x86-64 ELF with `lib/libtensorflow.so` and `lib/libtensorflow_framework.so`. In `ubuntu:22.04` (`--platform
  linux/amd64 --network none --init`, Docker Desktop on this Mac) DTU's own test reproduces the shipped summary byte for byte (but the
  timestamp line) in 4 s, `-version` prints `TargetP version 2.0 Linux x86_64` and exits 1, and 11 real and edge-case proteins are all
  answered. T681's reader parses both outputs.
- **Darwin build:** x86_64 only (Rosetta 2 on Apple silicon), unsigned. Extracted from the quarantined download, Gatekeeper kills it
  (exit 137). Copied by T668's `install_package` (no quarantine), it still cannot load: `dyld: segment '__DWARF' filesize exceeds vmsize`
  (exit 134), on this Mac's macOS 27.2 (build 26B123), also when the user allowed it to run and also under `arch -x86_64`. The cause, read with `otool -l`: the binary (dated 2019-09-24, `LC_BUILD_VERSION` minos 10.14) carries a `__DWARF` debug-info segment with `vmsize 0` and `filesize 2,450,701` bytes, a layout the loaders of 2019 accepted and the current one refuses. DTU's licence forbids modifying the program, so it is not patched, stripped or re-signed; a rebuilt Darwin binary can only come from DTU (the readme's technical contact).
- **The licence file is not recorded:** TargetP's archive holds none; DTU emails it apart. With `only_inner` (T681), `install_package`
  copies `targetp-2.0/` only and ignores a `targetp-2.0_license.txt` placed beside it, so the manifest says "no licence file".

The user's answer (decision 80): TargetP runs natively on a Linux host **and also on macOS through a container**.

## Task

1. **The container route on macOS.** When the host is macOS, `localization` runs the user's installed **Linux** build inside a
   `linux/amd64` container: the installed `targetp-2.0/` mounted read-only (never copied into an image: DTU's licence forbids giving the
   program to third parties, and a local image would be one more copy), the chunk's FASTA and output directory mounted, `--network none`,
   `--init`, the run's CPU limit, through `reporting.run_process` with a `TimeLimit`. The image is a public base image pinned by digest
   (`ubuntu:22.04` worked; check whether a smaller glibc image runs it, and pin whichever by digest), pulled by `funsuite setup` only, never
   at run time. Follow how InterProScan's containers are started and checked (`interproscan.py`: engine detection, `scheduling`, the
   recorded engine facts) and reuse its helpers rather than writing a second engine layer.
2. **Which build is installed where.** On macOS the user installs the Linux build (setup says so when it sees a Darwin build there, naming
   the reason); on Linux the Linux build runs natively. The run record says which route ran (`native` / `container`, the engine, the image
   digest, emulated or not).
3. **A pre-flight that refuses a program that cannot load**, on every path: run `targetp -version` (natively, or in the container on
   macOS) and accept only its version text (exit 0 or 1, as T681 records); a loader error, a signal (exit 134, 137, ...) or no text fails the
   pre-flight naming the cause and `funsuite setup --tools targetp`. Cheap: once per pre-flight, never per chunk.
4. **The licence file.** For an `only_inner` package, a file beside the inner directory whose name holds `licen` and the tool's name
   (`targetp-2.0_license*.txt`) is copied with the package and recorded in the manifest's `licence_files` (T668's rule for packages that
   ship one). The user puts DTU's emailed licence there; the docs say so.
5. **Tests:** a stand-in engine and stand-in programs (one that loads, one that fails with a loader message, one killed); no licensed file
   in any test or fixture. **Live checks:** on this Mac, the real Linux build through the container route on the trimmed Af293 fixture's
   proteins (3 CPUs), its rows equal to the Linux-container run's; a `--check-only` with the Darwin build installed fails naming the loader
   error; the exact EBC commands for the native route.
6. Docs: `docs/bgc_annotate.md` §14.12, `docs/linux_host.md`, `README.md`, `CLAUDE.md`, `docs/third_party_licenses.md` (the container
   route keeps DTU's terms: the program stays on the user's machine).

## Files

`src/funsuite_bgc_np/targetp.py`, `src/funsuite_bgc_np/licensed_tools.py`, `src/funsuite_bgc_np/bgc_annotate/localization.py`,
`src/funsuite_bgc_np/setup_tools.py`, `src/funsuite_bgc_np/interproscan.py` (read; reuse its engine helpers), `tests/test_targetp.py`,
`docs/bgc_annotate.md`, `docs/linux_host.md`.

## Decided

Decision 80 (the user, 2026-11-05): TargetP runs on Linux hosts natively, and "also a container route on macOS".

Taken by the card, inside that decision:

- **The Darwin build is refused everywhere**, at setup (`resolve_source`) and by the pre-flight, from the first four bytes of `bin/targetp` (Mach-O), with the measured reason and the archive to get. The card said "setup says so when it sees a Darwin
  build"; refusing is the honest form of it (a Darwin copy can never run on either route: the container is Linux). If DTU ever ships a rebuilt Darwin binary that loads, a native macOS route is a small card (`host_route` and `wrong_builds`).
- **The route is not in the cache key.** The build is the same file (its manifest sha256 is in the key); the container only supplies a Linux userland; DTU's example reproduces byte for byte in it. The route and the image digest are recorded
  in the run (the summary's `route`, each chunk's `targetp_run.json`, the tool run's `command`) and the summary counts the chunks by route, cache included, so a mixed tree says so. Putting it in the key would rerun TargetP on every tree when a user
  moves between a Mac and a Linux host for no measured difference. Not measured: native Linux against the container on the same proteins (the EBC commands do it).
- **The image stays `ubuntu:22.04`** (pinned by the digest of its multi-platform index, `sha256:076e7bf8…b5e11`). `debian:12-slim` (28 MB) and `gcr.io/distroless/cc-debian12` (9 MB, no shell) were checked on 2026-11-05 and ran DTU's example identically
  under the same flags; ubuntu stays because Docker Hub is the one registry the InterProScan images already need, it is the image the first measurement used and InterProScan's engine helpers (podman's `docker.io/` prefix) work on it unchanged.
- **Hardening beyond the card:** `--read-only --tmpfs /tmp --cap-drop ALL --security-opt no-new-privileges` (and Docker's `--user <uid>:<gid>` so the files it writes are the caller's); the 11 edge-case proteins gave the same summary as the plain recipe.

## Outcome

**Code.**

- `licensed_tools.py`: `LicensedPackage.wrong_builds` + `executable_format()` (TargetP's `mach-o` refused, `TARGETP_DARWIN_BUILD_WHY`); `beside_licence_files()`: an `only_inner` package copies and records (`licence_files`, sha256, `licence_statement`) a file
  beside the inner directory whose name holds `licen` and the tool's id; setup's "no licence file" message tells the user where to put DTU's emailed file.
- `targetp.py`: `TargetPRoute` (native / container, engine, image digest, platform, engine architecture, `emulated`, engine CPUs), `host_route()` (InterProScan's `native_platform_problem`), `resolve_route()` (Docker then Podman, the first that answers AND
  holds the pinned image), `container_command()`, `run_targetp(route=)` (a timed-out container is removed by name), `probe_version` / `version_problem` / `load_check()` (exit 0 or 1 and `TargetP version 2.0`, else the cause: loader error, signal,
  engine status, no text, cannot start, over its limit), `check_targetp_health()` now loads the program once, `bootstrap_targetp()` / `setup_engine()` / `pull_image()` (setup only, by digest, verified).
- `interproscan.py`: `engine_cpus()` beside `engine_memory_bytes`, public alias `engine_image_reference`. `bgc_annotate/localization.py`: the route reaches the run, each chunk keeps `targetp_run.json`, the summary has `route` and `chunks_by_route`, the tool
  run's `command` is the real one with placeholders. `setup_tools.py`: the `targetp` step calls `bootstrap_targetp`. `cli.py` help.
- Tests: `tests/test_targetp_container.py` (49: the licence file, the Darwin build, the load check in 8 failure shapes, the route and its facts, the container command, a run/timeout/engine failure, setup's pull and its refusals, the annotator's rows, cache key
  and route record on both routes); `tests/conftest.py` starts the stand-in program by its path whatever the host and stands `engine_cpus` in; `tests/test_targetp.py` prints the real `-version` text.
- Docs: `docs/bgc_annotate.md` §14.12 (item 12: the Darwin finding, the route, the load check, the record, the measurements), `docs/linux_host.md` §4.7 (the EBC commands), `README.md`, `CLAUDE.md`, `docs/third_party_licenses.md` §3.8, `NOTICE`.

**Verified live on this Mac (Docker Desktop 29.7.2, arm64 VM so the amd64 image is emulated; the user's real Linux build, `targetp-2.0.Linux.tar.gz`; at most 3 CPUs; every container stopped, `docker ps` empty).**

- Setup's own code installed the build into a scratch root (`$SCRATCH/t706/live-root`) with DTU's emailed licence beside it: 14 files, the licence recorded (`targetp-2.0_license.txt`, sha256 `f889f6a2…27b8c`, 10,739 bytes).
- The pinned image: removed locally, then `docker pull --platform linux/amd64 ubuntu@sha256:076e7bf8…` by `pull_image` took 3.0 s and was verified; a second call pulls nothing.
- `funsuite setup --check-only --tools targetp` with the Linux build: `targetp 2.0: ready`, 1.5 s in all (the `-version` in the container prints `TargetP version 2.0 Linux x86_64`, exit 1). With the Darwin build T668's code installed: `NOT ready`, naming the Mach-O build, the
  measured loader error and the archive to get. (Run natively, that binary prints `dyld[pid]: segment '__DWARF' filesize exceeds vmsize` and exits 134, re-measured today.)
- `localization` on the 7 proteins of the trimmed Af293 fixture (`tests/fixtures/annotation/localization/`), real TargetP through the container route, 3 CPUs: 6.6 s (TargetP's process 5.6 s), 1 `SP` row (`AFUA_6G14060`, residues 1-19, 0.99557), 1 `mTP`, 5 `noTP`;
  the chunk's summary equals a direct container run of the same proteins line for line (order aside) and their parsed calls are equal; `chunks_by_route` `{"container": 1}`, `route.emulated` true.
- The 11 edge-case proteins of the first measurement (8 to 6,000 residues, a terminal `*`) through `run_targetp` under the hardening flags: the same summary as the plain recipe's.
- A 2 s limit on the real route raised `ToolTimeoutError` after 2.1 s and left no container.

**Gates.** `ruff check src workflow tests`: 0. Unit tier (`-m "not integration"`, 12 min 55 s, other agents running): 11,982 passed, 2 failed (`tests/test_starbase_batch.py`, the two Ctrl-C tests, signal timing under the machine's load); both pass alone (the file: 43 passed in 10 s), and the card touches nothing they run. `tests/test_targetp_container.py` + `tests/test_targetp.py`: 171 passed after the last edit. No workflow, web or contract file changed (no snakefmt, Snakemake dry run, web test or `docs/data_dictionary.md` change).

**Not verified.** A native run on Linux x86-64 (the EBC commands in `docs/linux_host.md` §4.7 give the byte-for-byte check against DTU's shipped summary); rootless Podman and Linux arm64 (the commands are the same shape, `--user` is left out for Podman; no such host here);
a macOS whose temporary directory is not shared with the engine (Docker Desktop and Podman machine share `/var/folders` by default; the run would end `wrote no summary` with the engine's message); native-vs-container floating-point equality on a large input.

**Commands.** On this Mac, from the extracted Linux archive and DTU's licence: `mkdir -p ~/licensed-targetp && tar -xzf ~/Downloads/targetp-2.0.Linux.tar.gz -C ~/licensed-targetp && cp ~/Downloads/targetp-2.0_license.txt ~/licensed-targetp/ &&
funsuite setup --tools targetp --licensed targetp --licensed-package targetp=$HOME/licensed-targetp --skip-snakemake-envs` then `funsuite setup --check-only --tools targetp`. On the EBC host: `docs/linux_host.md` §4.7.
