# T775 · The BGC Annotate specification names the steps by their function, and the step-words test no longer exempts it

**Status:** done (t775-bgc-annotate-spec-names-steps-by-function, this commit; unit tier 13,581 passed / 231 deselected / 825 subtests, run in the card's worktree on the base bf744522 plus this change; `tests/test_step_words.py` 65 passed, `test_docs_layout.py` and `test_features_and_rules.py` pass; ruff 0; local CI run by the orchestrator after the push; nothing rendered, docs and one test only)

**Feature:** Five steps

Docs only · effort S · depends on: T755, T300 · the user, 2026-11-10/11, asked "Should the step numbers in `docs/bgc_annotate.md` go?" and, after the
recommendation to replace them, answered: "follow recommendation and resolve it".

## The item

The project writes a step by its function (`CLAUDE.md`, the `tests/test_step_words.py` paragraph; T300, T752, T755): a step number appears only as
the step's own label with its own title, in a UI badge and in the registry. `docs/bgc_annotate.md` was the one guide outside the scan
(`DOC_SKIPPED_PREFIXES`): its "Names (decision 30)" paragraph declared a numbering of its own ("In this file "Step 2" is BGC Annotate and "Step 3" is
Chemical Structure"), approved as written by decision 39 (T300, left-on-purpose item d), and it held 70 numbered mentions ("the union of the Step 1
tools' predictions", "files Step 2 takes only identifiers", "(the old Step 2)").

## Outcome

* Every step number in the prose of `docs/bgc_annotate.md` is now the step's function as `src/funsuite_bgc_np/pipeline_steps.py` spells it:
  64 mentions outside the "Names" paragraph (Step 1: 22, Step 2: 22, Step 3: 14, "Steps 3-5": 2, "Steps 4 and 5": 2, "Steps 2 and 3": 1,
  "Steps 1-5": 1) became BGC Mining, BGC Annotate, Chemical Structure, "Chemical Classification and Bioactivity & Properties", "the records of Chemical
  Structure, Chemical Classification and Bioactivity & Properties" and "five-step output". Only the words of the step names changed (a word-level diff
  of the 49 changed lines shows nothing else): no rule, number, section number or other wording.
* The "Names (decision 30)" paragraph no longer declares a file-local numbering. It says BGC Annotate is the second of the five steps, in order, names
  Chemical Structure as "numbered 2 before the renumbering" (the old "(the old Step 2)") and ends "This file names every step by its function, never by
  its number".
* Kept: the title `# Step 2 — BGC Annotate: specification` and the web tab label `"Step 2: BGC Annotate"` of the web section (item 7 of section 2),
  both a step's own label with its own title (`STEP_LABEL`). The user's verbatim quote of 2026-10-31 (lower case `step 0` and `step 2`) stays as written
  (`ZERO_VERBATIM`).
* `tests/test_step_words.py`: `docs/bgc_annotate.md` is out of `DOC_SKIPPED_PREFIXES` (the docstring that counted the skipped trees follows), and the
  planted-doc test now plants a `docs/bgc_annotate.md` with a `Step 2` / `Step 1` sentence and expects both the file and the finding. The scan over the
  original file fails with 45 lines, over the new one it passes.
* `CLAUDE.md`: the `tests/test_step_words.py` sentence no longer says `docs/bgc_annotate.md` declares its own numbering.

## Kept and not done

* The web section of the specification said the annotation tab is "the first tab" of the BGC page; the order of the tabs changed later (BGC
  Mining is first). The orchestrator corrected it in a second commit ("the second tab, after the BGC Mining tab"; `BGC_TAB_IDS` of
  `web/src/utils/bgcRoute.ts`), verified with `tests/test_step_words.py`, `tests/test_docs_layout.py` and `tests/test_features_and_rules.py` (292 passed).
* `docs/remediation/tasks/T755-small-follow-ups-after-decision-84.md` still says the specification is outside the scan: it is history of that card.
