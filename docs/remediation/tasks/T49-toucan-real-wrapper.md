# T49 · TOUCAN real wrapper

> **Dropped (2026-09-25).** The user removed the Pfam-window classifier (`toucan` / `funsuite-pfamwin`) from the whole system on branch `remove-toucan`, so no TOUCAN wrapper is planned and decision 1 no longer applies. Do not start this card. The text below is kept as the record of the plan.

Phase 3 · effort XL · depends on: T06,T20 · spec: C1.2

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

**T49 · TOUCAN real wrapper** — XL · spec C1.2 · depends T06,T20 · **only if decision 1 = wrap**
Files: `third_party/toucan` (clone, pinned SHA), `workflow/containers/toucan.def` (Python 3.7, pyspark 2.3.0, sklearn 0.20.3, Perl+HMMER for PfamScan), `src/funsuite_bgc_np/toucan.py`, `workflow/scripts/adapters/toucan.py`, `src/funsuite_bgc_np/consolidation/parsers/toucan.py`, `tests/test_toucan.py`.
Do: `config.init` from template; prepcorpus → `pipeprediction/ML.py` → `eval/Evaluator.py`; parse `/metrics/(classifier)_(featuretype)_(testfolder).IDs.test` (internal format unverified — inspect on first run); map window IDs to coordinates; `method: upstream:toucan@<sha>`.
Verify: `pytest tests/test_toucan.py -q`; live run in container unverified.
Commit: `feat(toucan): wrap upstream TOUCAN pipeline in a pinned container`

## Specification (from the audit report, Section C1.2)

**C1.2 TOUCAN — effort XL (decision needed, see "Decisions").** Real upstream is unpackaged Python ≤3.7 (`from sklearn.externals import joblib`, pyspark 2.3.0, sklearn 0.20.3, Keras 2.1.6 per `src/requirements.txt`) run as `python -m pipeprediction.ML` under a `config.init`, with merge/majority in `eval/Evaluator.py`; vendored PfamScan needs Perl + HMMER; GO features need a BLAST Swiss-Prot DB. Wrapping means a separate Python-3.7 env or container, cloning bioinfoUQAM/TOUCAN at a pinned SHA, building `config.init` from a template, running prepcorpus → ML (train/test) → Evaluator, parsing `/metrics/(classifier)_(featuretype)_(testfolder).IDs.test` and mapping window IDs back to coordinates. Never `pip install toucan` (unrelated Flask package). Either way: delete the bundled `.joblib` models, `toucan_vocab.json` and the training block (`toucan.py:291-467`); remove `README.md:218` (bundled models) and `:702` (F1 > 0.93). If the local engine is kept it is renamed (e.g. `funsuite-pfamwin`), loses the Almeida citation (`toucan.py:1-12,34,849`) and every "TOUCAN" provenance string (`parsers/toucan.py:17,99`, GFF tags). Cite Almeida et al. 2020, NAR Genom Bioinform 2(4):lqaa098, DOI 10.1093/nargab/lqaa098 only if upstream code executes. **Unverified:** internal formats of `.IDs.test/.feat/.valid`; whether the 2018-era stack still builds; whether `ML.py`'s train/validation/test folder layout can be produced for an unannotated genome.

## Reporting

End with: the `Verify` output (honest, including failures), the docs you updated, the Conventional Commits message, and the status update in `docs/remediation/README.md`.
