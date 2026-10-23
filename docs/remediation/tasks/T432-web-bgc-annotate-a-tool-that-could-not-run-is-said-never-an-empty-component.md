# T432 · Web: the BGC Annotate page and tab say which annotator failed, was skipped or was not requested, and draw no empty component

**Status:** done (branch `t432-web-bgc-annotate-tool-states`, <this commit>; BGC Annotate's step page, tab, gene table, evidence drawer, Genes-tab table, track legend, dashboard card and Progress card name every annotator that failed, was not requested or ran without a tool, with the report's recorded reason, and draw no empty component; `npm --prefix web test` 1587 tests / 1569 pass / 0 fail / 18 skipped (base `origin/main` `70d5d58a`: 1537 / 1519), `npm --prefix web run build` green, `python -m pytest -m "not integration" -q` 5637 passed, `ruff check src workflow tests` 0; measured in headless Chrome 155 on six real trees, base against branch, 1280 / 390 / 320 px, light and dark: 168 page states per side, base 1,236 findings on 134 states and 0 of 1,000 annotator-with-reason checks, branch 0 and 1,000 of 1,000; not run: Firefox, Safari, a real phone, a whole-genome dataset, a real reconciliation failure (derived), CUPP requested and failed, the web job itself; the BGC Annotate cells of the listing pages are T436)

**Feature:** Five steps (web)

