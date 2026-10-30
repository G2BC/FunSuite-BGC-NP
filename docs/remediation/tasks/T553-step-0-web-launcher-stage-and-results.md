# T553 · Web: the opt-in launcher box, the Step 0 stage, upload checks and the results card

**Status:** done (branch t553-step0-web; the launcher box, the Step 0 stage and the results page were checked in headless Chrome on a real job and a real result; `combined` is refused with its reason until T559; a live NCBI fetch, Tiberius and the host-file upload from the web were not run, see Outcome)

**Feature:** Step 0 · Gene Prediction · lane Web

Web (Python server + React) · effort L · depends on: T542 (D2 = A), T547, T552 · AGENTS.md frontend rules; CLAUDE.md "Gotchas" (server)

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, the spec sections it names and the files under
**Files**. Board protocol as for every card: one task = one branch = one commit in its own worktree; never touch the main checkout,
`~/funsuite-demo/`, `third_party/` or port 8080; no download or configuration at run time (`funsuite setup` does all of it); a missing
binary, package, weight or database is a loud pre-flight failure, never a silent fallback; an upstream value carries
`method: upstream:<tool>@<version>`, a FunSuite rule `method: funsuite-heuristic:<name>`; every number lives in
`TOOL_DEFAULTS["gene_prediction"]`, and a change bumps the Step 0 policy version; reports written before the card load unchanged; a card
lists about ten files, and if the work grows beyond that, split it; set this file's `**Status:**` line. Anything this card marks
*unverified* is checked against the named upstream source at the pinned release before it is coded, never guessed.

## Why this card exists

Starship users are expected to submit single sequences through the web. Step 0 must stay off unless its box is ticked
(decision 15 pattern), tell the user why an upload is refused, and show what it predicted. It must never show mock data
(AGENTS.md).

## Task

1. **Server:**
   - `server/pipeline_runner.py` runs `funsuite gene-prediction` as a subprocess before Step 1 when the job asks for it,
     under the job's `ProcessStop` (cancel and timeout, T305), and passes the annotated GenBank to Step 1;
   - the server needs outbound HTTPS to NCBI for T564/T566; without it, Step 0 runs as `offline`, and the results say so;
   - `server/job_manager.PIPELINE_STAGES` gets a `gene_prediction` stage (badge "Step 0"), `not_requested` when unticked;
   - the job record stores the request.
2. **Uploads.** The allow-list accepts a single-record FASTA only for a job that asks for Step 0.
   - The guard runs when the job starts and fails it with the guard's message.
   - Keep `check_file`, the body caps, `upload_file_name` and the Host/Origin guard.
   - The launcher shows the current limit, read from the server, never hard-coded.
3. **Launcher.** An unchecked box "Step 0 · Gene Prediction (opt-in)", with a help text: one sequence per file, up to the
   limit, intact protein-coding genes only. Host-genome models are fetched from NCBI at run time (T564). The results show
   the host found, and the box has an optional upload of a host-model file as an override. The web passes no thresholds (decision 21), so it always runs `combined`, whose runtime and memory
   (T543 decided) the help text states.
4. **Results:** a Step 0 card on the results page with:
   - status, strategy and members run, predictor versions, gene count and the curation summary (T565);
   - a table of rejected models by reason;
   - downloads of the annotated GenBank, GFF3 and FAA through the results endpoint's allow-list;
   - truthful empty states.
5. **Tests:** the frontend guidelines (button types, `th scope`, labels, focus rings, dual-theme contrast, typography floor)
   and a `dataIngestion` update. Run the app once and say what was verified by rendering.

## Files

`src/funsuite_bgc_np/server/pipeline_runner.py` · `src/funsuite_bgc_np/server/job_manager.py` · `src/funsuite_bgc_np/server/app.py` ·
`web/src/` launcher component · `web/src/` results card component · `web/src/types/bgc.ts` · `web/src/tests/frontendGuidelines.test.mjs` ·
`web/src/tests/dataIngestion.test.mjs` · `tests/test_server_gene_prediction.py` · `docs/gene_prediction.md`

