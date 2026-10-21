# T372 · RiPP route: show FunBGCeX's own RiPP precursor call when antiSMASH has no region

**Status:** done (t372-show-funbgcex-ripp-precursor-call, this commit; the record of a RiPP-routed BGC with no antiSMASH region carries FunBGCeX 1.0.1's own call (`funbgcex_ripp_calls`, read from its `<genome>_analysis.csv`, `upstream:funbgcex@1.0.1`) and the RiPP card shows it; verified by unit tests, base-vs-branch `funsuite chemical-structure` on the 7 RiPP-routed BGCs of T355's three samples (7 of 7 gain the call matching T355's table, nothing else of the 96 records changes) and a headless-Chrome render of BGC_002 and *Rickiella* BGC_035 at 1280/390/320 px, light and dark; not verified: a web job and a Snakemake run end to end (both run the same `funsuite chemical-structure`))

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

Run on 2026-10-21, branch `t372-show-funbgcex-ripp-precursor-call` off `origin/main` `9815f9a` (T327 and T355 merged).

### What FunBGCeX writes (read in the installed `funsuite-funbgcex` env, `funbgcex` 1.0.1)

- `BGfinder.RiPPppFinder` calls a protein `RiPP PP` when `predict_signal_peptide` (its `data/signal_peptide_model.keras` on the first
  40 residues) says `Y` and `RepeatSeqFinder` splits the first 299 residues at a KexB site (`KR`, `KK`, `RK`, `RR`; FunSuite does not
  pass `--no_kexb`) into fragments of which one (>= 8 residues, >= 3 distinct) recurs >= 2 times (`difflib.SequenceMatcher` ratio
  > 0.7). It writes `repeated_sequence` = the most common similar fragment followed by the site it split at, and `repeat_count`.
- `DefineBoundary` keeps a `RiPP PP` only when a protein of the same gene run has `"UstYa" in Pfam or "PhomB" in Pfam or "VicY" in
  Pfam` (`withUstY`; `--no_usty` not passed); otherwise it sets `core` back to `none` (the repeat stays in the file). `AddPfam`
  writes `Pfam` (names of its own `fungalSM.hmm` profiles: `UstYa` = PF11807.11, `PhomB`, `VicYx`, joined with `, `) and
  `AddHomologue` the `known_homologue*` columns (DIAMOND against the FunBGCs proteins it ships).
- All of it is in `results/<genome>_results/CSVs/<genome>_analysis.csv` (`BGCeXtractor`: `df.to_csv(analysis_csv)`, every column
  of the data frame: `repeated_sequence`, `repeat_count`, `Pfam`, `known_homologue full name`, `known_homologue FBGC or FPROT ID`,
  `known_homologue_identity` included), the file T327 already reads. The cluster GenBank's `/repeated_seq` (`<repeat> (<count>
  repeats)`), `/Pfam` and `/homologue` (`<name>|<id>; <identity>%`) are formatted copies of the same columns, beside every input
  qualifier, so the analysis file is the source (decision 34). The card text's guess that the repeat is "only in the cluster
  GenBank" was from T327's trimmed fixture; the real file has it, and the `Pfam` column does name `UstYa` for the neighbour.
- Not written by FunBGCeX, so not recorded: the signal-peptide call or boundary, any core peptide, family or cleavage position.

### What changed

- `consolidation/parsers/funbgcex.py`: the one reader of the analysis file keeps the seven RiPP-call columns when present (raw,
  `None` when a column is absent; not required, so a file without them still gives T327's core calls) and the file name;
  `funbgcex_ripp_call(bgc_no, cluster_rows, method)` builds the call from the proteins of one cluster's span (`RiPP PP` rows, and
  rows passing `is_usty_homologue`, upstream's own test, constants `FUNBGCEX_RIPP_PP`, `FUNBGCEX_USTY_PFAM`), value for value; a
  value it does not hold is `None` with the reason in `not_recorded` (`<file> has no '<column>' column`, `FunBGCeX wrote 'none' in
  '<column>'`, `... not a whole number`). No regex or search over a sequence.
- `consolidation/models.py`: `FunbgcexRippCall` (`funbgcex_bgc`, `precursors`, `usty_homologues`, `not_recorded`, `source_file`,
  `method`), `FunbgcexRippPrecursor` (`locus_tag`, `length`, `repeated_sequence`, `repeat_count`, `not_recorded`),
  `FunbgcexUstyHomologue` (`locus_tag`, `funbgcex_pfam`, `homologue`, `not_recorded`), `FunbgcexHomologue` (`name`, `accession`,
  `identity`); `TierAStructurePrediction.funbgcex_ripp_calls: list[FunbgcexRippCall] | None = None`. The UstY entry's profile list
  is `funbgcex_pfam`, not `pfam`: T309's scan forbids any `pfam` field in the web (the removed input-file `GeneFeature.pfam`).
- `routing_evidence.py`: `harvest_core_evidence` builds the call of each FunBGCeX cluster of the BGC (`CoreHarvest.funbgcex_ripp_calls`);
  `chemical_structure.py`: `_Evidence.funbgcex_ripp_calls` (default `()`), and `_partial_record` puts it on the record when the route
  planned the hunter and no region GenBank was found (T355's warning kept; also under `--skip-ripp`, since the call is a Step 1 file
  read, not the hunter); `None` on every other record. The method is the FunBGCeX evidence's own label, `upstream:funbgcex@1.0.1`
  (the parser's spelling of the tool, lower case, as every FunBGCeX method label in the reports).
- Web: `web/src/types/bgc.ts` (the four interfaces, the field); `web/src/utils/funbgcexRippCall.ts`, the one reader (pure; lines of
  label and value, `Not recorded: <the record's reason>` for a null, FunBGCeX's one-decimal identity, the provenance line, fixed
  sentences); `components/structure/FunbgcexRippCallBlock.tsx` (a labelled `<section>` with an `h5`, a `<dl>` per protein, each label
  above its value, the repeat monospace and `break-all`, `[overflow-wrap:anywhere]`, dual-theme pairs) rendered by
  `RippPrecursorViewer.tsx` under the hunter's "did not run" sentence; the family pill and cleavage text stay the hunter's.
