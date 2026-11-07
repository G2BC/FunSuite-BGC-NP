# T745 · The run record names the environment each tool ran in and the databases it read

**Status:** done (t745-t457-t733-backend-small-batch, this commit; every step stamps in its report, at its pre-flight, the environments (prefix, spec fingerprint) and databases (root, manifest sha256, release) of the tools it verified, the merge lists them and the manifest's `run` block names each once; unit tier + dataIngestion node test green, 7 source mutants killed, the CLI path run for real on a one-BGC Chemical Classification tree; NOT verified live: a Snakemake and a web run, and under Snakemake BGC Mining's report lists only the consolidating process's tools: card T748)

**Feature:** Reproducibility (`run_record.py`, `results_manifest.json` `run` block)

T448 gave the manifest a `run` block copied from what the reports record (parameters, BGC Mining tool labels, BGC Annotate's tool versions, step levels). Two things the T448 card asked for are not in it because **no step records them**, and the card forbids probing at export:

- **The environment each tool ran in:** the prefix `FUNSUITE_<TOOL>_ENV` named and its spec fingerprint (`<prefix>/share/funsuite/env-spec.sha256`, `setup_envs.fingerprint_file`).
- **The databases each tool read:** BGC Annotate's `AnnotationToolRun.databases` are in `bgc_annotate.json` and not in the dataset the export reads; the other steps record theirs in their own places (KnownClusterBlast's `data_version`, `refhits` manifests, `tcdb` snapshot ...).

## Task

1. Decide where a step records them at its pre-flight (the moment it verifies the tool, `ensure_tool_ready` / `check_tool_health`): its own report's `metadata` (the pattern of `funsuite_commit`, T651) is the candidate, one `tools` list `{tool, env_variable, env_prefix, env_spec_sha256, version, databases}` per step, every field `null` where not known, never read again at export.
2. Add `run.environments` / `run.databases` to the block, read from those records, with `models.py` -> `bgc.ts` -> `docs/data_dictionary.md` §16.R -> `dataIngestion.test.mjs` if the record is typed.
3. Unit tests with the pre-flight patched (no host environment is read); a tree written before loads unchanged (`null` = not recorded).

## Acceptance

`results_manifest.json` of a CLI, a Snakemake and a web run lists the environment prefix and fingerprint of every helper environment a step used and the databases it read, and a manifest or report written before the card loads unchanged.

## Outcome

**Decision (item 1): where it is recorded.** At the pre-flight, in the process that runs the step, and in the step's own report. `setup_tools.ensure_tool_ready` and `ensure_tools_ready_with` (the two places every CLI command, the web runner's `_preflight` and the Snakemake `onstart` gate verify a tool) call `toolchain.note_verified(tool, health)` when the tool is ready; that reads, once, the three things the pre-flight machinery already points at: the `FUNSUITE_<TOOL>_ENV` prefix of each environment the tool's `SetupStep` names (`env` and `helpers`) and the `env-spec.sha256` `funsuite setup` recorded in it, each asset root's manifest (`toolchain.DATABASE_SOURCES`: root function, manifest constant and the release / version keys to copy; its sha256) and the `versions` the health check probed. It runs no tool and probes nothing else; a read that fails is a `problems` entry, never a failed pre-flight. The step then calls `provenance.stamp_step(metadata, <step id>)` (BGC Mining, Chemical Structure, Chemical Classification, Bioactivity & Properties, opt-in Step 0) or `**provenance.step_record(BGC_ANNOTATE)`, the call that stamps its commit (T651), and `metadata.toolchain` (`StepToolchain`) is written beside it. Nothing is read at export.

**Scoping.** A web job verifies all five steps up front in one process, so the registry (process-wide, behind a lock) is filtered by `toolchain.step_tools(step)`: the tools `required_tools_for_step` lists under every option (annotators' `required_tools` and `optional_licensed_tools` for BGC Annotate). A tool shared by two steps (`bgc_mac_map`, `taxdump`) appears in both. `toolchain.reset()` runs at the start of a web job (the server runs one job at a time) and in the conftest before every test. A tool with no named environment and no manifest (the REST services, the composites) is not listed; a step that verified nothing it lists has no `toolchain` key.

**Where it is read.** The server's merge copies each step's record into `metadata.step_toolchain` (validated; a record that breaks the contract is a warning), and `run_record.run_block` lists `environments` and `databases` once each with the `tools` and `steps` that used them (`toolchain.run_block_parts`; BGC Mining's own report is read through `metadata.toolchain`, as `step_provenance`). Typed in `models.py` (`StepToolchain`, `ToolchainTool`, `ToolchainEnvironment`, `ToolchainDatabase`) -> `bgc.ts` -> `data_dictionary.md` §16.P.2-§16.P.5, §16.R -> `dataIngestion.test.mjs`. An older report, dataset or manifest has none and loads unchanged (`null`).

**Known gaps.** (1) Under Snakemake each mining tool is verified in its own rule's process, so BGC Mining's report lists what the consolidating process verified (MIBiG search, BiG-SCAPE, CoreFinder): card T748. (2) A tool that reads a model set with no manifest (NP-Classifier, MASPR, PARAS, BGC-MAC/MAP) records its environment and no database. (3) A step run as its own process (the Chemical Structure and BGC Annotate subprocesses of a web job) records what that process verified, which is what it ran. (4) The prefix is the one the variable named when the pre-flight ran; a variable that was not set records `prefix: null` (the tool then ran in the running environment).

**Verified.** `tests/test_toolchain.py` (55 tests: the table resolves entry by entry, capture over a synthetic host, the pre-flight notes, the step scoping, the stamp, the merge and the run block) and the changed pins of `test_run_record.py` and `dataIngestion.test.mjs`; 7 mutants of the module and its callers each fail a test. Live: `funsuite chemical-classification S --skip-classyfire` on a one-BGC tree with the real NP-Classifier environment wrote `metadata.toolchain` with the environment prefix and the fingerprint `funsuite setup` had recorded.
