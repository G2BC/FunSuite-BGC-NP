# T279 · Annotation: reconciliation — one role, level and summary per gene and per BGC

**Status:** done (t279-annotation-reconciliation, <this commit>; every policy P1-P16 is data and tested on synthetic evidence (79 tests, 11 mutants of the module killed), every locus gene gets one role, level and summary traceable to evidence ids, reruns byte-identical; measured on NC_007199.1 with the twelve default annotators: 177 genes, 9 BGCs, the merged dataset carries every block; P4's KO list is empty pending card T346 (KEGG's terms), P7's ABC order table pending card T347, the class map's choices pending card T348)

**Feature:** BGC Annotate (Step 2)

BGC Annotate (Step 2), phase 3 · effort L · depends on: T267–T278 (synthetic evidence where a tool is not merged yet) · spec: `docs/bgc_annotate.md` (written by T262) §4–7

**Order.** After the default annotators; can start on synthetic evidence from T264.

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

Annotators emit evidence and never roles or final levels; one component turns all evidence into a role, a level and a summary per gene and per BGC, deterministically and traceably (spec §6). Consolidation's consensus tiers (High/Medium/Low) and Step 3's routes are different things and stay untouched.

## Task card

**T279 · Reconcile evidence into roles, levels, flags and summaries with the spec's policies** — L · spec `docs/bgc_annotate.md` (written by T262) §4–7 —

Files: `src/funsuite_bgc_np/bgc_annotate/reconcile.py` (new), `src/funsuite_bgc_np/resources/annotation_policies.yaml`, `src/funsuite_bgc_np/resources/annotation_class_map.yaml` (domain/family → protein class → default role), `src/funsuite_bgc_np/resources/primary_metabolism_kos.yaml`, `src/funsuite_bgc_np/consolidation/models.py` (fill `GeneAnnotation` and `BgcAnnotationSummary` only), `tests/test_annotation_reconcile.py`, `docs/bgc_annotate.md` (§ policies, if a wording changes).

Do:
0. Each policy of spec §6 is data in `annotation_policies.yaml` and has a unit test on synthetic evidence. Key ones: reaction class only from E1 references; ML-only evidence never sets a role alone (CoreFinder included) and stays ≤ E4; primary-metabolism flag from eggNOG KOs; captain genes → `starship_machinery` (decision 36: captain only); resistance needs an E1 reference labelled resistance (or a later FunARTS card); TF role needs `tf_candidate = tf` or a known ortholog; declared overlaps counted once.
1. Core calls: antiSMASH/SMIPS core → `scaffold_biosynthesis` unless contradicted (conflict flagged); a CoreFinder-only core is flagged `core_ml_only`; disagreement flagged `core_disagreement`.
2. Per BGC: member locus tags, counts per role and class, tailoring profile, TF families, transporter families, integrity fraction, unknown fraction, captain proximity.
3. `summary` is template text, never generated by a language model; `method: funsuite-heuristic:annotation-reconcile@<policies hash>`.
4. Property tests: every locus-member gene has exactly one annotation; levels only E1–E5; reruns byte-identical.

Verify:

```bash
python -m pytest -m "not integration" -q && ruff check src workflow tests
uvx snakefmt==2.0.3 --check workflow Snakefile && snakemake -n --configfile .tests/integration/config/config.yaml
npm --prefix web test && npm --prefix web run build
python -m pytest tests/test_annotation_reconcile.py -q
```

Done when: every policy is data and tested, every locus gene gets one role, level and summary traceable to evidence ids, and reruns are byte-identical.

Commit: `feat(annotation): reconcile evidence into roles, levels and summaries per gene and BGC`

## Outcome

Built on `t278-annotation-p450` (2026-10-21). Reconciliation is `src/funsuite_bgc_np/bgc_annotate/reconcile.py` (spec
`docs/bgc_annotate.md` §6 and the new §23), run by the runner last in every BGC Annotate run on the rows of the annotators
that finished in that run, never listed in `--annotators` / `tools.bgc_annotate`. It writes `genes` and `bgcs`
(`GeneAnnotation`, `BgcAnnotationSummary`, unchanged models), `reconciliation_version` and `metadata.reconciliation`, and its
own tool run (`annotation_reconcile`, `tool` `funsuite`, the three resources as databases); a failure is a `failed` run, a
warning and no summary (the CLI exits 1). The CLI and the web job's card print one reconciliation line. No contract field
changed (`models.py`, `bgc.ts` untouched); the data dictionary documents the new metadata, the tool run and how each field
is filled.

- **Resources (data, §6.1 rule 2).** `resources/annotation_policies.yaml`: P1-P16, each with its rule and its data
  (caps, rows that never inform a level, P1's reference roles and reaction classes, P7's membrane TC classes and ABC table,
  P10's rule-based and ML miners, P16's E2 sources). `resources/annotation_class_map.yaml`: 42 protein classes in precedence
  order (scaffold first, TCDB-only last) with default role, enzyme flag, EC prefixes, `core_compatible`,
  `sm_oxidoreductase`, `subclass_from`, and Pfam / InterPro / antiSMASH / feature identifiers; every Pfam accession checked
  against InterPro's API (2026-10-21), antiSMASH names from antiSMASH 8.0.4's `hmmdetails.txt`, the TE families read from
  T276's `te_domains.tsv`; `curation_status: proposed`. `resources/primary_metabolism_kos.yaml`: **empty** (see P4 below).
