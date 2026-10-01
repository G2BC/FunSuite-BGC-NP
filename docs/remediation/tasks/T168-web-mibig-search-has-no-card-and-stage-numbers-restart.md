# T168 · The MIBiG DIAMOND search has no card, so no Step 1 card is running while it runs; and the consolidation's `Tool i/n` numbers restart at 1 (found in T153)

Phase 4 · effort S · depends on: T153 (`consolidation/etl.py::ConsolidationStages`, `server/job_manager.py`, `server/pipeline_runner.py`) · spec: —

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, and the files listed under **Files**. Do not read the audit report or other task files.

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, and the files the card lists. Do **not** read the audit report, its journals, or other task files.
2. Budget: one task = one branch = one commit. A card lists at most ~10 files; if the work grows beyond that, stop, split the remainder into a new card in `docs/remediation/tasks/`, and commit what is done and green.
3. Rules that apply to every card: never reimplement a wrapped tool's algorithm; a missing binary/package/weight is a loud preflight failure; any value not produced by upstream carries `method: funsuite-heuristic:<name>` (T01) or is `null`; anything marked *unverified* in the card is verified against the named upstream source (fetch it) before it is coded, never guessed.
4. Every task ends with: its `Verify` commands run and their output reported honestly; docs touched in the card updated; the Conventional-Commits message printed (commit only when asked); the task's status set in `docs/remediation/README.md`.

## Why this card exists (state after T153)

T153 made the three consolidation cards (FunSuite Consensus Merger, BiG-SCAPE, CoreFinder) `running` only while their own stage runs. `consolidate_sample` also reports the MIBiG DIAMOND search (`STAGE_MIBIG`) as a tool, so the terminal and the job log show it, but the progress page has no card for it: `PIPELINE_STEPS[0]["alsoRuns"]` names it as a search the stage runs "without a card of its own" (T122). The order of a consolidation is: read the tools' predictions, MIBiG search, BiG-SCAPE, consensus merge, CoreFinder. So between the last mining tool and the start of BiG-SCAPE (the search takes seconds to minutes: DIAMOND over every candidate's proteins) every Step 1 card is `completed`, `bypassed` or `pending` ("Waiting for an earlier tool of this stage") and none reads `running`, although the job is busy. The stub-tools live check of T153 (timeline in its board row) shows that gap.

Two smaller things of the same code:

- The stage numbers of `ConsolidationStages` count the stages of one consolidation (`Tool 1/4` ... `Tool 4/4`), so a `funsuite mine` run prints `Tool 1/1: ANTISMASH` and then `Tool 1/4: MIBiG DIAMOND search ...`, and the web log says `Started Tool: ... (Step 1/4, Tool 1/4)` after `Tool 1/1`. Cosmetic, but it reads as a restart.
- A stage log file (`tool_<i>_<name>.log`) is made per stage; the merge's holds one line.

## Task card

**T168 · Give the MIBiG search a card (or say why not) and continue the tool numbers** — S · spec —

Files: `src/funsuite_bgc_np/server/job_manager.py` (`ALL_PIPELINE_TOOLS`, `PIPELINE_STEPS`), `src/funsuite_bgc_np/server/pipeline_runner.py` (`_map_tool_id`, `_mark_cards_that_will_not_run`, the closing updates after `discover_bgcs`), `src/funsuite_bgc_np/consolidation/etl.py` (`ConsolidationStages`), `src/funsuite_bgc_np/mining.py` (`discover_bgcs`), `tests/test_pipeline_runner.py`, `tests/test_server.py` (the `alsoRuns` assertion, the card counts), `README.md` ("tool-level status matrix across all 22 tools", the progress-page paragraph).

Do:
1. Add a `mibig_blast` card to Step 1 (name "MIBiG DIAMOND search (KnownClusterBlast scoring)"), placed before BiG-SCAPE (the order the consolidation runs them), and remove the MIBiG line from the stage's `alsoRuns`. `_map_tool_id` already returns `None` for `STAGE_MIBIG`: map it to `mibig_blast` (a test keeps `STAGE_*` and the cards together, as T153's does). `skip_mibig_blast` makes the card `bypassed` from the start (`_mark_cards_that_will_not_run`); a consolidation with no candidate to search leaves it `bypassed` with the reason after `discover_bgcs`, never `pending` for ever.
2. Count the cards in the README and the tests that name a number.
3. Decide the numbering: either `discover_bgcs` tells the consolidation how many tools already ran (without adding a name to `CONSOLIDATE_SAMPLE_OPTIONS`, which `mine` validates its keywords against) or the consolidation's lines say they are the consolidation's. Not a new option of `funsuite mine`.
4. Tests: the stub-consolidation test of T153 (`real_consolidation` in `tests/test_pipeline_runner.py`) also reads the new card: `running` while the MIBiG stand-in runs, `completed` with its own time after, `bypassed` with `skip_mibig_blast`.

Verify:

```bash
conda activate funsuite-bgc-np
python -m pytest tests/test_pipeline_runner.py tests/test_server.py tests/test_consolidation.py -q -m "not integration"
python -m pytest -m "not integration" -q
ruff check src workflow tests
npm --prefix web test && npm --prefix web run build
```

Done when: during the MIBiG search of a web job a Step 1 card reads `running`, and `funsuite mine` numbers its tools continuously.

Commit: `feat(web): the MIBiG search has its own progress card and the consolidation's tool numbers continue the mining tools'`

## Reporting

End with: the `Verify` output (honest, including failures), the docs you updated, the Conventional Commits message, and the status update in `docs/remediation/README.md`.
