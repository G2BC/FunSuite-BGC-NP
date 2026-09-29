# T114 · No silent fallback: blind `except` sweep, part 1 (CoreFinder integration in `etl.py`, `mibig_blast.py`, `bigscape.stage_predicted_bgcs`) (found in T63, T66)

Phase 4 · effort S · depends on: T63, T66; after T108 and T109 (same files: `etl.py`, `bigscape.py`, `mibig_blast.py`) · spec: —

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, and the files listed under **Files**. Do not read the audit report or other task files.

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, and the files the card lists. Do **not** read the audit report, its journals, or other task files. If the card says "spec: C1.3", the task file already embeds that paragraph.
2. Budget: one task = one branch = one commit. A card lists at most ~10 files; if the work grows beyond that, stop, split the remainder into a new card in `docs/remediation/tasks/`, and commit what is done and green.
3. Rules that apply to every card: never reimplement a wrapped tool's algorithm; a missing binary/package/weight is a loud preflight failure; any value not produced by upstream carries `method: funsuite-heuristic:<name>` (T01) or is `null`; anything marked *unverified* in the card is verified against the named upstream source (fetch it) before it is coded, never guessed; a wrapper that cannot run on this host is marked unverified in its docstring and README.
4. Every task ends with: its `Verify` commands run and their output reported honestly; docs touched in the card updated; the Conventional-Commits message printed (commit only when asked); the task's checkbox ticked in `docs/remediation/README.md`.
5. Statuses in `docs/remediation/README.md`: `todo` / `in-progress (branch)` / `done (commit)` / `blocked (why)`.

## Standing rules

never reimplement a wrapped tool's core algorithm; a missing binary/package/weight is a loud preflight failure, never a silent fallback; any value not produced by the upstream tool says so in its `method`/provenance field; a wrapper that cannot be exercised on this host is marked **unverified pending an environment where the real tool is present**. Efforts: S < 1 day, M 1–3 days, L 3–7 days, XL > 1 week.

## Why this card exists (state on 2026-09-29, tip `322d859`)

`ruff check --isolated --select BLE001,S110,S112 src workflow tests` reports 59 findings (T63 pinned the project selection at `E9,F,B,PLE`, so plain `ruff check` stays at 0 and these are advisory). They are the blind `except Exception` / `pass` sites, and each is a place where a failure can turn into a plausible-looking empty result. This is part 1 of 3 (T115 covers Step 2 and RiPP, T116 the web server). Read in the code:

- `consolidation/etl.py:899, 935, 945, 983, 1012` (`integrate_corefinder_results`): reading the CoreFinder summary JSON, its TSV (as a file and as a directory) and the `*_annotations.pkl` each sit in `try: ... except Exception: pass`. A summary that exists but cannot be parsed leaves `regions_data` empty and the function returns 0 (`:1015-1016`); the caller then records `{"status": "completed", "bgcs_enriched": 0}` (`:857-863`). A corrupt or truncated CoreFinder output is indistinguishable from "CoreFinder annotated nothing".
- `mibig_blast.py:420` and `:445` (`translate(to_stop=True)` of a CDS without `/translation`): on failure `trans = ""`, the protein is later dropped as shorter than 10 aa; `:425` (`except Exception: pass` around reading a region's `gbk_path`): the BGC's proteins then come from the next source (assembly slice, then `gene_annotations`), which can be a different protein set. Neither is visible in the summary (T109 adds the counts of dropped queries; this card makes the reason visible).
- `bigscape.py:477` (`stage_predicted_bgcs`, `except Exception: pass` around parsing a raw BGC's own GenBank): failure falls through to slicing the assembly for the same span (`:484-491`), whose record lacks the tool's own region features, so BiG-SCAPE bins and compares a different record than the tool produced, unrecorded.

## Task card

**T114 · Blind-except sweep, part 1** — S · spec — · depends T63, T66 (after T108, T109)

Files: `src/funsuite_bgc_np/consolidation/etl.py`, `src/funsuite_bgc_np/mibig_blast.py`, `src/funsuite_bgc_np/bigscape.py`, `tests/test_consolidation.py`, `tests/test_mibig_blast.py`, `tests/test_bigscape.py`, `docs/step_01_bgc_mining.md`. If a new field goes into a typed record (`metadata.bigscape` is `BigscapeMetadata`, T64; `metadata.corefinder` is free), change `models.py`, `web/src/types/bgc.ts` and `docs/data_dictionary.md` together.

The rule for every site in this card: **a failure is loud, or it is recorded with its reason where the reader of the output will see it** (the report's metadata, a warning entry, the job log), and in both cases the code catches the specific exceptions the operation can raise, not `Exception`. A `logger.debug` line is not a record: the default level hides it. A site that is legitimately best-effort (a plotting backend probe) narrows its `except` to what that call raises and says why in a comment. Do not add `# noqa: BLE001` to make a finding go away; a blind catch that stays needs a one-line reason next to it.

Do:
1. `integrate_corefinder_results`: a summary file that exists and cannot be parsed raises `ValueError` naming the file and the parse error (JSON: `json.JSONDecodeError`/`OSError`; TSV: `csv.Error`/`OSError`/`UnicodeDecodeError`; pkl: `pickle.UnpicklingError`/`EOFError`/`OSError`); `run_and_integrate_corefinder` records that as `status: "failed"` with the message (the existing T42/T105 failure path), never `completed` with 0. A directory with no summary at all stays "nothing to integrate" with that reason.
2. `mibig_blast.py`: a CDS whose translation cannot be derived is listed in the summary (`search.diagnostics` from T109, or `search.queries_skipped`: BGC id, CDS name, reason) and warned once per BGC; an unreadable region GenBank warns with the file and error and says which source replaced it; the specific exceptions are `(OSError, ValueError)` from Biopython's parser and `(TypeError, ValueError, KeyError)` from `feat.extract`/`translate` (check what each call raises before narrowing).
3. `bigscape.py:477`: prefer raising with the file and error. If falling back to the assembly slice is kept for a region that cannot be read, it is recorded per record in `StagingResult` and surfaced in `metadata.bigscape` (typed: three contract places), and the docs say that record differs from the tool's own. Decide with the evidence (what BiG-SCAPE does with each record) and write the reason in the commit message.
4. Tests: a truncated CoreFinder JSON gives `failed` (not `completed`, 0); a CDS that cannot be translated is listed; an unreadable region GenBank is reported; the BiG-SCAPE staging case of item 3.

Verify:

```bash
conda activate funsuite-bgc-np
python -m pytest tests/test_consolidation.py tests/test_mibig_blast.py tests/test_bigscape.py -q
python -m pytest -m "not integration" -q
ruff check src workflow tests
ruff check --isolated --select BLE001,S110,S112 src/funsuite_bgc_np/consolidation/etl.py src/funsuite_bgc_np/mibig_blast.py src/funsuite_bgc_np/bigscape.py --output-format concise   # 0, or each remaining site carries its reason
```

Done when: none of the nine sites swallows a failure silently, a corrupt CoreFinder output no longer reads as a completed run with nothing to enrich, and the three findings' reasons are visible in the outputs the readers use.

Commit: `fix(consolidation): stop swallowing CoreFinder, MIBiG and BiG-SCAPE staging failures`

## Reporting

End with: the `Verify` output (honest, including failures), the docs you updated, the Conventional Commits message, and the status update in `docs/remediation/README.md`.
