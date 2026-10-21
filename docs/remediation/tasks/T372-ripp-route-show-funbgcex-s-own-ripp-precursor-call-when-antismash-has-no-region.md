# T372 · RiPP route: show FunBGCeX's own RiPP precursor call when antiSMASH has no region

**Status:** todo

**Feature:** Chemical Structure / RiPP route (follow-up of T355)

Chemical Structure, consolidation and web · effort M · depends on: T355 (PR #261, part 1: the `ripp-hunter` warning; stacked on
T309, PR #256) and T327 (PR #255: FunBGCeX's per-gene core calls, `core_labels`) · spec: decisions 34 and 42 (T355, option d),
decision D11 (the RiPP route), `docs/chemical_structure.md` §4.7 and §4.8

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, `.claude/rules/backend.md`, `.claude/rules/frontend.md`,
the decisions and sections named above and the files listed under **Files**.

## Why this card exists (the user, 2026-10-21, decision 42)

The decision sheet of 2026-10-21 asked (T355, PR #261): "What the RiPP hunter reads when antiSMASH has no region. All 7
RiPP-routed BGCs (FunBGCeX RiPP PP calls) have no antiSMASH region, so the hunter never runs; #261 now says so. The cluster slice
and FunBGCeX's own cluster file give identical calls on all 7: a random smORF, never FunBGCeX's 151-269 aa precursor (above the
hunter's 140 aa ceiling)." The user chose **option d, "New card: show FunBGCeX's own RiPP PP call"** ("The protein, its repeats
and its UstYa neighbour, recorded as upstream:FunBGCeX@1.0.1."), with no note, against the recommendation (a, keep the warning
only). Options b and c (the hunter reads the consolidated cluster slice or FunBGCeX's cluster GenBank) are not taken.

What T355 measured (its Outcome, on branch `t355-ripp-hunter-says-why-it-did-not-run`):

| Sample | BGC | FunBGCeX's precursor (`RiPP PP`): protein, length, repeat x count |
| --- | --- | --- |
| NC_007199.1 | BGC_002 | AFUA_6G00690, 213 aa, `DEEPSPTTTCTETETPTPANYGDYGDYGNYGQYGDYGHYKR` x3 |
| GCF_000219625.1 | BGC_009 | MYCGRDRAFT_107758, 269 aa, `SISPSVESYDGASVEEKR` x10 |
| GCF_000219625.1 | BGC_024 | MYCGRDRAFT_93741, 159 aa, `DPEAQRGGIMDYIKR` x6 |
| GCF_000219625.1 | BGC_026 | MYCGRDRAFT_94065, 213 aa, `DAVAKDEAADYINYGEKR` x9 |
| GCF_000219625.1 | BGC_029 | MYCGRDRAFT_94526, 174 aa, `YEGDVEWKDKTKR` x9 |
| GCF_000219625.1 | BGC_048 | MYCGRDRAFT_91704, 151 aa, `GEWDYEPTPHYYPPAADSANIPVEKR` x4 |
| *Rickiella edulis* | BGC_035 | RICKED_004198, 265 aa, `SVVDADSVWDHGKR` x4 |

FunBGCeX 1.0.1's own cluster GenBank (`all_clusters/<genome>_BGCs/BGC<n>_<scaffold>_<first>_<last>.gbk`, cut by its
`BGfinder.py`) carries FunBGCeX's own qualifiers on its CDSs: `/core` (the core class from `hmmscan` against its `core.hmm`;
`RiPP PP` from its signal-peptide model and repeat search, `BGfinder.RiPPppFinder`), `/repeated_seq` (the repeat its RiPP
precursor finder found, with the count), `/Pfam` (`hmmscan` against its `fungalSM.hmm`) and `/homologue` (DIAMOND against
FunBGCs), **beside every qualifier of the input GenBank** (FunSuite stages the input unchanged: `/db_xref` in all 7, `/note` in
3). In all 7 a neighbour carries FunBGCeX's `/Pfam` `UstYa` (DUF3328) and a `/homologue` "DUF3328 protein" of FunBGCs, the
dikaritin hallmark. T327 records FunBGCeX's per-protein classes from its `<genome>_analysis.csv` (`core` column) as the
`core_labels` of its evidence; that file's named columns (T327's trimmed fixture) are `locus_tag`, `scaffold`, `start`, `end`, `length`, `BP`, `core`,
`domain_organization` and `Pfam`, so the repeat is only in the cluster GenBank (whether the `Pfam` column names `UstYa` for the neighbour is to be checked).

## Task card

Files: `src/funsuite_bgc_np/consolidation/parsers/funbgcex.py` (reads FunBGCeX's call, after T327),
`src/funsuite_bgc_np/chemical_structure.py` (`_partial_record`, where T355 writes the `ripp-hunter` warning for a RiPP-routed BGC
without an antiSMASH region), `src/funsuite_bgc_np/consolidation/models.py` → `web/src/types/bgc.ts` → `docs/data_dictionary.md`
→ `web/src/tests/dataIngestion.test.mjs` (the new field, together), `web/src/components/structure/RippPrecursorViewer.tsx` (the
RiPP card), `web/src/tests/frontendGuidelines.test.mjs`, `tests/test_consolidation.py`, `tests/test_ripp.py`,
`docs/chemical_structure.md` §4.7 and §4.8, `docs/bgc_mining.md` (FunBGCeX's outputs).

Do:
1. Read FunBGCeX's own call for the BGC: the `RiPP PP` protein (locus tag, length), its repeat unit and count as FunBGCeX wrote
   them (`/repeated_seq`), and the neighbour(s) FunBGCeX annotates with `/Pfam` `UstYa` (DUF3328) (locus tag, the Pfam name, its
   `/homologue`), from FunBGCeX's own files and its own qualifiers only (decision 34: never the input's `/note`, `/product` or
   `/db_xref`, which the same file carries). First read the exact qualifier formats in the installed FunBGCeX 1.0.1
   (`funsuite-funbgcex` env, `BGfinder.py`) and cite them; do not guess a format.
2. Record it with `method: upstream:FunBGCeX@1.0.1`. FunSuite computes nothing for it (no core peptide, no family, no cleavage
   site), the hunter is not run on it (T355: the 151-269 aa precursors are above its 140 aa ceiling, and its smORF calls on these
   BGCs are noise), and a value FunBGCeX did not write is `null`.
3. The Chemical Structure record of a RiPP-routed BGC with no antiSMASH region carries it, with T355's `ripp-hunter` warning
   kept; the web's RiPP card shows it in the record's words (T125's rule): the protein, the repeat and its count, the UstYa
   neighbour and the method, and no family or core peptide. Every AGENTS.md rule holds (dual theme, contrast, the 12.33 px floor,
   long sequences broken as T205 breaks them, 390 / 320 px with no sideways scroll), with `frontendGuidelines.test.mjs` extended.
4. Measure on the 7 BGCs above (T355's scratch trees or fresh ones), base against branch: each record gains the call and nothing
   else changes; render BGC_002 of `NC_007199.1` and BGC_035 of *Rickiella edulis* at 1280 / 390 / 320 px, light and dark.

Verify:

```bash
python -m pytest tests/test_consolidation.py tests/test_ripp.py -q
python -m pytest -m "not integration" -q && ruff check src workflow tests
npm --prefix web ci && npm --prefix web test && npm --prefix web run build
```

Commit: `feat(chemical-structure): show FunBGCeX's own RiPP precursor call when antiSMASH has no region`

## Outcome

(empty until the card is run)
