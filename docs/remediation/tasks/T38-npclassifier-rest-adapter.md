# T38 · NPClassifier REST adapter

Phase 3 · effort M · depends on: T01,T10 · spec: C1.7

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

**T38 · NPClassifier REST adapter** — M · spec C1.7 · depends T01,T10
Files: `workflow/scripts/adapters/npclassifier.py` (new), `workflow/scripts/factory.py`, `workflow/scripts/strategies/classification_strategies.py`, `src/funsuite_bgc_np/step3_chemical_classifier.py`, `config/config.yaml` (`npclassifier.endpoint`, timeout, rate), `tests/test_step3.py`, `docs/step_03_chemical_classification.md`.
Do: one `GET {endpoint}/classify?smiles=` per unique Step-2 SMILES, on-disk cache, bounded retries; check status + content-type before `json.loads` (500 returns HTML); fields from `pathway_results/superclass_results/class_results/isglycoside`; `method: upstream:npclassifier@<date>`; `null` on failure/no SMILES.
Verify: `pytest tests/test_step3.py -q` (HTTP mocked); one live call with aspirin SMILES → `["Shikimates and Phenylpropanoids"]`.
Done when: `npclassifier_*` values exist only from the service.
Commit: `feat(step3): add NPClassifier REST adapter`

## Specification (from the audit report, Section C1.7)

**C1.7 NPClassifier — effort M.** No package exists. Config keys `npclassifier.endpoint` (default `https://npclassifier.gnps2.org`), timeout, rate limit, or self-host mwang87/NP-Classifier via its Docker compose (`get_models.sh`, TF 2.3.0). `NPClassifierAdapter` driven by **Step-2 SMILES, never by `consensus_class`**: one `GET /classify?smiles=` per unique SMILES, on-disk cache, bounded retries, **null on failure**. Parse `{class_results, superclass_results, pathway_results, isglycoside}` (verified live); unparseable SMILES return HTTP 500 with HTML — check status/content-type before `json.loads`. Delete the `np_*` assignments (`step3:101-230`) and confidence literals; rename the residual heuristic `funsuite_rule_based_class`. Fix `tests/test_step3.py:30-73`, `test_server.py:497,537`, `test_step4.py:119`, `job_manager.py:32`, `base.py:75`, `AboutPipelinePage.tsx:185-192`. Cite Kim et al. 2021, J Nat Prod, DOI 10.1021/acs.jnatprod.1c00399. **Unverified:** GNPS2 rate limits and bulk-query terms; whether Step 2 yields enough valid SMILES for this to be meaningful.

## Reporting

End with: the `Verify` output (honest, including failures), the docs you updated, the Conventional Commits message, and the status update in `docs/remediation/README.md`.
