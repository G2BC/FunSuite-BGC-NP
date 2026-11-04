# T434 · Chemical Structure: the record says whether the analog-hit, hint and FunBGCeX lookups ran, and the Explorer names its Chemical Structure tools once

**Status:** closed (board review of 2026-11-04, decision 77: its web half conflicts with decision 73, data-first pages; the Python lookup record is not wanted)

**Feature:** Five steps (web)

Web + Python, phase 1 · effort M · depends on: T430 (its branch: `utils/toolStates.ts`, `NothingRecordedLine`, `ToolStateInline`) · decision 52

## Why this card exists

T430 (decision 52: "when a tool is not able to run, this information must be shown in the web interface; do not show empty frontend components") made
the Chemical Structure tab draw a card for a result only. Two things it could not finish with what the producer records:

1. **Three empty lists mean two things.** `analog_hit == []`, `hint_smiles == []` and `funbgcex_ripp_calls == []` are written whether the search found
   nothing or could not run (no MIBiG KnownClusterBlast search ran for the sample, no antiSMASH JSON or region, antiSMASH predicted nothing, no
   FunBGCeX analysis file, no FunBGCeX cluster for the BGC). The web therefore draws no block for them and says, in one plain line
   (`NothingRecordedLine`), that the record holds none and does not say why. Where the answer is "the lookup could not run" a failure is
   invisible, the thing decision 52 forbids; where it is "found nothing" the line is noise.
2. **The Explorer (`#/bgcs`) has no page-level statement.** Its Structure and BGC-MAP columns print a state word per cell (`ToolStateInline`, the
   recorded reason as the tooltip), which is correct but repeats "Not asked" in every row of a sample whose clusters hold no structure; a column
   nobody filled should be said once, above the table, the way `ToolStatesPanel` does on the pages. T431 owns the Explorer's BGC Mining columns and
   the QED / Top Bioactivity cells, so the page-level statement of the whole grid is one decision for both cards.

## Task

1. **Python, small and additive** (`routing_evidence.py` / `chemical_structure.py`, `models.py` -> `bgc.ts` -> `docs/data_dictionary.md` ->
   `dataIngestion.test.mjs`, the way T430 wired `metadata.bgc_map_error`): a record field per lookup saying `searched` (looked up, nothing found) or
   the reason it was not looked up: `metadata.analog_hit_lookup`, `metadata.hint_smiles_lookup`, `metadata.funbgcex_ripp_lookup`, written only when the
   list is empty. `region_hints` already knows its cases (no region file, an unreadable or missing antiSMASH JSON, a region the JSON has no prediction
   for, a prediction antiSMASH left empty); the analog hit needs the BGC Mining report's MIBiG search state (T431 reads it); FunBGCeX's call knows
   whether the analysis file and a cluster exist. Reports from before it keep today's wording.
2. **Web**: `NothingRecordedLine` names each lookup with its state (`Not looked up` with the reason, or `Looked up, nothing found`), and the three
   evidence blocks are unchanged. Add the rows to `toolStates.ts` (`analog_hit`, `antismash_hint`, `funbgcex_ripp_call`) only where the lookup could
   not run: never a row for "found nothing" (a terpene has no hint by nature).
3. **The Explorer**: decide with T431 whether the grid gets one `ToolStatesPanel`-style statement over its Structure and BGC-MAP columns (and whether
   a column nobody filled is dropped), and implement it once.
4. Tests and documentation as T430 did (`chemicalStructure.scenarios.json` gains a real tree whose antiSMASH directory is missing).

Verify: `python -m pytest -m "not integration" -q`, `ruff check src workflow tests`, `npm --prefix web test`, `npm --prefix web run build`, headless Chrome base against branch.

Commit: `feat(web): say whether a Chemical Structure evidence lookup ran`

## Outcome

(empty until the card is run)
