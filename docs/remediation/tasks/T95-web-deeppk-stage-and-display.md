# T95 · Web: Deep-PK stage card in the runner and the `deeppk` block in the Step 4 views

Phase 4 · effort M · depends on: T91 (Deep-PK REST adapter, CLI and Snakemake) · spec: split from T91 on 2026-09-28 (the T91 card deferred the web runner and its stage card to stay within budget)

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, and the files listed under **Files**. Do not read the audit report or other task files.

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, and the files the card lists. Do **not** read the audit report, its journals, or other task files. If the card says "spec: C1.3", the task file already embeds that paragraph.
2. Budget: one task = one branch = one commit. A card lists at most ~10 files; if the work grows beyond that, stop, split the remainder into a new card in `docs/remediation/tasks/`, and commit what is done and green.
3. Rules that apply to every card: never reimplement a wrapped tool's algorithm; a missing binary/package/weight is a loud preflight failure; any value not produced by upstream carries `method: funsuite-heuristic:<name>` (T01) or is `null`; anything marked *unverified* in the card is verified against the named upstream source (fetch it) before it is coded, never guessed; a wrapper that cannot run on this host is marked unverified in its docstring and README.
4. Every task ends with: its `Verify` commands run and their output reported honestly; docs touched in the card updated; the Conventional-Commits message printed (commit only when asked); the task's checkbox ticked in `docs/remediation/README.md`.
5. Statuses in `docs/remediation/README.md`: `todo` / `in-progress (branch)` / `done (commit)` / `blocked (why)`.

## Standing rules

never reimplement a wrapped tool's core algorithm; a missing binary/package/weight is a loud preflight failure, never a silent fallback; any value not produced by the upstream tool says so in its `method`/provenance field; a wrapper that cannot be exercised on this host is marked **unverified pending an environment where the real tool is present**. Efforts: S < 1 day, M 1–3 days, L 3–7 days, XL > 1 week.

## Background (state after T91, 2026-09-28)

- `src/funsuite_bgc_np/deeppk.py` (T91) calls the Deep-PK web service (Myung, de Sá & Ascher 2024, NAR, DOI 10.1093/nar/gkae254): one job over the unique Step 2 SMILES, polled every 30 s to a 30-minute deadline (a real job of 11 SMILES took 127.5 s), answers cached per canonical SMILES. `Step4BioactivityPropertiesPredictor(skip_deeppk=..., deeppk_client=...)` stores each answer in `BioactivityProperties.deeppk` (`DeepPKProfile`: `method`, `submitted_smiles`, `pred_type`, `job_id`, `retrieved_at`, `endpoints` of `DeepPKEndpointPrediction`: `category`, `name`, `task`, `prediction`, `probability`, `interpretation`), keeps per-molecule failures in `metadata.deeppk_error` / report `metadata.deeppk.failures`, and raises `DeepPKError` (unreachable service, job past its deadline, malformed answer). The contract is in `models.py`, `web/src/types/bgc.ts` and `docs/data_dictionary.md` §9.
- The web runner (`server/pipeline_runner.py`, Step 4 block) passes `required_tools_for_step(4, skip_deeppk=True)` to `_preflight` and builds `Step4BioactivityPropertiesPredictor(skip_deeppk=True)`: no SMILES leaves the machine from a web job, and every `deeppk` is `null`. `server/job_manager.py` has no `deeppk` card; `tests/test_server.py` keeps the guard `"deeppk" not in job.tools`; `tests/test_pipeline_runner.py` asserts the runner constructs Step 4 with `{"skip_deeppk": True}`.
- The frontend types the block but renders nothing from it; the About page's ADMET-AI note says Deep-PK runs in the CLI and Snakemake only.
- **Decision needed from the user before coding**: whether a web job calls Deep-PK by default (the CLI and Snakemake do, `deeppk.enabled: true`) or only when the launcher's toggle is set. Sending the predicted structures of a genome to a third-party server from a click is a privacy choice; the proposal is an opt-in launcher checkbox that states "the predicted SMILES are sent to the University of Queensland Deep-PK server (kept 7 days)".

## Task card

**T95 · Web runner Deep-PK stage and Step 4 display** — M · depends T91
Files: `src/funsuite_bgc_np/server/pipeline_runner.py` (drop the forced `skip_deeppk=True`; honour the launcher option; `_report_deeppk_status` like `_report_admet_ai_status`: `bypassed` when skipped or no SMILES, `failed` with the message on `DeepPKError`, which also fails the job, `completed` with "N of M SMILES, K cached, job <id> in S s"), `src/funsuite_bgc_np/server/job_manager.py` (a `deeppk` card in Step 4), `src/funsuite_bgc_np/server/app.py` (the launcher boolean, validated like `icsbgc_skip_cassis`: anything but a JSON boolean is a 400), the launcher page and `web/src/pages/ProgressPage.tsx` (the card), the Step 4 inspector component that shows the ADMET-AI profile (a Deep-PK table: endpoints grouped by category with prediction, probability and interpretation shown as text with its HTML line breaks turned into spaces, the `method` label and job id; a dual-theme empty state when `deeppk` is `null`, naming `metadata.deeppk_error` when present), `web/src/pages/AboutPipelinePage.tsx` (a Deep-PK tool card with the citation), `tests/test_server.py` + `tests/test_pipeline_runner.py`, `web/src/tests/frontendGuidelines.test.mjs`.
Do:
- Show Deep-PK values beside ADMET-AI's, never merged: same-named properties (BBB, hERG, logP, solubility) keep both producers' labels.
- No value is ever invented for display: a `null` block is an empty state, a regression endpoint has no probability cell value.
Verify: `python -m pytest tests/test_server.py tests/test_pipeline_runner.py tests/test_deeppk.py -q`; `python -m pytest -m "not integration" -q`; `npm --prefix web test`; `npm --prefix web run build`; a headless-Chrome render (light and dark) of the Step 4 view on a real Step 4 output with a `deeppk` block (e.g. `funsuite bioactivity` on a copy of GCA_014839625.1, as in T91); one web job with the toggle on and one with it off.
Done when: a web job can run Deep-PK (per the user's decision on the default), its card reports what happened, and the Step 4 views show the Deep-PK block with its provenance or a truthful empty state.
Commit: `feat(web): Deep-PK stage card and Step 4 display`

## Reporting

End with: the `Verify` output (honest, including failures), the docs you updated, the Conventional Commits message, and the status update in `docs/remediation/README.md`.
