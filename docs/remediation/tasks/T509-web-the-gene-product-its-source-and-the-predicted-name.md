# T509 · Web: show the gene product, where it comes from and the predicted name beside it

**Status:** todo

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
