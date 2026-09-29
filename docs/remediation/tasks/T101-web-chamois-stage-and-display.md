# T101 · CHAMOIS opt-in everywhere: CLI and Snakemake defaults, the web runner's stage card and the Step 3 views

Phase 3 · effort L · depends on: T51 · spec: — (split from T51); decision 15 of 2026-09-29 widened it to the CLI and Snakemake defaults

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, and the files listed under **Files**. Do not read the audit report or other task files.

## Decision (user, 2026-09-29)

**CHAMOIS is optional and opt-in everywhere** (board decision 15, "opt-in everywhere"), which answers the question this card used to ask (a launcher checkbox, or on by default as in the CLI and Snakemake): it is a checkbox, and the CLI and Snakemake are off by default too. CHAMOIS runs only when it is asked for:
- **Web:** a launcher checkbox, **unchecked by default**, with a readiness status like the icsbgc toggle of T71.
- **CLI:** off by default; `funsuite classify --chamois` turns it on (`funsuite chamois`, the standalone command, is already an explicit request and does not change).
- **Snakemake:** `step3.chamois.enabled: false` in `config/config.yaml` (it is `true` since T51), and the `onstart` gate includes `chamois` only when it is enabled.

This card therefore changes the CLI and Snakemake defaults as well, with docs, tests and the data-contract note, besides the web scope below.

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, and the files the card lists. Do **not** read the audit report, its journals, or other task files. If the card says "spec: C1.3", the task file already embeds that paragraph.
2. Budget: one task = one branch = one commit. A card lists at most ~10 files; if the work grows beyond that, stop, split the remainder into a new card in `docs/remediation/tasks/`, and commit what is done and green.
3. Rules that apply to every card: never reimplement a wrapped tool's algorithm; a missing binary/package/weight is a loud preflight failure; any value not produced by upstream carries `method: funsuite-heuristic:<name>` (T01) or is `null`; anything marked *unverified* in the card is verified against the named upstream source (fetch it) before it is coded, never guessed; a wrapper that cannot run on this host is marked unverified in its docstring and README.
4. Every task ends with: its `Verify` commands run and their output reported honestly; docs touched in the card updated; the Conventional-Commits message printed (commit only when asked); the task's checkbox ticked in `docs/remediation/README.md`.
5. Statuses in `docs/remediation/README.md`: `todo` / `in-progress (branch)` / `done (commit)` / `blocked (why)`.

## Standing rules

never reimplement a wrapped tool's core algorithm; a missing binary/package/weight is a loud preflight failure, never a silent fallback; any value not produced by the upstream tool says so in its `method`/provenance field; a wrapper that cannot be exercised on this host is marked **unverified pending an environment where the real tool is present**. Efforts: S < 1 day, M 1–3 days, L 3–7 days, XL > 1 week.

## Background (state after T51)

T51 (branch `t51-chamois-integration`) wired CHAMOIS into Step 3 for the CLI (`funsuite classify`, `funsuite chamois`) and Snakemake (the `step3_chemical_classification` rule, `step3.chamois.enabled`), in conda env `funsuite-chamois` reached through `FUNSUITE_CHAMOIS_ENV`, with a `chamois` block (`ChamoisPrediction`: `method`, `genbank_file`, `record_name`, `genes`, `information_content`, `probability_threshold`, `classes` = `[{chemont_id, name, probability}]`) in every `ChemicalClassification` and the run summary in the report's `metadata.chamois` / `chamois_classified` / `chamois_skipped` / `chamois_warnings`. The data contract is already typed in all three places (`models.py`, `web/src/types/bgc.ts`, `docs/data_dictionary.md`).

The web runner does not run it: `server/pipeline_runner.py` calls `Step3ChemicalClassifier().process_sample(..., skip_chamois=True)` and pre-flights `required_tools_for_step(3, skip_chamois=True)`, so every `chamois` block of a web job is `null`, and no web view shows the block of a CLI or Snakemake sample.

Where the T51 defaults live today, all of which flip to "off": `funsuite classify` runs CHAMOIS unless `--skip-chamois` (`cli.py`, the parser at about line 1514 and the command at about 2747), `Step3ChemicalClassifier.process_sample(skip_chamois=False)` (`step3_chemical_classifier.py`, with the "nothing runs" branch `skip_bgc_mac and skip_chamois`), `required_tools_for_step(3, skip_chamois=False)` (`setup_tools.py`), `step3.chamois.enabled: true` in `config/config.yaml`, `CHAMOIS_SKIP_FLAG` in `workflow/scripts/adapters/chamois.py`, `strategies/classification_strategies.py`, `run_chemical_classification.py`'s `--skip-chamois`, and the `onstart` gate of `workflow/Snakefile` (which drops `chamois` only when `enabled` is `False`).

## Task card

