# T433 · Bioactivity & Properties: a Deep-PK failure is recorded per BGC and does not stop the step

**Status:** done (branch `t433-deeppk-failure-does-not-stop-the-step`, <this commit>; `python -m pytest -m "not integration" -q` 5641 passed, `ruff check src workflow tests` 0, `npm --prefix web test` 1541 tests / 1523 pass / 0 fail / 18 skipped (base 1537), `npm --prefix web run build` green, `snakemake -n` clean (no workflow file changed); live, base `origin/main` `70d5d58a` against the branch: the web runner's real Bioactivity & Properties step with Deep-PK requested and its endpoint a closed local port (nothing leaves the machine) failed the job on the base and completes it on the branch with the report, the ADMET-AI and PIKAChU values and `deeppk_error` per BGC; the CLI exits 1 / 0; the Snakemake rule's strategy raises / succeeds; the web renders `Deep-PK: Failed` with the reason; not run: a real Snakemake run with `--use-conda`, a job started through `POST /api/pipeline/start`, the real Deep-PK service, Firefox / Safari)

**Feature:** Bioactivity & Properties (Step 5)

Backend, web launcher text · effort S · depends on: nothing (built on `origin/main` `70d5d58a`; the web side needs nothing from T430, T431 or T432) · decision 53

## Why this card exists

T429 (board decision 52) made the web say which tool could not run. While testing it found a case the web could not say, because
the producer wrote nothing. Its own words, from the "Found and not done" list of the card:

> (2) The web job's Bioactivity & Properties step stops when Deep-PK is unreachable (`DeepPKError` stops the step), so a results tree has no
> Bioactivity & Properties report then and the page says the step has no results without the reason; the reason is in the job and its log only.

What that meant, read in the code of `origin/main`: with the opt-in Deep-PK box ticked and the service down, `DeepPKClient.predict_many`
raised `DeepPKUnavailableError` out of `BioactivityPropertiesPredictor.process_sample` **before** the step wrote its JSON and TSV. The web runner
caught it, marked the Deep-PK card `failed` and re-raised, so the job failed, the PIKAChU and ADMET-AI cards were left `Stopped: the job failed
while this tool was running`, and the ADMET-AI profile and the PIKAChU molecular weight, already computed, were thrown away with it. Chemical
Classification does the opposite when ClassyFire cannot answer: it records the reason per BGC, writes its report and the job goes on.

## Decided (decision 53, 2026-10-23, as recommended; the orchestrator's wording)

1. A Deep-PK failure (service unreachable, an HTTP error that persists, a job past its deadline, a refused batch, an answer of an unknown
   shape) is recorded per BGC in the record's existing field `metadata.deeppk_error`; the web shows its reason (decision 52,
   `web/src/utils/deeppk.ts` read through `toolStates.ts`).
2. The step still writes its report with the ADMET-AI and PIKAChU values, as Chemical Classification does when ClassyFire cannot answer.
3. The tool card says `failed` with the recorded reason. The job does not fail because of Deep-PK alone.
4. Check and keep consistent every path: the CLI, Snakemake and the web runner; if the CLI already continued, say so and fix only the web.
5. If an opt-in tool's failure ever fails a command on purpose elsewhere in the package, compare and say why Deep-PK now differs (the user's decision).

## What the code did, per path (read before changing)

| Path | Before | Why |
| :--- | :--- | :--- |
| CLI `funsuite bioactivity-properties --deeppk` | exit 1, `Step 4 aborted: ...`, no report | `process_sample` raised; `cli.py` caught `(AdmetAiError, DeepPKError)` |
| Snakemake rule `bioactivity_properties` | the rule failed, no `bioactivity_properties.json` | its strategy runs the same `funsuite bioactivity-properties --deeppk`, whose exit status was 1 |
| Web runner | card `failed`, job `failed`, no report | `except DeepPKError: update_tool_status(..., "failed"); raise` around the same `process_sample` |
| `funsuite deeppk` (standalone) | exit 1 | its only work is Deep-PK; nothing else to write |

So the CLI did **not** already continue: all three paths stopped for one reason, `process_sample` raising. One fix in the shared code
covers the three; the runner's `except` is removed and its card reads the recorded error instead.

