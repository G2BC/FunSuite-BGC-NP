# T509 · Web: show the gene product, where it comes from and the predicted name beside it

**Status:** done (branch `t509-web-gene-product-and-predicted-name`, this commit; web + one server line. Verified: `npm --prefix web test` (1,929 tests, 0 failures, 18 skipped as on the base), `npm --prefix web run build`, the endpoint's tests, `ruff check`, and a real render on Af293 (`GCF_000002655.1`, 1,066 genes reconciled by main's P18) in headless Chrome at 1280 and 390 px in both themes, plus a dataset written before T475. Unverified: a whole-genome dataset's timing of the extra rows in the gene endpoint, and the FunSuite-named product's rows when the evidence tables are missing, which the unit tests cover and the live tree did not exercise)

**Feature:** BGC Annotate · web · split off T475 (annotation pack 2026-10-28, lane Naming)

Web · effort S–M · depends on: T475 (the fields), T476 (fills `predicted_product*`; the page works without it) · spec `docs/bgc_annotate.md` §29, data dictionary §8.B

T475 added the product to `GeneAnnotation` (`gene_name`, `product`, `product_source`, `predicted_product`, `predicted_product_source`,
`predicted_product_evidence_ids`, `predicted_product_rule_version`, `predicted_product_inferences`; typed, optional, in `web/src/types/bgc.ts`) and to the
exports. The web reads none of them yet: the gene table, the gene panel and the track still show `GeneFeature.product`, the input's label as it was
(`utils/geneProduct.ts`, T310: "No product recorded" where the input gave none). The card said the web display is a follow-up web card, outside the pack.

1. **One reader.** `utils/annotationRecord.ts` is the only file whose code reads `.annotation` (T281 scan): add a `geneProduct(annotation)` view
   (`not_recorded` for a dataset written before T475 | `recorded` with `product`, the source in words, `predicted` and `geneName`). No component reads the fields.
2. **Where it shows.** The BGC tab's gene table ("Product" column: the final product, its source under it, the input's gene name where there is one), the gene
   panel (the final product, "kept from the input annotation" / "named by FunSuite: <rule> (<version>)" / "no name", the predicted name beside an input-kept one,
   labelled as a prediction), and the Evidence drawer. A FunSuite-named product says the rule and links the evidence rows it rests on (`predicted_product_evidence_ids`,
   the same table as the other rows). Nothing is drawn for a dataset that records none, and "hypothetical protein" is shown as FunSuite's word (`product_source` `none`),
   never as the input's.
3. **Words.** `product_source` values and the meaning of "input annotation" are mirrors of `models.py` / the dictionary, checked by `annotationRecord.test.mjs`
   as the other vocabularies are. The T310 scan (a placeholder product such as "hypothetical protein" spelled in the running app) may need an entry that lets the one
   constant `NO_NAME_PRODUCT` mirror stand.
