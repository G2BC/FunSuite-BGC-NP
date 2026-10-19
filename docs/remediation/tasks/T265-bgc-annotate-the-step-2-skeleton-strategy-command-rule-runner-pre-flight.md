# T265 · BGC Annotate: the Step 2 skeleton — strategy, command, rule, runner, pre-flight

**Status:** done (t265-bgc-annotate-the-step-2-skeleton, this commit; unit tier 4137 passed / 0 failed, ruff 0, snakefmt clean, `snakemake -n` with the integration config plans `bgc_annotate` after `bgc_consolidation` with no edge to `chemical_structure`, web 990 pass / 0 fail and build OK; a real `funsuite bgc-annotate` and a real Snakemake `bgc_annotate` job on a scratch copy of the demo's NC_007199.1 tree wrote a valid `no_annotator_run` report that merges into the dataset; the cache was exercised live with a stand-in tool on the 165 real proteins. Unverified: no real annotator exists, `--use-conda` activation of the named root env from a worktree, the web runner (T266))

**Feature:** BGC Annotate (Step 2)

BGC Annotate (Step 2), phase 1 · effort L · depends on: T263; merged with the renumbering train · spec: `docs/bgc_annotate.md` (written by T262) §1–3, §8

**Order.** After T263; merged together with T250–T254 and T266 so `main` shows five steps only when Step 2 exists.

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, the spec named above and the files listed under **Files**.

## Decided (the user, 2026-10-19)

- **30 (D1)** five steps: 1 bgc-mining, 2 bgc-annotate (new), 3 chemical-structure, 4 chemical-classification, 5 bioactivity-properties; numbers only in UI badges, stage order and docs titles; names by function in code and interface; numeric names removed outright; Steps 2 and 3 run in parallel; old results need not load.
- **31 (D2)** per-gene evidence under `results/{sample}/bgc_annotate/` plus a summary block per gene and per BGC in the consolidated report (`models.py` → `bgc.ts` → `docs/data_dictionary.md`).
- **38** levels E1–E5; approved role list; scope = consolidated-BGC genes, no flanks; default tool list approved; `gene`/`product` kept as identity labels.

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, the spec this card names (only the sections it cites) and the files listed under **Files**. Do **not** read the audit report, its journals, or other task files (except a dependency card this one names, and only the section it cites).
2. Budget: one task = one branch = one commit, in its own git worktree off the branch of the card it depends on; never touch the main checkout, `~/funsuite-demo/` (read-only), `third_party/` or port 8080. A card lists about ten files; if the work grows beyond that, stop, split the remainder into a new card under `docs/remediation/tasks/`, and commit what is done and green.
3. Rules that apply to every card: never reimplement a wrapped tool's algorithm; no downloads or configuration at run time (`funsuite setup` does all of it, `AGENTS.md` Mandatory Rule); a missing binary, package, weight or database is a loud pre-flight failure, never a silent fallback; an upstream value carries `method: upstream:<tool>@<version>`, any value not produced by an upstream tool carries `method: funsuite-heuristic:<name>` (T01) or is `null`; anything marked *unverified* is measured, never guessed (reproduce on the base build first); a data-contract change goes in `consolidation/models.py`, `web/src/types/bgc.ts`, `docs/data_dictionary.md` and `web/src/tests/dataIngestion.test.mjs` together, and results trees and web jobs written before decision 30 need not load (the user, 2026-10-19); a reader that meets one stops with a message saying it predates the five-step layout and must be re-run; a new tool is wired in the CLI, Snakemake (adapter and `ToolAdapterFactory`), the web runner, `setup_tools.py` (a `SetupStep`, a `TOOL_ENVS` entry, `KNOWN_TOOLS`) and the package `ToolRegistry`; every asset path goes through `tool_assets.tool_asset_root` (decision 23); `ruff check src workflow tests` stays at 0 findings; the running frontend never shows mock data.
4. Every task ends with: its `Verify` commands run and their output reported honestly; the docs the card names updated (`AGENTS.md` documentation rule); the Conventional-Commits message printed (commit only when asked); the card's `**Status:**` line set in this file (never edit `docs/remediation/README.md`: it is an index and the decisions, see its "How the board works").

## Why this card exists (state on 2026-10-19, base `f1f9320`)

`AGENTS.md` requires a swappable strategy per step (`workflow/scripts/strategies/`, selected in `config/config.yaml`), adapters for external tools and the factories (`workflow/scripts/factory.py`); the package `ToolRegistry` (`base.py`) and the workflow `ToolAdapterFactory` are separate registries (CLAUDE.md). Step 2 has no strategy, rule, command or runner yet. Every annotator card after this one only adds a tool to this skeleton.

## Task card

**T265 · Add the annotation strategy, command, rule and the runner every annotator plugs into** — L · spec `docs/bgc_annotate.md` (written by T262) §1–3, §8 —

Files: `workflow/scripts/strategies/base.py` (`BgcAnnotateStrategy`), `workflow/scripts/strategies/annotation_strategies.py` (new: `EnsembleAnnotationStrategy`), `workflow/scripts/factory.py` (strategy `ensemble`), `workflow/rules/bgc_annotate.smk` (new rule `bgc_annotate`: input the consolidated report and the Step 1 outputs it ingests; output `results/{sample}/bgc_annotate/`; no Step 3–5 rule waits for it until a card makes one read its exports), `workflow/Snakefile` (include; `bgc_annotate` and `chemical_structure` both start after Step 1 and run in parallel, decision 30), `workflow/scripts/run_bgc_annotate.py` (dual-mode rule script), `src/funsuite_bgc_np/bgc_annotate/` (new package: `runner.py` — scope from the consolidated report, translations via `genome_io`, sequence-key dedup, per-tool cache manifest of tool version + database version + parameters, `no_hit` records, chunks over `workflow.cores`), `src/funsuite_bgc_np/cli.py` (`funsuite bgc-annotate`, decision 30), `tests/test_annotation_runner.py`.

**Split.** (a) strategy, factory, rule, rule script; (b) the runner package and the CLI command, if (a) reaches ten files.

Do:
0. Check T262 decided and T263 merged.
1. The runner runs a tool once per distinct sequence key and cache key; a re-run with nothing changed invokes no tool (tested with a stand-in tool in tests only).
2. Failed chunks leave no partial output; a re-run retries them. No-hit sequences are recorded as such.
3. Pre-flight: `required_tools_for_step("bgc_annotate")` lists the enabled annotators; the `onstart` gate and `funsuite setup --check-only` verify them (CLAUDE.md, "Setup & preflight").
4. `tools.bgc_annotate` in the config lists the annotators (empty until T267); with an empty list the step writes an empty, valid `BgcAnnotateReport` that says no annotator ran, never placeholder values.

Verify:

```bash
python -m pytest -m "not integration" -q && ruff check src workflow tests
uvx snakefmt==2.0.3 --check workflow Snakefile && snakemake -n --configfile .tests/integration/config/config.yaml
npm --prefix web test && npm --prefix web run build
snakemake -n --configfile .tests/integration/config/config.yaml | grep bgc_annotate
python -m pytest tests/test_annotation_runner.py -q
```

Done when: Step 2 exists as a strategy, a rule, a command and a runner on the CLI and Snakemake paths; a second run invokes no tool; the standard gates pass.

Commit: `feat(annotation): add the Step 2 functional annotation strategy, command, rule and runner`

## Outcome

Done on `t265-bgc-annotate-the-step-2-skeleton` (off `t263-bgc-annotate-the-data-contract` 8023dd9). All four steps of the card, on
the CLI and Snakemake paths; the web runner and the Progress stage stay T266's.

**What was built.**
- `src/funsuite_bgc_np/bgc_annotate/` (new package). `annotator.py`: the `Annotator` interface every annotator card implements
  (`name` = its vocabulary id, `tool`, `required_tools` for the pre-flight, `chunk_size`, `cpus_per_chunk`, `bgc_rows`; `describe()` →
  `AnnotatorDescription` = tool version + source, databases, parameters, command, inputs; `annotate(proteins, workdir, context)` →
  rows by sequence key, `annotate_bgcs(...)` → rows by BGC), the registry `ANNOTATORS` (empty), `register_annotator`,
  `default_annotator_names()` (the vocabulary's `default: true` annotators that are built: `[]`), `resolve_annotators()` (an unbuilt
  spec annotator is refused naming its card, reconciliation and unknown names too), `annotator_tools()`, `proteins_fasta()`.
  `runner.py`: `load_scope()` (the genes of every `ConsolidatedBGC.genes`, no flank, each with its sorted `bgc_ids`; translations from
  `consolidated/fungi_bgc_consolidated.gbk`, matched by locus tag + scaffold + coordinates, the input's `/translation` else
  `genome_io.derive_cds_translation`, `/pseudo` with its recorded reason; `sequence_key()` per gene, a gene with none keeps its reason;
  one `ProteinInput` per distinct key with every locus tag carrying it) and `run_bgc_annotate()`: per annotator a cache key = sha256 of
  annotator + tool + tool version + databases + parameters; the proteins no valid chunk holds are split into chunks and run one after
  the other with every CPU, or `cpus // cpus_per_chunk` side by side; each chunk's rows are validated as `AnnotationEvidence` (identity
  fields are the runner's, a foreign field, two rows with one evidence id or a tab/newline cell fail the chunk), the tool's files
  renamed into `raw/<annotator>/<chunk>/` and the chunk written whole to `cache/<annotator>/chunks/<chunk>.json` (no-hit proteins stored
  as `[]`), plus `manifest.json`; a failed chunk is removed with its files, the run is `failed`, no table is written, and the next run
  searches only the missing proteins; stale chunks/raw dirs of another key are removed. Evidence tables `evidence/<annotator>.tsv`
  (and `.bgc.tsv`) sorted per spec §2.6 with the evidence id as tie-break, atomic; tables of annotators that did not run are removed; a
  built annotator not in the run is a `not_requested` tool run. The report is a `BgcAnnotateReport` (`annotated` / `no_annotator_run`,
  no summaries, `reconciliation_version` null) with `metadata` `consolidated_report`, `annotators`, `cpus`, `scope`, `cache`, `summaries`.
- `funsuite bgc-annotate <sample dir | consolidated json> [-o] [--annotators a,b] [--cpus] [--timeout-min] [--log-dir]`: an unbuilt
  annotator, a missing/unreadable report or GenBank are usage errors (exit 2) before the reporter; pre-flight through
  `required_tools_for_step("bgc_annotate", annotators=...)` (new branch, `[]` today); a failed annotator exits 1 after the report is written.
- `defaults.TOOL_TIMEOUTS_MIN["bgc_annotate"] = 1440`; `step_reports.BGC_MINING_GENBANK`, `BGC_ANNOTATE_CACHE_DIR`.
- Snakemake: `BgcAnnotateStrategy` (`strategies/base.py`), `EnsembleAnnotationStrategy` (`strategies/annotation_strategies.py`; always
  passes `--annotators=<list>`), `StrategyFactory.get_annotate_strategy` / `list_annotate_strategies`, `workflow/scripts/run_bgc_annotate.py`
  (dual mode), `workflow/rules/bgc_annotate.smk` (input the consolidated JSON, output `bgc_annotate/bgc_annotate.json` only so the cache
  outlives a rerun, `conda: "funsuite-bgc-np"`, `threads: rule_cpus("bgc_annotate")`), `workflow/Snakefile` (include, `BGC_ANNOTATE_TOOLS`,
  the target for every sample, the `onstart` gate key `bgc_annotate`), `common.smk` (`BGC_ANNOTATE_STRATEGIES`, `BGC_ANNOTATE_ANNOTATORS`
  = `()`, `BGC_ANNOTATE_CONFIG_KEYS`, `_check_bgc_annotate`, `timeouts.bgc_annotate`), both shipped configs (`bgc_annotate:` section,
  `timeouts.bgc_annotate`).
- Decided here (no decision asked): BGC Annotate runs on every sample, whatever `tools.bgc_annotate` holds (the card: an empty list
  writes the `no_annotator_run` report; spec §8 has no step switch). The runner's cache lives in `bgc_annotate/cache/` (added to spec
  §2.1 and dictionary §8).

