# T141 · Recorded reasons do not reach the web: ClassyFire's failure for a structure, and "a tool ran and called 0 BGCs" (CASSIS: no cluster prediction) (found in the end-to-end runs)

Phase 4 · effort M (contract change in three places; over ~10 files, see **Files**) · depends on: T113 (`step3_chemical_classifier.py`, the reason for a withheld structure), T119, T127 (`models.py`, `bgc.ts`), T140 (`DashboardPage.tsx`) · spec: —

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, and the files listed under **Files**. Do not read the audit report or other task files. `AGENTS.md` (frontend accessibility, dual-theme, typography, testing and mock-data rules) applies to every UI line of this card.

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, and the files the card lists. Do **not** read the audit report, its journals, or other task files.
2. Budget: one task = one branch = one commit. A card lists at most ~10 files; if the work grows beyond that, stop, split the remainder into a new card in `docs/remediation/tasks/`, and commit what is done and green.
3. Rules that apply to every card: never reimplement a wrapped tool's algorithm; a missing binary/package/weight is a loud preflight failure; any value not produced by upstream carries `method: funsuite-heuristic:<name>` (T01) or is `null`; anything marked *unverified* in the card is verified against the named upstream source before it is coded, never guessed.
4. Every task ends with: its `Verify` commands run and their output reported honestly; docs touched in the card updated; the Conventional-Commits message printed (commit only when asked); the task's status set in `docs/remediation/README.md`.

## Why this card exists (state on 2026-09-30, origin/main `878cf84`)

Two places where the pipeline records why a value is missing and the web app cannot say it. Both are the "truthful empty state" rule of `AGENTS.md`: an absence must be explained, not just shown.

**(a) The ClassyFire empty state is generic.** `ChemotaxonomyTree.tsx:112-116` shows one sentence ("No ClassyFire classification: the BGC has no predicted SMILES, the service was skipped, or it holds no entity for this structure") although Step 3 knows which of the three it was. The reason exists only at the report level: `metadata.classyfire_warnings`, a list of `{stage, smiles, inchikey, message, attempts, http_status}` (`classyfire.py:936-945`, written at `step3_chemical_classifier.py:982`). A real report (the NC_007199.1 default run, `classification/step3_classification.json`) holds "ClassyFire gave no usable answer for query submission for CPSVWVTUVUONCH-WHFBIAKZSA-N after 3 attempt(s): HTTP 500 from ClassyFire ... (the service is overloaded or its classifier back end is down)" with `http_status: 500`, "no ClassyFire entity for InChIKey JCZRHHKOTGOEJF-ZCNNSNEGSA-N; not submitted: query submission at http://classyfire.wishartlab.com is unavailable ..." and "RDKit could not parse the SMILES, no InChIKey; nothing was sent to ClassyFire" (a `[*]` structure; T113 changes that case). `enrich_consolidated_json` merges only each BGC's own record into the dataset (`server/pipeline_runner.py:326-331`), so the web never holds the report-level list. NPClassifier has the same gap (`npclassifier_warnings`). The precedent for a per-BGC reason exists three times: `metadata.chamois_error` (T101, `step3_chemical_classifier.py:311-312`), `metadata.mibig_chemical_class_reason` (T106, `:303`, shown by `ChemotaxonomyTree.tsx:48-51,170`) and `metadata.deeppk_error` (T95, `web/src/types/bgc.ts:349`).

**(b) "No cluster prediction" is invisible.** For an anchor whose `<anchor>_all_predictions.csv` holds only the header, `parsers/cassis.py:410-413` logs at INFO and returns no cluster; the run manifest says "no cluster prediction written (see the log: no motif, small contig, ...)" (`cassis.py:2515-2520`). The consolidated report keeps only the tool's name in `tools_detected`: `etl.py:462-471` appends the name before it parses, and the number parsed goes to the progress reporter only. So no view can say "CASSIS ran for anchor X and predicted no cluster". The zero-BGC notice lists "Tools that reported: CASSIS, ...", and `docs/data_dictionary.md:39` describes `tools_detected` as "mining tools contributing predictions", which is not what the list holds (a tool that ran and predicted nothing is in it).

