# T505 · Web: show the secretion class, the partial-sequence flag and the localization set where the localization column is shown

**Status:** done (branch t505-web-secretion-class-and-localization-set, this commit; the three views built on the helper and tested with mutants and over real Af293 records; the server now passes the report's `metadata.reconciliation.secretion` into the dataset; web gates and a headless-Chrome render of the BGC Annotate tab, the evidence drawer and the Genes tab's gene panel, light and dark at 1280 and 390 px; not rendered live: a report of an older vocabulary, SignalP not requested, a Plastid-only call and a proxy that was never measured, which no real tree holds or which a real tree cannot be made to show cheaply: they are rendered over real records in `resultStates.test.mjs`, the derived ones marked)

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

## Outcome

Built on `origin/main` `12812f3c` (round 14, T476 and T484 merged). Web, plus one small server pass-through the card's item 3 needed. No version bumps (vocabulary 1.12.0, policies 1.20.0 unchanged).

**What changed**

- `web/src/utils/annotationRecord.ts` (the one reader): `geneLocalization` (top label, label set, share of the sequence read, the partial flag, a Plastid-only call), `geneSecretion` (class, its words and meaning, reasons, the GPI proxy's reading, DeepLoc Extracellular reported apart), `secretionRecord` (the proxy's minimum PPV, calibration, the run's sentences on its use and the partial-sequence minimum, read from `metadata.reconciliation.secretion`), `geneColumns(bgc, states)` gains a `secretion` column. Three states as T432: `value`, `not_run` (SignalP's recorded state, or the localization annotator's) and `not_recorded`. **`not_recorded` is told by the vocabulary version** (`states.vocabularyVersion`, the last part of the report's `reconciliation_version`, against 1.9.0), because the server dumps a report written before T481 through the current model and its seven keys arrive as null and `[]`: by the gene alone it would read "SignalP did not run". With no version recorded (a dataset from a file) the keys decide. The words are mirrors of spec §14.10 (class meanings are the spec table's cells; the page's class words and reason sentences are a table of the spec's new "The web's words" paragraph; the notes are the spec's, `reconcile.py`'s and the policies' sentences), checked by `annotationRecord.test.mjs`. `percentOfSequence` reproduces the template summary's Python `.0f` (an exact half goes to the even number): `From 48% of the sequence` for 0.475, as the producer's own summary says. `gpi_proxy_not_used` takes the run's own `not used: <why>` sentence when the run records exactly one case, else the generic words.
- `components/annotation/LocalizationSecretion.tsx` (new): the localization cell (top label; `Called: <set>` when several labels; `From N% of the sequence` in words and amber for a partial call), the Secretion cell (a chip with the class's words, reasons under it), `LocalizationDetail` / `SecretionDetail` (the share for every call, the Fast model's reach, the run's partial rule, the proxy's reading, the run's sentences, and behind a native disclosure how the proxy was measured with the "PPV is optimistic" caution) and `GeneLocalizationSecretion` (the gene panel's block). `AnnotationBadges.tsx` has `SecretionChip` (five tones with `dark:` pairs; the class is always its words). `GeneRoleTable.tsx`: a Secretion column drawn only when some gene has a class, otherwise a line says why (`Not recorded` with the vocabulary, or SignalP's recorded state); the drawer and `GeneFeatureTable.tsx`'s selected-gene card (the Genes tab's gene panel) show the same. `BgcAnnotationPanel.tsx` and the Genes tab read the run's record once.
- Server: `pipeline_runner.secretion_record` and one line in `merge_step_reports` copy the report's `metadata.reconciliation.secretion` (a few hundred bytes, unchanged) into the dataset's `metadata.reconciliation.secretion`; nothing else of the report's reconciliation record is copied. Without it the page could not quote the calibration (the dataset did not carry it). `docs/data_dictionary.md` §8.O and `web/src/types/bgc.ts` (`SecretionRecord`) say so; `tests/test_annotation_contract.py` pins it.
- Docs: `docs/bgc_annotate.md` §14.10 ("The web's words" paragraph and tables; the `not_secreted` meaning is now "no SignalP signal peptide and no DeepLoc Extracellular call" instead of "neither"), `README.md`, `CLAUDE.md`, the How to Use page's sentence and the export list's description of the gene table.
- Tests: `localizationSecretion.records.json` (the real served dataset of Af293: BGC_038, BGC_043 and BGC_044 of chromosome 6 and the one ER-retention gene, AFUA_1G15050 of BGC_004 of chromosome 1, with the run's `metadata`); `annotationRecord.test.mjs` (18 new checks over those records and over the real vocabulary-1.5.0 report, 36 new mutants of the helper); `frontendGuidelines.test.mjs` (the new block with the pinned shapes of the cells, the chip tones, the table, the drawer and the panel, 40 mutated sources; the T281 and T432 scans extended); `resultStates.test.mjs` (renders the real components: partial, GPI proxy, helix, ER retention, several labels, Extracellular alone, an older report, SignalP not requested and a never-measured proxy, both derived, a Plastid-only call, derived, a dataset with no calibration record; no empty component).

**Verified**

- Tree: `$SCRATCH/T484/tree-branch` cloned and re-reconciled on its cached rows by this worktree's code (the guarded recipe: `context_ingest,p450,catalytic_integrity,antismash_harvest,merops,tcdb,transcription_factors` allowed to run, CUPP off, nothing heavy ran; 34 s, peak 2.0 GB). The seven T481 fields are identical before and after for all 1,066 genes (745 genes differ in other fields: the products of T475 and T476 that main added to the T484 branch's tree).
- `npm --prefix web test`: 1,950 tests, 1,932 pass, 18 skipped (the same 18 skip on the base), 0 fail. `npm --prefix web run build`: clean. `ruff check src workflow tests`: 0. `pytest -m "not integration"`: 7,558 passed, 127 deselected.
- Live: `funsuite view` from this worktree on the re-reconciled Af293 tree (port 8505), headless Chrome, light and dark, 1280 and 390 px (320 px for one drawer): the BGC Annotate tab of BGC_043, BGC_044, BGC_038 (partial `From 48% of the sequence`, a GPI-anchored `Extracellular` gene as Signal peptide retained, a helix after the signal peptide, several labels, DeepLoc Extracellular only), the evidence drawer of AFUA_6G08510 / AFUA_6G08520 / AFUA_6G09470 / AFUA_1G15050 and the Genes tab's gene panel of AFUA_6G08630 / AFUA_6G09470 / AFUA_6G08510; no sideways page scroll at 320, 390 or 1280 px and no console error from the new components. The base build (`12812f3c`, built from `git archive`) draws no Secretion column.
- A console error appears at 320 px on this branch **and on the base**: `<rect> attribute width: A negative value is not valid`, from a figure of the BGC page, not from these components (they draw no SVG). Written as card T518.

**Not verified live, and why**

- No Plastid-only gene exists in the tree (`plastid_only_genes` 0), no tree has SignalP not requested, none a proxy never measured, and the older-vocabulary report is another tree: each is rendered over a real record in `resultStates.test.mjs`, the derived ones (SignalP not requested, a Plastid-only call, a proxy never measured, a gene the annotator did not search) marked as derived in the tests.
- The disclosure's keyboard ring is pinned by the source scan (the same class pair as the other disclosures), not measured from pixels.

