# T147 · The `bigscape_clustering` rule fails on a multi-record genome: antiSMASH's combined GenBank is not left out (found in T133)

Phase 4 · effort S · depends on: T108, T133 (same function, `bigscape.select_bigscape_inputs`) · spec: —

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, and the files listed under **Files**. Do not read the audit report or other task files.

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, and the files the card lists. Do **not** read the audit report, its journals, or other task files.
2. Budget: one task = one branch = one commit. A card lists at most ~10 files; if the work grows beyond that, stop, split the remainder into a new card in `docs/remediation/tasks/`, and commit what is done and green.
3. Rules that apply to every card: never reimplement a wrapped tool's algorithm; a missing binary/package/weight is a loud preflight failure; any value not produced by upstream carries `method: funsuite-heuristic:<name>` (T01) or is `null`; anything marked *unverified* in the card is verified against the named upstream source before it is coded, never guessed.
4. Every task ends with: its `Verify` commands run and their output reported honestly; docs touched in the card updated; the Conventional-Commits message printed (commit only when asked); the task's status set in `docs/remediation/README.md`.

## Why this card exists (state on 2026-09-30, after T133)

T108 left out antiSMASH's whole-record GenBank because BiG-SCAPE 2.0.3 refuses a file with more than one `region` feature (`GBK file contains more than one region`, `big_scape/genbank/gbk.py`: `GBK.parse_as4` and `GBK.parse_as5up`, which stop the whole run). It recognises that file as `<record>.gbk` beside a `<record>.region<NNN>.gbk` of the same name (`bigscape._antismash_whole_records`), which holds for a single-record input (NC_007199.1, the sample T108 was verified on).

For a **multi-record** input antiSMASH names the combined GenBank after the input file, not after a record. Measured on 2026-09-30 in a scratch copy of the real antiSMASH output of Af293 (`GCF_000002655.1`): `GCF_000002655.1.gbk` (56 MB, 8 `LOCUS`, 44 `region` features) beside 44 files `NC_0071xx.1.regionNNN.gbk`. No `GCF_000002655.1.region<NNN>.gbk` exists, so the file is selected, and the `bigscape_clustering` rule fails: BiG-SCAPE's own log (run without `--quiet` on that file alone) says `GCF_000002655.1.gbk: GBK file contains more than one region`, then `InvalidGBKError`. It fails the same before and after T133 (the rule's log shows the traceback of `run_bigscape`). Removing that one file from the sample makes the run succeed (101 records after T133, about a minute at 2 cores). The demo genome is multi-record, so the rule cannot run on it as antiSMASH wrote it.

## Task card

**T147 · Leave out antiSMASH's combined GenBank whatever it is called** — S · spec — · depends T108, T133

Files: `src/funsuite_bgc_np/bigscape.py` (`_antismash_whole_records`, `select_bigscape_inputs`), `tests/test_bigscape.py`, `docs/step_01_bgc_mining.md` (the T108 paragraph and the "Known gap (T147)" line T133 added), `README.md` / `config/README.md` only if their wording names the rule.

Do:
1. Decide, and record in the docs, how the file is recognised. The condition BiG-SCAPE enforces is "more than one `region` feature", so a content test is grounded in the installed source (cite `GBK.parse_as4` / `parse_as5up`), for example: a `.gbk` in a directory that also holds antiSMASH's `*.region<NNN>.gbk` files and whose FEATURES table has more than one `region` feature (count the lines, do not parse a 56 MB file with BioPython). Keep the stem rule for single-record inputs, whose combined file has one region. Do not name upstream tool directories in the selection unless a fact about that tool's output is cited.
2. Report the file in `BigscapeSelection.whole_record` as today, and keep the selection identical for every tree T108's tests already cover.
3. Tests: a multi-record tree (`<input stem>.gbk` with two `region` features beside `<record>.region001.gbk` files) leaves the combined file out; a single-region region file and a FunBGCeX/icsBGC file are kept.

Verify: the tests above; the real recipe (a scratch `-d` sample holding Af293's antiSMASH region files plus `GCF_000002655.1.gbk`, `tools.step1: [antismash, funbgcex, bigscape, consolidate]`, `bigscape_clustering`): the rule finishes and its manifest does not list the combined file; `ruff check src workflow tests`, `python -m pytest -m "not integration" -q`.

Commit: `fix(bigscape): leave antiSMASH's combined multi-record GenBank out of the rule's input`
