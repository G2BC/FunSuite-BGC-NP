# T810 · BGC Annotate: a CAZyme records its catalytic family as its family, and every CAZy family it carries, CBM modules included

**Status:** done (t810-cazymes-record-catalytic-family-and-cbm-modules; class map 1.16.0 + `GeneAnnotation.cazy_families`; replay of the kept Fusarium run: only the `subclass` and `summary` of the 4 genes differ; 4,541 Python tests of the reconcile, contract, annotation, merge and final-output files, `npm test` 3,757 and the build, `local_ci.py --jobs web` passed, ruff 0; the full unit tier not run)

**Feature:** BGC Annotate · back-end for both dashboards

Python and the data contract · effort S · depends on: T791 (the family names and the class map's `subclass_prefixes`), and follows T792 in
lane P because both extend the same contract files · spec: `docs/bgc_annotate.md` §6 and §23 (P8, the CAZy consensus); rule BA-22 and
BA-47 of `docs/features_and_rules.md`

Part of the web redesign: the order, the lanes and the decisions are in [`web_redesign_plan_2026-11-18.md`](../web_redesign_plan_2026-11-18.md).

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, the spec sections named above and the files listed under
**Files**.

## Why this card exists

T791 found that a gene of class `carbohydrate_active_enzyme` takes the longest CAZy family id as its `subclass`, so a gene that dbCAN gives a
catalytic family and a carbohydrate-binding module records the module. On the *Fusarium avenaceum* example (`results/GCA_012959155.1`),
four genes record a CBM:

| Gene | Product | `subclass` today | dbCAN's families |
|---|---|---|---|
| HG530_001462 | acetylxylan esterase | CBM1 | CE1, CBM1 |
| HG530_003977 | glycoside hydrolase family 55 protein | CBM50 | GH55, CBM50 |
| HG530_006912 | glucan 1,4-alpha-glucosidase | CBM20 | (see the evidence table) |
| HG530_015202 | glycoside hydrolase family 142 protein | CBM13 | (see the evidence table) |

A gene summary holds one `subclass` and no list of CAZy families, so the module or the catalytic family is lost.

## Decided (the user, 2026-11-18)

"both catalytic family (GH, CE, PL or AA) AND CBM are important to be presented."

## What to do

1. The classes `carbohydrate_active_enzyme` and `cazy_auxiliary_activity` of `resources/annotation_class_map.yaml` take the gene's
   **catalytic** family as `subclass` (`subclass_prefixes` `[GH, CE, PL]` and `[AA]`, the key T791 added); a gene with a CBM and no catalytic
   family keeps the CBM. The class map's version moves, and with it `reconciliation_version`.
2. `GeneAnnotation` gains `cazy_families`: every CAZy family the gene carries that informs its class (dbCAN's kept `cazy_family` rows and the
   families of the CAZy consensus, P8), catalytic families first, then the CBM modules, each once, sorted within its group. `[]` for a gene
   with none; absent (`None`) in a summary written before this card, never inferred.
3. The template summary of such a gene names both: `Class: carbohydrate-active enzyme (GH55, CBM50).`
4. T791's `family_names` block already names CAZy families and classes: check that every id of `cazy_families` has an entry.
5. The contract in its three places (`consolidation/models.py` -> `web/src/types/bgc.ts` -> `docs/data_dictionary.md` §8.B), with
   `dataIngestion.test.mjs` extended; the web reader of the field is `utils/annotationRecord.ts` (one function, no page change in this card).
6. Docs: rules BA-22 and BA-47, `docs/bgc_annotate.md`, `CLAUDE.md`.

## Files

`src/funsuite_bgc_np/resources/annotation_class_map.yaml`, `bgc_annotate/reconcile.py`, `bgc_annotate/cazy_families.py`,
`consolidation/models.py`, `web/src/types/bgc.ts`, `web/src/utils/annotationRecord.ts`, `docs/data_dictionary.md`, `docs/bgc_annotate.md`,
`docs/features_and_rules.md`, `CLAUDE.md`, `tests/test_annotation_reconcile*.py` (the tests that pin a CAZyme's subclass),
`web/src/tests/dataIngestion.test.mjs`, `web/src/tests/annotationRecord.test.mjs`.

## Tests

A gene with a catalytic family and a CBM, one with a CBM only, one with an AA family, one with a consensus family that dbCAN did not keep.
A reconciliation replay of the kept *Fusarium* tree (the recipe of T791's fixture maker,
`tests/fixtures/annotation/family_names/make_family_names_fixture.py`): only the `subclass`, `cazy_families` and `summary` of CAZymes may
differ from the base.

## Done when

On the *Fusarium* tree the four genes above record their catalytic family as `subclass` and both families in `cazy_families`
(HG530_001462: CE1, CBM1; HG530_003977: GH55, CBM50); every other CAZyme lists its families; no role, class, level, EC, flag, conflict or
product changes.

## Verify

```bash
python -m pytest -m "not integration" -q
ruff check src workflow tests
npm --prefix web test
npm --prefix web run build
```

## Outcome

Built on the branch `t792-go-term-summary-and-over-representation` (c63e0542), branch `t810-cazymes-record-catalytic-family-and-cbm-modules`.

- **Class map 1.16.0 (`resources/annotation_class_map.yaml`) and `reconcile.py`.** `carbohydrate_active_enzyme` takes `subclass_prefixes: [GH, CE, PL]` and `cazy_auxiliary_activity` `[AA]` (the key T791 added), so the `subclass` is the gene's catalytic family
  (the longest id among them, then the first in order: the rule every subclass has had). The card says a gene with a CBM and no catalytic family keeps the CBM, which a strict `subclass_prefixes` cannot do, so there is a second new key,
  **`subclass_fallback_prefixes: [CBM]`** (`ProteinClass.subclass_fallback_prefixes`, refused unless the class has `subclass_prefixes`): read, with the same rules, only when no row of the gene and no family of the CAZy consensus has a prefix of
  `subclass_prefixes`. The glycosyltransferase has none (T791: a GT family or nothing). `reconciliation_version` moves with the class map's sha256.
- **`GeneAnnotation.cazy_families`** (`consolidation/models.py` -> `web/src/types/bgc.ts` -> `docs/data_dictionary.md` §8.B; `list[str] | None = None`): every CAZy family the gene carries, from dbCAN's `cazy_family` rows and the families of the CAZy consensus
  (P8), each once, the catalytic families first (`AA`, `CE`, `GH`, `GT`, `PL`: by the letters, then the number as a number) and then the `CBM` modules (`cazy_families.ordered_families`, the one order). **Two choices the card left open:** (1) the list is
  written for every gene, whatever its class (an AA family on an SM oxidoreductase or a module on a gene no class names is listed too; P8 keeps the class); (2) `[]` is "assessed, none" and `null` is "not assessed" (dbCAN did not run in the run and no
  family reached the consensus) as well as "a report written before T810": the card said `null` only for the latter, but a run without dbCAN would otherwise say "no CAZy family" for every gene (undefined is not negative, T432).
- **The summary text** of a CAZyme class names the families of its own kind and the modules, the catalytic family first: `Class: carbohydrate-active enzyme (glycoside hydrolase, carbohydrate esterase or polysaccharide lyase) (GH55, CBM50).` (the class's
  label is long and is kept; the card's example abbreviated it). A family of another kind stays out of the sentence (it is in `cazy_families` and, as a class, in "Other classes in its evidence"): T791's glycosyltransferase sentence is unchanged.
- **`family_names`** (T791) cites every id of `cazy_families`, the modules included (`family_names.build_family_names`): on the kept *Fusarium* run 153 -> 161 entries (AA1, AA3, AA7, CE1, GH15, GH55, GH76, GH142), every id of every list has an entry with its class as `parent`.
  `web/src/tests/familyNames.records.json` was made again with `make_family_names_fixture.py` (the maker now exposes `replay(tree)`, which `make_cazy_families_fixture.py` reuses) and its count pin moved 153 -> 161.
- **The web reads the list in `utils/annotationRecord.ts` alone** (`cazyFamiliesView`, `GeneSummaryView.cazyFamilies`: `state` `families` | `not_recorded`, `all`, `catalytic` and `modules` in the order the report wrote; the browser sorts nothing). No page changes.
- **Live check (a replay, not a re-run, as T791 and T792).** `runner._reconcile` on a read-only copy of the kept *Fusarium avenaceum* tree (`results/GCA_012959155.1`, 1,685 genes, 81 BGCs), base commit c63e0542 against this branch, ~25 s each on one CPU:
  **4 genes differ and only in `subclass` and `summary`**: HG530_001462 CBM1 -> CE1 (CE1, CBM1), HG530_003977 CBM50 -> GH55 (GH55, CBM50), HG530_006912 CBM20 -> GH15 (GH15, CBM20), HG530_015202 CBM13 -> GH142 (GH142, CBM13); every other field of the 1,685
  genes (role, class, level, EC, flags, conflicts, product, evidence ids) and every one of the 81 BGC summaries are identical; `summary` of the block differs in `resources` and `version` alone. 76 genes carry at least one family (52 of them CAZyme-class genes, 4 with
  a module, 24 others: AA families on oxidoreductases, a CBM alone), 1,609 have `[]`, none `null`; no CAZyme-class gene has a module as its subclass and every subclass is in its gene's list. Three kept Starships (SSB000430.1, SSB002300.1, SSB0005298.1: 248, 100 and 234
  genes): the two with a CAZyme module have one gene each that changes (CBM18 -> GH18 with GH18, CBM18; CBM35 -> GH27 with GH27, CBM35), nothing else moves.
- Tests: `tests/test_cazy_catalytic_family.py` (27: the class map, a catalytic family with a module for GH, CE, PL and AA, a module alone, a consensus family dbCAN did not keep, the sort order, `null` against `[]` against an older report, the A/B of the old and new class
  map over genes of several classes: only `subclass`, `summary` differ), `web/src/tests/cazyFamilies.test.mjs` over the real summaries of the kept run (`cazyFamilies.records.json`, `make_cazy_families_fixture.py`: the four genes are the oracle) with 10 mutants, the T810
  blocks of `dataIngestion.test.mjs` and `frontendGuidelines.test.mjs` (the one reader).
- Noticed, not changed: the exports (GFF3, GenBank, gene tables) still write `fs_subclass` only, so the module is not in them; an `fs_cazy_families` would carry the list (not in the card's files).