- Tests: `tests/test_consolidation.py` (`TestFunBGCeXRippPrecursorCall`, 9: the real BGC2 call, values equal to an independent CSV
  read, no other cluster has a call, a reset `RiPP PP` is no precursor, upstream's UstY test, nulls with reasons, a file without the
  columns, a protein listed twice, T327's core genes unchanged), `tests/test_ripp.py` (`TestTheRecordCarriesFunbgcexsOwnRippCall`, 8:
  carried with the warning, nothing else changes, `--skip-ripp`, a region carries none, an NRPS-like route carries none, the real
  FunBGCeX run end to end through the real harvest, another scaffold), `tests/routing_testkit.py` (`ripp_calls`);
  `web/src/tests/funbgcexRippCall.test.mjs` (battery on the real BGC_002 call and hand-written records, keys checked against
  `models.py`/`bgc.ts`/the reader, the guide quotes the sentences, 22 mutants), `dataIngestion.test.mjs` (the four entities in the
  three places, the field, the producer, one web reader), `frontendGuidelines.test.mjs` (the T231 one-reader scan now lists the
  six field names and the helper; a T372 block pins the viewer wiring, the section, no words of the component's own, the layout, the
  T205 wrap scan over the block and the dual-theme pairs, with 17 mutated sources).
- Fixture: `tests/fixtures/funbgcex/` analysis file regenerated by its trim script with the RiPP repeat and homologue columns added
  (the script with T327's columns reproduces the committed file byte for byte from card T269's tree first; the new file keeps every
  row and old value).
