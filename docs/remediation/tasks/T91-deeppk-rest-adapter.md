# T91 · Deep-PK: pharmacokinetic and toxicity prediction (Step 4, REST adapter)

Phase 3 · effort M · depends on: T40 (Step 4 layout), T38/T39 (the REST-adapter pattern) · spec: requested by the user on 2026-09-28 (replaces part of T53)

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

## Background (checked against the upstream sources on 2026-09-28)

**What it is.** Deep-PK: deep learning for small molecule pharmacokinetic and toxicity prediction. Myung Y, de Sá AGC, Ascher DB. *Nucleic Acids Res* 2024; 52(W1): W469–W475. DOI 10.1093/nar/gkae254 (PMC11223837). Web server: https://biosig.lab.uq.edu.au/deeppk/. It predicts **73 endpoints: 64 ADMET and 9 general properties** for small molecules. The site says "This website is free for all users". No downloadable code or model weights were found, so Deep-PK is a remote service, like ClassyFire and NPClassifier (T38/T39), not a local tool.

**API** (https://biosig.lab.uq.edu.au/deeppk/api_docs, read 2026-09-28):
- `POST https://biosig.lab.uq.edu.au/deeppk/api/predict` with one of `SMILES_string`, `SMILES_file` or `SDF_file`; optional `email`; `pred_type` ∈ `Absorption`, `Distribution`, `Metabolism`, `Excretion`, `ADMET` (default). Answer: `{"job_id": "admet_1672109316.6310973"}`.
- `GET https://biosig.lab.uq.edu.au/deeppk/api/predict?job_id=<id>`: `{"status": "running"}` until done, then per molecule and endpoint the category, the ML task, the unit, the processed SMILES, the prediction, a confidence score and an interpretation.
- Two sample scripts on Bitbucket (`deeppk_api_smiles_post.py`, `deeppk_api_get.py`).

**Unverified, check before coding** (run the sample scripts or one real call and save the raw answer as a fixture): the exact JSON schema of a finished job; whether `ADMET` covers the toxicity endpoints and the 9 general properties or another `pred_type` is needed; the `SMILES_file` format and any batch-size limit; rate limits and polite polling intervals; whether the API reports a model version (if not, the method label carries the retrieval date, as NPClassifier's does).

**Where it fits.** Step 4 today runs PIKAChU masses and ADMET-AI 2.0.1 on the Step 2 SMILES. Several Deep-PK endpoints overlap ADMET-AI's (e.g. BBB, hERG, solubility). Both producers are kept side by side, each with its own provenance; Deep-PK never overwrites an ADMET-AI value.

## Task card

**T91 · Deep-PK REST adapter** — M · depends T40
Files: new `src/funsuite_bgc_np/deeppk.py` (client: submit, poll with an overall deadline, parse, cache keyed by canonical SMILES and `pred_type`; copy the structure of `npclassifier.py`: config dataclass, `urllib_transport`, typed errors, cache dir), `src/funsuite_bgc_np/step4_bioactivity_properties.py` (one batched job per sample over the unique SMILES; a `skip_deeppk` flag like `skip_admet_ai`), the data contract all three together (`consolidation/models.py`: a `deeppk` block on the Step 4 record with one entry per endpoint: name, category, task, unit, prediction, confidence, interpretation, and `method: upstream:deep-pk@<version or retrieval date>` → `web/src/types/bgc.ts` → `docs/data_dictionary.md`, plus `web/src/tests/dataIngestion.test.mjs`), `src/funsuite_bgc_np/cli.py` (`funsuite deeppk` and `funsuite bioactivity --skip-deeppk`), `config/config.yaml` + `config/README.md` (`deeppk:` `enabled`, `endpoint`, `pred_type`, `timeout_s`, `poll_interval_s`, `cache_dir`; `enabled: false` makes no request, as for NPClassifier), `tests/test_deeppk.py` (transport mocked, replaying the recorded real answer), `docs/step_04_bioactivity_and_properties.md`, `README.md` (tool list, citation with the DOI).
Do:
- Follow the T38/T39 rules: nothing installed locally; an unreachable endpoint or a malformed answer fails the step loudly, and a per-molecule failure is recorded as a warning in `metadata`, never as a made-up value; every value carries Deep-PK's own unit and confidence.
- The docs state that the Step 2 SMILES are sent to the University of Queensland server when Deep-PK is enabled.
- The web runner and its stage card are a follow-up card, to stay within the budget. Until it lands, the web runner runs Step 4 with `skip_deeppk=True`, stated in the README, and the absence guard in `tests/test_server.py:89-94` (`"deeppk" not in job.tools`) stays.
Verify: `python -m pytest tests/test_deeppk.py tests/test_step4.py -q`; `python -m pytest -m "not integration" -q`; `npm --prefix web test`; one real run, `funsuite bioactivity results/GCA_014839625.1` (13 Step 2 SMILES in the T67 run) with Deep-PK enabled, reporting the number of molecules and endpoints returned; `snakemake -n --configfile .tests/integration/config/config.yaml`.
Done when: `funsuite bioactivity` records Deep-PK's own predictions per molecule with provenance, and a disabled or unreachable Deep-PK is visible, never silent.
Commit: `feat(step4): add the Deep-PK pharmacokinetics and toxicity REST adapter`

## Reporting

End with: the `Verify` output (honest, including failures), the docs you updated, the Conventional Commits message, and the status update in `docs/remediation/README.md`.
