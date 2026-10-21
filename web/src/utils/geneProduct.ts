/**
 * The words for a gene whose input file records no product label (T310, decisions 34 and 38). A gene's `product` is the label
 * the input file gives it, or `null` when it gives none (`genome_io.extract_gene_identity`): the views showed "Uncharacterized
 * protein" there, a UniProt naming convention that no input said, and the frontend never shows a label nobody recorded. The gene
 * table's cell and row name, the gene panel, the track's popover and the arrow's accessible name all say these words instead,
 * written `gene.product || NO_PRODUCT_RECORDED` where the product is shown (`frontendGuidelines.test.mjs`, T310, fails any other
 * fallback of a product read and any placeholder product spelled in the running app). A gene stays named by its locus tag.
 */
export const NO_PRODUCT_RECORDED = 'No product recorded';