**T101 · CHAMOIS opt-in: defaults, web runner stage card and Step 3 view** — L · split from T51 · depends T51 · runs after T95 (the runner, launcher and progress page are the same files; T95 lays down the opt-in checkbox with its readiness status, which this card repeats)

**Part A: the defaults (CLI, library, Snakemake).** Files: `src/funsuite_bgc_np/cli.py`, `src/funsuite_bgc_np/step3_chemical_classifier.py`, `src/funsuite_bgc_np/setup_tools.py` (`required_tools_for_step`), `src/funsuite_bgc_np/chamois.py` (the message that names `--skip-chamois`), `config/config.yaml` + `.tests/integration/config/config.yaml` + `config/README.md`, `workflow/Snakefile` (the `onstart` gate), `workflow/scripts/adapters/chamois.py`, `workflow/scripts/strategies/classification_strategies.py`, `workflow/scripts/run_chemical_classification.py`, `tests/test_chamois.py`, `tests/test_step3.py`, `tests/test_tools.py`, `tests/test_workflow_patterns.py`, `README.md`, `docs/step_03_chemical_classification.md`, `docs/data_dictionary.md`.
- `funsuite classify` runs CHAMOIS only with `--chamois`. The library keeps one boolean with the same off default (rename `skip_chamois` to a positive `chamois`, so the call sites that pass nothing get "off" and the ones that want it pass `chamois=True`).
- **`--skip-chamois` is removed, not kept as a no-op.** Removal is the simpler of the two: a no-op flag would leave two spellings of one thing and an unresolvable `--skip-chamois --chamois` pair, while dropping it changes nothing for anyone (off was already reachable by not asking) and touches one flag, one adapter constant (`CHAMOIS_SKIP_FLAG`) and the rule script. An old command line fails loudly: a hidden `--skip-chamois` argument calls `parser.error(...)` naming `--chamois` as the way to switch it on.
- Snakemake: `step3.chamois.enabled: false` in `config/config.yaml`, `enabled: true` becomes `--chamois` in the adapter and the strategy, and the `onstart` gate includes `chamois` in Step 3's composite `classify` gate only when `step3.chamois.enabled` is true (the default read becomes `False`); `config/README.md` and the config comment say CHAMOIS is off unless enabled.
- `funsuite setup` still installs the `funsuite-chamois` env (`SetupStep("chamois")`, `--tools chamois`) and reports it; opt-in governs running, never installing (`AGENTS.md`: nothing is configured at run time). Check that `funsuite setup --check-only --tools chamois` and the composite `classify` health check still read right with CHAMOIS off.
- **Truthful reports.** A Step 3 report where CHAMOIS did not run says so: the report's `metadata.chamois_skipped` is `true` and states it as "not requested (opt-in: `--chamois` / `step3.chamois.enabled: true`)" instead of "skipped (--skip-chamois)", every `chamois` block stays `null`, and no view or count treats that as missing data (see the views below). If the meaning or shape of a field changes, change `models.py`, `web/src/types/bgc.ts` and `docs/data_dictionary.md` together and update `web/src/tests/dataIngestion.test.mjs`.
- **One CHAMOIS call per region file, not per BGC (found in T51, T102; problem 37 of the 2026-09-29 review).** `Step3ChemicalClassifier` builds one `ChamoisInput` per BGC (`step3_chemical_classifier.py:509-537`, key `bgc{index + 1:05d}`) with no de-duplication by `gbk_file`, and `chamois.py:320-342` stages every item, so a region GenBank shared by N BGCs is staged and predicted N times (about 1 s each). Give each distinct region file one input and fan its prediction out to the BGCs that share it (the standalone payload already keys per file, `chamois.py:582`); a test that a shared region file is predicted once. This is small and sits in the two files this part already edits, so it stays here.
- **Watch, not a task.** PyPI has CHAMOIS 0.3.x (2026-09-28, which adds an NP.classifier model) while bioconda stops at 0.2.2, the version `workflow/envs/chamois.yaml:19` pins (the comment at `:10-12` records this; the installed env has `chamois_tool-0.2.2` and no `--labels`). A 0.3.x upgrade card waits until bioconda ships it; recheck with `conda search -c bioconda chamois` when this card runs and open a card only if it does.