**Verified.** `python -m pytest -m "not integration" -q`: 4137 passed, 0 failed (base on a `git archive` copy: 4089 passed + 3 failed
that need a git repository, `test_docs_layout` ×2 and `test_signalp6_assets`, which pass on the worktree); `tests/test_annotation_runner.py`
41 passed. `ruff check src workflow tests`: 0. `uvx snakefmt==2.0.3 --check workflow Snakefile`: clean. `snakemake -n --configfile
.tests/integration/config/config.yaml`: 13 jobs, `bgc_annotate` 1; `--rulegraph` edges `bgc_consolidation -> bgc_annotate`,
`bgc_consolidation -> chemical_structure`, none between the two. `npm --prefix web test`: 990 pass, 0 fail, 18 skipped; build OK.
Live, on a scratch copy of `~/funsuite-demo/results-full/NC_007199.1/consolidated`: `funsuite bgc-annotate` (worktree code) → 9 BGCs, 165
genes, 165 distinct keys, 0 without a usable translation, status `no_annotator_run`; `load_merged_dataset` merges it with no failure or
warning and leaves the consolidated JSON byte-identical; a real Snakemake job (`--allowed-rules bgc_annotate`, no `--use-conda`, onstart
gate included) ran `funsuite bgc-annotate ... --annotators= --cpus 2 --timeout-min 30.0` in 1.9 s; a stand-in tool (scratch script only)
on the 165 real proteins: 5 subprocess runs (chunks of 40), 27 keys with rows, a second run 0 tool runs, 5 chunks reused.

**Not verified.** No real annotator exists (T267-T279). `--use-conda` activation of the named root env from a worktree (known not to
work from a worktree, memory). `funsuite setup --check-only` was not run: no `SetupStep` changed. The web runner and stage (T266); the
web texts "Not run yet: this version has no runner for it" (`AboutPipelinePage.tsx`, `HomePage.tsx`) stay true for web jobs and are
T266's to reword.

## Reporting

The final report carries: the branch and the commit hash; what changed per file group; each `Verify` command and its result with counts (pre-existing failures named as such); the base-against-branch evidence this card asks for; what stayed unverified and why; the exact copy-pasteable commands to run and test the feature; the commit message as committed; and any open question of the card's spec that the work touched, with what was found.
