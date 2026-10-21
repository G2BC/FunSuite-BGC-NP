# T263 · BGC Annotate: the data contract in code

**Status:** done (t263-bgc-annotate-the-data-contract, <this commit>; verified: `tests/test_annotation_contract.py` 117 passed (the vocabulary against the spec's tables §4.1-§4.5 and §8, the sequence key and evidence id against hashlib, every model rule with its mutant, the merge on a tmp results tree), full unit tier green, ruff 0, `npm test` 990 pass / 0 fail / 18 skipped (the real-sample tests, no local results), `npm run build` ok, snakefmt and `snakemake -n` ok, 8 of 8 hand mutants of the four contract places caught by the ingestion test, the wheel carries `annotation_vocab.yaml`; unverified: nothing writes a BGC Annotate report yet (T265+), so the merge ran only on synthetic reports, and no UI reads `annotation` (T281), so no render was made)

**Feature:** BGC Annotate (Step 2)

BGC Annotate (Step 2), phase 1 · effort M · depends on: T262 (decided) · spec: `docs/bgc_annotate.md` (written by T262) §2–5

**Order.** After T262; T264 and T265 build on it.

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, the spec named above and the files listed under **Files**.

## Decided (the user, 2026-10-19)

- **31 (D2)** per-gene evidence under `results/{sample}/bgc_annotate/` plus a summary block per gene and per BGC in the consolidated report (`models.py` → `bgc.ts` → `docs/data_dictionary.md`).
- **38** levels E1–E5; approved role list; scope = consolidated-BGC genes, no flanks; default tool list approved; `gene`/`product` kept as identity labels.

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, the spec this card names (only the sections it cites) and the files listed under **Files**. Do **not** read the audit report, its journals, or other task files (except a dependency card this one names, and only the section it cites).
2. Budget: one task = one branch = one commit, in its own git worktree off the branch of the card it depends on; never touch the main checkout, `~/funsuite-demo/` (read-only), `third_party/` or port 8080. A card lists about ten files; if the work grows beyond that, stop, split the remainder into a new card under `docs/remediation/tasks/`, and commit what is done and green.
3. Rules that apply to every card: never reimplement a wrapped tool's algorithm; no downloads or configuration at run time (`funsuite setup` does all of it, `AGENTS.md` Mandatory Rule); a missing binary, package, weight or database is a loud pre-flight failure, never a silent fallback; an upstream value carries `method: upstream:<tool>@<version>`, any value not produced by an upstream tool carries `method: funsuite-heuristic:<name>` (T01) or is `null`; anything marked *unverified* is measured, never guessed (reproduce on the base build first); a data-contract change goes in `consolidation/models.py`, `web/src/types/bgc.ts`, `docs/data_dictionary.md` and `web/src/tests/dataIngestion.test.mjs` together, and results trees and web jobs written before decision 30 need not load (the user, 2026-10-19); a reader that meets one stops with a message saying it predates the five-step layout and must be re-run; a new tool is wired in the CLI, Snakemake (adapter and `ToolAdapterFactory`), the web runner, `setup_tools.py` (a `SetupStep`, a `TOOL_ENVS` entry, `KNOWN_TOOLS`) and the package `ToolRegistry`; every asset path goes through `tool_assets.tool_asset_root` (decision 23); `ruff check src workflow tests` stays at 0 findings; the running frontend never shows mock data.
4. Every task ends with: its `Verify` commands run and their output reported honestly; the docs the card names updated (`AGENTS.md` documentation rule); the Conventional-Commits message printed (commit only when asked); the card's `**Status:**` line set in this file (never edit `docs/remediation/README.md`: it is an index and the decisions, see its "How the board works").

## Why this card exists (state on 2026-10-19, base `f1f9320`)

The repository's data contract lives in three hand-synced places (`consolidation/models.py` → `web/src/types/bgc.ts` → `docs/data_dictionary.md`) plus `web/src/tests/dataIngestion.test.mjs` (CLAUDE.md, "Data contract & coordinates"). Decision 31 puts per-gene evidence under `results/{sample}/bgc_annotate/` and summary blocks in the consolidated report.

## Task card

**T263 · Add the annotation evidence, gene and BGC summary models and the vocabulary** — M · spec `docs/bgc_annotate.md` (written by T262) §2–5 —

Files: `src/funsuite_bgc_np/consolidation/models.py` (`AnnotationEvidence`, `GeneAnnotation`, `BgcAnnotationSummary`, `BgcAnnotateReport`; optional `annotation` blocks on `GeneFeature` and `ConsolidatedBGC`), `src/funsuite_bgc_np/annotation_vocab.yaml` (new package data: feature types with owner tool, evidence classes with ECO ids, roles with MIBiG categories, levels), `web/src/types/bgc.ts`, `docs/data_dictionary.md` (new §8 BGC Annotate), `web/src/tests/dataIngestion.test.mjs`, `tests/test_annotation_contract.py` (new), `pyproject.toml` (package data, if needed).

Do:
0. Models exactly as spec §2–5; every consumer-facing table leads with `genome_id`/sample, `locus_tag`, `protein_id`; the sequence key is internal.
1. Vocabulary validation: a feature type must exist in the vocabulary and belong to the tool that emits it; tested.
2. Reports written before this card need not load (the user, 2026-10-19); a report from a run whose Step 2 ran no annotator is valid and says so.

Verify:

```bash
python -m pytest -m "not integration" -q && ruff check src workflow tests
uvx snakefmt==2.0.3 --check workflow Snakefile && snakemake -n --configfile .tests/integration/config/config.yaml
npm --prefix web test && npm --prefix web run build
python -m pytest tests/test_annotation_contract.py -q
```

Done when: the models, vocabulary, TypeScript types and dictionary agree (the ingestion test checks them).

Commit: `feat(annotation): add the functional annotation data contract and vocabulary`

## Outcome

Done on 2026-10-19 on `t263-bgc-annotate-the-data-contract` (stacked on `t254-five-steps-docs-renamed-by-function`).

**What is in code.**
- `src/funsuite_bgc_np/annotation_vocab.yaml` (package data, `version` `1.0.0`): the 5 levels, the 8 evidence classes with their
  ECO ids and labels (re-read in OLS4 on 2026-10-19: all 8 match the spec, none obsolete), the 13 annotators of spec §8 with their
  cards (`annotation_reconcile` marked as the one that writes no row), the 61 feature types of §4.1 with their scope and, per owner
  card, the annotator it builds and the evidence class of its rows, the 13 roles with the MIBiG categories, the pinned MIBiG
  gene-function schema, the 5 integrity values and the 6 flags. The wheel includes it with no `pyproject.toml` change (hatchling's
  `packages` takes every non-ignored file; checked by building the wheel).
- `src/funsuite_bgc_np/annotation_contract.py`: the vocabulary loader (lazy, so importing the models reads no file; the YAML is
  checked against its own rules on load), `check_feature_type` (a feature type exists, has the row's scope, belongs to the annotator
  that writes it, with the evidence class of that pair), `sequence_key` / `NoUsableTranslation` (spec §1.5), `evidence_id_for`
  (§3.1; a value not recorded hashes as the empty string), the two column orders of the evidence tables.
- `consolidation/models.py`: `AnnotationEvidence` (gene and BGC rows; the model refuses a row whose `evidence_id` is not the hash
  of its own fields, a `not_computed` method, a `funsuite` tool without a `funsuite-heuristic` method, an upstream method whose
  version is not `tool_version`, a database without its version, a BGC position without `coord_system: genome`, and any feature
  type the vocabulary does not give that annotator), `AnnotationFlag`, `AnnotationConflict`, `GeneAnnotation` (the single-record
  rules of §5/§6: E5 exactly when `unknown`, no row means E5, `reaction_class` only at E1, E1 needs integrity competent or
  not_applicable, E2 needs competent, `housekeeping_likely` needs its flag, `no_usable_translation` means E5 and nothing ran),
  `BgcAnnotationSummary`, `AnnotationToolRun`, `AnnotationDatabase`, `AnnotationWarning`, `BgcAnnotateReport` (its validator
  checks that the BGC counts and fractions are those of its gene summaries, that membership is consistent both ways, and that a
  `tools_run` only names annotators that are `done`); `GeneFeature.annotation` and `ConsolidatedBGC.annotation` (default `null`).
  The new models use `extra="forbid"` (the older ones ignore unknown keys): the contract is new, so an unknown key is a writer's
  mistake.
- `step_reports.py`: `BGC_ANNOTATE_REPORT` (`bgc_annotate/bgc_annotate.json`), `BGC_ANNOTATE_EVIDENCE_DIR`, `BGC_ANNOTATE_RAW_DIR`,
  `bgc_annotate_evidence_table(annotator, bgc=)`.
- `server/pipeline_runner.py`: `merge_step_reports` looks up `BGC_ANNOTATE_JSON`, validates it whole against `BgcAnnotateReport`
  (a broken report is a merge failure, nothing of it merged) and `attach_bgc_annotation` puts each gene summary on its gene in every
  BGC it names and each BGC summary on its BGC (a summary for a gene or BGC the dataset does not hold is one warning).
- `web/src/types/bgc.ts`: the five unions and the five entities that reach the dataset, and `annotation` on `GeneFeature` and
  `ConsolidatedBGC`; the report-level entities are not typed (the web receives the merged dataset, never the report).
- `docs/data_dictionary.md`: new §8 BGC Annotate (A-I the entities, J the vocabulary, generated from the YAML), rows in §2 and §3,
  §0 and §0c; the old §8-§11 are now §9-§12 (every reference updated: the dictionary itself, `chemical_classification.md`,
  `chemical_structure_routing.md`, `chemical_structure_routing_impact.md`, `ontology.py`).
- `web/src/tests/dataIngestion.test.mjs`: one test (T263) that compares the five dataset entities across `models.py`, `bgc.ts` and
  the dictionary, documents the four report-level ones, checks `annotation` in the three places, the five vocabulary lists across
  the YAML, `models.py` and `bgc.ts`, and every term of the YAML in §8.J (8 of 8 hand mutants caught).

**The constraint of `docs/pipeline_five_steps.md` §5 against spec §2.2.** No conflict once "the consolidated report" is read as
the dataset the web reads: §2.1 already puts the summaries in the step report, and the existing merge already brings Steps 3-5's
records into the dataset the same way (`structure_prediction`, `chemical_classification`, `bioactivity_properties`). Implemented
that way: BGC Annotate never writes `consolidated/fungi_bgc_consolidated.json` (its genes and BGCs hold `annotation: null` on
disk), the server's merge sets the blocks, and a web job's one final write of the merged dataset (`enrich_consolidated_json`, after
every step, T266 keeps it after both branches) carries them as it carries the other steps' records. Spec §2.2 says so in one added
paragraph ("Where the blocks are written (T263)").

**Choices the spec left open (each recorded in the YAML, the dictionary or the models).**
1. `promoter_motif_hit` and `tf_motif` share one row of §4.1 marked **BGC**: read as both BGC scope (every column of a row applies
   to every name in it); T289 may change it as a contract change.
2. The opt-in cards T283-T291 name no annotator id in §8, so their feature types are reserved with `annotator: null` and no row of
   them is valid until their card names one (a contract change).
3. `BgcAnnotationSummary.tools_run` is an addition to §2.2's per-BGC list, with the gene's meaning ("searched, no hit" differs from
   "not run"), so the dataset says when a run ran no annotator (`[]`); and `BgcAnnotateReport.status`
   (`annotated` / `no_annotator_run`) is how the report says so (card item 2).
4. `GeneAnnotation` and `BgcAnnotationSummary` carry `method` (`funsuite-heuristic:annotation-reconcile`), the standing rule for
   values not produced by an upstream tool; a flag is an object (`flag`, `reason`, `evidence_ids`) because §1.5 asks for the reason
   of `no_usable_translation`; a BGC row's `bgc_ids` is `[bgc_id]` (§3.2 empties only `locus_tag`, `protein_id`, `seq_key`).
5. `integrity` is `null` when `catalytic_integrity` did not run on the gene and set exactly when it did; the integrity fraction's
   denominator is `competent`, `degraded` and `truncated_model`.

**Unverified item resolved.** §4.3's MIBiG schema: `schemas/mibig/gene/function.json` at `1af03a0` has the ten names the spec maps
(sha256 `b497be63...`, pinned in the YAML with the full commit); the file was last changed by `a7db6d9` (2024-02-27), before the
MIBiG 4.0 publication (Nucleic Acids Res. 2025, doi:10.1093/nar/gkae1115), and the repository has no release tags. Spec §4.3 now
says so.

**Not done here, on purpose.** `TOOL_DEFAULTS["bgc_annotate"]` (spec §5 rule 4): no code reads a threshold before T270, T276 and
T279, and an unused `defaults` section would enter the config and `JobParameters` contracts; the first card that reads one adds it.
The report-level facts (status, tool runs, versions) do not reach the dataset: T280/T281 decide whether the web tab needs them
(the merge would put them in the dataset's `metadata`). No new card.

## Reporting

The final report carries: the branch and the commit hash; what changed per file group; each `Verify` command and its result with counts (pre-existing failures named as such); the base-against-branch evidence this card asks for; what stayed unverified and why; the exact copy-pasteable commands to run and test the feature; the commit message as committed; and any open question of the card's spec that the work touched, with what was found.
