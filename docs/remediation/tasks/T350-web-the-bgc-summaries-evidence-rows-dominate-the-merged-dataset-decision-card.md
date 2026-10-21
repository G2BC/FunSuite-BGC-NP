# T350 · Web: the BGC summaries' evidence rows dominate the merged dataset (decision card)

**Status:** todo (decided 2026-10-21, decision 42: option B, serve `context_rows` per BGC through an endpoint)

**Feature:** BGC Annotate (Step 2)

BGC Annotate (Step 2) · effort S (A, C) to M (B) · depends on: T280 (stacked below) · decide before or with: T281

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, `docs/data_dictionary.md` §8.E and §8.K and
`docs/bgc_annotate.md` §2.2.

## Decided (the user, 2026-10-21, decision 42)

- Option B (the card recommended C, measure a whole genome first): the dataset `GET /api/results` serves leaves
  `context_rows` out, and `GET /api/results/annotation-context?sample=<s>&bgc=<id>` returns one BGC's rows from the report (the
  server's security rules: `plain_name`, the report path inside the results tree, no CORS). A contract change:
  `ConsolidatedBGC.annotation.context_rows` is absent from the dataset (`bgc.ts`, the dictionary, `dataIngestion.test.mjs`), and
  T281's tab fetches the rows when a BGC is opened (one helper for a BGC's rows). The Task (B) applies.
- T352 is decided with it (its option B): one endpoint pattern for both. Whether a web job's write of the merged dataset into
  `consolidated/fungi_bgc_consolidated.json` (`enrich_consolidated_json`) keeps `context_rows` is part of this change; card T368
  (C223) lists what each output carries.

## Why this card exists

Decision 31 puts a summary block per BGC in the consolidated report, and spec §2.2 lists in it "the BGC-level context
rows (§3.2) by evidence id": `BgcAnnotationSummary.context_rows`. The server's merge (`merge_step_reports` ->
`attach_bgc_annotation`, T263) copies each block whole into the dataset `GET /api/results` serves, and a web job writes
that dataset back into `consolidated/fungi_bgc_consolidated.json` at its end (`enrich_consolidated_json`).

T280 measured it on Af293 chromosome 6 (`NC_007199.1`, 9 BGCs, 177 genes, every default annotator; T279's tree),
`load_merged_dataset` in the branch's code, five loads each:

| Dataset | Bytes | Server (merge + `json.dumps`) | Node `JSON.parse` | gzip |
| :--- | ---: | ---: | ---: | ---: |
| without BGC Annotate's report | 327,019 | 2 ms | 0.4 ms | 34 KB |
| with it | 1,782,018 | 20 ms | 2.0 ms | 198 KB |
| of which `context_rows` | 1,241,607 (70 %) | | | |
| of which the gene blocks | 202,159 | | | |

Served by `funsuite view` (`GET /api/results`, the indented JSON the server sends, three requests each on this host): 547,407 bytes in 9 to 20 ms without the report, 2,817,654 bytes in 44 to 69 ms with it.

The 1,097 context rows are antiSMASH's per-region rows (`antismash_harvest`: 542 `mibig_similarity`, 300
`antismash_clusterblast`, 209 `antismash_tfbs`, 11 `cassis_motif`, 8 `antismash_bgc_prediction`) and 27 of
`context_ingest`. The server sends the dataset uncompressed. On one chromosome nothing is slow. A whole genome has about
seven times the BGCs (66, 67 and 39 BGCs on the three genomes of the author's host, 488 to 769 genes): by proportion,
not measured, about 9 MB of context rows in a dataset of 10 to 11 MB, over the 5,000,000 characters under which the web
keeps a loaded dataset's text for its recent-projects list (`BgcDataContext.tsx`), and written into the consolidated
JSON on every web job. No whole genome has run BGC Annotate with every annotator on this host yet.

The same rows are in `bgc_annotate/evidence/<annotator>.bgc.tsv` (the evidence tables, spec §3.2), and T280's exports
leave them out (data dictionary §8.K).

## Options

- **A. Keep them in the dataset** (today). T281's BGC tab reads them from the dataset like every other block.
- **B. Serve the dataset without them** and add `GET /api/results/annotation-context?sample=<s>&bgc=<id>` returning
  one BGC's rows from the report (the server's security rules: `plain_name`, the report path inside the results tree,
  no CORS). A contract change: `ConsolidatedBGC.annotation.context_rows` is then absent from the dataset (bgc.ts, the
  dictionary, `dataIngestion.test.mjs`), and the T281 tab fetches them when a BGC is opened.
- **C. Measure first**: run BGC Annotate on one whole genome of `data/genomes/` (hours: InterProScan with every member,
  T316) and measure the dataset, the server's merge, the browser's load and memory at 1280 and 390 px; then A or B.

Recommendation: **C, then A if a whole genome stays under about 5 MB, B otherwise.** T281 can be built on A and moved
to B without changing its rendering (the tab asks one helper for a BGC's rows).

## Task

Record the answer in a `## Decided` section here. For B: the merge (`attach_bgc_annotation`), the endpoint with its
tests (the patterns of `tests/test_server.py`), the contract in its four places and the T281 tab's helper.
