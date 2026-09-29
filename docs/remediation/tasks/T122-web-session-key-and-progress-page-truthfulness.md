# T122 · Web session and progress page: the active sample is re-keyed to the JSON's `sample_id` (404 on reload) and the progress page shows placeholder artifacts and unrelated labels (found in T84, T64, T68, T105)

Phase 4 · effort M · depends on: T84, T64, T68; after T95 and T101 (`ProgressPage.tsx`) and T100 · spec: —

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, and the files listed under **Files**. Do not read the audit report or other task files.

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, and the files the card lists. Do **not** read the audit report, its journals, or other task files. If the card says "spec: C1.3", the task file already embeds that paragraph.
2. Budget: one task = one branch = one commit. A card lists at most ~10 files; if the work grows beyond that, stop, split the remainder into a new card in `docs/remediation/tasks/`, and commit what is done and green.
3. Rules that apply to every card: never reimplement a wrapped tool's algorithm; a missing binary/package/weight is a loud preflight failure; any value not produced by upstream carries `method: funsuite-heuristic:<name>` (T01) or is `null`; anything marked *unverified* in the card is verified against the named upstream source (fetch it) before it is coded, never guessed; a wrapper that cannot run on this host is marked unverified in its docstring and README.
4. Every task ends with: its `Verify` commands run and their output reported honestly; docs touched in the card updated; the Conventional-Commits message printed (commit only when asked); the task's checkbox ticked in `docs/remediation/README.md`.
5. Statuses in `docs/remediation/README.md`: `todo` / `in-progress (branch)` / `done (commit)` / `blocked (why)`.

## Standing rules

never reimplement a wrapped tool's core algorithm; a missing binary/package/weight is a loud preflight failure, never a silent fallback; any value not produced by the upstream tool says so in its `method`/provenance field; a wrapper that cannot be exercised on this host is marked **unverified pending an environment where the real tool is present**. Efforts: S < 1 day, M 1–3 days, L 3–7 days, XL > 1 week.

## Why this card exists (state on 2026-09-29, tip `322d859`)

