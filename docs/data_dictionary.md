# FungiBGC Consolidated Data Dictionary

This document provides a formal specification of the consolidated data schema output by BGC Mining (`fungi_bgc_consolidated.json`), detailing all entities, fields, data types, constraints, and consensus scoring metrics.

The schema is hand-synchronised across three places, which must change together: `src/funsuite_bgc_np/consolidation/models.py` (Pydantic v2, source of truth) → `web/src/types/bgc.ts` → this document (and the ingestion test `web/src/tests/dataIngestion.test.mjs`).

---

## 0. Provenance: the `method` field

Several records carry an optional `method` label (`string | null`) that states where the record's values come from. It exists so that a consumer can tell genuine upstream tool output apart from FunSuite-internal heuristics and from values that were never computed. The vocabulary is enforced by the Pydantic models (`MethodLabel` in `consolidation/models.py`) and mirrored by the `MethodLabel` type in `web/src/types/bgc.ts`:

| Value | Meaning |
| :--- | :--- |
| `upstream:<tool>@<version>` | The record was produced by the named upstream tool at the named version (e.g., `upstream:antiSMASH@8.0.1`, `upstream:RAIChU@1.0.4`). |
| `funsuite-heuristic:<name>` | The record was produced by a FunSuite-internal heuristic, not by the upstream tool it may resemble (e.g., `funsuite-heuristic:consensus-sweep`). |
| `not_computed` | The producer ran but did not compute this record's values; numeric fields are expected to be `null`. |
| `null` / absent | The producer did not declare provenance. Outputs written before this field existed load unchanged. |

Regular expression (identical in the Python model, the TypeScript type and the ingestion test): `^(?:upstream:[^\s@]+@\S+|funsuite-heuristic:\S+|not_computed)$`.

Records carrying `method`: `ConsolidatedBGC`, `ToolEvidence`, `MibigHit`, `FunbgcsSimilarBgc`, `CassisBoundaryEvidence` (required, `upstream:antismash-cassis@<version>` or `upstream:cassis@<commit>`), `ADomainFeature`, `TierAStructurePrediction`, `ChemicalClassification`, `ChamoisPrediction`, `BioactivityProperties`, and BGC Annotate's `AnnotationEvidence` (required; never `not_computed`), `GeneAnnotation` and `BgcAnnotationSummary` (required, `funsuite-heuristic:annotation-reconcile`; §8). The tabular deliverables (`*.tsv`) do not carry `method`; consult the JSON record.

---

## 0b. Path fields: pointers and provenance

Several string fields of the reports hold a file-system path, written as the tool saw it (absolute). They are of two kinds, and **neither is relativised: the schema is unchanged** (T138). This matters when a results tree is copied or moved (README, *Moving or copying a results tree*).

**Pointers to a file inside `results/<sample>/`.** After a move they name a place that no longer exists; nothing the web app displays depends on them (`merge_step_reports` runs in memory on every `GET /api/results`, writing nothing, and takes a RAIChU diagram's text from the recorded path only when it is a `.svg` that resolves, links followed, to a `.svg` file inside the sample's results tree (the parent of the report's directory), otherwise from the tree's own `chemical_structure/raichu/` by BGC id, under the same rule (T248); the web app reads no other path field):

| Report | Fields |
| :--- | :--- |
| `chemical_structure/chemical_structure.json` | `predictions[].raichu_product_svg`, `raichu_pathway_svg`, `specificity_tsv_path`; `metadata.source_file`, `metadata.antismash_dir`, `metadata.specificity_tsv`, `metadata.raichu_svg_dir` |
| `consolidated/fungi_bgc_consolidated.json` | `bgcs[].structure_prediction.raichu_product_svg`, `raichu_pathway_svg` (the same fields as Chemical Structure's); `metadata.bigscape.output_dir` |
| `chemical_classification/chemical_classification.json` | `classification_tsv_path`, `metadata.source_file` |
| `bioactivity_properties/bioactivity_properties.json` | `bioactivity_tsv_path`, `metadata.source_file`, `metadata.admet_ai.input_csv`, `metadata.admet_ai.output_csv` |
| `<sample>_mibig_blast.json` | `reused_from` |
| `corefinder/<sample>_corefinder_summary.json` | `regions.*.source_genbank` |

**What the server reads through a pointer (T248).** `GET /api/results` and a web job's final merge are served by an unauthenticated server that may open a tree it did not write (copied, downloaded, edited), so a recorded RAIChU path is not trusted: one outside the tree (an absolute path elsewhere, `..`, a link that leaves the tree) or that is not a drawing (any other extension, or a link to one) is not read, and when it names a file the merge says so in its warnings (the server log for `GET /api/results`, a job warning for a web job) and falls back to the tree's own `chemical_structure/raichu/<bgc>_raichu_*.svg`. A copy or a move of the tree therefore shows its own diagrams, never the original's (until T248 a copy read while the original still existed showed the original's file, and an edited report made the server send any UTF-8 file it could read). A pointer that names no file is skipped without a warning (a moved tree's pointers all do). A diagram a dataset carries inline (`raichu_product_svg_content`, `raichu_svg`, `raichu_pathway_svg_content`: a web job writes them into its own `fungi_bgc_consolidated.json`) is kept as it is: it is the report's own data, no file is read for it, and the page shows every drawing as an image, which runs nothing (T246). A `funsuite chemical-structure --svg-dir` outside the sample's tree therefore draws diagrams the web app does not show.

**A link inside the tree, written relative (T245).** `hint_smiles[].svg` of a Chemical Structure record (§7.T) names PIKAChU's drawing of antiSMASH's core structure as a POSIX path relative to the sample's results tree (the parent of the report's directory: `chemical_structure/hints/<bgc>_hint_<n>.svg`), so it survives a move; the server reads it only when it stays inside that tree.

**Provenance: where the tool that produced the record ran.** Absolute by design and left as they were: the `command` lists of the f-BGM, FunBGCeX, CASSIS and SMIPS manifests, the `*_script` and `interproscan_install` entries of `tool_version`, starfish's `toolkit.bin` and `tool_version.executables.*`, `search.database_dir`, CoreFinder's `run.model_dir` and the Stachelhaus-NN table path. Two of them are also compared by a reuse check: CoreFinder's `run.model_dir` (a summary whose record differs is not reused and CoreFinder runs again) and, inside BiG-SCAPE's cache key, the `Pfam-A.hmm` path (a different path is a cache miss and BiG-SCAPE runs again). Both fail safe.

---

## 0c. The results tree: names by function (T252)

Every directory and report of `results/<sample>/` is named by the step that writes it (decision 30, `docs/pipeline_five_steps.md` §3.6; the one place in code is `src/funsuite_bgc_np/step_reports.py`), and so is every report field that named a step by its number:

| Directory | Report | Written by |
| :--- | :--- | :--- |
| `consolidated/` | `fungi_bgc_consolidated.json` (+ `.tsv`, `.gff3`, `.gbk`) | BGC Mining (`funsuite bgc-mining` / `consolidate`) |
| `bgc_annotate/` | `bgc_annotate.json` (+ `evidence/<annotator>.tsv`, `evidence/<annotator>.bgc.tsv`, `raw/<annotator>/`, `cache/<annotator>/`; §8, T263) | BGC Annotate (`funsuite bgc-annotate`, Snakemake rule `bgc_annotate`, T265; no annotator built yet) |
| `chemical_structure/` | `chemical_structure.json` (+ `stachelhaus_nn_predictions.tsv`, `structure_routes.tsv`, `raichu/`, `hints/`, `fungi_bgc_consolidated_with_structures.json`) | Chemical Structure (`funsuite chemical-structure`) |
| `chemical_classification/` | `chemical_classification.json` (+ `chemical_classification.tsv`, `chamois/`) | Chemical Classification (`funsuite chemical-classification`) |
| `bioactivity_properties/` | `bioactivity_properties.json` (+ `bioactivity_predictions.tsv`, `admet_ai/`) | Bioactivity & Properties (`funsuite bioactivity-properties`) |

The fields renamed with it: `metadata.chemical_structure_warnings` and `metadata.chemical_structure_warnings_by_stage` (§7.D, §7.F), `ADomainFeature.metadata.paras_domain.chemical_structure_start` / `chemical_structure_end` (§7.A), the `substrate_source` values `chemical-structure-domain-call` and `chemical-structure-first-drawable-call` (§7, `raichu_details.modules[].substrate_source`), and the keys of `metadata.parameters` (§1.C). The run logs of a command go to `logs/run-*/<step id>/` (`bgc_mining/`, `chemical_structure/` ...).

**A tree written before the five-step renumbering is not read** (decisions 30 and 39). A reader that finds a step report under its old name (`structures/step2_predictions.json`, `classification/step3_classification.json`, `bioactivity/step4_bioactivity.json`) and not under its new one stops with one message: `<sample dir>: this results tree predates the five-step layout (<old file> found, <new file> missing); re-run the pipeline on this sample.` That is `funsuite chemical-classification` and `funsuite bioactivity-properties` (a usage error, exit status 2), `GET /api/results` (409), the results ZIP (409) and the sample list of `funsuite view` (listed as unreadable with the sentence alone, `This results tree predates the five-step layout; re-run the pipeline on this sample.`, since the row names the sample and a 390 px row cannot hold the paths). The old file is never opened, and no old name or field is read in place of a new one. Snakemake asks for the new names only, so on such a tree it re-runs the steps whose new outputs are missing and leaves the old files where they are.

## 0d. The genome-wide InterProScan run of BGC Mining (T256)

`funsuite interproscan` (the `interproscan` tool of BGC Mining, its Snakemake rule `interproscan`, and the first tool of a web
job; decisions 32 and 35) runs InterProScan 6.0.3.0 once per sample over the whole proteome and writes
`results/<sample>/interproscan/`. Its files are InterProScan's own and FunSuite's record of the run; no consolidated
report field holds them (SMIPS reads the TSV; BGC Annotate's `interproscan_ingest` reads the record and the JSON, T268,
§8 and `docs/bgc_annotate.md` §12):

| File | Content |
| :--- | :--- |
| `proteins.fasta` | The proteome sent: one protein per gene identifier (the CDS's `locus_tag`, else `gene`, `ID`, `Name` or `protein_id`), its `/translation` or the translation derived from the sequence (`genome_io.derive_cds_translation`), the longest isoform, a terminal `*` stripped; the identifiers are the TSV's column 1. |
| `interproscan.tsv` | InterProScan 6's TSV (15 columns, no header): protein, MD5, length, analysis (the member as InterProScan names it: `Pfam`, `PROSITE patterns`, `SignalP`, `DeepTMHMM2` ...), signature accession and description, start, stop (1-based inclusive), score, status/source, date, InterPro accession and description, GO terms (`--goterms`) and pathways (`--pathways`). |
| `interproscan.json` | InterProScan 6's JSON of the same matches (locations, representative flags, sites, signature library releases). |
| `interproscan_trace.txt` | Nextflow's trace of every task, raw (`realtime` in ms, `peak_rss` in bytes). |
| `funsuite_run.config` | The Nextflow config FunSuite added: the trace, `--network none` for Docker/Podman containers, the executor's memory. |
| `<sample>_interproscan_run.json` | The record below. |

The record (`interproscan.load_interproscan_run`): `tool` (`interproscan`), `method` (`upstream:interproscan@6.0.3.0`),
`citation`; `tool_version` (`interproscan` release, `interproscan_commit`, `interproscan_install` (provenance, §0b),
`interpro` data release, `member_data` (each member's data release), `licensed` (the licensed members' settings),
`container_engine`, `images` (image → pinned digest), `nextflow`); `sample`, `input`; `proteome` (`file`, `proteins`,
`residues`, `contigs`, `identifiers`, `sha256` of `>id\nsequence\n` per protein, unwrapped: SMIPS compares it with its own
proteome and refuses a run made on another, `notes`); `parameters` (`applications`, `skip_deep_learning`, `goterms`,
`pathways`, `formats`, `precalc_lookup`, `cpus`, `max_workers`; a run is reused when they match, the CPU counts aside, on the
same proteome); `members` (`run`: the members asked for, every one of which ran when the run exit status is 0;
`deep_learning`: those among them; `not_run`: every other application of the release with why: a licensed copy not installed,
a deep-learning member left out, not asked for, or not run by FunSuite); `scheduling` (`engine_memory_bytes`,
`executor_memory_mb`, `container_network`, `config`); `runs` (the command, exit status, start, end, seconds, logs, trace);
`results` (`tsv`, `json`, `tsv_sha256`, `tsv_bytes`, `json_bytes`, `rows`, `proteins_with_matches`, `rows_by_analysis`,
`rows_with_go_terms`, `rows_with_pathways`, and `tasks_by_label`: per member label of the pipeline, its tasks, completed
tasks, summed task seconds and largest peak RSS).

---

## 1. Top-Level Entity: `ConsolidatedSampleReport`

The root object representing all consolidated biosynthetic gene cluster predictions and mobilome contexts for a fungal genome assembly.

| Field | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `sample_id` | `string` | Yes | Unique identifier of the fungal sample / genome assembly (e.g., `GCF_000002655.1`). |
| `assembly_id` | `string \| null` | No | Accession or FASTA header of the source genome assembly. |
| `organism` | `string \| null` | No | Full scientific organism name (e.g., `Penicillium ucsense`, `Aspergillus fumigatus`). Resolved in this order: the sample sheet's `organism` column or `--organism` flag; the GenBank `ORGANISM` header or `source` feature `/organism`; otherwise `null`. FASTA headers, GFF3 pragmas and assembly reports are never parsed. |
| `strain` | `string \| null` | No | Strain or isolate code (e.g., `S1M29`, `Af293`). Sample sheet `strain` / `--strain`, then the GenBank `source` feature `/strain`, otherwise `null`. |
| `taxonomy` | `list[string]` | No | Phylogenetic lineage (e.g., `["Eukaryota", "Fungi", "Dikarya", "Ascomycota", "Pezizomycotina", "Eurotiomycetes", "Eurotiales", "Aspergillaceae", "Penicillium"]`). Sample sheet `taxonomy` (`;`-separated) / `--taxonomy`, then the GenBank `ORGANISM` lineage, otherwise `[]`. |
| `tax_id` | `string \| null` | No | NCBI Taxonomy cross-reference, normalised to `taxon:NNN` (e.g., `taxon:2787834`). Sample sheet `tax_id` / `--tax-id` (bare integer accepted), then the GenBank `source` feature `/db_xref="taxon:…"`, otherwise `null`. |
| `created_at` | `string` (ISO 8601) | Yes | UTC timestamp of ETL consolidation execution. |
| `tools_detected` | `list[string]` | Yes | The mining tools whose output the consolidation found and parsed (plus CoreFinder when its gene roles reached a BGC), by the names the parsers use (`antiSMASH_8`, `f-BGM`, `FunBGCeX`, `SMIPS`, `CASSIS`, `icsbgc`, `starfish`). It lists a tool that **ran and predicted nothing** as well as one that contributed predictions (starfish, which calls no BGC, is always in it when it ran), so it does not mean "contributed a prediction": `metadata.tool_runs` (§1.D) holds each tool's count. (Before T141 this description said "contributing predictions", which the list never was.) |
| `total_consolidated_bgcs` | `integer` | Yes | Total count of consolidated non-redundant super-BGCs ($N \ge 0$). |
| `tier_summary` | `dict[string, integer]` | Yes | Frequency of clusters grouped by consensus confidence tier (`High`, `Medium`, `Low`). |
| `class_summary` | `dict[string, integer]` | Yes | Frequency of clusters grouped by secondary metabolite product class. |
| `bgcs` | `list[ConsolidatedBGC]` | Yes | Array of consolidated BGC objects. |
| `starfish_captains` | `list[StarfishCaptain]` | No | Every candidate Starship captain of the sample's starfish run, in `sketch` BED order (§4.B). `[]` when starfish did not run or found none; absent in reports written before T77. Upstream values, never elements. |
| `metadata` | `dict[string, any]` | No | Additional pipeline provenance, parameters, and environment logs: `total_raw_predictions` counts the candidate BGC predictions merged (records that carry a span; CoreFinder's gene-role summaries are annotations and are not counted, T108). `only` (`list[string]`, T146) is present only when `funsuite consolidate --only` (the `bgc_consolidation` rule passes it) limited the tool directories read: the directory names below the sample as given, non-mining ones such as `corefinder` or `bigscape` included (they are never read as predictions); absent when every tool directory present was read and in every report written before T146. `tool_runs` (T141; `dict`, §1.D) records what each parser that found its output produced: `{<tool>: {"predictions": <int>, "notes": [<string>]}}`; absent in reports written before T141. `captain_max_distance_bp` (T192; integer, bp) is the farthest a starfish candidate captain could lie from a BGC to be reported as its `mobilome.nearest_captain` (default 1000, inclusive; §4.A): the consolidation writes it on every path (`funsuite consolidate`, `funsuite bgc-mining`, Snakemake, the web job), so a BGC with `nearest_captain: null` can be told to have none within it; absent in reports written before T192. When CoreFinder was requested (`--run-corefinder`), `metadata.corefinder` records the outcome: `{"status": "completed", "reused": bool, "reused_from", "output_dir", "bgcs_enriched"}` (`output_dir` is the run integrated: the consolidation's own `consolidated/corefinder/`, or the matching run it reused, also named by `reused_from`, `null` for a run made here; a run is reused only when its summary's `run` record lists the same cluster files by SHA-256 and the same revisions, T105), `{"status": "skipped", "reason"}` (no cluster GenBank with a translated CDS) or `{"status": "failed", "output_dir", "error"}` (the upstream run or its output contract failed; the report then carries no CoreFinder evidence). Missing CoreFinder packages or assets are a pre-flight failure, not a status. Unless `--skip-bigscape`, `metadata.bigscape` records the BiG-SCAPE run as a `BigscapeMetadata` record (§1.A), with its below-cutoff pairs as `BigscapeEdge` records (§1.B). A report written by a **web job** (T126) also carries `metadata.parameters`, the thresholds that job ran with (`JobParameters`, §1.C); reports from `funsuite bgc-mining` / `funsuite consolidate`, from Snakemake and from before T126 do not, and the web reads them unchanged. |

### A. Sub-Entity: `BigscapeMetadata` (`metadata.bigscape`)

The consolidation's BiG-SCAPE run (T48; typed in T64). Absent when the consolidation ran with `--skip-bigscape` (and in reports written before T48). The Pydantic model `BigscapeMetadata` checks it when the consolidation writes it and whenever a report is loaded (`ConsolidatedSampleReport`); the web reads it through `web/src/utils/bigscapeNetwork.ts`. A BiG-SCAPE failure fails the consolidation, so there is no `failed` status.

| Field | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `status` | `"completed" \| "skipped"` | Yes | `skipped` when there was no candidate BGC, or none could be staged; the other fields are then absent except `reason`. |
| `reason` | `string \| null` | Only when skipped | Why BiG-SCAPE did not run. |
| `method` | `string \| null` | When completed | `upstream:big-scape@<version>` (`2.0.3`). |
| `reused` | `boolean \| null` | No | `true` when a finished run with the same inputs and options was read back instead of running again (FunSuite manifest + the database's `run.end_time`). |
| `output_dir` | `string \| null` | No | The BiG-SCAPE output directory: the consolidation's own `results/<sample>/consolidated/bigscape` (T105; before, `results/<sample>/bigscape`, the `bigscape_clustering` rule's output). |
| `run_label` | `string \| null` | When completed | `<label>_<YYYY-MM-DD_HH-MM-SS>`, the run whose files were read. |
| `cutoff` | `float \| null` | When completed | The run's `--gcf-cutoffs` value: `--bigscape-cutoff` of `funsuite consolidate` / `funsuite bgc-mining`, or `bigscape.cutoff` in `config/config.yaml`, which the `bgc_consolidation` rule passes as it does to `bigscape_clustering` (T62; default `0.3`). BiG-SCAPE keeps a pair as an edge when `distance < cutoff`, computed on the unrounded distance. |
| `classify` | `string \| null` | No | The run's `--classify` mode (`category`, `class` or `legacy`). |
| `mix` | `boolean \| null` | No | Whether the run used `--mix` (then only the `mix` bin is read). |
| `records_staged` | `integer \| null` | No | Candidate records staged in `consolidated/predicted_bgcs/` and given to BiG-SCAPE. |
| `cds_skipped` | `integer \| null` | No | CDS left out of the staged records: flagged `/pseudo`, without a derivable translation, or crossing a candidate's boundary (the log names each one). |
| `records_in_gcfs` | `integer \| null` | No | Tool predictions that received a family (the rest are singletons). |
| `gcf_count` | `integer \| null` | No | Distinct families of the run. |
| `edges` | `list[BigscapeEdge]` | No | The run's below-cutoff pairs (§1.B); `[]` when skipped. |

### B. Sub-Entity: `BigscapeEdge`

One row of the run's `<bin>_c<cutoff>.network` files. Every value is BiG-SCAPE's: it selects the pairs with `distance < cutoff` and writes the four metrics with two decimals (`f"{distance:.2f}"`, `big_scape/output/legacy_output.py`, 2.0.3), so a written `distance` can equal the cutoff.

| Field | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `source` | `string` | Yes | Staged record (`<tool>_<scaffold>_<original id>`, the GBK stem `GBK_a`). |
| `target` | `string` | Yes | Staged record at the other end (`GBK_b`). |
| `distance` | `float` | Yes | BiG-SCAPE distance, `0` (identical) to `1`. |
| `jaccard` | `float` | Yes | Jaccard index of the two records' domain sets. |
| `adjacency` | `float` | Yes | Adjacency index (shared adjacent domain pairs). |
| `dss` | `float` | Yes | Domain sequence similarity. |
| `bin` | `string` | Yes | BiG-SCAPE bin of the pair (e.g. `NRPS`, `other`, `Categoryless`, `mix`). |
| `source_bgc` | `string \| null` | No | `consolidated_id` of the BGC whose `tool_predictions` include `source`, or `null` when none does. |
| `target_bgc` | `string \| null` | No | Same for `target`. |

The GCF network (`web/src/components/network/GcfNetworkGraph.tsx`) draws these edges and nothing else: record pairs are collapsed to one edge per pair of consolidated BGCs, keeping the smallest distance; a pair with a `null` end or with both ends in the same BGC is not drawn, only counted. A family without an edge between its BGCs is drawn without one and the page says so; the cutoff label shows the run's `cutoff` with BiG-SCAPE's `<` rule and is absent when the run recorded none.

### C. Sub-Entity: `JobParameters` (`metadata.parameters`)

The thresholds and switches a **web job** ran with (T126, decision 21). The web launcher accepts no threshold: a job runs the documented defaults, so the record states them instead of leaving them to be looked up in the code of the revision that ran. It is written by the runner (`server/pipeline_runner.py`, `job_parameters` / `record_job_parameters`) into the dataset BGC Mining just wrote, before BGC Annotate and Chemical Structure start, so a job that fails in a later step leaves a BGC Mining dataset that still says what produced it; the final enrichment keeps it. It is also logged once, after the pre-flight, in the job log (`logs/pipeline_execution.log`). `funsuite bgc-mining`, `funsuite consolidate` and the Snakemake workflow do not write it (their thresholds are the command line and `config/config.yaml`), and a report written before T126 does not have it: nothing reads it, so every report loads as before. The key is free-form (`metadata` is a `dict[string, any]`; no Pydantic model checks it).

No number is typed into the runner: a tool's section is a copy of its `TOOL_DEFAULTS` section (`src/funsuite_bgc_np/defaults.py`, every key it has: the table the `funsuite` flags read), the other values are the constants and settings classes the steps read, and a stage the job skipped or did not ask for says so and carries no number. Tests compare each value with the default of the `funsuite` flag and of the function that uses it.

| Field | Type | Description |
| :--- | :--- | :--- |
| `source` | `string` | `funsuite-web`. |
| `basis` | `string` | The sentence that says what the values are: the documented defaults in force when the job started; another value needs `funsuite bgc-mining` or the Snakemake workflow. |
| `cpus` | `integer` | The job's CPU allocation (the launcher's value; by default every CPU the server may use, `defaults.resolve_cpus`). |
| `bgc_mining` | `object` | BGC Mining, below. |
| `bgc_annotate` | `object` | BGC Annotate (T266): `annotators`, the annotators `funsuite bgc-annotate` runs when it is given no `--annotators`, which a web job never gives (the built ones the specification runs by default whose BGC Mining input the job has, `bgc_annotate.annotators_for_bgc_mining(<the job's BGC Mining tools>)`: `antismash_harvest` when antiSMASH is among them, T267, `interproscan_ingest` when InterProScan is, T268, `context_ingest` always, T269, which reads the consolidated report alone, and `localization` when InterProScan is, T275; `funsuite bgc-annotate` is given them as `--annotators`); `runs_beside`, the step that runs at the same time (`chemical_structure`, decision 30); and `cpus`, the CPUs it is given: the job's whole allocation, as Chemical Structure beside it is, never a share of it (decision 39, `docs/pipeline_five_steps.md` §7 Q4). An annotator card adds its own thresholds to this entry. |
| `chemical_structure` | `object` | Chemical Structure: `engine` (`ensemble`, `CHEMICAL_STRUCTURE_ENGINE`), `skipped` (`[]`: RAIChU, BGC-MAP and the RiPP hunter all run, `CHEMICAL_STRUCTURE_SKIPPED`), `bgc_map.esm_working_set_mb`: the working set one ESM-2 batch may use (`FUNSUITE_BGC_MAC_MAP_ESM_MB`, default 8000; `bgc_mac_map.esm_working_set_limit`) and `routing` (T235): the structure routing's two constants, a copy of `TOOL_DEFAULTS["structure_routing"]` (every key it has), `min_at_modules` (gate G1: the fewest A-T modules an NRPS assembly line must have, the initiation module counted; 2) and `assembly_cap` (the most RAIChU assemblies one BGC may cost where its A-domain predictors disagree about a substrate, the headline's included; 8). They are constants of the code with no command-line option and no `config/config.yaml` key (answer 8 of 2026-10-08, `defaults.FIXED_SECTIONS`), so the web job runs them and the record states them; the digests of the label mapping and of the iterative-NRPS list that classified the cores are the Chemical Structure report's `routing` ([§7.R](#r-sub-entity-routingprovenance-chemicalstructurereportrouting)). `paras` (T243): `paras.requested` (opt-in, `false` unless the launcher's PARAS box was ticked) and, when requested, what the call is made with, copied from `paras.py`: `model` (`paras`, the standard model: the web never asks another), `tool` (`PARAS`), `method`, `upstream_version`, `model_record`, `top_n` (5) and `score_kind` (`vote_fraction`). |
| `chemical_classification` | `object` | Chemical Classification: `bgc_mac.esm_working_set_mb` (the same limit); `npclassifier` (T191: it runs locally and has no setting, so the record names what answers: `upstream_commit` (the pinned NP-Classifier commit), `model_record` (`zenodo-5068687`) and `models` (the three Keras files); the retired REST settings are gone) and `classyfire`: the service settings in force (`ClassyFireConfig()`: `endpoint`, `mirror`, `submit_queries`, `timeout_s`, `max_retries`, `requests_per_second`, `poll_interval_s`, `poll_timeout_s`; not the cache directory); `chamois.requested` (opt-in, `false` unless the launcher's box was ticked). |
| `bioactivity_properties` | `object` | Bioactivity & Properties: `deeppk.requested` (opt-in, `false` unless the box was ticked) and, only when requested, the settings in force (`DeepPKConfig()`: `endpoint`, `pred_type`, `timeout_s`, `max_retries`, `poll_interval_s`, `job_timeout_s`). |
| `tool_methods` | `dict[string, list[string]]` | The `method` labels the dataset already records, by tool name: those of the BGC Mining evidence (`bgcs[].tool_predictions[].method`, e.g. `f-BGM` → `upstream:f-bgm@1d5430b`) and BiG-SCAPE's (`metadata.bigscape.method`). Copied, never composed; a tool whose evidence carries no label (antiSMASH's) is absent. |

`bgc_mining` holds `mining_tools` (the mining tools the job ran) and one entry per tool or stage; a mining tool's entry exists only when the job ran it:

