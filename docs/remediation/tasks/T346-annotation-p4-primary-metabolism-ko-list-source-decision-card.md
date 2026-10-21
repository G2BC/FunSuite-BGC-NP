# T346 · Annotation: where P4's primary-metabolism KEGG ortholog list comes from (decision card)

**Status:** done (t346-commit-the-primary-metabolism-ko-list, this commit; decision 42's option A applied: `primary_metabolism_kos.yaml` holds the 2,900 KEGG orthologs of 49 named KEGG maps, KEGG Release 120.0, written once by `resources/build_primary_metabolism_kos.py` (5 recorded queries, `--check` reproduces the file from its cache); verified by the unit tier and a cached NC_007199.1 A/B, base `origin/main` 9815f9a6 against the branch: 15 genes flagged, 9 `housekeeping_likely`, every evidence table byte-identical, a re-run byte-identical; not verified: the web view of the new roles (no web code changed), any other genome; likely false positives left to card T392)

**Feature:** BGC Annotate (Step 2)

BGC Annotate (Step 2) · effort S (M for option B) · depends on: T279 (stacked below) · helps: T282

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md` and `docs/bgc_annotate.md` §6.2 (P4) and §23.

## Decided (the user, 2026-10-21, decision 42)

- Option A (the sheet's B, "Commit a list drawn from named KEGG maps now"; the card recommended D then A). Build the list once
  with a maintainer script beside it (like `build_housekeeping.py`) from named KEGG "Metabolism" maps (central carbon,
  amino-acid, nucleotide, lipid, cofactor and energy metabolism; 01110 and the 009xx secondary-metabolite maps left out),
  recording the maps, their KEGG release and every query; accept the terms' silence and flag the file for decision 13's review,
  as T278's six KEGG ids are. The Task (A) applies: `primary_metabolism_kos.yaml` filled and its `version` raised, spec §6.2 P4
  and §23, `NOTICE`, `docs/third_party_licenses.md`, and the test that pins the empty list (`tests/test_annotation_reconcile.py`);
  the reconciliation version changes with the file, and P4 then flags genes.
- The script queries KEGG's REST API ("made available only for academic use by academic users") once, run by the maintainer;
  nothing queries KEGG at setup or at run time.

## Why this card exists

Spec P4 (the primary-metabolism filter) flags a gene whose eggNOG KEGG ortholog (`kegg_ko` rows, T271) is in
`src/funsuite_bgc_np/resources/primary_metabolism_kos.yaml` and that no miner calls a core gene (`housekeeping_candidate`),
and makes it `housekeeping_likely` at a BGC edge. The spec asked T279 to build the list "from named KEGG primary-metabolism
maps, recorded with their release" and to check whether KEGG's terms allow committing it.

T279 read KEGG's terms on 2026-10-21:

- https://www.kegg.jp/kegg/legal.html: "KEGG is an original database product, copyright Kanehisa Laboratories."
  "Academic users may freely use the KEGG website"; "Non-academic use of KEGG requires a commercial license." The page says
  nothing about copying, committing or redistributing KEGG data or identifiers.
- https://www.kegg.jp/kegg/rest/: "KEGG API at rest.kegg.jp is made available only for academic use by academic users."

So committing a KO list into an AGPL-3.0 package anyone may redistribute is not clearly allowed, and building it at setup
through KEGG's API would make every user call an API that is for academic users only. T279 left the file empty
(`status: empty_pending_decision`): P4 runs and flags no gene, and every report says so (`metadata.reconciliation.p4`,
the CLI's reconciliation line, the web job's card). T278 already committed six KEGG ortholog ids with their definitions
(`resources/p450/housekeeping.yaml`), flagged in `NOTICE` for decision 13's review: the same question.

## Options

- **A. Commit the list.** Build it once (a maintainer script beside it, like `build_housekeeping.py`) from named KEGG
  maps (the "Metabolism" maps of central carbon, amino-acid, nucleotide, lipid, cofactor and energy metabolism, leaving
  out 01110 / 009xx secondary-metabolite maps), recording the maps, their KEGG release and every query; accept the terms'
  silence and flag the file for decision 13's review, as T278's six ids are.
- **B. Build it at setup.** A `funsuite setup` step queries KEGG's REST API for the named maps and writes the list into
  the asset root (`FUNSUITE_<TOOL>_DIR`), pinned by sha256; nothing is committed. Only academic users may run that step
  (KEGG's API terms), so the default pipeline would depend on an academic-only download.
- **C. Change P4's source** to a source whose terms allow it: NCBI's COG functional categories (public domain), which
  eggNOG-mapper already writes as `cog_category` rows (T271), e.g. C, E, F, G, H, I, P as primary metabolism. A spec
  change (P4 names KEGG orthologs): coarser, and many secondary-metabolism enzymes fall in those categories (on
  NC_007199.1 GliN and GliT are COG category H), so it would flag more genes.
- **D. Keep P4 inactive** until the maintainer asks Kanehisa Laboratories (Pathway Solutions) whether a list of KO ids
  may be redistributed with an AGPL package (the decision 24 route), then A.

Recommendation: **D then A**: nothing changes until KEGG answers; the answer is a written permission the repository can
cite. Until then the reports say plainly that P4 flags nothing.

## Task

Record the answer in a `## Decided` section here. For A or B, fill `primary_metabolism_kos.yaml` (or its setup-built
counterpart) with the maps, their release and the KOs, raise its `version`, update spec §6.2 P4 and §23, `NOTICE`,
`docs/third_party_licenses.md` and the test that pins the empty list (`tests/test_annotation_reconcile.py`); the
reconciliation version changes with the file. For C, change P4's policy data (`annotation_policies.yaml`) and the spec.