- Docs: `docs/chemical_structure.md` §4.7 (item 4 records the decision; new item 5: source, rule, the card's words, the measurement),
  §4.8 (the T355 row), §5.5 (`--skip-ripp`); `docs/data_dictionary.md` §7.B row and §7.X-X4; `docs/bgc_mining.md` (FunBGCeX output:
  the RiPP columns); the fixture README.

### Measured

`funsuite chemical-structure <tree> --skip-raichu --skip-bgc-map` with `origin/main` (git archive of `9815f9a`) and with this branch
(`$SCRATCH/T372/cs_run.sh`, the package path asserted) on copies of T355's three trees (`$SCRATCH/T372/trees/`), compared record by
record (`$SCRATCH/T372/scripts/compare.py`, `compare.json`):

| Sample | Records | With the call | Other differences |
| --- | --- | --- | --- |
| NC_007199.1 | 9 | 1 (BGC_002) | none; report `created_at` only |
| GCF_000219625.1 | 48 | 5 (BGC_009, 024, 026, 029, 048) | none; report `created_at` only |
| *Rickiella edulis* | 39 | 1 (BGC_035) | none; report `created_at` only |

Every other record has `funbgcex_ripp_calls: null`; `stachelhaus_nn_predictions.tsv`, `structure_routes.tsv` and the hint drawings
are byte-identical; each of the 7 keeps its T355 `ripp-hunter` warning. The 7 calls (precursor, length, repeat x count; UstY
homologues) equal T355's table: BGC_002 AFUA_6G00690 213 aa `DEEPSPTTTCTETETPTPANYGDYGDYGNYGQYGDYGHYKR` x3 (AFUA_6G00680 UstYa,
DUF3328 protein ApgYe FBGC00813 30.0 %); BGC_009 MYCGRDRAFT_107758 269 aa `SISPSVESYDGASVEEKR` x10 (MYCGRDRAFT_27270 UstYa, ApgYe
27.3 %); BGC_024 MYCGRDRAFT_93741 159 aa `DPEAQRGGIMDYIKR` x6 (three: MYCGRDRAFT_44495 PhomB VicYv1 FBGC00496 27.3 %,
MYCGRDRAFT_93740 PhomB with no FunBGCs homologue, MYCGRDRAFT_43565 UstYa PhomYd FBGC00493 32.4 %); BGC_026 MYCGRDRAFT_94065 213 aa
`DAVAKDEAADYINYGEKR` x9 (MYCGRDRAFT_94064 UstYa, no FunBGCs homologue); BGC_029 MYCGRDRAFT_94526 174 aa `YEGDVEWKDKTKR` x9
(MYCGRDRAFT_29302 UstYa VicYb FBGC00497 35.2 %); BGC_048 MYCGRDRAFT_91704 151 aa `GEWDYEPTPHYYPPAADSANIPVEKR` x4
(MYCGRDRAFT_38930 UstYa ApgYa FBGC00813 33.0 %); *Rickiella* BGC_035 RICKED_004198 265 aa `SVVDADSVWDHGKR` x4 (RICKED_004199 UstYa,
GigY FBGC00495 30.6 %). Not every neighbour is UstYa: BGC_024's FunBGCeX test passes on two `PhomB` proteins too.

**Web** (branch build, `funsuite view` on port 8573 because a parallel card's server held 8372; headless Chrome 155;
`$SCRATCH/T372/scripts/render.mjs`, `render.json`, `shots/`): the Chemical Structure tab of demo BGC_002 and *Rickiella* BGC_035,
light and dark, 1280/390/320 px, mobile emulation off and on (24 renders): the block is there in 24 of 24 under "The RiPP precursor
hunter did not run for this cluster.", named by its `h5`, every text 12.33 px or more, the lowest text contrast 7.34:1 (light) and
7.78:1 (dark) against its composited background, `scrollWidth` = `clientWidth` in all 24, no console error. The first render
found a layout bug the source scans could not see: a `sm:` two-column `<dl>` gave the label column the whole width and left each
value one character wide at 1280 px; every label now sits above its value (narrowest value box 188 px at 320 px) and the guideline
test pins it. GCF_000219625.1 BGC_024 (three UstY homologues, one with `Not recorded: FunBGCeX wrote 'none' in 'known_homologue full
name'`) was rendered at 390 px as an extra check.

### Verify

- `python -m pytest tests/test_consolidation.py tests/test_ripp.py -q -m "not integration"` (root env, `PYTHONPATH=$WT/src`): 378
  passed. Eight Python mutants of the reader and the record builder (`$SCRATCH/T372/scripts/py_mutants.py`: the call on a record
  whose hunter read a region, a repeat left behind as a precursor, the UstY test narrowed to `UstYa`, a null turned into a value, a
  number rounded, the evidence's calls dropped, another scaffold read, a locus counted twice) each fail the T372 tests.
- `python -m pytest -m "not integration" -q`: 5204 passed, 81 deselected, 654 subtests passed.
- `ruff check src workflow tests`: All checks passed.
- `npm --prefix web ci && npm --prefix web test && npm --prefix web run build`: 1121 tests, 1103 passed, 0 failed, 18 skipped (the
  skips are the suite's own; the base had 1093 tests); build passed.
- No workflow file changed (no snakefmt / Snakemake dry run needed).

Not verified: a web job and a Snakemake run end to end (both run `funsuite chemical-structure`, which was run); a FunBGCeX run made
with `--no_kexb` or `--no_usty` (FunSuite passes neither; the reader would record what such a run writes, unchanged).
