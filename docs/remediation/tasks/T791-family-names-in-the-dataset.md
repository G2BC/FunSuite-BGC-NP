# T791 · BGC Annotate: the names of the families a summary cites, and the CAZy family of a glycosyltransferase

**Status:** todo

**Feature:** BGC Annotate · back-end for both dashboards

Python and the data contract · effort M · depends on: nothing · spec: `docs/redesign/proposal.md` §6.15 (regulator families), §6.18 ("The new panels, and the field each one reads") and decision 14 of §10; `docs/bgc_annotate.md` §6 and §23

Part of the web redesign: the order, the lanes and the decisions are in [`web_redesign_plan_2026-11-18.md`](../web_redesign_plan_2026-11-18.md).

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, the spec sections named above and the files listed under
**Files**. The approved mock-ups are static pages: open them in a browser, and read `docs/redesign/tools/build_sections.py` where a card
names one of its functions, because that function is the worked example of the tally or the chart.

## Why this card exists

The user's rule for the dashboards (2026-11-13): a family is shown with its id and its description. The dataset holds the ids only:

- a regulator's family (`GeneAnnotation.subclass` of a transcription factor, `BgcAnnotationSummary.tf_families`): the name is in the
  `tf_dbd_family` evidence row, or in the package list `resources/tf/tf_domains.tsv`, which also says when InterPro has deleted an accession;
- a transporter's TCDB family (`subclass`, `tc_families`): the name is the qualifier `tc_family_name` of a `transporter_tc` row;
- a P450's PANTHER family (`subclass`, a family or a subfamily id): the family's name is in its `cyp_clade` row (`family`, `family_name`,
  `panther_release`);
- a peptidase's MEROPS family (`subclass`): its catalytic type and clan are qualifiers of its `peptidase_family` row;
- a glycosyltransferase has **no** family in its summary at all: its class usually comes from a Pfam identifier, so `subclass` is empty
  although dbCAN recorded a GT family for the gene (13 of 13 on the *Fusarium avenaceum* example).

The web can ask for evidence rows one cluster at a time, and gets only the rows a gene's summary cites: 81 requests for one genome
dashboard, and still no name for a family whose row is not cited. The user allowed the back-end change on 2026-11-18.

## What to do

1. After reconciliation the runner writes `metadata.reconciliation.family_names`: one entry for every family id that a gene summary or a
   BGC summary of the report names. An entry holds `id`, `kind` (`tf_family`, `tc_family`, `panther_family`, `merops_family`, `cazy_family`,
   `cazy_class`), `name`, `source` (the method of the row the name was read from, or the package list), `release`, and where the source has
   them `status` (the family list's own word, for example `deleted`), `catalytic_type` and `clan`. For a PANTHER subfamily id the entry of its
   family is written too. The six CAZy class names (GH, GT, PL, CE, AA, CBM) are one constant of the package (`bgc_annotate/cazy_families.py`)
   and are written as entries of kind `cazy_class`.
2. Where a name comes from, in this order: the evidence rows of the run (every row of the run, cited or not), then, for a regulator's family,
   the package list (`current_name`, else `name_user`). A family with no recorded name gets its entry with `name: null`. No name is made up
   and none is read from the network.
3. The class `glycosyltransferase` of `resources/annotation_class_map.yaml` records the gene's GT family as its `subclass` when dbCAN
   recorded one (a `cazy_family` row whose id starts with `GT`); a glycosyltransferase with no such row keeps an empty subclass. If the
   class map's present keys (`subclass_from`, `subclass_qualifier`, `subclass_prefer`) cannot say "the row whose id has this prefix", add
   one key for it. The class map's version moves, and with it `reconciliation_version`.
4. The block is derived on every run and never cached, like the entry-similarity rows: a kept tree gets it when BGC Annotate is run again,
   which is served from its cache.
5. The merge copies the block into the dataset beside the secretion, virulence and resistance records (`merge_step_reports`,
   `RECONCILIATION_RECORD_KEY`).
6. The contract in its three places, with `dataIngestion.test.mjs` extended, and one reader in the web, `utils/familyNames.ts`
   (`familyName(metadata, id)` gives the id, the name, the kind and the note "deleted from InterPro" where the status says so; an id with no
   entry is shown by its id alone). `frontendGuidelines.test.mjs` fails a read of the block elsewhere. No page changes in this card.
7. Docs: `docs/bgc_annotate.md`, `docs/data_dictionary.md` §8.O, one rule in `docs/features_and_rules.md` (the next free `BA-` id),
   `CLAUDE.md`.

## Files

`src/funsuite_bgc_np/bgc_annotate/runner.py`, a new pure module `bgc_annotate/family_names.py`, `bgc_annotate/cazy_families.py`,
`resources/annotation_class_map.yaml`, `bgc_annotate/reconcile.py` (only if a class-map key is added), `server/pipeline_runner.py`,
`consolidation/models.py`, `web/src/types/bgc.ts`, new `web/src/utils/familyNames.ts`, the docs above, new `tests/test_family_names.py`,
`web/src/tests/dataIngestion.test.mjs`, new `web/src/tests/familyNames.test.mjs`.

## Tests

The pure module over a handful of synthetic rows: each kind, a name from a row and from the list, a deleted accession, an id with no
name, a subfamily and its family. A reconciliation of the trimmed Af293 tree with and without the class-map change: only the `subclass` of
glycosyltransferases may differ (no role, class, level, EC, flag, conflict or product). The merge test: a report with the block and one
without.

## Done when

On the kept *Fusarium avenaceum* tree (`results/GCA_012959155.1`), after BGC Annotate is run again from its cache: all 17 regulator
families of the clusters have a name and exactly one is marked deleted (IPR007087); the 48 P450s resolve to 7 PANTHER families with names;
the 31 peptidases to 19 MEROPS families of 5 catalytic types; the 13 glycosyltransferases carry GT1 (5), GT2 (3), GT32 (2), GT8, GT21 and
GT50; every TCDB family a cluster summary lists has a name where a `transporter_tc` row of the run carries one. A read-only comparison
of the gene and BGC summaries before and after shows no other difference.

## Verify

```bash
python -m pytest -m "not integration" -q
ruff check src workflow tests
npm --prefix web test
npm --prefix web run build
python scripts/local_ci.py --ref <branch>
```
