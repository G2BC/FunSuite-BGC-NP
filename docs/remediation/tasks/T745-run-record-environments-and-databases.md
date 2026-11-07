# T745 · The run record names the environment each tool ran in and the databases it read

**Status:** todo (the remainder of T448, split when T448 was built; no decision needed)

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
