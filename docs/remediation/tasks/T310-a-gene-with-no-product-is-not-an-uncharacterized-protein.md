# T310 · A gene with no recorded product is not "Uncharacterized protein" (web) nor "hypothetical protein" (rebuilt CDS)

**Status:** todo

**Feature:** Step 1: one run per tool (follow-up of T261)

Web + BGC Mining exports · effort S · depends on: T261 · spec: `AGENTS.md` "Frontend Data Integrity & Mock Data Rule", decisions 34 and 38

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md` and the files listed under **Files**.

## Why this card exists (found while running T261, 2026-10-20)

A gene's `product` is the input file's label or `null` (decision 34, T261; decision 38: an identity label). Where it is `null` the app prints a label nobody recorded:

- `web/src/components/inspector/GeneFeatureTable.tsx`: the Product cell (`{gene.product || 'Uncharacterized protein'}`), the row's `aria-label` (`… ${gene.product || 'Uncharacterized'}`) and the gene panel's line (`{selectedGene.product || 'Uncharacterized protein'}`);
- `web/src/components/visualizer/GenomicTrackCanvas.tsx`: the gene arrow's accessible name (`gene.product || 'uncharacterized protein'`) and the popover's "Product:" row.

"Uncharacterized protein" is a UniProt naming convention, not something the input said; the frontend never shows invented data. The consolidation does the same in a tool input: `consolidation/genome_io.py::_cds_features_from_genes` writes `/product="hypothetical protein"` on a CDS of `clusters/<bgc>.gbk` rebuilt from the consolidated coordinates when the gene has no product (CoreFinder reads only `/locus_tag` and `/translation`, so no result depends on it).

## Task card

Files: `web/src/components/inspector/GeneFeatureTable.tsx`, `web/src/components/visualizer/GenomicTrackCanvas.tsx`, one small pure helper under `web/src/utils/` if two components need the same words, `web/src/tests/frontendGuidelines.test.mjs`, `src/funsuite_bgc_np/consolidation/genome_io.py`, `tests/test_consolidation.py`, `docs/data_dictionary.md` §3 and §12.

Do:
1. Word a missing product as what it is ("No product recorded", the same words in the cell, the panel, the popover and the accessible names), never as a product; keep the T207 and T193 guarantees that name a gene by its locus tag.
2. Leave `/product` off a rebuilt CDS with no product instead of writing "hypothetical protein" (check BiG-SCAPE's and CoreFinder's readers first: neither requires it).
3. Extend the T261 scan of `frontendGuidelines.test.mjs` so no component spells a placeholder product, with mutants; render the gene tab at 1280 / 390 / 320 px, light and dark, on a sample whose genes have no product (the demo's `NC_007199.1` has some).

Verify:

```bash
npm --prefix web test && npm --prefix web run build
python -m pytest tests/test_consolidation.py -q && ruff check src workflow tests
```

Done when: a gene with no recorded product says so, in the app and in the exports, and nothing presents a product the input did not give.

## Outcome

(empty until the card is run)
