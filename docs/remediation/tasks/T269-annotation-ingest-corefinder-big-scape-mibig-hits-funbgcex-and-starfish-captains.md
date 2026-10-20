# T269 · Annotation: ingest CoreFinder, BiG-SCAPE, MIBiG hits, FunBGCeX and starfish captains

**Status:** done (t269-annotation-ingest-step-1-context, <this commit>; `context_ingest` built, default, wired on CLI, Snakemake and web; 29 new tests on a trimmed real consolidated report plus 9 of 9 mutants caught; full unit suite 4,401 passed; ruff 0; snakefmt clean; snakemake -n 15 jobs; npm test 996 pass / 18 skipped / 0 fail and build OK; measured live on Af293 chromosome 6 with real CoreFinder (both ways), BiG-SCAPE, MIBiG, FunBGCeX, f-BGM and starfish outputs, and a consolidation A/B for the Step 1 change; not verified: a real captain that is a BGC gene (none on the host's genomes), an icsbgc anchor and a hit of consolidation's own MIBiG search as the top hit (each covered by tests built from the real report); no web render: no UI changed)

**Feature:** BGC Annotate (Step 2)

BGC Annotate (Step 2), phase 2 · effort S · depends on: T265 · spec: `docs/bgc_annotate.md` (written by T262) §3, §4, §7

**Order.** After T265.

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, the spec named above and the files listed under **Files**.

## Decided (the user, 2026-10-19)

- **31 (D2)** per-gene evidence under `results/{sample}/bgc_annotate/` plus a summary block per gene and per BGC in the consolidated report (`models.py` → `bgc.ts` → `docs/data_dictionary.md`).
- **36 (D7)** decision 7 holds for annotation: one genome per sample; starfish only `find` + `classify`; element boundaries, cargo, naves and haplotypes are out of scope and never approximated; no delimiting via Starbase/FungAGE; the report models only `nearest_captain`.
- **38** levels E1–E5; approved role list; scope = consolidated-BGC genes, no flanks; default tool list approved; `gene`/`product` kept as identity labels.

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, the spec this card names (only the sections it cites) and the files listed under **Files**. Do **not** read the audit report, its journals, or other task files (except a dependency card this one names, and only the section it cites).
2. Budget: one task = one branch = one commit, in its own git worktree off the branch of the card it depends on; never touch the main checkout, `~/funsuite-demo/` (read-only), `third_party/` or port 8080. A card lists about ten files; if the work grows beyond that, stop, split the remainder into a new card under `docs/remediation/tasks/`, and commit what is done and green.
3. Rules that apply to every card: never reimplement a wrapped tool's algorithm; no downloads or configuration at run time (`funsuite setup` does all of it, `AGENTS.md` Mandatory Rule); a missing binary, package, weight or database is a loud pre-flight failure, never a silent fallback; an upstream value carries `method: upstream:<tool>@<version>`, any value not produced by an upstream tool carries `method: funsuite-heuristic:<name>` (T01) or is `null`; anything marked *unverified* is measured, never guessed (reproduce on the base build first); a data-contract change goes in `consolidation/models.py`, `web/src/types/bgc.ts`, `docs/data_dictionary.md` and `web/src/tests/dataIngestion.test.mjs` together, and results trees and web jobs written before decision 30 need not load (the user, 2026-10-19); a reader that meets one stops with a message saying it predates the five-step layout and must be re-run; a new tool is wired in the CLI, Snakemake (adapter and `ToolAdapterFactory`), the web runner, `setup_tools.py` (a `SetupStep`, a `TOOL_ENVS` entry, `KNOWN_TOOLS`) and the package `ToolRegistry`; every asset path goes through `tool_assets.tool_asset_root` (decision 23); `ruff check src workflow tests` stays at 0 findings; the running frontend never shows mock data.
4. Every task ends with: its `Verify` commands run and their output reported honestly; the docs the card names updated (`AGENTS.md` documentation rule); the Conventional-Commits message printed (commit only when asked); the card's `**Status:**` line set in this file (never edit `docs/remediation/README.md`: it is an index and the decisions, see its "How the board works").

## Why this card exists (state on 2026-10-19, base `f1f9320`)

Step 1 already produces per-gene and per-BGC context that Step 2 reconciliation needs: CoreFinder gene roles and product class (post-consolidation, `corefinder_annotation` rule; the 127-CDS cap enforced by `corefinder.MAX_CDS_PER_INPUT`), BiG-SCAPE families (`bigscape_clustering`), the MIBiG KnownClusterBlast top hit (`mibig_blast`), FunBGCeX's similar BGC (T134) and starfish candidate captains with `nearest_captain` (decisions 7 and 36). BGC-MAC stays in Chemical Classification (Step 4); Step 2 does not read Steps 3–5.

## Task card

**T269 · Turn existing Step 1 context into Step 2 evidence, captain-only for starfish** — S · spec `docs/bgc_annotate.md` (written by T262) §3, §4, §7 —

Files: `src/funsuite_bgc_np/bgc_annotate/context_ingest.py` (new; reads the consolidated report, never the raw tool outputs again), `src/funsuite_bgc_np/annotation_vocab.yaml`, `tests/test_annotation_context.py`, `docs/bgc_annotate.md` (§ context).

Do:
0. Rows: `corefinder_gene_role` (gene; ML, E4; `biosynthetic` is an independent core vote), `corefinder_product_class` (BGC), `gcf_membership` and `mibig_family_link` (BGC), `mibig_similarity` and `funbgcs_similar_bgc` (BGC, names only), `starship_captain` (gene: the candidate captain gene and its family; decision 36: nothing about elements, cargo or position inside an element).
1. Every row keeps the Step 1 `method` of its source.

Verify:

```bash
python -m pytest -m "not integration" -q && ruff check src workflow tests
uvx snakefmt==2.0.3 --check workflow Snakefile && snakemake -n --configfile .tests/integration/config/config.yaml
npm --prefix web test && npm --prefix web run build
python -m pytest tests/test_annotation_context.py -q
```

Done when: Step 1 context reaches Step 2 as evidence without re-running a tool, starfish rows are captain-only, and a sample without one of these sources (for example starfish not enabled) ingests what exists and records what was absent.

Commit: `feat(annotation): ingest CoreFinder, BiG-SCAPE, MIBiG, FunBGCeX and captain context as Step 2 evidence`

## Outcome

**What was built.** `src/funsuite_bgc_np/bgc_annotate/context_ingest.py`: the default annotator `context_ingest` runs no
tool and reads one file, the consolidated report, never a tool's own output (spec `docs/bgc_annotate.md` §13). Gene rows:
`corefinder_gene_role` (E4, ML; from both ways the report records CoreFinder: the gene `origins` of the
`corefinder_annotation` rule's run and `annotations.corefinder_function` of `--run-corefinder`; one row per gene and label
naming both ways when they agree), `miner_core_call` (f-BGM's `putative_core_enzyme`, E4; icsbgc's PF05141 anchor and
co-anchors with the anchor scan's own method, E3), `starship_captain` (E3, an `existing` captain whose locus tag is a gene
of a BGC; captain gene, family and coordinates only). BGC rows: `corefinder_product_class` (E4), `gcf_membership` (one per
BiG-SCAPE family of the BGC's records, with the other BGCs of the family and the below-cutoff edges, E4), `mibig_hit`
(`mibig_top_hit`, names only, E4), `funbgcs_similar_bgc` (names only, E4), `captain_proximity` (`nearest_captain`, read
never recomputed, E5, P5). Every row keeps the `method` its source recorded; one without gives no row and a warning. The
summary (`metadata.annotator_summaries.context_ingest`) says per source what the report records (ingested / not_run with
why / skipped with its reason / failed), which miners' core genes are another annotator's or not a call, and the rows per
feature type. The vocabulary needed no change: every feature type was already in `annotation_vocab.yaml` 1.1.0 (T263).

**The card's step 0 against the contract.** The card named `mibig_family_link` and `mibig_similarity`; the contract (spec
§4.1, vocabulary, T263) has `mibig_hit` (T269's) and `mibig_similarity` (T267's, antiSMASH's KnownClusterBlast and
ClusterCompare). T269 writes `mibig_hit` and no `mibig_family_link`: FunSuite's BiG-SCAPE runs no MIBiG mode (decision
22), so no family links to a MIBiG cluster, and adding the type would be a contract change with nothing to fill it.

