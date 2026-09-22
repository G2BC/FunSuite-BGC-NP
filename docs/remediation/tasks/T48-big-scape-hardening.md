# T48 · BiG-SCAPE hardening

Phase 3 · effort M · depends on: T04 · spec: C3.7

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

**T48 · BiG-SCAPE hardening** — M · spec C3.7 · depends T04
Files: `src/funsuite_bgc_np/bigscape.py:162-163,194,224-225,243-252,276-291,338-422`, `src/funsuite_bgc_np/consolidation/etl.py:214-216,460,469-472`, `workflow/envs/bigscape.yaml`, `src/funsuite_bgc_np/server/pipeline_runner.py:353`, `tests/test_bigscape.py:98-128,168-214`, `tests/fixtures/bigscape/*` (real `.db` + clustering TSV).
Do: python ≥3.11; `--label`, `--classify`; parse `output_files/<LABEL>_<ts>_c<cutoff>/<bin>/<bin>_clustering_c<cutoff>.tsv` or filter `family.cutoff/bin_label/run_id`; cache keyed on label+cutoff+input hash; stop forcing `gene_kind`; remove fixed date; loud failure in etl; keep pairwise distances for the web graph (T64); test asserts `-m big_scape cluster`.
Verify: `pytest tests/test_bigscape.py -q` on real fixture.
Commit: `fix(bigscape): correct output parsing, caching and failure handling`

## Specification (from the audit report, Section C3.7)

- **C3.7 f-BGM / FunBGCeX / BiG-SCAPE hardening — effort S–M.** f-BGM: verify Figshare md5s (`model.zip 845fc143…`, `external_file.zip 7537632b…`), parse the newest timestamp dir, delete the runtime-clone fallback (:328), plumb threads to `--n_thread_hmmer/--n_thread_augustus`. FunBGCeX: drop `--no-deps` (:206, `setup_tools.py:56`), gate completeness on `allBGCs.csv` only (:280-282), remove the in-place wheel rewrite in favour of the launcher patch + a real pandas pin, fix `README.md:656`. BiG-SCAPE: raise env python to ≥3.11, add `--label`/`--classify`, filter `family.cutoff/bin_label/run_id`, parse `output_files/<LABEL>_<timestamp>_c<cutoff>/…_clustering_c<cutoff>.tsv`, gate cache on label+cutoff+input hash, stop forcing `gene_kind`, remove `01-JAN-2026`, fail loudly in `etl.py:214-216,469-472`.

## Reporting

End with: the `Verify` output (honest, including failures), the docs you updated, the Conventional Commits message, and the status update in `docs/remediation/README.md`.
