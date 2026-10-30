# T611 · The whole-sequence BGC takes a CoreFinder prediction and CoreFinder's class (bug)

**Status:** todo (bug reported by the user on 2026-10-30, to be solved when the next usage window starts, 03:00)

**Feature:** Step 1 · BGC Mining · consolidation · CoreFinder annotation of the consolidated BGCs · touches T589

## The bug (the user's report)

"SSB000082.1's only BGC is the whole-sequence fallback with no detector call, yet it is exported as class "Alkaloid" with one tool prediction. The docs say class Other and none."

Measured on the user's tree `results/SSB000082.1/consolidated/fungi_bgc_consolidated.json` (2026-10-30): `BGC_001_SSB000082.1` carries `whole_sequence` (`funsuite-heuristic:whole-starship-bgc`, rule version 1; `metadata.whole_starship_bgc.applied` true, `total_raw_predictions` 0), but `consensus_class` is `Alkaloid` and `tool_predictions` holds one entry: `tool_name` `CoreFinder`, `raw_class` `Alkaloid`, span 1-28,403 (the whole record), `method` `upstream:bgc-finder@873bd128...`, `metadata` `{core_genes: [], tailoring_genes: []}`; `metadata.tool_count` stays 0. The TSV, GFF3 and GenBank exports, and the steps after BGC Mining, read that class.

`docs/bgc_mining.md` §4.2.4 says the whole-sequence BGC has no tool prediction (`tool_predictions` `[]`), class `Other` and tier `Low`, and also that "CoreFinder, when asked, runs on the consolidated BGCs as always": the two statements contradict each other because of what the CoreFinder integration does.

## Cause

`ConsolidationEngine.run_and_integrate_corefinder` (`consolidation/etl.py`) runs CoreFinder on every consolidated BGC, the whole-sequence one included, then:
- appends a `CoreFinder` entry to `bgc.tool_predictions` (`etl.py` ~1790), and
- replaces a `consensus_class` of `Other` with CoreFinder's product class (`etl.py` ~1831-1839).

On a 28 kb Starship with no core and no tailoring gene CoreFinder answered `Alkaloid`, which then became the BGC's class.

## Task

1. A whole-sequence BGC (`bgc.whole_sequence` set) keeps `tool_predictions` `[]` and `consensus_class` `Other` after the CoreFinder integration, as §4.2.4 states. Recommended: CoreFinder's answer for such a BGC is kept as evidence only (its record in `metadata.corefinder` / the gene `origins` and labels BGC Annotate reads, with the BGC id), adds no tool prediction and changes no class; the alternative is not running CoreFinder on it at all, with the reason recorded. Choose the one that keeps the most truthful record and say why; ask the user only if neither fits.
2. Check the other post-merge writers of a consolidated BGC for the same leak (anything that appends to `tool_predictions` or rewrites `consensus_class` / `confidence_tier` after `whole_sequence_bgcs`), and the exports (TSV class column, GFF3, GenBank), Chemical Structure's routing and Chemical Classification's rule-based class, which read the class.
3. A unit test on a whole-sequence BGC with a CoreFinder summary that names a class; fix the §4.2.4 sentence on CoreFinder; card Outcome. Re-consolidating `results/SSB000082.1` (a copy, never the user's tree) must give class `Other` and no tool prediction.

Verify: `python -m pytest -m "not integration" -q`; `funsuite consolidate` on a copy of `results/SSB000082.1` with `--run-corefinder` (or whatever the user's run used: read `metadata.corefinder`).