## Outcome

Done on branch `t346-commit-the-primary-metabolism-ko-list` (off `origin/main` `9815f9a6`), 2026-10-21.

- **The list.** `src/funsuite_bgc_np/resources/build_primary_metabolism_kos.py` (a maintainer script like
  `build_housekeeping.py`; nothing imports it, `funsuite` never queries KEGG) wrote
  `resources/primary_metabolism_kos.yaml` (`version` 1, `status: listed`): 2,900 KEGG orthologs, the union of 49 maps,
  each map with its id, title, category, one-line reason and orthologs; the 26 maps of the named categories left out,
  each with its reason; the six other Metabolism categories left out whole with their maps; the release (KEGG Release
  120.0, October 1, 2026, from the release notes page, since `/info/kegg` states no release number; `/info/kegg`'s
  `pathway` 587 entries 2026/10/21, `brite` 205 entries 2026/10/19, `ko` 28,545 entries 2026/10/21) and the five
  queries with the sha256 of each answer: `/info/kegg`, `https://www.kegg.jp/kegg/docs/relnote.html`, `get/br:br08901`,
  `list/pathway/afm`, `link/ko/pathway`. The script ran once against KEGG on 2026-10-21 (18:45 GMT, no identifier of the
  user, a User-Agent naming the project); before it, exploring the data, the session sent `info/kegg`, `info/pathway`,
  `info/ko`, `list/pathway`, `get/br:br08901`, `link/ko/pathway` and `list/pathway/afm` once each (and UniProt and
  PubMed lookups for the reasons' citations). The header quotes KEGG's legal page and API terms and flags the file for
  decision 13's review.
- **The selection.** The categories decision 42 names, read in KEGG's br08901: Carbohydrate (central carbon only:
  00010, 00020, 00030, 00620, 00630), Energy, Lipid, Nucleotide, Amino acid, Metabolism of other amino acids,
  Metabolism of cofactors and vitamins. Left out: the other carbohydrate maps (not central carbon); every map KEGG draws
  no *A. fumigatus* Af293 pathway for (10, checked against `list/pathway/afm`); the Calvin cycle; and the maps that hold
  a secondary-metabolite step fungal BGCs make with their own enzymes: 00061 (the sterigmatocystin cluster's own fatty
  acid synthase, PMID 8962148), 00100 (BGC self-resistance CYP51 copies, `resources/p450/housekeeping.yaml`), 00130
  (UbiA prenyltransferase and 4-coumarate-CoA ligase: pyripyropene's Pyr6, Pyr1), 00480 (gliotoxin's GST GliG and
  gamma-glutamyl cyclotransferase GliK), 00440 (shared with the antibiotic map 00998) and 00460 (plant cyanogenic
  glycosides; glycoside hydrolases KEGG also draws in 00946, 00999). The script stops when KEGG places a map the
  curation does not (it did once: br08901 now has a "Chemical structure transformation maps" category, added to the
  left-out categories), when a reason that KEGG draws no Af293 pathway is untrue, or when a cited ortholog is no longer
  in its map. Cost: of the KEGG orthologs of T264's eight negative controls only IMP dehydrogenase's (K00088) is listed (the
  fatty acid synthase subunits', CYP51's, CYP61's and HMG-CoA reductase's are in left-out maps).
- **Code.** `reconcile.py`: its docstring, and `metadata.reconciliation.p4` gains `maps` and `kegg_release` (the note
  names both; an empty list still says "P4 flags no gene"); P4's rule is unchanged.
- **Measured** (spec §23 item 10, *T346's KO list*): NC_007199.1, T342's cached tree, `origin/main` `9815f9a6` against the
  branch, every annotator but `p450` from its cache, about 7 s and 0.39 GB a side; `$SCRATCH/T346/live.sh` and
  `T346/scripts/compare.py`. 15 genes flagged `housekeeping_candidate` (0 before), 9 of them `housekeeping_likely`; roles
  `tailoring` 33 to 31, `other_enzymatic` 19 to 18, `te_derived` 1 to 0, `unknown_conserved` 81 to 76; P13's
  `membership_support_weak` 71 to 75; no level, class, integrity or conflict changes; no core, scaffold or characterized
  cluster gene flagged. Likely false positives (card T392, a decision for the user): AFUA_6G00510 (a zinc medium-chain
  dehydrogenase, `tailoring` to `housekeeping_likely` on an aldo-keto reductase's K00002), AFUA_6G09470 (`te_derived` to
  `housekeeping_likely` on K01593) and AFUA_6G09590's flag (K01113 on a zinc alcohol dehydrogenase); AFUA_6G08440, a
  protoporphyrinogen oxidase the class map calls tailoring, is probably a correct call. A mutant list with the six
  left-out maps added back flags four more genes (BGC_003's GST, two beta-glucosidases, pyripyropene's Pyr1). Every
  evidence table is byte-identical; `bgc_annotate.json` and the exports change; a re-run is byte-identical.
- **Docs.** Spec §6.2 P4, §18 item 8, §23 (intro, item 8, item 10), `docs/data_dictionary.md` (`p4`),
  `docs/third_party_licenses.md` (a row of its own, flagged), `NOTICE` (KEGG paragraph), `README.md`, `CLAUDE.md`.
- **Tests.** `tests/test_annotation_reconcile.py`: the empty-list pin replaced by the list's provenance and selection, the
  left-out orthologs, the file being what its script renders, and P4 on the package list; synthetic KO files for the
  P4 rule tests and the version test. `tests/test_annotation_runner.py`: `p4.status` `listed`.

