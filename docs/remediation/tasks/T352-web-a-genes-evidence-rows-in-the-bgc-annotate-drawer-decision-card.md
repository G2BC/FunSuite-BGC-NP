# T352 · Web: a gene's evidence rows in the BGC Annotate drawer (decision card)

**Status:** done (t352-gene-evidence-rows-per-bgc-endpoint, <this commit>; `GET /api/results/annotation-evidence?sample=&bgc=` serves, for one BGC, the gene evidence rows its genes' summaries rest on, and the BGC Annotate drawer shows them with tool, version, method, level hint and qualifiers; verified: ruff 0, pytest -m "not integration" 5,477 collected, 5,476 passed / 0 failed in the full run and the one test added after it passed with its file (T350's tip: 5,422), `npm test` 1,172 tests / 1,154 pass / 0 fail / 18 skipped (T350's tip: 1,152 / 1,134 / 0 / 18), `npm run build`, live check on NC_007199.1 (9 BGCs, 1,082 rows) against T350's tip: the 9 endpoint answers equal the evidence tables' rows value for value, the drawer of 2 to 3 genes of 4 BGCs at 1280 and 390 px in both themes shows the rows and qualifiers equal to the tables, loading / four refusals / not-found / retry states, one request per BGC, focus into and out of the drawer unchanged, no sideways page scroll; not verified: a whole genome (no whole-genome tree exists on this host), the screen-reader announcements, Firefox and Safari)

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

## Outcome

Built as decided (option B), with one refinement of what the answer holds (below). Branch `t352-gene-evidence-rows-per-bgc-endpoint`, off
`origin/t350-bgc-evidence-rows-per-bgc-endpoint` `83819087` (T350, PR #302).

**What changed**

- `consolidation/models.py`: `AnnotationEvidence.from_tsv_values(cells, bgc=False)` (the inverse of `tsv_values`: the empty cell is `null`,
  `bgc_ids` is split on `;`, `qualifiers` is JSON, every rule of the row including the hash of its `evidence_id` applies) and `BgcGeneEvidenceRows`
  (the body: `sample`, `bgc_id`, `count`, `gene_rows: {locus tag: {evidence id: row}}`, `tables`; its validator checks that each row is a gene row of the BGC,
  under its own id and its own locus tag).
- `server/annotation_rows.py`: `gene_evidence_rows` and ONE row in `ANNOTATION_ROWS_ENDPOINTS` (`/api/results/annotation-evidence`); the report reading of
  T350's loader became two helpers (`_read_report`, `_bgc_summary`) both loaders share. Every shared check comes with the registry row, as T350 built it
  (`plain_name` sample and a bounded `bgc` 400, the exact directory 404, the five-step layout 409, files only through `tree_file`, the Host guard, no
  CORS, no writes); `app.py` needed no change. The loader validates the BGC's summary and each of its genes' summaries, reads each
  `bgc_annotate/evidence/<annotator>.tsv` (not the `.bgc.tsv` tables) line by line, matches a line on its first and fourth cells
  `(locus_tag, evidence_id)` and parses and validates only the wanted lines; a missing evidence directory or table 404, a table or a directory that resolves
  outside the tree 403, a table with another header (read bounded), a line that is not a row or a cited row that breaks the contract 500 naming the table
  and the line. A BGC whose genes cite no row (a run with no annotator) opens no table and answers an empty body.
- Web: `types/bgc.ts` `BgcGeneEvidenceRowsResponse`; `services/api.ts` `fetchBgcGeneEvidenceRows`; `utils/useBgcGeneEvidenceRows.ts` (the one hook:
  asks when an annotated gene is open, keeps the answer for the BGC object, sample and attempt, so a second gene asks nothing, cancels when the drawer
  closes mid-request); `utils/annotationRecord.ts` (`GeneEvidenceRowsView`, `geneEvidenceFromResponse`, `geneEvidenceOf`, the five new sentences; `GENE_ROWS_NOT_SENT` and
  `evidenceRowsOf` are gone; `EvidenceRowView` gains `qualifiers`); `GeneRoleTable` owns the hook (it gets `servedSampleId` instead of the BGC-level rows,
  which a gene's ids never named), `AnnotationEvidenceDrawer` shows the rows or the state, `EvidenceRowsTable` shows a row's qualifiers behind a button
  under its feature (the BGC-level rows get them too), and the new `RowsStateNote` is the one place a rows section draws loading, the server's refusal
  (with "Ask the server again"), "opened from a file" and none (`BgcEvidenceRows` uses it too, markup unchanged).
- Docs: `docs/bgc_annotate.md` §2.5 (the web server reads the gene tables) and §2.7, data dictionary §8 intro, §8.B (`evidence_ids`), §8.L and the new §8.M,
  `README.md` (the web server's list and the BGC page bullet), `CLAUDE.md` (the annotation-reading bullet and the server bullet).
- Tests: `tests/test_annotation_rows_endpoint.py` (89 tests now: the shared checks run against both registered endpoints, 30 for the gene rows and their body: the rows equal the
  tables' rows, a protein carried by two locus tags, uncited and other-BGC rows left out, an id with no row, no table needed for a run with no annotator, 404
  / 403 / 500 for every failure above, links, determinism), `tests/test_annotation_contract.py` (`from_tsv_values` round trip, refusals),
  `annotationRecord.test.mjs` (a fixture of two BGCs' real endpoint answers, `annotationGeneEvidence.records.json`, 9 hand-checked views and 14 new mutants of the
  module), `dataIngestion.test.mjs` (the four-place contract of `BgcGeneEvidenceRows`: models.py, bgc.ts, the dictionary and the registry path),
  `frontendGuidelines.test.mjs` (the hook, the client, the wiring and the drawer's states, the shared note, the qualifiers button, with 27 new mutants).

**What the answer holds (the refinement of the decided text, and why).** The decided text says the endpoint "returns the rows whose `bgc_ids` hold the BGC". On
NC_007199.1 that is 72 to 3,524 rows per BGC, 0.12 to 5.0 MB (compact JSON; BGC_007 5.0 MB, BGC_003 3.3 MB, BGC_009 4.7 MB), more than the whole dataset
(0.8 MB) for one drawer that shows 1 to 23 rows of a gene. The answer is therefore the rows the genes' summaries NAME: those listed in `evidence_ids` (the
rows behind every value, flags and conflicts included: `reconcile.py` adds them) that the tables hold for the gene, so 9 to 223 rows, 13 KB to 0.30 MB compact
(18 KB to 0.41 MB as the server sends it, indented), 94 % less for the largest BGC; the annotators' other rows of a gene stay in the tables, and the drawer says
so (`GENE_EVIDENCE_SCOPE`). Every row is still one of those whose `bgc_ids` hold the BGC. If the user wants all of a BGC's rows after all, the loader's filter
is one line, but the answer would be 5 MB for the largest cluster.

**Measured** (T395b's NC_007199.1 tree: 9 BGCs, 177 genes, every default annotator; 12 gene tables, 14.9 MB; a live server on the branch)

| BGC | rows | genes | bytes as served | time |
| :--- | ---: | ---: | ---: | ---: |
| BGC_001 | 153 | 28 | 255,593 | 27 ms |
| BGC_002 | 9 | 2 | 18,340 | 15 ms |
| BGC_003 | 136 | 22 | 251,386 | 20 ms |
| BGC_004 | 51 | 4 | 77,864 | 15 ms |
| BGC_005 | 24 | 3 | 38,797 | 15 ms |
| BGC_006 | 135 | 27 | 225,108 | 19 ms |
| BGC_007 | 223 | 37 | 411,823 | 23 ms |
| BGC_008 | 150 | 27 | 268,574 | 20 ms |
| BGC_009 | 201 | 27 | 325,817 | 21 ms |

1,082 rows in all, every cited id has exactly one row for its gene in the tables. A whole genome has about seven times the lines in its tables, so the time
grows to some 0.1 to 0.2 s by proportion; the answer stays one BGC's. No whole-genome BGC Annotate tree exists on this host (T350 looked), so that is a proportion.

**Live check** (port 8352 on the branch's code and build, 8452 on T350's tip with its own build, one scratch copy of the tree's `consolidated/` and
`bgc_annotate/`; headless Chrome 155 over CDP, real key events):

- over HTTP, for all 9 BGCs, an independent reading of the TSV tables (a script that parses the lines itself) equals the endpoint's rows: ids and gene order, every
  column, the qualifiers as the writer's compact JSON, floats and positions; no CORS header;
- in the drawer, for 2 to 3 genes of BGC_001, 002, 005 and 007 (the first, the middle and the last gene with evidence) at 1280 and 390 px, light and dark, the rows equal the
  tables' rows for the gene's `evidence_ids`: count, order, feature, annotator, tool and version, method, database, level hint, evidence class and, with every qualifiers list
  opened, every key and value; exactly one `annotation-evidence` request per BGC (the second and third genes asked nothing); `documentElement.scrollWidth <= clientWidth` in all 16
  configurations;
- states (1280 and 390 px, both themes): loading (the answer held back 2.5 s: a `role="status"` note and the ids listed), refusal (a rewritten sample name answered 400: an
  `role="alert"` note in rose with its dark pair, the server's words, "Ask the server again", the ids), retry (rows arrive), the evidence directory moved away (404, "has no evidence
  tables"), a table with another header (500 naming `tcdb.tsv`), a row of the tables removed (the id is listed apart under "hold no row of this gene under them" and the other 3 rows show);
- keyboard: Enter on a gene's Evidence button puts the focus on the drawer and the rows arriving do not move it; Tab goes Close, the rows table's scroll region, then each Qualifiers
  button; Close (Enter) gives the focus back to that gene's Evidence button; T350's tip does the same for the first and last (no rows table there). "Ask the server again" gives the focus
  to the drawer and keeps it there until the rows are in (the button leaves the page, so without it the focus fell on `<body>`);
- the rest of the BGC Annotate tab against T350's tip, 9 BGCs: the summary card, the gene table, the BGC-level rows (every group open, the new qualifiers buttons aside), the drawer but for its
  evidence section and that section's heading read identically. No overlay opens over the figure here, so T215 and T225 (the GCF drawer) do not apply; the drawer is the section a key
  opened for, as T281 left it.

**Decided by this card, not by the user (for review).** (1) A row's qualifiers are behind a button under its feature, in the first column, not a column of their own: as a column
the opened list ran past the table's scroll region at 1280 px (measured, a 3 KB `rule` text cut at the region's edge), where the first column has a fixed width. The BGC-level rows show
them the same way. (2) `RowsStateNote` was extracted from `BgcEvidenceRows` so the two sections draw the refusal once.

**Not done, noticed**

- T412 (new, todo): "Ask the server again" in the BGC-level rows section drops the focus on `<body>` (measured on T350's tip and here: the same), the fix T352 made for the drawer needs a
  focus target on that section.
- `GET /api/results/annotation-evidence` reads every gene table for each BGC asked (the lines are matched, not indexed): fine at this scale, and a per-sample index would be the move if a
  whole genome's tables made it slow; nothing caches it, as with T350.
- A report whose `evidence_ids` and tables disagree is shown as "not found" ids rather than refused: the dataset served is the report's, the rows the tables', and the page says which of
  the two is missing.
