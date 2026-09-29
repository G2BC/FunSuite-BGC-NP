# T127 · Remove the always-empty `MobilomeContext` element fields and their TSV/GFF3/GBK columns (found in T90)

Phase 4 · effort M · depends on: T90, T77; after T107, T108, T109 (`etl.py`, `genome_io.py`), T101 and T95 (contract notes) · spec: —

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

T90 retired the Starship *element* code but left the five element-shaped fields on the model, because removing them is a data-contract change. They are constants:

- `consolidation/models.py:183-187` declares `is_starship_linked: bool` (required), `element_id`, `captain_gene`, `distance_to_bgc: int = -1` and `tir_boundaries`; its docstring (`:172-178`) says they "always stay `False` / `None` / `-1`" because an element call needs at least two genomes (decision 7: one genome per sample). The only producer is `consolidation/merger.py:165` (`is_starship_linked=False`). `nearest_captain` is the one field starfish fills.
- Exports write the constants: the TSV header has `is_starship_linked`, `starship_element`, `starship_distance` (`consolidation/etl.py:519-521`; values `:553-555`, so `False`, `None`, `-1` on every row; the last two columns are not in the dictionary), the GFF3 attributes carry `is_starship_linked=False` (`:577`), and the GenBank writer has a branch that can never run (`consolidation/genome_io.py:742-747`, `if bgc.mobilome.is_starship_linked:` writing `starship_linked`, `starship_element`, `starship_distance`, `captain_gene`).
- The web type repeats them (`web/src/types/bgc.ts:96-108`) and no view reads them (T78/T83); `docs/data_dictionary.md:150,155-159` documents each as "Always ..."; `docs/step_01_bgc_mining.md:225` and the README (`:1048`) mention them; tests pin them: `web/src/tests/dataIngestion.test.mjs:114,136-138,178-185`, `starfishScope.test.mjs:59,87`, `tests/test_consolidation.py:168,191,242-249,277,750-751,763,1186-1190,1327,1361,1438`, `tests/test_consolidator.py:696-700`, `tests/test_chamois.py:344`, `tests/test_ripp.py:248`, `tests/test_step2.py:80,1446`, `tests/test_step3.py:918`, `tests/test_server.py:585`.
- Old reports still load whatever is removed: the model has `extra="ignore"` (`:181`). No fixing commit exists (`8b6c1e5` kept the fields on purpose).

A constant that every consumer must be told to ignore is a trap (a reader takes `is_starship_linked: false` for "checked and not linked"). Removing them is the honest contract.

## Task card

**T127 · Remove the constant Mobilome element fields** — M (mechanical, over the usual file budget on purpose) · spec — · depends T90, T77 (after T107, T108, T109, T101, T95)

Files: `src/funsuite_bgc_np/consolidation/models.py` (`MobilomeContext`), `src/funsuite_bgc_np/consolidation/merger.py`, `src/funsuite_bgc_np/consolidation/etl.py` (TSV header and rows, GFF3 attribute), `src/funsuite_bgc_np/consolidation/genome_io.py` (GenBank writer), `web/src/types/bgc.ts`, `docs/data_dictionary.md` §4, `docs/step_01_bgc_mining.md`, `README.md`, and the tests listed above (`web/src/tests/dataIngestion.test.mjs`, `web/src/tests/starfishScope.test.mjs`, `tests/test_consolidation.py`, `tests/test_consolidator.py`, `tests/test_chamois.py`, `tests/test_ripp.py`, `tests/test_step2.py`, `tests/test_step3.py`, `tests/test_server.py`).

Do (the three contract places change together, `CLAUDE.md`):
1. `MobilomeContext` keeps `nearest_captain` only. Every construction `MobilomeContext(is_starship_linked=False)` becomes `MobilomeContext()`; the tests that build an element-linked context (`test_consolidation.py:242-249`, `:1186-1190`) are removed (they pin fields that no producer can fill).
2. **Old reports load unchanged.** A consolidated JSON written before this card carries the removed keys: `MobilomeContext.model_validate` keeps ignoring them (keep `extra="ignore"` and add a test that loads a report with the old keys, and one that the web's ingestion does not need them).
3. The TSV loses `is_starship_linked`, `starship_element`, `starship_distance`; the GFF3 loses `is_starship_linked=`; the GenBank writer loses the dead branch. State in `docs/step_01_bgc_mining.md` and the commit message that the TSV has three fewer columns (they were constants), for anyone who reads it by position; consumers that read by header name are unaffected. What the TSV/GFF3/GBK do carry about captains (`nearest_captain` columns/attributes, if any) is unchanged.
4. `web/src/types/bgc.ts` drops the fields; `dataIngestion.test.mjs` and `starfishScope.test.mjs` change from "the constants hold" to "the element fields are absent from the type and no view reads a `starship`/`element` field" (keep the scope guard against element-shaped fields in the views).
5. Docs: dictionary §4 loses the five rows and the "always empty" bullet and says a single-genome run delimits no element; the README and Step 1 page follow.

Verify:

```bash
conda activate funsuite-bgc-np
python -m pytest tests/test_consolidation.py tests/test_consolidator.py tests/test_step2.py tests/test_step3.py tests/test_chamois.py tests/test_ripp.py tests/test_server.py -q
python -m pytest -m "not integration" -q
ruff check src workflow tests
npm --prefix web test && npm --prefix web run build
git grep -n -e is_starship_linked -e tir_boundaries -e distance_to_bgc -e "captain_gene" -- . ':!docs/remediation'      # only the old-report load test remains
# an old report still loads: open results written before this change in the API and the web
funsuite view results --host 127.0.0.1 --port 8080 --no-browser --upload-dir "$(mktemp -d)" --log-dir "$(mktemp -d)"
```

Done when: no model, export, type, doc or view carries the five constant fields, a report written before the change still validates and opens in the web, and the tests say so.

Commit: `refactor(contract): remove the constant Starship element fields from MobilomeContext and the TSV, GFF3 and GenBank exports`

## Reporting

End with: the `Verify` output (honest, including failures), the docs you updated, the Conventional Commits message, and the status update in `docs/remediation/README.md`.
