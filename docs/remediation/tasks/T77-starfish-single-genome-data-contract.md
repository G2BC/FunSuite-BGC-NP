# T77 · Data contract + consolidation for single-genome starfish records

Phase 3 · effort M · depends on: T01,T31 · spec: C1.1, amended 2026-09-24 (single-genome scope, board decision 7)

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, and the files listed under **Files**. Do not read the audit report or other task files.

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, and the files the card lists. Do **not** read the audit report, its journals, or other task files. If the card says "spec: C1.3", the task file already embeds that paragraph.
2. Budget: one task = one branch = one commit. A card lists at most ~10 files; if the work grows beyond that, stop, split the remainder into a new card in `docs/remediation/tasks/`, and commit what is done and green.
3. Rules that apply to every card: never reimplement a wrapped tool's algorithm; a missing binary/package/weight is a loud preflight failure; any value not produced by upstream carries `method: funsuite-heuristic:<name>` (T01) or is `null`; anything marked *unverified* in the card is verified against the named upstream source (fetch it) before it is coded, never guessed; a wrapper that cannot run on this host is marked unverified in its docstring and README.
4. Every task ends with: its `Verify` commands run and their output reported honestly; docs touched in the card updated; the Conventional-Commits message printed (commit only when asked); the task's checkbox ticked in `docs/remediation/README.md`.
5. Statuses in `docs/remediation/README.md`: `todo` / `in-progress (branch)` / `done (commit)` / `blocked (why)`.

## Standing rules

never reimplement a wrapped tool's core algorithm; a missing binary/package/weight is a loud preflight failure, never a silent fallback; any value not produced by the upstream tool says so in its `method`/provenance field; a wrapper that cannot be exercised on this host is marked **unverified pending an environment where the real tool is present**. Efforts: S < 1 day, M 1–3 days, L 3–7 days, XL > 1 week.

## Scope: one genome (board decision 7, 2026-09-24)

FunSuite runs starfish on one genome, with no comparison genomes (T30). The upstream data available per sample is therefore:

- **candidate captains**: YR genes confirmed by the starfish YR HMMs, with their `sketch` neighbourhood;
- **captain family**: the best `YRsuperfams.p1-512.hmm` profile hit, or `null`.

There are **no Starship elements**. starfish delimits elements by aligning flanks against the same site left empty in another genome, and `insert` skips the captain's own genome (`main/insert:1455-1458`). So a single-genome run has no boundaries, no DRs or TIRs, no cargo lists, and no naves or haplotypes. This card must not let the schema, the consolidator or the exports imply otherwise.

## Why this card exists

The current contract is element-shaped:

- `RawStarship` requires `start`/`end` of an element.
- `ConsolidatedSampleReport.mobilome_elements` lists elements.
- `MobilomeContext` has `is_starship_linked`, `element_id` and `tir_boundaries`, filled by `link_starship_elements` with a 50 kb cutoff (`consolidation.starship_cutoff`).

Under the single-genome scope none of that can ever be filled honestly. Using a neighbourhood or a distance window as an "element" would be exactly the fabrication the audit removed. T31 produces `RawStarfishCaptain` records, and this card carries them into the report and gives BGCs an honestly labelled proximity field.

## Task card

**T77 · Data contract + consolidation for single-genome starfish records**: M · spec C1.1 (amended) · depends T01,T31

Files: `src/funsuite_bgc_np/consolidation/models.py`, `src/funsuite_bgc_np/consolidation/consolidator.py`, `src/funsuite_bgc_np/consolidation/merger.py`, `src/funsuite_bgc_np/consolidation/etl.py`, `web/src/types/bgc.ts`, `docs/data_dictionary.md`, `docs/step_01_bgc_mining.md`, `web/src/tests/dataIngestion.test.mjs`, `tests/test_consolidator.py`, `tests/test_consolidation.py`.

Do:

1. **Report.** Add `ConsolidatedSampleReport.starfish_captains: list[StarfishCaptain]`. The fields are T31's `RawStarfishCaptain`, so upstream values keep `method: "upstream:starfish@<version>"`, and every record keeps `boundaries: null`, `boundary_method: "not_computed"` and `scope: "single-genome"`. The ETL fills the field from `StarfishParser.parse_candidate_captains()`.
2. **BGC proximity.** Add `MobilomeContext.nearest_captain: CaptainProximity | null`, with `gene_id`, `captain_family`, `contig`, `distance_bp` and `bgc_side`, and `method: "funsuite-heuristic:captain-proximity"`.
   - Only captains on the BGC's own contig count, and there is no distance cutoff.
   - `distance_bp` is `0` on overlap, and otherwise the gap between 1-based inclusive intervals (`max(starts) - min(ends) - 1`).
   - `bgc_side` is `"overlaps"`, `"3prime"` or `"5prime"`, relative to the captain's strand. The Manual defines a Starship as a captain "at the 5' end and some length of cargo sequence downstream", so `"3prime"` is where cargo would lie *if* an element existed.
   - It is a distance and nothing more. There is no "linked" verdict, because the element's extent is unknown (`starfish insert` accepts elements from 15 kb to 800 kb by default, `--length 15000-800000`).
3. **Element-shaped fields stay and are always empty.** `is_starship_linked` is always `false`, `element_id` and `tir_boundaries` are always `null`, and `mobilome_elements` is always `[]`. They describe element calls, which need at least 2 genomes. Document that in the data dictionary. Do not remove them here, because the web still reads them until T78.
   - `RawStarship`, `link_starship_elements` and `starship_cutoff` stay inert, since they only ever receive an empty list.
   - Name their deletion in the report as a cleanup for T63. Do not grow this card.
4. **Sync the three schema places** (CLAUDE.md): `models.py` → `web/src/types/bgc.ts` → `docs/data_dictionary.md`, and update `dataIngestion.test.mjs`.
   - In `bgc.ts`, add `starfish_captains` and `nearest_captain`.
   - List the TypeScript-only `MobilomeContext` fields that no producer emits (`captain_family`, `tsd_sequence`, `hgt_confidence`, `cargo_genes`) in the dictionary as "not produced". T78 removes their consumers.
5. **Docs.** Rewrite `docs/step_01_bgc_mining.md` §4.3 to the implemented behaviour. It currently says a cluster is linked "within 10 kb of a tyrosine recombinase", while the code uses 50 kb against element records that never exist.

Tests:

- `tests/test_consolidator.py`: proximity on a `+` and a `-` strand captain (the side flips), overlap gives `0`/`"overlaps"`, adjacent intervals give `0` gap on the 1-based inclusive convention, a captain on another contig gives `null`, and no captains gives `null`. Also check the `method` label, and that `is_starship_linked` stays `false` even when a captain overlaps the BGC.
- `tests/test_consolidation.py`: the report JSON round-trips with `starfish_captains` read from the T31 fixture. `mobilome_elements == []`.
- `dataIngestion.test.mjs`: the new fields are typed and read.

Verify:

```bash
python -m pytest tests/test_consolidator.py tests/test_consolidation.py -q
python -m pytest -m "not integration" -q
npm --prefix web test
npm --prefix web run build
```

Done when: a consolidated report carries every candidate captain with its upstream provenance, every BGC's captain proximity is labelled `funsuite-heuristic:captain-proximity`, and no field claims an element, a boundary or a Starship link.

Commit: `feat(consolidation): carry starfish candidate captains and captain proximity (single-genome)`

## Reporting

End with: the `Verify` output (honest, including failures), the docs you updated, the Conventional Commits message, and the status update in `docs/remediation/README.md`.
