# T95 · Deep-PK opt-in everywhere: CLI and Snakemake defaults, the web runner's stage card and the `deeppk` block in the Step 4 views

Phase 4 · effort L · depends on: T91 (Deep-PK REST adapter, CLI and Snakemake) · spec: split from T91 on 2026-09-28 (the T91 card deferred the web runner and its stage card to stay within budget); decision 15 of 2026-09-29 widened it to the CLI and Snakemake defaults

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, and the files listed under **Files**. Do not read the audit report or other task files.

## Decision (user, 2026-09-29)

**Deep-PK is optional and opt-in everywhere** (board decision 15, "opt-in everywhere"), which answers the question this card used to ask (does a web job send the SMILES by default): it does not, and neither does the CLI or Snakemake. Nothing is sent to the Deep-PK server (University of Queensland, which keeps submitted molecules 7 days) unless the user asks for it:
- **Web:** a launcher checkbox, **unchecked by default**, with a readiness status like the icsbgc toggle of T71.
- **CLI:** off by default; `funsuite bioactivity --deeppk` turns it on.
- **Snakemake:** `deeppk.enabled: false` in `config/config.yaml` (it is `true` since T91), and the `onstart` gate includes `deeppk` only when it is enabled.

This card therefore changes the CLI and Snakemake defaults as well, with docs, tests and the data-contract note, besides the web scope below.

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
- Where the T91 defaults live today, all of which flip to "off": `funsuite bioactivity` runs Deep-PK unless `--skip-deeppk` (`cli.py`, the parser at about line 1572 and the command at about 2857), `Step4BioactivityPropertiesPredictor(skip_deeppk=False)` and `predict_bioactivity(skip_deeppk=False)` (`prediction.py`), `required_tools_for_step(4, skip_deeppk=...)` and the setup plan (`setup_tools.py`), `deeppk.enabled: true` in `config/config.yaml`, the `enabled` handling of `workflow/scripts/adapters/deeppk.py` (`DEEPPK_SKIP_FLAG`) and `strategies/bioactivity_strategies.py`, `run_bioactivity_prediction.py`'s `--skip-deeppk`, and the `onstart` gate of `workflow/Snakefile` (`config.get("deeppk", {}).get("enabled", True)`).

## Task card

**T95 · Deep-PK opt-in: defaults, web runner stage card and Step 4 display** — L · depends T91 · runs after T100

**Part A: the defaults (CLI, library, Snakemake).** Files: `src/funsuite_bgc_np/cli.py`, `src/funsuite_bgc_np/prediction.py`, `src/funsuite_bgc_np/step4_bioactivity_properties.py`, `src/funsuite_bgc_np/setup_tools.py` (`required_tools_for_step`), `config/config.yaml` + `.tests/integration/config/config.yaml` + `config/README.md`, `workflow/Snakefile` (the `onstart` gate), `workflow/scripts/adapters/deeppk.py`, `workflow/scripts/strategies/bioactivity_strategies.py`, `workflow/scripts/run_bioactivity_prediction.py`, `tests/test_deeppk.py`, `tests/test_step4.py`, `tests/test_tools.py`, `tests/test_workflow_patterns.py`, `README.md`, `docs/step_04_bioactivity_and_properties.md`, `docs/data_dictionary.md` §9.
- `funsuite bioactivity` runs Deep-PK only with `--deeppk` (the `--deeppk-*` options keep their meaning and are honoured only then). The library keeps one boolean with the same off default (rename `skip_deeppk` to a positive `deeppk`, so the call sites that pass nothing get "off", and the ones that want it pass `deeppk=True`).
- **`--skip-deeppk` is removed, not kept as a no-op.** Removal is the simpler of the two: a no-op flag would leave two spellings of one thing and an unresolvable `--skip-deeppk --deeppk` pair, while dropping it changes nothing for anyone (off was already reachable by not asking) and touches one flag, one adapter constant (`DEEPPK_SKIP_FLAG`) and the rule script. An old command line fails loudly: a hidden `--skip-deeppk` argument calls `parser.error(...)` naming `--deeppk` as the way to switch it on, so nobody reads a silent change of behaviour.
- Snakemake: `deeppk.enabled: false` in `config/config.yaml` (the integration config already sets it), `enabled: true` becomes `--deeppk` in the adapter and the strategy, and the `onstart` gate includes `deeppk` only when `deeppk.enabled` is true (the default read becomes `False`). `config/README.md` and the config comment say nothing is sent unless it is enabled.
- `funsuite setup` still installs what Deep-PK needs (`SetupStep("deeppk")`: an offline health check and the cache directory; the rdkit it needs is in the root env). Opt-in governs running, never installing (`AGENTS.md`: nothing is configured at run time).
- **Truthful reports.** A Step 4 report where Deep-PK did not run says so: `metadata.deeppk` keeps `enabled: false` with a `reason` that reads "not requested (opt-in: `--deeppk` / `deeppk.enabled: true`); no SMILES was sent" instead of the old "skipped (--skip-deeppk ...)", every `deeppk` block stays `null`, and no view or count treats it as missing data (see the views below). If the meaning or shape of a field changes, change `models.py`, `web/src/types/bgc.ts` and `docs/data_dictionary.md` together and update `web/src/tests/dataIngestion.test.mjs`.
- **Privacy statement** in every doc the card touches (`README.md`, `config/README.md`, `docs/step_04_bioactivity_and_properties.md`, the `--deeppk` help, the launcher checkbox label, the About card): Deep-PK sends the unique predicted SMILES to the University of Queensland server (`biosig.lab.uq.edu.au/deeppk`), which keeps submitted molecules for 7 days; nothing is sent unless the user asks.

