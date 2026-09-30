# T115 · No silent fallback: blind `except` sweep, part 2 (Step 2 structure prediction and the RiPP engine) (found in T63, T44)

Phase 4 · effort M · depends on: T63, T44; after T110 (same file `step2_structure_predictor.py`), and after T113 only if that card is in flight (T113 is decided, decision 19; it is not a prerequisite, so an idle T113 does not block this one) · spec: —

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

Part 2 of 3 of the blind-except sweep (see T114; the findings come from `ruff check --isolated --select BLE001,S110,S112 src workflow tests`). Nearly all of these sites log at DEBUG, which the default INFO level hides, so a failed step disappears into a BGC that simply has no modules or no structure.

`step2_structure_predictor.py`:
- `:272` (reading an antiSMASH region GBK for domains, `except Exception as gbk_err: logger.debug`) and `:421` (parsing an antiSMASH JSON for NRPS/PKS modules, `except Exception as json_err: logger.debug`): a file that cannot be read means the BGC's domains and module predictions are silently missing; the BGC is then routed as if it had none.
- `:2196` (reading `aSDomain` features from a GenBank, `return []` after a debug line): same.
- `:2452` (building the RAIChU cluster from an antiSMASH region) already stores `region_parse_error` and falls back to the harvested catalytic domains; keep, check that the reason reaches the report.
- `:2514` (serialising a cyclic product), `:2539` and `:2551` (drawing the pathway and product SVGs): debug only; a missing SVG or a cyclic product silently absent.
- `:2558`: the outer `except Exception` of the RAIChU structure computation logs at DEBUG and sets `details["error"] = str(exc)`; whether that error reaches the prediction and the report needs checking.
- `:2812`: a RiPP structure prediction failure (`RaichuUnavailableError` is re-raised, which is right) logs at DEBUG and the prediction proceeds without a structure.

`ripp.py`:
- `:38` (matplotlib backend probe, `except Exception: pass`): best-effort by design; narrow to what `matplotlib.use` raises.
- `:110` (inspecting the tailoring machinery of a GenBank, debug) and `:168`/`:170` (extracting smORFs, `continue` then a debug line): a failed GenBank read gives a BGC no precursor candidates without saying so.
- `:391`/`:394`: the RAIChU RiPP assembly stores `result["error"]` and warns; the SVG rendering failure at `:391` only warns.

## Task card

**T115 · Blind-except sweep, part 2: Step 2 and RiPP** — M · spec — · depends T63, T44 (after T110; after T113 only if it is in flight)

Files: `src/funsuite_bgc_np/step2_structure_predictor.py`, `src/funsuite_bgc_np/ripp.py`, `tests/test_step2.py`, `tests/test_ripp.py`, `docs/step_02_structure_prediction.md`; if a typed field is added: `src/funsuite_bgc_np/consolidation/models.py`, `web/src/types/bgc.ts`, `docs/data_dictionary.md`, `web/src/tests/dataIngestion.test.mjs` (together).

The rule for every site in this card: **a failure is loud, or it is recorded with its reason where the reader of the output will see it** (the report's metadata, a warning entry, the job log), and in both cases the code catches the specific exceptions the operation can raise, not `Exception`. A `logger.debug` line is not a record: the default level hides it. A site that is legitimately best-effort (a plotting backend probe) narrows its `except` to what that call raises and says why in a comment. Do not add `# noqa: BLE001` to make a finding go away; a blind catch that stays needs a one-line reason next to it.

Do:
1. For each site above decide: (a) it is an input failure that makes a BGC's prediction incomplete (`:272`, `:421`, `:2196`, RiPP `:110`, `:168`): the reason goes into the BGC's prediction record (a `warnings`/`error` entry on that BGC) **and** the report's `metadata` (a count and the first reasons), and is logged at WARNING; the BGC is still processed, never dropped; (b) it is a rendering or drawing failure (`:2539`, `:2551`, RiPP SVG): recorded per BGC (`svg_error`), logged at WARNING; (c) it is the RAIChU structure step (`:2514`, `:2558`, `:2812`): the failure is in the BGC's `error` field (it exists in the raichu details; check it is written to `step2_predictions.json` and shown by the web Step 2 view), the summary counts BGCs whose structure failed, and `RaichuUnavailableError` still propagates.
2. Narrow each `except` to what the call raises (Biopython parsers: `OSError`, `ValueError`, `KeyError`; JSON: `json.JSONDecodeError`, `OSError`; RAIChU/PIKAChU calls: read what they raise in the installed `funsuite-raichu` env before choosing; an unexpected exception type must propagate rather than be classed as "no data").
3. The matplotlib probe (`ripp.py:38`): catch `(ImportError, ValueError)` (check what `matplotlib.use(..., force=True)` raises) and keep the reason comment.
4. Tests, one per class of site: an unreadable antiSMASH GBK and a malformed antiSMASH JSON give a warning entry in the report and a BGC still present; a failing SVG draw sets `svg_error` and keeps the SMILES; a failing RiPP prediction sets the error field; `RaichuUnavailableError` still stops the run.

Verify:

```bash
conda activate funsuite-bgc-np
python -m pytest tests/test_step2.py tests/test_ripp.py -q
python -m pytest -m "not integration" -q
ruff check src workflow tests
ruff check --isolated --select BLE001,S110,S112 src/funsuite_bgc_np/step2_structure_predictor.py src/funsuite_bgc_np/ripp.py --output-format concise   # 0, or each remaining site carries its reason
S="$(mktemp -d)" && cp -R results/GCA_014839625.1 "$S/" && : > "$S/GCA_014839625.1/antismash/$(ls "$S/GCA_014839625.1/antismash" | grep region | head -1)"   # truncate one region file
funsuite structure "$S/GCA_014839625.1" --log-dir "$S/logs"       # needs FUNSUITE_RAICHU_ENV; the report names the unreadable file
jq '.metadata' "$S/GCA_014839625.1/structures/step2_predictions.json"
```

Done when: no Step 2 or RiPP failure is visible only at DEBUG level, an incomplete input shows in the report next to the BGC it affects, and the remaining `except` clauses are specific.

Commit: `fix(step2): record antiSMASH, RAIChU and RiPP failures in the report instead of debug logs`

## Reporting

End with: the `Verify` output (honest, including failures), the docs you updated, the Conventional Commits message, and the status update in `docs/remediation/README.md`.
