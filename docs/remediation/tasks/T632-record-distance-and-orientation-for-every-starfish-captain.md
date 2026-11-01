# T632 · The report records the distance, side and orientation to the BGC for every starfish captain on its contig, not for the nearest one only

**Status:** todo

**Feature:** BGC Mining (`consolidation/`, `models.py` → `web/src/types/bgc.ts` → `docs/data_dictionary.md` §1) · web Starship Machinery tab (`utils/starshipMachinery.ts`) · found by T629

T629 (board decision 73) gave the BGC page a Starship Machinery tab that lists every candidate captain on the cluster's contig, as the user decided ("every starfish captain (family, bit score, E-value, profile coverage, state, span, distance and orientation to this BGC)"). The dataset records the distance, side and orientation (T77, T192, T193) only for the NEAREST captain within `captain_max_distance_bp` (`ConsolidatedBGC.mobilome.nearest_captain`, `CaptainProximity`: a filter, so a BGC with no captain within the threshold has `null`, while every captain stays in `starfish_captains`). So the tab shows those three values on one row at most (on the Starship sequence SSB000756.1 the two captains lie 16,811 bp and 14,603 bp from the 982 bp BGC, both beyond the 1,000 bp default, so `nearest_captain` is `null` and neither row has them; on NC_007199.1 BGC_007 only AFUA_6G09300, 92,071 bp away, is the recorded nearest). The browser must not compute them (decision 38 and T193's rule: the producer's record is what is worded), so the other rows have an empty cell.

## Decided (the user, 2026-11-01; board decision 74)

- **Every captain** on the BGC's contig keeps its distance, side and orientation in the record; the threshold (`captain_max_distance_bp`) only decides which one is `nearest_captain`. The record is one list per BGC (`mobilome.captains[]`, each a `CaptainProximity` with its captain's `gene_id`), in coordinate order (the orchestrator's choice of shape: one list beside `nearest_captain`, which stays as it is).

## Task

1. The consolidation (`consolidator.nearest_captain` and its caller, the single place that reads the BGC's first gene, T192) writes, for each BGC, a `CaptainProximity` for every starfish captain on its contig (distance in bp, side, `strand_relation` against the BGC's first gene, `captain_strand`, `first_gene_id`), in coordinate order; `nearest_captain` stays as it is (the filter, the nearest within the threshold) and a report written before the card loads unchanged (the new list absent: "not recorded", never inferred).
2. `models.py` → `bgc.ts` → `docs/data_dictionary.md` §1 and `web/src/tests/dataIngestion.test.mjs` change together; the exports (TSV columns of the nearest captain) keep their meaning.
3. `utils/starshipMachinery.ts` reads the list (the one reader of the tab; `utils/captainOrientation.ts` words each record) and the Starship Machinery tab's "To this BGC" column then has a value on every captain row of a report that records them.
4. Tests on tiny synthetic records and the real SSB000756.1 / NC_007199.1 cut-downs of `web/src/tests/starshipMachinery.records.json` and `miningStates.scenarios.json`.

## Acceptance

On a copy of `results/SSB000756.1` re-consolidated by the card's code, the Starship Machinery tab shows the distance, side and orientation on both captains' rows; a report written before the card renders as before, with the nearest captain's row only.

Verify: `python -m pytest -m "not integration" -q`; `ruff check src workflow tests`; `npm --prefix web test`; `npm --prefix web run build`.
