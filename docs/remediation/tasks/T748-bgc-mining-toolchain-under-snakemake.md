# T748 · Under Snakemake, BGC Mining's report lists only the tools its consolidating process verified

**Status:** todo (split from T745; no decision needed)

**Feature:** Reproducibility (`toolchain.py`, `run_record.py`)

T745 records the environments and databases of a step's tools at the pre-flight of the process that writes the step's report. BGC Mining's report is written by `funsuite consolidate`
(the Snakemake rule `bgc_consolidation`), whose pre-flight verifies the MIBiG search, BiG-SCAPE and CoreFinder; antiSMASH, f-BGM, FunBGCeX, CASSIS, icsBGC and starfish are verified in the
processes of their own rules, which write no step report. A Snakemake tree's `run.environments` / `run.databases` therefore lack the mining tools' environments (a CLI or web `funsuite bgc-mining`
run, which verifies all of them in one process, has them).

## Task

1. Choose where a mining tool's rule records its pre-flight (candidate: the tool's own run manifest under the sample, which every mining wrapper already writes, `toolchain.capture` called at the
   wrapper's pre-flight), and have `consolidate_sample` read those records for `asked_tools` into `metadata.toolchain` instead of probing at consolidation time.
2. A tree written by a CLI run is unchanged; an older tool manifest has no record ("not recorded").
3. Unit tests with the pre-flight patched; data contract trio only if a field is added.

## Acceptance

A Snakemake `bgc_consolidation` report lists the environment prefix and fingerprint of every mining tool the run asked for, captured by that tool's rule at its pre-flight.
