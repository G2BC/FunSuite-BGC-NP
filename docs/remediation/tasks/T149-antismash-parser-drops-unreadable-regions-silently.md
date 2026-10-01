# T149 · the antiSMASH parser drops a region whose GenBank or JSON cannot be read, with no warning (found in T114)

Phase 4 · effort S · depends on: T114 (the MIBiG and BiG-SCAPE consumers of `gbk_path` now report or raise; this is the producer side) · spec: —

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, and the files listed under **Files**. Do not read the audit report or other task files.

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, and the files the card lists. Do **not** read the audit report, its journals, or other task files.
2. Budget: one task = one branch = one commit. A card lists at most ~10 files; if the work grows beyond that, stop, split the remainder into a new card in `docs/remediation/tasks/`, and commit what is done and green.
3. Rules that apply to every card: never reimplement a wrapped tool's algorithm; a missing binary/package/weight is a loud preflight failure; any value not produced by upstream carries `method: funsuite-heuristic:<name>` (T01) or is `null`; anything marked *unverified* in the card is verified against the named upstream source before it is coded, never guessed.
4. Every task ends with: its `Verify` commands run and their output reported honestly; docs touched in the card updated; the Conventional-Commits message printed (commit only when asked); the task's status set in `docs/remediation/README.md`.

## Why this card exists (state on 2026-09-30, after T114)

T114 removed the blind `except` sites of `etl.py`, `mibig_blast.py` and `bigscape.py`. Its session found the same pattern one step earlier, in `src/funsuite_bgc_np/consolidation/parsers/antismash.py`, where the exceptions are narrow (`OSError, ValueError, KeyError`) but the handler says nothing:

- the loop over `*.json` files (`parse`, about line 88) does `continue` when a JSON cannot be read and falls on to `_parse_region_gbks`;
- `_read_region_genes` (about line 202) returns four empty containers when the region GenBank cannot be parsed, so the BGC is kept with no genes, no core genes and no domains;
- the region loop of `_parse_region_gbks` (about line 341) does `continue`, so a region file that cannot be read is not a BGC at all.

Observed live in T114 (copy of the NC_007199.1 results, region001 truncated to a third, antiSMASH JSON absent): the run printed `Parsed 5 prediction(s)` for 6 regions and no warning. With the JSON present the `RawBGC` keeps `gbk_path`, so MIBiG and BiG-SCAPE now report or raise (T114), but the loss of genes and domains of that BGC is still silent.

## Task card

**T149 · The antiSMASH parser says what it could not read** — S · spec — · depends T114

Files: `src/funsuite_bgc_np/consolidation/parsers/antismash.py`, `src/funsuite_bgc_np/consolidation/parsers/base.py` (only if the parsers have no shared way to return a warning: look at how `RawBGC` and the other parsers report one before adding anything), `tests/test_consolidation.py` (or the parser's own test file), `docs/step_01_bgc_mining.md`. If a record field is added, `models.py`, `web/src/types/bgc.ts` and `docs/data_dictionary.md` change together, with `web/src/tests/dataIngestion.test.mjs`.

The rule is T114's: a failure is loud, or it is recorded with its reason where the reader of the output sees it, and the code catches the specific exceptions the call raises. Probe Biopython for what `SeqIO.parse` raises and yields on a truncated or empty GenBank before narrowing (T114 found that it yields no record and no error for an empty or non-GenBank file, and that `Bio.Data.CodonTable.TranslationError` is not a `ValueError`; see the memory note on Biopython failure modes if present).

Do:
1. A region GenBank that cannot be parsed, or holds no record, is reported with its file name and the error, once per file, in the warnings the consolidation output already carries (find the existing channel first; do not invent a second one). A BGC whose JSON entry exists but whose GenBank cannot be read keeps its coordinates and class and says that its genes and domains are missing. A region listed nowhere else (the JSON is absent) that cannot be read is named as dropped.
2. A `*.json` that cannot be read is reported with its file name and the error before the parser falls back to the region GenBanks, and the fallback says so.
3. Tests: a truncated region GenBank with the JSON present (BGC kept, warning names the file, genes empty); the same without the JSON (warning names the dropped region, the count `Parsed N` is unchanged); a truncated JSON (warning, fallback to the GenBanks); the real antiSMASH fixture of `tests/fixtures/README.md` parses with no warning.
4. Live check on a scratch copy of a real sample (never the user's results): base parses 5 of 6 silently, the branch parses the same 5 and names the sixth.

Verify: the tests above; the live check; `ruff check src workflow tests`; `ruff check --isolated --select BLE001,S110,S112 src/funsuite_bgc_np/consolidation/parsers/antismash.py` (0, or each remaining site says why); `python -m pytest -m "not integration" -q`.

Done when: a region the parser could not read is named in the output the reader uses, and the count of parsed predictions can no longer be read as "all regions".

Commit: `fix(consolidation): the antiSMASH parser names the region and JSON files it could not read`

## Reporting

End with: the `Verify` output (honest, including failures), the docs you updated, the Conventional Commits message, and the status update in `docs/remediation/README.md`.
