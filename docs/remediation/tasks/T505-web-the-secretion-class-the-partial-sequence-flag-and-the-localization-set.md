# T505 · Web: show the secretion class, the partial-sequence flag and the localization set where the localization column is shown

**Status:** todo

**Feature:** web · BGC page "BGC Annotate" tab, gene table and gene panel · split off from T481 (annotation pack 2026-10-28, lane Localisation)

Web · effort M · depends on: T481 · spec `docs/bgc_annotate.md` §14.10 · data dictionary §8.B

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md` (the frontend rules and the T281 / T432 paragraphs), the spec section it
names and the files under **Files**. Board protocol as for every card: one task = one branch = one commit in its own worktree; never touch the main
checkout; the running frontend never shows mock data; every UI change keeps the dual-theme, typography and accessibility rules of `AGENTS.md` and extends
`web/src/tests/frontendGuidelines.test.mjs`; set this file's `**Status:**` line.

## Why this card exists

T481 put seven new values on every gene summary of the dataset (`web/src/types/bgc.ts`, `GeneAnnotation`; optional, absent from a dataset written before):
`localization_top`, `localization_set`, `localization_fraction_read`, `localization_partial_sequence`, `gpi_proxy`, `secretion_class` and
`secretion_reasons`. No view shows them: a reader of the BGC page still reads `Extracellular` in the localization cell, which the *R. edulis* comparison
showed is not a secretion call, and a DeepLoc call made from 12 % of a polyketide synthase looks like one made from the whole protein. The values are
exported (`fungi_bgc_annotated_genes.tsv`) and in the dataset the page loads; only the page is missing them. The one-reader rule of T281 holds: the
values are read in `utils/annotationRecord.ts` (`frontendGuidelines.test.mjs` already lists the seven names), and a view gets a view model.

## Task

1. `utils/annotationRecord.ts`: a view of the localization and secretion values of a gene summary, in the states T432 uses (`not_run` for a gene SignalP or
   DeepLoc did not run on, `value`, and `not_recorded` for a dataset written before T481, never "none found"); the words of `secretion_class` and each
   reason are mirrors checked against `docs/bgc_annotate.md` §14.10 by `annotationRecord.test.mjs`, as `ROLE_WORDS` is.
2. The BGC page's gene table: the localization cell says the top label and, behind a button or a title, the set; a call from under half of the protein says
   "from N% of the sequence" in words (never colour alone); a second column or a line under the chip gives the secretion class with its reasons, `gpi_not_assessed` and
   `topology_not_assessed` in their own words ("GPI anchor not assessed: the proxy was never measured", from `metadata.reconciliation.secretion.gpi_proxy`).
3. The gene panel and the Genes tab: the same values, and the proxy's calibration (the PPV, its set and DeepLoc model) read from
   `metadata.reconciliation.secretion` when the dataset has it.
4. Tests: `annotationRecord.test.mjs` (the view over real records of Af293 chromosome 6 or 5, with mutants), `frontendGuidelines.test.mjs` (the components, the
   one-reader scan), `resultStates.test.mjs` (render, no empty component, decision 52).

## Files

`web/src/utils/annotationRecord.ts` · `web/src/components/annotation/GeneRoleTable.tsx` · `web/src/components/annotation/` (the gene panel) · `web/src/tests/annotationRecord.test.mjs` ·
`web/src/tests/frontendGuidelines.test.mjs` · `web/src/tests/resultStates.test.mjs` · `docs/bgc_annotate.md` §14.10

## Verify

```bash
npm --prefix web test
npm --prefix web run build
```

## Acceptance

- A gene of a dataset with the values shows its secretion class and, for a partial call, the share of the protein it rests on; a gene of an older dataset says "not recorded".
- Nothing is drawn empty (decision 52) and no word of the page is invented: each is a mirror of the spec.

Commit: `feat(web): show the secretion class, the partial-sequence flag and the localization set (T505)`