## Verify

```bash
python -m pytest tests/test_server_gene_prediction.py -q
npm --prefix web test
npm --prefix web run build
funsuite view --host 127.0.0.1 --port 8080 --no-browser
```

## Acceptance

- An unticked job runs exactly as before (test of the stage list).
- A ticked job with a 2-record FASTA fails with the guard's message.
- The frontend tests pass.
- The Outcome says whether the card was checked in a browser.

Commit: `feat(web): opt-in Step 0 gene prediction in the launcher, stages and results (T553)`

## Outcome

**Built.** Spec: `docs/gene_prediction.md` §9.

- **Server.** A ticked job runs `funsuite gene-prediction`, the CLI's own command, as a subprocess of the server's interpreter before BGC Mining, under the
  job's stop switch (`server/gene_prediction_job.py`, `server/pipeline_runner.py`); the guard runs in process first and its refusal is the job's error;
  BGC Mining then reads Step 0's GenBank by name (T552's hand-off). `POST /api/pipeline/start` takes `gene_prediction` (a JSON boolean, off unless sent),
  `gene_prediction_strategy` and `gene_prediction_host_models` (`ncbi`, `offline`, `file`, `none`); `GET /api/pipeline/gene-prediction` tells the launcher what
  can run; `POST /api/upload-host-models` stores one GFF3 for a staged genome (extension allow-list, 256 MiB, stored by the server, no path in a request);
  `GET /api/results/gene-prediction-files` lists and sends the five files by role (allow-list, inside `gene_prediction/`). `PIPELINE_STAGES` gains Step 0 first
  (`optIn`), the job record `gene_prediction` and `requested_stages`, `metadata.parameters.gene_prediction`, `GenePredictionSummary` grows (`consolidation/models.py`,
  dictionary §14.R-§14.Z, `web/src/types/bgc.ts`).
- **Web.** The launcher's unticked box with the strategy, the host-model choice and the network note; the Progress page's Step 0 stage ("Not requested" for a job
  that did not tick it); the page `#/gene-prediction` and a strip tab only for a dataset that holds a record; the files as downloads. One reader,
  `utils/genePrediction.ts`; no empty component (T429's rule).
- **`combined` in a web job today.** Refused with the reason (400): a job that ticks the box with no strategy, or names `combined`, is told which strategies can
  run (`geneml`, `tiberius`). The launcher lists only those, offered as "for tests and comparison". The web never runs one predictor in the place of the strategy
  asked for. When T559 lands, `combined` becomes the default there and nothing else changes.
- **The network note (U14)**, in the launcher, on the Progress card and on the results page, equal to `gene_prediction_job.NETWORK_NOTE` (a test compares them; the
  text is in the guide §9.4).
- **Tests.** `tests/test_server_gene_prediction.py` (72), `web/src/tests/genePrediction*.test.mjs`, the T553 block of `frontendGuidelines.test.mjs` and the
  updated `steps`, `completionSummary` and `dataIngestion` tests, with mutants; the fixtures are real records of the runs below (paths scrubbed).

**Checked in a browser** (headless Chrome 155, not port 8080): a real web job on the Starship `SSB000004.1.gbk` (19,953 bp; geneML in a scratch env; the host
genome replayed offline from a cache a CLI run had filled) completed all six stages in about 70 s and BGC Mining read Step 0's output; the same sample with the box
unticked ran as before (Step 0's cards `bypassed`, no Gene Prediction record). The results page and the launcher at 1280, 390 and 320 px, light and dark: no
sideways page scroll (the tables scroll inside labelled regions) and no console error.

**Not verified.** `combined` itself (T559); a live NCBI fetch from a web job (the job ran the offline replay of a cache filled by a CLI run); the host-model file
upload through a whole job; Tiberius through the web; a cancel of a running Step 0 live (a unit test stops the command); the guard's refusal in the UI of a
real too-large genome (unit-tested); Linux and browsers other than Chrome.

**New cards:** none (T582 stays reserved).
