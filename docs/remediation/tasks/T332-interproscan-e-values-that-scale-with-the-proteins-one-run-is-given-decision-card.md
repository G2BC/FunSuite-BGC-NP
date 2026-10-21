# T332 · InterProScan: E-values that scale with the number of proteins one run is given (decision card)

**Status:** todo (decided 2026-10-21, decision 42: option A, record the search size in each PIRSF and PIRSR row)

**Feature:** BGC Annotate (Step 2)

BGC Annotate (Step 2) · effort S to M once decided · depends on: T316 (stacked below) · decisions 38, 41 · related: T268, T282

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, `docs/bgc_annotate.md` §12 (items 1, 6 and 8)
and the files listed under **Files**.

## Decided (the user, 2026-10-21, decision 42)

- Option A: the rows stay as InterProScan writes them, each row of these members carries the chunk's protein count in its
  qualifiers (`search_proteins`), and spec §12 says that PIRSF / PIRSR E-values (and CATH-Gene3D's resolution near its
  threshold) depend on the number of proteins in the chunk. The Task card applies. Options B, C and D are not taken: the card's
  recommendation also suggested D as a request to upstream, and the sheet offered D as a separate option the user did not choose.
- T333 (decided B the same day) names this card among the changes of reading; with its reading key in place first, this change
  re-reads the kept raw files instead of running InterProScan again on every tree (about 82 min on Af293 chromosome 6's 177 BGC
  proteins, T316).

## Why this card exists

Decision 41 (T316) runs InterProScan 6.0.3.0 on the proteins of the consolidated BGCs only, inside BGC Annotate, through
the runner's per-protein cache, in chunks of at most 1,000 proteins (`InterProScanIngest.chunk_size`). T316 measured the
rows against T276's, made from the genome-wide run of the same chromosome (Af293 chromosome 6, `NC_007199.1`: 1,248
proteins genome-wide, 177 BGC proteins; `docs/bgc_annotate.md` §12.8). Every row is byte-identical but those of three
members, whose upstream searches depend on how many proteins one run is given:

- **PIRSF and PIRSR.** Their E-values are 6.7 to 7.4 times smaller on all 241 shared rows, the ratio of the proteins
  searched (1,248 / 177 = 7.05): InterProScan runs these searches with the query proteins as the target database, so an
  E-value is the probability times the number of targets. The scores are unchanged. 11 PIRSR locations (E-values 0.08 to
  0.65 in the small run) are new, and 8 PIRSR rows carry the match-level `match_evalue` / `match_score` of another location
  of the same match.
- **CATH-Gene3D.** The resolved domains of 2 proteins differ (6 rows replaced by 8), which changes the InterPro entries
  named in the qualifiers of 2 `go_term` rows.

Within FunSuite this is reproducible run to run (a cached re-run writes the same bytes), but it makes these members' rows
depend on the company a protein had:

1. on a genome with more than 1,000 BGC proteins the chunks have different sizes, so two proteins of one run are scored
   against different numbers of targets;
2. a protein the cache already holds keeps the E-value of the chunk it was first run in, while a protein a later run adds
   (a re-mined genome, another tool's BGC) is scored in a chunk of the new proteins alone;
3. the E-values are not those of a genome-wide run of the same release, nor those of the EBI's precalculated matches.

No other member was affected on this chromosome (Pfam, NCBIfam, PANTHER, CDD, SMART, SUPERFAMILY, PRINTS, PROSITE, HAMAP,
SFLD, AntiFam, COILS, MobiDB-lite, CATH-FunFam and the three deep-learning members are identical), nor were the rows of
`localization` and `transcription_factors` (they read none of these members) or SMIPS's anchors.

## Options

- **A. Record it and keep the rows as InterProScan writes them.** Document that PIRSF / PIRSR E-values (and CATH-Gene3D's
  resolution near its threshold) depend on the number of proteins in the chunk, and add the chunk's protein count to each
  row's qualifiers (`search_proteins`), so a reader can rescale or discount them. No change to what runs. Rows differ
  between scopes as now.
- **B. One chunk per scope for these runs.** Raise `chunk_size` so a scope is always one run (a fungal genome has a few
  hundred to a few thousand BGC proteins); E-values then follow the scope's size, which still differs between genomes and
  between a run and a later one that adds proteins (the cache would run the new proteins alone), so B only removes point 1.
- **C. Leave PIRSF and PIRSR out of the default member set.** They inform no annotator's role today (spec §8: no rule reads
  them; PIRSR sites are kept as qualifiers), and the deep-learning members stay. Changes decision 39's "every installed
  member" for BGC Annotate's run.
- **D. Fix the target count upstream.** InterProScan 6.0.3.0 passes no `-Z` to these searches and FunSuite does not patch
  upstream: a request to upstream (an option for a fixed database size) would be the route; nothing changes until a release
  has it.

Recommendation: **A** now (it changes no row, only adds the count that explains the E-values), with **D** as a request to
upstream. E-values of these two members are not used for a level or a role, and T282 (thresholds and calibration) is where
a rule that reads them would have to account for it.

## Task card (once decided)

Files: `src/funsuite_bgc_np/bgc_annotate/interproscan_ingest.py` (`_RowMaker._domain_row`, the qualifiers; `INGEST_VERSION`
moves, so the cache runs every protein again), `docs/bgc_annotate.md` §12 (items 1 and 6), `docs/data_dictionary.md` §8,
`tests/test_annotation_interproscan.py` (a chunked run whose two chunks differ in size).

## Outcome

(empty until the card is run)
