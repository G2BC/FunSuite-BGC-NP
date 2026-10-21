# T327 · Consolidation: record FunBGCeX's per-gene core calls, not its class label, as core genes

**Status:** todo

**Feature:** Step 1: one run per tool

Step 1: one run per tool · effort S · depends on: T269 (stacked below) · decisions 34, 38 · helps: T279 (P10 core calls)

**Order.** Before T279.

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, `docs/bgc_annotate.md` §4.1 and §13, and the
files listed under **Files**.

## Why this card exists

T269 measured which miners the consolidated report records a per-gene core call for (spec §4.1 `miner_core_call`, §13
item 2). `consolidation/parsers/funbgcex.py` reads `allBGCs.csv` and writes `core_genes = [raw_class]`: the BGC's
"Core enzymes" class label (`NRPS, chimeric TS`), never a gene. The merger then finds no gene of that name, so the report
holds no FunBGCeX core gene at all (Af293 chromosome 6, T269's tree: 10 FunBGCeX predictions, 0 core genes on the 177
genes of the BGCs), and the `FunBGCeX` `ToolEvidence.metadata.core_genes` names a class, not a gene. FunBGCeX does name its
core proteins: its per-protein `results/<genome>_results/CSVs/<genome>_analysis.csv` has a `core` column, which Chemical
Structure's routing evidence already reads (`routing_evidence.FUNBGCEX_ANALYSIS_PATTERN`, `funbgcex_analysis_files`).
BGC Annotate's `context_ingest` reads the consolidated report only (card T269), so FunBGCeX's core calls never reach Step 2.

## Task

1. Read FunBGCeX 1.0.1's writer of `<genome>_analysis.csv` (the installed `funbgcex` package) for the meaning of `core`
   and how its protein ids map to the input's locus tags (FunBGCeX scaffolds lack the `.1` version: memory
   `host-tooling-state.md`); never guess the column.
2. In the FunBGCeX parser, put the locus tags FunBGCeX calls core in `core_genes` (with their labels in the metadata), and
   keep the class label where it belongs (`raw_class`); a protein that maps to no gene is a `run_notes` sentence.
3. Add a `FunBGCeX` reader to `bgc_annotate/context_ingest.py` (`CORE_CALL_READERS`, level hint from spec §5: FunBGCeX's
   core detection is profile-HMM based, E3, to be confirmed against its source) and drop it from
   `CORE_CALLS_READ_ELSEWHERE`.
4. Tests on a trimmed real `_analysis.csv` (the T269 tree's `funbgcex/` output); docs: `docs/bgc_mining.md`, spec §13 item 2
   and §4.1, data dictionary §6.

Files: `src/funsuite_bgc_np/consolidation/parsers/funbgcex.py`, `src/funsuite_bgc_np/bgc_annotate/context_ingest.py`,
`tests/test_consolidation.py` or a new test, `docs/bgc_annotate.md`, `docs/bgc_mining.md`.

Verify: `python -m pytest -m "not integration" -q && ruff check src workflow tests`; a real `funsuite consolidate` A/B on
T269's tree (only `core_genes` / `origins` of FunBGCeX change; BGCs, spans, tiers unchanged).

Commit: `fix(consolidation): record FunBGCeX's per-gene core calls as core genes`