**Part B: the web.** Files: `src/funsuite_bgc_np/server/pipeline_runner.py` (drop the forced `skip_deeppk=True`; run Deep-PK only when the launcher checkbox is ticked; `_report_deeppk_status` like `_report_admet_ai_status`: `bypassed` when skipped or no SMILES, `failed` with the message on `DeepPKError`, which also fails the job, `completed` with "N of M SMILES, K cached, job <id> in S s"), `src/funsuite_bgc_np/server/job_manager.py` (a `deeppk` card in Step 4), `src/funsuite_bgc_np/server/app.py` (the launcher boolean, `deeppk`, default `false`, validated like `icsbgc_skip_cassis`: anything but a JSON boolean is a 400; `GET /api/tools/availability` gains a `deeppk` readiness entry from the offline `check_tool_health("deeppk")`), the launcher page (`web/src/pages/HomePage.tsx`, `web/src/services/api.ts`: a checkbox, unchecked by default, labelled with the privacy statement above and showing the readiness status like the icsbgc toggle of T71, blocking the start when it is ticked and not ready) and `web/src/pages/ProgressPage.tsx` (the card, `bypassed` "not requested" when the box is unticked), the Step 4 inspector component that shows the ADMET-AI profile (a Deep-PK table: endpoints grouped by category with prediction, probability and interpretation shown as text with its HTML line breaks turned into spaces, the `method` label and job id; a dual-theme empty state when `deeppk` is `null`, naming `metadata.deeppk_error` when present), `web/src/pages/AboutPipelinePage.tsx` (a Deep-PK tool card with the citation), `tests/test_server.py` + `tests/test_pipeline_runner.py`, `web/src/tests/frontendGuidelines.test.mjs`.
Do:
- Show Deep-PK values beside ADMET-AI's, never merged: same-named properties (BBB, hERG, logP, solubility) keep both producers' labels.
- No value is ever invented for display: a `null` block is an empty state, a regression endpoint has no probability cell value.
- The empty state distinguishes "not requested" (the default: the report's `metadata.deeppk.enabled` is `false`) from "requested and failed" (`metadata.deeppk_error`) and from "no SMILES for this BGC", and names how to switch it on (the launcher checkbox; `--deeppk`). A sample from the CLI or Snakemake without Deep-PK opens in the web with those states, not blanks. Update `tests/test_server.py` (the `"deeppk" not in job.tools` guard now holds only while the box is unticked) and `tests/test_pipeline_runner.py` (Step 4 is constructed with Deep-PK off by default and on when requested).
Verify:

```bash
conda activate funsuite-bgc-np
python -m pytest tests/test_server.py tests/test_pipeline_runner.py tests/test_deeppk.py tests/test_step4.py tests/test_tools.py tests/test_workflow_patterns.py -q
python -m pytest -m "not integration" -q
ruff check src workflow tests
snakefmt --check workflow Snakefile
snakemake -n --configfile .tests/integration/config/config.yaml
npm --prefix web test && npm --prefix web run build
S="$(mktemp -d)" && cp -R results/GCA_014839625.1 "$S/"       # a copy: the runs below write into the sample directory
funsuite bioactivity "$S/GCA_014839625.1" --log-dir "$S/logs" --skip-deeppk   # exits 2 with a message naming --deeppk
funsuite bioactivity "$S/GCA_014839625.1" --log-dir "$S/logs"                 # off: metadata.deeppk.enabled false, no request made
funsuite bioactivity "$S/GCA_014839625.1" --log-dir "$S/logs" --deeppk        # on: the T91 behaviour (sends the SMILES to the UQ server)
```

Also a headless-Chrome render (light and dark) of the Step 4 view on a real Step 4 output with and without a `deeppk` block (e.g. `funsuite bioactivity` on a copy of GCA_014839625.1, as in T91), the launcher with the checkbox unticked (default) and ticked, and one web job with it on and one with it off (say so if the frontend was only built and tested, since the frontend tests are static source scans).
Done when: Deep-PK runs only when asked on the CLI, in Snakemake and from the web launcher, a web job with the box ticked reports what happened on its card, the Step 4 views show the Deep-PK block with its provenance or a truthful empty state, and no doc or default still describes it as on by default.
Commit: `feat(step4): make Deep-PK opt-in on the CLI, Snakemake and web; show its stage card and results`

## Reporting

End with: the `Verify` output (honest, including failures), the docs you updated, the Conventional Commits message, and the status update in `docs/remediation/README.md`.
