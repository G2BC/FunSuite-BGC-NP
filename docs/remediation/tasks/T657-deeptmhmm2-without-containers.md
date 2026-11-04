# T657 · DeepTMHMM2 without containers on Linux x86_64

**Status:** todo

**Feature:** BGC Annotate · `interproscan_ingest` (InterProScan members), `localization`; the native route of card T656

## Why

Card T656 installs InterProScan 6.0.3.0's member tools natively on Linux x86_64 (no Docker, Podman or Apptainer), but not DeepTMHMM2: the user's decision of 2026-11-02 for the EBC workstation was "DeepTMHMM2 off" for the batch, and DeepTMHMM2's runtime is the heaviest member (the `interpro/deeptmhmm2:0.1.0-ffccb76` image is 16.7 GB: python 3.12, torch 2.10.0 from the cu128 index, the checkpoints of `matthiasblum/DeepTMHMM2` branch `add-threads-option` at commit `ffccb760dbfd25af978cf3ee0b4955b9f590d9b6` installed with pip, then `mv DeepTMHMM2/checkpoints/* /opt/deeptmhmm2`; the module runs `dtm2 --model-dir /opt/deeptmhmm2 --device cpu --threads ${task.cpus} --simplify-io <fasta> outdir`, and `TORCH_HOME=/opt/torch` holds the ESM weights the image's test run downloaded).

A native install therefore has no DeepTMHMM2: its install record lists the applications without it, the run pre-flight refuses a run that asks for it naming `--no-deeptmhmm2` and this card, and a run without it records why it was not run (T655).

## Task

Give the native route a DeepTMHMM2 runtime, installed by `funsuite setup` only:

- a third helper environment (suggested `funsuite-interproscan-deeptmhmm2`, `FUNSUITE_INTERPROSCAN_DEEPTMHMM2_ENV`, spec `workflow/envs/interproscan_deeptmhmm2.yaml`) with python 3.12 and torch 2.10.0 (CPU build) and DeepTMHMM2 at the pinned commit, its checkpoints (`/opt/deeptmhmm2` of the image) and the ESM weights its test run fetched (`TORCH_HOME`), each pinned by size and sha256, so that the member's task runs offline;
- the Nextflow config `beforeScript` for `RUN_DEEPTMHMM2_CPU` and the `--model-dir` path: the module passes the container path `/opt/deeptmhmm2`, so a FunSuite launcher `dtm2` in the helper environment maps it to the installed directory, as T656's `groovy` launcher maps `/opt/interproscan6/lib`; upstream's files are not edited;
- the pre-flight, the install record's `applications` and `native.tools` with DeepTMHMM2, and the check that `dtm2` gives the same topologies as the image on a handful of proteins (compare `predictions.json` with the container route);
- DeepTMHMM2 took 5.4 to 6.3 s a protein under amd64 emulation (T482) and was the critical path of the six-Starship pilot (T655): measure it natively on the EBC host before making it a default of the native route.

## Verify

A native install with DeepTMHMM2 gives, for at most six proteins, the same `predictions.json` as the container route; `funsuite setup --check-only` is ready; `funsuite bgc-annotate` without `--no-deeptmhmm2` runs on a native install.

## Board review (2026-11-04)

Priority raised by the user's answer of 2026-11-04 (decision 77): DeepTMHMM2 without containers on Linux, beside Phobius (T306), so a Linux run has a transmembrane source. **Target: the next release.** The running EBC batch stays without a transmembrane source, which the user accepts for this run; its trees are not re-run.