**Wiring.** `reads_bgc_mining_tools` is empty (every source is optional and the consolidated report, the rule's own input,
holds them all), so `annotators_for_bgc_mining` always includes it: a web job runs it (`--annotators=...,context_ingest`),
a config without `tools.bgc_annotate` runs it, and `common.smk` lists it with no `BGC_ANNOTATE_READS_BGC_MINING` entry
and no extra rule input. `config.yaml`, the integration config, the Snakefile comment, the CLI help and the web runner's
comments name it.

**Step 1 change (needed for provenance).** The `corefinder_annotation` rule's labels reached the report as gene `origins`
without a `method`, so a row could not cite CoreFinder's version (spec §3.3 rule 2). `CoreFinderParser` now reads the
JSON summary's `method` and `ConsensusMerger._consolidate_genes` copies each record's `method` onto the origins it makes.
A/B on two copies of the T269 tree (base `2a605fb` against this branch, every tool run reused): the JSON reports differ
only in the 372 origins that now carry a method (CoreFinder 328, FunBGCeX 20, f-BGM 14, SMIPS 10; antiSMASH's tool
predictions record no method, so neither do their origins), once the CoreFinder record's `core_genes` / `tailoring_genes`
are compared as sets; the TSV, GFF3 and GenBank exports are byte-identical.

