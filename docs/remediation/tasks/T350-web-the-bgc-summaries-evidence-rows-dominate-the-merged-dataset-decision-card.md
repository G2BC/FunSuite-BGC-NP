# T350 · Web: the BGC summaries' evidence rows dominate the merged dataset (decision card)

**Status:** done (t350-bgc-evidence-rows-per-bgc-endpoint, <this commit>; `GET /api/results` and a web job's write of the dataset leave `context_rows` out, `GET /api/results/annotation-context?sample=&bgc=` serves one BGC's, the BGC Annotate tab asks for them; verified: ruff 0, pytest -m "not integration" 5,422 passed / 0 failed, `npm test` 1152 tests / 1134 pass / 0 fail / 18 skipped (base 1143 / 1125 / 0 / 18), `npm run build`, live check on NC_007199.1 (9 BGCs, 883 rows): the nine BGC Annotate tabs read identically to the base's embedded rows, loading / refusal / retry states at 1280 and 390 px in both themes with no sideways scroll; not verified: a whole genome (no whole-genome BGC Annotate tree exists on this host), the screen-reader announcements, Firefox and Safari)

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

## Outcome

Built as decided (option B). Branch `t350-bgc-evidence-rows-per-bgc-endpoint`, off `origin/main` `03395c26`.

**What changed**

- `consolidation/models.py`: `BGC_ANNOTATION_NOT_IN_DATASET = {"context_rows"}` (the one place the omitted field is named) and `BgcContextRows` (the endpoint's body). The report and `BgcAnnotationSummary` are unchanged.
- `server/pipeline_runner.py`: `attach_bgc_annotation` dumps each BGC's summary with `exclude=BGC_ANNOTATION_NOT_IN_DATASET`. One function builds the dataset for both `GET /api/results` and a web job's write of `consolidated/fungi_bgc_consolidated.json` (`enrich_consolidated_json`), so **the written file leaves the rows out too** (the part of the change the card left open; the report and the evidence tables keep them, and nothing reads rows from the consolidated file). Card T368 (C223) lists what each output carries: its table row for the consolidated JSON now has no BGC-level rows.
- `server/annotation_rows.py` (new) and `server/app.py`: `GET /api/results/annotation-context?sample=<s>&bgc=<id>`. The pattern card T352 reuses is `ANNOTATION_ROWS_ENDPOINTS` (path -> loader `(sample dir, bgc id) -> JSON object`) served by `FunSuiteServerHandler._handle_annotation_rows`, which does the shared checks in order: `plain_name` sample and a bounded `bgc` (400), the exact directory by `find_sample_dir` (404; `_load_sample_results` uses it too now, behaviour unchanged), the five-step layout (409), then the loader (`AnnotationRowsRefused` carries its status: missing report or BGC 404, a report that resolves outside the sample's tree 403, an unreadable report or a summary that breaks the contract 500, logged). A loader reads a file only through `tree_file` (inside the sample's tree, links followed, a link to a file inside it followed). Only the BGC's own summary is validated, not the whole report. No CORS header, a `GET` behind the Host guard, nothing written.
- Web: `services/api.ts` `fetchBgcContextRows`; `utils/useBgcContextRows.ts` (the one hook: keyed to the BGC object, sample and attempt, cancelled on leaving, no request when the dataset holds the rows inline or the dataset was not served); `BgcDataContext.servedSampleId` (the directory the server answered for, `null` for a dataset opened from a file, whose `activeSampleName` is only the file's own name and could be another sample's directory); `utils/annotationRecord.ts` words the answer (`ContextRowsView`: `loading` | `error` with the server's words | `not_served` | `none` | `rows`; `inlineContextRows` for a dataset written before T350 that still carries them); `BgcAnnotationPanel` (the hook runs for an annotated BGC only) and `BgcEvidenceRows` (loading is a `role="status"`, a refusal a `role="alert"` with a "Ask the server again" button, both themes). `types/bgc.ts`: `BgcAnnotationInDataset`, `BgcContextRowsResponse`.
- Docs: data dictionary §8 intro, §8.E `context_rows` row, new §8.L (the body, the checks, the size), §8.K; `docs/bgc_annotate.md` §2.2, §2.5 (the server is now a reader of Step 2's files; the readers list), §2.7; `README.md` (the web server's list); `CLAUDE.md`.
- Tests: `tests/test_annotation_rows_endpoint.py` (41 tests: the dataset and the written file without the rows, the endpoint's rows and every refusal, links, Host guard, the registry pattern with a second endpoint added by `monkeypatch`), `annotationRecord.test.mjs` (the fixture's rows moved to real endpoint answers, 7 mutants of the rows reading, two of them replacing the old ones), `dataIngestion.test.mjs` (the four-place contract for the omitted field and `BgcContextRows`), `frontendGuidelines.test.mjs` (the hook, the client, the context, the states, with 22 mutants).

**Measured** (NC_007199.1, 9 BGCs, 177 genes, every default annotator; `measure.py` and a live server)

| Tree | Dataset `GET /api/results` serves (indented JSON) | Compact | Merge + dumps |
| :--- | ---: | ---: | ---: |
| T395b tree (883 rows after T370): before | 2,397,446 B | 1,404,937 B | 41 ms |
| after | 806,619 B (-66 %) | 463,137 B | 21 ms |
| T332 tree (1,097 rows, the card's numbers): before | 2,817,970 B (the card: 2,817,654) | 1,663,712 B | 49 ms |
| after | 875,371 B (-69 %) | 506,352 B | 25 ms |

One BGC's answer is 1.3 KB to 263 KB (171 rows for the largest). The loader reads the 1.9 MB report and validates one BGC in 7 to 8 ms, so there is no cache (a whole genome is about seven times that). **No whole-genome BGC Annotate tree exists on this host** (137 `bgc_annotate.json` found under the scratchpad, the checkout and the demo: the largest has 9 BGCs), so the 9 MB figure for a genome stays a proportion, as the card said.

**Live check** (port 8350; branch and a base worktree at `origin/main` on 8351, same scratch tree): over HTTP the branch's endpoint rows equal the base's embedded rows for all 9 BGCs, key for key and in order, and every other field of every BGC equals; in headless Chrome (CDP) the BGC Annotate tab of each of the 9 BGCs, every group opened and every row shown (up to 2,615 lines), reads identically on the base and the branch, with exactly one `annotation-context` request per BGC; loading (the answer held back 2.5 s), a refusal (a rewritten bad sample name answered 400 with the server's sentence; an unreadable report 500; a deleted report 404) and "Ask the server again" were checked at 1280 and 390 px in light and dark, `documentElement.scrollWidth <= clientWidth` in the 12 states measured (rows, loading and refusal at both widths in both themes), so no sideways scroll.

**Not done, noticed**

- Card T352 (a gene's rows) adds a loader and one registry row; `GENE_ROWS_NOT_SENT` and the drawer are still T281's words.
- `BgcDataContext.loadCustomJson` is called by no page, so the `not_served` state is reachable only through the context (tested as a view, not rendered).
- A refusal's message carries the report's absolute path when it is a 500 (the server's log has it too, as `GET /api/results`' 500 messages already do).
