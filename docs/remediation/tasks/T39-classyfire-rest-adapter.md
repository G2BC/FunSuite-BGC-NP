# T39 · ClassyFire REST adapter

Phase 3 · effort M · depends on: T01,T10,T52 · spec: C1.8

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

**T39 · ClassyFire REST adapter** — M · spec C1.8 · depends T01,T10,T52
Files: `workflow/scripts/adapters/classyfire.py` (new), `workflow/scripts/factory.py`, `workflow/envs/classyfire.yaml` (new: python, rdkit, requests), `src/funsuite_bgc_np/step3_chemical_classifier.py`, `src/funsuite_bgc_np/setup_tools.py` (service reachability check), `tests/test_step3.py`, `docs/step_03_chemical_classification.md`.
Do: RDKit InChIKey → `GET https://cfb.fiehnlab.ucdavis.edu/entities/{InChIKey}.json`, fallback `http://classyfire.wishartlab.com`, then `POST /queries.json` + poll; persist `chemont_id`, `classification_version`; `method: upstream:classyfire@2.1`; `null` otherwise. Rate limit: unverified — read the Bitbucket API docs first.
Verify: `pytest tests/test_step3.py -q` (mocked); one live entity GET.
Done when: every `classyfire_*` label carries a `chemont_id`.
Commit: `feat(step3): add ClassyFire REST adapter`

## Specification (from the audit report, Section C1.8)

**C1.8 ClassyFire — effort M.** `envs/classyfire.yaml` (python, rdkit, requests). `ClassyFireAdapter`: RDKit InChIKey per SMILES → `GET https://cfb.fiehnlab.ucdavis.edu/entities/{InChIKey}.json` (HTTPS mirror, verified live) with `http://classyfire.wishartlab.com` fallback (HTTPS refused); on miss `POST /queries.json {label, query_input, query_type:'STRUCTURE'}` and poll. Persist `chemont_id` with every label plus `classification_version`; **null when unclassified or no structure**. Delete the taxonomy branches (`step3:98-235`) and constants (:90,113,182,232); purge ClassyFire/ChemOnt wording from `cli.py:1748,1778`, `job_manager.py:31-32`, `pipeline_runner.py:438,449`, `ProgressPage.tsx:162-167` (phantom `classification/classyfire.json`), About/Help/Home/Discovery pages, `README.md`, `docs/step_03:33,40`, `data_dictionary.md:233-239,268-274`. Cite Djoumbou Feunang et al. 2016, J Cheminform 8:61, DOI 10.1186/s13321-016-0174-y. **Unverified:** service rate limit (~10 GET/s claim unconfirmed).

## Reporting

End with: the `Verify` output (honest, including failures), the docs you updated, the Conventional Commits message, and the status update in `docs/remediation/README.md`.
