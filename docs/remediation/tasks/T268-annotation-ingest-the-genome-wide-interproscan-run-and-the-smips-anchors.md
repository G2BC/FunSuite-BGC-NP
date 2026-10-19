# T268 · Annotation: ingest the genome-wide InterProScan run and the SMIPS anchors

**Status:** todo

**Feature:** BGC Annotate (Step 2)

BGC Annotate (Step 2), phase 2 · effort M · depends on: T265, T256 · spec: `docs/bgc_annotate.md` (written by T262) §3, §4, §7

**Order.** After T265 and T256.

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, the spec named above and the files listed under **Files**.

## Decided (the user, 2026-10-19)

- **32 (D3)** InterProScan 6 runs **once** per genome, genome-wide, at the start of Step 1, with every member the release offers (FunFam, PANTHER and the licensed SignalP 6, DeepTMHMM and Phobius included); SMIPS reads it and Step 2 ingests it; a container engine and the licences become required.
- **38** levels E1–E5; approved role list; scope = consolidated-BGC genes, no flanks; default tool list approved; `gene`/`product` kept as identity labels.

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, the spec this card names (only the sections it cites) and the files listed under **Files**. Do **not** read the audit report, its journals, or other task files (except a dependency card this one names, and only the section it cites).
2. Budget: one task = one branch = one commit, in its own git worktree off the branch of the card it depends on; never touch the main checkout, `~/funsuite-demo/` (read-only), `third_party/` or port 8080. A card lists about ten files; if the work grows beyond that, stop, split the remainder into a new card under `docs/remediation/tasks/`, and commit what is done and green.
3. Rules that apply to every card: never reimplement a wrapped tool's algorithm; no downloads or configuration at run time (`funsuite setup` does all of it, `AGENTS.md` Mandatory Rule); a missing binary, package, weight or database is a loud pre-flight failure, never a silent fallback; an upstream value carries `method: upstream:<tool>@<version>`, any value not produced by an upstream tool carries `method: funsuite-heuristic:<name>` (T01) or is `null`; anything marked *unverified* is measured, never guessed (reproduce on the base build first); a data-contract change goes in `consolidation/models.py`, `web/src/types/bgc.ts`, `docs/data_dictionary.md` and `web/src/tests/dataIngestion.test.mjs` together, and results trees and web jobs written before decision 30 need not load (the user, 2026-10-19); a reader that meets one stops with a message saying it predates the five-step layout and must be re-run; a new tool is wired in the CLI, Snakemake (adapter and `ToolAdapterFactory`), the web runner, `setup_tools.py` (a `SetupStep`, a `TOOL_ENVS` entry, `KNOWN_TOOLS`) and the package `ToolRegistry`; every asset path goes through `tool_assets.tool_asset_root` (decision 23); `ruff check src workflow tests` stays at 0 findings; the running frontend never shows mock data.
4. Every task ends with: its `Verify` commands run and their output reported honestly; the docs the card names updated (`AGENTS.md` documentation rule); the Conventional-Commits message printed (commit only when asked); the card's `**Status:**` line set in this file (never edit `docs/remediation/README.md`: it is an index and the decisions, see its "How the board works").

## Why this card exists (state on 2026-10-19, base `f1f9320`)

T256 writes one genome-wide InterProScan 6 run per sample with the extended application set (JSON and TSV, GO terms and pathways) and SMIPS anchor tables from it. Step 2 never runs InterProScan (decision 32); it ingests that run for every locus-member protein.

## Task card

**T268 · Ingest InterProScan matches, InterPro integration, architecture, GO and pathways, and SMIPS anchors** — M · spec `docs/bgc_annotate.md` (written by T262) §3, §4, §7 —

Files: `src/funsuite_bgc_np/bgc_annotate/interproscan_ingest.py` (new), `src/funsuite_bgc_np/annotation_vocab.yaml`, `config/config.yaml`, `tests/test_annotation_interproscan.py`, a real output fixture of ≤ 5 proteins, `docs/bgc_annotate.md` (§ domains).

Do:
0. Rows: one `domain` per signature match (`feature_id` = member accession; qualifiers member database, InterPro accession and description); one `domain_architecture` per protein (ordered non-overlapping Pfam/NCBIfam matches); `go_term`; `pathway`; SMIPS anchor type per gene. Licensed sequence-feature members, if installed, are left to T275.
1. A locus member without results is a Step 1 defect: stop and name it; never run InterProScan here.
2. Duplicated sequences at two locus tags: one set of rows per sequence key, reported at both locus tags (test).
3. Levels: E3; matches only from ML-based members E4.

Verify:

```bash
python -m pytest -m "not integration" -q && ruff check src workflow tests
uvx snakefmt==2.0.3 --check workflow Snakefile && snakemake -n --configfile .tests/integration/config/config.yaml
npm --prefix web test && npm --prefix web run build
python -m pytest tests/test_annotation_interproscan.py -q
```

Done when: every locus-member protein carries its InterProScan rows from the one Step 1 run, a missing result stops the step, and re-ingest adds nothing.

Commit: `feat(annotation): ingest the genome-wide InterProScan run and SMIPS anchors as Step 2 evidence`

## Outcome

(empty until the card is run)

## Reporting

The final report carries: the branch and the commit hash; what changed per file group; each `Verify` command and its result with counts (pre-existing failures named as such); the base-against-branch evidence this card asks for; what stayed unverified and why; the exact copy-pasteable commands to run and test the feature; the commit message as committed; and any open question of the card's spec that the work touched, with what was found.
