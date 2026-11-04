# T496 · KEGG Orthology for the Swiss-Prot Fungi references: UniProt no longer writes it

**Status:** done (board review of 2026-11-04, decision 77: route C of decision 59 is applied by card T493; `kegg_ko` stays empty on purpose)

**Feature:** BGC Annotate · `reference_homology` (T270) · annotation pack 2026-10-28, lane EC · split off from T490

Python · effort M to L, by the route · depends on: T490 (the `kegg_ko` field exists, empty) · prerequisite of the S2 half of T493
(KO support) and of whatever T474 and T476 take from a reference's KO · spec §17, §18, §23 item 10 · comparison rows A08, A09

This file is self-contained. Board protocol as for every card: one task = one branch = one commit in its own worktree; never touch the
main checkout, `~/funsuite-demo/`, `third_party/` or port 8080; no download or configuration at run time (`funsuite setup` does all of
it); a missing binary, package, weight or database is a loud pre-flight failure, never a silent fallback; an upstream value carries
`method: upstream:<tool>@<version>`, a FunSuite rule `method: funsuite-heuristic:<name>`; set this file's `**Status:**` line.

## Why this card exists

T490 was asked to parse UniProt's `DR   KO; Kxxxxx; -.` lines into `kegg_ko`, because T493's S2 support (an eggNOG KO is supported
when a Swiss-Prot reference is linked to the same KO) needs them. The card assumed the build dropped lines that the source holds.
**It does not: the pinned source holds none.**

- 0 of the 38,451 entries of the pinned `uniprot_sprot_fungi.dat.gz` (release 2026_03, sha256 `f48c3750...`) have a `DR   KO` line.
  The cross-reference types it does carry include `KEGG` (27,505 lines on 27,117 entries) and `eggNOG`, `OrthoDB`, `HOGENOM`,
  `InParanoid`, `OMA`, `PANTHER`: no KO.
- UniProt stopped writing the KO cross-reference with release **2020_06**. Entry history of P00330 (ADH1_YEAST, UniSave): version 212,
  release 2020_05, has `DR   KO; K13953; -.`; version 213, release 2020_06, and every later one have none (checked 2026-10-28; the
  2019_05 record is the fixture `tests/fixtures/annotation/ec_evidence/P00330.release_2019_05.dat`).
- The REST service of 2026_03 rejects `xref_ko` as a return field (`Invalid fields parameter value 'xref_ko'`), and its ID-mapping
  tool offers `KEGG` but no KO.
- So T490's parser is right and finds nothing: `kegg_ko` is `[]` for every Swiss-Prot reference, and the manifest says so
  (`swissprot_fungi.ec_and_ko.entries_with_kegg_ko: 0`, with the date UniProt stopped).

What the entries do carry is `DR   KEGG; <organism>:<gene>; -.`, a KEGG **gene** (27,117 entries, 10,741 of them also with an EC in the
description). KEGG maps a gene to its KO; UniProt does not.

## Options

- **A. A maintainer script maps the KEGG genes to KOs through KEGG's REST API** (`link/ko/<organism>:<gene>`), the route
  `primary_metabolism_kos.yaml` and T493's specificity table use (decision 42: every query and its response sha256 recorded with the
  date, nothing queries KEGG at setup or run time), and commits a table `resources/refhits/swissprot_fungi_ko.tsv` (accession, KO,
  KEGG gene, date) that the builder joins on the accession. Reaches the entries with a `DR   KEGG` line only (70 %), and puts about 27,000 KEGG-derived rows
  in the repository, under the KEGG terms that decision 42 already flagged for decision 13's review.
- **B. The setup builder labels the reference proteins with KofamScan** (T492's annotator tool, run once at `funsuite setup --tools
  refhits` on the 38,451 reference proteins, the KOfam profile HMMs pinned and checksummed with it): a KO from a profile hit above
  KofamScan's own threshold, `method: upstream:kofamscan@<version>`, every reference reachable whatever its cross-references. Costs a
  setup step (hours on one machine at the scale of 38,451 proteins; T492 measures its speed on the BGC proteins), a dependency on
  T492, and a second KofamScan reading of the same family as the one S1 uses.
- **C. Drop S2.** T493 supports a KO by KofamScan on the BGC protein itself (S1) and by nothing from the references; `kegg_ko` stays
  an empty field for a source that gives none.

**Recommendation: B**, after T492 (every value an upstream tool's, no KEGG REST at all, every reference covered), with C as the
fallback if the setup cost is refused. A reaches fewer references and adds KEGG-derived rows to the repository.

## Task (after the decision)

1. Route B: the setup step `refhits` (or a sibling tool) pins the KOfam release and runs KofamScan on `swissprot_fungi.faa`; the
   builder records `kegg_ko` as the KOs above the threshold, the KofamScan version and the pins in the manifest, and the builder
   version moves to 4. Route A: the maintainer script, the committed table, the join and the manifest record. Route C: close this card and
   say in T493 that S2 does not exist.
2. Tests on real data: a reference with a known KO (ADH1_YEAST, K13953, from the 2019_05 record) gets it from the chosen route; the
   count of references with a KO is in the Outcome.
3. `docs/bgc_annotate.md` §17 item 11 says which route fills `kegg_ko`.

Commit: `feat(refhits): KEGG Orthology for the Swiss-Prot Fungi references (T496)`

## Decided (the user, 2026-10-28, board decision 59)

**Route C: drop S2.** The user chose it against the orchestrator's recommendation (A, KEGG gene to KO links) and this card's (B, KofamScan at setup). An eggNOG KO is corroborated only by KofamScan (T493's S1). The references' `kegg_ko` field T490 added stays: an empty list on the 2026_03 build, read by no rule, kept in case a later UniProt or KEGG source returns.
