# T328 · Consolidation: write CoreFinder's core and tailoring gene lists in a stable order

**Status:** todo

**Feature:** Step 1: one run per tool

Step 1: one run per tool · effort S · depends on: T269 (stacked below) · reproducibility rule (CLAUDE.md "Gotchas")

**Order.** Any time.

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md` and the files listed under **Files**.

## Why this card exists

T269's A/B of the consolidation (base and branch code on two copies of one tree, every tool run reused) found that two
runs of the same consolidation on the same inputs write different bytes: `ConsolidationEngine.integrate_corefinder_results`
(`src/funsuite_bgc_np/consolidation/etl.py`, the `--run-corefinder` path of `funsuite consolidate`, `bgc-mining` and a web
job) writes the CoreFinder `ToolEvidence.metadata.core_genes` and `tailoring_genes` as `list(cf_core)` /
`list(cf_tailoring)` of Python sets, whose order follows the process's string hash seed (`PYTHONHASHSEED`). Measured on
Af293 chromosome 6: the lists of 5 of the 9 BGCs came out in another order in the second run; every other value, and the
TSV, GFF3 and GenBank exports, were identical. No reader depends on the order (BGC Annotate's `context_ingest` only counts
them), but the project asks for byte-reproducible outputs.

## Task

1. Write both lists sorted (or in the order of the BGC's genes), keeping their content.
2. A test that runs the integration twice under two hash seeds (`subprocess` with `PYTHONHASHSEED=1` / `2`, or by giving the
   function a set built in two orders) and compares the JSON bytes.

Files: `src/funsuite_bgc_np/consolidation/etl.py`, `tests/test_consolidation.py`.

Verify: `python -m pytest -m "not integration" -q && ruff check src workflow tests`.

Commit: `fix(consolidation): write CoreFinder's gene lists in a stable order`