- **(24) The active sample is stored under the wrong key.** `web/src/context/BgcDataContext.tsx:127-165` (`loadSampleById`) asks the server for `/api/results?sample=<targetId>`, which resolves by **exact results directory name** (`server/app.py:898-921`), and then sets `const sName = loadedData.sample_id || targetId` (`:153`), stores `sName` in `sessionStorage` under `funsuite_active_sample` and `funsuite_active_sample_name` (`:163-164`) and keys `availableSamples` by it (`:167-172`, while `/api/samples` lists `id: p.name`, the directory name, `app.py:861-895`). `sample_id` is `extract_sample_name(sample_dir)`, normally the directory name, but it differs for a copied or renamed results directory (`results/af293_rerun/` holding a report whose `sample_id` is `GCF_000002655.1`), for a directory named like a Step 1 tool (`base.py:162-165` returns the parent's name), and for a report written by another version. Then a reload restores `sName`, asks for a directory that does not exist, gets 404, and `clearActiveSample()` empties the app (`:186-195`, the mount effect).
- **(27) `ProgressPage` shows things that are not so.** (a) `DEFAULT_TOOLS` (`web/src/pages/ProgressPage.tsx:35-183`) is what the idle page renders; its `outputArtifact` texts name files that no code in `src/` or `workflow/` writes: `fbgm/fbgm_predictions.json`, `funbgcex/funbgcex_clusters.json` (the tools write `putative_BGC.csv` under `prediction_result/<ts>/` and `allBGCs.csv`), `bigscape/Network_Annotations_Full.tsv` (the run writes `output_files/<label>_c<cutoff>/<bin>/<bin>_clustering_c<cutoff>.tsv`), `corefinder/corefinder_tokens.tsv` (`<sample>_corefinder_summary.{tsv,json}`, `manifest.tsv`), `structures/tractability_audit.json`, `structures/ripp_precursors.json`, `structures/bgc_map_rankings.tsv` (checked by `grep` over `src` and `workflow` on 2026-09-29: no match). (b) The list has no NPClassifier and no ClassyFire card although the server's list does (`server/job_manager.py:43,47`), and names RiPP "Fungal RiPP Precursor Hunter" where the server says "Fungal RiPP Hunter (FunSuite heuristic)" (`:36`); once a job exists the page replaces its list wholesale with the server's (`setTools(job.tools)`), so the two lists drift and the idle page is wrong. (c) The step descriptions (`stepMeta`, `:367-391`): Step 3 reads "BGC-MAC Multi-Attention Ensemble, MIBiG-hit class, FunSuite rule-based class" and omits NPClassifier and ClassyFire. (d) Step 2 runs as one `funsuite structure` process, but the runner marks its five cards running and finished together (`pipeline_runner.py:939-969`), so all five show the same duration (`job_manager.py:246-248`) as if each had taken that long. (e) A running card without a log snippet shows "Awaiting stage execution trigger." (`ProgressPage.tsx:697`, `logSnippet || outputArtifact || ...`, because the server's `output_artifact` is empty until it is set).

## Task card

**T122 · The web shows the server's truth: session key and progress page** — M · spec — · depends T84, T64, T68 (after T95, T101, T100)

Files: `web/src/context/BgcDataContext.tsx`, `web/src/pages/ProgressPage.tsx`, `web/src/pages/HomePage.tsx` (only if it stores the key), `src/funsuite_bgc_np/server/job_manager.py` (tool cards, durations), `src/funsuite_bgc_np/server/pipeline_runner.py` (artifact names, stage timing), `web/src/services/api.ts`, `web/src/tests/frontendGuidelines.test.mjs`, `web/src/tests/dataIngestion.test.mjs`, `tests/test_server.py`, `tests/test_pipeline_runner.py`, `docs` of the web (README web section).

Do:
1. **(24)** The key of the active sample is the results **directory name** the server answered for (`targetId`), in `sessionStorage`, in `availableSamples` and in the URL/route state; `sample_id` and the organism are display fields only. A test (static source scan plus a pure-function test if the key logic is extracted) pins that `loadSampleById` never stores `loadedData.sample_id` as the key. Reload then restores the same sample even when the directory and the report's `sample_id` differ.
2. **(27a, b)** One source for the card list: the idle page reads the tool list from the server (a `GET /api/pipeline/tools` or the availability endpoint that already exists) instead of a hand-kept `DEFAULT_TOOLS`, or, if a static list must stay, it is generated from the server's list at build time and a test fails when the two differ (names and ids). NPClassifier, ClassyFire (and T95/T101's Deep-PK/CHAMOIS cards) appear; the RiPP name is the server's. Whatever an idle card shows is truthful: no invented file name; with nothing known, "Not run yet".
3. **(27a)** The artifact texts shown for a finished card are the real paths (from the runner, `update_tool_status(..., artifact=...)`, which exists): the consolidated JSON, `structures/step2_predictions.json`, `classification/step3_classification.json`, `bioactivity/step4_bioactivity.json`, the tool directories; for BiG-SCAPE the real cutoff directory the job already links.
4. **(27c)** The step descriptions list what the runner runs, read from the same tool list (Step 3: BGC-MAC, MIBiG-hit class, FunSuite rule class, NPClassifier, ClassyFire, plus the opt-in tools when selected).
5. **(27d)** A stage that runs as one process shows one duration for the stage, not one per card: either the runner times each sub-stage it can time, or the cards of that stage show no duration and the stage header shows it. Never five equal numbers.
6. **(27e)** A running card without a snippet shows "Running", a pending one "Waiting for an earlier stage", never "Awaiting stage execution trigger."; text passes the 4.5:1 rule in both themes.
7. Follow `AGENTS.md`'s frontend rules for every changed element (button types, `<th scope>`, labels, focus rings, dual theme, type scale) and extend `frontendGuidelines.test.mjs` for what changes.

Rendering check (the frontend tests are static source scans, nothing is rendered; `AGENTS.md` requires a real check): serve a scratch copy of a completed sample and drive headless Chrome over CDP from Node 24 (the project's usual recipe: `funsuite view <results copy> --host 127.0.0.1 --port 8080 --no-browser --upload-dir <scratch> --log-dir <scratch>` from a scratch working directory, the sample chosen through `sessionStorage['funsuite_active_sample']`; a backgrounded `funsuite view` ignores SIGINT, stop it with `kill`). Take the measurements and screenshots in light **and** dark (`localStorage['fungibgc_theme']`). If the frontend was only built and tested, say so in the report.

Verify:

```bash
conda activate funsuite-bgc-np
python -m pytest tests/test_server.py tests/test_pipeline_runner.py -q
python -m pytest -m "not integration" -q
ruff check src workflow tests
npm --prefix web test && npm --prefix web run build
# (24) a results directory named differently from its report's sample_id, then reload
S="$(mktemp -d)" && mkdir -p "$S/results" && cp -R results/GCA_014839625.1 "$S/results/renamed_copy"
funsuite view "$S/results" --host 127.0.0.1 --port 8080 --no-browser --upload-dir "$S/uploads" --log-dir "$S/logs"    # sample "renamed_copy" survives a page reload
```

Done when: reloading with the active sample restores it whatever the report's `sample_id` says, the idle and running progress views show only true artifact names and durations and the same tool list as the server, and the rendered light and dark views were checked.

Commit: `fix(web): key the active sample by its results directory; make the progress page's cards, artifacts and timings truthful`

## Reporting

End with: the `Verify` output (honest, including failures), the docs you updated, the Conventional Commits message, and the status update in `docs/remediation/README.md`.
