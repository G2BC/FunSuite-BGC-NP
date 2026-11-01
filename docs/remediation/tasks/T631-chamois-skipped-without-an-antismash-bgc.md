# T631 · CHAMOIS is skipped for a BGC antiSMASH did not predict

**Status:** todo

**Feature:** Chemical Classification (`chemical_classification.py`, `step_status.py`) · board decision 73

The user, 2026-11-01: "When no antismash BGC is predicted, CHAMOIS must be skipped." On `results/SSB000756.1` (one BGC, called by f-BGM and CoreFinder, no antiSMASH region) Chemical Classification ended **failed**: "CHAMOIS answered 0 of 1 BGC (no region GenBank file located by its coordinates: no antiSMASH region file of scaffold SSB000756.1 ... (it has no antiSMASH evidence))". CHAMOIS reads antiSMASH's region GenBank, so a BGC antiSMASH did not predict is not one CHAMOIS can read.

## Task

1. A BGC with no antiSMASH region is not eligible for CHAMOIS: it is not run for it, its record says `skipped (no antiSMASH region: antiSMASH predicted no BGC here)` (the producer's words, one constant), and it does not count as eligible, so the step is not `failed` or `degraded` for it (`step_status`: CHAMOIS `no_items` when no BGC is eligible, else counted on the eligible BGCs only).
2. When no BGC of the sample has an antiSMASH region, CHAMOIS is not started at all (no process), recorded in `metadata.chamois_skipped` / `chamois_reason`.
3. The same on every path (CLI, web job, Snakemake). An older report loads unchanged. Check BGC-MAC (opt-in, reads the same region files) and report whether it fails the same way; change it only if the rule is the same (say so).
4. Tests on tiny synthetic records; a live check that re-runs Chemical Classification on a copy of SSB000756.1 (`funsuite chemical-classification` with `--chamois`, <= 4 CPUs) and shows the step is no longer failed.

Verify: `python -m pytest -m "not integration" -q`; `ruff check src workflow tests`; `npm --prefix web test` if the web words a new state.
