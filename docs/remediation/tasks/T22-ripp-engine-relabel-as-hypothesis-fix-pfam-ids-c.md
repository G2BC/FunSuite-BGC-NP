# T22 · RiPP engine: relabel as hypothesis

Phase 2 · effort M · depends on: T01 · spec: C3.5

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

**T22 · RiPP engine: relabel as hypothesis** — M · spec C3.5 · depends T01
Files: `src/funsuite_bgc_np/ripp.py:38,41,154-231,305-325,379`, `src/funsuite_bgc_np/step2_structure_predictor.py:1600-1690`, `tests/test_ripp.py:88-112`, `docs/step_02_structure_prediction.md:171-178`, `README.md` (RiPP engine entry).
Do: fields `ripp_family_hypothesis`, `cleavage_hypothesis`, `method: funsuite-heuristic:ripp-hunter (unbenchmarked)`; fix Pfam IDs (verify against InterPro: PF11807 UstYa/DUF3328; RRE family — unverified, fetch); remove automatic cyclisation and `is_cyclic=True`; `seq[-10:]` fallback → no core; raise on missing RAIChU.
Verify: `pytest tests/test_ripp.py tests/test_step2.py -q`.
Done when: no RiPP family/cleavage is presented as a tool result.
Commit: `fix(ripp): label precursor heuristics as hypotheses; fix Pfam IDs and cyclisation`

## Specification (from the audit report, Section C3.5)

- **C3.5 RiPP engine — effort L.** Demote `FungalRippPrecursorHunter` to an explicitly labelled, unbenchmarked heuristic (`ripp_family_hypothesis`, provenance flag) or replace precursor/core calls with FunBGCeX `-m ripps` output (`core == 'RiPP PP'`, `repeated_sequence`, `BGfinder.py:159,188,190`) via a `RippToolAdapter`; drive RAIChU through `raichu.cluster.ripp_cluster.RiPPCluster` with `CleavageSiteRepresentation`/`MacrocyclizationRepresentation`; fix the wrong Pfam IDs (`ripp.py:38,41`), the automatic cyclisation block (:305-325), `is_cyclic=True` (:379, `step2:1632`), the `seq[-10:]` fallback (:193-197) and score constants (:217-231); rewrite `docs:171-178`.

## Reporting

End with: the `Verify` output (honest, including failures), the docs you updated, the Conventional Commits message, and the status update in `docs/remediation/README.md`.
