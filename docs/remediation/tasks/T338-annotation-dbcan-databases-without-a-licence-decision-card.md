# T338 · Annotation: the dbCAN databases, which state no licence (decision card)

**Status:** done (decided 2026-10-21, decision 42: option A, keep as built; nothing to change)

**Feature:** BGC Annotate (Step 2)

BGC Annotate (Step 2) · effort S · depends on: T272 (stacked below) · helps: T279, T282

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md` and `docs/bgc_annotate.md` §9 (the run_dbcan
row) and §19 items 3 and 7.

## Decided (the user, 2026-10-21, decision 42)

- Option A: keep the dbCAN databases, downloaded at setup by upstream's own command for the user's own use, never
  redistributed, cited (dbCAN3, CAZy), and re-checked in decision 13's public-release review. No requests are drafted (B is not
  taken), and `dbcan` stays in the default list (C is not taken); `reconcile_ignored_annotators` stays `[]`.

## Why this card exists

The orchestrator's instruction for T272 was: read the terms of run_dbcan and of its databases, including CAZy's; if a
database's licence forbids the use, leave it out, record why and write a decision card. T272 read every place the
databases and CAZy are published (2026-10-21):

| Where | What it says |
| --- | --- |
| `bcb-unl/run_dbcan` (release `v5.2.9`, the tool) | `LICENSE`: GNU GPL v3; GitHub API `gpl-3.0`; `pyproject.toml` classifier GPLv3 (its Docker image's `about.license` label says MIT). The licence covers the code, not the databases |
| the S3 release `db_v5-2-9_5-5-2026` that run_dbcan 5.2.9's own `run_dbcan database --aws_s3` fetches (`CAZy.dmnd`, `dbCAN.hmm` = HMMdb V14, `dbCAN-sub.hmm`, `fam-substrate-mapping.tsv`) | no licence or terms file |
| the dbCAN site (pro.unl.edu/dbCAN2, bcb.unl.edu/dbCAN2: home, Download, About, Help, the download area's README) | no licence or terms; every page's footer: "Copyright 2012-now © YIN LAB, UNL. All rights reserved." |
| the dbCAN3 paper (Zheng et al., Nucleic Acids Res. 51:W115, 2023, PMC10320055) | data availability: "All the data are free available online at https://bcb.unl.edu/dbCAN2/"; the article itself is CC BY-NC 4.0 |
| CAZy (www.cazy.org), from which every dbCAN database is built (the HMMs model CAZy families; `CAZy.dmnd` holds the GenBank and JGI proteins CAZy classifies) | no licence or terms page; footer "© Copyright 1998-2026" AFMB, CNRS, Aix-Marseille Université, INRAE; the "Citing CAZy" page asks to cite Drula et al. 2022 (Nucleic Acids Res. 50:D571); a public "Download CAZy" file |
| sciencegateways.org's listing of CAZy | a CC BY-NC-SA 2.5 badge: the listing site's own content licence (the page names no author), not a statement of CAZy's |

So **no licence forbids the use** (nothing states any condition beyond citation), and **none grants redistribution**
("All rights reserved" on the dbCAN site). The authors publish the files for exactly this use: run_dbcan's own `database`
command downloads them so that run_dbcan can search them. T272 therefore built what is permitted and nothing more:
`funsuite setup --tools dbcan` runs upstream's own download into `third_party/dbcan` (git-ignored) for the user's own
use; nothing of the databases is committed, vendored or redistributed (the test fixture holds only run_dbcan's
per-protein output for thirteen RefSeq proteins); the databases are flagged for decision 13's AGPL-3.0 review; `NOTICE`
and `docs/third_party_licenses.md` §3.4 say so. This is the same reading the eggNOG 7 data (no licence stated) received in
T271, but "All rights reserved" is a stronger statement than silence, so the user decides.

What the annotator adds, measured by T272 on Af293 chromosome 6 (177 BGC proteins): 25 rows on 12 genes (CAZy families
two of run_dbcan's three methods name, their dbCAN-sub subfamilies and substrates), with `sm_overlap` on two SM
oxidoreductases (AA7: FmqD and a pyripyropene-cluster FAD oxidoreductase), in 35 s.

## Options

- **A (recommended, implemented by T272):** keep it: the databases are downloaded at setup by upstream's own command for
  the user's own use, never redistributed, cited (dbCAN3, CAZy), and re-checked in decision 13's public-release review.
- **B:** keep it and also ask the dbCAN and CAZy maintainers to state the terms of the databases (a request drafted in
  `docs/third_party_licenses.md` §7, as decision 24 did for unlicensed code; the maintainer sends it, a run sends
  nothing).
- **C:** take `dbcan` out of the default list (and so out of every web job) until the authors answer: `default: false` for
  `dbcan` in `annotation_vocab.yaml` (a vocabulary change, its version raised, with spec §8 and `docs/data_dictionary.md`
  §8), `dbcan` removed from `tools.bgc_annotate` of `config/config.yaml` and `.tests/integration/config/config.yaml` and
  from `common.smk`'s `BGC_ANNOTATE_DEFAULT_ANNOTATORS`, with the tests and docs that list the defaults. This amends
  decision 38's default list, which names dbCAN.

## Task

Record the answer in a `## Decided` section here; for B, draft the requests; for C, make the change above.
