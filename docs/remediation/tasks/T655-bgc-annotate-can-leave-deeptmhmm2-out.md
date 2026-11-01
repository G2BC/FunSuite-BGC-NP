# T655 · BGC Annotate can leave DeepTMHMM2 out of its InterProScan run

**Status:** done (branch `t655-bgc-annotate-without-deeptmhmm2`; unit tier 11,066 passed, web tests 2,666 passed and the build; live check of `funsuite bgc-annotate --no-deeptmhmm2` on a copy of the 26-protein pilot tree SSB000003.1; the launcher box was not rendered in a browser)

**Feature:** BGC Annotate · `interproscan_ingest` (InterProScan members), `localization`

## Decided

The user, 2026-11-01, after the six-Starship pilot: "I will disable DeepTMHMM2 from this batch run".

## Why (measured, 2026-11-01, six-Starship pilot, Apple silicon, 10 CPUs, 32 GB, Docker)

InterProScan is 60-85 % of every Starship run, and its critical path is DeepTMHMM2 (`RUN_DEEPTMHMM2_CPU`): 1,546 s for 79 proteins (about 20 s a protein) at about 98 % of ONE CPU, while every other member finished within about 9 minutes. Its image is amd64-only and runs under Rosetta; `dtm2 --threads 8` measured SLOWER than `--threads 1` (168 s against 130 s on the same 6 proteins).

## Task

A switch, default ON (today's behaviour byte for byte): `funsuite bgc-annotate --no-deeptmhmm2`, Snakemake `bgc_annotate.deeptmhmm2.enabled: false`, a web job's JSON boolean `deeptmhmm2` (ON when absent; the launcher's box, ticked by default). `interproscan_ingest` then runs every installed member but DeepTMHMM2; the application list is in the cache key, so the cache changes by itself. The run record and the annotator summary say DeepTMHMM2 was left out at the user's request; the DeepTMHMM2 engine-memory floor and `results.deeptmhmm2` are not demanded of such a run; `localization`'s `DeepTMHMM2` tool run is `not_requested` with the reason, never `failed`. What is lost without DeepTMHMM2 is already decided and coded (T481, T482, T485, T501, T522, T540): no `tm_topology` rows from it, `tm_count` null = "Not assessed" with no other TM source, P7 caps and `tm_unchecked`, `secretion_class` `topology_not_assessed`.

## Outcome

- **The switch** (on by default; a run that does not use it is what it was): `funsuite bgc-annotate --no-deeptmhmm2`; Snakemake `bgc_annotate.deeptmhmm2.enabled: false` (`CONFIG_SECTION_KEYS`, `_deeptmhmm2_switched_off`, the rule's `--no-deeptmhmm2`, the `onstart` gate; refused at parse time when `interproscan_ingest` is not listed); a web job's JSON boolean **`deeptmhmm2`** (`data.get("deeptmhmm2", True)` in `server/app.py`, a non-boolean is a 400 as for `eggnog_sensitive`; the launcher's box under the BGC Annotate options, ticked by default, sends `false` only when unticked). It reaches `interproscan_ingest` as `AnnotatorContext.options["deeptmhmm2"]`, an error without the annotator.
- **`interproscan_ingest`** asks for `expected_applications(licensed, deeptmhmm2=False)`: every installed member but DeepTMHMM2 (SignalP-Euk kept). The member list and image digests are in the cache key, so the two runs never read each other's chunks (verified live: `0 chunk(s) reused from the cache`, a chunk of its own). The run record says why: `members.not_run`, `parameters.left_out` (written only by such a run), `results.deeptmhmm2` `not_run`, the summary's `members.DeepTMHMM2`, `scheduling.engine_memory_required_mb` null; a web job's `metadata.parameters.bgc_annotate.interproscan` lists the applications without it and gains `deeptmhmm2: {requested: false, reason}` (only then).
- **Its demands go with it:** `check_tool_health("interproscan", deeptmhmm2=False)`, `ensure_tool_ready(..., deeptmhmm2=False)`, `preflight_check_tools(..., deeptmhmm2=False)` and the web job's `_preflight` verify the other members alone (no DeepTMHMM2 data, image or 7,680 MiB engine floor); the launcher's availability answer carries `bgc_annotate_without_deeptmhmm2`, which the box follows when unticked. `localization`'s `DeepTMHMM2` tool run is `not_requested` with the reason, the step is not degraded (`complete`).
- **Live check** (2026-11-01, 4 CPUs, a copy of the pilot's SSB000003.1, 26 proteins, `--annotators interproscan_ingest,localization`, beside the pilot's own single-core DeepTMHMM2 run, so the times are an upper bound): InterProScan 783 s (about 1,200 s with DeepTMHMM2 for this sample after T591), whole command 858 s; 19 members, no DeepTMHMM2; report validates, step `complete`; `tm_count` null for every gene (Not assessed, Phobius not installed), no DeepTMHMM2 row.
- **Not done / unverified:** the launcher box was checked by the static scans (`frontendGuidelines.test.mjs`, 31 new pins and mutants) and the build, not rendered in a browser. Docs: `docs/bgc_annotate.md` §12.12 and §14.11, `config/README.md`, `config/config.yaml`, `README.md`, `docs/data_dictionary.md`, `docs/bgc_mining.md`, `CLAUDE.md`.
