# T352 · Web: a gene's evidence rows in the BGC Annotate drawer (decision card)

**Status:** todo (decided 2026-10-21, decision 42: option B, serve one BGC's gene evidence rows through an endpoint, with T350)

**Feature:** BGC Annotate (Step 2)

BGC Annotate (Step 2) · effort S (A) to M (B, C) · depends on: T281 (stacked below) · decide with: T350

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, `docs/bgc_annotate.md` §2.2, §2.5, §2.7 and §3.1, and
`docs/data_dictionary.md` §8.A, §8.B and §8.E.

## Decided (the user, 2026-10-21, decision 42)

- The sheet's answer A, "Decide with T350": T350 is decided B, so this card's option B applies (its recommendation):
  `GET /api/results/annotation-evidence?sample=<s>&bgc=<id>` reads the gene evidence tables of the sample's
  `bgc_annotate/evidence/` (the server's rules: `plain_name`, paths resolved inside the results tree, the body caps, no CORS)
  and returns the rows whose `bgc_ids` hold the BGC; the drawer fetches them when a gene opens and shows the rows behind its
  `evidence_ids` with tool, version, method, level hint and qualifiers (`evidenceRowsOf`, `EvidenceRowsTable`). Spec §2.5's
  "never the evidence tables" gains the server as a reader: a spec change. One endpoint pattern with T350's.

## Why this card exists (written by T281 on 2026-10-21)

T281's card asked that the BGC page's evidence drawer "list rows with tool, version, method and level". The dataset the web loads
(`GET /api/results`, the server's merge, T263) carries a gene's summary with its `evidence_ids` and `tools_run`, never its
evidence rows: those are in `results/<sample>/bgc_annotate/evidence/<annotator>.tsv`, and spec §2.5 says a consumer of BGC
Annotate "reads the summary blocks or T280's reader, never the evidence tables or raw outputs". Only a BGC's own BGC-level rows
reach the dataset (`BgcAnnotationSummary.context_rows`, the subject of T350).

So T281's drawer shows, for a gene, the summary reconciliation wrote, every decided value, the flags and conflicts with their
policies, the annotators that searched the gene and its evidence ids, and says the rows are in `evidence/<annotator>.tsv` of the
sample's results (`GENE_ROWS_NOT_SENT` in `web/src/utils/annotationRecord.ts`); a row the dataset does hold (a BGC row of
`context_rows`) is shown in full, with its tool, version, method, database and level hint. Measured on NC_007199.1 (T280's tree,
every default annotator): a gene's `evidence_ids` hold 1 to 23 ids (the rows behind its decided values; 177 genes), while its summary says
it rests on up to about 160 informative rows of 12 annotators; none of the ids of a gene, its flags or its conflicts is a BGC row, so the drawer resolves none of
them in full.

## Options

- **A. Keep it** (T281 as built): ids and the file that holds the rows; no contract change, no endpoint.
- **B. Serve one BGC's gene rows on demand**: `GET /api/results/annotation-evidence?sample=<s>&bgc=<id>` reading the gene evidence
  tables of the sample's `bgc_annotate/evidence/` (the server's rules: `plain_name`, paths resolved inside the results tree, the
  body caps, no CORS), returning the rows whose `bgc_ids` hold the BGC; the drawer fetches them when a gene opens and shows the
  rows behind its `evidence_ids` with tool, version, method, level hint and qualifiers (`evidenceRowsOf` already splits ids into
  shown and not sent). Spec §2.5's "never the evidence tables" would gain the server as a reader: a spec change.
- **C. Put the rows behind each gene's `evidence_ids` in its summary** (`GeneAnnotation`): a contract change in the four places;
  the dataset grows by those rows (T350 measures the size question for the BGC rows).

Recommendation: decide with T350; B if T350 chooses its option B (one endpoint pattern for both), A otherwise.

## Task

Record the answer in a `## Decided` section here; for B or C build it with its tests (`tests/test_server.py` patterns, the
contract in its four places for C), the drawer's rows table (`EvidenceRowsTable` exists), and the T281 scans.