| Entry | Keys | Source of the values |
| :--- | :--- | :--- |
| `antismash` | `annotation_profile` (`full` since T258), `analysis_toggles` (the antiSMASH 8.0.4 analysis toggles that profile passes, in command order: all 13 for `full`, `--cassis` included) and `hmmdetection_strictness` (`relaxed`, written explicitly on every run) | `TOOL_DEFAULTS["antismash"]`; `mining.antismash_profile_flags`, `mining.ANTISMASH_HMMDETECTION_STRICTNESS` |
| `fbgm` | `pred_score_top_ratio`, `pred_score_threshold`, `n_submodel` | `TOOL_DEFAULTS["fbgm"]` |
| `funbgcex` | `mode`, `gap`, `bgc_gap`, `min_length`, `num_checked`, `min_identity`, `additional_genes` | `TOOL_DEFAULTS["funbgcex"]` |
| `icsbgc` | `evalue`, `skip_cassis` (the launcher's anchor-scan-only box) and, unless it is set, `cassis_parameters` (`gap_length`, `frequency`, `meme_evalue`, `fimo_pvalue` of the `cassis.pl` runs that delimit each anchor) | `TOOL_DEFAULTS["icsbgc"]`; `icsbgc.ICSBGC_CASSIS_PARAMETERS` |
| `cassis` | `gap_length`, `frequency`, `meme_evalue`, `fimo_pvalue` | `cassis.CASSIS_DEFAULT_*` |
| `interproscan` | `release`, `interpro`, `applications` (every member the install holds: a web job leaves none out), `skip_deep_learning` (`false`), `goterms`, `pathways` (`true`), `formats` (`["json", "tsv"]`), `precalc_lookup` (`false`); T256 | `interproscan.run_applications(None)`, `INTERPROSCAN_VERSION`, `INTERPRO_DATA_VERSION`, `RUN_FORMATS`; the run's own record (§0d) names the members that ran |
| `smips` | `interproscan_tsv_supplied` and `applications` (the InterProScan members whose rows `smips.pl` reads from the job's genome-wide run, T256; `null` on an uploaded TSV, whose analyses the uploader chose) | `cassis.SMIPS_APPLICATIONS` |
| `starfish` | `sketch_merge_bp` | the runner's own argument (`starfish.STARFISH_DEFAULT_SKETCH_MERGE_BP`) |
| `consolidation` | `min_overlap_bp`, `min_overlap_fraction`, `captain_max_distance_bp` (T192, `1000`: the farthest a starfish candidate captain may lie from a BGC, §4.A) and `consensus_tier_min_tools` (`{"High": 4, "Medium": 2}`, §11.B) | `TOOL_DEFAULTS["consolidation"]`; `consolidator.CONSENSUS_TIER_MIN_TOOLS` |
| `mibig_blast` | `run` and, when it ran, `evalue`, `min_perc_identity_exclusive`, `min_seq_coverage_exclusive`, `min_query_hits_multi_gene_reference`, `min_query_protein_length` | `TOOL_DEFAULTS["mibig_blast"]`; `mibig_blast.KCB_*` (the search's own summary `consolidated/<sample>_mibig_blast.json` records the same) |
| `bigscape` | `run` and, when it ran, `cutoff`, `classify`, `hash_seed`, `numpy_seed` (the run's own `cutoff`, `classify` and `mix` are in `metadata.bigscape`, §1.A) | `TOOL_DEFAULTS["bigscape"]`; `bigscape.BIGSCAPE_HASH_SEED`, `BIGSCAPE_NUMPY_SEED` |
| `corefinder` | `run` (opt-in) | the launcher's switch |

### D. Sub-Entity: `ToolRun` (`metadata.tool_runs`)

What each parser that found its output produced (T141). `tools_detected` lists a tool that ran and called nothing, so a name alone cannot say whether CASSIS "contributed predictions" or "ran and gave 0 predictions"; this record can. It is written by the consolidation (`ConsolidationEngine.extract_predictions`) from what the parsers returned, counted, never estimated, and is **free-form** on the Python side (`ConsolidatedSampleReport.metadata` is a `dict`: there is no model field, the shape is written in the model's comment); `web/src/types/bgc.ts` types it as `ToolRun` and `web/src/utils/toolRuns.ts` reads it defensively.

`metadata.tool_runs` is `{<tool name>: ToolRun}`, one entry for each tool of `tools_detected` that a parser read (the same spelling: `antiSMASH_8`, `CASSIS`, ...). It has **no entry for a tool that only annotates** (CoreFinder, whose gene roles are not candidate BGCs, T108) and is `{}` when no parser found any output. A report written before T141 has no `tool_runs` at all: it says nothing about a tool's count, the web lists such a report's tools by name as it did, and every other field is unchanged.

| Field | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `predictions` | `integer` | Yes | The number of raw predictions the parser returned (the figure the log prints as `Parsed N prediction(s) from <tool>`), before they are merged into consolidated BGCs, so it can exceed the BGCs a tool ends up in and it counts a prediction that locates no BGC (no span). `0` is a tool that ran and called nothing; it is always `0` for starfish, which calls no BGC in a single-genome run (its candidate captains are `starfish_captains`, and a note says how many were read). |
| `notes` | `list[string]` | Yes | One sentence for each piece of the tool's input that did not become a prediction, as the parser or the consolidation recorded it; `[]` when it has nothing to say. antiSMASH (T149): one sentence per JSON report or region GenBank it could not read, naming the file and the error and saying what it cost, e.g. `NC_007199.1.region001.gbk cannot be parsed (ValueError: Premature end of line during features table): region001 keeps the coordinates and class the antiSMASH JSON gives, but its genes, core genes and domains are missing` (the BGC is in `predictions`, without genes), `<file> cannot be parsed (<error>): the region is dropped, as no readable antiSMASH JSON lists it` (not in `predictions`) or `<report>.json cannot be read (<error>)` followed by the fallback to the region GenBanks (the full sentences are in `docs/bgc_mining.md` §2.1); a run read whole has none. CASSIS: `anchor <anchor>: no cluster prediction (<anchor>_all_predictions.csv has no rows); the run's own log, <cluster>/cassis.log, says why (no motif, small contig, ...)` for each anchor whose prediction table holds only its header, and `anchor <anchor>: cluster <first>_to_<last> skipped, its promoters span contigs <a>, <b> (no single interval)` for a cluster that cannot be one interval. CASSIS and icsbgc (T260, decision 35), first, one sentence per anchor `cassis.pl` was not run for because antiSMASH's own CASSIS had delimited it (the `skipped_anchors` of the run manifest): `anchor <anchor>: cassis.pl not run (delimited_by_antismash_cassis): it is the antiSMASH core gene <name> of record <record>, already delimited by antiSMASH's own CASSIS (upstream:antismash-cassis@<version>), which made <n> prediction(s) for it, <k> kept in an antiSMASH region; CASSIS runs once per anchor gene` (`which predicted no subregion for it` when it made none). A standalone CASSIS run whose every anchor was skipped this way is listed with `predictions: 0` and these notes. FunBGCeX (T166): `allBGCs.csv row <BGC no.> is not a prediction: <field> <value> is not an integer` for a row whose `Start position` or `End position` is not an integer (`Start position 'abc' is not an integer`; a missing one is `<field> is missing`), and `allBGCs.csv row <BGC no.> is not a prediction: the row ends before its "<column>" column` for a row cut short; such a row is not in `predictions`. icsbgc: `<sample>_ics_summary.json holds no locus: the PF05141 anchor scan found no anchor gene, so cassis.pl had no locus to delimit` when the scan wrote an empty summary (a header-only TSV with no JSON says the same of the `.tsv`); a summary that exists and cannot be read (T166) is named with the error and what it cost: `<sample>_ics_summary.json cannot be read (<error>); <sample>_ics_summary.tsv is read instead` (or `is empty (0 bytes)`, or `holds a JSON object, not the list of loci icsbgc writes`; `...; there is no TSV summary to read instead, so this run's loci are unknown` when there is no TSV; an unreadable TSV: `<sample>_ics_summary.tsv cannot be read (<error>); this run's loci are unknown`), and a record that is not a prediction as `<summary> record <cluster_id> is not a prediction: start 'abc' is not an integer` (`start is missing` for a cut TSV row; `record #<n>` when the row has no `cluster_id`) (the full list is in `docs/bgc_mining.md` §2.1). starfish: `<n> candidate captain(s) read (a single-genome run delimits no Starship element and calls no BGC)`. icsbgc, from the run manifest (T183): `N CDS feature(s) with no single strand (<a location whose parts lie on both strands, or on none | a GFF3 strand column that is not '+' or '-'>) were skipped: they are not scanned for PF05141 and not placed in a locus, because their orientation would have to be invented (read as forward)`, first, when the input had such CDS features (`funsuite icsbgc` skips them instead of reading them as forward; the demo's genomes have none, so its reports carry no such note). |

The web app shows it where a tool's absence from the BGCs would otherwise be unexplained: the zero-BGC notice of every page lists each tool with `ran, 0 predictions` or its count and its notes, and the dashboard's multi-tool card has a "Tool runs" section (only for a report that carries `tool_runs`).

---

## 2. Core Entity: `ConsolidatedBGC`

Represents a merged biosynthetic gene cluster synthesized across overlapping tool predictions.

| Field | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `consolidated_id` | `string` | Yes | Canonical cluster ID formatted as `BGC_{idx:03d}_{scaffold}` (with the record id of `scaffold`: `BGC_003_NC_007198.1`, where reports before T107 hold `BGC_003_NC_007198` for a FunBGCeX row). |
| `scaffold` | `string` | Yes | Contig, scaffold, or chromosome identifier where the BGC is located: the **record id** of the assembly (`NC_007199.1`, the `VERSION` line of a GenBank record, the header of a FASTA record), whichever spelling each tool wrote (T107). FunBGCeX writes the GenBank LOCUS name (`NC_007199`, upstream `SeqHandling.py` reads `record.name`) where antiSMASH and icsBGC write the record id, so a name equal to a record id without its version is resolved to that record; one locus reported under both spellings is one BGC. A name that matches no record, or several (`NC_007199.1` and `NC_007199.2` in one assembly), is kept as the tool wrote it and logged as a warning. Reports written before T107 may hold FunBGCeX rows under the unversioned name (and a locus split into two BGCs); they still load, the field is a free string, and the later steps find the antiSMASH region of such a record by its unversioned name. |
| `consensus_class` | `string` | Yes | Resolved secondary metabolite product class. Always one of the nine canonical classes (`PKS`, `NRPS`, `Hybrid PKS-NRPS`, `Terpene`, `RiPP`, `Isocyanide`, `Saccharide`, `Alkaloid`, `Other`); raw tool labels are mapped as described in §11.C. |
| `consensus_tier` | `string` | Yes | Confidence tier assigned based on tool ensemble agreement (`High`, `Medium`, `Low`). |
| `max_start` | `integer` | Yes | Earliest 1-based genomic start coordinate across all agreeing tools ($\min_{t} start_t$). |
| `max_end` | `integer` | Yes | Furthest 1-based genomic end coordinate across all agreeing tools ($\max_{t} end_t$). |
| `organism` | `string \| null` | No | Organism name inherited from parent sample or contig metadata. |
| `strain` | `string \| null` | No | Strain or isolate code. |
| `cassis_boundaries` | `[integer, integer] \| null` | No | Promoter-motif delimited cluster boundaries predicted by the upstream `cassis.pl`: the 1-based start of the first and end of the last gene of the cluster it reported (`CLUSTER/<first>_to_<last>/`), copied from the first `CASSIS` evidence record of the cluster (T33). `null` when no CASSIS evidence contributed (CASSIS runs only for explicitly given anchor genes). antiSMASH's own CASSIS predictions (`--cassis`) are never copied here: they are in `cassis_boundary_evidence`, with the `cassis.pl` one. |
| `cassis_boundary_evidence` | `list[CassisBoundaryEvidence]` | Yes | Every CASSIS prediction of the cluster's borders that came with its tool predictions, of both implementations (§2.A, T259): each subregion antiSMASH's own CASSIS predicted inside an antiSMASH region of the BGC, and each `cassis.pl` cluster (`CASSIS` tool prediction) of it. Sorted by `start`, `end`, `anchor`, `method`, `source_id`. Boundary evidence only: it adds no tool to `metadata.tools` or the tier and moves neither `max_start` nor `max_end`. `[]` when no CASSIS ran on the BGC's anchors (a profile other than `full`, or no anchor). Absent in reports written before T259, which need not load (decision 30). |
| `genes` | `list[GeneFeature]` | Yes | Consolidated CDS features located within the cluster span. |
| `tool_predictions` | `list[ToolEvidence]` | Yes | Lossless provenance of every individual tool prediction forming this cluster. |
| `mobilome` | `MobilomeContext` | Yes | Mobilome context (§4): the nearest starfish candidate captain within `metadata.captain_max_distance_bp` and its orientation against the BGC's first gene (`nearest_captain`, `funsuite-heuristic:captain-proximity`). A single-genome run delimits no element, so the context has no element field (T127). |
| `gcf_id` | `string \| null` | No | Gene Cluster Family ID (`FAM_xxxxx`, the `family.id` of BiG-SCAPE's database) that the upstream BiG-SCAPE 2.0.3 run of the consolidation gave the first tool prediction of this BGC that has one; the run is described in the report's `metadata.bigscape`. `null` when BiG-SCAPE was skipped or culled every prediction of the BGC as a singleton. |
| `mibig_top_hit` | `MibigHit \| null` | No | Highest-scoring known cluster homolog against the local MIBiG database: antiSMASH's own KnownClusterBlast hit when it came with the tool's output, otherwise ranked by FunSuite's DIAMOND search with antiSMASH's KnownClusterBlast scoring (see §5). **A MIBiG accession only** (since T134): FunBGCeX's "Similar BGC" is not a MIBiG hit and lives in `funbgcs_similar_bgc`. `null` makes the BGC a *novel candidate* (§5, Novelty). A report written before T134 may hold FunBGCeX's `FBGC#####` entry here; it still loads as written and the web app reads it as the FunBGCs entry it is (§5.A). |
| `funbgcs_similar_bgc` | `FunbgcsSimilarBgc \| null` | No | FunBGCeX's own "Similar BGC" of the BGC: an entry of the FunBGCs database (`FBGC#####`, `FPROT#####`), not a MIBiG cluster (§5.A, T134). `null` when no FunBGCeX prediction is part of the BGC or FunBGCeX found no similar entry. Absent in reports written before T134. |
| `structure_prediction` | `TierAStructurePrediction \| null` | No | Chemical Structure prediction (Tier A collinear monomer sequence or bypassed status). |
| `chemical_classification` | `ChemicalClassification \| null` | No | Chemical Classification class labels: BGC-MAC prediction, NPClassifier pathway/superclass/class (upstream NP-Classifier run locally, T191) and ClassyFire ChemOnt kingdom/superclass/class/subclass (REST service) of the predicted SMILES, MIBiG-hit class and FunSuite rule-based class. |
| `bioactivity_properties` | `BioactivityProperties \| null` | No | Bioactivity & Properties record: PIKAChU molecular weight of the predicted SMILES; every other physicochemical and bioactivity field is `null` (`not_computed`) since T11. |
| `annotation` | `BgcAnnotationSummary \| null` | No | BGC Annotate's summary of the BGC ([§8.E](#e-sub-entity-bgcannotationsummary-consolidatedbgcannotation-bgcannotatereportbgcs), T263): role and level counts, tailoring profile, TF and TC families, integrity and unknown fractions, its BGC-level evidence rows. `null` in `fungi_bgc_consolidated.json`, which BGC Annotate never writes; the server's merge sets it from `bgc_annotate/bgc_annotate.json`. |
| `method` | `string \| null` | No | Provenance label, see [§0](#0-provenance-the-method-field). Provenance of the consolidated record itself: always `funsuite-heuristic:consensus-sweep`, written by the FunSuite Consensus Merger (`consolidation/merger.py`); no upstream consolidation tool runs. |
| `metadata` | `dict[string, any]` | No | Extra cluster metadata, tool counts, and cross-references. |

### A. Sub-Entity: `CassisBoundaryEvidence` (`ConsolidatedBGC.cassis_boundary_evidence`)

One CASSIS prediction (Wolf et al. 2016) of a gene cluster's borders around one anchor gene (T259). Two implementations write it, in the same shape, told apart by `method`, so a reader meets one kind of evidence:

- **antiSMASH's own CASSIS** (`--cassis`, in the default `full` profile since T258), which takes every antiSMASH core gene as an anchor: `consolidation/parsers/antismash.py` reads `records[].modules["antismash.detection.cassis"].subregions` of the run JSON, every prediction CASSIS made with its qualifiers (`CassisResults.to_json`, antiSMASH 8.0.4), and not `records[].areas[].subregions`, which lists only the predictions antiSMASH kept in a region and only their `start`, `end` and anchor (`label`): antiSMASH's `filter_subregions` drops a prediction lying wholly inside a larger one for the same anchor. Each prediction is tied to the antiSMASH region whose span it overlaps (it contains its anchor, a core gene of the region) and reaches the consolidated BGC that holds that region; `in_antismash_region` says whether the area lists it. antiSMASH writes the location 0-based with an exclusive end (`"[<75193:>124652](+)"`, `<` / `>` marking a fuzzy end taken from a partial gene feature); the parser converts it to 1-based inclusive (`75194`-`124652`) and keeps the string in `metadata.location`. With no readable JSON, the region GenBanks' `subregion` features (`/aStool="cassis"`) are read instead, which hold the kept predictions only (a note says so).
- **The standalone `cassis.pl`** (`funsuite cassis`, T32/T33): `consolidation/parsers/cassis.py` writes the cluster it reported (`CLUSTER/<first>_to_<last>/`) as one record beside its `CASSIS` tool prediction.

Measured on Af293 chromosome 6 (`NC_007199.1`, antiSMASH 8.0.4 `full`, T258's run): the CASSIS module holds 11 predictions, the six areas list 10 of them; the eleventh is the best (most abundant) prediction for `AFUA_6G03480` (`748327`-`753617`, one gene), dropped because the alternative prediction for the same anchor (`748327`-`761190`) contains it. Nothing is chosen between predictions: where the two implementations delimit the same anchor, both are listed (on that chromosome antiSMASH puts `AFUA_6G09660` at `AFUA_6G09560`-`AFUA_6G09710` and `cassis.pl` at `AFUA_6G09630`-`AFUA_6G09785`); which one a later step prefers is card T260's question.

| Field | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `anchor` | `string` | Yes | Locus tag of the anchor gene: antiSMASH's `label` qualifier, `cassis.pl`'s `--anchor`. |
| `start` | `integer` | Yes | 1-based inclusive start of the prediction: the start of its first gene. |
| `end` | `integer` | Yes | 1-based inclusive end: the end of its last gene. |
| `first_gene` | `string` | Yes | Outer gene of the upstream border: antiSMASH's `gene_left`; `cassis.pl`'s `<first>` (a promoter shared by two divergent genes is cut to its outer gene, `cassis.pl` lines 2027-2028). |
| `last_gene` | `string` | Yes | Outer gene of the downstream border: antiSMASH's `gene_right`; `cassis.pl`'s `<last>`. |
| `method` | `string` | Yes | Provenance label, see [§0](#0-provenance-the-method-field): `upstream:antismash-cassis@<antiSMASH version>` (`upstream:antismash-cassis@8.0.4`, the version the run JSON or the region GenBank records) or `upstream:cassis@<clone commit>` (`upstream:cassis@aacb854`, from the run manifest). No other value is accepted. |
| `source_tool` | `string` | Yes | `tool_name` of the tool prediction the record came with: `antiSMASH_8` or `CASSIS`. |
| `source_id` | `string` | Yes | `original_id` of that prediction in `tool_predictions`: the antiSMASH region (`region004`; `<record>.region004` when read from the region GenBanks) or the `CASSIS` cluster (`AFUA_6G09660:AFUA_6G09630_to_AFUA_6G09785`). |
| `in_antismash_region` | `boolean \| null` | No | antiSMASH only: `true` when antiSMASH kept the prediction as a subregion of its region (listed in `areas[].subregions`, `subregion_number` set), `false` when its containment filter dropped it; `null` for a `cassis.pl` prediction. |
| `metadata` | `dict[string, any]` | No | What the tool wrote beyond the fields above, unchanged. antiSMASH: every qualifier of the subregion with its one-element list unwrapped (`aStool`, `label`, `gene_left`, `gene_right`, `genes`, `promoters`, `abundance`, `abundance_left`, `abundance_right`, `motif_left`, `motif_right` (`"+07_-10"`), `motif_score`, `motif_score_left`, `motif_score_right` (strings such as `"2.0e+03"`), `promoter_left`, `promoter_right` (`"AFUA_6G08420+AFUA_6G08430"` for a shared promoter), `contig_edge`, `note` ("best prediction (most abundant) for anchor gene ..." or "alternative prediction (1) for ..."), `subregion_number` (record-wide in the JSON, per region in a region GenBank; absent on a dropped prediction)) and, from the JSON, `location`. `cassis.pl`: `cluster`, `result_dir`, `first_promoter`, `last_promoter`, `promoter_count`, `upstream_border_motif`, `downstream_border_motif`, `motif_scores`, `motif_score_type`; the rest (prediction table, binding sites, parameters) stays in its `CASSIS` `ToolEvidence.metadata`. |

---

## 3. Sub-Entity: `GeneFeature`

Represents an individual protein-coding gene (CDS) located within a consolidated cluster.

**Identity only from the input file (decision 34, T261).** The consolidation reads from the input annotation (a GenBank CDS and its `gene` feature, or a CDS a FASTA+GFF3 synthesis built) the locus tag, the `gene_name` and `product` labels, the coordinates and the strand (`consolidation/genome_io.py::extract_gene_identity`), and nothing else. The InterPro, Pfam, KEGG, eggNOG, COG, GO, EC, BUSCO, secreted, membrane, MEROPS (protease), CAZy and `db_xref` notes of the input are not read: the thirteen lists that held them until T261 (`ec_numbers`, `busco`, `pfam`, `interpro`, `kegg`, `eggnog`, `cog`, `go_terms`, `secreted`, `membrane`, `protease`, `cazyme`, `db_xrefs`) are gone from the contract, and a report that still carries them loads with them ignored (`extra="ignore"`; reports written before decision 30 need not load). Every functional annotation is the pipeline's own: BGC Annotate's `annotation` (§8).

| Field | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `locus_tag` | `string` | Yes | Unique gene or CDS identifier (e.g., `AFUA_1G00970`). |
| `gene_name` | `string \| null` | No | Gene symbol as the input file gives it (e.g., `gliP`, `pksCT`): the first of the CDS's, then its `gene` feature's `/gene`, `/gene_name`, `Name` (GFF3) or `/gene_synonym`. An identity label (decision 38), never evidence of a function. |
| `product` | `string \| null` | No | Product label as the input file gives it (e.g., `polyketide synthase`): the first `/product`, then a GFF3 `description`. An identity label (decision 38), never evidence of a function: nothing in the pipeline reads a role, class or domain from it. INSDC's `/function` is a functional annotation and is not read (T261). |
| `start` | `integer` | Yes | 1-based genomic start position. |
| `end` | `integer` | Yes | 1-based genomic end position ($end \ge start$). |
| `strand` | `integer` | Yes | Transcription orientation: $+1$ for forward, $-1$ for reverse, `0` for **not recorded** (T176). Consolidation takes it from the CDS location of the assembly and writes `0`, never `1`, for a CDS that has no single strand (its parts lie on both strands, as in `join(complement(10..30),50..90)`, to which Biopython gives no strand) and for a FASTA+GFF3 gene whose GFF3 strand column is `.` (not stranded) or `?` (unknown). Any value other than `1` or `-1` is read the same way, whether it comes from another producer, an older report or a hand edit; **a report written before T176 holds `1` for those genes** (it is not rewritten, and it cannot tell them from forward ones). No consumer reads `0` as an orientation: the GFF3 export writes `.` in column 7 (T176), the GenBank writers give such a CDS no `/translation` and a `/note="translation unavailable: strand unknown ..."` (§12), the tools' protein inputs leave it out and the web app draws a plain box without an arrowhead and says "strand not recorded" (T165). |
| `function` | `string` | Yes | Functional role: `core`, `biosynthetic`, `tailoring`, `transport`, `regulator`, or `other`. |
| `is_core` | `boolean` | Yes | True if designated as a core biosynthetic enzyme by any mining tool or CoreFinder. |
| `is_tailoring` | `boolean` | No | True if designated as an enzymatic tailoring / modifying gene by CoreFinder or native tool. |
| `annotations` | `dict[string, any]` | No | What CoreFinder recorded about the gene when it ran inside the consolidation: `corefinder_role` (`biosynthetic`, `biosynthetic-additional`) and `corefinder_function`; nothing of the input file (until T261 every qualifier of the input CDS was copied here). `{}` when CoreFinder did not run or named no role. |
| `domains` | `list[object]` | No | Domain architectures identified across tools (CoreFinder, antiSMASH, etc.). |
| `origins` | `list[ToolEvidence]` | Yes | Provenance tracking which tools identified this gene: one entry per tool prediction that names it as a core gene (`metadata.role` `core_enzyme`) or a member (`cluster_member`), and one per CoreFinder label read from `results/<sample>/corefinder/` (`metadata`: `is_core`, `is_tailoring`, `function`, the label; `original_id` the antiSMASH region CoreFinder read, `raw_class` its product class). Since T269 each carries the `method` of the record it came from (CoreFinder's `upstream:bgc-finder@<commit>` from its JSON summary), so BGC Annotate's `context_ingest` can cite it; `null` in a report written before. |
| `annotation` | `GeneAnnotation \| null` | No | BGC Annotate's summary of the gene ([§8.B](#b-sub-entity-geneannotation-genefeatureannotation-bgcannotatereportgenes), T263): role, protein class, level `E1`-`E5`, integrity, localization, flags, conflicts, the evidence ids behind them, the annotators that searched it and a template summary. `null` in `fungi_bgc_consolidated.json`, which BGC Annotate never writes; the server's merge sets it from `bgc_annotate/bgc_annotate.json`. |

---

## 4. Sub-Entity: `MobilomeContext`

The BGC's mobilome context. FunSuite runs starfish on one genome per sample (T30), and starfish delimits a Starship by aligning its flanks against the same site left empty in *another* genome (`starfish insert` skips the captain's own genome, `main/insert:1455-1458`, clone `37a0544`). A single-genome run therefore has no elements, boundaries, direct repeats, TIRs, cargo lists, naves or haplotypes (decision 7, `docs/remediation/README.md`).

- **No element fields.** A Starship element call (an element id, its captain, its boundaries, its distance to the BGC) needs at least two genomes, so a single-genome run delimits no element and `MobilomeContext` has no field for one. T90 removed the element-linking code, its distance setting and the report's always-empty element list: nothing in FunSuite reads or writes a Starship element record. T127 removed the five element fields that stayed behind as constants (they were always unlinked, `null` or `-1`), with their TSV columns, their GFF3 attribute and the GenBank branch that could never run.
- **Old reports still load.** A report written before T127 carries those five constant keys inside every `mobilome` object (named in [the T127 card](remediation/tasks/T127-remove-always-empty-mobilome-element-fields.md)), and one written before T90 carries the removed top-level element list. `MobilomeContext` ignores unknown keys, so both load unchanged (`ConsolidatedSampleReport.model_validate`, the web, Chemical Structure, Chemical Classification and Bioactivity & Properties); a report written back no longer has them. The web reads none of them (T78, T83, T127).
- **`nearest_captain` is the only field.** It gives the distance and side from the BGC to the nearest starfish candidate captain on the same contig that lies within a configurable distance (`captain_max_distance_bp`, default 1000 bp, inclusive), and whether that captain is oriented like the BGC's first gene (§4.A). It is a FunSuite heuristic (`funsuite-heuristic:captain-proximity`), with no "linked" verdict, because the element's extent is unknown: no upstream rule gives a distance (`starfish insert` accepts elements from 15 kb to 800 kb by default, `--length 15000-800000`, but needs a second genome to place one), so the threshold is the user's choice (2026-10-06), not an upstream value. Before T192 there was no cutoff: every BGC showed its nearest captain at any distance (hundreds of kb on the demo genome).

| Field | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `nearest_captain` | `CaptainProximity \| null` | No | Nearest starfish candidate captain on the BGC's own contig that lies within `metadata.captain_max_distance_bp` (§4.A). `null` when starfish did not run, found no captain on that contig, or none lies within the threshold (the report's `starfish_captains` still lists them all). The TSV, GFF3 and GenBank exports carry its recorded facts (§4.C). |

`MobilomeContext` in `web/src/types/bgc.ts` declares exactly these fields. T78 removed the TypeScript-only `captain_family`, `tsd_sequence`, `hgt_confidence` and `cargo_genes`, which no producer emitted; the family of the nearest captain is `nearest_captain.captain_family`.

In the web, `starfish_captains` is shown as "Candidate captain (starfish Gene Finder)" (dashboard KPI tile and panel by captain family, Track 2 of the visualizer, the BGC inspector's starfish Mobilome tab), `nearest_captain` (the inspector, Track 2 and the "Nearest candidate captain" column of the dashboard top hits and the BGC Explorer table, where it is the third column since T193) shows the distance, the side and the orientation against the BGC's first gene (T193). The orientation is one chip with its own words and arrows, by what the record holds: `same` ("Oriented like first gene") is the one drawn apart, a filled high-contrast chip (and, on Track 2, an outline on the captain's marker, named in its label, its accessible name and the legend), `opposite` ("Oriented against first gene") and `undetermined` ("Orientation undetermined": the first gene's strand is not recorded, or the BGC has no gene record, and the view says which) are outlined neutral chips, and a record written before T192 (`captain_strand` `null` or absent) shows "Orientation not recorded", never `undetermined` and never `same`; a `same` or `opposite` whose two recorded strands disagree is shown as `undetermined`. The side stays its own fact ("3′ of captain": downstream, where starfish expects cargo). The first gene's locus tag in the Mobilome tab opens it in the gene panel. The badge says "FunSuite heuristic: distance and orientation", or "distance only" for a record that does not record the orientation; the Mobilome tab adds that a captain oriented like the first gene is more consistent with the BGC being cargo of a Starship if one existed, on one genome, "not a Starship call and not a probability". A BGC with no captain within `metadata.captain_max_distance_bp` says so with the number ("No candidate captain within 1,000 bp of this BGC (3 candidate captains on contig NC_007199.1, all farther)"; the words come from the report's threshold and the captains' contigs, no distance is computed in the browser), a report with no threshold (written before T192) says it records none, and the BGC page shows the threshold with the command that changes it (`funsuite consolidate --captain-max-distance-bp`; the web app runs the default). The words are `web/src/utils/captainOrientation.ts`, tested by `web/src/tests/captainOrientation.test.mjs`. Every element-level value (boundaries, DR/TIR, target site, cargo, navis, haplotype) shows one empty state: "Not computed. starfish delimits Starship elements by finding the same site empty in another genome; FunSuite analyses one genome."

### A. Sub-Entity: `CaptainProximity`

The nearest candidate captain of a BGC, within a distance threshold, and the captain's orientation against the BGC's first gene, computed by `nearest_captain_proximity` (`consolidation/consolidator.py`) over the consensus span `[max_start, max_end]` and the BGC's consolidated `genes`.

- **A threshold is a filter.** Only captains on the BGC's scaffold whose `distance_bp` is at most `captain_max_distance_bp` count; the boundary is inclusive (a captain exactly at the threshold is kept, and `0` keeps only the captains that overlap or touch the BGC). Default **1000 bp** (`TOOL_DEFAULTS["consolidation"]["captain_max_distance_bp"]`), set by `funsuite consolidate --captain-max-distance-bp BP`, `funsuite bgc-mining --captain-max-distance-bp BP` and `consolidation.captain_max_distance_bp` in `config/config.yaml`; the web job takes no threshold (decision 21) and runs the default. The value in force is written to `metadata.captain_max_distance_bp` of the report (and, for a web job, to `metadata.parameters.bgc_mining.consolidation.captain_max_distance_bp`, §1.C). A value larger than the contig reports the nearest captain at any distance, as before T192. Among the captains within it, ties go to an overlapping captain, then to the lower start, end and gene ID.
- **The reference is the BGC's first gene, not its strand.** The first gene is the one the captain meets first walking from the captain into the BGC: the consolidated gene of the BGC nearest the captain by the gap measure of `distance_bp` (`0` when they overlap or touch), ties to the lower start, then the locus tag (`first_bgc_gene`, the one place this reading lives). For a captain left of the BGC that is the BGC's lowest-start gene, for a captain right of it the gene that ends last. **Which genes are searched (decided by the user on 2026-10-07, T196, option A).** The BGC's genes are every CDS of the assembly that overlaps the consensus span `[max_start, max_end]` (`ConsensusMerger._consolidate_genes`), whatever the tools said about it, and the consensus span is the union of the tools' predictions, so the first gene read from the span's edge can be an unclaimed flanking gene: a CDS that no tool lists as a member or core gene of the BGC. That is the user's choice and not a bug; reading only the genes some tool lists would change the first gene of 4 of the 10 demo BGC / captain pairs and flip the relation on each of them. The captain's own gene (its locus tag, or the very same coordinates) is never the first gene. `strand_relation` is `same` when the captain and the first gene are on one strand, `opposite` when not, and `undetermined` when the BGC has no gene record, has no gene but the captain's own, or the first gene's strand is not recorded (`0`, T176 / T183: never read as forward). It is recorded beside `bgc_side`, not combined with it: `3prime` is where starfish expects cargo, orientation is a separate fact. A captain oriented like the first gene is more consistent with the BGC being the element's cargo if one existed (the user's criterion); it is a FunSuite heuristic on one genome, not a Starship call and not a probability.
- **Old reports.** A record written before T192 has none of the four orientation fields. It loads (`extra="ignore"`, the defaults below) and is never read as oriented the same. `captain_strand` is `null` only in a record written before T192 (every record the backend writes now has `1` or `-1`), so a record whose orientation is *not recorded* is told from one whose orientation is `undetermined` by `captain_strand` alone, even after an older report was loaded and written back with the defaults.

| Field | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `gene_id` | `string` | Yes | `gene_id` of the nearest record in `starfish_captains`. |
| `captain_family` | `string \| null` | No | That captain's `captain_family`, copied verbatim (upstream `YRsuperfams.p1-512.hmm` profile name), or `null`. |
| `contig` | `string` | Yes | Contig of the captain, always equal to the BGC's `scaffold` (both are record ids of the assembly, T107). |
| `distance_bp` | `integer` | Yes | `0` when the BGC and the captain overlap. Otherwise the number of bases between the two 1-based inclusive intervals: `max(starts) - min(ends) - 1`, so adjacent intervals give `0`. At most `metadata.captain_max_distance_bp`. |
| `bgc_side` | `string` | Yes | `overlaps`, `3prime` or `5prime`, relative to the captain's strand. `3prime` means downstream of the captain: higher coordinates for a `+1` captain, lower for a `-1` one. The starfish README defines the element architecture as "a 'captain' gene with zero or more 'cargo' genes downstream of its 3' end" (clone `37a0544`, `README.md:16`), so `3prime` is where cargo would lie *if* an element existed. It is not a claim that one does. |
| `captain_strand` | `integer \| null` | No | The captain's own strand (`StarfishCaptain.strand`): `1` or `-1`. `captain_strand` is `null` only in a record written before T192 (see Old reports above). |
| `first_gene_id` | `string \| null` | No | Locus tag of the BGC's first gene as this captain meets it (`GeneFeature.locus_tag` in the BGC's `genes`). `null` when the BGC has no gene record (no genome in the run) or no gene but the captain's own. |
| `first_gene_strand` | `integer \| null` | No | That gene's strand, `1` or `-1`; `null` when there is no first gene or its strand is not recorded (`0`). |
| `strand_relation` | `string` | No | `same`, `opposite` or `undetermined` (above); `undetermined` is also the default of a record without the field. |
| `method` | `string` | Yes | Always `funsuite-heuristic:captain-proximity`. |

### B. Sub-Entity: `StarfishCaptain`

One candidate Starship captain, as T31's parser reads it from the single-genome starfish run (`StarfishParser.parse_candidate_captains()`, `consolidation/parsers/starfish.py`; the parser's `RawStarfishCaptain` has the same fields). It is one `tyr` row of the `sketch` BED: a tyrosine-recombinase gene that metaeuk predicted and the starfish YR profiles confirmed. It is not an element. Coordinates are 1-based inclusive: the `sketch` BED copies the GFF columns, unlike UCSC BED.

| Field | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `tool_name` | `string` | Yes | Always `starfish`. |
| `gene_id` | `string` | Yes | The input gene model the captain was lifted over to (e.g. `AFUA_6G09300`), or metaeuk's name without the genomeID prefix (e.g. `tyr11`). |
| `contig` | `string` | Yes | Contig of the input assembly, mapped back from starfish's ID. |
| `start` | `integer` | Yes | 1-based start of the captain gene. |
| `end` | `integer` | Yes | 1-based end ($end \ge start$). |
| `strand` | `integer` | Yes | `1` or `-1`. |
| `neighbourhood_id` | `string` | Yes | `sketch` neighbourhood without the genomeID prefix (e.g. `s00001`). |
| `neighbourhood_start` | `integer` | Yes | Lowest start of the neighbourhood's BED rows. This is a `sketch` neighbourhood span, not element boundaries. |
| `neighbourhood_end` | `integer` | Yes | Highest end of the neighbourhood's BED rows. |
| `gene_origin` | `string` | Yes | `predicted` (a new metaeuk gene) or `existing` (an input gene model it overlaps). |
| `captain_family` | `string \| null` | No | Profile name of the best `YRsuperfams.p1-512.hmm` hit, verbatim, chosen by the upstream tutorial's pipeline (lowest full-sequence E-value). `null` without a hit at E ≤ 0.001. |
| `family_evalue` | `number \| null` | No | Full-sequence E-value of that hit. |
| `family_bitscore` | `number \| null` | No | Full-sequence bit score of that hit. |
| `method` | `string` | Yes | `upstream:starfish@<version>` from the run manifest (e.g. `upstream:starfish@1.1.0`). |
| `boundaries` | `null` | Yes | **Always `null`**: a single-genome run delimits no element. |
| `boundary_method` | `string` | Yes | Always `not_computed`. |
| `scope` | `string` | Yes | Always `single-genome`. |

### C. Captain Facts in the Exports: `fungi_bgc_consolidated.tsv`, `.gff3` and `.gbk` (T195)

The user decided on 2026-10-07 that the three flat exports carry what a BGC's `mobilome.nearest_captain` records, so a BGC can be sorted and filtered ("a captain within the threshold, oriented like the first gene") in a spreadsheet, in R or in a genome browser without parsing the JSON. The names are the same in all three: the TSV column, the attribute of the BGC's `gene_cluster` line in the GFF3, and the qualifier of the BGC's `region` feature in the GenBank. The values are what `CaptainProximity` holds, as text, and nothing more: no export computes, rounds or infers one. They come from the FunSuite heuristic `funsuite-heuristic:captain-proximity`: a distance and an orientation, never a Starship link and never "Starship-linked" (§4).

| Name | Value | Empty (TSV) or absent (GFF3, GenBank) when |
| :--- | :--- | :--- |
| `nearest_captain` | `CaptainProximity.gene_id` | the BGC has no captain within `metadata.captain_max_distance_bp` (the default 1000 bp leaves none on the demo genome) |
| `captain_distance_bp` | `distance_bp` as an integer; `0` is a real overlap, never a placeholder | no captain |
| `captain_side` | `bgc_side`: `overlaps`, `3prime` or `5prime` | no captain |
| `captain_strand_relation` | `strand_relation`: `same`, `opposite` or `undetermined` | no captain, or a record written before T192 (`captain_strand` is `null`: its default `undetermined` is not a recorded orientation, as in the web) |
| `captain_first_gene` | `first_gene_id`, the locus tag of the BGC's first gene as that captain meets it | no captain, or no first gene (the BGC has no gene record, or none but the captain's own) |

- **TSV.** The five columns are appended AFTER the original 17 (`consolidated_id` ... `funbgcs_similar_bgc`), as columns 18 to 22 in the order of the table, so a reader that takes columns by position does not shift (the 17 are byte-identical to the ones written before T195, which is the check made on the demo samples). A BGC without a captain has empty cells, not `0`, `None` or `NA` (the older columns write `None` for a missing text; these do not). The threshold is not a column: it is `metadata.captain_max_distance_bp` of the JSON.
- **GFF3.** The attributes are appended to the `gene_cluster` line after `funbgcs_similar_bgc`, as `key=value` pairs, only for a BGC that has a captain. A captain is not an element (T127), so there is no new feature line. The values are percent-escaped as the GFF3 specification asks (`gff3_attribute_value` in `consolidation/etl.py`: the tab, newline, carriage return and other control characters, `%`, `;`, `=`, `&` and `,`); a captain ID such as `AFUA_6G09300` or `tyr1` is written as it is. The attributes written before T195 are not escaped, and the way they are written is unchanged.
- **GenBank.** The qualifiers are written on the `region` feature (after `gcf_id`), as quoted text (`/captain_distance_bp="56506"`), only for a BGC that has a captain; no feature is added. `captain_strand_relation` has 23 characters, past the 20 that the INSDC Feature Table Definition allows a qualifier name (the other four have 12 to 19). Biopython writes it and reads it back unchanged, and antiSMASH's own region files carry names of 24 and 25 characters (`candidate_cluster_number`, `candidate_cluster_numbers`, as in `tests/fixtures/antismash`), so the one name was kept in all three exports rather than renamed for the GenBank alone. The file is not an INSDC submission: its `region` and `cand_cluster` features follow antiSMASH's convention and are not INSDC feature keys either. Biopython wraps a qualifier value of more than about 38 unbroken characters and a reader joins the lines with a blank: a captain ID that long would read back with a trailing blank (the same happens to `/standard_name` of a scaffold with a long name; none of the IDs seen here is that long: `AFUA_6G09300`, `tyr1`).
- **Older reports.** The exports are written by `funsuite consolidate` (and by `bgc-mining`, the Snakemake rule and the web job), from the report it has just built; the files of a report written before T195 do not have the columns until the sample is consolidated again. A report written before T192 has no orientation, so its exports leave `captain_strand_relation` and `captain_first_gene` empty (absent) and say nothing of the strands.

---

## 5. Sub-Entity: `MibigHit`

A match against the MIBiG reference database. Since T134 the accession is always a MIBiG one. A record comes from one of two producers, and the `method` field says which:

- **antiSMASH KnownClusterBlast**, carried through by `consolidation/parsers/antismash.py` and labelled `upstream:antiSMASH@<version>` from the version antiSMASH writes into its own JSON. Every field is antiSMASH's serialised value (`RegionResult.to_json`, `antismash/modules/clusterblast/results.py`) except `score`, which antiSMASH does not serialise and FunSuite rebuilds with antiSMASH's own formula.
- **FunSuite MIBiG DIAMOND search** (`src/funsuite_bgc_np/mibig_blast.py`, `method: upstream:antismash-kcb-algorithm@8.0.4`), for candidate BGCs whose tool left no MIBiG hit. The real DIAMOND blastp runs with antiSMASH's options against antiSMASH's KnownClusterBlast database, and the hits are ranked with antiSMASH 8.0.4's KnownClusterBlast scoring, ported line by line from `antismash/modules/clusterblast/core.py` (Blin et al., *Nucleic Acids Research*, 2025, DOI 10.1093/nar/gkaf334). The fields are the same as antiSMASH's, and on the same hits the values are equal: `tests/test_mibig_blast.py` checks this against antiSMASH's recorded ranking of a real region and against antiSMASH's own functions. That includes the reference gene's position of every scored pair (T164), compared with the `subject` start, end and strand antiSMASH recorded for it. The query-side core genes are the tool's own `core_genes`.
- **Not a producer: FunBGCeX.** Its "Similar BGC" is an entry of the FunBGCs database, not a MIBiG cluster, and is kept in `funbgcs_similar_bgc` ([§5.A](#a-sub-entity-funbgcssimilarbgc-consolidatedbgcfunbgcs_similar_bgc)). Before T134 the parser stored it here as `mibig_top_hit` (labelled `upstream:funbgcex@<version>`), which made the MIBiG search skip the BGC (43 of the 57 FunBGCeX BGCs of Af293) and made a FunBGCs entry look like a MIBiG hit; reports written then still load with it in this field.

| Field | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `accession` | `string` | Yes | MIBiG reference cluster accession with its version (e.g., `BGC0002162.3`). |
| `cluster_label` | `string` | No | KnownClusterBlast reference cluster label (`c1`); `accession` + `_` + `cluster_label` names the reference in `clusters.txt`. |
| `description` | `string` | Yes | Compound or secondary metabolite name (e.g., `gliotoxin`, `penicillin`). |
| `compound` | `string` | No | Copy of `description`. |
| `cluster_type` | `string` | No | MIBiG biosynthetic class as the KnownClusterBlast database writes it: the fourth column of its `clusters.txt` (e.g., `PKS`, `NRPS:Type I`, `NRPS:Type I+PKS`, `terpene`, `ribosomal:RiPP`, `ribosomal:RiPP:Lanthipeptide`, `saccharide`, `other:other`). Absent on the FunBGCs entry that a report written before T134 may hold in `mibig_top_hit` (`allBGCs.csv` carries no reference class). Chemical Classification copies it into `ChemicalClassification.mibig_chemical_class`. |
| `similarity` | `integer \| float \| null` | No | KnownClusterBlast similarity: $\lfloor 100 \times N_{\text{ref hit}} / N_{\text{tags}} \rfloor$, where $N_{\text{ref hit}}$ counts the reference genes any query gene hits and $N_{\text{tags}}$ is the length of the reference's `clusters.txt` tag (locus tag) list. |
| `score` | `integer` | No | KnownClusterBlast score, the first ranking key: `hits + core_bonus + core_gene_hits + synteny_score`. |
| `hits` | `integer` | No | Query genes with at least one scored hit in the reference. A reference is ranked only with more than one hit on two different reference genes, unless it holds a single protein. |
| `core_gene_hits` | `integer` | No | Query core genes among `hits`. |
| `core_bonus` | `integer` | No | `3` when `core_gene_hits > 0`, else `0`. |
| `synteny_score` | `integer` | No | Consecutive scored pairs whose query and reference positions step by the same distance (< 2), plus one more for each such pair involving a core gene. |
| `blast_score` | `float` | No | Sum of the rounded DIAMOND bit scores of the scored pairs; the second ranking key. |
| `synteny_genes` | `list[object]` | No | The query/reference gene pairs KnownClusterBlast scored, in scoring order: `source_locus` (query CDS), `target_locus` (reference locus tag), `identity` (DIAMOND percent identity, rounded to an integer) and, since T164, the reference gene's position as upstream gives it: `target_start` and `target_end` (`integer \| null`, the first and last base of the gene, **1-based inclusive, in the reference cluster's own frame**: the KnownClusterBlast database rebases each reference cluster so that its first gene starts at 1, verified against the MIBiG GenBank of BGC0002162.3 where `NFIA_055490` is `complement(<7013..>8841)` and `1-1829\|-` in the database; they are not MIBiG record coordinates and not comparable with the query gene's position on the scaffold; an intron-containing gene is one span) and `target_strand` (`1` or `-1`, or `null`; upstream's `+` / `-`, converted once by the producers). antiSMASH's JSON gives them as `pairings[].subject.start/end/strand` (`antismash.modules.clusterblast`, `Subject`) and the DIAMOND subject id as `<accession>\|<label>\|<start>-<end>\|<strand>\|...` (`mibig_blast.parse_kcb_subject`); both producers build a pair with `mibig_blast.kcb_pair_record`, so the two give the same record. A `null` means upstream gave none; nothing is derived. A report written before T164 has no `target_*` field on any pair. The web's MIBiG Synteny tab draws the matched reference genes at those positions, on a scale of their own, only when **every** pair of the hit has a complete position (a start and an end with `1 <= start <= end` and a strand of `1` or `-1`), and says that only the matched genes are drawn and that the query and reference scales differ; otherwise (an older report, or a hit with only some positions) it draws the pairs as a ladder in scoring order, not to scale. It ties a pair to a gene of the BGC by `source_locus` = the gene's `locus_tag` only, and lists a pair whose `source_locus` is not a gene of the BGC as such (T159). The reference genes that no query gene matched are not recorded. |
| `data_version` | `string \| null` | No | KnownClusterBlast database version (the `knownclusterblast/<version>` directory, e.g. `4.0`). |
| `method` | `string \| null` | No | Provenance label, see [§0](#0-provenance-the-method-field): `upstream:antiSMASH@<version>` or `upstream:antismash-kcb-algorithm@8.0.4`. |

A hit counts only if DIAMOND's percent identity, rounded to an integer, is above 45 and the alignment covers more than 40 % of the query protein; of several rows for one query/reference-gene pair, only the first DIAMOND reports is used.

**Novelty.** A BGC is a *novel candidate* when its `mibig_top_hit` is `null`: neither antiSMASH's KnownClusterBlast nor FunSuite's MIBiG search matched it to a MIBiG cluster. A FunBGCs entry (`funbgcs_similar_bgc`) does not count (T134): a BGC with only that entry is a novel candidate, and the web views show the entry beside the label. Before T134 the entry sat in `mibig_top_hit` and made those BGCs "known" (and unsearched); an old report's FunBGCs-shaped `mibig_top_hit` is read as the FunBGCs entry it is, so it counts as no MIBiG hit either. No similarity threshold applies; a hit counts whatever its score, because each producer already applied its own acceptance rules and FunSuite configures no threshold of its own. This is the only novelty definition: every web view that counts or labels novelty (dashboard KPI, top-hits table, BGC explorer, GCF network) reads it from `web/src/utils/novelty.ts` (T64). A score threshold, if one is ever wanted, has to come from `config/config.yaml` through the API.

**Legacy fields.** Records written before T41 by the retired FunSuite gene-overlap heuristic (`method: funsuite-heuristic:mibig-synteny`) carry `funsuite_synteny_score`, `funsuite_jaccard_score`, `funsuite_ranking_score`, `query_coverage`, `reference_coverage`, `matched_genes_count`, `matched_mibig_count`, `total_query_genes`, `total_mibig_genes`, `matched_genes`, `bitscore` and `evalue` instead of the KnownClusterBlast fields. They are no longer produced and still load; `funsuite_synteny_score` is never a KnownClusterBlast similarity, so consumers read the comparable percentage through `mibigHitScore()` (`web/src/utils/mibigScore.ts`) and never mix the two.

### A. Sub-Entity: `FunbgcsSimilarBgc` (`ConsolidatedBGC.funbgcs_similar_bgc`)

FunBGCeX's own "Similar BGC" of one BGC (T134): the three `allBGCs.csv` columns `Similar BGC`, `Metabolite from similar BGC` and `Similarity score`, unchanged, written by `consolidation/parsers/funbgcex.py`. The accession is an entry of the **FunBGCs database** FunBGCeX ships (`FBGC#####` for a cluster, `FPROT#####` for a protein; FunBGCeX's HTML report links each one to `http://staffweb1.cityu.edu.hk/ymatsuda/funbgcs/funbgcs/<id>.html`), **not a MIBiG accession**, so it never enters `mibig_top_hit` and never makes the MIBiG search skip the BGC. When several FunBGCeX predictions merge into one BGC, the merger keeps the entry with the highest `similarity`. The raw columns also stay in the FunBGCeX `ToolEvidence.metadata` (`similar_bgc`, `metabolite`, `similarity_score`).

| Field | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `accession` | `string` | Yes | FunBGCs entry id, as FunBGCeX wrote it (`FBGC00058`, `FPROT00001`). |
| `description` | `string` | No | `Metabolite from similar BGC` (`""` when FunBGCeX wrote `-`). |
| `similarity` | `float \| null` | No | FunBGCeX's `Similarity score`: the average percent identity of the genes hit times the fraction of the entry's genes hit (`SimilarBGCfinder.py`), rounded to one decimal; `null` when the column is not a number. It is not a KnownClusterBlast similarity and is never compared with one. |
| `method` | `string \| null` | No | Provenance label, see [§0](#0-provenance-the-method-field): `upstream:funbgcex@<version>` from `results/<sample>/funbgcex/funbgcex_manifest.json` (`upstream:funbgcex@1.0.1`; `upstream:funbgcex@unknown` without a manifest). |

**Reports written before T134** have no `funbgcs_similar_bgc` key and hold the entry in `mibig_top_hit` (`{accession: "FBGC#####", description, similarity, method: "upstream:funbgcex@<version>"}`). They load unchanged and are **not rewritten**: nothing moves the entry into the new field. Consumers recognise it by its accession (`FBGC\d+` or `FPROT\d+`; a MIBiG accession is `BGC#######.<version>`): the web app (`utils/funbgcs.ts`: `mibigHitOf`, `funbgcsEntryOf`) shows it as a FunBGCs entry, never as a MIBiG hit or link, and counts the BGC as having no MIBiG hit; Chemical Classification (`mibig_class_of_hit`) gives it no class and says what it is. Consolidating the sample again (`funsuite consolidate`) writes the entry into its own field and lets the MIBiG search cover the BGC.

The consolidated exports carry it apart from the MIBiG hit: the TSV column `funbgcs_similar_bgc` (`accession: description`, `None` without one), the GFF3 attribute `funbgcs_similar_bgc=<accession>` and the `/funbgcs_similar_bgc` qualifier of the `region` feature in the GenBank file.

---

## 6. Sub-Entity: `ToolEvidence`

Maintains lossless provenance under the suite's Zero Data Loss policy.

| Field | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `tool_name` | `string` | Yes | Name of the originating detection tool (e.g., `antiSMASH_8`, `f-BGM`, `CASSIS`, `starfish`). |
| `original_id` | `string` | Yes | Identifier assigned by the native tool (e.g., `region001`, `BGC_04`). |
| `raw_class` | `string` | Yes | Unmodified product classification assigned by the tool. |
| `start` | `integer` | Yes | 1-based start coordinate predicted by this tool. |
| `end` | `integer` | Yes | 1-based end coordinate predicted by this tool. |
| `score` | `float \| null` | No | The one number the producing tool itself recorded, and **what it is depends on the tool** (T125): f-BGM's is its `confidence_score (mean)`, the mean over the cluster's genes of the model's per-gene score, between $0.0$ and $1.0$; icsBGC's is the `anchor_score` of its PF05141 anchor hit, `pyhmmer`'s `Hit.score` (the bit score of the whole sequence after null2 correction), which is unbounded, not a probability and scores the anchor gene, not the locus. `null` for every other tool: antiSMASH, FunBGCeX and CoreFinder (labels only) record none, CASSIS's motif score is a MEME E-value kept in `metadata.motif_scores`, and SMIPS records none. The web shows each value under the caption of its own tool (`web/src/utils/toolScores.ts`, kept in step with the parsers by `web/src/tests/dataIngestion.test.mjs`): a value is never labelled a "confidence" unless the producer recorded one, values of different tools are neither compared, sorted nor coloured on one scale, and a `null` reads "none recorded". |
| `method` | `string \| null` | No | Provenance label, see [§0](#0-provenance-the-method-field). Provenance of this prediction (`upstream:<tool>@<version>` when the named tool really ran; `funsuite-heuristic:<name>` otherwise). f-BGM evidence carries `upstream:f-bgm@<commit of the third_party/fbgm/source clone>` (pinned `1d5430b`) read from `results/<sample>/fbgm/fbgm_manifest.json`; FunBGCeX evidence carries `upstream:funbgcex@<version of the installed package>` (pinned `1.0.1`) read from `results/<sample>/funbgcex/funbgcex_manifest.json`, `unknown` without a manifest or for a user-supplied script; CoreFinder evidence carries `upstream:bgc-finder@<commit of the BGC-Finder checkout>` copied from `<sample>_corefinder_summary.json` (whose `model_revision` / `esm_revision` pin the checkpoint and embedder); CASSIS evidence carries `upstream:cassis@<commit of the third_party/cassis clone>` read from `<sample>_cassis_runs.json`; `icsbgc` evidence carries the same `upstream:cassis@<commit>` label when `cassis.pl` delimited the locus (T36) and the anchor scan's `upstream:pyhmmer-PF05141@<pyhmmer version>` when the locus is the anchor CDS alone. A gene's `origins` (§3) carry the method of the record they came from (T269). |
| `metadata` | `dict[string, any]` | No | Tool-specific metadata, core gene lists, and blast hits. CASSIS evidence keeps every column of the upstream files: `anchor`, `cluster`, `result_dir` (`<first>_to_<last>`), `first_gene`, `last_gene`, `first_promoter`, `last_promoter`, `promoter_count`, `upstream_border_motif`, `downstream_border_motif`, `motif_scores` (MEME E-value per border motif), `motif_score_type`, `binding_sites_per_promoter` (per border motif, the `bs_per_promoter_fimo.csv` rows of the cluster's promoters: `promoter`, `promoter_id`, `binding_sites`, `lowest_p_value`), `predictions_total`, `predictions` (every row of `<anchor>_all_predictions.csv`: `motif`, `motif_score`, `first_promoter`, `last_promoter`, `first_gene`, `last_gene`, `length`), plus `parameters`, `tool_version` and `citation` from the run manifest (free-form, no schema: `tool_version` has `cassis_commit` / `smips_commit` / `interproscan_commit` and, beside each, `cassis_commit_error` / `smips_commit_error` / `interproscan_commit_error`, `null` when the commit was read and else the reason it is `null`; runs older than T139 lack the `*_commit_error` entries; a CASSIS manifest also has `perl`, `meme` and, since T257, `fimo`, the versions those programs printed, and `meme_supported`, the one MEME Suite the pre-flight accepts: `4.11.2` since T257, `4.12.0` before). `icsbgc` evidence keeps `anchor_method`, `anchor_evalue`, `boundary_method`, `boundary_start_gene` / `boundary_end_gene` (upstream's first / last gene), `boundary_motif` and `boundary_motif_score` (the MEME E-value of the first-row motif, `boundary_motif_score_type`), `cassis_predictions` (rows of `<anchor>_all_predictions.csv`), `boundary_rule` (the Fungal_ICSBGCs first-row rule, `null` when not delimited), `boundary_note` (why a locus stayed anchor-only, else `null`), `co_anchor_locus_tags` and `gene_count`. Since T260 (decision 35) an ICS anchor that is a core gene of the sample's antiSMASH run with `--cassis` is not given to `cassis.pl`: its locus has `boundary_method` (and the record's `method`) `upstream:antismash-cassis@<antiSMASH version>`, `boundary_start_gene` / `boundary_end_gene` antiSMASH's `gene_left` / `gene_right` of the CASSIS prediction for the anchor that antiSMASH kept in its region (the first kept in antiSMASH's ranking, most abundant first; antiSMASH drops a prediction lying inside a larger one of the same anchor), `boundary_motif` that prediction's `motif_left` (`<left>/<right>` when the two differ), `boundary_motif_score` its `motif_score` (the sum of the two border motifs' MEME E-values, so `boundary_motif_score_type` says so), `cassis_predictions` the number of antiSMASH predictions for the anchor, `boundary_rule` the antiSMASH rule (`BOUNDARY_RULE_ANTISMASH`) and `boundary_note` the sentence that the borders come from antiSMASH's CASSIS and deviate from Fungal_ICSBGCs (a locus antiSMASH's CASSIS predicted nothing for stays anchor-only, `boundary_note` saying so). |

`start` / `end` are always 1-based inclusive, whatever the tool's own convention. antiSMASH
is the notable conversion: its JSON `areas[].start` and its region GenBank `Orig. start` are
0-based inclusive and the matching ends are exclusive, so
`consolidation/parsers/antismash.py` stores `start + 1 .. end`
(see [`docs/bgc_mining.md` §2.1](bgc_mining.md#21-initial-bgc-mining-tools-candidate-cluster-detection)).

---

## 7. Chemical Structure Entities

Chemical Structure gives each core enzyme of a biosynthetic gene cluster a **structure route** from the files BGC Mining already wrote, rolls the routes up to the BGC, and **the locus route decides which engines run** (T233; `docs/chemical_structure.md` §2): RAIChU assembles a structure only for a collinear NRPS that passed gates G1 to G6 (`A_ASSEMBLE`); an NRPS-like enzyme or a fungal RiPP precursor reports building blocks or core-peptide candidates and **no SMILES** (`A_PARTIAL`); an iterative or hybrid PKS, a terpene synthase and the other routes run no engine, except that the NRPS module of a fused PKS-NRPS core has its A-domain calls recorded (T237). `tractability_tier` (`"Tier A"` for `A_ASSEMBLE` and `A_PARTIAL`, `"Bypassed"` for the rest) is a **derived alias** of the locus route, kept until the next minor version (0.2.0), and never set on its own. The T204 rule that bypassed an iterative PKS by the raw class of any tool is **retired as a gate**: the route sends such a core to `B_HOMOLOGY`, and the record keeps `metadata.reason`, `metadata.gate_rule` and `metadata.iterative_pks_evidence`, derived from the route evidence, for the web's bypass note ([§7.G](#g-sub-entity-iterativepksevidence-tierastructurepredictionmetadataiterative_pks_evidence)).

**Partial structures (T113, decision 19).** A module no predictor called keeps RAIChU's `**Unknown**` / `WILDCARD` sentinel, and RAIChU draws a wildcard (dummy) atom, `[*]`, for it, so the SMILES of that BGC (e.g. `OC(=O)C[*]`) is a *fragment*, not a compound. Chemical Structure keeps the fragment visible and flags it (`structure_completeness`, [§7.C](#c-sub-entity-structurecompleteness-tierastructurepredictionstructure_completeness)); BGC-MAP, NPClassifier, ClassyFire, the PIKAChU mass, ADMET-AI and Deep-PK are not run on it, and every record says so under `metadata.withheld[<consumer>]` instead of holding a number. Nothing is scored retroactively: a record without the flag (a report written before T113) is checked against its SMILES by each consumer that would score or send it, and values already written in an older file are left as they are.

**Routing evidence (T227, phase 1a of the structure routing, `docs/chemical_structure_routing.md`).** Every Chemical Structure record also carries `cores`, the evidence of the BGC's core proteins ([§7.H](#h-sub-entity-coreevidence-tierastructurepredictioncores)), and every `a_domains` entry its `predictor_calls` ([§7.O](#o-sub-entity-predictorcall-adomainfeaturepredictor_calls)). Chemical Structure reads them from the files BGC Mining already wrote (the antiSMASH region GenBank and JSON, FunBGCeX's per-protein `<genome>_analysis.csv`, f-BGM's `putative_core_enzyme`) and runs no tool to get them. They are **evidence** (the input of the route, T228); Chemical Classification and Bioactivity & Properties and the exports ignore them, and since T236 the web lists the cores with their route and reasons on the BGC page's Chemical Structure tab (one helper, `web/src/utils/structureRoute.ts`, reads the record; `docs/chemical_structure.md` §2.3). A report written before T227 has neither: it loads unchanged (`cores` is `null`, `predictor_calls` is `[]`).

**Structure routing (T228 computes it, T233 acts on it).** From the evidence of `cores`, Chemical Structure computes a **route** for every core protein and one for the BGC and records them: `structure_route`, `route_reasons`, `mixed_locus`, `tailoring_modelled` and `route_method` on the record ([§7.B](#b-sub-entity-tierastructureprediction)), the route fields of each core ([§7.H](#h-sub-entity-coreevidence-tierastructurepredictioncores), with [§7.P](#p-sub-entity-routereason-route_reasons-of-a-core-or-a-record) and [§7.Q](#q-sub-entity-routecontribution-coreevidencecontributions)), and `route_counts` and `routing` on the report ([§7.D](#d-top-level-entity-chemicalstructurereport), [§7.R](#r-sub-entity-routingprovenance-chemicalstructurereportrouting)). The six routes are `A_ASSEMBLE`, `A_PARTIAL`, `B_HOMOLOGY`, `B_CLASS`, `REVIEW` and `SKIP` (`docs/chemical_structure_routing.md` §3); the classes come from the user-approved mapping (`docs/chemical_structure_routing_mapping.md`, in code `routing_mapping.py`) and the gates G1 to G6 and the roll-up from the design (§5, §6). The route is FunSuite's reading of the files already on disk (`funsuite-heuristic:structure-routing`), not an upstream tool's output. **Since T233 it decides the engines** (guide §2.2): `a_domains` and the monomer sequence are recorded for an `A_ASSEMBLE` locus (every A and AT domain) and, for an `A_PARTIAL` locus, the A domains of its NRPS-like cores only (each `metadata.low_confidence`, no monomer sequence), and for a `B_HOMOLOGY` locus the A domain(s) of the NRPS module of its fused PKS-NRPS cores only (T237: the same flag, no monomer sequence, nothing else); `predicted_structure_smiles`, its cyclic SMILES, the RAIChU details and SVGs and the BGC-MAP score exist only for an `A_ASSEMBLE` locus; a RiPP's `raichu_details` holds the hunter's core-peptide candidates and no SMILES; the other routes hold none of these; and `structure_source` says whether RAIChU assembled the SMILES. Chemical Classification and Bioactivity & Properties decide what they score from the SMILES alone, so a record without a SMILES is simply not offered to a compound-level tool; since T230 they also carry the route into their records and TSVs and say, in `metadata.withheld`, that the route holds no structure ([§9](#9-chemical-classification-entities), [§10](#10-bioactivity--properties-entities)); since T231 the web reads `structure_route` through one helper (`web/src/utils/structureRoute.ts`) and says it in plain words (Assembled, Partial, Homology analog, Class only, Needs review, Skipped), and reads the alias only for a report that has no `structure_route`, where it keeps the old two words ("Tier A", "Bypassed") and says the route is not recorded. A report written before T228 has none of the route fields: it loads unchanged (`structure_route`, `mixed_locus` and `route_method` are `null`, `route_reasons` `[]`), and a consumer never infers a route from a missing one; a report written before T233 keeps its `tractability_tier`, `status`, SMILES and monomers as stored (nothing is recomputed on load).

**Alternative assemblies (T234, decision D17).** Where the A-domain predictors of an `A_ASSEMBLE` locus **disagree** about a substrate (antiSMASH's consensus, a Stachelhaus-NN match, an external MASPR file give different substrates for one A domain), Chemical Structure keeps the headline structure as it is (`predicted_structure_smiles`, the substrate RAIChU was handed: for an A domain whose predictors agree, byte for byte what it was before T234; where a domain's top call is a substrate RAIChU cannot draw, the first call it can, see the next paragraph; and the only structure BGC-MAP, NP-Classifier, ClassyFire, ADMET-AI and Deep-PK ever see) and, up to the cap of `assembly_cap` (8, a `TOOL_DEFAULTS` constant, no option) assemblies per BGC, also assembles the other combinations with the same RAIChU. They are the record's `structure_alternatives` ([§7.W](#w-sub-entity-structurealternative-tierastructurepredictionstructure_alternatives)), ranked from 2; `alternatives_search` ([§7.U](#u-sub-entity-alternativessearch-tierastructurepredictionalternatives_search)) says which domains disagreed, what options each offers, how many combinations there are, whether the cap was exceeded (`combinatorial_cap_exceeded`: then **no** alternative is assembled and the headline stands alone) and how many were assembled. An alternative is recorded for the reader and offered to no scorer or service (`withheld`); a fragment is kept and flagged (T113). A report written before T234 has neither field and loads with `[]` and `null`.

**The headline uses the first drawable call (T238, decision D19).** For each A domain of the assembly line, when the domain's top call (`a_domains[].predicted_substrate`, the rank 1 call) is a substrate RAIChU has no name for (`RaichuRunner.map_substrate`, the one mapping from a Chemical Structure substrate to RAIChU's, gives `None`: antiSMASH's `4clBza`, `hydrophobic-aliphatic`, ...; RAIChU would draw it as its `**Unknown**` sentinel, a wildcard atom) and another call in `predictor_calls` is one it has a name for, the **headline** assembly takes the **first** such call in `predictor_calls` order and not the top call, per domain, independently. It is FunSuite's choice (`funsuite-heuristic:first-drawable-call`) over a tool's top call, chosen so that more `A_ASSEMBLE` records carry a whole structure, and it is recorded where it acts: the module of `raichu_details.modules` says `substrate_source` `chemical-structure-first-drawable-call` and names the call it set aside (`top_call`), the call it used (`predicted_substrate`, `substrate_tool`, `substrate_method`, `selection_rank`) and why (`selection_reason`); the record's `metadata.first_drawable_calls` lists every such domain; `predicted_monomer_sequence` follows what RAIChU drew. `a_domains` keeps what the predictors called (the top call stays `predicted_substrate`, `rank` 1). The combination with the top call is not lost: it is another combination of the search, option 1 or later of that domain, and a ranked alternative (a fragment, flagged `partial`, never scored). The rule never applies to a domain RAIChU's own region parser already resolved (RAIChU draws it: its mapping of antiSMASH's names is wider than Chemical Structure's), to an `AT` domain, to a domain with no drawable call (it keeps its top call and the sentinel), to a domain with a single predictor's call, or to an alternative assembly's domain whose substrate the search chooses (an alternative asks for the exact call it names). MASPR and an external predictions file are calls like the others: when the MASPR call is rank 1 and drawable nothing changes, and when it is not, the next call in order is used, never one of MASPR's own recorded runner-ups (`alternative_substrates` are not calls). The BGC page says it where the ribbon (the call drawn) and the domain table (the top call) meet, from `metadata.first_drawable_calls` alone (T239, `web/src/utils/firstDrawableCall.ts`): the entry's `method` as the rule's label, its two calls and rank as one sentence, and its `reason` unchanged; an entry that lacks a `domain_id`, a call's `substrate` or `tool`, or whose two calls are one substrate is dropped, and a record without the key is rendered as before.

### A. Sub-Entity: `ADomainFeature`

Represents an isolated catalytic domain (Adenylation / A domain in NRPS, or Acyltransferase / AT domain in PKS) within a tractable collinear assembly line.

| Field | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `domain_id` | `string` | Yes | Unique domain identifier (e.g. `nrpspksdomains_PECM_003099_AMP-binding.1`, `PECM_007225_AT1`). |
| `locus_tag` | `string` | Yes | Parent gene locus tag harboring this catalytic domain. |
| `domain_type` | `string` | Yes | Catalytic domain type: `"A"` (Adenylation) or `"AT"` (Acyltransferase). Default: `"A"`. |
| `gene_name` | `string \| null` | No | Gene symbol if annotated. |
| `start` | `integer` | Yes | 1-based inclusive start of the domain **on the scaffold**, the coordinate system of the whole report (or of the gene, for a domain taken from a gene annotation). For a domain harvested from antiSMASH it is never relative to a region GenBank since T150 (`chemical_structure.md` §4.1); a report written before T150 may hold region-relative numbers there, and `funsuite chemical-structure` rewrites them. |
| `end` | `integer` | Yes | 1-based inclusive end of the domain on the scaffold, as `start`. |
| `strand` | `integer` | Yes | Coding strand orientation ($+1$ or $-1$); `0` is **not recorded** (T176, T183) and is never read as forward. A domain read from antiSMASH's GenBank carries the strand of its `aSDomain` feature, and an `aSDomain` whose location has no single strand (its parts lie on both strands) is refused, not given a strand (`antiSMASH GenBank <file> could not be read (ValueError: aSDomain <id> has no single strand)` among `chemical_structure_warnings`; for a KR/DH/ER or TE/TD domain of the region GenBank, a `region-domains` warning). A domain the antiSMASH JSON calls but whose `aSDomain` is absent from the GenBank has no position either (`start` = `end` = `0`) and takes the strand of its consolidated gene; a domain taken from a BGC Mining domain entry takes it from the gene too, and the gene's own strand is `0` when it is not recorded (T176; `GeneFeature.strand`). The model's default is `0`, so a report written without the field loads as "not recorded" (it used to load as `1`). `collinear_order` puts the domains of a gene none of whose domains has a recorded strand in genomic order, which says nothing of the gene's direction. |
| `sequence` | `string \| null` | No | Amino acid sequence of the domain **as its producer wrote it** (T167): antiSMASH's own `/translation` of the `aSDomain` feature (every one of the 53 of the demo sample carries one), or the `sequence` of a BGC Mining domain entry. It is never cut out of the gene protein from the domain's coordinates: a genomic offset divided by 3 is not a protein position on the minus strand (the N-terminus is at the right end) nor after an intron, and the consolidated gene keeps no exons. A domain with no translation of its own has `sequence = null` and says why in `metadata.sequence_note`: the BGC Mining domain entries of antiSMASH (`sec_met_domain`), FunBGCeX and f-BGM carry no sequence and no position. A Pfam accession of the input file is no domain source since T261 (decision 34: the consolidated gene carries none; until then a `PF00501` or `PF00698` in the input's notes made a domain spanning the gene, with `metadata.source` `Pfam_PF00501` / `Pfam_PF00698`). The whole gene protein is never put here as the domain's sequence; the protein MASPR is given comes from the harvest (`protein`, below) or the consolidated gene. Reports written before T167 may hold, for a record built from a gene annotation, a slice or the whole gene protein; none of the consolidated reports the pipeline produced did, because the consolidated gene keeps no translation (`GeneFeature.annotations` holds none), so the old slice was only reachable from a hand-built gene. |
| `predicted_substrate` | `string \| null` | No | Primary predicted monomer: amino acid (e.g. `Phe`, `Leu`, `Cys`) or polyketide extender (e.g. `Malonyl-CoA`, `Methylmalonyl-CoA`). |
| `confidence` | `float \| null` | No | Prediction confidence or score ($0.0 \le score$); always `null` for MASPR values (upstream returns a ranking, no probability). |
| `signature_code` | `string \| null` | No | 10-residue Stachelhaus code for A domains or 24-residue ATSignature for AT domains. |
| `alternative_substrates` | `list[dict]` | No | Ranked list of alternative substrates with individual scores/probabilities; MASPR entries carry `confidence: null` and their `rank` (2..k) in the upstream ranking. |
| `tool` | `string` | Yes | Single producer of the substrate values: `antiSMASH_NRPSPredictor`, `antiSMASH_PKSPredictor`, `Stachelhaus-NN` (FunSuite heuristic), `MASPR` (upstream predictor run by a local batch driver, T37, T190), `PARAS` / `PARASECT` (T243: only for a domain no other predictor called, with `--paras`; PARAS's call is otherwise one more entry of `predictor_calls`), the `tool` column of an external predictions file (`external_predictions` when absent), or the extractor's name when no producer made a call. Never a co-credit. |
| `method` | `string \| null` | No | Provenance label, see [§0](#0-provenance-the-method-field). `funsuite-heuristic:stachelhaus-nn` when `tool` is `Stachelhaus-NN`; `upstream:maspr@<commit of the third_party/maspr clone>` when `tool` is `MASPR`; `upstream:paras@2.0.2-zenodo-18682178` (or `upstream:parasect@...`) when `tool` is `PARAS` / `PARASECT` (T243); the file's `method` column for external rows that carry one; `not_computed` when `predicted_substrate` / `confidence` are `null` because no producer made a call; `null` for antiSMASH-harvested values (version not recorded yet). |
| `predictor_calls` | `list[PredictorCall]` | No | Every predictor that called this domain (T227, decision D17; PARAS last when asked, T243), the headline's included, in the order the engine prefers them ([§7.O](#o-sub-entity-predictorcall-adomainfeaturepredictor_calls)). `tool`, `method`, `predicted_substrate` and `confidence` above stay the single producer of the domain's headline call and never a co-credit; the headline *structure* may use a later call for this domain (T238, decision D19: the first call RAIChU can draw where the top call is one it cannot), and then says so in `raichu_details.modules[]` and `metadata.first_drawable_calls` of the record, while this field is left as the predictors made it. `[]` for a domain no predictor called and in a report written before T227. |
| `metadata` | `dict[string, any]` | No | Domain metadata including source annotations and consensus calling records. The A domain of an NRPS-like core (route `A_PARTIAL`, decision D12) carries `low_confidence` (`true`) and `low_confidence_reason` (T233): its substrate is a building block of an enzyme with no collinear assembly line, so nothing is assembled from it. So does the A domain of the NRPS module of a fused PKS-NRPS core in a `B_HOMOLOGY` locus (T237; its `A_PARTIAL` contribution): the reason says the substrate is the building block of one module of an enzyme whose polyketide part is not assembled. MASPR calls add `maspr_ranking` (the `k` labels in upstream order), `maspr_smiles` (the top label's SMILES from the upstream `substrate_smiles.py`, `null` when the label is not in that table), `maspr_query` (`gene` when the whole gene protein was sent, `window` when the domain was retried on its own slice of that protein, `domain` when only the antiSMASH feature was available), `maspr_k` and `maspr_flank` (the residues added to the feature, `null` outside `window` mode); a domain MASPR could not call adds `maspr_note` with upstream's own reason, verbatim (reports written before T190 prefix an upstream refusal with the old server's `MASPR server HTTP 500: `; they load unchanged). `sequence_note` (`string`, T167) exists exactly on the records whose `sequence` is `null` because the producer wrote no translation for the domain (it is absent when the record carries its producer's own sequence, and on records written before T167); it names the producer (`antiSMASH`, `FunBGCeX`, `f-BGM`; a record written before T261 may name the Pfam accession of the gene) and is not a failure of the run (the substrate call reads the Stachelhaus code, never the sequence; MASPR records its own `maspr_note` when a retry needed the sequence). A-domain records harvested from antiSMASH also carry `protein`, the parent CDS translation read from the region GenBank, which is the sequence MASPR is given. `stachelhaus_ties` (`list[string]`, T110) exists exactly on the A-domain calls the Stachelhaus-NN matcher made in that run: `[]` when its best substrate is unique, otherwise every substrate that shares the best similarity, each once, in the order of the reference table; the call (`predicted_substrate`) is the first of them (the tie rule is `metadata.stachelhaus_nn.tie_rule` of the report). It is absent on antiSMASH, MASPR and external-file values and on a domain left `not_computed`, and on records written before T110. With `--paras` (T243, opt-in) an A domain of a protein PARAS was asked about carries either `paras_domain` (what upstream said about the domain PARAS's call was joined to: `model`, `protein` (the locus tag), `domain_nr` (counted from the protein's N terminus), `domain_start` / `domain_end` (PARAS's domain, 1-based inclusive residues of the protein), `chemical_structure_start` / `chemical_structure_end` (where this record's own `sequence` lies in the same protein: the join's coordinate check), `signature` (10 residues), `extended_signature` (34) and `substrate_smiles` (upstream's SMILES of the call)) or `paras_note` (why no PARAS call is recorded: PARAS found another number of A domains in the protein than Chemical Structure isolated, a pair does not overlap, a domain whose `sequence` cannot be placed in the protein, or no protein sequence; the same text is a `paras` entry of `chemical_structure_warnings`). Neither key exists without `--paras`. |

**What a BGC offers in place of a structure (T229, phase 1c).** Two more objects sit on every Chemical Structure record that has one, whatever the route: `analog_hit` ([§7.S](#s-sub-entity-analoghit-tierastructurepredictionanalog_hit)), the closest characterised cluster **by name** (the MIBiG KnownClusterBlast top hit and FunBGCeX's Similar BGC: an accession, a compound name and the tool's similarity, never a structure: `funsuite setup` downloads no MIBiG structures, decision D4), and `hint_smiles` ([§7.T](#t-sub-entity-hintsmiles-tierastructurepredictionhint_smiles)), antiSMASH's own core structure of the BGC's region read from its JSON (`modules["antismash.modules.nrps_pks"].region_predictions`), recorded with `collinearity_assumed` `true` and flagged as a fragment when it has a wildcard atom (decision D15). They are separate objects: neither fills `predicted_structure_smiles`, a hint is never scored (BGC-MAP, NP-Classifier, ClassyFire, the PIKAChU mass, ADMET-AI and Deep-PK are never run on it, and each hint says so in its `withheld`), and since T236 the Chemical Structure tab shows the analog hit by name (no structure) and the hint as text, titled "antiSMASH's core structure, assuming collinear assembly: not a prediction", never on the structure canvas; since T245 Chemical Structure also draws each hint with PIKAChU (`svg`, §7.T), which the hint block alone shows, under that title. A report written before T229 has neither: it loads unchanged (`analog_hit` and `hint_smiles` are `[]`).

### B. Sub-Entity: `TierAStructurePrediction`

Represents the overall chemical structure prediction outcome for a single BGC.

| Field | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `bgc_id` | `string` | Yes | Canonical consolidated BGC ID. |
| `consensus_class` | `string` | Yes | Resolved secondary metabolite class from BGC Mining. |
| `tractability_tier` | `string` | Yes | **A derived alias of `structure_route`** (T233; kept until the next minor version, 0.2.0): `"Tier A"` for `A_ASSEMBLE` and `A_PARTIAL`, `"Bypassed"` for every other route and for a route that could not be computed. It is derived in one place (`structure_routing.tractability_tier_for`) and never set on its own. `"Tier A"` no longer means "a structure was tried": an `A_PARTIAL` record is Tier A and holds no SMILES. A report written before T233 keeps the tier it was stored with (the old gate's). **No page compares it since T231**: `web/src/utils/structureRoute.ts` reads it only for a report that has no `structure_route`. |
| `status` | `string` | Yes | Display text, one of three strings that keep their spelling for the alias (T233): `"Eligible - Processed"` (`A_ASSEMBLE`, and an `A_PARTIAL` locus with NRPS-like cores), `"Eligible - RiPP Precursor Assembly"` (an `A_PARTIAL` locus with a fungal RiPP core: the hunter's candidates, no assembled structure despite the word) or `"Bypassed - Non-tractable assembly line"` (every other route). Python compares it with nothing but its own constants (`TractabilityGate.STATUS_*`). |
| `a_domains` | `list[ADomainFeature]` | Yes | Ordered array of catalytic (A and AT) domains isolated from cluster genes. Since T233: every A and AT domain for an `A_ASSEMBLE` locus; the A domains of the NRPS-like cores for an `A_PARTIAL` locus (each with `metadata.low_confidence` `true` and `metadata.low_confidence_reason`); since T237, for a `B_HOMOLOGY` locus, the A domain(s) of the NRPS module of its fused PKS-NRPS cores (a core with an `A_PARTIAL` contribution of part `nrps_module`: same flag, never an AT domain, never an A domain of another protein), `[]` when it has no fused core; `[]` for every other route (the calls gate G5 needed are computed in process and not recorded). |
| `cores` | `list[CoreEvidence] \| null` | No | The routing evidence of the BGC's core proteins (T227; [§7.H](#h-sub-entity-coreevidence-tierastructurepredictioncores)): one entry per protein that antiSMASH, FunBGCeX or f-BGM nominated, on **every** record whatever the gate decided (Tier A, RiPP or Bypassed). `[]` when no routing tool named a core, `null` in a report written before T227 (the evidence was not harvested: a consumer never reads it as "no core"). Each entry also carries its own route fields (T228, [§7.H](#h-sub-entity-coreevidence-tierastructurepredictioncores)). |
| `structure_route` | `string \| null` | No | The structure route of the BGC (T228; since T233 **it decides which engines run**): its cores' routes rolled up in the order `REVIEW` > `B_CLASS` > `B_HOMOLOGY` > `A_PARTIAL` > `A_ASSEMBLE` (decision D5), the tailoring and other non-scaffold cores (DMATS, tailoring prenyltransferase, prenyl diphosphate synthase, primary-metabolism rules) left out while a scaffold-forming core exists; alone they give the locus their own route (`REVIEW` > `B_CLASS` > `SKIP` where several kinds meet), and a BGC with no core at all is `SKIP`. `A_ASSEMBLE` here means a collinear NRPS that passed gates G1 to G6 and is the only locus RAIChU runs for; it does **not** promise a structure (RAIChU may fail or be skipped: `structure_source` is then `none`). In a mixed locus the worst route wins and no engine runs on the `A_ASSEMBLE` cores (decision item 5). `null` in a report written before T228, or when the route could not be computed (a `routing` entry of `chemical_structure_warnings` says why). |
| `route_reasons` | `list[RouteReason]` | No | Why: the reasons of the locus and of every core, each once ([§7.P](#p-sub-entity-routereason-route_reasons-of-a-core-or-a-record)); `[]` in an older report. |
| `mixed_locus` | `boolean \| null` | No | `true` when the scaffold-forming cores' routes differ (T228): demo BGC_007 (two `A_ASSEMBLE` NRPS cores and a terpene synthase, locus `B_CLASS`), demo BGC_009, `Rickiella_edulis` BGC_006 and BGC_014 and `GCF_000585535.1` BGC_014 and BGC_028 on the author's host. The `A_PARTIAL` contribution of a fused PKS-NRPS protein is part of that one core and never makes a locus mixed. `null` in an older report. |
| `tailoring_modelled` | `boolean` | No | Always `false`: no tailoring reaction is declared (T228). |
| `route_method` | `string \| null` | No | `funsuite-heuristic:structure-routing` (see [§0](#0-provenance-the-method-field)); `null` in an older report. |
| `analog_hit` | `list[AnalogHit]` | No | The closest characterised cluster **by name**, one entry per source (T229; [§7.S](#s-sub-entity-analoghit-tierastructurepredictionanalog_hit)): the MIBiG KnownClusterBlast top hit and/or FunBGCeX's Similar BGC, told apart by the accession. On **every** record that has one, whatever the route (23 of the 116 BGCs of the author's host, 17 of the 45 on a `B_*` route). Never a structure, and it never fills `predicted_structure_smiles`. `[]` when the BGC has none and in a report written before T229. |
| `hint_smiles` | `list[HintSmiles]` | No | antiSMASH's own core structure of the BGC's antiSMASH region, one entry per candidate cluster it predicted for it (T229; [§7.T](#t-sub-entity-hintsmiles-tierastructurepredictionhint_smiles)): collinearity assumed, never scored, never shown as predicted; since T245 each carries PIKAChU's drawing of it (`svg`). On every record whose region has a non-empty prediction (33 of the 116 BGCs). It never fills `predicted_structure_smiles`. `[]` when there is none (no region, no JSON, no prediction for the region, or an empty one) and in a report written before T229. |
| `structure_source` | `string \| null` | No | Where `predicted_structure_smiles` came from (T233, decision D4: no homology transfer): `"assembled"` when RAIChU assembled the SMILES the record holds (only an `A_ASSEMBLE` locus), `"none"` otherwise (every other route, and an `A_ASSEMBLE` record whose RAIChU failed or was skipped). `null` in a report written before T233 (the source is not inferred). |
| `structure_alternatives` | `list[StructureAlternative]` | No | The other assemblies of an `A_ASSEMBLE` locus whose A-domain predictors disagree about a substrate (T234, decision D17; [§7.W](#w-sub-entity-structurealternative-tierastructurepredictionstructure_alternatives)): RAIChU's output for each other combination of the options the disagreeing domains offer, ranked from 2 (the headline is rank 1 and is not repeated), at most `assembly_cap` - 1 of them. `[]` when the predictors agree on every A domain, when the combinations exceed the cap (none is assembled), on every other route, with `--skip-raichu`, `--engine maspr` and `--engine antismash`, and in a report written before T234. Never the predicted structure, never scored, no SVG. |
| `alternatives_search` | `AlternativesSearch \| null` | No | What the search for alternatives did (T234; [§7.U](#u-sub-entity-alternativessearch-tierastructurepredictionalternatives_search)): the disagreeing domains and their options, `combinations`, the cap and `combinatorial_cap_exceeded`, `attempted`, `not_tried`. `domains: []` and `combinations: 1` when the predictors agree. `null` where there is no assembly to vary: every route but `A_ASSEMBLE`, `--skip-raichu`, an engine without RAIChU, RAIChU having assembled nothing for the headline, and a report written before T234. |
| `predicted_monomer_sequence` | `list[string]` | Yes | Collinear synthesized monomer sequence (e.g., `["Malonyl-CoA", "Phe"]`) of an `A_ASSEMBLE` locus: each catalytic domain's call, in assembly order, except that a domain whose module took the first drawable call (T238, `raichu_details.modules[].substrate_source` `chemical-structure-first-drawable-call`) is listed by that call, what RAIChU drew, so the monomers and the SMILES agree; `[]` for every other route (an `A_PARTIAL` record assembles none: its building blocks are in `a_domains`; a RiPP's core peptide is in `raichu_details`). A report written before T233 may hold a RiPP's core residues or a one-residue sequence. |
| `predicted_structure_smiles` | `string \| null` | No | Primary stereochemically resolved chemical structure (SMILES) synthesized by RAIChU. Since T233 only an `A_ASSEMBLE` locus has one (a whole structure or a flagged fragment, [§7.C](#c-sub-entity-structurecompleteness-tierastructurepredictionstructure_completeness)); no other route does, and `hint_smiles` and the analog hit never fill it. |
| `predicted_structure_cyclic_smiles` | `list[string]` | No | Candidate cyclic structures (SMILES) resulting from enzymatic cyclization reactions. |
| `structure_completeness` | `StructureCompleteness \| null` | No | FunSuite's own check of whether `predicted_structure_smiles` is a whole molecule (T113; see [§7.C](#c-sub-entity-structurecompleteness-tierastructurepredictionstructure_completeness)): `status` `partial` when it has a wildcard atom (an unassigned module), else `complete`. `null` for a BGC without a SMILES (and for a SMILES PIKAChU cannot parse) and for reports written before T113. |
| `raichu_pathway_svg` | `string \| null` | No | Absolute or relative path to the rendered RAIChU enzymatic pathway SVG diagram. |
| `raichu_product_svg` | `string \| null` | No | Absolute or relative path to the rendered RAIChU 2D chemical product SVG diagram (a pointer, [§0b](#0b-path-fields-pointers-and-provenance): the web server reads it only when it is a `.svg` inside the sample's results tree, T248). |
| `raichu_details` | `dict[string, any]` | No | Chemoinformatics metadata: `source_mode` (`"antismash_region"` \| `"synthetic"` \| `"fungal_ripp_hunter"` \| `"none"`), `region_file` (the antiSMASH region GenBank chosen for this BGC by its antiSMASH evidence or by coordinate overlap, never by first match) and `region_parse_error` (why RAIChU could not parse it, when the synthetic path was used), `error` (T115: why this BGC has no structure, as `"<type>: <message>"`: the RAIChU assembly raised, or, with `source_mode` `"none"`, nothing could be assembled or, for a RiPP, its region GenBank could not be read; absent when a structure was built), `svg_error` (which diagram was not drawn and why, e.g. `"product SVG: ValueError: ..."`; the SMILES is kept; absent when both were drawn or none was asked for), `cyclic_products_failed` (the reasons of the cyclic products that could not be written as SMILES; the other products are kept; absent when none failed), `raichu_version`, `modules_count`, `substrates_called`, `cyclisation_type`, `cyclic_products_count`, `termination_domain_present` (no TE/TD is ever injected), `tailoring_reactions_declared` and `macrocyclisations_declared` (both always `0`: FunSuite declares none to RAIChU, which performs only the reactions it is given), and `modules` — one record per assembly-line module with `module_index`, `module_type`, `gene`, `domain_id`, `predicted_substrate`, `raichu_substrate` (RAIChU's `**Unknown**` / `WILDCARD` sentinel when nothing called it), `substrate_source` (`"antismash-region-gbk"` \| `"chemical-structure-domain-call"` \| `"chemical-structure-first-drawable-call"` — the domain's top call is one RAIChU has no substrate for and the module took the first call that it has one for (T238, decision D19; then `predicted_substrate`, `substrate_tool` and `substrate_method` are that call's, and the module also carries `selection_method` `funsuite-heuristic:first-drawable-call`, `selection_rank` (its rank in `predictor_calls`), `top_call` (`{substrate, tool, method, confidence}` of the call set aside) and `selection_reason`) \| `"unmapped-domain-call"` — a producer called something RAIChU has no substrate for and no other call can be drawn, the call and producer are kept and the module is drawn with the sentinel \| `"not_computed"`), `substrate_tool`, `substrate_method`, `reduction_domains` and `termination_domains` (TE/TD antiSMASH annotated; none is injected). RiPP specifics (`core_peptide`, `full_precursor`, `machinery`). For `"fungal_ripp_hunter"` the family and boundary are unbenchmarked FunSuite regex hypotheses, carried as `ripp_family_hypothesis` / `cleavage_hypothesis` with `ripp_hunter_method` = `funsuite-heuristic:ripp-hunter (unbenchmarked)`; both are `null` when no motif matched. Since T233 the hunter reports core-peptide **candidates** only and RAIChU does not run for a RiPP, so a new record of that mode holds none of RAIChU's own keys (`raichu_version`, `substrate_source`, `tailoring_reactions_declared`, `macrocyclisations_declared`, `is_cyclic`); a report written before T233 holds them, with `is_cyclic` always `false` (no macrocyclisation was inferred, T22). The pre-T22 keys `ripp_family` / `cleavage_type` no longer exist. |
| `bgc_map_match_score` | `float \| null` | No | Cross-modal attention matching probability $P(\text{SMILES} \mid \text{BGC}) \in [0.0, 1.0]$ computed by the upstream BGC-MAP ensemble (`metadata.bgc_map_method = upstream:bgc-map@zenodo-20688675`). `null` with `metadata.bgc_map_method = not_computed` whenever BGC-MAP produced no value; the reason is one entry of the Chemical Structure report's `metadata.bgc_map_warnings` (`{stage: "bgc-map", bgc_id, message}`), among them a protein of the region too long for ESM-2's memory limit on the CPU (T112). Never a placeholder `0.0`. **A partial structure is not scored** (T113): the score is `null`, `metadata.bgc_map_method` is `not_computed`, `metadata.withheld.bgc_map` holds the reason (`incomplete structure: ...`) and it is not a BGC-MAP failure, so it adds no `bgc_map_warnings` entry; a score an older report holds for a wildcard SMILES is left as written. The prediction's own `metadata.bgc_map_esm_batching` is `"length-sorted"` when the batch driver, to bound the memory of upstream's `generate_embedding`, sorted the sample's proteins by length and split them into several calls of it instead of one call that holds them in the sample's own order (T112, T132; the score is upstream's up to float rounding, measured identical at four decimals); absent when that single call was enough. |
| `method` | `string \| null` | No | Provenance label, see [§0](#0-provenance-the-method-field). Provenance of the structure prediction (e.g., the RAIChU version that produced the SMILES). |
| `metadata` | `dict[string, any]` | No | Provenance, tools executed, and routing diagnostics; for a record that holds no structure engine's output (`Bypassed`) `reason` (`string`): the route's own words, the messages of the reasons that decided the locus route joined by `; ` (`antiSMASH terpene, FunBGCeX TC (Pyr4) -> TERPENE_SYNTHASE: B_CLASS`; nothing is invented; an entry that only records a fact or a flag is left out, the gate-6 `class_vote_conflict` that stands at the locus level among them, T242, [§7.P](#p-sub-entity-routereason-route_reasons-of-a-core-or-a-record)), or, when the locus holds an iterative PKS core (HR-, NR- or PR-PKS; T204, derived from the route evidence since T233), `A tool's class names an iterative PKS (HR-PKS, NR-PKS or PR-PKS), which has no collinear domain order` with `gate_rule` (`funsuite-heuristic:structure-routing`, FunSuite's reading of the label) and `iterative_pks_evidence` (a list of [§7.G](#g-sub-entity-iterativepksevidence-tierastructurepredictionmetadataiterative_pks_evidence) entries, the tool's string unchanged), all of which the BGC page's Chemical Structure tab shows as recorded (T188, T204; see the Chemical Structure guide §2.3); `The structure route could not be computed, so no engine ran for this cluster` when the route failed; for an `A_ASSEMBLE` record `tools_executed` (the tools that ran, in order: the specificity tools, then `RAIChU` when it ran) and `engine` (the engine asked for: `ensemble`, `maspr`, `antismash` or `raichu`), `total_domains_detected` and `total_monomers_predicted`, and, only when the headline took for an A domain the first call RAIChU can draw instead of a top call it cannot (T238, decision D19; see the paragraph "The headline uses the first drawable call" above this table), `first_drawable_calls` (a list, one entry per such domain: `domain_id`, `locus_tag`, `top_call` `{substrate, tool, method, confidence}` the call set aside, `used_call` `{substrate, tool, method, rank}` the call drawn, `method` `funsuite-heuristic:first-drawable-call` and `reason`; absent when the headline took every top call); for an `A_PARTIAL` record with NRPS-like cores the same keys without `RAIChU` (`total_monomers_predicted` is `0`), for a `B_HOMOLOGY` record that holds the A-domain calls of a fused PKS-NRPS's NRPS module (T237) `tools_executed`, `engine` and `total_domains_detected` beside `reason` (and no other key of an assembled record), and for one with a fungal RiPP core `engine` (`ripp_hunter` when the hunter ran, else the engine asked for) and `ripp_hunter_method` (`not_computed` when the hunter did not run); the Chemical Structure tab's "Synthesis Engine" cell shows `tools_executed` (captioned with `engine`), else `engine`, else "Not recorded", and never a constant (T203); `withheld` (T113) is `{"bgc_map": "<reason>"}` when BGC-MAP would have run but the structure is partial (absent otherwise, and when BGC-MAP was skipped); `chemical_structure_warnings` (T115) is the list of [`ChemicalStructureWarning`](#f-sub-entity-chemicalstructurewarning-chemical_structure_warnings) entries that concern this BGC (an antiSMASH file its domains depend on that could not be read, a region RAIChU could not parse, a diagram that was not drawn, a RiPP search that failed, a route that could not be computed), absent when there is none. |

### C. Sub-Entity: `StructureCompleteness` (`TierAStructurePrediction.structure_completeness`)

FunSuite's own check of whether a predicted SMILES is a whole molecule (T113, decision 19). The flag is **not RAIChU's output**: `method` is `funsuite-heuristic:wildcard-atom` and RAIChU's SMILES is untouched. The atoms are counted on the structure a chemistry toolkit parses, never by searching the string for `*`: Chemical Structure runs in `funsuite-raichu`, which carries PIKAChU and no RDKit, so it counts atoms of type `*` with PIKAChU; Chemical Classification and Bioactivity & Properties and the BGC-MAP driver count atoms of atomic number 0 with RDKit. The same record is copied into `ChemicalClassification.structure_completeness` and `BioactivityProperties.structure_completeness`.

| Field | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `status` | `string` | Yes | `"partial"` when the SMILES has at least one wildcard atom, `"complete"` when it has none. |
| `wildcard_atoms` | `integer` | Yes | Number of wildcard atoms (`0` exactly when `complete`). |
| `reason` | `string \| null` | No | The reason every consumer records when it withholds a value: `incomplete structure: the SMILES has <n> wildcard atom(s) (`*`), so it is a fragment and not a whole compound`, plus `; the assembly line has unassigned module(s) (module_index ...): no predictor called their substrate, and RAIChU draws an unassigned module as a wildcard atom` when Chemical Structure knows them (the list names the sentinel modules of the assembly line; it is not one-to-one with the wildcard atoms of the SMILES: a line with two unassigned modules can draw one). `null` when `complete`; present when `partial`. |
| `unassigned_modules` | `list[integer]` | No | `module_index` of the `raichu_details.modules` whose `raichu_substrate` stayed a RAIChU sentinel. Empty when the flag was set by a consumer that sees only the SMILES (Chemical Classification or Bioactivity & Properties reading a report without the flag). |
| `toolkit` | `string` | Yes | The parser that counted the atoms: `pikachu-chem@<version>` (Chemical Structure) or `rdkit@<version>` (a consumer). |
| `method` | `string` | Yes | Always `funsuite-heuristic:wildcard-atom` (see [§0](#0-provenance-the-method-field)). |

**`metadata.withheld`.** A record whose structure is partial holds `{consumer: reason}` for every value its producer would have computed or sent: Chemical Structure `bgc_map`; Chemical Classification `npclassifier`, `classyfire` (only for a service the run did not skip); Bioactivity & Properties `molecular_weight`, `admet_ai` (unless skipped), `deeppk` (only when requested). The value itself is `null` (`not_computed`), never `0`. BGC-MAC and CHAMOIS read the region GenBank file, not the SMILES, and are not withheld.

**Reading an older report.** A record without `structure_completeness` (reports written before T113) loads unchanged, and a value it already holds (for example a BGC-MAP score of a wildcard SMILES) stays as written: reading a file never rewrites it. A consumer that runs on such a record (`funsuite chemical-classification`, `bioactivity`, `bgc-map`, `npclassifier`, `classyfire`, `deeppk`, `admet-ai`) does not trust the absence of the flag or a `complete` one: it checks the SMILES itself (RDKit) before scoring or sending it, so a wildcard SMILES is withheld retroactively from new work and the record the consumer writes carries the flag. The web shows the values of an older report as written; re-run `funsuite chemical-structure`, `classify` and `bioactivity` to get the flag and the withheld reasons.

### D. Top-Level Entity: `ChemicalStructureReport`

The sample-level container for the Chemical Structure predictions (`chemical_structure.json`).

| Field | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `sample_id` | `string` | Yes | Unique sample / assembly identifier. |
| `created_at` | `string` (ISO 8601) | Yes | UTC timestamp of Chemical Structure execution. |
| `total_bgcs` | `integer` | Yes | Total BGCs processed ($N \ge 0$). |
| `tier_a_eligible_count` | `integer` | Yes | Count of BGCs whose derived alias is `Tier A` (`A_ASSEMBLE` or `A_PARTIAL`, T233): 21 of the 116 BGCs of the author's host (35 under the old gate). |
| `tier_a_bypassed_count` | `integer` | Yes | Count of the other BGCs (alias `Bypassed`). |
| `predictions` | `list[TierAStructurePrediction]` | Yes | Array of cluster-level structure prediction objects. |
| `specificity_tsv_path` | `string \| null` | No | Absolute or relative path to the exported `stachelhaus_nn_predictions.tsv` file (was `maspr_tsv_path` / `maspr_predictions.tsv`; older reports load with the field dropped). |
| `route_counts` | `dict[string, integer] \| null` | No | BGCs per structure route (T228): the six keys `A_ASSEMBLE`, `A_PARTIAL`, `B_HOMOLOGY`, `B_CLASS`, `REVIEW`, `SKIP`, always all present (`0` for none). Their sum is `total_bgcs` unless a BGC's route could not be computed (a `routing` entry of `metadata.chemical_structure_warnings`). On the 116 BGCs of the author's host: 1 / 20 / 18 / 27 / 10 / 40 (`docs/chemical_structure_routing_impact.md`). `null` in a report written before T228. `tier_a_eligible_count` and `tier_a_bypassed_count` count the derived alias since T233 (`A_ASSEMBLE` plus `A_PARTIAL`, and the rest). |
| `routing` | `RoutingProvenance \| null` | No | Which table and parameters routed the report ([§7.R](#r-sub-entity-routingprovenance-chemicalstructurereportrouting)); `null` in a report written before T228. |
| `metadata` | `dict[string, any]` | No | Pipeline parameters, tool versions, and runtime logs: `source_file`, `engine`, `antismash_dir`, `tools` (`["Name (version)"]`; `PARAS (2.0.2)` after MASPR's entry with `--paras`), `maspr` (`{k, flank, commit, warnings}` for `--engine maspr`, else `null`), `paras` (T243, **only with `--paras`**, absent otherwise, so a run that did not ask for PARAS writes the report it wrote before: `tool` (`PARAS` / `PARASECT`), `model`, `method`, `upstream_version` (`2.0.2`), `model_record` (`zenodo-18682178`), `model_file`, `model_sha256` (the pinned sha256 the pre-flight checked), `sklearn` (the version that loaded the model), `score_kind` / `score_note` (what its numbers are: `vote_fraction`, the share of the 1000 trees that vote for the substrate, or PARASECT's `interaction_probability`), `top_n` (5), `rank_rule` (its calls go after every call the run already made), `proteins_asked`, `domains_found` (the A domains upstream found in them), `domains_joined` / `domains_not_joined` (the distinct A domains of Chemical Structure its answer was or could not be joined to, those only gate G5 read included), `calls_recorded` (A-domain records that carry its call; a domain of two overlapping BGCs counts twice), `driver_runs` (1 per sample) and `notes` (upstream's own `no adenylation domains found` when a batch held no A domain)), `specificity_tsv`, `routes_tsv` (T235: the absolute path of `structure_routes.tsv`, [§7.E2](#e2-tabular-deliverable-structure_routestsv); `null` when the run was given no output path, absent in reports older than T235), `raichu_structures_predicted`, `raichu_structures_partial` (T113: SMILES with a wildcard atom, kept and flagged), `raichu_structures_failed` (T115: BGCs with no structure because the RAIChU assembly raised, each with its reason in `raichu_details.error`; a BGC with nothing to assemble is not counted), `raichu_alternatives_attempted` (T234: the extra RAIChU assemblies made for the alternatives of every BGC, at most `assembly_cap` - 1 per BGC; `0` for a clean run) and `raichu_alternatives_cap_exceeded` (T234: the BGCs whose combinations exceeded the cap and kept the headline alone), `raichu_first_drawable_calls` (T238, decision D19: the A domains, over every BGC, whose headline module took the first call RAIChU can draw instead of a top call it cannot; `0` for a run whose headlines all took the top call), `chemical_structure_warnings` and `chemical_structure_warnings_by_stage` (T115: every problem of the run listed once, see [§7.F](#f-sub-entity-chemicalstructurewarning-chemical_structure_warnings), and their count per `stage`; `[]` / `{}` for a clean run, absent in reports older than T115), `raichu_svg_dir`, `hint_svgs_drawn` and `hint_svgs_failed` (T245: the hint entries whose antiSMASH core structure PIKAChU drew, `hint_smiles[].svg`, and the ones it could not draw, each with a `routing-evidence` warning; `0` and `0` for a run that wrote no report and in a report written before T245, where the keys are absent), `bgc_map_method`, `bgc_map_scored`, `bgc_map_skipped`, `bgc_map_withheld` (T113: partial structures BGC-MAP was not run on; not failures), `bgc_map_warnings`, and `stachelhaus_nn` (T110): what the Stachelhaus-NN matcher did, `null` for `--engine maspr` and `--engine antismash` (they never consult it), else `{method: "funsuite-heuristic:stachelhaus-nn", calls, calls_with_ties, tie_rule, reference_table}` where `calls` is the number of A-domain calls the matcher made (the domains carrying `metadata.stachelhaus_ties`), `calls_with_ties` how many of them listed two or more substrates, `tie_rule` the one-sentence rule that picks the call among tied substrates (table order; no probability is invented) and `reference_table` the table the calls came from, `null` when there was none: `{file, path, sha256 (of the file the run read; the pre-flight only accepts the pinned one), sha256_pinned, records (rows read), repository, commit, url (the pinned MASPR source)}`. Reports written before T110 have no `stachelhaus_nn`. |

### E. Tabular Deliverable: `stachelhaus_nn_predictions.tsv`

Exported to `<sample_dir>/chemical_structure/stachelhaus_nn_predictions.tsv` on every execution of `funsuite chemical-structure`. Contains one row per isolated catalytic domain (A or AT) that a record holds, over every BGC (a record with no domain, such as most `Class only`, `Skipped` and `Needs review` ones, adds none).

| Column | Type | Description |
| :--- | :--- | :--- |
| `bgc_id` | `string` | Consensus cluster ID (e.g., `BGC_020_WIWV01000068.1`). |
| `locus_tag` | `string` | Gene locus tag encoding the catalytic enzyme. |
| `domain_id` | `string` | Canonical domain ID (e.g., `nrpspksdomains_PECM_007416_PKS_AT.1`). |
| `gene_name` | `string` | Gene symbol if known, or `N/A`. |
| `start` | `integer` | 1-based start coordinate. |
| `end` | `integer` | 1-based end coordinate. |
| `strand` | `string` | Transcription orientation: `+`, `-`, or `.` when it is not recorded (`ADomainFeature.strand` `0`, T183; it was written as `+`). |
| `predicted_substrate` | `string` | Predicted substrate: amino acid (e.g. `Leu`, `Phe`) or acyl extender (e.g. `Malonyl-CoA`, `Methylmalonyl-CoA`); `N/A` when no producer made a call. |
| `confidence` | `float \| string` | Prediction confidence formatted to 4 decimals (e.g., `1.0000` or `N/A`). |
| `stachelhaus_code` | `string` | 10-residue Stachelhaus specificity pocket code, ATSignature, or `N/A`. |
| `alternative_substrates` | `string` | Formatted alternative candidates (e.g., `Phe:1.0;MalAc:1.0` or `N/A`). |
| `tool` | `string` | Single producer of the row's values (`antiSMASH_NRPSPredictor`, `antiSMASH_PKSPredictor`, `Stachelhaus-NN`, `MASPR`, `external_predictions` or the external file's `tool` column). |
| `method` | `string` | Provenance label: `funsuite-heuristic:stachelhaus-nn`, `upstream:maspr@<commit>`, `not_computed`, or `N/A` when the producer declared none. |
| `stachelhaus_ties` | `string` | T110, last column: the substrates tied with a Stachelhaus-NN call at its best similarity, joined by `;` in table order (e.g. `Phe;Tyr`; the call is the first); `N/A` when the row is not a Stachelhaus-NN call or its best substrate is unique. Files written before T110 have no such column. |

---

### E2. Tabular Deliverable: `structure_routes.tsv`

Written by `funsuite chemical-structure` on every execution (T235), by the one place that writes the Chemical Structure outputs (`ChemicalStructurePredictor.process_sample`), **beside `chemical_structure.json`** (`<sample_dir>/chemical_structure/structure_routes.tsv` by default; `--output-tsv` moves only `stachelhaus_nn_predictions.tsv`). The CLI, the Snakemake rule `chemical_structure` (which declares it) and a web job (whose Chemical Structure card names it) all produce it the same way, from the same predictions as the JSON. It is a view of the routes that JSON holds (`structure_route`, `route_reasons`, `mixed_locus` of each record; `cores[]` of each record): one **`locus`** row per BGC, then one **`core`** row per core protein of that BGC, in the order the record lists them. A BGC with no core enzyme (`SKIP`) has its `locus` row only. Tab-separated with the writer and the `N/A` spelling of the other TSVs of the suite; nothing in it varies from run to run (no time, no path), so the same report gives the same bytes. The route fields are `funsuite-heuristic:structure-routing`'s ([§7.P](#p-sub-entity-routereason-route_reasons-of-a-core-or-a-record)); the table says nothing the JSON does not.

| Column | Type | Description |
| :--- | :--- | :--- |
| `bgc_id` | `string` | Consensus cluster ID, as in the other tables. |
| `scope` | `string` | `locus` (the BGC) or `core` (one core protein of it). |
| `locus_tag` | `string` | The core protein's locus tag; `N/A` on a `locus` row. |
| `canonical_class` | `string` | The class that decided the core's route (the approved mapping's name, `NRPS_MODULAR`, `TERPENE_SYNTHASE`, ...); `N/A` on a `locus` row and for a protein that is a component, not a core (`CoreEvidence.canonical_class` `null`). |
| `structure_route` | `string` | One of `A_ASSEMBLE`, `A_PARTIAL`, `B_HOMOLOGY`, `B_CLASS`, `REVIEW`, `SKIP`: the BGC's route on a `locus` row (`TierAStructurePrediction.structure_route`), the core's on a `core` row. `N/A` where the record has none (a report written before T228; a BGC whose route could not be computed, with a `routing` entry in `metadata.chemical_structure_warnings`). Never inferred. |
| `route_reasons` | `string` | The `code` of each of the record's (or the core's) `route_reasons`, joined by `;`, in the order recorded and repeats included (one `class_route` per core), so the cell equals the JSON; a code may carry its detail after a colon (`iterative_nrps_signature:funbgcs:FBGC00374`). The codes are those of [§7.P](#p-sub-entity-routereason-route_reasons-of-a-core-or-a-record); the first is not always the deciding one (a fact or flag such as `integrity_not_assessed` can come first). `N/A` when none. |
| `mixed_locus` | `string` | `true` or `false` on a `locus` row (the scaffold-forming cores' routes differ); `N/A` on a `core` row and where the record has none. |
| `module_counts` | `string` | On a `core` row, the A-T modules the core has by each source, `antismash:<n>;funbgcex:<n>` (`CoreEvidence.module_counts`), a source that did not see the protein written `N/A` (`antismash:0;funbgcex:N/A`), `N/A` alone when neither did; `N/A` on a `locus` row (gate G1 sums the NRPS proteins of a locus, which this table does not repeat). |
| `contig_edge` | `string` | On a `core` row, `true` or `false` for the contig edge of the core's antiSMASH region (`CoreEvidence.contig_edge`), `N/A` when it has no region; `N/A` on a `locus` row. |

Example (the demo `NC_007199.1`, which has 9 `locus` rows and 14 `core` rows; the rows of BGC_001, a terpene synthase, and BGC_008, the one assembled NRPS locus):

```
bgc_id               scope  locus_tag     canonical_class   structure_route  route_reasons                                                                                 mixed_locus  module_counts             contig_edge
BGC_001_NC_007199.1  locus  N/A           N/A               B_CLASS          class_route                                                                                   false        N/A                       N/A
BGC_001_NC_007199.1  core   AFUA_6G00460  TERPENE_SYNTHASE  B_CLASS          class_route                                                                                   N/A          antismash:0;funbgcex:N/A  false
BGC_008_NC_007199.1  locus  N/A           N/A               A_ASSEMBLE       integrity_not_assessed;iterative_risk_unknown;tailoring_not_modelled;class_route;class_route  false        N/A                       N/A
BGC_008_NC_007199.1  core   AFUA_6G12050  NRPS_MODULAR      A_ASSEMBLE       integrity_not_assessed;iterative_risk_unknown;tailoring_not_modelled;class_route              N/A          antismash:1;funbgcex:1    false
BGC_008_NC_007199.1  core   AFUA_6G12080  NRPS_MODULAR      A_ASSEMBLE       integrity_not_assessed;iterative_risk_unknown;tailoring_not_modelled;class_route              N/A          antismash:3;funbgcex:3    false
```

(Columns aligned for reading; the file is tab-separated.) An older results tree has no such file until `funsuite chemical-structure` runs again; the Chemical Classification and Bioactivity & Properties tables carry the same two route columns (`structure_route`, `structure_source`, T230) and nothing else of this table.

---

### F. Sub-Entity: `ChemicalStructureWarning` (`chemical_structure_warnings`)

One problem the Chemical Structure step recorded instead of logging it at DEBUG (T115). The same entry is logged at WARNING when it happens, appended to the report's `metadata.chemical_structure_warnings` (each problem once) and, for the BGC it concerns, to that BGC's `metadata.chemical_structure_warnings`. The BGC itself is never dropped: its prediction is still written, and the entry says what is missing or was replaced. There is no Pydantic model: the list lives in the free-form `metadata` dictionaries (`bgc.ts` types it as `ChemicalStructureWarning`).

| Field | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `stage` | `string` | Yes | What failed: `antismash-gbk` (an antiSMASH GenBank that could not be read: missing, empty, cut inside its feature table, not UTF-8, or holding an `aSDomain` with no single strand (T183); its domain coordinates and protein sequences are missing; or a region GenBank without a readable `Orig. start` / `Orig. end`, read as written, so its domain coordinates are relative to the file and not to the scaffold), `antismash-json` (the antiSMASH JSON: truncated, not UTF-8, or no `records` list; its NRPS/PKS domain predictions are missing), `antismash-dir` (a named antiSMASH directory that does not exist), `region-domains` (KR/DH/ER and TE/TD domains could not be read from the region GenBank, a domain with no single strand included (T183), so the synthetic modules lack them), `raichu-region` (RAIChU could not parse the region GenBank; the structure is assembled from the harvested domains instead, `raichu_details.region_parse_error`), `raichu-structure` (the RAIChU assembly raised; no SMILES, `raichu_details.error`), `raichu-cyclic` (cyclic products that could not be written as SMILES), `raichu-svg` (a diagram that was not drawn; the SMILES is kept, `raichu_details.svg_error`), `raichu-alternative` (T234: an alternative assembly RAIChU could not make, or whose changed domain it did not draw with the substrate it was asked for; the alternative is kept in `structure_alternatives` with no `smiles` and its `error`, the headline is unaffected), `ripp-hunter` (the RiPP region GenBank could not be read, so no precursor was searched, or the smORF scan skipped a record or ORFs), `ripp-structure` (the RiPP core peptide could not be assembled), `ripp-svg`, `routing` (T228: the structure route of a BGC could not be computed; its route fields are empty and the old gate's record is complete), `paras` (T243, only with `--paras`: PARAS's answer for a protein could not be joined to the A domains Chemical Structure isolated in it (another count, a pair that does not overlap, a domain whose sequence cannot be placed in the protein, or no protein sequence), so none of them carries a PARAS call; listed once per BGC) and `routing-mapping` (T228: a routing tool wrote a label that the approved mapping has no row for, e.g. a newer antiSMASH rule; the core is routed `REVIEW` with the reason `unclassified_label:<tool>:<label>`, the run goes on) and `routing-evidence` (T227: a file the per-core routing evidence is read from is there and could not be read: a region GenBank, FunBGCeX's `<genome>_analysis.csv` (whole file, or rows that were read and not kept) or the antiSMASH JSON's `active_site_finder` module and `nrps_pks` `region_predictions` (T229: the same file is read once for both; when it is unreadable the `cores` lose their active-site checks **and** the record has no `hint_smiles`); that evidence is absent from `cores` / `hint_smiles`. Also a PIKAChU that cannot be imported when a hint's wildcard atoms are counted (the hint is kept, its `structure_completeness` is `null`). A file that is **not there** is not a problem and has no entry: the tool did not run for the sample, or an antiSMASH run wrote no JSON, and the evidence says so by being empty. A BGC whose antiSMASH evidence promises a region GenBank that the directory lacks, and a BGC that merges several antiSMASH regions (only the one RAIChU reads is read), do have one. A file the antiSMASH harvest already listed under `antismash-gbk` / `antismash-json` is not listed again). |
| `bgc_id` | `string \| null` | No | The BGC it concerns; `null` in the report's list for a problem of a file shared by the sample. A file-level problem is listed once there and copied, with the BGC's id, to each BGC that depends on it: the antiSMASH JSON (and a whole-record GenBank) concerns every NRPS/PKS BGC, a region GenBank only the BGC it was chosen for. |
| `file` | `string \| null` | No | The file name it is about, when there is one. |
| `message` | `string` | Yes | The reason in words, naming the file and the `"<exception type>: <message>"` it raised. |

Reading an older report: before T115 none of this was recorded. Its `raichu_details.region_parse_error` and `error` are still there and the web view still shows them; a failed antiSMASH read or a RiPP search that could not read its GenBank left no trace, so a report without `chemical_structure_warnings` does not prove there was none.

### G. Sub-Entity: `IterativePksEvidence` (`TierAStructurePrediction.metadata.iterative_pks_evidence`)

Why a cluster whose consolidated class is a collinear one has no structure when the tools named an iterative PKS (T204). The consolidation's ontology folds `HR-PKS`, `NR-PKS` and antiSMASH's `T1PKS` into the one canonical class `PKS` ([§11.C](#c-product-class-vocabulary-consensus_class-toolevidencestandardized_class)), so the consolidated `consensus_class` cannot tell an iterative fungal PKS from a modular one. T204's gate read the raw class of each tool prediction and bypassed a cluster when **any** of them had the label `HR-PKS` or `NR-PKS`. **That gate is retired (T233)**: the structure route sends an HR-, NR- or PR-PKS core to `B_HOMOLOGY` through the approved label mapping, and the entries below are **derived from the route evidence** (`structure_routing.iterative_pks_evidence`): one per tool prediction (`ConsolidatedBGC.tool_predictions[]`, [§6](#6-sub-entity-toolevidence)) that a FunBGCeX label `HR-PKS`, `NR-PKS` or `PR-PKS` came from for a routed core, in the order of the report, in `metadata.iterative_pks_evidence` beside `metadata.reason` and `metadata.gate_rule`; a record whose locus holds no iterative PKS core has none of the three beyond `reason`. They are kept so that the web's bypass note (T188, T204) keeps naming who said it until the interface says the route (phase 3). The entry is built from the tool's own string, so the tool's wording is never edited: only the reading of a label as iterative is FunSuite's (`metadata.gate_rule` = `funsuite-heuristic:structure-routing`, see [§0](#0-provenance-the-method-field)).

| Field | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `tool_name` | `string` | Yes | The tool of the prediction (`ToolEvidence.tool_name`: `FunBGCeX` writes `HR-PKS` / `NR-PKS`). |
| `original_id` | `string` | Yes | The tool's own id of the prediction (`ToolEvidence.original_id`, e.g. FunBGCeX's `BGC10`), so the entry can be traced to the tool's output. |
| `raw_class` | `string` | Yes | The tool's class string unchanged (`ToolEvidence.raw_class`), e.g. `HR-PKS, TC (Pyr4), PT (UbiA)`. |
| `iterative_pks_classes` | `list[string]` | Yes | The labels of `raw_class` the approved mapping classes as an iterative PKS (`PKS_HR`, `PKS_NR`, `PKS_PR`), upper case, in the order written, each once, at least one: `HR-PKS`, `NR-PKS`, `PR-PKS`. A label is a whole comma- or semicolon-separated entry of `raw_class`, looked up as written and then folded (case, runs of white space), never a substring: `HR-PKS-like`, `HRPKS`, `HR_PKS` and `NR-PKS/NRPS` are no label of the mapping (their core is `REVIEW` with an `unclassified_label` reason). antiSMASH's `T1PKS` is never one (`PKS_T1_UNRESOLVED`). |

Reading an older report: before T204 a cluster the tools called `HR-PKS` was a Tier A record (`status` `Eligible - Processed`, a fragment SMILES) and has none of this; a report written by T204 holds the T204 form (`gate_rule` `funsuite-heuristic:iterative-pks-raw-class`, `HR-PKS` / `NR-PKS` labels only). Both load unchanged; a record is rewritten only when `funsuite chemical-structure` runs again. Since T233 `PR-PKS` is an iterative label of this evidence, and the `PKS-NRPS` / `NRPS-PKS` hybrids, which T204 left Tier A until the user decided (D5), are `B_HOMOLOGY` without being "iterative" evidence.


### H. Sub-Entity: `CoreEvidence` (`TierAStructurePrediction.cores`)

The routing evidence of one core protein of a BGC (T227). A **core** is a protein that at least one routing tool nominated: antiSMASH (a rule of its `rule-based-clusters` detection nominated the protein in the region GenBank), FunBGCeX (a class in the protein's `core` of `<genome>_analysis.csv`, inside one of the BGC's FunBGCeX clusters) or f-BGM (a family in `putative_core_enzyme`). The union rule: another tool's silence is not a conflict. CoreFinder's and BGC-MAC's product classes, icsbgc's and SMIPS's anchors and CASSIS's boundaries nominate no core and are not read. A FunBGCeX class on a protein that lies outside every cluster FunBGCeX delimited for the BGC (it drops a cluster that is one `PPPS` or `RiPP PP` gene, but the protein stays in the analysis file) is not a nomination of that BGC. `cores` is sorted by the genes' positions.

What is parsed unchanged is the tool's: `source_labels`, `domain_architecture`, `modules`, `ks_subtype`, `contig_edge` and `integrity.checks`. What FunSuite reads from it is a heuristic of this repository: `module_counts`, `has_sat`, `has_pt`, `release_domain` and `integrity.flag`, which `method` (`funsuite-heuristic:core-evidence`) says. The route fields below it (T228) are what `structure_routing.py` made of that evidence: FunSuite's reading, recorded beside the old gate, `funsuite-heuristic:structure-routing`.

| Field | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `locus_tag` | `string` | Yes | The protein's locus tag, the key the three tools are joined on. |
| `start` | `integer` | Yes | 1-based inclusive start of the consolidated gene on the scaffold. A protein that is not a gene of the BGC record takes the span of its antiSMASH CDS, else of its FunBGCeX row (whose 0-based start is converted); `0` when no source has one. |
| `end` | `integer` | Yes | 1-based inclusive end, as `start`. |
| `strand` | `integer` | Yes | `1` or `-1`; `0` is **not recorded** (T176, T183): the consolidated gene's strand, the antiSMASH CDS's when the gene is missing, `0` for a FunBGCeX-only protein (the analysis file records none). Never read as forward. |
| `source_labels` | `list[CoreSourceLabel]` | Yes | The nominations, one entry per (tool, label), in the order antiSMASH, FunBGCeX, f-BGM ([§7.I](#i-sub-entity-coresourcelabel-coreevidencesource_labels)). A protein with two classes is one core with several labels (`ICS,NRPS-like`). |
| `domain_architecture` | `list[CoreDomain]` | Yes | The protein's domains in the order it reads, antiSMASH's first, then FunBGCeX's order ([§7.J](#j-sub-entity-coredomain-coreevidencedomain_architecture)). Empty when neither tool wrote an architecture (a terpene synthase has FunBGCeX `domain_organization` `none`). |
| `modules` | `list[CoreModule]` | Yes | The antiSMASH `aSModule` records that belong to the protein ([§7.K](#k-sub-entity-coremodule-coreevidencemodules)); empty without a region GenBank or when antiSMASH found none. |
| `module_counts` | `CoreModuleCounts` | Yes | The A-T modules of the protein by antiSMASH and by FunBGCeX ([§7.L](#l-sub-entity-coremodulecounts-coreevidencemodule_counts)); the routing sums the NRPS proteins of a locus. |
| `ks_subtype` | `string \| null` | No | The subtype antiSMASH wrote for the protein's `PKS_KS` domain(s) (`Iterative-KS`, `Modular-KS`, `Trans-AT-KS`, `Enediyne-KS`, `Hybrid-KS`), the distinct ones joined by `, ` in protein order; `null` without a KS or a subtype. Real values on the four samples: `Iterative-KS` 17 domains, `Hybrid-KS` 1. |
| `has_sat` | `boolean \| null` | No | Whether a `SAT` (starter-unit ACP transacylase) domain is in the architecture of either tool; `null` when the protein has no architecture. |
| `has_pt` | `boolean \| null` | No | Whether a `PT` (product template) domain is, as `has_sat`. |
| `release_domain` | `string \| null` | No | The last release domain of the architecture as the tool names it: antiSMASH's `Thioesterase` or `TD`, else FunBGCeX's `TE`, `R`, `R/DKC` or `CT`; `null` when there is none. |
| `integrity` | `CoreIntegrity` | Yes | Are the catalytic domains intact? ([§7.M](#m-sub-entity-coreintegrity-coreevidenceintegrity), decision D16.) |
| `contig_edge` | `boolean \| null` | No | The `contig_edge` qualifier of the `region` feature of the antiSMASH region GenBank. `null` when the BGC has no antiSMASH region (the routing cannot assess a contig edge there) or the region file could not be read. Real values: 57 BGCs `false`, 4 `true` (`Rickiella_edulis` BGC_003, BGC_018, BGC_026, BGC_032), 55 without a region. |
| `region_file` | `string \| null` | No | The name of the antiSMASH region GenBank the entry was read from: the one RAIChU reads for the BGC (`raichu_details.region_file`, chosen by the BGC's antiSMASH evidence or by coordinate overlap, never by first match). `null` for a BGC with no antiSMASH region. A file name, never a path (a results tree is relocatable, §0b). |
| `method` | `string \| null` | No | `funsuite-heuristic:core-evidence`: the provenance of the counts, flags and release domain above, which FunSuite reads from the tools' records ([§0](#0-provenance-the-method-field)). |
| `canonical_class` | `string \| null` | No | The class that decided the core's route (T228), a name of the user-approved mapping (`NRPS_MODULAR`, `NRPS_LIKE`, `PKS_HR`, `PKS_NRPS_FUSED`, `TERPENE_SYNTHASE`, `ICS`, `RIPP_FUNGAL`, ..., `OTHER`: `docs/chemical_structure_routing_mapping.md`, 26 classes). A protein with two classes (`A1O5_05364` of `GCF_000585535.1`: `ICS` and `NRPS_LIKE`) carries the class of the contribution that decided its route in `canonical_class` and all of them in `contributions`. `null` for a **component** (a siderophore enzyme only antiSMASH's `NRP-metallophore` rule named, with no adenylation or condensation domain: not a core, no route; `RICKED_008327`, `A1O5_02288`) and in a report written before T228. |
| `structure_route` | `string \| null` | No | The core's route: the worst (`REVIEW` > `B_CLASS` > `B_HOMOLOGY` > `A_PARTIAL` > `A_ASSEMBLE`) of its scaffold-forming `contributions`. A core all of whose contributions are non-scaffold (a DMATS, a tailoring prenyltransferase, a prenyl diphosphate synthase) keeps the route its class gets alone, and does not count in the locus while a scaffold-forming core exists (`excluded_from_roll_up`). `null` for a component and in an older report. |
| `route_reasons` | `list[RouteReason]` | No | Why this core has its route ([§7.P](#p-sub-entity-routereason-route_reasons-of-a-core-or-a-record)): the class it resolved to and, for an NRPS core, every gate that failed (all of them, not only the first). `[]` in an older report. |
| `contributions` | `list[RouteContribution]` | No | The routes the core adds to the locus ([§7.Q](#q-sub-entity-routecontribution-coreevidencecontributions)); `[]` for a component and in an older report. |
| `iterative_risk` | `string \| null` | No | Gate G3 for an NRPS core: `signature` (a curated iterative NRPS or antiSMASH's `NRP-metallophore` label nominated it, or its class is the polymerase `NRPS_ITERATIVE`) or `unknown` (nothing matched; **not** "known collinear"). `null` for a core that is not an NRPS core and in an older report. |
| `tailoring_modelled` | `boolean` | No | Always `false` (T228). |
| `route_method` | `string \| null` | No | `funsuite-heuristic:structure-routing`; `null` in an older report. |

Reading an older report: before T227 a Chemical Structure record has no `cores`; it loads with `cores` `null` and `funsuite chemical-structure` writes the evidence the next time it runs on the sample. `null` is "not harvested", `[]` is "harvested, no routing tool named a core".

Reading a T227 report: its cores carry no route fields; they load with `canonical_class`, `structure_route` and `iterative_risk` `null` and `route_reasons`, `contributions` `[]`, and `funsuite chemical-structure` writes them the next time it runs.

### I. Sub-Entity: `CoreSourceLabel` (`CoreEvidence.source_labels`)

One routing tool's nomination of a core protein.

| Field | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `tool` | `string` | Yes | `antiSMASH`, `FunBGCeX` or `f-BGM`: the three routing tools, spelled as here whatever the `ToolEvidence.tool_name` of the report (`antiSMASH_8`). |
| `label` | `string` | Yes | The tool's own word, unchanged. antiSMASH: the **rule** that nominated the protein, from the CDS's `gene_functions` line `biosynthetic (rule-based-clusters) <rule>: <component>` (`NRPS`, `T1PKS`, `terpene`, `NRP-metallophore`, `isocyanide-nrp`...; the `biosynthetic-additional` lines are components of a pathway, not nominations). FunBGCeX: one class of the protein's `core` (split on the commas outside parentheses). f-BGM: one family of `putative_core_enzyme`; `Other` names no core and is not recorded. |
| `original_id` | `string \| null` | No | The tool's id of the prediction the label came from (`ToolEvidence.original_id`): `region004` (from the region file's `region_number`), FunBGCeX's `BGC7`, f-BGM's `BGC_1`. |

### J. Sub-Entity: `CoreDomain` (`CoreEvidence.domain_architecture`)

One domain of a core protein, in protein order (N to C terminus: on the minus strand the highest coordinate comes first, as for `a_domains`).

| Field | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `source` | `string` | Yes | `antiSMASH` (an `aSDomain` of the NRPS/PKS domain module, `aSTool` `nrps_pks_domains`; the TIGRFam hits are not part of the architecture) or `FunBGCeX` (one token of the protein's `domain_organization`, e.g. `A`, `T`, `C`, `CT`, `KS`, `R/DKC`). |
| `name` | `string` | Yes | antiSMASH: the `aSDomain` qualifier (`AMP-binding`, `PP-binding`, `PCP`, `Condensation`, `PKS_KS`...). FunBGCeX: the token. |
| `start` | `integer \| null` | No | 1-based inclusive on the scaffold: the region file's own number shifted by its `Orig. start` (T150). `null` for a FunBGCeX token (the file records the order only). |
| `end` | `integer \| null` | No | As `start`. |
| `strand` | `integer \| null` | No | The `aSDomain` feature's strand, `0` when it has no single strand; `null` for a FunBGCeX token. |
| `subtype` | `string \| null` | No | antiSMASH's `domain_subtypes` qualifier (`Iterative-KS`, `Condensation_DCL`, `cMT`...). |
| `domain_id` | `string \| null` | No | antiSMASH's `domain_id` (`nrpspksdomains_AFUA_6G09610_AMP-binding.1`), the key `modules` and `integrity.checks` use. |

### K. Sub-Entity: `CoreModule` (`CoreEvidence.modules`)

An antiSMASH `aSModule` record, as the region GenBank wrote it. A module belongs to the protein that carries its first domain: a module split between two genes is listed on that one, and `locus_tags` names both.

| Field | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `type` | `string` | Yes | antiSMASH's: `nrps`, `pks` or `unknown`. |
| `complete` | `boolean \| null` | No | `true` for the `complete` flag, `false` for `incomplete`, `null` when antiSMASH wrote neither. |
| `starter` | `boolean` | Yes | The `starter_module` flag. |
| `final` | `boolean` | Yes | The `final_module` flag. |
| `iterative` | `boolean` | Yes | The `iterative` flag (antiSMASH's own signal of an iterative PKS module). |
| `domains` | `list[string]` | Yes | The names of the module's domains in protein order. |
| `locus_tags` | `list[string]` | Yes | Every protein the module names. |
| `start` | `integer` | Yes | 1-based inclusive on the scaffold. |
| `end` | `integer` | Yes | As `start`. |
| `strand` | `integer` | Yes | `1`, `-1` or `0` (not recorded). |

### L. Sub-Entity: `CoreModuleCounts` (`CoreEvidence.module_counts`)

The A-T modules of one protein, counted by two sources. The initiation module counts (decision D7: a dipeptide synthetase `A-T-C-A-T` has two). An **antiSMASH** A-T module is an `aSModule` of type `nrps` whose domains hold an adenylation domain (`AMP-binding` or `A-OX`) and a carrier protein (`PCP`, `PP-binding`, `ACP`, `ACP_beta` or `PKS_PP`): these two sets are antiSMASH's own (`ADENYLATIONS` and `CARRIER_PROTEINS` of `detection/nrps_pks_domains/module_identification.py`, 8.0.4). The **FunBGCeX** count is the number of adjacent `A`, `T` tokens in the protein's `domain_organization`.

| Field | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `antismash` | `integer \| null` | No | The count by antiSMASH; `0` when antiSMASH saw the protein and found no A-T module; `null` when it did not (no region GenBank, or the protein is not a CDS of it). |
| `funbgcex` | `integer \| null` | No | The count by FunBGCeX; `null` when the protein has no FunBGCeX domain order (FunBGCeX writes one only for a protein with a KS or an A domain). |
| `agree` | `boolean \| null` | No | `antismash == funbgcex`; `null` unless both exist. |

Real values (the approved appendix): demo `NC_007199.1` BGC_007 3 / 3 (`AFUA_6G09610` `C-A-T-E` 1 / 1 and `AFUA_6G09660` `A-T-C-A-T-C-T` 2 / 2), BGC_008 4 / 4, `Rickiella_edulis` BGC_027 4 / 4, `GCF_000585535.1` BGC_019 3 / 3 and BGC_052 **1 / 2** (the one disagreement: antiSMASH's second module is a condensation domain and a carrier, no A).

### M. Sub-Entity: `CoreIntegrity` (`CoreEvidence.integrity`)

Are the catalytic domains of the protein intact? antiSMASH's `active_site_finder` (run because BGC Mining passes `--asf`) covers **PKS domains, thioesterases and p450s only**: there is no check for an NRPS A, T or C domain, so an NRPS is `not_assessed` (decision D16). The flag never gates a route by itself; a PKS never assembles.

| Field | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `flag` | `string` | Yes | FunSuite's reading of the checks of the protein's `PKS_*` domains: `failed` when any sentence ends a part in `: False` (antiSMASH writes `catalytic triad H,G,P found: False`), `passed` when there is a `: True` part and no `False`, else `not_assessed` (an NRPS, a protein with no `PKS_*` check, or only inconclusive ones). Default `not_assessed`. |
| `checks` | `list[CoreIntegrityCheck]` | Yes | The pairings of antiSMASH's `modules["antismash.modules.active_site_finder"].pairings` for the protein's domains, in protein order, each with the `aSDomain` name and antiSMASH's sentences unchanged (`CoreIntegrityCheck`: `domain_id`, `domain`, `findings`). Includes the checks that do not drive `flag` (an `ACP` or `Thioesterase` of an NRPS). Empty when the antiSMASH run wrote no JSON or the module found nothing. |

Real value: demo BGC_009 `AFUA_6G13930` (HR-PKS): KS cysteine and histidines found, AT serine found, DH triad `found: False`, so `failed`. Each check is a `CoreIntegrityCheck` ([§7.N](#n-sub-entity-coreintegritycheck-coreintegritychecks)).

### N. Sub-Entity: `CoreIntegrityCheck` (`CoreIntegrity.checks`)

What antiSMASH's `active_site_finder` wrote for one domain of a core.

| Field | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `domain_id` | `string` | Yes | The pairing's domain id, a `domain_id` of `CoreEvidence.domain_architecture`. |
| `domain` | `string \| null` | No | The `aSDomain` name of that domain (`PKS_KS`, `PKS_AT`, `PKS_DH`, `PKS_KR`, `ACP`, `Thioesterase`...). |
| `findings` | `list[string]` | Yes | antiSMASH's sentences, unchanged (`found active site cysteine: True, scaffold matched GSSS: True`, `(Methyl)Malonyl-CoA specificity inconclusive`). |

### O. Sub-Entity: `PredictorCall` (`ADomainFeature.predictor_calls`)

One predictor's call on a catalytic domain (T227, decision D17: "any predictor call counts; confidence as given, `null` allowed; record which predictors called each domain"). `ADomainFeature.tool` / `method` stay the single producer of the headline `predicted_substrate`; `predictor_calls` lists every predictor that called the domain, the headline's included, so that the routing can tell a domain nobody called from one two predictors called differently. The Stachelhaus-NN lookup is made for every A domain of the `ensemble` and `raichu` engines, also where antiSMASH had called it (it is a cheap in-process lookup that changes no headline); `--engine antismash` consults antiSMASH only, and `--engine maspr` leaves A domains to MASPR.

| Field | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `tool` | `string` | Yes | The predictor: `antiSMASH_NRPSPredictor`, `antiSMASH_PKSPredictor`, `Stachelhaus-NN`, `MASPR`, `PARAS` / `PARASECT` (T243, `--paras`), or the `tool` column of an external predictions file (`external_predictions` when absent). |
| `method` | `string \| null` | No | Provenance label, see [§0](#0-provenance-the-method-field): `funsuite-heuristic:stachelhaus-nn` for Stachelhaus-NN, `upstream:maspr@<commit>` for MASPR, `upstream:paras@2.0.2-zenodo-18682178` / `upstream:parasect@2.0.2-zenodo-18682178` for PARAS / PARASECT (the PyPI release of the code and the Zenodo record of the models), the file's `method` column for an external call, `null` for antiSMASH (version not recorded yet). |
| `substrate` | `string` | Yes | The predictor's call. A domain it did not call has no entry. |
| `confidence` | `float \| null` | No | As the predictor gave it: antiSMASH's constant `1.0` for any non-`X` consensus (`chemical_structure.py`, the harvest), Stachelhaus-NN's similarity (not a calibrated probability), `null` for MASPR (a ranking, no probability), PARAS's vote fraction or PARASECT's interaction probability for its top substrate (named by `score_kind`, never rescaled). No consumer reads any of them as a probability, and no two predictors' numbers are compared. |
| `rank` | `integer` | Yes | The position of the call in the order of preference the engine applies, from `1`: an external predictions file's call first, then antiSMASH's, then Stachelhaus-NN's (under `--engine maspr`, MASPR's), and PARAS's **last** (T243, the user's decision of 2026-10-19: after antiSMASH and MASPR, after every call the run already made). `rank` 1 is the call that became the domain's headline (`predicted_substrate`, `tool`): PARAS's only for a domain no other predictor called. The structure's headline uses another rank for the domain only where `raichu_details.modules[]` says `chemical-structure-first-drawable-call` (T238), which takes PARAS's call only where no earlier call can be drawn. |
| `score_kind` | `string` | No | T243: what `confidence` is, written only by a predictor that records it: `vote_fraction` (PARAS: the proportion of its 1000 trees that vote for the substrate; the numbers of one domain sum to 1) or `interaction_probability` (PARASECT: one binary prediction per substrate; they do not sum to 1). **Absent** (not `null`) on every other call. |
| `alternatives` | `list[PredictorAlternative]` | No | T243: the predictor's own next-ranked substrates after its call ([§7.O2](#o2-sub-entity-predictoralternative-predictorcallalternatives)): PARAS's top 5 after the call (ranks 2 to 5). D19 adds them to the alternative assemblies after the headline tool's recorded top-k, one candidate at a time and only while the combinations fit the cap (`assembly_alternatives.DomainCalls.top_k`). **Absent** on every other call. |

Reading an older report: before T227 `predictor_calls` is not written; a domain loads with `[]`, and its headline fields are what they were. Before T243 no call carries `score_kind` or `alternatives`; such a call loads with `null` and `[]`, and is serialised without the two keys, so it is written back byte for byte.

### O2. Sub-Entity: `PredictorAlternative` (`PredictorCall.alternatives`)

One substrate a predictor ranked below its call (T243). Written by PARAS / PARASECT only.

| Field | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `substrate` | `string` | Yes | The substrate as the predictor wrote it (PARAS's words: `leucine`, `anthranilic acid`). |
| `confidence` | `float \| null` | No | The predictor's own number for it, the same quantity as the call's (`score_kind` of the call), never rescaled. |
| `rank` | `integer` | Yes | Its place in the predictor's own ranking: the call is rank 1, so the first alternative is `2`. |

### P. Sub-Entity: `RouteReason` (`route_reasons` of a core or a record)

One reason behind a route (T228). `TierAStructurePrediction.route_reasons` lists the reasons of the locus and of every core, each once; `CoreEvidence.route_reasons` those of one core. A reason that explains a failure and one that only records a fact look the same: the route says which was decisive. The reasons are FunSuite's reading (`route_method`), written in the repository's words, not an upstream tool's.

| Field | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `code` | `string` | Yes | The reason code. Some carry a detail after the first colon: `iterative_nrps_signature:label:NRP-metallophore`, `iterative_nrps_signature:accession:BGC0000342`, `iterative_nrps_signature:funbgcs:FBGC00374`, `unclassified_label:<tool>:<label>`, `tools_disagree:<labels>`, `evidence_missing:<file>`. The codes are in the table below. |
| `gate` | `string \| null` | No | The gate it comes from, `G1` to `G6` (design §5), or `null` for a reason that is not a gate's. |
| `core` | `string \| null` | No | The locus tag it is about; `null` for the locus, or for the NRPS assembly line as a whole (all `NRPS_MODULAR` proteins of a locus are one group: its reasons are on each of them). |
| `message` | `string` | Yes | The sentence a reader sees: what was found, with the numbers. |

| Code | Gate | Route it causes | Meaning |
| :--- | :--- | :--- | :--- |
| `class_route` | | the class's own | The labels that named the protein, the class they resolved to and its route (`antiSMASH T1PKS, FunBGCeX HR-PKS -> PKS_HR: B_HOMOLOGY`). |
| `no_core_enzyme` | | `SKIP` | No routing tool named a core (CoreFinder's and icsbgc's classes route nothing, decision D10). |
| `no_scaffold_forming_core` | | `SKIP` | The only cores are prenyl diphosphate synthases or primary-metabolism rules. |
| `class_vote_noted` | G6 | none | A `SKIP` locus has a CoreFinder product class other than `Other`; it is recorded and routes nothing. |
| `module_count_below_min` | G1 | `REVIEW` | Fewer A-T modules (initiation module counted) than `min_at_modules` (2) in the NRPS assembly line. |
| `module_count_sources_disagree` | G1 | `REVIEW` (`B_HOMOLOGY` if G3 fails) | antiSMASH's `aSModule` and FunBGCeX's domain order count a different number of A-T modules (D7). |
| `no_module_evidence` | G1 | `REVIEW` | Neither source counted the modules. |
| `integrity_not_assessed` | G2 | none | The catalytic integrity of an NRPS is not assessed (antiSMASH's active-site finder covers PKS, thioesterase and p450 only): a pass, shown wherever an `A_ASSEMBLE` route is (D16). |
| `iterative_nrps_signature:...` | G3 | `B_HOMOLOGY` | A curated iterative NRPS: antiSMASH's `NRP-metallophore` label on the locus, an **active** MIBiG accession of table G3a (`docs/chemical_structure_routing_mapping.md`) whose hit holds the core's own locus tag (version suffix stripped, no similarity threshold), or an **active** FunBGCs id of table G3b as FunBGCeX's similar BGC. |
| `iterative_risk_unknown` | G3 | none | No curated iterative NRPS matched (`iterative_risk` `unknown`; not a statement that the NRPS is collinear). |
| `contig_edge` | G4 | `REVIEW` | The antiSMASH region touches a contig edge. |
| `no_antismash_region` | G4 | `REVIEW` | No antiSMASH region holds the NRPS line, so the contig edge cannot be assessed. |
| `a_domain_uncalled` | G5 | `REVIEW` | An A domain of the line has no call from any predictor, or no A domain record exists. Read only when G1, G3, G4 and G6 leave the line a candidate. |
| `class_vote_conflict` | G6 | `REVIEW` for an assembly candidate, else none (a flag) | A CoreFinder product class has no counterpart among the routed classes of the locus (decision D10). It is the reason of the route only when a core lists it (the gate that made the NRPS assembly line `REVIEW`); at the locus level, where no core lists it, it is a flag (`... (a flag; the route is unchanged)`) beside a route the class decided, and neither `metadata.reason` of a bypassed record nor `structure_route_reason` of Chemical Classification and Bioactivity & Properties carries it (`structure_routing.explaining_reasons`, T240, T242). |
| `evidence_missing:<file>` | | `REVIEW` for an assembly candidate | A file the evidence is read from was there and could not be read (a `routing-evidence` warning says why). |
| `tailoring_not_modelled` | | none | Recorded with `A_ASSEMBLE`: no tailoring reaction is declared, the backbone only. |
| `tool_disagreement` | | none | The same protein was called an NRPS and an NRPS-like enzyme; its domain order decided (a condensation domain: `NRPS_MODULAR`; none: `NRPS_LIKE`). |
| `tools_disagree:<labels>` | | `REVIEW` | The same disagreement and no domain order to settle it. |
| `unclassified_label:<tool>:<label>` | | `REVIEW` | A routing tool wrote a label the approved mapping has no row for (a newer tool version); a `routing-mapping` warning is recorded. `unclassified_label:none`: a core no label names (cannot come from the harvest). |
| `bacterial_type_profile` | | `REVIEW` | A bacterial/archaeal profile fired in a fungal genome (decision items 19, 27, 29). |
| `lone_tailoring_prenyltransferase` | | `REVIEW` | The only core is a tailoring prenyltransferase (item 21). |
| `no_precursor_orf` | | `REVIEW` | A fungal RiPP enzyme was named and no precursor ORF (FunBGCeX `RiPP PP`) was found (item 28). |
| `excluded_from_roll_up` | | none | A non-scaffold core (DMATS, tailoring prenyltransferase, prenyl diphosphate synthase, primary-metabolism rule) left out of the roll-up while a scaffold-forming core exists. |
| `metallophore_component` | | none (no route) | A protein only `NRP-metallophore` named, with no adenylation or condensation domain: a siderophore-pathway component, not a core. |
| `component_without_core` | | `REVIEW` | The `NRP-metallophore` rule fired and no protein of the locus is an NRPS core to route. |

### Q. Sub-Entity: `RouteContribution` (`CoreEvidence.contributions`)

One route a core adds to the locus (T228). A protein usually adds one: its class and the route of that class. It adds two when it carries two classes (`A1O5_05364` of `GCF_000585535.1`: `ICS` `B_CLASS` and `NRPS_LIKE` `A_PARTIAL`) or when it is one fused PKS-NRPS protein (`PKS_NRPS_FUSED`: its PKS part `B_HOMOLOGY`, and its NRPS module as a second contribution with `part` `nrps_module`, `A_PARTIAL`; the module never raises the locus and never makes it mixed). Since T237 that second contribution is acted on: in a `B_HOMOLOGY` locus the A domain(s) of that protein are called by the A-domain predictors and recorded in `a_domains` (substrate only, `low_confidence`, no SMILES, no RAIChU); in a `B_CLASS` or `REVIEW` locus the contribution is recorded and nothing is called (the design gives those routes no A-domain call).

| Field | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `canonical_class` | `string` | Yes | The class, a name of the approved mapping. |
| `structure_route` | `string` | Yes | `A_ASSEMBLE`, `A_PARTIAL`, `B_HOMOLOGY`, `B_CLASS`, `REVIEW` or `SKIP`. For an `NRPS_MODULAR` contribution it is the outcome of gates G1 to G6 on the whole assembly line (all NRPS proteins of the locus), not of this protein alone. |
| `part` | `string` | No | `protein` (default) or `nrps_module` (the NRPS module of a fused PKS-NRPS protein). |
| `scaffold_forming` | `boolean` | No | The class's flag in the approved mapping (default `true`). `false` for `TERPENE_PRECURSOR`, `INDOLE_DMATS`, `PT_TAILORING` and `PRIMARY_OR_ACCESSORY`: left out of the roll-up while a scaffold-forming core exists. An unclassified label (`OTHER`) is recorded `true`: an unknown label must reach the roll-up as `REVIEW`. |

### R. Sub-Entity: `RoutingProvenance` (`ChemicalStructureReport.routing`)

Which table and which parameters routed a Chemical Structure report (T228), so that a report says how it was classified.

| Field | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `mapping_sha256` | `string` | Yes | sha256 of the canonical JSON of the class table and the three label tables (`routing_mapping.MAPPING_SHA256`): 26 classes, 103 antiSMASH 8.0.4 rules, 32 FunBGCeX 1.0.1 labels, the 7 f-BGM families and `Other`. |
| `iterative_list_sha256` | `string` | Yes | sha256 of the canonical JSON of the two iterative-NRPS lists of gate G3 (table G3a: the MIBiG accessions with their `active` / `inactive` / `excluded` / `not_listed` status; table G3b: the FunBGCs ids) and the label nominator (`routing_mapping.ITERATIVE_LIST_SHA256`). |
| `mapping_source` | `string` | Yes | The approved file the tables were taken from: `docs/chemical_structure_routing_mapping.md` (approved 2026-10-08, card T226). The tables are code data (`routing_mapping.py`) that a unit test keeps equal to that file row for row. |
| `min_at_modules` | `integer` | Yes | `TOOL_DEFAULTS["structure_routing"]["min_at_modules"]`: gate G1's least number of A-T modules, 2 (D7). |
| `assembly_cap` | `integer` | Yes | `TOOL_DEFAULTS["structure_routing"]["assembly_cap"]`: the most RAIChU assemblies one BGC may cost where its predictors disagree, the headline's included, 8 (D17). Read by the search for alternatives (T234, [§7.U](#u-sub-entity-alternativessearch-tierastructurepredictionalternatives_search)): up to it every combination is assembled, above it none. |
| `method` | `string` | Yes | `funsuite-heuristic:structure-routing`. |

`min_at_modules` and `assembly_cap` are constants of the code, not options: no command-line flag, no `config/config.yaml` key. A web job records them in its `metadata.parameters` from T235.

### S. Sub-Entity: `AnalogHit` (`TierAStructurePrediction.analog_hit`)

The closest characterised cluster of a BGC, **by name only** (T229, decision D4). A separate object, never a structure: `funsuite setup` downloads no MIBiG structures and the FunBGCs database holds none, so an analog hit is a reference accession, the compound name and the tool's own similarity, nothing more. A later card may add structures. It is recorded on every record that has a hit, `A_ASSEMBLE` to `SKIP`; it never fills `predicted_structure_smiles`, and what the route does with it is the route's matter (`B_HOMOLOGY` and `B_CLASS` loci show it as their closest reference, design §3.2).

There are two sources, told apart by the **accession** and never by the field they were stored in: `ConsolidatedBGC.mibig_top_hit` is a MIBiG KnownClusterBlast hit, `ConsolidatedBGC.funbgcs_similar_bgc` is FunBGCeX's "Similar BGC" (an id of the FunBGCs database, `FBGC#####` or `FPROT#####`; [§5.A](#a-sub-entity-funbgcssimilarbgc-consolidatedbgcfunbgcs_similar_bgc)), and a report written before T134 holds a FunBGCs entry **inside** `mibig_top_hit` (`is_funbgcs_accession`): it is returned as the FunBGCs entry it is (7 of the 116 BGCs: demo BGC_003 and 005, `Rickiella_edulis` BGC_003, 015, 017, 027 and 036). A BGC with both has two entries, the MIBiG one first (`GCF_000585535.1` BGC_012, 014, 028, 042 and 052); a FunBGCs id found in both fields is listed once. Every value is the stored one: nothing is derived, looked up or compared.

| Field | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `source` | `string` | Yes | `mibig_knownclusterblast` (antiSMASH's KnownClusterBlast, or FunSuite's search with the same algorithm) or `funbgcex_similar_bgc` (FunBGCeX's Similar BGC against the FunBGCs database). |
| `accession` | `string` | Yes | As stored: a MIBiG accession keeps its version (`BGC0002162.3`); a FunBGCs id is `FBGC00372` / `FPROT00007`. Compared without the `.N` suffix where a gate matches it (G3), but stored whole. |
| `name` | `string` | No | The compound name: MIBiG's `description` (`sesterfisherol/sesterfisheric acid/...`), FunBGCeX's `Metabolite from similar BGC` (`""` when it wrote `-`). A name, not a statement that this BGC makes it. |
| `cluster_type` | `string \| null` | No | The MIBiG class the KnownClusterBlast database writes (`terpene`, `NRPS:Type I`, `PKS`, ...); `null` for a FunBGCs entry (`allBGCs.csv` carries no reference class). |
| `similarity` | `integer \| float \| null` | No | The tool's number, unchanged: KnownClusterBlast's cluster similarity (an integer percent, [§5](#5-sub-entity-mibighit)) or FunBGCeX's `Similarity score` (one decimal). `null` when the source has none (a legacy MIBiG record written before T41 holds `funsuite_synteny_score` instead). |
| `similarity_basis` | `string \| null` | No | Which number `similarity` is, because the two are never compared: `knownclusterblast_cluster_similarity` or `funbgcex_similarity_score`; `null` when `similarity` is `null`. |
| `scope` | `string` | No | Always `cluster`: neither source is per core enzyme (the MIBiG hit lists the genes it scored in `mibig_top_hit.synteny_genes`, FunBGCeX's names none). |
| `structure` | `null` | No | Always `null`: an analog hit has no structure. |
| `method` | `string \| null` | No | The source record's provenance label ([§0](#0-provenance-the-method-field)): `upstream:antiSMASH@<version>` or `upstream:antismash-kcb-algorithm@8.0.4` for the MIBiG hit, `upstream:funbgcex@<version>` for the FunBGCs entry; `null` if the record carries none. |

Reading an older report: before T229 `analog_hit` is not written and loads as `[]`. The sources are in the report anyway (`mibig_top_hit`, `funbgcs_similar_bgc` of the consolidated JSON); `funsuite chemical-structure` on the sample writes the new field.

### T. Sub-Entity: `HintSmiles` (`TierAStructurePrediction.hint_smiles`)

antiSMASH's own core structure of the BGC's region, **recorded and never used** (T229, decision D15). antiSMASH's `nrps_pks` module writes, for each candidate cluster of an NRPS/PKS region, a SMILES it builds by chaining the consensus substrate of every module in the gene order it found: `modules["antismash.modules.nrps_pks"].region_predictions[<region number>]` of the antiSMASH JSON, a list of `{sc_number, polymer, docking_used, smiles, ordering}`. Chemical Structure reads it from that JSON, never from the GenBank `cand_cluster` qualifier (Biopython cuts a long one), for the region the BGC reads (the region RAIChU reads: `<record id>.region<NNN>.gbk` selects record and number), in the same pass as the `active_site_finder` checks. A region the JSON has no prediction for, a missing JSON, a BGC without a region and a prediction antiSMASH left empty (`""`: 4 regions of the author's host) give no hint; an unreadable JSON is a `routing-evidence` entry of `chemical_structure_warnings` ([§7.F](#f-sub-entity-chemicalstructurewarning-chemical_structure_warnings)).

A hint is **not a prediction**. It uses every module once, in order, so it assumes the module architecture is collinear: that is false for an iterative PKS, and for a hybrid it is a guess (`collinearity_assumed` is always `true`). A module whose substrate nobody called is a wildcard atom (`[*]`): 25 of the 33 BGCs with a hint hold only such fragments (`C([*])C(-O)` for an HR-PKS, `NC([*])C(=O)O` for an NRPS-like with an unknown substrate), 8 hold a whole SMILES. The wildcard atoms are counted on the structure PIKAChU parses (Chemical Structure runs in `funsuite-raichu`, which has no RDKit; never by searching the string for `*`, T113). A hint never fills `predicted_structure_smiles`, is never given to BGC-MAP, NP-Classifier, ClassyFire, the PIKAChU mass, ADMET-AI or Deep-PK (`withheld`), and no component shows it as predicted: the Chemical Structure tab shows it as text, labelled as antiSMASH's hint, with a wildcard fragment flagged from `structure_completeness` (T236), and since T245 with PIKAChU's drawing of it under the same title, in the hint block only. It is recorded for every route that has one: `B_HOMOLOGY` 16, `A_PARTIAL` 11, `B_CLASS` 5, `A_ASSEMBLE` 1 of the 33.

**The drawing (T245, decided 2026-10-19).** Chemical Structure draws each distinct hint SMILES of the run once with PIKAChU's own call, `pikachu.general.svg_from_smiles` (`structure_drawing.draw_smiles_svg` wraps it; FunSuite draws nothing), and writes it beside the report, `chemical_structure/hints/<bgc>_hint_<n>.svg` (`<n>`: the place of the SMILES among the BGC's distinct hint SMILES, from 1; the entries of one region with one structure share the file). PIKAChU's own SVG writer puts no date or random id in it, so a SMILES gives the same bytes on every run, and it draws a wildcard atom as a `*` label. A SMILES PIKAChU cannot parse, a structure with no atom (its parser is lenient) and an SVG with nothing drawn in it leave `svg` `null` with a `routing-evidence` entry in `chemical_structure_warnings` ([§7.F](#f-sub-entity-chemicalstructurewarning-chemical_structure_warnings)) naming the SMILES, its region and the reason. A drawing is not a score: the hint stays withheld from every consumer, and Chemical Classification and Bioactivity & Properties never read it. On the author's four samples all 33 BGCs with a hint are drawn (36 entries in 33 files, 25 of them fragments), none failed.

| Field | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `smiles` | `string` | Yes | antiSMASH's SMILES, unchanged and never empty. May hold `[*]`. |
| `polymer` | `string` | No | antiSMASH's `polymer` string: the chain it built, `(Phe - Ser) + (D-Trp)`, `(pk)`, `(X - X - X - X)` (`X` is a module with no call). |
| `region` | `string` | Yes | The antiSMASH region, `region004` (the number of the region GenBank, the key of `region_predictions`; the same form as `CoreSourceLabel.original_id`). |
| `candidate_cluster` | `integer` | Yes | The JSON's `sc_number`: the candidate cluster of the region the prediction is for. A region can have several, with the same structure (demo region 4: 4 and 5). |
| `ordering` | `list[string]` | No | The genes in the order antiSMASH assumed (`AFUA_6G09660`, `AFUA_6G09610`), as it names them. |
| `docking_used` | `boolean` | No | antiSMASH's `docking_used`: whether docking domains settled the gene order. The structure still assumes collinear modules. |
| `source` | `string` | No | Always `antismash.modules.nrps_pks.region_predictions`. |
| `collinearity_assumed` | `boolean` | No | Always `true` (decision D15). |
| `structure_completeness` | `StructureCompleteness \| null` | No | FunSuite's wildcard check of `smiles` ([§7.C](#c-sub-entity-structurecompleteness-tierastructurepredictionstructure_completeness)): `partial` with the number of wildcard atoms, else `complete`; `method` `funsuite-heuristic:wildcard-atom`, `toolkit` `pikachu-chem@<version>`. `null` when PIKAChU cannot parse the structure or cannot be imported (a `routing-evidence` warning says the second). |
| `withheld` | `dict[string, string]` | No | `{consumer: reason}` for `bgc_map`, `npclassifier`, `classyfire`, `molecular_weight`, `admet_ai` and `deeppk`: the same vocabulary as `metadata.withheld` ([§7.B](#b-sub-entity-tierastructureprediction)), kept on the hint because the record's own `metadata.withheld.bgc_map` speaks of its predicted SMILES. Each reason says that `hint_smiles` is antiSMASH's structure for an assumed collinear order, not one FunSuite predicted, and that no scorer or service is run on it. |
| `method` | `string` | Yes | `upstream:antiSMASH@<version>` from the `version` the JSON writes (`upstream:antiSMASH@unknown` if it writes none): the SMILES is antiSMASH's value. |
| `svg` | `string \| null` | No | PIKAChU's drawing of `smiles` (T245): a POSIX path relative to the sample's results tree (the parent of the report's directory, [§0b](#0b-path-fields-pointers-and-provenance)), `chemical_structure/hints/<bgc>_hint_<n>.svg`. `null` when PIKAChU could not draw it (a `routing-evidence` warning says why) or Chemical Structure wrote no report to draw beside; absent before T245. |
| `svg_method` | `string \| null` | No | Who drew it: `upstream:pikachu-chem@<version>`; `null` with `svg`. |

`svg_content` is not in the report: `GET /api/results` (`merge_step_reports`) adds the text of the `svg` file to each hint whose file is there and inside the sample's tree, for the hint block of the Chemical Structure tab, which shows it under the block's title and never on the structure canvas; a web job writes the merged dataset with it, as it does `raichu_product_svg_content`.

Reading an older report: before T229 `hint_smiles` is not written and loads as `[]`; `funsuite chemical-structure` on the sample writes it from the antiSMASH JSON that is still in `results/<sample>/antismash/`. Before T245 a hint has no `svg` and `svg_method` (they load as `null`), and the Chemical Structure tab shows it as text, as it did.

### U. Sub-Entity: `AlternativesSearch` (`TierAStructurePrediction.alternatives_search`)

What Chemical Structure did about the A domains whose predictors disagree (T234, decision D17). Gate G5 lets any predictor's call count (antiSMASH's consensus, a Stachelhaus-NN match, a MASPR ranking); where two give **different** substrates for one A domain, the headline assembly uses one of them and the others are worth a look. The record keeps the headline (`predicted_structure_smiles`) exactly as it was and assembles the other combinations with the same RAIChU, up to `assembly_cap` (8, `TOOL_DEFAULTS["structure_routing"]`, no option) assemblies per BGC in all, the headline's included.

**Which domains.** An A domain *disagrees* when its `predictor_calls` hold two substrates that differ: two spellings of one amino acid (`Ala`, `alanine`) do not, and one predictor alone disagrees with nobody, however many alternatives it recorded. A domain no predictor called is gate G5's `REVIEW`, not a domain of this search; an `AT` domain is never varied (a PKS never assembles). **Which options (the predictors' own calls first, T238 decision D19).** The substrates a disagreeing domain may take, in a fixed order: the substrate the **headline structure used** first (RAIChU's own record of the module, `raichu_details.modules`, so it is the substrate drawn even where RAIChU kept antiSMASH's value for a module its region file had resolved, and the first drawable call where the top call is one RAIChU cannot draw: the top call is then an option further down, a ranked alternative), then each predictor's call in the engine's order of preference (`predictor_calls`, rank 1 first); these are always options. Then the headline tool's recorded top-k (`alternative_substrates`, as recorded) is added **one substrate at a time and only while the product of the option counts of the disagreeing domains still fits within the cap**: the candidates are taken in the order recorded, one recorded rank at a time across the disagreeing domains in genomic and protein order (every domain's first recorded substrate, then every domain's second, ...), and a candidate that would push the product past the cap is **skipped** and named in that domain's `top_k_skipped` (the next candidate is tried only if it fits). Substrates RAIChU is **told the same thing** for are one option (and a recorded substrate that is an option's spelling is folded into it and costs nothing): the spellings of one amino acid, and every substrate RAIChU has no name for (antiSMASH's `4clBza`, `2clBza`, `hydrophobic-aliphatic`), which RAIChU draws as the same wildcard atom. **How many.** `combinations` is the product of the options of the disagreeing domains, the headline's own combination included. Up to the cap every combination is assembled (so a BGC costs at most `cap` RAIChU assemblies); above it **none** is, the headline stands alone and `combinatorial_cap_exceeded` is `true`: since the top-k is added only while it fits, that happens only when the predictors' own calls alone make more combinations than the cap (then every recorded top-k substrate is in `top_k_skipped`). **In which order.** The alternatives are ranked from 2 by the number of domains changed from the headline (fewest first), then by the option index of each disagreeing domain in genomic and protein order: nothing depends on a set's iteration order, so the same calls always give the same ranks.

| Field | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `cap` | `integer` | Yes | `TOOL_DEFAULTS["structure_routing"]["assembly_cap"]` in force: 8. |
| `domains` | `list[DisagreeingDomain]` | No | The A domains on which the predictors disagree, in genomic and protein order, each with its options ([§7.V](#v-sub-entity-disagreeingdomain-and-substrateoption-alternatives_searchdomains)); `[]` when they agree on every A domain. |
| `combinations` | `integer` | Yes | Every combination of the options, the headline's included; `1` when no domain disagrees. |
| `combinatorial_cap_exceeded` | `boolean` | Yes | `true` when `combinations` is above `cap` (since T238 only when the predictors' own calls alone exceed it): no alternative was assembled and `structure_alternatives` is `[]`. |
| `attempted` | `integer` | Yes | RAIChU assemblies made for the alternatives (including the ones that failed and the ones that repeated a molecule); `0` above the cap. |
| `not_tried` | `integer` | Yes | The combinations that were not assembled: `combinations` - 1 - `attempted` (the headline is the other one); `combinations` - 1 above the cap, `0` otherwise. |
| `duplicates_dropped` | `integer` | Yes | Attempted combinations whose SMILES equals the headline's or an earlier alternative's: RAIChU drew the same molecule, so it is not listed twice. Ranks stay contiguous. |
| `method` | `string` | Yes | `funsuite-heuristic:assembly-alternatives`: the choice of combinations is FunSuite's; each SMILES is RAIChU's. |

Reading an older report: before T234 neither this field nor `structure_alternatives` is written; they load as `null` and `[]`, and `funsuite chemical-structure` on the sample writes them from the predictors' calls already stored in `a_domains[].predictor_calls`.

### V. Sub-Entity: `DisagreeingDomain` and `SubstrateOption` (`alternatives_search.domains`)

`DisagreeingDomain`: `domain_id` (`string`, the `a_domains[].domain_id`), `locus_tag` (`string`), `options` (`list[SubstrateOption]`, at least two; option `0` is what the headline structure used: the top call, or the first call RAIChU can draw where the top call is one it cannot, T238) and `top_k_skipped` (`list[string]`, T238, decision D19: the substrates of the headline tool's recorded top-k, in the order recorded, that were not added as options because the combinations would then have exceeded `cap`; `[]` when none was refused and in a report written before T238, which loads with `[]`).

| `SubstrateOption` field | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `substrate` | `string` | Yes | The option's substrate as the first predictor (or recorded alternative) spelled it. |
| `raichu_substrate` | `string` | Yes | What RAIChU is told: its own substrate name (`alanine`, `tryptophan`), or its sentinel `**Unknown**` when it has none for this substrate. |
| `also_spelled` | `list[string]` | No | The other spellings folded into this option because RAIChU is told the same thing (`2clBza` beside `4clBza`; `isoleucine` beside `Ile`); spellings that differ by case only are not listed. |
| `predictors` | `list[PredictorCall]` | No | The `a_domains[].predictor_calls` whose substrate belongs to the option ([§7.O](#o-sub-entity-predictorcall-adomainfeaturepredictor_calls)), confidence as the predictor gave it (antiSMASH's constant `1.0` and the Stachelhaus similarity are not probabilities). `[]` when the option comes from the headline tool's recorded top-k alone, or is a headline substrate no predictor called. |

### W. Sub-Entity: `StructureAlternative` (`TierAStructurePrediction.structure_alternatives`)

One alternative assembly (T234). The headline structure is rank 1 and is not repeated here. **An alternative is not the predicted structure**: it is RAIChU's output for a different reading of the predictors' calls, recorded for the reader, with a T113 completeness flag, and **offered to no scorer, classifier or service** (`withheld`); no SVG is drawn for it, and Chemical Classification and Bioactivity & Properties read `predicted_structure_smiles` and nothing else (a test scans `src/` for the field name).

| Field | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `rank` | `integer` | Yes | From 2, contiguous (a combination that drew an earlier molecule is dropped, not skipped): fewest domains changed from the headline first, then by option index in genomic and protein order. |
| `choices` | `list[AlternativeChoice]` | Yes | One per disagreeing domain, in the order of `alternatives_search.domains`, the headline's option for a domain this alternative leaves alone: `domain_id`, `locus_tag`, `option` (the index into that domain's `options`, `0` = the headline's), `substrate`, `raichu_substrate` and `predictors`, repeated so that an alternative reads on its own. |
| `smiles` | `string \| null` | No | RAIChU's SMILES for those substrates, cyclic product first, else linear, as the headline's. `null` when RAIChU could not assemble the combination (`error`), or when its record of the assembly does not show a changed domain drawn with the substrate it was asked for (a SMILES is never kept under a combination it is not). |
| `cyclic_smiles` | `list[string]` | No | The cyclic products RAIChU wrote, as `predicted_structure_cyclic_smiles` does for the headline; `[]` without a SMILES. |
| `structure_completeness` | `StructureCompleteness \| null` | No | The T113 flag of `smiles`, counted on the structure PIKAChU parses ([§7.C](#c-sub-entity-structurecompleteness-tierastructurepredictionstructure_completeness)): a fragment (a wildcard atom for a module nobody could name) is kept and flagged `partial`; `null` without a SMILES. |
| `method` | `string \| null` | No | `upstream:raichu@<version>` when RAIChU produced the SMILES. |
| `error` | `string \| null` | No | Why there is no `smiles`, as `"<type>: <message>"` (T115): the RAIChU assembly raised, or the combination was not applied. Each one is also a `raichu-alternative` entry of `metadata.chemical_structure_warnings` ([§7.F](#f-sub-entity-chemicalstructurewarning-chemical_structure_warnings)). |
| `withheld` | `dict[string, string]` | No | `{consumer: reason}` for `bgc_map`, `npclassifier`, `classyfire`, `molecular_weight`, `admet_ai` and `deeppk`, the vocabulary of `metadata.withheld` and of `hint_smiles`: no scorer or service is run on an alternative. |

Reading an older report: see [§7.U](#u-sub-entity-alternativessearch-tierastructurepredictionalternatives_search).

---

## 8. BGC Annotate Entities

BGC Annotate (Step 2; [specification](bgc_annotate.md), decisions 31 and 38) annotates the genes of every consolidated BGC, and no others: every annotator emits **evidence rows**, and one rule-based reconciliation (T279) turns them into one **summary per gene** and one **per BGC**. T263 put the contract in code, T265 the runner (`funsuite bgc-annotate`, the rule `bgc_annotate`) and T266 its stage in a web job (beside Chemical Structure); the annotator cards T267-T279 build the annotators: `antismash_harvest` (T267), `interproscan_ingest` (T268, its rows and qualifiers in `docs/bgc_annotate.md` §12) and `context_ingest` (T269: the CoreFinder labels, BiG-SCAPE families, MIBiG and FunBGCs hits, miners' core genes and starfish captains of the consolidated report, §13 there) are built, and a run with no annotator writes only a `BgcAnnotateReport` with status `no_annotator_run` (no tool run, no evidence row, no summary). Everything the step writes is under `results/<sample>/bgc_annotate/` (`src/funsuite_bgc_np/step_reports.py`):

| Path | Holds |
| :--- | :--- |
| `bgc_annotate.json` | the report, `BgcAnnotateReport` (§8.I): the gene and BGC summaries, the tool runs, the vocabulary and reconciliation versions, the step's warnings |
| `evidence/<annotator>.tsv` | one gene-evidence table per annotator: `AnnotationEvidence` gene rows (§8.A), `locus_tag` first |
| `evidence/<annotator>.bgc.tsv` | one BGC-evidence table per annotator that has BGC rows, `bgc_id` first |
| `raw/<annotator>/` | the upstream tool's own output files, unchanged, for an annotator that runs a tool: one directory per chunk of proteins (`raw/<annotator>/<chunk>/`) and `bgc/` for its BGC rows (T265) |
| `cache/<annotator>/` | the runner's cache (T265), not a consumer's input: `manifest.json` (the annotator, its tool, `tool_version`, the databases, the parameters and their sha256, `cache_key`, and the chunks) and `chunks/<chunk>.json` (the rows of every protein the chunk searched, `[]` for a protein with no hit), `bgc.json` for BGC rows. A chunk file is written whole; a re-run uses the chunks of the same cache key and searches only the proteins none of them holds |

**How the summaries reach "the consolidated report" (decision 31).** BGC Annotate runs in parallel with Chemical Structure, which reads `consolidated/fungi_bgc_consolidated.json`, so it never writes that file (`docs/pipeline_five_steps.md` §5): two writers of one file are one file written by two Snakemake rules, and a race in a web job. The summaries are written in BGC Annotate's own report, and the server's merge (`merge_step_reports`, the merge that already brings the Chemical Structure, Chemical Classification and Bioactivity & Properties records) puts them into the dataset the web reads (`GET /api/results`): each `GeneAnnotation` becomes the `annotation` of its gene in every BGC it names (`GeneFeature.annotation`, §3), each `BgcAnnotationSummary` the `annotation` of its BGC (`ConsolidatedBGC.annotation`, §2), every field present (`model_dump`). The report is validated whole against `BgcAnnotateReport` first: one that breaks the contract is a merge failure (nothing of it is merged, `GET /api/results` answers 500 with the reason, a web job fails); a summary that names a gene or a BGC the dataset does not hold (the report was written for another BGC Mining run of the sample) is not placed, and one warning says how many and to re-run BGC Annotate. On disk the consolidated report holds `annotation: null` for every gene and BGC; a web job's one write of the merged dataset at its end (`enrich_consolidated_json`) carries the summaries, as it carries the other steps' records. Nothing reads the evidence tables or raw outputs but BGC Annotate itself and its exports (T280): a BGC's own BGC-level rows reach the dataset in its summary (`context_rows`).

**Strict records.** Unlike the older models, the BGC Annotate models refuse a key they do not declare (`extra="forbid"`): the contract is new, so an unknown key is a writer's mistake, never an older report. A report written before the five-step layout need not load (decisions 30, 31, 34). Lists of ids (`bgc_ids`, `evidence_ids`, `tools_run`, the TF and TC families) are sorted and hold each value once, so a re-run writes the same bytes (spec §2.6).

**The sequence key and the evidence id** (`src/funsuite_bgc_np/annotation_contract.py`). A protein's sequence key (`seq_key`) is the lower-case hexadecimal sha256 of the UTF-8 bytes of its translation after removing all whitespace, upper-casing and removing one terminal `*` (`sequence_key`); a translation that is missing, empty after that, or holds an internal `*` has no key (`NoUsableTranslation`, whose message is the reason): the gene is reported at `E5` / `unknown` with the flag `no_usable_translation` and no annotator runs on it. The key is internal: every consumer-facing table leads with the gene's identity. An evidence id is the first 20 hexadecimal digits of `sha256("annotator|seq_key|feature_type|feature_id|q_start|q_end|tool_version|db_version")` (a BGC row hashes `bgc_id` in place of `seq_key`; a value not recorded is the empty string, an integer is written in decimal: `evidence_id_for`), so the rows of one protein at several locus tags share it and the model refuses a row whose id is not the hash of its own fields.

### A. Sub-Entity: `AnnotationEvidence` (`evidence/<annotator>.tsv`, `evidence/<annotator>.bgc.tsv`, `BgcAnnotationSummary.context_rows`)

One feature an annotator found (spec §3.1, §3.2). A **gene row** is written once per locus tag that carries the protein's sequence key; a **BGC row** has `bgc_id` and no `locus_tag`, `protein_id` or `seq_key`. A value that is not recorded is `null` (an empty cell), never an invented default, and a row exists only when something was computed: "not computed" is said by the tool run (§8.F) and the gene's `tools_run`, never by a row. The tables write the fields in this order (`GENE_EVIDENCE_COLUMNS`; a BGC table puts `bgc_id` first, `BGC_EVIDENCE_COLUMNS`), sorted by `bgc_id`, `locus_tag`, `annotator`, `feature_type`, `feature_id`, `q_start` (`AnnotationEvidence.sort_key`); a cell is the empty string for `null`, `bgc_ids` joined by `;`, a number in Python's shortest form and `qualifiers` as compact JSON with sorted keys (`AnnotationEvidence.tsv_values`).

| Field | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `bgc_id` | `string \| null` | BGC row | The consolidated id of the BGC a BGC row describes (the first column of a `.bgc.tsv`); `null` on a gene row. |
| `locus_tag` | `string \| null` | Gene row | The gene's identity, as the input file gives it (the first column of a gene table); `null` on a BGC row. |
| `protein_id` | `string \| null` | No | The protein id as the input file gives it; `null` on a BGC row. |
| `bgc_ids` | `list[string]` | Yes | The consolidated ids of every BGC that lists the gene, sorted (`;`-joined in the TSV); a BGC row's is `[bgc_id]`. |
| `evidence_id` | `string` | Yes | The 20-digit hash above. |
| `seq_key` | `string \| null` | Gene row | The protein's sequence key (internal, for joins); `null` on a BGC row. |
| `annotator` | `string` | Yes | The annotator that wrote the row, an id of the vocabulary (§8.J); never `annotation_reconcile`, which writes no row. |
| `tool` | `string` | Yes | The upstream tool, or `funsuite` for a FunSuite rule (exactly the rows whose `method` is `funsuite-heuristic:`). |
| `tool_version` | `string` | Yes | Captured from the running tool (the pinned version when it exposes none, §8.F); the version of an `upstream:` `method`. |
| `db_name` | `string \| null` | No | The database searched; given with `db_version` or not at all. |
| `db_version` | `string \| null` | No | Its release as installed by `funsuite setup`. |
| `method` | `string` | Yes | Provenance (§0): `upstream:<tool>@<version>` for the tool's value, `funsuite-heuristic:<name>` for a FunSuite rule; never `not_computed`. |
| `feature_type` | `string` | Yes | A feature type of the vocabulary (§8.J) that has the row's scope and that `annotator` emits; anything else is refused (`annotation_contract.check_feature_type`). |
| `feature_id` | `string` | Yes | The stable id: `PF00067`, `IPR001128`, `2.A.1.2`, `GT2`, `S09.A01`, `EC:1.14.14.1`, `K00001`, `<db>:<accession>`. |
| `feature_label` | `string \| null` | No | The human-readable name the source gives. |
| `q_start` | `integer \| null` | No | 1-based inclusive start on the protein (a BGC row: on the genome, with the qualifier `"coord_system": "genome"`); given with `q_end`, `q_start <= q_end`. |
| `q_end` | `integer \| null` | No | 1-based inclusive end. |
| `score` | `float \| null` | No | The tool's own score; given with `score_kind`. |
| `score_kind` | `string \| null` | No | What `score` is (`bitscore`, `probability`, ...). |
| `evalue` | `float \| null` | No | E-value, `>= 0`. |
| `identity` | `float \| null` | No | 0 to 1. |
| `q_coverage` | `float \| null` | No | Query coverage, 0 to 1. |
| `t_coverage` | `float \| null` | No | Target coverage, 0 to 1. |
| `evidence_class` | `string` | Yes | The evidence class (§8.J) the vocabulary gives the feature type from this annotator. |
| `level_hint` | `string` | Yes | `E1` to `E5`: the annotator's proposal under spec §5; reconciliation decides the level. |
| `qualifiers` | `dict[string, any]` | Yes | A JSON object, `{}` allowed; each annotator's card documents its keys. |

### B. Sub-Entity: `GeneAnnotation` (`GeneFeature.annotation`, `BgcAnnotateReport.genes`)

What reconciliation decided for one gene (spec §2.2), each value traceable to the rows in `evidence_ids`. The rules of spec §5 and §6 that a single record can show are checked by the model: a gene is at `E5` exactly when its role is `unknown`, and a gene with no evidence row is at `E5`; a `reaction_class` needs `E1` (P1); `E1` needs integrity `competent` or `not_applicable` (P16) and `E2` needs `competent`; `housekeeping_likely` needs the flag `housekeeping_candidate` (P4); a gene flagged `no_usable_translation` is `E5` / `unknown` and was searched by no annotator.

| Field | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `locus_tag` | `string` | Yes | The gene's identity. |
| `protein_id` | `string \| null` | No | As the input file gives it. |
| `bgc_ids` | `list[string]` | Yes | The consolidated ids of the BGCs that list the gene, sorted (a gene two overlapping BGCs share is annotated once). |
| `role` | `string` | Yes | One of the 13 roles (§8.J); only reconciliation assigns one. |
| `protein_class` | `string \| null` | No | The protein class from the class map (spec §6.1). |
| `subclass` | `string \| null` | No | Its subclass; never without a `protein_class`. |
| `reaction_class` | `string \| null` | No | The reaction, only from an `E1` reference (P1). |
| `ec` | `list[string]` | Yes | EC numbers: supporting evidence only, never a level on their own. |
| `level` | `string` | Yes | `E1` to `E5` (§8.J). |
| `integrity` | `string \| null` | No | Catalytic integrity (§8.J), `null` when the `catalytic_integrity` annotator did not run on the gene (it is set exactly when that annotator is in `tools_run`). |
| `localization` | `string \| null` | No | Where the protein goes (T275); a hint, never a role. Set only by the `localization` annotator. |
| `tm_count` | `integer \| null` | No | Transmembrane helices (T275), `>= 0`. |
| `flags` | `list[AnnotationFlag]` | Yes | The flags reconciliation set (§8.C), each once. |
| `conflicts` | `list[AnnotationConflict]` | Yes | Sources that disagree (§8.D), never resolved silently. |
| `evidence_ids` | `list[string]` | Yes | The rows behind every value, sorted. |
| `tools_run` | `list[string]` | Yes | The annotators that searched the gene's protein, sorted: listed with no row is "searched, no hit", not listed is "not run". Each must have a tool run `done` in the report. |
| `summary` | `string` | Yes | Template text filled from the decided values (spec §6.1), never generated by a language model. |
| `method` | `string` | Yes | Provenance (§0): `funsuite-heuristic:annotation-reconcile` (any `funsuite-heuristic:` label is accepted; reconciliation is a FunSuite rule). |

### C. Sub-Entity: `AnnotationFlag` (`GeneAnnotation.flags`)

| Field | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `flag` | `string` | Yes | One of the six flags (§8.J). |
| `reason` | `string \| null` | No | Why; required for `no_usable_translation` (the reason `sequence_key` gave, e.g. `the translation holds an internal stop (*) at residue 4`). |
| `evidence_ids` | `list[string]` | Yes | The rows the flag rests on, sorted (`[]` for `no_usable_translation`). |

### D. Sub-Entity: `AnnotationConflict` (`GeneAnnotation.conflicts`)

| Field | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `policy` | `string` | Yes | The policy that met the disagreement, `P1` to `P16` (spec §6.2). |
| `evidence_ids` | `list[string]` | Yes | The rows that disagree (at least one), sorted. |
| `note` | `string` | Yes | What disagrees, in words. |

### E. Sub-Entity: `BgcAnnotationSummary` (`ConsolidatedBGC.annotation`, `BgcAnnotateReport.bgcs`)

What reconciliation decided for one BGC (spec §2.2). The report checks that its counts are those of its gene summaries.

| Field | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `bgc_id` | `string` | Yes | The consolidated id. |
| `locus_tags` | `list[string]` | Yes | The BGC's genes (`ConsolidatedBGC.genes`, in their order); each has a `GeneAnnotation` naming this BGC. |
| `role_counts` | `dict[string, integer]` | Yes | Genes per role, every one of the 13 roles a key (`0` for none); the sum is the number of genes. |
| `level_counts` | `dict[string, integer]` | Yes | Genes per level, `E1` to `E5` all keys. |
| `tailoring_profile` | `dict[string, integer]` | Yes | The genes of role `tailoring` counted by their protein class (each count at least 1; at most `role_counts.tailoring` in all). |
| `tf_families` | `list[string]` | Yes | The TF families of its genes (T276), sorted. |
| `tc_families` | `list[string]` | Yes | The transporter TC families of its genes (T274), sorted. |
| `integrity_fraction` | `float \| null` | No | Genes `competent` over genes assessed (`competent`, `degraded` or `truncated_model`); `null` when no gene was assessed. |
| `unknown_fraction` | `float \| null` | No | Genes `unknown` or `unknown_conserved` over all its genes; `null` for a BGC with no gene. |
| `context_rows` | `dict[string, AnnotationEvidence]` | Yes | The BGC-level evidence rows of this BGC (§3.2: MIBiG similarity, BiG-SCAPE family, CASSIS motifs, captain proximity ...), each under its `evidence_id`. |
| `nearest_captain` | `CaptainProximity \| null` | No | The BGC's `mobilome.nearest_captain` (§4.A) as the consolidation recorded it: read, never recomputed (decision 36). |
| `tools_run` | `list[string]` | Yes | The annotators that searched the BGC or any of its genes, sorted; `[]` when the run ran no annotator. |
| `method` | `string` | Yes | Provenance (§0): `funsuite-heuristic:annotation-reconcile`. |

### F. Sub-Entity: `AnnotationToolRun` (`BgcAnnotateReport.tool_runs`)

One annotator's run on the sample (spec §3.4); an annotator that runs several tools (the `localization` annotator, T275: `SignalP`, `DeepTMHMM2` and `Phobius` of the InterProScan run, `funsuite` for its PTS rules, `DeepLoc`) records one entry per tool, each counting the proteins with a row that names the tool, and a tool that did not run in the sample (a licensed tool not installed, a member the InterProScan run left out) is `not_requested` with the reason.

| Field | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `annotator` | `string` | Yes | An annotator of the vocabulary (§8.J), `annotation_reconcile` included. |
| `tool` | `string` | Yes | The tool, `funsuite` for a FunSuite rule. |
| `tool_version` | `string \| null` | No | Captured from the running tool's own version output; required when `status` is `done`. |
| `version_source` | `string \| null` | No | `live`, or `pinned` when the tool exposes no version and the one pinned at setup is recorded; given with `tool_version`. |
| `databases` | `list[AnnotationDatabase]` | Yes | The databases searched (§8.G). |
| `command` | `list[string]` | Yes | The command line; `[]` for an annotator that runs no tool. |
| `inputs` | `list[string]` | Yes | The BGC Mining files an ingest annotator read (relative to the sample's results tree). |
| `keys_searched` | `integer \| null` | No | Distinct sequence keys searched; required when `done`. |
| `keys_with_rows` | `integer \| null` | No | Those with at least one row (at most `keys_searched`); required when `done`. |
| `wall_time_s` | `float \| null` | No | Wall time in seconds. |
| `status` | `string` | Yes | `done`, `failed` or `not_requested` (an opt-in tool left off). |
| `reason` | `string \| null` | No | Why a run `failed` or was `not_requested` (required then). |

### G. Sub-Entity: `AnnotationDatabase` (`AnnotationToolRun.databases`)

| Field | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `name` | `string` | Yes | The database. |
| `version` | `string` | Yes | Its release, from its own release file as installed by `funsuite setup`. |
| `sha256` | `string \| null` | No | The sha256 `funsuite setup` pinned (64 lower-case hexadecimal digits). |
| `version_source` | `string` | Yes | `live` (read from the release file) or `pinned` (the database exposes none). |

### H. Sub-Entity: `AnnotationWarning` (`BgcAnnotateReport.bgc_annotate_warnings`)

| Field | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `annotator` | `string \| null` | No | The annotator the problem concerns; `null` for the step itself. |
| `message` | `string` | Yes | The problem, in words. |

### I. Top-Level Entity: `BgcAnnotateReport`

The report of BGC Annotate, `bgc_annotate/bgc_annotate.json` (spec §2.1). Not typed in `web/src/types/bgc.ts`: the web receives the merged dataset, never the report.

| Field | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `sample_id` | `string` | Yes | The sample. |
| `created_at` | `string` (ISO 8601) | Yes | When the run ran: the one date of the run (spec §2.6), never in a row. |
| `status` | `string` | Yes | `annotated` when an annotator that writes evidence is `done`; `no_annotator_run` otherwise (every run `not_requested` or `failed`, or none at all). A report from a run whose Step 2 ran no annotator is valid and says so: its summaries, if reconciliation made any, are all `E5` / `unknown` with `tools_run` `[]`. |
| `vocabulary_version` | `string` | Yes | The `version` of `annotation_vocab.yaml` the run used (§8.J). |
| `reconciliation_version` | `string \| null` | No | `<sha256 of policies>-<sha256 of class map>-<vocabulary version>` (spec §6.1), ending with `vocabulary_version`; `null` when reconciliation did not run, and then the report has no summary. |
| `tool_runs` | `list[AnnotationToolRun]` | Yes | One entry per annotator and tool (§8.F). |
| `genes` | `list[GeneAnnotation]` | Yes | One summary per locus tag (§8.B). |
| `bgcs` | `list[BgcAnnotationSummary]` | Yes | One summary per BGC (§8.E); every gene it lists has a summary naming it, and every BGC a gene names has a summary listing it. |
| `bgc_annotate_warnings` | `list[AnnotationWarning]` | Yes | The step's warnings (§8.H), `[]` for a clean run. |
| `metadata` | `dict[string, any]` | Yes | Run provenance. The runner (T265) writes `consolidated_report` (the BGC Mining report it read, relative to the results tree), `annotators` (the ones this run used, in vocabulary order), `cpus`, `scope` (`bgcs`, `genes`, `distinct_sequence_keys`, `genbank`, `genes_without_usable_translation`: each `{locus_tag, reason}`, no annotator runs on them), `cache` (per annotator: `cache_key`, `chunks_run`, `chunks_reused`, `proteins_searched_now`, `proteins_from_cache`), `annotator_summaries` (T267; per annotator that writes one, what it says of its run, made on every run, from the cache too: `antismash_harvest` writes `antismash_version`, `reports`, `harvest_map` {`map_version`, `checked_against`}, `coverage` {`module_keys`, `harvested`, `antismash_other`, `modules_kept_as_other`, `percent`}, `keys` (every key of the JSON by section, `modules`, `cds_qualifiers`, `feature_types`, `record_keys`, `top_level_keys`, each with its `status`: `harvested`, `projection`, `identity`, `input`, `step1`, `run_metadata`, `antismash_created_cds`, `absent` (a module of the map the run did not write) or `other`, and its count), `modules` (per module: `gene_rows`, `outside_scope` (entries on genes of no consolidated BGC, counted and not ingested), `bgc_rows`, `unlinked`), `rows_by_feature_type` (`gene_rows` as the table holds them, `genes`, `bgc_rows`, `bgcs`), `rows`, `genes_with_another_translation` and `genes_not_in_the_run`; `localization`, T275, writes `interproscan` (the run read), `sources` (per member of spec §4.1: `tool`, `status` and `why`, `deep_learning`, `version`, its locations and proteins on the scope, `genes_with_rows`), `other_localization_members` (TMbed: counted, no row), `unknown_accessions`, `peroxisomal_signals`, `deeploc` (`status`, or why it did not run; its version, the installed copy's manifest sha256, the proteins predicted now and from the cache, `driver_runs`, `wall_time_s`, the calls per localization, membrane type and signal, `not_applicable_on_fungi`, `clipped_genes`), `scope`, `rows_by_feature_type`, `rows_by_tool` and `rows`: spec §14.5) and `summaries` (why there is none while reconciliation, T279, is not built). An annotator's notes are entries of `bgc_annotate_warnings`. |

### J. Vocabulary: `annotation_vocab.yaml`

The machine-readable vocabulary of spec §4 and §5 (`src/funsuite_bgc_np/annotation_vocab.yaml`, package data, `version` `1.1.0`; 1.1.0 made `antismash_tfbs` BGC scope, T267), read by `annotation_contract.vocabulary()` when a model first needs it. Only a card adds or changes a term: a contract change, made in the file, in the spec, in `models.py`, in `bgc.ts` and here together (`tests/test_annotation_contract.py` checks the file against the spec's tables and the models; `dataIngestion.test.mjs` the five lists against the `Literal` types of `models.py`, the unions of `bgc.ts` and this section). An opt-in card (T283-T291) names its annotator when it is opened: until then its feature types have no annotator and no row of them is valid.

**Levels** (spec §5; only reconciliation assigns a gene's level; the identity and coverage numbers are starting values that T282 calibrates):

| Level | Name | Definition |
| :--- | :--- | :--- |
| `E1` | Characterized reference, integrity competent | A ref_hit to an experimentally characterized protein at the identity and coverages of spec §5 (a P450 at identity 0.70, P1), class-consistent, integrity competent or not_applicable. The only path to a reaction_class. |
| `E2` | Specialized classifier or curated model, catalytic site verified | A family or subfamily from a specialized classifier or curated model and integrity competent for that family. |
| `E3` | Family from sequence models or orthology | A domain or family assignment, a ref_hit that misses E1 at identity of at least 0.30, or a TF known-ortholog match (never E2). |
| `E4` | ML, structural or heuristic only | Evidence only from ML predictors, structural similarity, FunSuite heuristics, antiSMASH's bacterial-trained predictions, the unconfirmed fungal SM library, or a ref_hit under 0.30 identity. |
| `E5` | Nothing informative | No row, or only rows that never inform a role (antiSMASH TFBS and TTA, identity labels). |

**Evidence classes** (spec §4.2): each is an ECO term of release `2026-07-10` (EBI OLS4; every id and label re-read on 2026-10-19), the "used in automatic assertion" child, because no assertion of the pipeline is manual.

| Evidence class | ECO id | ECO label |
| :--- | :--- | :--- |
| `sequence_model_match` | ECO:0000256 | match to sequence model evidence used in automatic assertion |
| `sequence_similarity` | ECO:0000249 | sequence similarity evidence used in automatic assertion |
| `orthology_transfer` | ECO:0000265 | sequence orthology evidence used in automatic assertion |
| `structural_similarity` | ECO:0007194 | structural similarity evidence used in automatic assertion |
| `ml_prediction` | ECO:0008004 | machine learning method evidence used in automatic assertion |
| `rule_based_inference` | ECO:0000363 | computational inference used in automatic assertion |
| `imported_tool_output` | ECO:0000313 | imported information used in automatic assertion |
| `genomic_context` | ECO:0007327 | genomic context evidence used in automatic assertion |

**Annotators** (spec §8): the ids a row's `annotator`, a tool run and a `tools_run` list use, with the card that builds each; all are run by default (decision 38).

| Annotator | Card | Default | Writes |
| :--- | :--- | :--- | :--- |
| `antismash_harvest` | T267 | yes | evidence rows |
| `interproscan_ingest` | T268 | yes | evidence rows |
| `context_ingest` | T269 | yes | evidence rows |
| `reference_homology` | T270 | yes | evidence rows |
| `eggnog_mapper` | T271 | yes | evidence rows |
| `dbcan` | T272 | yes | evidence rows |
| `merops` | T273 | yes | evidence rows |
| `tcdb` | T274 | yes | evidence rows |
| `localization` | T275 | yes | evidence rows |
| `transcription_factors` | T276 | yes | evidence rows |
| `catalytic_integrity` | T277 | yes | evidence rows |
| `p450` | T278 | yes | evidence rows |
| `annotation_reconcile` | T279 | yes | the summaries (no evidence row) |

**Feature types** (spec §4.1): the scope of the rows (`gene`, `BGC`), and for each card allowed to emit the type, the annotator it builds and the evidence class of its rows. Where one row of the spec names two types, every column applies to both, so `promoter_motif_hit` and `tf_motif` are BGC scope (T289 may change it as a contract change).

| Feature type | Scope | Emitted by (card: annotator, evidence class) |
| :--- | :--- | :--- |
| `antismash_domain` | gene | T267: `antismash_harvest`, `imported_tool_output` |
| `antismash_nrps_pks_domain` | gene | T267: `antismash_harvest`, `imported_tool_output` |
| `antismash_terpene_domain` | gene | T267: `antismash_harvest`, `imported_tool_output` |
| `antismash_smcog` | gene | T267: `antismash_harvest`, `imported_tool_output` |
| `antismash_gene_function` | gene | T267: `antismash_harvest`, `imported_tool_output` |
| `antismash_active_site` | gene | T267: `antismash_harvest`, `imported_tool_output` |
| `antismash_pfam` | gene | T267: `antismash_harvest`, `imported_tool_output` |
| `antismash_tigrfam` | gene | T267: `antismash_harvest`, `imported_tool_output` |
| `antismash_go` | gene | T267: `antismash_harvest`, `imported_tool_output` |
| `antismash_rre` | gene | T267: `antismash_harvest`, `imported_tool_output` |
| `antismash_gene_kind` | gene | T267: `antismash_harvest`, `imported_tool_output` |
| `antismash_ripp_precursor` | gene | T267: `antismash_harvest`, `imported_tool_output` |
| `antismash_tfbs` | BGC | T267: `antismash_harvest`, `imported_tool_output` (BGC scope since vocabulary 1.1.0, T267: a binding-site hit lies between genes) |
| `antismash_tta` | gene | T267: `antismash_harvest`, `imported_tool_output` |
| `antismash_other` | gene or BGC | T267: `antismash_harvest`, `imported_tool_output` |
| `cassis_motif` | BGC | T267: `antismash_harvest`, `genomic_context` |
| `antismash_bgc_prediction` | BGC | T267: `antismash_harvest`, `imported_tool_output` |
| `mibig_similarity` | BGC | T267: `antismash_harvest`, `imported_tool_output` |
| `antismash_clusterblast` | BGC | T267: `antismash_harvest`, `imported_tool_output` |
| `miner_core_call` | gene | T267: `antismash_harvest`, `imported_tool_output`; T268: `interproscan_ingest`, `imported_tool_output`; T269: `context_ingest`, `imported_tool_output` |
| `domain` | gene | T268: `interproscan_ingest`, `sequence_model_match` |
| `domain_architecture` | gene | T268: `interproscan_ingest`, `sequence_model_match` |
| `go_term` | gene | T268: `interproscan_ingest`, `sequence_model_match`; T271: `eggnog_mapper`, `orthology_transfer` |
| `pathway` | gene | T268: `interproscan_ingest`, `sequence_model_match`; T271: `eggnog_mapper`, `orthology_transfer` |
| `corefinder_gene_role` | gene | T269: `context_ingest`, `ml_prediction` |
| `corefinder_product_class` | BGC | T269: `context_ingest`, `ml_prediction` |
| `gcf_membership` | BGC | T269: `context_ingest`, `imported_tool_output` |
| `mibig_hit` | BGC | T269: `context_ingest`, `imported_tool_output` |
| `funbgcs_similar_bgc` | BGC | T269: `context_ingest`, `imported_tool_output` |
| `starship_captain` | gene | T269: `context_ingest`, `imported_tool_output` |
| `captain_proximity` | BGC | T269: `context_ingest`, `genomic_context` |
| `ref_hit` | gene | T270: `reference_homology`, `sequence_similarity` |
| `orthology_og` | gene | T271: `eggnog_mapper`, `orthology_transfer` |
| `kegg_ko` | gene | T271: `eggnog_mapper`, `orthology_transfer` |
| `cog_category` | gene | T271: `eggnog_mapper`, `orthology_transfer` |
| `ec_number` | gene | T271: `eggnog_mapper`, `orthology_transfer`; T286: not named yet (opt-in), `ml_prediction` |
| `cazy_family` | gene | T272: `dbcan`, `sequence_model_match` |
| `cazy_subfamily` | gene | T272: `dbcan`, `sequence_model_match` |
| `peptidase_family` | gene | T273: `merops`, `sequence_similarity` |
| `transporter_tc` | gene | T274: `tcdb`, `sequence_similarity`; T285: not named yet (opt-in), `ml_prediction` |
| `transporter_substrate` | gene | T274: `tcdb`, `sequence_similarity`; T285: not named yet (opt-in), `ml_prediction` |
| `signal_peptide` | gene | T275: `localization`, `ml_prediction` |
| `tm_topology` | gene | T275: `localization`, `ml_prediction` |
| `subcellular_location` | gene | T275: `localization`, `ml_prediction` |
| `peroxisomal_signal` | gene | T275: `localization`, `rule_based_inference` |
| `tf_dbd_family` | gene | T276: `transcription_factors`, `rule_based_inference` |
| `tf_subtype` | gene | T276: `transcription_factors`, `rule_based_inference` |
| `tf_candidate` | gene | T276: `transcription_factors`, `rule_based_inference` |
| `tf_known_ortholog` | gene | T276: `transcription_factors`, `sequence_similarity` |
| `catalytic_site` | gene | T277: `catalytic_integrity`, `rule_based_inference` |
| `integrity_status` | gene | T277: `catalytic_integrity`, `rule_based_inference` |
| `cyp_clade` | gene | T278: `p450`, `sequence_model_match` |
| `cyp_housekeeping` | gene | T278: `p450`, `rule_based_inference` |
| `cyp_fusion` | gene | T278: `p450`, `rule_based_inference` |
| `fsm_family` | gene | T283: not named yet (opt-in), `sequence_model_match` |
| `core_subtype` | gene | T284: not named yet (opt-in), `rule_based_inference` |
| `structure_hit` | gene | T287: not named yet (opt-in), `structural_similarity` |
| `resistance_candidate` | gene | T288: not named yet (opt-in), `genomic_context` |
| `promoter_motif_hit` | BGC | T289: not named yet (opt-in), `genomic_context` |
| `tf_motif` | BGC | T289: not named yet (opt-in), `genomic_context` |
| `coevolution_group` | gene | T290: not named yet (opt-in), `genomic_context` |

**Roles** (spec §4.3, decision 38) and the MIBiG gene-function categories each maps: the `function.name` enum of `schemas/mibig/gene/function.json` in `mibig-secmet/schema`, pinned at commit `1af03a014d9008d42a65d40e98c97ff653cf39aa` (2026-04-04; the file's sha256 is in the vocabulary). The file was last changed upstream by `a7db6d9` (2024-02-27), so every commit since, the MIBiG 4.0 release (Nucleic Acids Res. 2025, doi:10.1093/nar/gkae1115) included, has these ten names (the repository has no release tags). Each category maps to exactly one role; `Maturation` -> `activation_processing` and `Precursor` -> `scaffold_biosynthesis` are FunSuite's mapping, reviewed with the gold labels (T264).

| Role | MIBiG gene-function categories | Meaning |
| :--- | :--- | :--- |
| `scaffold_biosynthesis` | Scaffold biosynthesis; Precursor | builds the core scaffold (core enzymes and RiPP precursors) |
| `tailoring` | Tailoring | modifies the scaffold |
| `precursor_biosynthesis` | Precursor biosynthesis | makes a building block the scaffold enzyme uses |
| `activation_processing` | Activation / processing; Maturation | activates an enzyme or processes a precursor |
| `transport` | Transport | moves the product or an intermediate |
| `regulation` | Regulation | pathway-specific or global regulator (P12) |
| `resistance_immunity` | Resistance/immunity | self-resistance (P6) |
| `other_enzymatic` | Other | an enzymatic class with no biosynthetic role above |
| `starship_machinery` | none (a FunSuite role) | the starfish candidate captain gene only (decision 36, P5) |
| `te_derived` | none (a FunSuite role) | a transposable-element-derived gene |
| `housekeeping_likely` | none (a FunSuite role) | a primary-metabolism gene at a BGC edge (P4) |
| `unknown_conserved` | none (a FunSuite role) | has a family or orthology assignment but no class that gives a role |
| `unknown` | none (a FunSuite role) | no informative evidence (level E5) |

**Integrity** (spec §4.4, T277): the assessed values are the denominator of `integrity_fraction`.

| Integrity | Assessed |
| :--- | :--- |
| `competent` | yes |
| `degraded` | yes |
| `truncated_model` | yes |
| `not_assessed` | no |
| `not_applicable` | no |

**Flags** (spec §4.5) and the rule that sets each:

| Flag | Set by |
| :--- | :--- |
| `no_usable_translation` | §1.5 |
| `housekeeping_candidate` | P4 |
| `dirigent_like_candidate` | P9 |
| `core_ml_only` | P10 |
| `core_disagreement` | P10 |
| `membership_support_weak` | P13 |

---

## 9. Chemical Classification Entities

Chemical Classification attaches six kinds of class labels to each BGC: the BGC-MAC ensemble prediction, the ChemOnt classes CHAMOIS predicts from the genes of the BGC's region GenBank (`chamois` block, T51, opt-in since T101; one upstream `chamois predict --cds` run per sample in conda env `funsuite-chamois`), the NPClassifier natural-product taxonomy of the predicted SMILES (upstream NP-Classifier's own function, called by one local driver process of conda env `funsuite-npclassifier` for every unique SMILES: no service, no network, T191), the ClassyFire ChemOnt taxonomy of the same SMILES (RDKit InChIKey, one lookup per unique SMILES on `https://cfb.fiehnlab.ucdavis.edu` then `http://classyfire.wishartlab.com`, query submission on a miss, cached on disk), the chemical class of the BGC Mining MIBiG top hit, and a FunSuite string rule over the consensus class. Each tool's slots stay `null` and are declared `not_computed` in `metadata.provenance` whenever that tool was not run or gave no answer (see [Chemical Classification guide](chemical_classification.md)).

**Partial structures (T113).** A SMILES with a wildcard atom (Chemical Structure flags it `partial`; see [§7.C](#c-sub-entity-structurecompleteness-tierastructurepredictionstructure_completeness)) is kept in the record but is given to neither NP-Classifier nor ClassyFire: `classyfire_*` and `npclassifier_*` stay `null`, the record's `metadata.withheld.classyfire` / `.npclassifier` hold the reason, no run or request is made (not even a cache read), and it adds no entry to `npclassifier_warnings` / `classyfire_warnings` (it is not a service failure). A report without the flag is checked by Chemical Classification itself.

**The Chemical Structure route (T230).** Each record carries the Chemical Structure record's `structure_route`, `structure_source` and the one of its `route_reasons` that decided the route (`structure_route_reason`; T240, below), copied as they are and not judged, and the TSV carries the first two as its last columns. They are `null` / `N/A` for a Chemical Structure report written before the route existed (T228, T233): a route is never inferred from a missing one. Since T233 only an `A_ASSEMBLE` locus holds a SMILES, so on every other route (`A_PARTIAL`, `B_HOMOLOGY`, `B_CLASS`, `REVIEW`, `SKIP`) there is no structure for NP-Classifier and ClassyFire: their slots stay `null`, the record's `metadata.withheld.npclassifier` / `.classyfire` hold `route <name>: no structure is predicted for this route` (for a service the run did not skip; the pattern of a partial structure, with the route as the reason), and, as for a partial structure, the reason is not repeated in `metadata.<service>_error`. The BGC-level producers, BGC-MAC, CHAMOIS, the MIBiG class and the rule-based class, read the region GenBank file or the consensus class and run for **every** route, `SKIP` included (decision D14): the route decides whether Chemical Structure assembles a structure, never whether a BGC is classified. The route also adds and removes nothing that is scored: a record that holds a SMILES is classified by the SMILES rule alone (non-empty and not `partial`), whatever its route says, and an `A_ASSEMBLE` locus whose assembly gave no SMILES has no route reason (the route does not explain that; `metadata.<service>_error` does). The report counts the route-withheld records in `metadata.route_withheld`, apart from `npclassifier_withheld` / `classyfire_withheld`, which count partial structures only.

**Why a service has no answer for a BGC (T141).** The report-level `metadata.classyfire_warnings` / `npclassifier_warnings` hold the reason per SMILES, which the web never had (it merges only each BGC's own record into the dataset). Chemical Classification therefore copies the reason into the record it concerns, in the way of `chamois_error`: `metadata.classyfire_error` and `metadata.npclassifier_error` (`string`), with `metadata.classyfire_http_status` (`integer`, only when the failure carried an HTTP status; NP-Classifier has none since T191, it runs locally, and an older report may still carry `npclassifier_http_status`, which is read as written). `<service>_error` is, in this order: `skipped (--skip-<service>, or <service>.enabled: false in the config)` when the run skipped the tool (`--skip-classyfire`, `--skip-npclassifier`, `classyfire.enabled: false`, `npclassifier.enabled: false`); nothing for a partial structure (`metadata.withheld` holds that reason and is not repeated) or when the service answered; `no predicted SMILES`; else the `message` of the report's warning for this record's SMILES, verbatim (e.g. `ClassyFire gave no usable answer for query submission for CPSVWVTUVUONCH-WHFBIAKZSA-N after 3 attempt(s): HTTP 500 from ClassyFire ... (the service is overloaded or its classifier back end is down)`, `no ClassyFire entity for InChIKey ...; not submitted: ...`, `RDKit could not parse the SMILES, no InChIKey; nothing was sent to ClassyFire`, `upstream NP-Classifier raised on this SMILES: ArgumentError: ...`), with that warning's `http_status` where it has one. A SMILES with no warning and no answer gets no key: nothing is invented. A record that has an answer has neither key; **a report written before T141 has none, and loads and renders as before** (the web then keeps its generic empty-state sentence).

### A. Sub-Entity: `ChemicalClassification`

| Field | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `bgc_id` | `string` | Yes | Canonical BGC identifier. |
| `predicted_structure_smiles` | `string \| null` | No | Putative or resolved SMILES string if available. A partial structure's SMILES stays here. |
| `structure_completeness` | `StructureCompleteness \| null` | No | The flag of `predicted_structure_smiles` (T113; [§7.C](#c-sub-entity-structurecompleteness-tierastructurepredictionstructure_completeness)): Chemical Structure's record copied as written, or set by Chemical Classification's own RDKit check when the input record has none or says `complete`. `null` when the BGC has no SMILES, or when both services were skipped and the input carried no flag (Chemical Classification then has no reason to check). |
| `structure_route` | `string \| null` | No | The Chemical Structure record's locus route (T230; [§7.B](#b-sub-entity-tierastructureprediction)): `A_ASSEMBLE`, `A_PARTIAL`, `B_HOMOLOGY`, `B_CLASS`, `REVIEW` or `SKIP`, copied unchanged and not judged by Chemical Classification. `null` for a Chemical Structure report written before the route existed (T228, T233): never inferred, never taken from `tractability_tier`. Only `A_ASSEMBLE` holds a SMILES; for any other known route `npclassifier_*` and `classyfire_*` are `null` and `metadata.withheld` says `route <name>: no structure is predicted for this route`. The BGC-level producers (`bgc_mac_*`, `chamois`, `mibig_chemical_class`, `funsuite_rule_based_class`) do not depend on it. |
| `structure_source` | `string \| null` | No | The Chemical Structure record's `structure_source` (T230; [§7.B](#b-sub-entity-tierastructureprediction)): `"assembled"` (RAIChU assembled the SMILES the record holds) or `"none"`; `null` for a report written before T233. |
| `structure_route_reason` | `RouteReason \| null` | No | The entry of the Chemical Structure record's `route_reasons` that **decided the route**, unchanged (`code`, `gate`, `core`, `message`; [§7.P](#p-sub-entity-routereason-route_reasons-of-a-core-or-a-record)); the one place the rule lives is `structure_routing.explaining_reasons`, which `deciding_reason` (its first entry) and `bypass_reason` (the sentence of a bypassed record's `metadata.reason`) both read (T240, T242; T230 carried the first entry, which is a fact about the locus on 9 of the 116 BGCs of the host). It is the **first entry that explains the route**: an entry whose code only records a fact or a flag (`integrity_not_assessed`, `iterative_risk_unknown`, `tailoring_not_modelled`, `excluded_from_roll_up`, `class_vote_noted`, `tool_disagreement`, `metallophore_component`) is skipped; a `class_route` line counts only when it ends in the locus route (the line of a core whose route is lower, such as the NRPS cores of a `B_CLASS` locus, explains that core, not the locus); an entry of a core whose own route is not the locus route, or that was excluded from the roll-up, is skipped when the record lists its `cores`; and a `class_vote_conflict` counts only when the assembly line's cores list it (the gate that made the line `REVIEW`), never as the gate-6 *flag* that stands at the locus level beside a route the class decided (`a flag; the route is unchanged`). When nothing explains the route the first entry is carried, so the field is `null` only when the Chemical Structure record lists no reason (a report written before T228), never for a non-empty list. A Chemical Classification or Bioactivity & Properties report written before T240 holds the first entry, and Bioactivity & Properties copies a Chemical Classification record's field as it finds it. Of the 116 BGCs of the host the field differs from the first entry on 12: 2 `integrity_not_assessed`, 6 `class_vote_conflict`, 1 `tool_disagreement` and 3 mixed loci whose first class line is a lower-route core's (the Chemical Structure record's `route_reasons` is the full list). |
| `classyfire_kingdom` | `string \| null` | No | ChemOnt Kingdom name of `predicted_structure_smiles` as returned by the ClassyFire REST service (Djoumbou Feunang et al. 2016) for its standard InChIKey (RDKit). `metadata.provenance.classyfire = upstream:classyfire@<classification_version>` (`upstream:classyfire@2.1` today) and the verbatim answer, with the `chemont_id` of this and every other level, is in `metadata.classyfire`. `null` with provenance `not_computed` when the BGC has no SMILES, when the structure is partial (a wildcard atom: nothing is sent, `metadata.withheld.classyfire` says why), with `--skip-classyfire`, when RDKit cannot parse the SMILES, when ClassyFire holds no classification for the structure (mirror and origin miss without a successful query submission) or when the service failed after bounded retries (reason in the report's `metadata.classyfire_warnings` and, since T141, in this record's `metadata.classyfire_error`). Never derived from the consensus class. |
| `classyfire_superclass` | `string \| null` | No | ChemOnt Superclass name (`metadata.classyfire.superclass.chemont_id`); same provenance and `null` rules as `classyfire_kingdom`, and `null` when ClassyFire stops above this level. |
| `classyfire_class` | `string \| null` | No | ChemOnt Class name (`metadata.classyfire.class.chemont_id`); idem. |
| `classyfire_subclass` | `string \| null` | No | ChemOnt Subclass name (`metadata.classyfire.subclass.chemont_id`); idem. The most specific label, `direct_parent`, is only in `metadata.classyfire`. |
| `npclassifier_pathway` | `string \| null` | No | NPClassifier Pathway of `predicted_structure_smiles`, as upstream NP-Classifier answers it (Kim et al. 2021; run locally since T191): the `pathway_results` list joined with `"; "` (a hybrid compound can have two). `metadata.provenance.npclassifier = upstream:npclassifier@<commit>-zenodo-5068687` (the pinned upstream commit, 12 characters, and the Zenodo record of the models; a report written before T191 has `upstream:npclassifier@<YYYY-MM-DD>`, the date the service answered, and still loads) and the verbatim answer is in `metadata.npclassifier` (`smiles`, the four lists/flag, `upstream_commit`, `model_record`, `models`, `tensorflow`, `method`; older reports: `endpoint`, `retrieved_at`, `from_cache`). `null` with provenance `not_computed` when the BGC has no SMILES, when the structure is partial (a wildcard atom: it is not given to upstream, `metadata.withheld.npclassifier` says why), with `--skip-npclassifier`, when upstream raised on the SMILES or the driver failed (reason in the report's `metadata.npclassifier_warnings` and in this record's `metadata.npclassifier_error`), or when the returned list is empty. Never derived from the consensus class. |
| `npclassifier_superclass` | `string \| null` | No | NPClassifier Superclass (`superclass_results` joined with `"; "`); same provenance and `null` rules as `npclassifier_pathway`. |
| `npclassifier_class` | `string \| null` | No | NPClassifier Class (`class_results` joined with `"; "`); same provenance and `null` rules as `npclassifier_pathway`. |
| `mibig_chemical_class` | `string \| null` | No | The BGC Mining `mibig_top_hit.cluster_type`, copied unchanged (T106): MIBiG's **biosynthetic class, not a ChemOnt or NPClassifier class**, exactly as KnownClusterBlast's `clusters.txt` writes it (`PKS`, `NRPS:Type I`, `NRPS:Type I+PKS`, `terpene`, `ribosomal:RiPP`, `saccharide`, `other:other`, ...; see [§5](#5-sub-entity-mibighit)). No table maps that vocabulary to chemical classes, so nothing is mapped or inferred (never from the consensus class, the hit's accession or its description). `null` when the BGC has no MIBiG hit (FunBGCeX's FunBGCs entry, `funbgcs_similar_bgc`, is not one and is never read here), when its hit carries no `cluster_type` or, for a Chemical Structure input, when the BGC Mining report cannot supply the hit; the record's `metadata.mibig_chemical_class_reason` says which. Reports written before T106 hold `null` for every BGC. |
| `funsuite_rule_based_class` | `string \| null` | No | FunSuite string rule over the consensus class: `NRP`, `Polyketide`, `Polyketide+NRP`, `Terpene` or `Alkaloid`; `null` for any other class. Provenance `funsuite-heuristic:class-rule`. |
| `scaffold_family` | `string \| null` | No | Scaffold family. Always `null` (`metadata.provenance.scaffold_family = not_computed`). |
| `confidence` | `float \| null` | No | Taxonomy assignment confidence. Always `null`: no service reports one. |
| `bgc_mac_prediction` | `string \| null` | No | Biosynthetic class predicted by the upstream BGC-MAC attention ensemble (`NRP`, `Other`, `Polyketide`, `RiPP`, `Saccharide`, `Terpene`); `metadata.provenance.bgc_mac = upstream:bgc-mac@zenodo-20688675`. `null` with provenance `not_computed` whenever upstream produced no value (skipped, no region GenBank, assets missing, upstream error, no CDS translation, or a protein of the region too long for ESM-2's memory limit on the CPU, T112); the reason is one entry of the Chemical Classification report's `metadata.bgc_mac_warnings` (`{stage: "bgc-mac", bgc_id, message}`). Never a placeholder `Other`. |
| `bgc_mac_probabilities` | `dict[string, float] \| null` | No | Ensemble-mean sigmoid probability per class from the upstream BGC-MAC ensemble, four decimals (upstream's own CSV rounds to two). `null` together with `bgc_mac_prediction`. |
| `chamois` | `ChamoisPrediction \| null` | No | The ChemOnt classes CHAMOIS (Larralde & Zeller 2025) predicts from the genes of the BGC's region GenBank (T51; see [`ChamoisPrediction`](#b-sub-entity-chamoisprediction-chemicalclassificationchamois)). It needs no predicted structure and is a producer separate from ClassyFire: it never fills the `classyfire_*` fields. `metadata.provenance.chamois = upstream:chamois@<version>`. **CHAMOIS is opt-in** (decision 15, T101): a run predicts it only when asked (`funsuite chemical-classification --chamois`, `chemical_classification.chamois.enabled: true`, or the web launcher's CHAMOIS box; it runs locally and sends nothing anywhere). The block is `null` (provenance `not_computed`) when CHAMOIS was not requested (the record's `metadata.chamois_requested` is `false` and the report's `metadata.chamois_reason` says "not requested": nothing was missing) or when it was requested and produced no value for this BGC (no region GenBank file located by the BGC's coordinates, a file without exactly one record, a CDS without `/translation`, CHAMOIS not installed, a failed run); that reason is the record's `metadata.chamois_error` and one entry of the report's `metadata.chamois_warnings` (`{stage: "chamois", bgc_id, message}`). Consumers must tell "not requested", "requested, no prediction" and (for reports older than T101, which have no `chamois_requested`) "unknown" apart and never show them as zeros or as missing data. |
| `method` | `string \| null` | No | Provenance label, see [§0](#0-provenance-the-method-field). `funsuite-heuristic:class-rule` when `funsuite_rule_based_class` is set, otherwise `not_computed`. |
| `metadata` | `dict[string, any]` | No | `consensus_class`, `monomers`, `monomer_count`, optional SMILES/cyclicity details, `region_genbank_file` (the region GenBank BGC-MAC and CHAMOIS read, located by the BGC's coordinates, relative to the sample directory, e.g. `antismash/WIWV01000005.1.region002.gbk`; `null` when none was located, with the reason in `bgc_mac_warnings` / `chamois_warnings`; absent when BGC-MAC was skipped and CHAMOIS not requested; T102), `bgc_mac_esm_batching` (`"length-sorted"`, only when the batch driver, to bound the memory of upstream's `generate_embedding`, sorted the sample's proteins by length and split them into several calls of it instead of one call that holds them in the sample's own order, T112, T132: the embeddings, hence the probabilities, are upstream's up to float rounding, measured at most 2e-6 per vector element and identical at four decimals; absent when that single call was enough), `chamois_requested` (`true` when the run asked for CHAMOIS, else `false`: the record alone says "not requested" apart from "requested, no prediction for this BGC"; absent in reports older than T101), `chamois_error` (only when requested and this BGC got no prediction: the reason, the same text as its `chamois_warnings` entry or the run-wide one), `classyfire_error` / `npclassifier_error` and `classyfire_http_status` (T141; why a tool has no answer for this BGC: `skipped (--skip-<service>, or <service>.enabled: false in the config)`, `no predicted SMILES`, or the matching `classyfire_warnings` / `npclassifier_warnings` message with ClassyFire's HTTP status when it had one; NP-Classifier runs locally since T191 and writes no status, an older report may still carry `npclassifier_http_status`, which is read as written; absent when the tool answered, for a withheld structure (`withheld` holds that reason) and in reports older than T141; see the paragraph above), `mibig_chemical_class_reason` (only when `mibig_chemical_class` is `null`: `no MIBiG hit`; `the MIBiG hit <accession> (<method>) carries no cluster_type; no class is inferred from its accession or description`; `the entry <accession> (<method>) in mibig_top_hit is a FunBGCs-database entry (...), not a MIBiG hit; no class is inferred from it` (a report written before T134 that holds FunBGCeX's entry in `mibig_top_hit`); or, for a Chemical Structure input whose hit could not be read from `consolidated/fungi_bgc_consolidated.json`, `MIBiG hit not read: <why>`, the same text as its `mibig_chemical_class_warnings` entry; absent when the class is set and in reports older than T106), `withheld` (T113, T230; `{"classyfire": reason, "npclassifier": reason}`, each only for a service the run did not skip: for a partial structure the reason reads `incomplete structure: ...`, for a record with no SMILES on a route that holds none it reads `route <name>: no structure is predicted for this route`), `provenance`: a per-source map (`classyfire`, `npclassifier`, `scaffold_family`, `funsuite_rule_based_class`, `bgc_mac`, `chamois`) using the §0 vocabulary, and, when the services answered, `npclassifier`: the verbatim answer `{smiles, pathway_results, superclass_results, class_results, isglycoside, endpoint, retrieved_at, from_cache, method}`, and `classyfire`: `{smiles, inchikey, classification_version, kingdom, superclass, class, subclass, direct_parent (each {name, chemont_id} or null), intermediate_nodes, alternative_parents (lists of {name, chemont_id}), molecular_framework, substituents, description, entity_smiles, source (host that answered), via ("entity" lookup or "query" submission), retrieved_at, from_cache, method}`. |

### B. Sub-Entity: `ChamoisPrediction` (`ChemicalClassification.chamois`)

CHAMOIS' answer for the region GenBank record of one BGC (T51; CHAMOIS 0.2.2, Larralde & Zeller 2025, bioRxiv [10.1101/2025.03.13.642868](https://doi.org/10.1101/2025.03.13.642868), https://github.com/zellerlab/CHAMOIS, GPL-3.0-or-later). The whole probability matrix (539 ChemOnt classes per record) stays in the run's `chamois_predictions.hdf5` (`metadata.chamois.output_hdf5` of the report); this block keeps the classes upstream calls predicted.

| Field | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `method` | `string` | Yes | `upstream:chamois@<version>`, the version CHAMOIS wrote into its output (`uns["chamois"]["version"]`). |
| `genbank_file` | `string` | Yes | Name of the region GenBank file the prediction was made from (under `antismash/` or `consolidated/clusters/`). |
| `record_name` | `string` | Yes | LOCUS name of that record (FunSuite submits it under a unique key: two regions of one contig share this name). |
| `genes` | `integer \| null` | No | CDS features CHAMOIS took as genes (`chamois predict --cds`: their `/translation`), upstream's `obs.genes`. |
| `information_content` | `float \| null` | No | Upstream's `obs.ic`: the information content of the predicted classes. |
| `probability_threshold` | `float` | Yes | `0.5`, upstream's own call (`predict.py` and `render.py` count a class above it as predicted). |
| `classes` | `list[ChamoisClass]` | Yes | Every class whose probability is above `probability_threshold`, in the model's class order (ChemOnt id). Empty when CHAMOIS predicted no class. |

### C. Sub-Entity: `ChamoisClass`

| Field | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `chemont_id` | `string` | Yes | ChemOnt id as CHAMOIS' model names the class (e.g. `CHEMONTID:0000323`). |
| `name` | `string` | Yes | Class name from the model (`var.name`, e.g. `Organooxygen compounds`). |
| `probability` | `float` | Yes | CHAMOIS' probability for the class, in (0.5, 1]. |

### D. Top-Level Entity: `ChemicalClassificationReport`

Container for Chemical Classification results (`chemical_classification.json`):

| Field | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `sample_id` | `string` | Yes | Unique sample identifier. |
| `created_at` | `string` (ISO 8601) | Yes | UTC timestamp of classification execution. |
| `total_classified_bgcs` | `integer` | Yes | Count of classified BGC natural products. |
| `classifications` | `list[ChemicalClassification]` | Yes | Array of cluster chemical classification records. |
| `classification_tsv_path` | `string \| null` | No | Path to exported `chemical_classification.tsv`. |
| `metadata` | `dict[string, any]` | No | Runtime metadata: `source_file`, `raichu_structures_classified` (BGCs with a whole SMILES), `structures_partial`, `npclassifier_withheld` and `classyfire_withheld` (T113: BGCs whose SMILES has a wildcard atom and which tool was therefore not asked; they are in neither `*_unique_smiles` nor `*_warnings`; they count partial structures only), `route_counts` (T230: `{route: BGCs}` as the input carried it, `not_recorded` for a Chemical Structure report written before the route existed), `route_withheld` (T230: `{"npclassifier": n, "classyfire": n}`, the BGCs whose service was not asked because their route holds no structure, for the services the run did not skip), `bgc_mac_method`, `bgc_mac_classified`, `bgc_mac_skipped`, `bgc_mac_warnings`, `mibig_chemical_class_classified` (BGCs whose MIBiG hit gave a `mibig_chemical_class`), `mibig_chemical_class_warnings` (`[{stage: "mibig-class", bgc_id, message}]`, one per BGC of a Chemical Structure input whose BGC Mining hit could not be read: report absent, unreadable, without an entry for the BGC, or with a `mibig_top_hit` that is not an object; empty for a consolidated input), the CHAMOIS run `chamois` (`null` when it did not run; else `version`, `method`, `predictor_sha256` (the model's checksum), `command`, `staged_input`, `output_hdf5`, `export_json` (all under `chemical_classification/chamois/`), `probability_threshold`, `records_submitted` and `records_predicted` (distinct region GenBank records: a region shared by several BGCs is staged and predicted once, so these are fewer than `chamois_classified` then)), `chamois_classified` (BGCs that received a prediction), `chamois_skipped` (`true` when CHAMOIS did not run because the run did not ask for it: opt-in, T101), `chamois_reason` (`"not requested (opt-in: ...)"` when skipped, else `null`), `chamois_warnings` (`[{stage: "chamois", bgc_id, message}]`, empty when not requested), and the NPClassifier run summary (T191) `npclassifier_upstream_commit` and `npclassifier_model_record` (`null` when no run happened: skipped, or no whole SMILES), `npclassifier_skipped`, `npclassifier_unique_smiles`, `npclassifier_classified` (records that received an answer), `npclassifier_driver_runs` (driver processes started: 0 or 1), `npclassifier_warnings` (`[{stage: "npclassifier", smiles, message}]`, plus `withheld: true` for a fragment, one per SMILES upstream could not classify; each BGC's own record carries its warning's text as `metadata.npclassifier_error`, T141; reports written before T191 also hold `npclassifier_endpoint`, `npclassifier_requests_sent`, `npclassifier_cache_hits` and `attempts` / `http_status` in each warning), and the ClassyFire run summary `classyfire_mirror` / `classyfire_endpoint` (`null` when no request was made or the host is disabled), `classyfire_submit_queries`, `classyfire_skipped`, `classyfire_unique_smiles`, `classyfire_classified`, `classyfire_requests_sent`, `classyfire_queries_submitted`, `classyfire_cache_hits`, `classyfire_warnings` (`[{stage: "classyfire", smiles, inchikey, message, attempts, http_status}]`, one per SMILES ClassyFire could not classify or was not asked about; each BGC's own record carries its warning's text as `metadata.classyfire_error`, T141). |

### E. Tabular Deliverable: `chemical_classification.tsv`

Exported to `<sample_dir>/chemical_classification/chemical_classification.tsv` on every execution of `funsuite chemical-classification` (20 columns since T230: the 18 of T113, in their places, and the trailing `structure_route` and `structure_source`).

| Column | Type | Description |
| :--- | :--- | :--- |
| `bgc_id` | `string` | Consensus cluster identifier (e.g. `BGC_013_WIWV01000006.1`). |
| `predicted_structure_smiles` | `string` | Synthesized SMILES string from RAIChU or `N/A`. |
| `classyfire_kingdom` | `string` | ChemOnt Kingdom name from ClassyFire, or `N/A` (no SMILES, skipped, unclassified, service failure); the `chemont_id` is in the JSON record's `metadata.classyfire`. |
| `classyfire_superclass` | `string` | ChemOnt Superclass name, or `N/A`. |
| `classyfire_class` | `string` | ChemOnt Class name, or `N/A`. |
| `classyfire_subclass` | `string` | ChemOnt Subclass name, or `N/A`. |
| `npclassifier_pathway` | `string` | NPClassifier pathway(s) of the predicted SMILES, `"; "`-joined, or `N/A` (no SMILES, skipped, upstream failure). |
| `npclassifier_superclass` | `string` | NPClassifier superclass(es), `"; "`-joined, or `N/A`. |
| `npclassifier_class` | `string` | NPClassifier class(es), `"; "`-joined, or `N/A`. |
| `mibig_chemical_class` | `string` | The BGC Mining MIBiG top hit's `cluster_type` (a biosynthetic class such as `PKS` or `terpene`, not a ChemOnt class), or `N/A` (the JSON record's `metadata.mibig_chemical_class_reason` says why). |
| `funsuite_rule_based_class` | `string` | Rule-based class (`NRP`, `Polyketide`, `Polyketide+NRP`, `Terpene`, `Alkaloid`) or `N/A`. |
| `scaffold_family` | `string` | Always `N/A`. |
| `confidence` | `string` | Always `N/A`. |
| `bgc_mac_prediction` | `string` | Top biosynthetic class from BGC-MAC attention ensemble, or `N/A`. |
| `bgc_mac_probabilities` | `string` | JSON-encoded probability dictionary across all 6 classes from BGC-MAC. |
| `chamois_classes` | `string` | The CHAMOIS classes, `"; "`-joined as `<chemont_id> <name> (<probability, 3 decimals>)`; empty when CHAMOIS predicted no class, `N/A` when it gave no value (not requested, or no prediction for this BGC: the JSON record says which). |
| `method` | `string` | Record provenance label (`funsuite-heuristic:class-rule` or `not_computed`). |
| `structure_completeness` | `string` | `complete` or `partial` (T113: a wildcard atom; the `classyfire_*` and `npclassifier_*` columns are then `N/A` because nothing was asked, the reason is in the JSON record's `metadata.withheld`), or `N/A` (no SMILES, or not assessed). |
| `structure_route` | `string` | The Chemical Structure record's locus route (T230): `A_ASSEMBLE`, `A_PARTIAL`, `B_HOMOLOGY`, `B_CLASS`, `REVIEW` or `SKIP`, or `N/A` for a Chemical Structure report written before the route existed. Where it is not `A_ASSEMBLE` the `predicted_structure_smiles`, `classyfire_*` and `npclassifier_*` columns are `N/A` because the route holds no structure (the JSON record's `metadata.withheld` says so); `bgc_mac_prediction`, `chamois_classes`, `mibig_chemical_class` and `funsuite_rule_based_class` do not depend on it. |
| `structure_source` | `string` | The Chemical Structure record's `structure_source` (T230): `assembled` or `none`, or `N/A` for a report written before T233. |

---

## 10. Bioactivity & Properties Entities

Bioactivity & Properties computes, per BGC with a predicted SMILES, the PIKAChU average molecular mass (`metadata.provenance.molecular_weight` = `upstream:pikachu-chem@<version>`) and, through the upstream `admet_predict` command of ADMET-AI (T40), `logp`, `tpsa`, `hbd`, `hba`, `qed` and `lipinski_violations` (`upstream:admet-ai@<version>`; the whole upstream row is kept in `metadata.admet_ai`). The Deep-PK web service (T91) adds its own 73 pharmacokinetic and toxicity endpoints in the `deeppk` block (`upstream:deep-pk@<retrieval date>`, `metadata.provenance.deeppk`); it never fills or overrides an ADMET-AI field, even where both predict the same property (e.g. BBB penetration, hERG, solubility). **Deep-PK is opt-in** (decision 15, T95): the SMILES leave the machine, so a run sends them only when asked (`funsuite bioactivity-properties --deeppk`, `deeppk.enabled: true` in `config/config.yaml`, or the web launcher's Deep-PK box). The block is `null` when Deep-PK was not requested (the report says so: `metadata.deeppk.enabled` is `false` with a `reason`, and each record's `metadata.deeppk_requested` is `false`), when there is no SMILES, or when the service did not predict it (`metadata.deeppk_error`); consumers must tell those three apart and never show them as zeros or as missing data. `rotatable_bonds`, the five bioactivity propensity scores and `predicted_targets` are `null` / empty and declared `not_computed` in `metadata.provenance` (no tool produces them; T11); the ADMET-AI fields are `null` as well when it was skipped (`--skip-admet-ai`) or could not parse the SMILES (`metadata.admet_ai_error`). The keys stay in the schema so older outputs load and the frontend contract is stable.

In the web (T67), a `null` Bioactivity & Properties value is never drawn as a number. While the five scores are `not_computed`, the per-BGC and genome bioactivity radars, the discovery funnel's "High Bioactivity Hits" stage and the top-bioactivity cells (molecule gallery, Bioactivity & Properties table, BGC Explorer) show one empty state: "Not computed: no bioactivity predictor is wired." The five scores are read as one unit, as their single `metadata.provenance.bioactivity_scores` label declares. A BGC without an ADMET-AI profile gets a "Not computed" Lipinski card (with `metadata.admet_ai_error` as the reason when present), a rule-of-five row with a null input is marked not computed instead of passed, the Lipinski badge and the visualizer's Bioactivity & Properties tab highlight need a real value, and the funnel's "Drug-Like Scaffolds" stage and the chemical-space scatter show "Not computed" when no BGC has a QED.

**Partial structures (T113).** A SMILES with a wildcard atom (flagged `partial`; see [§7.C](#c-sub-entity-structurecompleteness-tierastructurepredictionstructure_completeness)) is a fragment, so a mass, a QED or a toxicity endpoint of it is not a property of any compound. The record keeps the SMILES and the flag, and `molecular_weight`, the ADMET-AI fields and `deeppk` stay `null`: nothing is computed, the SMILES is left out of the ADMET-AI input CSV, and nothing is sent to Deep-PK even when it was requested. `metadata.withheld` says why for each (see below); the web shows "Withheld", never `0`.

**The Chemical Structure route (T230).** Each record carries the Chemical Structure record's `structure_route`, `structure_source` and the one of its `route_reasons` that decided the route (`structure_route_reason`, T240), copied as they are and not judged (through the Chemical Classification record when that is the report Bioactivity & Properties reads), and the TSV carries the first two as its last columns; `null` / `N/A` for a report written before the route existed, never inferred. Since T233 only an `A_ASSEMBLE` locus holds a SMILES, so on every other route `molecular_weight`, the ADMET-AI fields and `deeppk` stay `null` and `metadata.withheld.molecular_weight` / `.admet_ai` / `.deeppk` hold `route <name>: no structure is predicted for this route` (`admet_ai` only when the run did not skip it, `deeppk` only when it was requested; the pattern of a partial structure, with the route as the reason). Bioactivity & Properties has **no BGC-level tool** today (its five bioactivity scores and `predicted_targets` are `null` for every route), so no value is left for a `SKIP` locus to reach. The route adds and removes nothing that is scored: a record that holds a SMILES is profiled by the SMILES rule alone (non-empty and not `partial`). The report counts the route-withheld records in `metadata.route_withheld`, apart from `molecular_weights_withheld` / `admet_ai_withheld` / `deeppk_withheld`, which count partial structures only.

### A. Sub-Entity: `BioactivityProperties`

| Field | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `bgc_id` | `string` | Yes | Canonical BGC identifier. |
| `predicted_structure_smiles` | `string \| null` | No | Chemical structure SMILES representation. A partial structure's SMILES stays here. |
| `structure_completeness` | `StructureCompleteness \| null` | No | The flag of `predicted_structure_smiles` (T113; [§7.C](#c-sub-entity-structurecompleteness-tierastructurepredictionstructure_completeness)): the input record's `partial` flag copied as written (Chemical Classification's, itself Chemical Structure's), else Bioactivity & Properties' own RDKit check of the SMILES (so a report older than T113 is not scored retroactively). `null` when the BGC has no SMILES (or RDKit cannot parse it). |
| `structure_route` | `string \| null` | No | The Chemical Structure record's locus route (T230; [§7.B](#b-sub-entity-tierastructureprediction)), copied unchanged and not judged by Bioactivity & Properties (from the Chemical Classification record when that is the report read). `null` for a report written before the route existed (T228, T233): never inferred. Only `A_ASSEMBLE` holds a SMILES; for any other known route `molecular_weight`, the ADMET-AI fields and `deeppk` are `null` and `metadata.withheld` says `route <name>: no structure is predicted for this route`. |
| `structure_source` | `string \| null` | No | The Chemical Structure record's `structure_source` (T230): `"assembled"` or `"none"`; `null` for a report written before T233. |
| `structure_route_reason` | `RouteReason \| null` | No | The entry of the Chemical Structure record's `route_reasons` that decided the route, unchanged ([§7.P](#p-sub-entity-routereason-route_reasons-of-a-core-or-a-record); the rule is the one of `ChemicalClassification.structure_route_reason`, T240). `null` when none was recorded. Copied from the Chemical Classification record when that is the report Bioactivity & Properties reads, else decided from the Chemical Structure record or a BGC Mining report's `structure_prediction`. |
| `molecular_weight` | `float \| null` | No | Average molecular mass (g/mol, 2 decimals): PIKAChU parses the predicted SMILES with explicit hydrogens and the mass is the sum of its `element_to_amu` table. `null` when there is no SMILES, when the structure is partial (`metadata.withheld.molecular_weight`) or PIKAChU cannot parse it (reason in `metadata.molecular_weight_error`). |
| `logp` | `float \| null` | No | ADMET-AI `logP` (RDKit Crippen `MolLogP`) of the predicted SMILES, `upstream:admet-ai@<version>` (T40); `null` (`not_computed`) when ADMET-AI was skipped, the structure is partial (`metadata.withheld.admet_ai`: the SMILES is not sent) or ADMET-AI could not parse the SMILES (`metadata.admet_ai_error`). |
| `tpsa` | `float \| null` | No | ADMET-AI `tpsa` (RDKit `CalcTPSA`, Å²); `null` as for `logp`. |
| `hbd` | `integer \| null` | No | ADMET-AI `hydrogen_bond_donors` (RDKit `CalcNumHBD`) as an integer; `null` as for `logp`. |
| `hba` | `integer \| null` | No | ADMET-AI `hydrogen_bond_acceptors` (RDKit `CalcNumHBA`) as an integer; `null` as for `logp`. |
| `rotatable_bonds` | `integer \| null` | No | Always `null` (`not_computed`): ADMET-AI has no rotatable-bonds column and no other tool is wired. |
| `qed` | `float \| null` | No | ADMET-AI `QED` (RDKit `QED.qed`); `null` as for `logp`. |
| `lipinski_violations` | `integer \| null` | No | `4 - Lipinski`, ADMET-AI's count of satisfied rule-of-five conditions (MolWt ≤ 500, logP ≤ 5, HBA ≤ 10, HBD ≤ 5); `null` as for `logp` (was a non-null `integer` defaulting to `0` before T11). |
| `antibacterial_score` | `float \| null` | No | Always `null` since T11: no bioactivity predictor is wired (`metadata.provenance.bioactivity_scores` = `not_computed`). |
| `antifungal_score` | `float \| null` | No | Always `null` since T11 (see `antibacterial_score`). |
| `cytotoxic_anticancer_score` | `float \| null` | No | Always `null` since T11 (see `antibacterial_score`). |
| `antiviral_score` | `float \| null` | No | Always `null` since T11 (see `antibacterial_score`). |
| `immunosuppressive_score` | `float \| null` | No | Always `null` since T11 (see `antibacterial_score`). |
| `predicted_targets` | `list[string]` | No | Always `[]` (`not_computed`) since T11. |
| `deeppk` | `DeepPKProfile \| null` | No | The Deep-PK web service's answer for the predicted SMILES (T91; see [`DeepPKProfile`](#b-sub-entity-deeppkprofile-bioactivitypropertiesdeeppk)). `null` when Deep-PK was not requested (opt-in: `metadata.deeppk_requested` is `false`), there is no SMILES, the structure is partial (T113: `metadata.withheld.deeppk`, nothing was sent), or the service refused or could not process it (reason in `metadata.deeppk_error`). Reports written before T95 have no `deeppk_requested` key: a `null` block then cannot be told apart, and the web says so. Its values never fill the ADMET-AI fields above. |
| `method` | `string \| null` | No | Provenance label, see [§0](#0-provenance-the-method-field). `upstream:admet-ai@<version>` when ADMET-AI predicted the SMILES, else `upstream:pikachu-chem@<version>` when only `molecular_weight` was computed, else `not_computed`. Deep-PK has its own label in `deeppk.method`. |
| `metadata` | `dict[string, any]` | No | `source`, `chemoinformatics_engine` (`pikachu-chem@<version>` or `null`), `admet_ai` (the raw ADMET-AI row: `method`, `physchem` = the 11 upstream physicochemical columns incl. `stereo_centers` and the PAINS/BRENK/NIH alert counts, `admet` = the 41 TDC endpoint predictions, `drugbank_percentiles`; `null` when ADMET-AI did not predict the SMILES), `consensus_class`, `monomer_count`, `deeppk_requested` (`true` when the run asked for Deep-PK, else `false`: the record alone says "not requested" apart from "requested, no answer for this SMILES"; absent in reports older than T95), `withheld` (T113, T230; `{"molecular_weight": reason, "admet_ai": reason, "deeppk": reason}`, `admet_ai` only when the run did not skip it and `deeppk` only when it was requested: for a partial structure the reason reads `incomplete structure: ...`, for a record with no SMILES on a route that holds none it reads `route <name>: no structure is predicted for this route`), `provenance` (one label per field group: `molecular_weight`, `logp`, `tpsa`, `hbd`, `hba`, `rotatable_bonds`, `qed`, `lipinski_violations`, `deeppk`, `bioactivity_scores`, `predicted_targets`) and, on failure, `molecular_weight_error` / `admet_ai_error` / `deeppk_error`. |

### B. Sub-Entity: `DeepPKProfile` (`BioactivityProperties.deeppk`)

Deep-PK's answer for one SMILES (T91; Myung, de Sá & Ascher 2024, *Nucleic Acids Res.* 52(W1): W469-W475, [10.1093/nar/gkae254](https://doi.org/10.1093/nar/gkae254)), as returned by `https://biosig.lab.uq.edu.au/deeppk/api/predict`. The SMILES was sent to the University of Queensland server, because the run asked for it (opt-in); the server deletes stored data 7 days after the results are ready (its privacy page, re-checked 2026-09-29).

| Field | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `method` | `string` | Yes | `upstream:deep-pk@<YYYY-MM-DD>`: the API exposes no version, so the retrieval date. |
| `submitted_smiles` | `string` | Yes | The SMILES the service predicted, as it echoed it: the record's SMILES, or another spelling of the same molecule (same RDKit canonical SMILES) when the answer came from the cache or from the one submission of that molecule in the run (T119: a molecule spelled two ways in a sample is sent once; both BGCs carry the answer and the spelling that was sent). |
| `pred_type` | `string` | Yes | The Deep-PK prediction mode (`admet` by default: all 73 endpoints; or `absorption`, `distribution`, `metabolism`, `excretion`, `toxicity`). |
| `job_id` | `string` | Yes | Deep-PK job identifier (e.g. `admet_1790618056.4380455`). |
| `retrieved_at` | `string` (ISO 8601) | Yes | UTC time the answer was received (kept for cached answers). |
| `endpoints` | `list[DeepPKEndpointPrediction]` | Yes | One entry per endpoint of the answer, in the service's order. |

### C. Sub-Entity: `DeepPKEndpointPrediction`

| Field | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `category` | `string` | Yes | Deep-PK category: `Absorption`, `Distribution`, `Metabolism`, `Excretion`, `Toxicity` or `General Properties`. |
| `name` | `string` | Yes | Endpoint name as Deep-PK spells it (e.g. `hERG Blockers`, `Caco-2 (logPaap)`, `Log(P)`); a unit, when Deep-PK states one, is in the name or the interpretation (the API has no unit field; see the Deep-PK Theory page). |
| `task` | `string` | Yes | `classification` when the service returned a probability for the endpoint, else `regression` (the API has no task field). |
| `prediction` | `float \| string` | Yes | Deep-PK's prediction: a number for a regression endpoint, a label (e.g. `Safe`, `Toxic`, `Non-Inhibitor`, `Bioavailable`) for a classification endpoint. |
| `probability` | `float \| null` | No | Deep-PK's `Probability` for a classification endpoint (the API documentation calls it the confidence score); `null` for a regression endpoint. |
| `interpretation` | `string \| null` | No | Deep-PK's interpretation text verbatim (e.g. `Safe  (High Confidence)`; it can contain HTML line breaks, and is the string `None` when the service gives none). |

### D. Top-Level Entity: `BioactivityPropertiesReport`

Container for Bioactivity & Properties results (`bioactivity_properties.json`):

| Field | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `sample_id` | `string` | Yes | Unique sample identifier. |
| `created_at` | `string` (ISO 8601) | Yes | UTC timestamp of bioactivity execution. |
| `total_evaluated_bgcs` | `integer` | Yes | Total count of evaluated natural product compounds. |
| `predictions` | `list[BioactivityProperties]` | Yes | Array of cluster bioactivity and property records. |
| `bioactivity_tsv_path` | `string \| null` | No | Path to exported `bioactivity_predictions.tsv`. |
| `metadata` | `dict[string, any]` | No | `source_file`, `chemoinformatics_engine`, `admet_ai` (`enabled`, `version`, `method`, `command`, `input_csv`, `output_csv`, `smiles_submitted`, `smiles_predicted`, `failures` {SMILES: reason}, `withheld` {SMILES: reason} (empty from Bioactivity & Properties, which filters first; the ADMET-AI wrapper's own net for a SMILES with a wildcard atom); or `reason` when skipped / no whole SMILES), `deeppk` (`enabled`: `true` only when the run asked for Deep-PK, `false` otherwise, and then `reason` reads "not requested (opt-in: ...): no SMILES was sent" and nothing else is filled; with `enabled: true`: `endpoint`, `pred_type`, `smiles_submitted`, `smiles_predicted`, `methods`, `jobs` [{`job_id`, `molecules`, `status`, `seconds`, `records` or `message`}], `requests_sent`, `cache_hits`, `failures` [{`stage`, `smiles`, `message`, `job_id`}]; or `reason` when there was no SMILES), `raichu_structures_profiled` (records with a whole SMILES), `structures_partial`, `molecular_weights_withheld`, `admet_ai_withheld`, `deeppk_withheld` (T113: records whose structure is partial and which value was not computed or sent; they count partial structures only), `route_counts` (T230: `{route: BGCs}` as the input carried it, `not_recorded` for a report written before the route existed), `route_withheld` (T230: `{"molecular_weight": n, "admet_ai": n, "deeppk": n}`, the BGCs whose value was not computed or sent because their route holds no structure), `molecular_weights_computed`, `admet_ai_profiles`, `deeppk_profiles`, and `not_computed` (the field names this run never filled). |

### E. Tabular Deliverable: `bioactivity_predictions.tsv`

Exported to `<sample_dir>/bioactivity_properties/bioactivity_predictions.tsv` on every execution of `funsuite bioactivity-properties` (19 columns since T230: the 16 value columns, `structure_completeness` (T113), and the trailing `structure_route` and `structure_source`). The Deep-PK endpoints are not in this table; they are only in the JSON (`deeppk`).

| Column | Type | Description |
| :--- | :--- | :--- |
| `bgc_id` | `string` | Consensus cluster identifier. |
| `predicted_structure_smiles` | `string` | Complete chemical structure SMILES or `N/A`. |
| `molecular_weight` | `float \| string` | PIKAChU average molecular mass (g/mol) to 2 decimals or `N/A`. |
| `logp` | `float \| string` | ADMET-AI logP to 2 decimals (T40), or `N/A` when ADMET-AI was skipped or could not parse the SMILES. |
| `tpsa` | `float \| string` | ADMET-AI TPSA (Å²) to 1 decimal, or `N/A` as for `logp`. |
| `hbd` | `integer \| string` | ADMET-AI hydrogen-bond donor count, or `N/A` as for `logp`. |
| `hba` | `integer \| string` | ADMET-AI hydrogen-bond acceptor count, or `N/A` as for `logp`. |
| `rotatable_bonds` | `string` | Always `N/A` since T11 (not computed; ADMET-AI has no such column). |
| `qed` | `float \| string` | ADMET-AI QED, or `N/A` as for `logp`. |
| `lipinski_violations` | `integer \| string` | `4 - Lipinski` from ADMET-AI, or `N/A` as for `logp`. |
| `antibacterial_score` | `string` | Always `N/A` since T11 (no bioactivity predictor is wired). |
| `antifungal_score` | `string` | Always `N/A` since T11. |
| `cytotoxic_anticancer_score` | `string` | Always `N/A` since T11. |
| `antiviral_score` | `string` | Always `N/A` since T11. |
| `immunosuppressive_score` | `string` | Always `N/A` since T11. |
| `predicted_targets` | `string` | Always `N/A` since T11. |
| `structure_completeness` | `string` | `complete` or `partial` (T113: a wildcard atom; every value column is then `N/A` because nothing was computed, the reason is in the JSON record's `metadata.withheld`), or `N/A` (no SMILES, or not assessed). |
| `structure_route` | `string` | The Chemical Structure record's locus route (T230): `A_ASSEMBLE`, `A_PARTIAL`, `B_HOMOLOGY`, `B_CLASS`, `REVIEW` or `SKIP`, or `N/A` for a report written before the route existed. Where it is not `A_ASSEMBLE` every value column is `N/A` because the route holds no structure (the JSON record's `metadata.withheld` says so). |
| `structure_source` | `string` | The Chemical Structure record's `structure_source` (T230): `assembled` or `none`, or `N/A` for a report written before T233. |

---

## 11. BGC Mining Consensus Scoring Methodology

### A. FunSuite Sweeping Window Clustering (`method: funsuite-heuristic:consensus-sweep`)
1. **Grouping**: Predictions are partitioned by scaffold.
2. **Sorting**: Intervals on each scaffold are sorted ascendingly by start position ($O(N \log N)$).
3. **Linear Sweep**: An active cluster component is maintained with a running maximum end coordinate $curr\_max\_end$.
4. **Merge Criterion**: A new prediction $[start, end]$ is merged into the active cluster if:
   $$\text{overlap}(\text{cluster\_start}, curr\_max\_end, start, end) \ge \text{min\_overlap\_bp}$$
   *(Default: $\text{min\_overlap\_bp} = 1$)*.
5. **Boundary Expansion**:
   $$\text{max\_start} = \min_{p \in \text{cluster}} p.start, \quad \text{max\_end} = \max_{p \in \text{cluster}} p.end$$

### B. Consensus Tier Assignment
Confidence tiers reflect agreement across independent computational methodologies (the two limits are `consolidator.CONSENSUS_TIER_MIN_TOOLS`, `{"High": 4, "Medium": 2}`; a web job records them in `metadata.parameters`, §1.C):
- **High Tier ($\ge 4$ tools)**: Supported by 4 or more distinct mining tools. High confidence for wet-lab validation.
- **Medium Tier ($2 - 3$ tools)**: Supported by 2 or 3 distinct mining tools.
- **Low Tier ($1$ tool)**: Novel or specialized cluster detected by a single standalone tool (e.g. a CASSIS-only co-regulated island). Preserved under Zero Data Loss. starfish calls no BGC, so it never adds to a tier.

The count is of distinct tool names and **includes anchor-only evidence**: a tool whose evidence for the BGC is only an anchor gene (`metadata.boundary_method = not_computed`: an icsBGC locus without `cassis.pl` borders, a SMIPS anchor gene) adds to the tier like a tool that computed a span. Whether it should is an open question; the code does not change it. The web keeps the count and says how many of the counted tools are anchor-only (`1 of 4 anchor-only: no boundary computed` beside the tier badge, and `Anchor gene only` under the coordinates of a BGC whose every tool is anchor-only; `web/src/utils/boundaryProvenance.ts`, `evidenceBasis`).

### C. Product Class Vocabulary (`consensus_class`, `ToolEvidence.standardized_class`)
Every class field in the contract holds one of nine canonical classes. Raw tool labels are lower-cased, runs of whitespace/underscores are collapsed to one space, and the result is looked up in `CLASS_MAP` (`src/funsuite_bgc_np/consolidation/ontology.py`, `standardize_product_class`). Labels absent from the map fall through to substring rules; anything still unresolved, empty or `null` is `Other`.

| Canonical class | Raw labels in `CLASS_MAP` (case-insensitive) | Substring fallback |
| :--- | :--- | :--- |
| `PKS` | `pks`, `t1pks`, `t2pks`, `t3pks`, `hr-pks`, `nr-pks`, `pr-pks`, `pks-like`, `polyketide`, `transat-pks`, `otherks`, `iterative-pks`, `mod_ks`, `ene_ks` | contains `pks` or `polyketide` and no NRPS token |
| `NRPS` | `nrps`, `nrps-like`, `nrp` | contains `nrps` or `nrp` and no PKS token |
| `Hybrid PKS-NRPS` | `t1pks,nrps`, `t1pks-nrps`, `pks-nrps`, `nrps-pks`, `hybrid`, `pks/nrps` | contains both a PKS and an NRPS token |
| `Terpene` | `terpene`, `tc`, `tc (ubia)`, `tc (tri5)`, `ppps`, `diterpene`, `sesquiterpene`, `monoterpene`, `triterpene` | contains `terpene`, `ubia`, `tri5` or `polyprenyl` |
| `RiPP` | `ripp`, `ripps`, `fungal-ripp`, `fungal-ripp-like`, `dikaritin`, `borosin`, `amatoxin`, `phallotoxin`, `ustiloxin`, `lanthipeptide`, `thiopeptide`, `lassopeptide`, `proteusin`, `cyanobactin` | contains `ripp` or `peptide` |
| `Isocyanide` | `isocyanide`, `pf05141`, `dit1_pvca` | contains `isocyanide` or `pf05141` |
| `Saccharide` | `saccharide`, `oligosaccharide`, `aminoglycoside` | contains `saccharide` or `sugar` |
| `Alkaloid` | `alkaloid`, `indole`, `dmats`, `prenyltransferase` | contains `alkaloid`, `indole`, `dmats` or `prenyl` |
| `Other` | `other`, `unclassified`, `biosynthetic-tailoring`, `putative`, `starship`, `starship-unclassified`, `starship unclassified`, `starship-cargo`, `starship cargo` | everything else, empty string, `null` |

The substring rules are evaluated in this order: Hybrid PKS-NRPS, PKS, NRPS, Terpene, RiPP, Isocyanide, Saccharide, Alkaloid. Compound labels that are not in the table therefore resolve by their strongest token, e.g. CASSIS `DMATS-PKS hybrid` → `PKS` and `DMATS-NRPS-PKS hybrid` → `Hybrid PKS-NRPS`.

Notes on three deliberate choices:
- **`hr-pks`, `nr-pks` and `t1pks` all fold into `PKS`.** The canonical class is the vocabulary of the report, not the tool's wording: the tool's own string stays in `ToolEvidence.raw_class`, and the Chemical Structure Tractability Gate reads an iterative fungal PKS from there (any tool predicting the label `HR-PKS` or `NR-PKS`, T204; [§7.G](#g-sub-entity-iterativepksevidence-tierastructurepredictionmetadataiterative_pks_evidence), `docs/chemical_structure.md` §2.1), because the folded class cannot say it.
- **`dmats` / `prenyltransferase` → `Alkaloid`.** DMATS-type (dimethylallyltryptophan synthase) aromatic prenyltransferases are the signature core enzymes of fungal indole alkaloid clusters (ergot alkaloids, prenylated indole diketopiperazines); SMIPS and CASSIS emit them as the `DMATS` anchor class and antiSMASH's fungal `indole` rule is triggered by the same DMAT / indole-prenyltransferase profiles. Earlier releases mapped both labels to `Terpene`, which was wrong. The terpene-side prenyl enzymes, polyprenyl pyrophosphate synthases (`ppps`) and UbiA-type cyclases (`tc (ubia)`), stay under `Terpene`.
- **`starship*` → `Other`.** Starship labels come from Starfish and describe a giant mobile genetic element or its cargo, not a biosynthetic pathway. They are listed explicitly so that they resolve deterministically instead of drifting through the substring rules; the mobilome relationship itself is carried by `MobilomeContext` (§4), never by the class.

---

## 12. GenBank Exports: `fungi_bgc_consolidated.gbk` and `clusters/*.gbk`

Both files are written by `consolidation/genome_io.py`. Coordinates follow the INSDC convention on disk (1-based inclusive, `complement(join(...))` for multi-exon minus-strand CDS); the JSON/TSV/GFF3 contract above is unchanged.

**The input's gene models carry their identity only (decision 34, T261).** Both files copy the input assembly's features, and the `gene`, `mRNA` and `CDS` features keep only the qualifiers that identify the gene model, label it or define its protein (`genome_io.IDENTITY_QUALIFIERS`: `/locus_tag`, `/old_locus_tag`, `/protein_id`, `/transcript_id`, GFF3 `ID` and `Parent`; `/gene`, `/gene_name`, `Name`, `/gene_synonym`, `/product`, `description`; `/codon_start`, `/transl_table`, `/transl_except`, `/translation`, `/pseudo`, `/pseudogene`, `/exception`, `/artificial_location`, `/ribosomal_slippage`, `/trans_splicing`, GFF3 `partial`, `start_range`, `end_range`) and the `/note="translation unavailable: <reason>"` this module writes. Every other qualifier of an input gene model (`/note`, `/db_xref`, `/EC_number`, `/function`, `/inference`, `/Ontology_term`, a GFF3 attribute such as `KEGG` or `EggNog`) is a functional annotation of the input and is not exported. The other features (`source`, RNAs, gaps, repeats) are copied as the input wrote them; the `source` feature's `/db_xref="taxon:..."` is the organism's identity. The consolidation's own qualifiers (`/cluster`, `/core_gene`, `/gene_kind`, `/tool_evidence` of the whole-assembly file; the `/note` of a CDS `clusters/` rebuilds from the consolidated coordinates) are added after the cut. A FASTA+GFF3 synthesis still copies every GFF3 attribute onto the CDS it builds (the records feed other tools as well); the cut applies to what is exported.

**Captain facts on the `region` feature (T195).** The `region` feature of a BGC with a nearest candidate captain also carries `/nearest_captain`, `/captain_distance_bp`, `/captain_side`, `/captain_strand_relation` and `/captain_first_gene` (§4.C). `clusters/*.gbk` carry none.

**`/translation` provenance.** A CDS carries a `/translation` only when (a) the assembly annotation declared one (kept verbatim), or (b) it was derived from the scaffold sequence exactly as `Bio.SeqFeature.translate` does: exons in transcript order, `/codon_start` applied (GFF3 phase + 1; FASTA+GFF3 synthesis writes it on every CDS) and `/transl_table` honoured. Translations are never invented. When no protein can be derived (undefined or all-`N` sequence, fewer than one codon after the phase offset, an internal stop codon, or a CDS with a part on neither strand) the CDS keeps its coordinates but gets `/pseudo` and `/note="translation unavailable: <reason>"` instead. A part on neither strand is a GFF3 `.` or `?`, or a rebuilt gene whose consolidated `strand` is `0` (T176): `SeqFeature.extract` would read it forward, so it is refused with `strand unknown`, while a CDS whose parts lie on both strands is still read part by part, each on its own strand. A GenBank feature table has no symbol for "strand unknown", so the location of such a CDS in a file written from a FASTA+GFF3 assembly reads like a forward one; the `/pseudo` and the note are what say otherwise.

**`clusters/<consolidated_id>.gbk`** is the CoreFinder input (and the BiG-SCAPE staging under `consolidated/predicted_bgcs/` follows the same rule, with exon structure kept and CDS crossing a candidate's boundary left out; its left-out CDS are logged and counted in `metadata.bigscape.cds_skipped` instead of a `COMMENT`): every CDS in it has a `/translation`. CDS without one are removed from the file and listed in the record's `COMMENT` block (`CDS excluded from CoreFinder/BiG-SCAPE input (no derivable translation): <locus_tag>: <reason>; …`). When the sliced window carries no CDS annotation, single-interval CDS are rebuilt from the consolidated gene coordinates with `/codon_start=1` and a `/note` saying that exon structure and phase are unknown; they are kept only if that frame translates cleanly.

**Each file names its BGC and the directories hold only the last export (T108).** The DEFINITION of a `clusters/` (and `clusters_excluded/`) file reads `Consolidated BGC <consolidated_id> on <scaffold>:<start>-<end> (<class>, <tier> tier)`, with the 1-based inclusive span of the BGC; Chemical Classification takes a file as a BGC's region only when its id, scaffold and span equal that BGC's, because consolidated ids are renumbered on every run. An export first removes the `*.gbk` files an earlier export left directly in `clusters/` and `clusters_excluded/` (both are consolidation's own; other names and sub-directories are left alone). The directories exist only when CoreFinder ran inside the consolidation (`--run-corefinder`).

**`clusters_excluded/<consolidated_id>.gbk`** holds BGCs that cannot feed the tools: the scaffold is absent from the loaded assembly or has no nucleotide sequence (an all-`N` record whose `source` feature says `/note="synthetic placeholder: <reason>; excluded from CoreFinder and BiG-SCAPE input"`, every CDS `/pseudo`), or no CDS has a derivable translation. The consolidation log names each excluded BGC and each dropped CDS.
