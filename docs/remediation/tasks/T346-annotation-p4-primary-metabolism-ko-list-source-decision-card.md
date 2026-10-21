# T346 · Annotation: where P4's primary-metabolism KEGG ortholog list comes from (decision card)

**Status:** todo (decided 2026-10-21, decision 42: option A, commit a KO list drawn from named KEGG maps)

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
