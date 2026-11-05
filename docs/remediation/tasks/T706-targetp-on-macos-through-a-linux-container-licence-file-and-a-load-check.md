# T706 · TargetP 2.0 on macOS through a linux/amd64 container, its licence file recorded, and a pre-flight that refuses a program that cannot load

**Status:** todo (decision 80, 2026-11-05; follows T681 and its real-package commit on branch `t681b-targetp-real-package-facts`)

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

## Outcome

(empty until the card is run)