**Part B: the web.** To do:
1. Runner: drop `skip_chamois=True` and the pre-flight exclusion **when the launcher checkbox is ticked** (CHAMOIS runs from the root env through `FUNSUITE_CHAMOIS_ENV`, like ADMET-AI; it takes ~2 s per sample); unticked, the runner runs Step 3 without it and does not pre-flight it. Add a `chamois` tool card to `server/job_manager.py` (Step 3 stage, next to `bgcmac` / `npclassifier` / `classyfire`) and a `_report_chamois_status` from the report metadata (`bypassed` "not requested" when unticked, `failed` when the run failed as a whole, `completed` with "N BGC(s) predicted, M miss(es)" otherwise). `server/app.py` takes the launcher boolean `chamois` (default `false`, validated like `icsbgc_skip_cassis`: anything but a JSON boolean is a 400), and `GET /api/tools/availability` gains a `chamois` readiness entry (`check_tool_health("chamois")`).
2. Launcher and progress page: a checkbox in `web/src/pages/HomePage.tsx` (`web/src/services/api.ts`), **unchecked by default**, with its label, the readiness status like the icsbgc toggle of T71 (the start is blocked when it is ticked and not ready) and a one-line note that CHAMOIS predicts ChemOnt classes from the BGC's genes, locally, sending nothing off the machine; the stage card in `web/src/pages/ProgressPage.tsx` (the Step 3 tools list and the completion texts).
3. Views: the CHAMOIS classes of the selected BGC in the Chemotaxonomy inspector (`web/src/components/inspector/ChemicalDiscoveryCockpit.tsx` and/or `web/src/components/classification/ChemotaxonomyTree.tsx`), kept apart from ClassyFire's labels (a different input: the genes, not the SMILES), with the method label, the probabilities, the information content and an About line citing Larralde & Zeller 2025 (doi:10.1101/2025.03.13.642868). A BGC without a block shows a truthful dual-theme empty state that tells "not requested" (the default: `metadata.chamois_skipped`, naming the launcher checkbox and `--chamois`) from "requested but no unambiguous region file" (from `metadata.chamois_warnings`), never a placeholder; a sample from the CLI or Snakemake without CHAMOIS opens with those states.
4. Frontend tests: `web/src/tests/frontendGuidelines.test.mjs` rules for the new controls, and a `dataIngestion.test.mjs` check that the view reads `chamois` and nothing else.

Files (web): `src/funsuite_bgc_np/server/pipeline_runner.py`, `src/funsuite_bgc_np/server/job_manager.py`, `src/funsuite_bgc_np/server/app.py`, `web/src/pages/HomePage.tsx`, `web/src/services/api.ts`, `web/src/pages/ProgressPage.tsx`, `web/src/components/inspector/ChemicalDiscoveryCockpit.tsx`, `web/src/components/classification/ChemotaxonomyTree.tsx`, `web/src/tests/frontendGuidelines.test.mjs`, `web/src/tests/dataIngestion.test.mjs`, `tests/test_pipeline_runner.py`, `tests/test_server.py`, `README.md` (web runner paragraph and the Step 3 page), `docs/step_03_chemical_classification.md`. Parts A and B together are over the file budget: if they do not fit one commit, split Part B into a new card at the start (protocol 2) and keep Part A, which is what makes the defaults consistent, first.

Verify:

```bash
conda activate funsuite-bgc-np
python -m pytest tests/test_chamois.py tests/test_step3.py tests/test_tools.py tests/test_workflow_patterns.py tests/test_pipeline_runner.py tests/test_server.py -q
python -m pytest -m "not integration" -q
ruff check src workflow tests
snakefmt --check workflow Snakefile
snakemake -n --configfile .tests/integration/config/config.yaml
npm --prefix web test && npm --prefix web run build
S="$(mktemp -d)" && cp -R results/GCA_014839625.1 "$S/"       # a copy: the runs below write into the sample directory
funsuite classify "$S/GCA_014839625.1" --log-dir "$S/logs" --skip-chamois     # exits 2 with a message naming --chamois
funsuite classify "$S/GCA_014839625.1" --log-dir "$S/logs"                    # off: chamois_skipped true, no chamois blocks
funsuite classify "$S/GCA_014839625.1" --log-dir "$S/logs" --chamois          # on: the T51 behaviour (needs FUNSUITE_CHAMOIS_ENV)
```

Also a real web job (or the runner's Step 3 on a copy of a sample) with `FUNSUITE_CHAMOIS_ENV` set, once with the checkbox ticked and once unticked, and the inspector and launcher rendered in headless Chrome, light and dark, on a sample whose Step 3 report holds `chamois` blocks and one whose report does not (say so if the frontend was only built and tested, since the frontend tests are static source scans).

Done when: CHAMOIS runs only when asked on the CLI, in Snakemake and from the web launcher, a region file shared by several BGCs is predicted once, a web job with the box ticked reports what happened on its card, the Step 3 inspector shows the block with its provenance or a truthful empty state, and no doc or default still describes CHAMOIS as on by default.

Commit: `feat(step3): make CHAMOIS opt-in on the CLI, Snakemake and web; show its stage card and classes`.

## Reporting

End with: the `Verify` output (honest, including failures), the docs you updated, the Conventional Commits message, and the status update in `docs/remediation/README.md`.