**Measured** (Af293 chromosome 6, `NC_007199.1`: T268's tree, `funsuite corefinder` on its six antiSMASH regions (776 s,
10.8 GB peak resident memory), the demo's starfish output of the same genome, `funsuite consolidate --run-corefinder
--captain-max-distance-bp 100000` (826 s), then `funsuite bgc-annotate` with the three built annotators (5.1 s, 664 MB;
`context_ingest` 0.02 s)): 176 gene rows on 173 of 177 genes (173 `corefinder_gene_role`, 3 f-BGM `miner_core_call`) and
27 BGC rows (9 product classes, 7 families on 6 BGCs, 4 MIBiG hits, 5 FunBGCs entries, 2 captain proximities); the 164
genes both CoreFinder runs labelled got the same label from both; every BiG-SCAPE family holds the records of one BGC only
(on one genome a family groups the tools' records of a locus); all four top MIBiG hits are antiSMASH's own; no captain is a
gene of a BGC, so no `starship_captain` row on this host; a re-run read the cache and wrote the same bytes. Details in spec
§13 item 7.

**Fixture.** `tests/fixtures/annotation/context_ingest/`: the measured report trimmed to three BGCs (66 genes) and their
translations, with README and `trim_consolidated_report.py` (same input, same bytes; host paths removed).

**Found, not done (new cards).** T327: FunBGCeX's `core_genes` hold its class label, never a gene, so the report records
no FunBGCeX core call (its per-protein `_analysis.csv` has them); T328: consolidation writes the CoreFinder record's gene
lists in Python set order, so two identical consolidations differ in bytes (5 of 9 BGCs in the A/B).

**Open questions for later cards.** P10 (T279) names antiSMASH's and SMIPS's core calls; how f-BGM's (ML, E4) and icsbgc's
(E3) `miner_core_call` rows vote is T279's to decide. antiSMASH's tool predictions carry no `method` in the report (not
needed here: antiSMASH's facts are T267's, from the JSON).

## Reporting

The final report carries: the branch and the commit hash; what changed per file group; each `Verify` command and its result with counts (pre-existing failures named as such); the base-against-branch evidence this card asks for; what stayed unverified and why; the exact copy-pasteable commands to run and test the feature; the commit message as committed; and any open question of the card's spec that the work touched, with what was found.