## Task

1. `deeppk.py`: `DeepPKClient.predict_many(..., record_service_errors=False)`. With `True` a `DeepPKError` that is not a per-molecule refusal
   is kept in `DeepPKClient.service_error`; every molecule of the job that has no answer yet becomes a failure `{stage, smiles, message, job_id}`
   with the error's own message; the answers already held (the cache, an earlier job, the molecules the one-at-a-time pass had answered) are
   kept; the jobs after it are not submitted and each of their molecules is a failure `not submitted: the service failed earlier in this run:
   ...`; the spellings of one molecule get the failure like they get an answer. The body of a job moved to `_run_chunk` unchanged. The default
   stays `False`: `funsuite deeppk` still stops on an unreachable service.
2. `bioactivity_properties.py`: `process_sample` passes `record_service_errors=True`, writes `metadata.deeppk.error` once for the run and logs a
   WARNING; each record's `metadata.deeppk_error` (an existing field) holds the message through the code that already wrote it for a refused
   molecule. No model, type or TSV column changes.
3. `cli.py`: the `bioactivity-properties` summary says `DEEP-PK FAILED ... (each record's metadata.deeppk_error): <message>`; the command exits
   0; `DeepPKError` is no longer in its `except`.
4. `server/pipeline_runner.py`: the `except DeepPKError` is gone; `_report_deeppk_status` sets the card `failed` with the recorded message
   (`"N of M SMILES predicted by Deep-PK (K cached) before it failed: <message>"` when some answers were held), attaching the report. The
   PIKAChU and ADMET-AI cards complete and the job completes (its completion summary counts a failed card, T415).
5. `HomePage.tsx`: the launcher's note under the ticked box said "If the service cannot be reached the job fails at that step". It now says the
   Deep-PK card says it failed and why and the step still reports ADMET-AI and PIKAChU. The one web change; the state words and reasons were T429's.
6. Tests: `tests/test_deeppk.py` (7 client tests, the Step 4 test and the CLI test turned from "stops, no report" into "recorded, report written, exit 0"),
   `tests/test_bioactivity_properties.py` (ADMET-AI and PIKAChU values beside the failure; a run that did not ask has no `error`),
   `tests/test_pipeline_runner.py` (card `failed`, job `completed`, no warning, the merged dataset holds the values; the partial-answers wording), and
   `web/src/tests/deeppkFailure.test.mjs` (the launcher sentence equals what the server does, with mutants).
7. Documentation: `docs/bioactivity_properties.md`, `docs/data_dictionary.md` (`metadata.deeppk.error`, `deeppk_error`), `README.md`,
   `config/README.md`, `config/config.yaml` (comment), and the docstrings of `deeppk.py`, `bioactivity_properties.py`, `prediction.py`.

Verify:

```bash
cd /path/to/worktree
PYTHONPATH=$PWD/src python -m pytest -m "not integration" -q
ruff check src workflow tests
npm --prefix web ci && npm --prefix web test && npm --prefix web run build
# a real failure, local (nothing leaves the machine): Deep-PK pointed at a closed port
funsuite bioactivity-properties results/<sample> --deeppk --deeppk-endpoint http://127.0.0.1:9/deeppk/api/predict --deeppk-retries 1 --log-dir /tmp/t433-logs
echo "exit $?"   # 0; the last line says DEEP-PK FAILED; bioactivity_properties/bioactivity_properties.json holds the ADMET-AI values and metadata.deeppk_error
```

Commit: `fix(bioactivity): record a Deep-PK failure per BGC and still write the Bioactivity & Properties report`

## Outcome

**Scope.** One shared code path was the cause (`BioactivityPropertiesPredictor.process_sample` raising), so the one fix covers the CLI, Snakemake and the
web runner; the only web source change is the launcher's note, which promised the opposite. Nothing in `models.py`, `bgc.ts` or the TSV changed:
`metadata.deeppk_error` already existed and T429's `deeppk.ts` -> `toolStates.ts` already reads it. The one new report key is
`metadata.deeppk.error` (free-form report metadata, documented in `docs/data_dictionary.md`).

