# T53 · Chemprop / Riedling / Deep-PK (dropped)

**Dropped by the user on 2026-09-28 and superseded by T91 (Deep-PK, Step 4).** The fungal model this card also named was first taken up as T92 and then dropped in turn on 2026-09-29 (board decision 14: no trained model files available; the T92 card is deleted). No standalone Chemprop model is planned (ADMET-AI already runs Chemprop ensembles). The README and `docs/step_04_bioactivity_and_properties.md` sentences that said "T53 decides" now say what is and is not wired. Do not run this card; the text below is the record of the original audit item.

Phase 3 · effort M · depends on: T11 · spec: C2.5

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, and the files listed under **Files**. Do not read the audit report or other task files.

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, and the files the card lists. Do **not** read the audit report, its journals, or other task files. If the card says "spec: C1.3", the task file already embeds that paragraph.
2. Budget: one task = one branch = one commit. A card lists at most ~10 files; if the work grows beyond that, stop, split the remainder into a new card in `docs/remediation/tasks/`, and commit what is done and green.
3. Rules that apply to every card: never reimplement a wrapped tool's algorithm; a missing binary/package/weight is a loud preflight failure; any value not produced by upstream carries `method: funsuite-heuristic:<name>` (T01) or is `null`; anything marked *unverified* in the card is verified against the named upstream source (fetch it) before it is coded, never guessed; a wrapper that cannot run on this host is marked unverified in its docstring and README.
4. Every task ends with: its `Verify` commands run and their output reported honestly; docs touched in the card updated; the Conventional-Commits message printed (commit only when asked); the task's checkbox ticked in `docs/remediation/README.md`.
5. Statuses in `docs/remediation/README.md`: `todo` / `in-progress (branch)` / `done (commit)` / `blocked (why)`.

Dependencies are minimal by design: Phase 1 cards unblock everything; Phase 2 cards (relabel/delete) need only T01; Phase 3 wrappers need T01–T04 and, where noted, T06/T34.

## Standing rules

never reimplement a wrapped tool's core algorithm; a missing binary/package/weight is a loud preflight failure, never a silent fallback; any value not produced by the upstream tool says so in its `method`/provenance field; a wrapper that cannot be exercised on this host is marked **unverified pending an environment where the real tool is present**. Efforts: S < 1 day, M 1–3 days, L 3–7 days, XL > 1 week.

## Task card

**T53 · Chemprop / Riedling / Deep-PK** — M · spec C2.5 · depends T11 — implement only if wanted (Chemprop 2.3.1 `chemprop predict --test-path … --model-paths … --preds-path …`; Riedling checkpoint availability unverified); otherwise delete all remaining name references. Commit: `feat(step4): …` or `chore(step4): remove unimplemented tool names`.

## Specification (from the audit report, Section C2.5)

- **C2.5 Chemprop / Riedling model / Deep-PK — effort M each, only if wanted.** Chemprop 2.3.1 (`python>=3.11,<3.15`): `chemprop predict --test-path in.csv --model-paths model.ckpt --preds-path preds.csv` (plural flag verified in docs; singular unverified). Riedling et al. 2024, Microbiol Spectr, DOI 10.1128/spectrum.03400-23: availability of a public checkpoint unverified. Otherwise delete the names from UI/config.

## Review (2026-09-28, `origin/main` `cb5c3ea`): re-scoped to a decision + wording fix (S)

The "otherwise delete the names" branch is done. At `1e68edb` there were 36 references, including Deep-PK and Riedling stage cards, status calls in `server/pipeline_runner.py`, cards in `ProgressPage.tsx` and `AboutPipelinePage.tsx`, and a `HomePage.tsx` claim. T11, T40 and T67 removed every one that presented a standalone model as wired. What remains says the model is **not** wired, and should stay: `server/job_manager.py:47`, `web/src/pages/ProgressPage.tsx:171`, `web/src/pages/AboutPipelinePage.tsx:269`, the absence guard in `tests/test_server.py:89-94`, and the rejected `chemprop` strategy alias in `config/README.md:133` / `tests/test_workflow_patterns.py:215`. ADMET-AI's own Chemprop ensembles (`admet_ai.py`, `workflow/envs/admet_ai.yaml`, `setup_tools.py`) are legitimate.

**Decision first (the user's):** implement a standalone model, or close.
- **Recommendation: close.** A Chemprop "bioactivity" model needs a trained checkpoint for named targets, and no card names one. No public Riedling et al. 2024 checkpoint has been verified. ADMET-AI already covers the ADMET endpoints with Chemprop.
- If a model is wanted, write a new Phase 3 card: its own env (`chemprop.yaml`, `TOOL_ENVS`, `SetupStep`, `FUNSUITE_…_ENV`, PyPI rdkit as in `admet_ai.yaml`), checkpoint fetched in `funsuite setup` with a checksum, and the five `*_score` fields that are `not_computed` today (the radar in `web/src/components/bioactivity/BioactivityRadar.tsx` already renders their empty state).

Task card if closed (S):
Files: `README.md:184,1031`, `docs/step_04_bioactivity_and_properties.md:12`, `web/src/pages/AboutPipelinePage.tsx:269` (only if its wording changes).
Do: replace the two "T53 decides…" sentences with the decision. `README.md:184` says "no … Chemprop model is wired", which is wrong because ADMET-AI is built from Chemprop ensembles; make it "no standalone Chemprop, Riedling et al. or Deep-PK model". Keep the absence guards in the tests.
Verify: `grep -rni "deep-pk\|deeppk\|riedling\|T53" README.md docs/step_04_bioactivity_and_properties.md web/src src config` shows only "not wired" statements; `python -m pytest tests/test_server.py -q`; `npm --prefix web test` if a web file changed.
Commit: `docs(step4): record that no standalone Chemprop, Riedling or Deep-PK model is planned`.

## Reporting

End with: the `Verify` output (honest, including failures), the docs you updated, the Conventional Commits message, and the status update in `docs/remediation/README.md`.
