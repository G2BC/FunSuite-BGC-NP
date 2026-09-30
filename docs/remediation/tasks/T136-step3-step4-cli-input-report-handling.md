# T136 · `funsuite classify` / `funsuite bioactivity`: a sample with no report ends in a traceback, an absent earlier step is read past in silence, and an empty report says "Run complete" (found in the end-to-end runs)

Phase 4 · effort S · depends on: T118, T119 (`cli.py`; run before T129, the last card of the `cli.py` lane) · spec: —

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, and the files listed under **Files**. Do not read the audit report or other task files.

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, and the files the card lists. Do **not** read the audit report, its journals, or other task files.
2. Budget: one task = one branch = one commit. A card lists at most ~10 files; if the work grows beyond that, stop, split the remainder into a new card in `docs/remediation/tasks/`, and commit what is done and green.
3. Rules that apply to every card: never reimplement a wrapped tool's algorithm; a missing binary/package/weight is a loud preflight failure; any value not produced by upstream carries `method: funsuite-heuristic:<name>` (T01) or is `null`; anything marked *unverified* in the card is verified against the named upstream source before it is coded, never guessed.
4. Every task ends with: its `Verify` commands run and their output reported honestly; docs touched in the card updated; the Conventional-Commits message printed (commit only when asked); the task's status set in `docs/remediation/README.md`.

## Why this card exists (state on 2026-09-30, origin/main `878cf84`)

The first end-to-end session (a NC_007194.1 slice, Steps 1-4) reported that `funsuite classify` and `funsuite bioactivity` "still exit 0 when Step 2 output is missing". Checked today on tiny reports in a scratch directory (`funsuite classify <dir> --skip-bgc-mac --skip-npclassifier --skip-classyfire`, `funsuite bioactivity <dir> --skip-admet-ai`, worktree code), the claim is partly wrong and partly right:

| Input | `funsuite classify` | `funsuite bioactivity` |
|---|---|---|
| a sample directory with no report at all | exit **1**, a raw Python traceback: `FileNotFoundError: Neither step2_predictions.json nor fungi_bgc_consolidated.json found in <dir>` (not a CLI error: `funsuite structure` answers the same case with `parser.error`, exit 2) | exit **1**, the same traceback |
| only `consolidated/fungi_bgc_consolidated.json` (Step 2 never ran) | exit **0**, "Processed 2 BGCs", every structure-derived field null, `metadata.source_file` is the Step 1 report; nothing on the console says Step 2 is absent | exit **0**, "Step 4 Complete: 2 BGC(s) processed; 0 PIKAChU molecular weight(s)" |
| a Step 2 report with `"predictions": []` | exit **0**, "Processed 0 BGCs", "Run complete" | exit **0**, "Step 4 Complete: 0 BGC(s) processed" |

Where it comes from: `cli.py:2812-2816` and `:2930-2941` only test that the path exists. `step3_chemical_classifier.py:780-798` picks the report by a fixed chain (`structures/step2_predictions.json`, then `structures/fungi_bgc_consolidated_with_structures.json`, then `consolidated/fungi_bgc_consolidated.json`) and raises an uncaught `FileNotFoundError`; `:707-748` (`_record_inputs`) raises an uncaught `TypeError`/`ValueError` for a report of another shape. `step4_bioactivity_properties.py:383-401` has the same chain with `classification/step3_classification.json` in front, and `:420-422` reads it.