## Task card

**T141 · Carry the reasons into the per-BGC record and the report, and show them** — M · spec —

Files: `src/funsuite_bgc_np/step3_chemical_classifier.py`, `src/funsuite_bgc_np/consolidation/etl.py`, `src/funsuite_bgc_np/consolidation/models.py` (a docstring/comment unless a field is added), `web/src/types/bgc.ts`, `web/src/components/classification/ChemotaxonomyTree.tsx`, `web/src/pages/DashboardPage.tsx` and/or `web/src/components/dashboard/ToolOverlapMatrix.tsx`, `web/src/components/common/NoBgcNotice.tsx` (T140), `web/src/tests/dataIngestion.test.mjs`, `web/src/tests/frontendGuidelines.test.mjs`, `tests/test_step3.py`, `tests/test_consolidation.py`, `docs/data_dictionary.md`, `docs/step_03_chemical_classification.md`. This is about 12 files: the contract is one change in `models.py` -> `bgc.ts` -> `docs/data_dictionary.md` + `dataIngestion.test.mjs`, and the rest is its producer, its tests and its views. If it grows, split (b) into its own card.

Do:
1. Step 3 records, on each BGC's `metadata`, why a service has no answer for it, in the way of `chamois_error`: `classyfire_error` and `npclassifier_error` (names to settle) holding the matching warning's `message` (matched by SMILES; keep `http_status`), or `skipped (--skip-classyfire)`, `no predicted SMILES`, and the T113 text for a withheld structure. Absent when the service answered; absent in reports written before this card (the view then keeps the generic sentence).
2. Consolidation records what every parser that ran produced: `metadata.tool_runs`, `{<tool>: {"predictions": <n>, "notes": [<str>]}}` (`metadata` is a free-form dict: no model field; write the shape in the docstring), with CASSIS's per-anchor "no cluster prediction for anchor X" as notes. Correct the `tools_detected` description in the dictionary.
3. Contract in the three places plus the ingestion test; old reports must still load (`tool_runs` and the two error keys are optional).
4. Web: `ChemotaxonomyTree.tsx` shows the reason in place of the generic sentence when present, in a dual-theme empty state at least 12.33px; the zero-BGC notice (T140) and the dashboard's tool overview show "ran, 0 predictions" and the notes for a tool whose count is 0. No mock data: every string comes from a report field.

Verify:

```bash
conda activate funsuite-bgc-np
python -m pytest tests/test_step3.py tests/test_consolidation.py -q -m "not integration"
python -m pytest -m "not integration" -q
ruff check src workflow tests
npm --prefix web ci && npm --prefix web test && npm --prefix web run build
# real reports: the ClassyFire reason on a BGC whose structure failed, and the CASSIS note (scratch results only)
jq '.classifications[] | select(.metadata.classyfire_error != null) | {bgc_id, e: .metadata.classyfire_error}' "$RESULTS/<sample>/classification/step3_classification.json" | head
jq '.metadata.tool_runs' "$RESULTS/<sample>/consolidated/fungi_bgc_consolidated.json"
```

Done when: a BGC whose ClassyFire lookup failed shows why (the recorded message, not the generic sentence), a tool that ran and called nothing shows "ran, 0 predictions" with its notes, the three contract places and the tests agree, and older reports still render. If the live render (light and dark, 1280 and 390 px) was not done, say so.

Commit: `feat(step3,consolidation,web): per-BGC ClassyFire/NPClassifier reasons and per-tool prediction counts reach the UI`

## Reporting

End with: the `Verify` output (honest, including failures), the docs you updated, the Conventional Commits message, and the status update in `docs/remediation/README.md`.
