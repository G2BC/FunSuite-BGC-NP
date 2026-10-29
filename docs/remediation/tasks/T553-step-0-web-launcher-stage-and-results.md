# T553 · Web: the opt-in launcher box, the Step 0 stage, upload checks and the results card

**Status:** todo (waits for T542 D2)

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

*Written by the session that runs this card.*