**Verified live (base `origin/main` `70d5d58a` against the branch; nothing contacted the Deep-PK service).** A copy of T429's cached five-step tree of
`NC_007199.1` (9 BGCs, one Assembled with a SMILES, BGC_008); Deep-PK pointed at `http://127.0.0.1:9` (connection refused), through the real
`DeepPKClient` and the real stdlib transport, with the cache not read.

| Path | Base | Branch |
| :--- | :--- | :--- |
| Web runner (`run_pipeline_worker`, the real Bioactivity & Properties step: pre-flight, PIKAChU, `admet_predict` in `funsuite-admet-ai`, the real client; BGC Mining, BGC Annotate, Chemical Structure and Chemical Classification replaced by copies of the cached reports) | job `failed` with the Deep-PK message, no report, PIKAChU and ADMET-AI cards `Stopped: the job failed while this tool was running` | job `completed`, `bioactivity_properties.json` and TSV written, cards pikachu `completed`, admet_ai `completed`, deeppk `failed` with the recorded message; BGC_008 `molecular_weight` 399.45, `qed` 0.4752, `deeppk: null`, `deeppk_error` set; the merged dataset holds them |
| CLI `funsuite bioactivity-properties --deeppk --deeppk-endpoint http://127.0.0.1:9/... --deeppk-retries 1` | exit 1, `Step 4 aborted`, no report | exit 0, report written, summary ends `DEEP-PK FAILED ... (each record's metadata.deeppk_error): <message>` |
| Snakemake rule (`EnsembleBioactivityStrategy.predict_bioactivity` with `deeppk: {enabled: true, endpoint: ..., max_retries: 1}`: the command and exit-status check the rule's script runs) | `CalledProcessError`, no report | returns both paths, report holds `metadata.deeppk.error` |
| Web view (`funsuite view` on a copy of the branch tree, headless Chrome 155, 1280 and 390 px, light and dark) | not rendered (no report) | the page row and the BGC_008 tab say `Deep-PK: Failed` with the message beside the ADMET-AI values (MW 399.4, LogP -0.28, TPSA 132.2, QED 0.48), no sideways scroll |

The job's two warnings in the branch run are the copied tree's (Chemical Structure's report records drawings under another tree's path, refused by
the T248 rule), not Deep-PK's.

**Comparison asked for by decision 53 (an opt-in tool whose failure stops its command).** Read in the code, not changed:
- CHAMOIS (Chemical Classification, opt-in) records `CHAMOIS run failed: ...` as a warning and the step goes on; its card is `failed`. Deep-PK now does the same.
- ClassyFire and NP-Classifier (not opt-in) record per BGC and go on.
- PARAS (Chemical Structure `--paras`, opt-in, T243) is the one that stops: `ParasRunner.prepare` raises `ParasDriverError` for a driver crash, refusal or a
  protein it was not asked about, and `process_sample` does not catch it, so `funsuite chemical-structure --paras` and the web job stop. I found no
  document that records this as a decision; it follows from `prepare` raising. It differs from Deep-PK in what is at stake: PARAS is a local tool in a pinned
  environment that the pre-flight verifies (a crash is a broken installation, not a service outage), and its calls become the headline substrate of an A
  domain no other predictor called, so a Chemical Structure report without them is a different structure than the one the person asked for; Deep-PK is an
  external service whose reachability the offline pre-flight cannot know, its values sit beside the others and no later step reads them. Whether PARAS
  should also record and go on is the user's call; no card was written for it.
- `funsuite deeppk` (standalone) still exits 1 on an unreachable service: it has nothing else to write.

**Not verified.** A real `snakemake --use-conda` run of the rule (its strategy was run, its conda env was not built), a job started through `POST
/api/pipeline/start` with a Step 1 (the earlier steps were replaced by copies of real reports), the Progress page's card and completion dialog for this job
(the card JSON was read from the job manager; the dialog's counting of a failed card is T415's unit-tested helper), the real Deep-PK service (a 5xx, a
timeout, a refused batch were exercised by unit tests with the recorded fixtures' transport, not live), a sample with more than 2,000 SMILES (the "jobs after
the failed one are not submitted" rule is unit-tested with a chunk size of 1), Firefox and Safari.
