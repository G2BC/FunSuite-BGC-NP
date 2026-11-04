# T444 · The MIBiG search: its translation fallback honours `/codon_start` and `/transl_table`, and each BGC's search status is in the report

**Status:** todo (written in the board review of 2026-11-04, decision 77: what T479 and T535 left of the audit's T444)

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

*Written by the session that runs this card.*
