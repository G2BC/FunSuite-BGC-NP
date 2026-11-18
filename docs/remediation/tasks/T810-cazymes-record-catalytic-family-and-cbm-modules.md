# T810 · BGC Annotate: a CAZyme records its catalytic family as its family, and every CAZy family it carries, CBM modules included

**Status:** todo (decided 2026-11-18: both the catalytic family and the CBM modules are presented)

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