The fallback itself is documented (`docs/step_03_chemical_classification.md:5`, `docs/step_04_bioactivity_and_properties.md:5`) and useful (a Step 1 report can still be classified by its MIBiG hit and by BGC-MAC), so it stays. What is missing is that the console and the exit status say what was read and what was not. Snakemake cannot reach the first two rows (the rule's inputs are the earlier reports, `workflow/rules/step_03_chemical_classification.smk:6-11`); the web runner runs the steps in-process on the reports it just wrote. Both can reach the third row. A genome with no BGC is a legitimate result (the web app shows a zero-BGC dataset as a truthful state), so **exit 0 stays right for it**; it only has to say so.

## Task card

**T136 · Say which report Steps 3 and 4 read, and fail cleanly when there is none** — S · spec —

Files: `src/funsuite_bgc_np/cli.py` (the `classify` and `bioactivity` handlers), `src/funsuite_bgc_np/step3_chemical_classifier.py`, `src/funsuite_bgc_np/step4_bioactivity_properties.py`, `tests/test_step3.py`, `tests/test_step4.py`, `docs/step_03_chemical_classification.md`, `docs/step_04_bioactivity_and_properties.md`, `README.md` (the Step 3/4 command lines).

Do:
1. One helper per step resolves the input report (the chains above) and raises a dedicated error (a `ValueError` subclass) naming the sample directory, the files it looked for and the command that writes them (`funsuite structure <dir>`, `funsuite classify <dir>`). `cli.py` turns it, an unreadable JSON file and an unrecognised report shape into `parser.error(...)` (exit 2, no traceback), as `funsuite structure` does (`_resolve_consolidated_input`, `cli.py:2185-2199`).
2. When the report that was read is not the previous step's (Step 3 reading a Step 1 report; Step 4 reading a Step 2 or Step 1 report), print one WARNING-level line: which file, which earlier report is missing, and what stays null because of it (Step 3: the SMILES-based NPClassifier and ClassyFire fields; Step 4: every SMILES-based value). The report already records `metadata.source_file`; add a contract field only if the implementer finds it necessary (then change `models.py`, `web/src/types/bgc.ts` and `docs/data_dictionary.md` together).
3. A report with 0 records prints "0 BGCs in <file>: nothing to classify" (Step 4: "nothing to profile") instead of "Processed 0 BGCs" / "Step 4 Complete"; exit 0 is unchanged and documented as intended. A report with records but no SMILES prints "0 of N BGC(s) have a predicted structure: NPClassifier and ClassyFire had nothing to classify" (Step 4: the same for ADMET-AI, PIKAChU and Deep-PK).
4. Tests through `cli.main([...])` with the skip flags for the three inputs above: exit 2, 0, 0; the messages; the fallback warning; a JSON file of another shape gives exit 2 and no traceback.

Verify:

```bash
conda activate funsuite-bgc-np
python -m pytest tests/test_step3.py tests/test_step4.py -q -m "not integration"
python -m pytest -m "not integration" -q
ruff check src workflow tests
# by hand, from a scratch directory (never the repository root: --log-dir defaults to ./logs)
D=$(mktemp -d) && cd "$D"
mkdir -p empty only_step1/consolidated zero/structures
echo '{"bgcs":[{"consolidated_id":"B1","consensus_class":"NRPS"}]}' > only_step1/consolidated/fungi_bgc_consolidated.json
echo '{"predictions":[]}' > zero/structures/step2_predictions.json
for s in empty only_step1 zero; do funsuite classify "$s" --skip-bgc-mac --skip-npclassifier --skip-classyfire --log-dir "$D/logs"; echo "classify $s exit=$?"; done
for s in empty only_step1 zero; do funsuite bioactivity "$s" --skip-admet-ai --log-dir "$D/logs"; echo "bioactivity $s exit=$?"; done
# expected: empty -> exit 2 and a message naming `funsuite structure`; only_step1 -> exit 0 with the fallback warning; zero -> exit 0 with "0 BGCs in ..."
```

Done when: a sample with no report (or an unreadable one) is a clean exit-2 message that names the missing file and the command that writes it; a run that read an earlier step's report says so and says what stays null; a report with no BGC (or no SMILES) says that instead of a success line; exit 0 for a zero-BGC report is documented as intended.

Commit: `fix(cli): funsuite classify/bioactivity fail cleanly without a report and say which report they read`

## Reporting

End with: the `Verify` output (honest, including failures), the docs you updated, the Conventional Commits message, and the status update in `docs/remediation/README.md`.