- **Thresholds and switches** in `TOOL_DEFAULTS["bgc_annotate"]` (recorded in a web job's `metadata.parameters`, part of the
  version), each at the spec's behaviour, for the user to flip after deciding: `reconcile_merops_min_unit_coverage` `None`
  (T340: B would be 0.5), `reconcile_p7_family_level` `False` (T342: A would be `True`),
  `reconcile_ignored_reference_databases` `[]` (T336: B would be `["FunBGCs"]`), `reconcile_ignored_annotators` `[]` (T338:
  B would be `["dbcan"]`), `reconcile_ignored_interproscan_members` `[]` (T332: C would be `["PIRSF", "PIRSR"]`; no rule
  reads an E-value). T330 (PTS extensions) and T335 (integrity extent) change no reconciliation rule.
- **P4 / KEGG.** KEGG's legal page (read 2026-10-21) is silent on redistribution and requires a commercial licence for
  non-academic use; its API is "only for academic use by academic users". Committing the KO list is not clearly allowed
  and building it at setup through that API would make every user call it, so the list is empty: P4 runs and flags no
  gene, and the report (`metadata.reconciliation.p4`), the CLI line and the web card say so. Card **T346** asks the source.
- **Interpretations the spec left open** (each data, each tested; card **T348** lists them for the user's review): the
  vote order at one level (a characterized reference's own role, then a rule-based core call, then the class); a
  reference's own role only from an experimental E1 candidate; a role only from evidence at E3 or better (E4-only genes are
  `unknown_conserved`); class consistency read on the reference's EC numbers; integrity `not_applicable` for a non-enzyme
  class with no rule, `not_assessed` otherwise; icsbgc's anchor a rule-based core call, f-BGM's an ML vote; a core-called
  gene never an edge gene (P4, P13); TCDB-only classes last and TCDB class 8 no role; P2's structure hits set no class (none
  is mapped); P7's ABC order table empty (card **T347**).
- **Tests.** `tests/test_annotation_reconcile.py`: 79 tests, one class per policy P1-P16 on synthetic rows built with
  `AnnotationEvidence.create`, the switches, the resources, the summaries, and 25 random layouts checking one valid
  annotation per gene, levels E1-E5, a report that validates and order-independent byte-identical output; 11 mutants of
  `reconcile.py` (P10 contradiction, P1 role source, P6, P12, E2 integrity, P4 edge, P16, P8, P13 edge, class precedence)
  each killed. `tests/test_annotation_runner.py`: the runner writes the summaries, a re-run gives the same, a failing
  reconciliation is a failed run with no summary; the no-annotator report now holds E5 summaries.
- **Measured** (this host, 10 CPUs; T278's NC_007199.1 tree copied, the twelve default annotators from their caches;
  base `t278-annotation-p450` against this branch on two copies): the step 5.5-6.9 s (base 7.5 s), reconciliation 0.18 s,
  0.36 GB maximum resident (base 0.32); every evidence table, derived table and `interproscan/` byte-identical to the
  base's; a re-run wrote the same gene and BGC summaries byte for byte. 177 genes: E1 13, E2 1, E3 158, E4 0, E5 5; roles
  `unknown_conserved` 81, `tailoring` 33, `other_enzymatic` 19, `transport` 15, `scaffold_biosynthesis` 12, `regulation`
  11, `unknown` 5, `te_derived` 1; flags `membership_support_weak` 73, `core_disagreement` 5, `core_ml_only` 1; conflicts P8
  2, P1 1, P10 1; 8 reaction classes. Known clusters (spec §23.10): fumiquinazoline 5/5 (both gold labels, FmqA scaffold,
  FmqC tailoring), fumisoquin 6/7, pyripyropene 8/9, gliotoxin 8/12 (misses: GliI, GliJ, FsqD, Pyr1 `other_enzymatic` by
  their class; GliK, GliT `unknown_conserved`: no class). The report grew from 107 KB to 2.2 MB (the BGC summaries' 1,097
  `context_rows`). `merge_step_reports` put an `annotation` on all 9 BGCs and 177 gene entries, the consolidated report
  untouched; the web's real-data ingestion tests on that merged dataset pass but for two that fail the same on the base's
  (the tree has no Chemical Structure report; its consolidation tiers predate a T125 rule).
- **Docs.** Spec §6.1 rule 3, P1, P2, P4, P7, P10, P13 (what T279 built), §8's row and the new §23; data dictionary §1.C
  (the switches) and §8 (metadata, tool run, field semantics); README, CLAUDE.md, `config/README.md`, `NOTICE`,
  `docs/third_party_licenses.md`, the CLI help, `common.smk` comments and the About page's BGC Annotate card (its frontend
  test updated). New cards: **T346** (P4's KO list source, decision), **T347** (P7's ABC order table with sources), **T348**
  (review of the class map and the interpretations, decision).

## Reporting

The final report carries: the branch and the commit hash; what changed per file group; each `Verify` command and its result with counts (pre-existing failures named as such); the base-against-branch evidence this card asks for; what stayed unverified and why; the exact copy-pasteable commands to run and test the feature; the commit message as committed; and any open question of the card's spec that the work touched, with what was found.
