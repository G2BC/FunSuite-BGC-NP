# T166 · the FunBGCeX and icsbgc parsers drop an unreadable row or summary with no note (found in T149)

Phase 4 · effort S · depends on: T149 · spec: —

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, and the files listed under **Files**. Do not read the audit report or other task files.

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, and the files the card lists. Do **not** read the audit report, its journals, or other task files.
2. Budget: one task = one branch = one commit. A card lists at most ~10 files; if the work grows beyond that, stop, split the remainder into a new card in `docs/remediation/tasks/`, and commit what is done and green.
3. Rules that apply to every card: never reimplement a wrapped tool's algorithm; a missing binary/package/weight is a loud preflight failure; any value not produced by upstream carries `method: funsuite-heuristic:<name>` (T01) or is `null`; anything marked *unverified* in the card is verified against the named upstream source before it is coded, never guessed.
4. Every task ends with: its `Verify` commands run and their output reported honestly; docs touched in the card updated; the Conventional-Commits message printed (commit only when asked); the task's status set in `docs/remediation/README.md`.

## Why this card exists (state on 2026-10-01, after T149)

T149 made the antiSMASH parser name each JSON report or region GenBank it could not read, through the channel T141 added: `BaseParser.run_notes()`, recorded by the consolidation in `metadata.tool_runs[<tool>].notes` (the web's zero-BGC notice and dashboard "Tool runs" list show it). Two other parsers still drop input without saying so. Both were probed on 2026-10-01 against the code of `docs-t165-web-small-defects`:

- **FunBGCeX** (`consolidation/parsers/funbgcex.py`, the row loop of `allBGCs.csv`, about line 74): `int(row.get("Start position", 1))` / `int(row.get("End position", ...))` inside `except ValueError: continue`. An `allBGCs.csv` of three rows whose second has `Start position` `abc` gives `['B1', 'B3']`, `run_notes() == []`, and the log prints `Parsed 2 prediction(s)`. The row (a BGC FunBGCeX called) is not a prediction and nothing says so. (`float(sim_score_str)` of the "Similarity score" falls back to `None`, which is a missing optional value, not a dropped row: leave it.)
- **icsbgc** (`consolidation/parsers/icsbgc.py`): `safe_read_json(json_files[0])` and `safe_read_tabular(tsv_files[0])` (`base.py`) log `Failed to read JSON from ...` on a truncated summary and return `None` / `[]`; the parser then returns `[]` with `run_notes() == []` (a truncated `<sample>_ics_summary.json` and no TSV gives `0 predictions`, indistinguishable in the report from the real "the anchor scan found no anchor gene" run, whose note T141 added). The record loop (`_parse_records`, about line 119) does `int(rec.get("start", 1))` inside `except ValueError: continue`, the same silent drop as FunBGCeX.

f-BGM raises on a bad row (`fbgm.py`, `FBGMParser._parse_records`), starfish raises on a bad `hmmsearch` row, and CASSIS, SMIPS, CoreFinder read through `safe_read_json` / `safe_read_tabular`: CoreFinder only annotates (no BGC is lost), and the CASSIS and SMIPS reads are of their run manifests (a missing manifest only changes the method label). Do not widen the card to them without re-probing.

## Task card

**T166 · The FunBGCeX and icsbgc parsers say what they could not read** — S · spec — · depends T149

Files: `src/funsuite_bgc_np/consolidation/parsers/funbgcex.py`, `src/funsuite_bgc_np/consolidation/parsers/icsbgc.py`, `src/funsuite_bgc_np/consolidation/parsers/base.py` (only if both need the reason that `safe_read_json` / `safe_read_tabular` log and discard: T149 read its JSON itself rather than change them, see `AntiSMASHParser._read_report`), `tests/test_consolidation.py`, `docs/step_01_bgc_mining.md` (§4.5, the `notes` bullet), `docs/data_dictionary.md` (§1.D, the `notes` row). No contract change: `notes` is the existing free-form list.

Do:
1. A FunBGCeX row dropped for a non-integer position, and an icsbgc record dropped for the same reason, is a note: the row's `BGC no.` / `cluster_id`, the field and its value, and that it is not a prediction. One sentence per row; keep the `int()` catch as it is (`ValueError` is what `int()` raises).
2. An icsbgc summary that exists and cannot be read (cut or corrupt JSON, bad bytes, an empty file; a TSV the same way) is a note naming the file and the error, said before the parser falls back from the JSON to the TSV; the existing "holds no locus" note stays for a summary that parses as an empty list.
3. Tests: the three-row FunBGCeX file above (two predictions, one note naming `B2` and `abc`); a truncated icsbgc JSON with no TSV (0 predictions, a note naming the file and the error), with a good TSV (predictions from the TSV, the JSON still named); the real fixtures of `tests/fixtures/README.md` for both tools parse with no note.
4. Live check: base and branch on read-only copies of the real FunBGCeX and icsbgc outputs under `~/funsuite-demo/results-full/NC_007199.1/` (same predictions, no new note), then the truncated cases.

Verify: the tests above; the live check; `ruff check src workflow tests`; `ruff check --isolated --select BLE001,S110,S112` on the two parsers (0, or each remaining site says why); `python -m pytest -m "not integration" -q`.

Done when: a FunBGCeX row or an icsbgc record or summary the parser could not read is named in `metadata.tool_runs`, and `Parsed N prediction(s)` can no longer be read as "every row".

Commit: `fix(consolidation): the FunBGCeX and icsbgc parsers name the rows and summaries they could not read`

## Reporting

End with: the `Verify` output (honest, including failures), the docs you updated, the Conventional Commits message, and the status update in `docs/remediation/README.md`.