4. **Tests.** `annotationRecord.test.mjs` (the view, over the real Af293 records of `geneRole.records.json`-style fixtures and mutants), `frontendGuidelines.test.mjs`
   (the one-reader scan, the new column's header scope, the contrast pairs), and a rendered check at 1280 and 390 px, light and dark.

Acceptance: a dataset from T475 or later shows each gene's product with its source in the gene table and panel; the input's product is shown unchanged where the input
annotated the gene; an older dataset renders as before; `npm --prefix web test` and `npm --prefix web run build` pass.

## Outcome

**Built.** `utils/annotationRecord.ts` gains `geneProduct(gene)` (the card's `geneProduct(annotation)`, taking the gene because no component may read `.annotation`, the T281 scan) and `geneProductMatches`: a
`GeneProductView` that is `not_recorded` (BGC Annotate has no summary of the gene, or its report was written before T475: the input file's label, or `NO_PRODUCT_RECORDED`, as the views always showed) or
`recorded` with the final `name`, its `kind` (`input_annotation` | `funsuite` | `none` | `other`), `sourceShort` / `sourceWords`, what became of the input's label (`inputWords`: not kept, or none given), the
input's `geneName`, and `predicted` (name, rung and its policy P18 label, naming-rule version, evidence ids, INSDC inferences, `relation` `is_product` | `beside_input` | `same_as_input`). Nothing is inferred: a
product with no source (or the reverse) is `not_recorded`, a source or rung the mirrors do not know is shown as recorded, an absent prediction is `predictedNone` only for an input-kept gene.
Components: the gene table's Product cell (`productView.name`, the source under it, wrapping instead of the old `truncate`; its row's accessible name), the gene panel and the evidence drawer
(`components/annotation/GeneProductDetails.tsx`: the source in words, the input's label, the predicted name labelled a prediction, a button to the evidence only where the gene has a summary; the drawer's Product term,
the `/inference` values and "Evidence rows behind the (predicted) name" in the same `EvidenceRowsTable`), the track's popover and arrow name, and the gene table's and the BGC Explorer's searches. "hypothetical protein" is
shown only as the record's word for source `none` (never spelled in the app; the T310 placeholder scan stands), and `annotationRecord.test.mjs` compares the real `none` records with `NO_NAME_PRODUCT` of `models.py`.

**One server change the card did not list, and why.** The rows behind a predicted name are not among the gene's `evidence_ids` (reconciliation lists the rows behind a gene's *values*, and no value reads a name): on Af293,
294 of the 745 genes with a predicted name cite a row outside it. The rows endpoint served only `evidence_ids`, so the drawer could not have shown them and would have said "no row" for ids the tables hold. `gene_evidence_rows`
(`server/annotation_rows.py`) now cites `evidence_ids` then the `predicted_product_evidence_ids` it does not hold, each once (two tests in `tests/test_annotation_rows_endpoint.py`; data dictionary §8.M and §8.B,
spec §29 item 13 and the T350 / T352 paragraph). On the Af293 tree AFUA_1G00920 goes from 4 to 5 served rows and AFUA_1G01010 from 23 to 27; the answer for BGC_001 is 149 rows.

**Tests.** `annotationRecord.test.mjs` (186 tests): the words are models.py's and policy P18's (the three sources, `NO_NAME_PRODUCT`, the six rung labels in order, the dictionary row), 12 real genes of Af293
(`geneProduct.records.json`: kept input with a different, the same and no prediction; a FunSuite name from each rung; `none`, with and without an input gene name) against a hand-written table and against the summary
itself, the edge states (no summary, a summary before T475, no label, a product without a source, an unknown source or rung, a prediction without its source), the invariant that no label, product or predicted name moves a
gene summary or its role (decisions 34 and 38), and 29 mutants of the helper. `frontendGuidelines.test.mjs`: the T281 scan lists the six summary fields, the T310 / T353 scan lets the one reader copy `product` and
`gene_name` into a view through `text()` (and fails a method call, a comparison, a read in another file) with 6 new mutants, the T310 pins now name the view, and a T509 block pins the wiring, the classes in both themes
and the drawer's rows over 26 mutated sources. The mutant loaders of `annotationRecord.test.mjs` and `annotateStates.test.mjs` copy `geneProduct.ts` beside the module they mutate.

**Live check** (scratch tree cloned from T484's Af293 tree and re-reconciled on its cached rows by this worktree's code: policies 1.19.0, 745 of 1,066 genes with a predicted name; served from the worktree on port 8509,
headless Chrome 156): BGC_001_NC_007194.1, genes AFUA_1G00920 (input kept, another name predicted), AFUA_1G00960 (named by FunSuite, N6), AFUA_1G00890 (no name), AFUA_1G01010 (input kept with a gene name). Table cells,
row names, panel, drawer, track popover and arrow names print the product and its source; the drawer lists the 1 and 2 evidence rows behind the names of AFUA_1G00920 and AFUA_1G00960. 1280 and 390 px, light and
dark: no sideways page scroll (`scrollWidth` = `clientWidth`), 0 console errors, every added text at 12.33 px or more and at 6.6:1 or more against its surface. A copy of the tree with the eight product fields removed from
BGC Annotate's report (a dataset before T475) renders the input's labels with no source line, no details block and no Product term, as before.

**Not done.** A "Product" column on the BGC Annotate tab's gene role table (the card lists the gene table of the Genes tab, the panel and the drawer; the drawer is where a gene's name is there). The input's gene name is
shown where it was already (the gene table's first column, the panel's heading) and in the drawer's Product term, not repeated in the Product cell.