Web, phase 1 · effort L · depends on: T429 (its branch: `utils/toolStates.ts`, `components/common/ToolStateNote.tsx`, `resultStates.test.mjs`) and on **T368 merged** (PR #325 edits `annotationRecord.ts`, `BgcAnnotatePage.tsx`, `BgcAnnotationPanel.tsx`, `BgcAnnotateCell.tsx`, `BgcAnnotationCard.tsx`, `GeneFeatureTable`'s neighbours, `types/bgc.ts` and `frontendGuidelines.test.mjs`: do this card on `main` after it lands, not on it) · decision 52

## Why this card exists

T429 applied the user's rule of 2026-10-22 ("when a tool as classyfire is not able to run. This information must be shown in the web
interface. do not show empty frontend components.", board decision 52) to the Chemical Classification and Bioactivity & Properties
steps and left the other three to T430 (Chemical Structure), T431 (BGC Mining) and this card. BGC Annotate was kept out of T429
because T368 (open, unmerged) rewrites the files it would touch. This is its inventory, read from `origin/main` `521bf707`
(2026-10-22) in this worktree (the files T368 changes are as they are on `main`).

## Decided (decision 52, as T429 worded it)

1. A page, card, tab, table cell, tree, chart or chip whose annotator did not run, failed, was skipped or was withheld says so: the
   annotator's name, a state word and the reason the producer recorded, in the record's own words (T125); "The record gives no
   reason." where it records none.
2. No empty component: a component with nothing to show is not drawn and is replaced by that statement; a tool that gave nothing for
   every cluster is said ONCE at page level; an opt-in annotator the run did not ask for (CUPP) is one plain line, never a card or a row.
3. Read the states through the existing helper `utils/annotationRecord.ts` (which already has `not_in_dataset`, `no_annotator`,
   `not_in_summary`, `not_run`, `none`, `value`) and extend `utils/toolStates.ts`; add no second reader.

## The annotators and the states a record can be in

13 evidence annotators (`annotation_vocab.yaml`; `ANNOTATORS` in `annotationRecord.ts` mirrors them): `antismash_harvest`,
`interproscan_ingest` (InterProScan 6, SMIPS), `context_ingest` (CoreFinder, f-BGM/icsBGC/FunBGCeX core calls, BiG-SCAPE, MIBiG,
FunBGCs, starfish captains), `reference_homology`, `eggnog_mapper`, `dbcan`, `merops`, `tcdb`, `localization` (SignalP-Euk,
DeepTMHMM2, Phobius, PTS rules, DeepLoc 2.1), `transcription_factors`, `catalytic_integrity`, `p450` and the opt-in `cupp`; a 14th,
`annotation_reconcile`, writes the summaries. States (`AnnotationToolRun.status` is `done`, `failed` or `not_requested`, with a
validator-enforced `reason` for the last two): **D** done with a row; **N** done, searched, no row; **F** failed (reason + a
`bgc_annotate_warnings[]` entry); **NR** not requested (a generic text for a default annotator left out; "opt-in, not asked for" for
CUPP; per tool inside `localization` and `interproscan_ingest`); **PF** a required tool or database missing (the pre-flight fails, no
report, no record); **Z** `status: no_annotator_run`; **A** no `annotation` in the served dataset (report absent or running,
reconciliation failed, summaries not merged); **K** a gene with no usable translation; **O** a dataset opened from a file.

| ID | Component (page or tab) | Annotator(s) | Today with no data | Verdict |
| :--- | :--- | :--- | :--- | :--- |
| P1 | `BgcAnnotatePage` counts line | all | "9 clusters: 0 with a summary, 9 with no summary in the loaded dataset." (counts states; no tool, no reason) | PARTIAL |
| P2/B2 | "Decided by reconciliation from the evidence rows of the annotators that ran: <method>" | none named | prints a method label | PARTIAL |
| P3/B1 | `AnnotationNotComputed` (page; tab) when every cluster is A or Z | all | "Not computed: The loaded dataset holds no BGC Annotate summary for any cluster: BGC Annotate has not run on this sample (...), its run made no summary, or its report was written for another BGC Mining result and was not merged." (a fixed three-way alternative); Z: "ran no annotator ... role Unknown at level E5 ... the absence of an annotation, not a finding", naming no annotator and no recorded F/NR/PF reason | PARTIAL |
| P4 | `BgcAnnotateTable` cluster cell of an A or Z row | all | spans 8 columns: id, class, "Not computed: " + the per-cluster sentence | PARTIAL |
| P5/B3 | "Genes per role" / "per evidence level" | reconciliation | `-` with sr-only "none" for a BGC with `locus_tags: []`; the card prints a heading and an empty `<ul>` | EMPTY (edge) |
| P6, B6 | "Catalytic integrity" cell | `catalytic_integrity` | "Not run: the catalytic_integrity annotator did not run on this cluster." / "No gene of this cluster was assessed ..." (F, NR and PF are indistinguishable: only `tools_run` is read) | PARTIAL |
| P8, P9, B6 | TF and TCDB cells | `transcription_factors`, `tcdb` | "Not run: ..." / "None: no gene of this cluster carries ..." | PARTIAL |
| P10, B7, D7 | "Annotators" cell / block | all 13 (cupp included) | "Ran: <ids>" and "Not run (not requested, or failed: the run's report says which): <ids>": the page defers to a report it never reads; the opt-in `cupp` sits in the same line as real failures | PARTIAL |
| G1 | `GeneRoleTable` note row for a gene the summary does not list | all | "BGC Annotate's summary of this cluster does not list this gene: its report was written for another BGC Mining result. Re-run BGC Annotate on this sample." (the cause is inferred) | PARTIAL |
| G3 | "Protein class" cell | class-giving annotators | `-` with sr-only "none" | EMPTY |
| G4, G5 | "Integrity", "Localization" cells (and the TM line) | `catalytic_integrity`, `localization` | not run: "Not run" (no tool name in the cell); none: `-` with sr-only "none"; the TM line printed only when it has a value | PARTIAL / EMPTY |
| D2-D5 | `AnnotationEvidenceDrawer` blocks "Protein class", "Reaction class and EC", "Catalytic integrity", "Localization and transmembrane segments" | class-givers, `reference_homology`, `catalytic_integrity`, `localization` (DeepLoc 2.1, DeepTMHMM2, Phobius) | "No protein class recorded.", "No EC number recorded.", "No localization recorded: DeepLoc 2.1 did not run (it needs its licensed copy) or called none that applies to a fungal cell." (two alternatives where the report's tool run knows which), "No transmembrane count: neither DeepTMHMM2 nor Phobius ran on this gene." | PARTIAL |
| R1 | `BgcEvidenceRows` (BGC-level rows) | `antismash_harvest`, `context_ingest` | loading / error / opened-from-file / "BGC Annotate recorded no BGC-level evidence row for this cluster." (no annotator, no per-source reason) | OK for loading/error/O; PARTIAL for none |
| T1-T3 | `GeneFeatureTable` note and gene panel | all | "Roles from the BGC Mining tools: BGC Annotate's role and level are not computed." + the P3 sentence | PARTIAL |
| K1, K2 | track "Colour by" text and legend; `SyntenyTab` legend | reconciliation | "Coloured by the role the BGC Mining tools record: BGC Annotate gives this cluster's genes no role (no summary, or no annotator ran)" (an either/or, no recorded reason) | PARTIAL |
| L1 | Progress card `bgc_annotate` and the completion dialog | all | the server's `logSnippet`: "N annotator(s) ran (...); K failed (<annotator>: <reason>) ...; reconciliation failed, no gene or BGC summary (<reason>)" - the recorded reason, verbatim; a not-requested tool shows only the text before its first colon; job memory only | OK for F and reconciliation failure; PARTIAL for NR |
| L2 | launcher | `interproscan_ingest`, `cupp` | "Not ready on this server: <errors[0]>"; CUPP off: one plain line | OK |

Also OK: counts (`bgc-annotate-counts`), `unknownWords`, role chips and level badges, `EvidenceRowsTable` cells ("not recorded"),
flags and conflicts with their recorded reasons.

## Recorded by the producer, never read by the web

`BgcAnnotateReport.tool_runs[]` (`annotator`, `tool`, `status`, `reason`, `tool_version`, `databases`, `keys_searched`,
`keys_with_rows`: `attach_bgc_annotation` copies only `genes[].annotation` and `bgcs[].annotation`), `status`,
`reconciliation_version`, `bgc_annotate_warnings[]`, `metadata.annotators`, `metadata.annotator_summaries.<annotator>` (per source of
`context_ingest`: `ingested` / `not_run` + `why` / `skipped` / `failed`; `antismash_harvest` module coverage; `interproscan_ingest` and
`localization` `members` with `not_run` + `why`; `cupp` `not_compared`), `metadata.reconciliation` (`status`, `reason`),
`metadata.parameters.bgc_annotate.annotators` (typed `JsonObject`, "no view reads it yet"), the merge's `Enrichment.warnings`
(summaries not placed: only logged by `server/app.py`), the per-gene integrity row qualifiers `status` and `reason`, and the flag
`reason` of flags other than `no_usable_translation` in the gene table.

## States for which the producer records no reason, or only a generic one

A default annotator left out of the list always gets the generic `NOT_REQUESTED_REASON`; the web job drops `antismash_harvest` when
antiSMASH is not among its BGC Mining tools but the reason does not say so. PF has no record (only the pre-flight message, the job
log and the launcher's `availability.*.errors`). A reconciliation failure is recorded in the tool run, a warning and
`metadata.reconciliation.reason`, but the dataset then has no `annotation`. A gene an annotator "did not search" has a reason only for
K. A null `localization` or `tm_count` does not say whether DeepLoc 2.1 or the TM tools did not run or ran and called nothing (it is in
`tool_runs` only; `tools_run` lists `localization` as soon as one of its tools was done). `annotation_reconcile` is never in
`tools_run`. How the web learns which annotators ran today: per cluster `annotation.tools_run`, per gene `annotation.tools_run`, and
`annotatorsNotRun` = the hard-coded `ANNOTATORS` minus `tools_run`, so failed, not requested and omitted annotators are
indistinguishable; there is no sample-level field.

## Task

1. **Surface `tool_runs` in the dataset** (a small additive record: the report's `tool_runs` digest per annotator and tool with
   `status` and `reason`, and the reconciliation status, put on the dataset's `metadata` by `merge_step_reports` - the web job's
   `Enrichment`, `GET /api/results` - since `attach_bgc_annotation` drops them today; wire `models.py` -> `bgc.ts` -> dictionary ->
   `dataIngestion.test.mjs`; bounded size) so the web can name F, NR and Z by their recorded reason. Do this on `main` after T368.
2. **Extend `utils/toolStates.ts`** (or `annotationRecord.ts`, the helper that owns the annotation states) with the 13 annotators and
   one sample-level statement per annotator: done (rows / searched, no row), failed (reason), not requested (reason, opt-in as one
   line), not in the summary.
3. **Page and tab**: a `ToolStatesPanel` on `#/bgc-annotate`; P3, P4, T1-T3, K1 and K2 say the recorded states instead of the
   fixed alternatives; the table's cells for a not-run annotator print the state word and point at the page; empty `<ul>`s and
   dash cells (P5, B3, G3-G5) give way to a state or are not drawn; the drawer's D2-D5 name the annotator's recorded state instead of
   two guessed alternatives; the Progress card shows the whole not-requested reason.
4. **Tests** as T430 task 5 (register the components of `components/annotation/`, render them with real BGC Annotate trees: a run
   with all annotators, `NC_007199.1_noann` (no annotator ran), one with a failed annotator (a real run with a database path
   removed), one with CUPP not requested), update the pinned scans, re-measure base against branch.
5. Documentation: `docs/bgc_annotate.md`, `docs/data_dictionary.md`, README, CLAUDE.md, the Help page.

Verify: as T430. Commit: `feat(web): say which BGC Annotate annotator failed, was skipped or was not requested and draw no empty component`

## Outcome

**What was wrong, found by rendering the base build on real trees.** The summaries on a gene and a BGC say which annotators searched them (`tools_run`) and nothing of why one did not;
`attach_bgc_annotation` copies only the summaries, so the report's `tool_runs` never reached the web. Every view said the same sentence for a failed annotator, one the run did not
list and the opt-in CUPP ("Not run (not requested, or failed: the run's report says which)"), a cell per gene said "Not run" or a dash (two whole columns of it for a run that ran six
of thirteen annotators), a page of "Not computed" offered three causes (has not run, made no summary, was for another result) where the report knows which, and a reconciliation that
failed was indistinguishable from a sample BGC Annotate never ran on.

**The record (the only Python).** `merge_step_reports` writes `metadata.bgc_annotate` into the dataset it serves whenever the sample has a BGC Annotate report: `BgcAnnotateStates`
(`status`, `reconciliation_version`, `tool_runs`, `not_placed`) with `AnnotationRunState` (annotator, tool, status, the reason the report records, unchanged, the tool's version, the proteins
searched and with a row) and `AnnotationSummariesNotPlaced`, derived from the report and nothing else, about 25 entries for a full run. Wired `models.py` -> `types/bgc.ts` ->
`docs/data_dictionary.md` §8.O -> `dataIngestion.test.mjs` (the entities, their fields, the key, the statuses, and the real trees' digests). `attach_bgc_annotation` keeps its signature
(`_place_annotation` and `_not_placed_warnings` were split out so the merge can count what it could not place). The Progress card of BGC Annotate (`bgc_annotate_card`) says the WHOLE reason of a
tool that did not run; it cut it at the first colon ("Phobius not run (Phobius was not part of the InterProScan run)" now carries the licence note the report records).

**The reader and the views.** `utils/annotationRecord.ts` stays the one reader (`bgcAnnotateStates(metadata, served)`, a scan fails a read of `metadata.bgc_annotate` elsewhere): an annotator is
`ran`, `partial` (a tool of it did not run), `failed` or `not_requested` from its tool runs; the opt-in `cupp` left out is one plain line; annotators that share a state and a reason are one group
(twelve left out by one `--annotators` list are one row); a dataset with no record, or an annotator it does not list, names no cause, and a sample the server served with none says the server found no
report (the merge writes the record whenever one exists) while a file keeps the old three-way sentence. New `components/annotation/AnnotatorStates.tsx`: `AnnotatorStatesPanel` (drawn on
`#/bgc-annotate` above the table, in the cluster tab's card, in the dashboard card and under the "Not computed" note; `null` when there is nothing to say), `AnnotatorNotRun`, `NotRunLines`,
`AnnotatorToolStates`. A failed reconciliation says its recorded reason in place of the three-way sentence. Changed views: the table's Annotators, integrity and family cells; the tab's gene table
leaves out a column no gene has a value for (integrity and localization when their annotators did not run) with one line that says why in the annotator's state, a gene with none in a drawn
column says "None recorded" (no bare dash), a summary of no gene draws no role or level list; the evidence drawer names each tool of the localization annotator where a gene has no
localization or TM count (in place of "DeepLoc 2.1 did not run (it needs its licensed copy) or called none that applies") and the not-run annotators by state; the BGC-level rows section with none
names the two annotators that write them; the Genes tab draws no Level column of "Not computed"; the track's legend says why a cluster's genes have no BGC Annotate role from the record.

**Real trees (method (b)).** `normal` (T368's NC_007199.1: all annotators but CUPP, Phobius not installed so a `partial` localization), `noann` (an empty `--annotators`), `mixed` (NC_007198.1:
six of thirteen), `failed` (a REAL failed annotator: a copy of the tree, `merops` run by the real `funsuite bgc-annotate --annotators context_ingest,merops,tcdb` with `FUNSUITE_MEROPS_DIR` pointing
at a copy of the database whose `merops.dmnd` was zeroed at its recorded size, so the pre-flight passed and DIAMOND's own error is in the report), `norecord` (no report), and `reconcile_failed`,
DERIVED from `failed` by editing the report (validated by `BgcAnnotateReport`; no real tool breaks reconciliation, `runner._reconcile` writes exactly this record).

**Measured (method (c)), headless Chrome 155, base `origin/main` against the branch, six trees x six routes (`#/bgc-annotate`, `#/dashboard`, three BGC Annotate tabs, a Genes tab) at 1280 px
light and dark, plus `failed`, `mixed`, `reconcile_failed` and `noann` at 390 and 320 px light and dark: 168 page states per side.**

| | Base | Branch |
| :--- | :--- | :--- |
| findings: an empty list, table body or card, a cell of only a dash, a sentence of the replaced either/or states, sideways scroll, text under 12.3 px or 4.5:1 in the new components, and an annotator that did not run and is not named with the report's recorded reason (page and tab checks over the real digests) | 1,236 on 134 of 168 states: 194 sentences of the replaced states, 42 dash-only cell groups and 1,000 annotators not named (0 of 1,000 named) | 0 (1,000 of 1,000 named) |

The one thing the probe flags on both builds, BGC Mining's collapsed "CASSIS boundaries" disclosure card on the NC_007198.1 tree, is left out (it is T431's). The new components hold no
button or disclosure (no new tab stop); light and dark screenshots at 1280, 390 and 320 px were read.

**Verified.** `npm --prefix web test`: 1587 tests, 1569 pass, 0 fail, 18 skipped (base 1537 / 1519 / 0 / 18; this card adds `annotateStates.test.mjs` 43 tests (the reader over the real digests with
16 mutants of the helper, and the first render test of BGC Annotate's components, `ssrLoadModule` over the six trees, with `htmlReader.emptyComponents`), a 4-test block of `frontendGuidelines.test.mjs`
(the sources, with mutants) and 3 of `dataIngestion.test.mjs`; the 11 older pins of the changed components were updated to the new code). `npm --prefix web run build` green.
`python -m pytest -m "not integration" -q`: 5637 passed. `ruff check src workflow tests`: 0. Not run: `snakemake -n` and `snakefmt` (no workflow file changed).

**Changed contract.** `metadata.bgc_annotate` (additive; absent for a sample with no report and for a file written before it). The two Python tests of the localization card line were updated to the
whole reason.

**What stays unverified.** Firefox, Safari, a real phone; a whole-genome sample; a real reconciliation failure and a requested CUPP that fails (the cells are derived or covered by the unit
tests); the web job itself (the Progress card's new text is pinned by Python tests, not seen in the page); a dataset opened from a file (rendered by the SSR test, not in Chrome).

**Found and not done: card T436.** The BGC Annotate cells of the listing pages (`BgcAnnotateCell`: Explorer, top hits, GCF drawer, the two Discovery tables) still say "Not computed: no summary in
the loaded dataset"; a default annotator a web job leaves out (antismash_harvest without antiSMASH) has the generic reason (a producer decision); README's T429 bullet needs one pass when T430-T433 merge.
