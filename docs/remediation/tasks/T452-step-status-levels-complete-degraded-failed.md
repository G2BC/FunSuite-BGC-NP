# T452 · Each pipeline step reports a status level: `complete`, `degraded` or `failed`

**Status:** done (branch `t452-step-status-levels`, this commit; `python -m pytest -m "not integration" -q` 5788 passed and 1 load-sensitive failure that passes alone (`test_server.py::TestOpeningASampleWritesNothing::test_concurrent_opens...`), `ruff check src workflow tests` 0, `npm --prefix web test` 1772 tests / 1754 pass / 0 fail / 18 skipped, `npm --prefix web run build` green; live: the real steps on a copy of the Af293 tree of the audit, ClassyFire's real server (9 requests) and Deep-PK pointed at a closed local port, headless Chrome 156 at 1280 / 390 px light and dark; not run: Snakemake (no workflow file changed), a real web job through `POST /api/pipeline/start`, a real Deep-PK request, Firefox / Safari)

**Feature:** Reproducibility (all five steps)

Python + web · effort M · audit issue C19 · plan section 1 row 4 · Claude Science answer Q9.4

## Why this card exists

Audit C19 (`audit_2026-10-23/scientific_assessment_report.md` §3 and §8): on the Af293 run Chemical Classification asked ClassyFire about
the 4 predicted SMILES, ClassyFire classified none of them, and the step still ended with its usual success line (`Step 3 Complete: 53
BGC(s) processed.`). A person reading the log, the CLI summary or the Progress page could not tell a step that did everything it was asked
from one that quietly lost a tool. The same audit notes that Deep-PK, the other REST service, states no server version, so a result
from it cannot be tied to what the server was at the time.

Two details the code already had, and the card builds on:

- the steps record WHY an asked tool gave no answer (`metadata.<tool>_error`, `metadata.withheld`, the tool runs of BGC Annotate, the
  warnings of Chemical Structure) and the web says it per tool since decision 52 (T429-T432); what is missing is ONE word for the step as a
  whole, written by the step, visible where the step ends;
- T429's own "found and not done" list: the Progress page's ClassyFire card says `failed` with a count and the hosts, not the message the
  step recorded (`_report_classyfire_status`). It is folded in here.

## Decided

**Q9.4 (Claude Science, decided as written; not flagged for the user).**

| Status | Meaning |
| --- | --- |
| `complete` | every asked tool returned a result for every eligible item |
| `degraded` | the output was made, but at least 1 item lacks a result from an asked tool, with counts and reasons |
| `failed` | no output was made, or a required tool failed |

A tool the run did not ask for is `not_requested`. REST results are labelled in both the report and the web, with a response hash.

## What I chose (the card text leaves these open; each is a rule in `step_status.py`, one place)

1. **Where it is recorded.** A new additive field `step_status` on each of the five reports (`ConsolidatedSampleReport` for BGC Mining,
   `BgcAnnotateReport`, `ChemicalStructureReport`, `ChemicalClassificationReport`, `BioactivityPropertiesReport`), default `null`. A report
   written before it loads and the web reads it as "not recorded": the level is never inferred from the rest of the report. The server's merge
   copies the five into `metadata.step_status` of the dataset the web loads (the pattern of `metadata.bgc_annotate`, T432).
2. **What a tool entry says.** `step_status.tools[]`: the tool, its state (`answered`, `degraded`, `failed`, `no_items`, `not_requested`), how
   many eligible items it was asked about, how many it answered, how many lack a result, the distinct reasons the step recorded for them
   (verbatim, with the HTTP status and a count) and, for a REST service, its provenance. An item is a BGC (steps 3 to 5), a tool run (BGC
   Annotate, BGC Mining: no per-item counts). An item is **eligible** when the tool was asked about it: a structure withheld on purpose
   (`metadata.withheld`: partial, or a route that holds no structure) and a record with no predicted SMILES are not eligible, a record the
   run was told to skip (`skipped (--skip-<tool> ...)`) is not asked at all, so none of the three degrades a step.
3. **`degraded` and its counts come only from what the step already records**: `metadata.<tool>_error` / `<tool>_http_status`,
   `metadata.withheld`, the structure warnings, the tool runs, `metadata.mibig_blast`, `bigscape` and `corefinder`. A missing value with no
   recorded reason is counted as missing with the reason "The record gives no reason." (the web's `no_answer`), never guessed.
4. **Level.** `failed` when a required tool failed (asked, eligible items, none answered), or when not one asked tool answered any item it was
   asked about (the step's output holds nothing of what it was asked to make); `degraded` when otherwise at least one asked tool lacks a result
   for at least one eligible item; `complete` otherwise, which includes a step with nothing eligible (a genome with no BGC is a result).
   Required tools, declared once: Chemical Structure: the structure routing; BGC Annotate: reconciliation. No other tool is required: ClassyFire
   answering none of four SMILES is `degraded` (the NP-Classifier and rule classes are in the report), not `failed`.
5. **Exit codes are unchanged.** A degraded step exits 0 where it exited 0 (Chemical Classification, Bioactivity & Properties, Chemical Structure,
   BGC Mining), and BGC Annotate keeps its existing exit 1 when an asked annotator failed (the cache lets a re-run search only the failed
   annotators, and Snakemake must not go on from a partly annotated report): its report says `degraded` and the command says it finished with errors.
   A step that stops writes no report, so its `failed` is where the step ends: the run log line, the CLI's end-of-step line and the web job's stage
   record. The policy is written in `docs/pipeline_five_steps.md` and each step's guide.
6. **REST services** (ClassyFire; Deep-PK, which since decision 53 records its failure and continues). Every answer carries `response`:
   `reproducible: false`, the service, the host that answered, the HTTP status, `response_sha256` (SHA-256 of the response body exactly as received),
   its size, the `Server` header when the service sends one, and the version the service states in its own answer where it does (ClassyFire's
   `classification_version`; Deep-PK states none, so `null`, never the retrieval date). An answer served from a cache entry written before this card
   has no hash: `null` with a note. NP-Classifier is local since T191 and is not a REST service.

## Task

1. `consolidation/models.py` (source of truth): `StepStatus`, `StepToolStatus`, `StepStatusReason`, `RestResponse`, `RestServiceSummary`;
   `step_status` on the five reports; `RestResponse` on `DeepPKProfile`.
2. New `step_status.py`: the level rule, the sentence generator, and one derivation per step from what the step recorded; `reporting.complete_step`
   prints and logs the level; each CLI step command prints its end-of-step line; the Snakemake adapters and the web runner read the same report.
3. `classyfire.py` and `deeppk.py`: response hash, size, server header and service version of each answer, kept in the on-disk cache entry.
4. `server/pipeline_runner.py`, `server/job_manager.py`: `merge_step_reports` writes `metadata.step_status`; the job record gets `stage_status` per
   stage; the ClassyFire card names the recorded message.
5. Web: `types/bgc.ts`, `utils/stepStatus.ts` (the one reader), `components/common/StepStatusNote.tsx`; the Progress stage card and the five step
   pages; the REST label.
6. Tests (Python and `web/src/tests`), `docs/data_dictionary.md`, the five step guides, `README.md`, `CLAUDE.md`.

## Verify

```bash
cd /path/to/worktree
PYTHONPATH=$PWD/src python -m pytest -m "not integration" -q
ruff check src workflow tests
npm --prefix web ci && npm --prefix web test && npm --prefix web run build
funsuite chemical-classification results/<sample> --skip-bgc-mac --log-dir /tmp/t452-logs   # ends with the step's level line
```

Commit: `feat(steps): record a complete, degraded or failed level per step and label REST results non-reproducible`

## Outcome

**Delivered (nothing split off: the web part is in).** The five steps record `step_status`; the level is printed where the step ends, appended to `<run>/<step id>/step_status.log`, carried by a web job's stage record and shown in the web; ClassyFire and Deep-PK answers carry a response hash and a non-reproducible label. The only new card is T462 (a finding, below).

- **Backend.** `consolidation/models.py`: `StepStatus`, `StepToolStatus`, `StepStatusReason`, `RestResponse`, `RestServiceSummary`, `level_for_tools`, `step_status` on the five reports (`None` = not recorded), `DeepPKProfile.response`. `step_status.py`: the derivation per step (classification, bioactivity, structure, annotate, mining), the sentence (`describe`), `status_line`, `rest_response`. `reporting.py`: `complete_step(step, status)`, `note_status`, `fail_step`; `cli.main` prints the `✗ ... failed` line for a step that raised. `consolidation/etl.py` + `mining.py`: BGC Mining's status inside the consolidation, with `asked_tools` (a keyword of `discover_bgcs`, reserved like `tools_before`). `classyfire.py`, `deeppk.py`: hash, size, `Server` header and service version of each answer, kept in the cache entry (an entry written before has no hash and says so). `server/`: `merge_step_reports` writes `metadata.step_status`; `Job.stage_status` (`set_stage_done(..., status)`, `fail_job` marks the stages it stopped in `failed`); the ClassyFire and NP-Classifier cards quote the first message the step recorded (T429's finding).
- **Web.** `types/bgc.ts`, `utils/stepStatus.ts` (the one reader), `components/common/StepStatusNote.tsx` (`StepStatusPanel` on the page of each step, `StepStatusChip` on each Progress stage card, `StageStatusLine` in the stage's panel), `completionHeading` takes `degradedSteps`.
- **Choices the card left open** (all in "What I chose" above): where it is recorded; `failed` = a required tool failed or no asked tool answered anything; `skipped` and opt-in-off are `not_requested`; the structure routing and reconciliation are the required tools; the A-domain predictors are not a tool of the status; exit codes unchanged, BGC Annotate keeps its exit 1.
- **Existing tests changed.** Two stand-in reports got `step_status=None` (`SimpleNamespace` in `tests/test_chemical_structure*.py`, one helper in `tests/test_pipeline_runner.py`); `test_chemical_structure_paras.py::test_without_paras_the_report_has_no_trace_of_it` now scans the report without its `step_status` (which names PARAS as `not_requested`); `test_deeppk.py` pins the job's new `response_sha256`; seven web tests that pinned source text were updated (`ReportMetadata`, `JobState`, `completionHeading`, the stage button's screen-reader words, the dashboard's import).

**Verified live** (the Af293 tree of the audit copied to scratch: 53 BGCs, 4 SMILES; the branch's code asserted at every run; a real `funsuite consolidate --skip-mibig-blast --skip-bigscape`, `bgc-annotate --annotators antismash_harvest,context_ingest`, `chemical-structure --skip-bgc-map` in `funsuite-raichu`, `chemical-classification --skip-bgc-mac` with ClassyFire's real server, `bioactivity-properties` with and without `--deeppk` pointed at `127.0.0.1:9`, `merge-reports`):

| Step | Level | Why |
| :--- | :--- | :--- |
| BGC Mining | complete | antiSMASH, FunBGCeX, f-BGM, ICSBGC, starfish answered; the MIBiG search and BiG-SCAPE not requested (skipped) |
| BGC Annotate | complete | the two annotators and reconciliation answered, the other 13 not requested |
| Chemical Structure | **degraded** | the RiPP precursor hunter answered 0 of 2 BGCs (the `ripp-hunter` warnings the step already recorded: no antiSMASH region GenBank overlaps the span); structure routing 53 of 53, RAIChU 4 of 4 |
| Chemical Classification | **degraded** | **ClassyFire answered 0 of 4 BGCs** (audit C19; the four recorded reasons, see T462), NP-Classifier 4 of 4; BGC-MAC and CHAMOIS not requested. The step used to end with its plain success line |
| Bioactivity & Properties | complete; **degraded** with Deep-PK down | PIKAChU and ADMET-AI 4 of 4; Deep-PK answered 0 of 4 (connection refused), exit 0 |

The same tree with `--skip-ripp`, `--skip-classyfire` and no Deep-PK is `complete` in all five steps (a second tree). The old reports of that tree (written 2026-10-22, no `step_status`) merge with no failure and no `metadata.step_status`; the web says "not recorded". Exit codes: 0 in every run above. `merge-reports` puts the five levels in `metadata.step_status`. A web job record built through the real `JobManager` and the runner's own card functions carries `stage_status` and the ClassyFire card now reads `All 4 SMILES unclassified or failed at <hosts>. Recorded: ClassyFire gave no usable answer ...`. **Rendered** in headless Chrome 156 at 1280 and 390 px, light and dark (48 page states: the Progress page and the five step pages of a degraded and of a complete tree): the chips and statements read as expected, no sideways page scroll, no text under 12.3 px in the new components, no inflated mobile viewport. The Progress page of the degraded job heads its banner "Execution Finished, 2 tools failed, 3 steps degraded" (the two failed cards are ClassyFire and Deep-PK).

**REST hash, checked live.** One entity GET each of the Fiehn mirror and the Wishart origin for aspirin: the origin sent an `ETag` equal to the first 32 hexadecimal digits of the SHA-256 of the body (`fa39c466...`), so the hash is of the body as received. Neither server sends a version in a header (`Server: waitress`, `Server: nginx`); ClassyFire states `classification_version` `2.1` in the entity, which is the recorded `service_version`; Deep-PK states none (`null`). No answer was received in the live classification run (every lookup failed), so a real hashed answer is unit-tested with the scripted transports only.

**Found and not done.** (1) T462: the mirror answers the flat entity for a stereo key and the client refuses it. (2) The progress lines `Step 3 Complete: ...` / `Step 4 Complete: ...` of the CLI keep their old numbers (tests and docs pin them); the new end line carries the right ones. (3) The Chemical Structure A-domain predictors are not a tool of the status (a locus with no A domain has nothing to call), so a predictor failing on an A domain shows in the per-cluster states of decision 52 and not in the level. (4) The step statement in the completion dialog ("Steps finished: ...") does not say a step's level; the heading does. (5) T455 will make BGC-MAC opt-in: the status already reads `skipped (...)` as not requested, so it needs no change, but the `bgc_mac_error` wording T455 chooses should keep the `skipped (` prefix.
