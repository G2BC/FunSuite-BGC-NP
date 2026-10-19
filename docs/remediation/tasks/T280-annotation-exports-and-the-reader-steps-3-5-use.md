# T280 · Annotation: exports and the reader Steps 3–5 use

**Status:** todo

**Feature:** BGC Annotate (Step 2)

BGC Annotate (Step 2), phase 3 · effort M · depends on: T279 · spec: `docs/bgc_annotate.md` (written by T262) §2

**Order.** After T279; before T281.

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

Consolidation already exports JSON, TSV, GFF3 and GenBank (`consolidation/etl.py`, `genome_io.export_consolidated_genbank`). Decision 31 puts the annotation summary into the consolidated report; the exports must carry it so clinker, BiG-SCAPE and users see it, and Steps 3–5 read it through one function, never the evidence tables.

## Task card

**T280 · Add the annotation to the consolidated exports and give Steps 3–5 one reader** — M · spec `docs/bgc_annotate.md` (written by T262) §2 —

Files: `src/funsuite_bgc_np/consolidation/etl.py` (TSV columns and GFF3 attributes: role, class, level, integrity), `src/funsuite_bgc_np/consolidation/genome_io.py` (GenBank CDS qualifiers `/fs_role`, `/fs_class`, `/fs_level`, `/fs_integrity`, `/note`; matched by `/locus_tag`, never by position; existing qualifiers unchanged), `src/funsuite_bgc_np/bgc_annotate/export.py` (new: `annotation/tf_family_counts.tsv`, per-BGC tables, `load_annotation_features()`), `docs/data_dictionary.md`, `tests/test_annotation_export.py`.

Do:
0. Every exported row carries the input `locus_tag`/`protein_id` (and BGC id) unchanged.
1. GenBank round-trip with Biopython; a clinker smoke run behind the integration tier.
2. `load_annotation_features()` is the only supported reader for Steps 3–5; document its columns.

Verify:

```bash
python -m pytest -m "not integration" -q && ruff check src workflow tests
uvx snakefmt==2.0.3 --check workflow Snakefile && snakemake -n --configfile .tests/integration/config/config.yaml
npm --prefix web test && npm --prefix web run build
python -m pytest tests/test_annotation_export.py -q
```

Done when: the exports carry the annotation with the input identifiers, the GenBank round-trips, and Steps 3–5 have one documented reader.

Commit: `feat(annotation): export the functional annotation and add the reader for Steps 3 to 5`

## Outcome

(empty until the card is run)

## Reporting

The final report carries: the branch and the commit hash; what changed per file group; each `Verify` command and its result with counts (pre-existing failures named as such); the base-against-branch evidence this card asks for; what stayed unverified and why; the exact copy-pasteable commands to run and test the feature; the commit message as committed; and any open question of the card's spec that the work touched, with what was found.
