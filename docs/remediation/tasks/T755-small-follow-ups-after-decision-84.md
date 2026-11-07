# T755 · Small follow-ups after decision 84

**Status:** done (t755-small-follow-ups-after-decision-84, commits 865a4e07, d2e56519, ba9d9d98 and this one; unit tier 13,180 passed / 2 failed (the two Ctrl-C tests of `test_starbase_batch.py`, the known load flake, both pass alone) / 231 deselected, run in a clean worktree of ba9d9d98; ruff 0 (CI ruff 0.16.7); `tests/test_step_words.py` 65 passed; `npm --prefix web test` 3,302 tests, 3,284 pass, 0 fail, 18 skipped; `npm run build` ok; headless Chrome render of the dashboard, the Explorer and both Discovery tables at 1280 and 390 px, light and dark, on the real Af293 tree (53 BGCs) and two derived variants (no summary, failed reconciliation): 48 loads, no sideways scroll, head and rows agree; no `workflow/` or config file changed, so no Snakemake dry run. Unverified: the Discovery tables' failed-reconciliation cells only by the DOM counts, not by a screenshot)

**Feature:** Five steps

Five steps, phase 1 · effort S · depends on: T752 (its branch), T436, T431, T300 · the user, 2026-11-07: "1-4 now"

## The four items

1. **CLAUDE.md's advisory ruff count.** "Verification commands" said ruff's built-in default rules (`ruff check --isolated`) give "~120 findings,
   mostly blind excepts".
2. **The dashboard's BGC Annotate card says "Not computed"** for a sample with no BGC Annotate summary (`AnnotationNotComputed`, found by T436's
   agent). Under decision 73 (T629, T630) only a failure keeps one short line and nothing else is said.
3. **A BGC Annotate column that is empty in every row of a listing table is still drawn** (the BGC Explorer, the dashboard's top hits, the two
   Discovery tables; since T436 item 1 a cell names only a failed reconciliation's recorded cause).
4. **Lines that still name a step by its number** in `docs/data_dictionary.md` and `docs/gene_prediction.md`, and why `tests/test_step_words.py`
   did not catch them.

## Outcome

1. **Measured, not guessed.** With the CI environment's ruff (`ruff==0.16.7`, `~/.cache/funsuite-local-ci/envs/python-*/bin/ruff`) `ruff check --isolated
   src workflow tests` gives **1,421 findings on 2026-11-07** (main plus T752): I001 unsorted imports 418, RUF100 unused `noqa` 252, RUF012 mutable
   class defaults 130, RUF059 99, ISC004 90, C408 45, BLE001 blind excepts 44. CLAUDE.md now says so, with the date, the leading rules and "a snapshot,
   not a target"; the comment above the advisory step of `ci.yml` names the leading rules. The README's CI paragraph and `pyproject.toml` quote no count.
2. **The card.** `BgcAnnotateCard` draws nothing for a sample with no summary and no failure (no "Not computed" sentence, no counts line); a failed
   annotator, a failed reconciliation or summaries the merge could not place keep the card with the existing `AnnotatorStatesPanel`'s one failure
   row. The panel and the card ask one helper, `hasAnnotatorFailures` (`utils/annotationRecord.ts`). `AnnotationNotComputed` stays for the step page.
3. **The column.** `annotateColumnShown(rows, metadata)` (with `annotationCellSays`) is the one decision: the column is drawn only when some row
   has a summary or a failed reconciliation's cause. The Explorer asks it over every row it lists (all pages, so paging cannot change the head), the top
   hits over the seven rows, the two Discovery tables over the dataset; head, cells and the empty row's span (`columnCount`) follow it.
4. **Why the scan missed them.** Not an exclusion, an allow-list entry or a pattern: `NUMBER_ROOTS` was `src`, `workflow` and `tests`. T300 gave the
   docs' prose to T254, which renamed the guides and wrote no scan, and T752's scan reads `docs/` for "Step 0" only. `test_no_doc_names_a_step_by_its_old_number`
   now reads `docs/`, README, CLAUDE.md, AGENTS.md, `NOTICE`, `config/`, `scripts/`, `.github/` and `.tests/` for `Step 1` to `Step 5`. Kept: the step's own
   label (number and ITS title, from the registry: `Step 3 — Chemical Structure`, `Step 3: Chemical Structure`, `Step 3 · Chemical Structure`), three history
   rows of the routing errata and a few quoted fragments (the rule's own example, T180's old tab labels, a verbatim quote of the `admet_ai.yaml` header);
   skipped: `docs/remediation/`, `docs/pipeline_five_steps.md` (history) and `docs/bgc_annotate.md` (its "Names" paragraph declares its own numbering,
   approved as written: T300 item d, 47 lines left). About 50 lines changed: the two docs named (9 + 15 lines), `chemical_structure.md`, `bgc_mining.md`,
   `results_layout.md`, the routing doc, the README, CLAUDE.md, AGENTS.md and `check_host.sh`; one was a real error ("Step 2's mapping" in the Chemical
   Structure guide, the structure step before the renumbering). The scan is proved on the base docs (it fails with the originals), by a planted mutant
   in a doc, a README, a script, CLAUDE.md and the routing doc, by sample lines the pattern sees and leaves, and by a stale-entry check.

## Kept and not done

* `docs/bgc_annotate.md` (6,500 lines, 47 lines naming a step by its number) is outside the scan on purpose; a sweep of it is a separate card if wanted.
* The Help page still says the dashboard card and a cluster's tab "name each annotator ... that the run did not list" (a sentence T629 and T630 left behind); not touched.
