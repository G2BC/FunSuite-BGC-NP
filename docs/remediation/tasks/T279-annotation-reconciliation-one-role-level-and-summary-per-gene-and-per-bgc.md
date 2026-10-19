# T279 · Annotation: reconciliation — one role, level and summary per gene and per BGC

**Status:** todo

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

(empty until the card is run)

## Reporting

The final report carries: the branch and the commit hash; what changed per file group; each `Verify` command and its result with counts (pre-existing failures named as such); the base-against-branch evidence this card asks for; what stayed unverified and why; the exact copy-pasteable commands to run and test the feature; the commit message as committed; and any open question of the card's spec that the work touched, with what was found.
