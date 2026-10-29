# T500 · Annotation: the KOfam files are KEGG data, a default download or an opt-in (decision card)

**Status:** decided (option A, by the user on 2026-10-29, board decision 61, applied by card T523: the KOfam profiles and `ko_list` stay a default download of `funsuite setup` with the KEGG notice printed before it; `NOTICE`, `docs/third_party_licenses.md` and spec §27.6 say so; the AGPL-3.0 public-release review of decision 13 stays open; no code changed)

**Feature:** BGC Annotate (Step 2)

BGC Annotate (Step 2) · effort S · depends on: T492 (the `kofamscan` annotator, built) · helps: T493, T474 · board decisions 13, 40, 58

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md` and `docs/bgc_annotate.md` §27.6 and §9 (the KofamScan row).

## Why this card exists

The orchestrator's instruction for T492 was: read KofamScan's code licence and KEGG's terms for the KOfam files; record them for
decision 13; if KEGG's terms rule out a default download, build the tool as an opt-in installed from the user's own download
(the SignalP 6 / DeepLoc 2.1 pattern of `licensed_tools`, decision 40) and stop there. T492 read every place the files and the
code are published (2026-10-28):

| Where | What it says |
| --- | --- |
| `takaram/kofam_scan` (the tool, tag `v1.3.0`) | `LICENSE.txt`: MIT, "Copyright (c) 2019 Takuya Aramaki"; GitHub API `mit`. The `master` README adds: "KEGG Orthology (KO) definitions ("ko_list.gz") used by KofamScan are provided by KEGG and are copyrighted by Kanehisa Laboratories. These data are not covered by the MIT License. Academic and non-academic use of KEGG data is subject to the applicable KEGG licensing terms. Commercial users are required to obtain appropriate authorization from KEGG." |
| `https://www.genome.jp/ftp/db/kofam/README` (last updated 2026-10-16), the directory that publishes `profiles.tar.gz` and `ko_list.gz` | "Third-Party Data: KEGG Orthology (KO) definitions ("ko_list.gz") are provided by KEGG and are copyrighted by Kanehisa Laboratories. Academic and non-academic use of KEGG data is subject to the applicable KEGG licensing terms. Commercial users are required to obtain appropriate authorization from KEGG." The directory is public: no registration, no agreement, no checksum |
| `https://www.kegg.jp/kegg/legal.html` (updated 2024-10-01) | "KEGG is an original database product, copyright Kanehisa Laboratories." "Academic users may freely use the KEGG website ... Academic users who utilize KEGG for providing services are requested to obtain an academic service provider license, which is included in the KEGG FTP academic subscription." "Non-academic use of KEGG requires a commercial license." |

So **the terms do not forbid an academic user's download** (the files are published by GenomeNet for KofamScan's use) and
**they do require a commercial user to obtain KEGG's authorization**, which a default `funsuite setup` does not check. T492 read
"rule out a default download" as not met, because nothing forbids the use that every FunSuite user in an academic setting makes
of it, and built what the rest of the step does for databases with reservations (eggNOG 7's KEGG cross-references, TCDB's
CC BY-SA, MEROPS's LGPL, the dbCAN databases): `funsuite setup --tools kofamscan` downloads the files from GenomeNet's dated
release directory for the user's own use, **prints the commercial-use sentence before it downloads**, never redistributes them,
and `NOTICE` and `docs/third_party_licenses.md` §3.4 record them as KEGG data flagged for decision 13's review. The test fixture
holds no KEGG data (invented KO names). The user decides whether that stays.

What the annotator adds, measured by T492 on *A. fumigatus* Af293 (the 1,065 proteins of its 53 consolidated BGCs): 389 `kegg_ko`
rows on 369 genes (326 distinct KOs), 59,588 `kegg_ko_candidate` rows (the support card T493 reads), in 465 s at 4 CPUs; decision
59 makes it the only corroboration of an eggNOG KO.

## Options

- **A (implemented by T492):** keep the default download, with the notice printed before it, the files never redistributed and
  the flag for decision 13's public-release review. A commercial user who runs `funsuite setup` is told, and is responsible for
  the authorization.
- **B:** make the tool opt-in from the user's own download, as SignalP 6 and DeepLoc 2.1 (decision 40): `kofamscan` stays an
  annotator but its files are installed only from a directory the user downloaded and gives to setup
  (`--licensed-package kofamscan=<dir>` or `FUNSUITE_KOFAMSCAN_PACKAGE`), the pre-flight says "not installed (licensed,
  optional)" and the run records the tool `not_requested`, so S1 (card T493) has no KofamScan evidence unless the user opted in.
  A change to `kofamscan.py` (the bootstrap becomes `licensed_tools`' installer, the archives are the user's), `setup_tools.py`,
  the annotator (an `optional_licensed_tools` entry), the web launcher text and the docs.
- **C:** B, and `kofamscan` leaves the default list (`default: false` in `annotation_vocab.yaml`, with `cupp`'s opt-in switches).

## Task

Record the answer in a `## Decided` section here; for B or C, make the change described above (a new card for the code).

## Decided

**Option A, by the user on 2026-10-29 (board decision 61), recorded by card T523.** The KOfam profile HMMs and `ko_list` stay a **default
download** of `funsuite setup --tools kofamscan`, with the commercial-use notice printed before it (the two sentences of KEGG's terms the
table above quotes). Options B and C (an opt-in from the user's own copy, the pattern of SignalP 6 and DeepLoc 2.1, decision 40; and
`kofamscan` leaving the default annotators) are not taken, so no code changes: the annotator, the setup tool, the pre-flight and the
launcher stay as T492 built them, and `kofamscan` stays a default annotator (the KO corroboration of T493 keeps its KofamScan evidence).
A commercial user who runs `funsuite setup` is told and is responsible for KEGG's authorization; FunSuite never redistributes the files.
What stays open is decision 13's review of the licences before a public release, which still lists the KOfam files (`NOTICE`,
`docs/third_party_licenses.md` §3.4). Written into: `NOTICE`, `docs/third_party_licenses.md`, `docs/bgc_annotate.md` §9 and §27.6, `README.md`
and `CLAUDE.md`, which said "flagged for card T500".
