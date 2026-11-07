# T748 · Under Snakemake, BGC Mining's report lists only the tools its consolidating process verified

**Status:** done (t330-t217-t470-t748-backend-follow-ups, commit `T748` of this branch; each mining tool's run writes its pre-flight record beside its results and `consolidate_sample` reads the record of every tool directory it read; verified with unit tests over a real consolidation of a synthetic two-tool tree and a stand-in f-BGM run; not run under a real `snakemake --use-conda` (no workflow file changed))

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

## Outcome

- **Where the record lives (task 1):** not the tools' own manifests. They differ in format and writer, antiSMASH writes none, and two of them take part in idempotency checks and hashes (`standalone_cassis_run` records the CASSIS manifest's sha256). Each of the six tools writes one sidecar, `<tool dir>/funsuite_toolchain.record` (`toolchain.write_tool_record`: `method` and a `ToolchainTool`, the entry `toolchain.capture` made at the pre-flight of the process that runs the tool), from `run_antismash` (after the run: antiSMASH refuses a non-empty directory), `run_fbgm`, `run_funbgcex`, `run_starfish` (after their manifests), `run_icsbgc` (`_write_run_manifest`, the run's last file) and `run_cassis` (both exits that ran). It is written only by a process that verified the tool and ran it: a reused result and an unverified process leave an earlier record as it was. **The extension is not `.json` on purpose**: `parsers/antismash.py` and `chemical_structure.py` glob antiSMASH's directory for `*.json`.
- **Reading it (task 1):** `ConsolidationEngine.extract_predictions(tool_dirs=)` returns the directory each parser read its results from, and `consolidate_sample` adds `toolchain.read_tool_record(dir)` of each, through `toolchain.add_recorded_tools`, to the `toolchain` that `provenance.stamp_step` made from its own pre-flight: a tool its own process verified keeps its own entry; another step's tool, a record with nothing to record and a record that does not validate (`ToolchainTool`, extra forbidden) are left out; the list stays sorted by tool name. So `--only` (the Snakemake rule's declared directories) decides which records are read, exactly as it decides which results are. Nothing is probed at consolidation time.
- **Unchanged (task 2):** a CLI or web `funsuite bgc-mining` run verifies every tool in one process and its entries win; a tool directory written before T748 has no record ("not recorded", no key when nothing is recorded); the data contract is the existing `StepToolchain` (no field added: no models, `bgc.ts` or dictionary table change), only the dictionary paragraph of section 16.P and `CLAUDE.md` say where the records come from.
- **Tests (task 3):** `tests/test_toolchain.py` `TestAMiningToolRecordsItsOwnPreFlight` (the file and its name, nothing written for an unverified tool or one with nothing to record, an unwritable directory, six kinds of broken file, a consolidation of the starfish + f-BGM tree listing both tools' prefixes and fingerprints and matching the JSON on disk and the manifest's `run` block, no key for a tree without records, the consolidating process's own entry winning, `only`, the six tools' call sites, the icsBGC manifest); `tests/test_fbgm.py` (a real `run_fbgm` with the stand-in script writes the record only when the process verified f-BGM). A mutant that stops `extract_predictions` returning the directories fails three of them.

