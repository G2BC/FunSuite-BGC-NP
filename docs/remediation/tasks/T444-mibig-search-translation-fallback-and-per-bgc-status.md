# T444 · The MIBiG search: its translation fallback honours `/codon_start` and `/transl_table`, and each BGC's search status is in the report

**Status:** done (branch t444-mibig-search-translation-and-status, this commit; verified: the translation fallback and the per-BGC status by unit tests on tiny synthetic records (new tests fail on the old translator), the real DIAMOND on a two-protein reference database, the real consolidation into a scratch tree served by the real `funsuite view` and rendered in headless Chrome (Dashboard and Explorer, light and dark, 1280 and 390 px), `python -m pytest -m "not integration"` (12,459 passed), `npm --prefix web test` (2,893 tests, 0 failed, 18 skipped as before) and `run build`; unverified: a whole-genome KnownClusterBlast run, and the Explorer's own cell is checked through the same component only (its column lies right of the first screen))

**Feature:** BGC Mining (the MIBiG search)

Python · effort S · depends on: none · spec: `docs/bgc_mining.md` (the MIBiG search), `docs/data_dictionary.md` (the MIBiG search's per-BGC status)

## Why

The audit's T444 (decision 56, Q4) was never imported as a card; T479 took its KnownClusterBlast metrics and eligibility, T437 the taxon relation and
T535 `self_match` / `conspecific_match`. T479's card says T444 keeps two more items, still open on `main` (b2695045):

1. **Translation fallback.** `mibig_blast._feature_translation` translates a CDS that has no `/translation` with
   `feat.extract(sequence).translate(to_stop=True)`: the standard table from the first base, whatever the CDS's `/codon_start` and `/transl_table`
   say. The consolidation already has the right rule, `consolidation/genome_io.derive_cds_translation` (transcript order, `/codon_start`,
   `/transl_table`, nothing invented). A CDS with `codon_start` 2 or 3 sends DIAMOND a wrong protein today.
2. **Per-BGC status.** The search's per-BGC status (`searched`, `no_query_proteins`, `skipped_parser_hit`) stays in
   `consolidated/<sample>_mibig_blast.json` (`search.diagnostics.per_bgc`); the report holds only counts. So the web cannot tell "no hit" from "not
   searched" for one BGC (T431's gap, written in `CLAUDE.md` as "Not done").

## Task

1. Make `_feature_translation` call `genome_io.derive_cds_translation` (keep its recorded reasons for a CDS left out); test with a synthetic CDS of
   `codon_start` 2 and one of `transl_table` 4.
2. Write each BGC's status into the consolidated report (an optional field: `None` in a report written before, "not recorded"), wired
   `models.py` -> `web/src/types/bgc.ts` -> `docs/data_dictionary.md` -> `dataIngestion.test.mjs`; read it in the web through
   `utils/toolStates.ts` (`noMibigHitWords`), never in a view.

## Verify

`python -m pytest tests/test_mibig_blast.py -q` · `ruff check src tests` · `npm --prefix web test`

## Outcome

### What was verified first
T479 and T535 had not touched either item on `main` (6ab59956): `mibig_blast._feature_translation` still read `feat.extract(sequence).translate(to_stop=True)` and the per-BGC rows (`search.diagnostics.per_bgc`) stayed in `consolidated/<sample>_mibig_blast.json`. The card's `noMibigHitWords` no longer exists (T503 removed it; `frontendGuidelines.test.mjs` bans the name): the MIBiG state of a BGC is worded in `utils/knownCluster.ts` from `utils/toolStates.ts`'s `mibigSearchContext`, so the per-BGC reader sits beside it (`mibigBgcSearch`).

### 1. Translation fallback
`_feature_translation` now calls the package's one translator, `consolidation.genome_io.derive_cds_translation` (Biopython's own translation in transcript order with `/codon_start` and `/transl_table`; no hand-written table), and keeps recording a reason for each CDS left out (`no /translation and none can be derived: <reason>`); a CDS flagged `/pseudo` or `/pseudogene` with no `/translation` is recorded as such (BGC Annotate's loader makes the same decision). Differences from the old fallback, all towards the package's rule: a CDS with an internal stop codon now has no protein (it was cut at the first stop), a trailing partial codon is dropped, and a protein of only `X` is refused. Tests: `/codon_start` 2 and 3 on the plus and the minus strand, `/transl_table` 4 (TGA is Trp) against the standard and table 11, invalid `/codon_start`, a location too short, an unknown table, a pseudogene, and the region GenBank path. With the old translator the same tests fail. Live: two real Af293 gliotoxin CDS stripped of `/translation` (one `/codon_start` 2 on the plus strand, one `/codon_start` 3 on the minus strand) were searched with the real DIAMOND 2.2.8 of `funsuite-mibig-blast` against a two-protein reference: the new code sent 2 proteins and ranked the reference at 100 %, the old translator sent none (both wrong-frame proteins ended under 10 residues).

### 2. Per-BGC status in the report
`RawBGC.mibig_search` (`MibigPredictionSearch`: `searched` / `no_query_proteins` with a `reason` / `skipped_parser_hit`, the counts and `untranslatable_cds` of `per_bgc`) is set on every candidate the search saw, also when its rankings are those of a reused search; `merger.rollup_mibig_search` makes `ConsolidatedBGC.mibig_search` (`MibigBgcSearch`, `funsuite-heuristic:mibig-search-status`; `null` = not recorded: an older report, a skipped search, a BGC with no tool prediction). Contract: `models.py` -> `web/src/types/bgc.ts` -> `docs/data_dictionary.md` §2.L-N -> `dataIngestion.test.mjs`. Web: `utils/toolStates.ts` `mibigBgcSearch` is the one reader; `utils/knownCluster.ts` words a BGC with no hit and `no_query_proteins` as `not_assessed` with the one line "Not searched: no protein to send" and the producer's reason as the chip's tooltip, never "No reference match" (decision 73: a searched BGC with no hit and every report that records nothing keep their words). Tests: `mibigBgcSearch.test.mjs` (records made by the real producer, 13 mutants), `mibigBgcSearchRender.test.mjs` (the real cell rendered), the T444 blocks of `dataIngestion.test.mjs` and `frontendGuidelines.test.mjs`.

### Not done, noticed
- A BGC that WAS searched but had CDS it could not translate is not marked in the web (data only: `untranslatable_cds`; decision 73 says nothing is said unless it is a failure).
- `icsbgc.py:855` and `ripp.py:250` also translate with `to_stop=True`, for ORF scans that are not the CDS fallback this card is about; left as they are.
