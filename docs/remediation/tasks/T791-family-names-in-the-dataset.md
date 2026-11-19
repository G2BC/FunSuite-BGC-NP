# T791 · BGC Annotate: the names of the families a summary cites, and the CAZy family of a glycosyltransferase

**Status:** done (t791-family-names-in-the-dataset, the branch's last commit; unit tier about 14,440 passed in three background shards (the two Ctrl-C tests of `test_starbase_batch` fail only in a backgrounded run and pass in the foreground, 43 passed; one registry-order fault of this card, found by `test_common_smk_keeps_the_package_lists` and fixed), ruff 0 findings, `npm test` 3,683 passed 0 failed (18 skipped, none new), `npm run build`, the live check on the kept Fusarium tree below as a replay of `runner._reconcile`; not run: a real `funsuite bgc-annotate` of that tree (see Outcome) and a browser render, because no page changed)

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

## Outcome

Built on the branch `t790-gene-prediction-support-in-the-dataset` (6b91bdef), branch `t791-family-names-in-the-dataset`.

- `bgc_annotate/family_names.py` (pure) makes `metadata.reconciliation.family_names` (`FamilyNamesRecord` of `consolidation/models.py`, `funsuite-heuristic:family-names`, rule version 1, rule BA-47, data dictionary §8.P): `runner._reconcile` writes it after `reconcile()` from every row of the run, the summaries and `tf.load_tf_list()`; `merge_step_reports` copies it (`pipeline_runner.family_names_record`). The six CAZy class names are `cazy_families.CAZY_CLASS_NAMES` (cazy.org's home page, read 2026-11-18).
- The class map (1.15.0) has a new key `subclass_prefixes`; the class `glycosyltransferase` reads `cazy_family` with `[GT]`. `reconciliation_version` moved (the class map's sha256).
- The web reads the block in `utils/familyNames.ts` alone (`familyName(metadata, id, kind?)`, `hasFamilyNames`, `cazyClasses`); `frontendGuidelines.test.mjs` fails a read of `family_names` or `catalytic_type` elsewhere; `dataIngestion.test.mjs` compares the two entities across models.py, bgc.ts and the dictionary. No page changes.
- **Live check (a replay, not a re-run).** A real `funsuite bgc-annotate` of the kept *Fusarium avenaceum* tree was not made (its pre-flight needs about 25 tools and the container engine, and a cache key that missed would start a real search). Instead the package's own `runner._reconcile` was run on the kept evidence tables and tool runs of a read-only copy of the tree (318 MB: `bgc_mining.json`, `bgc_mining.gbk`, `bgc_annotate.json`, `evidence/`), which is what the runner does after the annotators, with no tool and no search (`tests/fixtures/annotation/family_names/make_family_names_fixture.py`, 30 to 40 s on one CPU). The base commit's replay reproduces all 1,685 gene summaries and 81 BGC summaries of the kept report field for field (same `reconciliation_version`); the branch's replay differs in the `subclass` and the `summary` of 13 genes, the 13 glycosyltransferases, and in no other field of any gene, and in no BGC summary: GT1 (5), GT2 (3), GT32 (2), GT8, GT21, GT50. The block has 153 entries (29 kB): 18 regulator families (the 17 of the clusters named, exactly one deleted: IPR007087), 7 PANTHER families with names for the 48 P450s (25 subfamilies, none with a name of its own), 19 MEROPS families of 5 catalytic types (13 with a name), 43 TCDB ids (all 21 families of the cluster summaries named), 35 CAZy families and the 6 classes. Names, statuses and releases equal the approved mock-up's snapshot (`families_genome_fusarium.json`: 18 regulator families, 7 PANTHER, 19 MEROPS, and the 22 of its 26 TCDB family names that a summary cites; the other four belong to rows no summary cites). The server's merge of the real tree, with the block put in a copy of its report, serves `metadata.reconciliation.family_names` equal to it (+29 kB on a 10.3 MB dataset).
- Choices the card left open: a subfamily (PANTHER, TCDB) has an entry with no name and a `parent` (TCDB names families, and InterProScan's `panther_name` equals the family's name on all 48 rows); a CAZy family has an entry with no name, source or release and a `parent` (its class); `release` of a regulator's family is the InterPro release the list was checked against whichever source named it; the entry has a `parent` field the card did not list; the CAZy consensus' GT families also give a glycosyltransferase its subclass (as they do for the other CAZy classes) where dbCAN recorded none; the summary text of a gene with a GT family quotes it (`Class: glycosyltransferase (GT2).`).
- Noticed, not changed: four genes of classes `carbohydrate_active_enzyme` (HG530_001462, HG530_003977, HG530_006912, HG530_015202) have a CBM family as their `subclass` (the longest id among their `cazy_family` rows, a pre-existing rule); a `subclass_prefixes` of `[GH, CE, PL]` and `[AA]` would give them their catalytic family. The card asks for the glycosyltransferase only.
- A fault of this card the unit tier found and the card fixed: the runner imported `tf` at the top of the module for `load_tf_list`, which registers the `transcription_factors` annotator before the others and changes the order of `ANNOTATORS` (the run's order; `test_common_smk_keeps_the_package_lists`); the import is now local to `_reconcile`, and the registry's order is the base's.
- **To give a kept tree the block**, run BGC Annotate on it again, which is served from the annotators' caches (`z_work/d_step2_bgc_annotate`; a tree whose work folder was emptied by `funsuite results clean-work` searches again): `funsuite bgc-annotate results/GCA_012959155.1`. **To see what it will write without a run** (read-only, about 40 s, 2 GB): `FUNSUITE_ENZYME_DIR=<checkout>/third_party/enzyme PYTHONPATH=src python tests/fixtures/annotation/family_names/make_family_names_fixture.py results/GCA_012959155.1 /tmp/family_names.json`.
