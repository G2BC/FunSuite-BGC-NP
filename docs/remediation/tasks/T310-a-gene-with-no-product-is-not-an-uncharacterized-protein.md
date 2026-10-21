# T310 · A gene with no recorded product is not "Uncharacterized protein" (web) nor "hypothetical protein" (rebuilt CDS)

**Status:** done (t310-no-product-recorded-is-said-as-such, <this commit>; npm test 1093 tests 0 fail, build, pytest 5039 passed, ruff 0; live A/B against T353's tip on a verification-only variant of NC_007199.1 at 1280 / 390 / 320 px, light and dark: the 43 genes with no product say "No product recorded" in the cell, its title, the row name, the gene panel, the popover and the arrow name, the 311 genes with a product are unchanged; no host genome has a gene with no product, so the variant was needed; the rebuilt-CDS path is unit-tested only)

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

Done on `t310-no-product-recorded-is-said-as-such`, stacked on T353 (`26375aa`, PR #259).

**Web.** `web/src/utils/geneProduct.ts` holds the words, `NO_PRODUCT_RECORDED = 'No product recorded'`. The gene table's Product cell, the
cell's `title` (it was `''`), the row's accessible name (`Inspect gene <name or locus tag>, <product or the words>`, it said
"Uncharacterized"), the gene panel's line, the track arrow's accessible name and the track popover's "Product:" row read
`<gene>.product || NO_PRODUCT_RECORDED`. A gene is still named by its gene name, else its locus tag (T207, T193): only the product part
changed. A label the input gives (NCBI's own `uncharacterized protein`) is the input's and is shown as given.

**Scan.** T353's scan (`labelReads` in `frontendGuidelines.test.mjs`) was extended, not duplicated: `up()` now records what stands in for
a read when it climbs a `||` / `??` or a conditional's branch, `ways()` gives the fallbacks of each way a shown read reaches the page (a
local's every use is one way), and a shown `product` read must end, on every way, in `NO_PRODUCT_RECORDED` imported by that name from
`utils/geneProduct` and declared nowhere in the file (or another product read, checked in its turn). A product shown with no fallback, with
any other one (a literal, `''`, an alias, a local constant, a parameter that shadows it), or only when given (`{gene.product && ...}`)
fails, and so does a placeholder product spelled anywhere in the running app (`uncharacterized`, `hypothetical`, `unknown / unnamed /
predicted / putative protein`, in a string, a template or JSX text). Two tests: the app as it is (6 shown product reads, 4 in the table
and 2 in the track, the exact class strings and names, the helper's value, the data dictionary's words, `_cds_features_from_genes` with no
placeholder outside its docstring) and 22 mutants plus 4 cases the scan must let pass. The T207 pin of the arrow's name and T353's
"stays shown" example now use the helper's words.

**Rebuilt CDS.** `consolidation/genome_io.py::_cds_features_from_genes` (only that function: T309, PR #256, edits other parts of the
file) writes `/product` only when the gene has one; a gene the input gave none gets no `/product` instead of "hypothetical protein", in
`clusters/` and in the all-N stand-ins of `clusters_excluded/`. A labelled gene's qualifiers keep their order, so its lines are
unchanged. The readers of `consolidated/clusters/<id>.gbk`, checked in the installed sources, take nothing from a CDS's `/product`:

- CoreFinder (`third_party/corefinder/source/annotate.py` lines 46-53): `/locus_tag` and `/translation` only.
- CHAMOIS 0.2.2 (`funsuite-chamois`, `chamois/orf.py` lines 177-215, `CDSFinder.find_genes`): `locus_tag`, `transl_table`, `translation`.
- BGC-MAC (`third_party/bgc_annotation/data_preparation/BGC.py` lines 48-66 and 113-141): in the `new` mode FunSuite runs
  (`bgc_mac_map.py` ~1269-1279, `Bgc(path, database="new", ...)`) it reads `protein_id`, `gene`, `locus_tag`, `gene_functions`,
  `gene_kind` and `translation` of a CDS; the first feature's `/product` is read only in its `antismash` mode (line 120-124).
- BiG-SCAPE 2.0.3 (`funsuite-bigscape`): never reads `consolidated/clusters/` (`bigscape.select_bigscape_inputs` leaves out
  `consolidated/`, and the consolidation stages its own candidate records, `stage_predicted_bgcs`); its `/product` reads are on region
  features only (`big_scape/genbank/bgc_record.py` lines 328-381), never on a CDS (`big_scape/genbank/cds.py` lines 211-295:
  `sec_met` for antiSMASH 4, `gene_kind`, `translation`, `transl_table`).
- The MIBiG search (`mibig_blast.py` ~478 and ~532-536: `/translation`, then `/locus_tag`, `/gene`, `/protein_id`) and the CASSIS / SMIPS
  staging (`cassis.py` ~323 `_GENBANK_ID_QUALIFIERS`, ~1418 `/translation`) read the tools' own files and the input, not `clusters/`, and
  no `/product`.

One side effect: CoreFinder's in-consolidation run is reused only when the cluster files' SHA-256 are the same (T105), so a sample with
such a rebuilt CDS runs CoreFinder once more after this change. No host genome has one (below).

**The card's sample does not have the case.** The card said the demo's NC_007199.1 has genes with no product; it has none. Every gene of
every consolidated tree on the host has a product (the T281/T353 NC_007199.1 trees, 0 of 177; NC_007198.1, Rickiella, GCF_000219625.1,
the demo's `results-full`): NCBI labels 43 of NC_007199.1's 177 BGC genes `uncharacterized protein` itself, which is the input's label.
A line-based count of the 9 genomes of `data/genomes/` finds 0 CDS without `/product` (NC_007194.1 1,642 CDS, NC_007199.1 1,248,
Pleurotus albidus 13,836, Rickiella edulis 13,078, GCA_001641265.1 9,405, GCA_014839625.1 8,173, GCF_000002655.1 9,823,
GCF_000219625.1 10,941, GCF_000585535.1 13,421), and Pleurotus albidus' GFF3 carries `product=` on every mRNA, which the FASTA+GFF3
synthesis merges onto the CDS. The live check therefore used a verification-only variant: a copy of T353's NC_007199.1 consolidated
report with the product of those 43 genes set to `null` (sample `NC_007199.1-noproduct`), served beside the unchanged copy.

**Live check** (headless Chrome 155, base = T353's tip `26375aa` built from `git archive` on 8311, branch on 8310, the same Chrome with the
cache disabled; scripts in the scratchpad `T310/web/render.mjs` and `T310/scripts/cmp.mjs`). Pass 1, every BGC of both samples at
1280 px: 354 genes, each read in the gene table (cell, title, row name) and on the track (arrow name). The 43 genes with no product changed
exactly in the product part, 43 times each: cell "Uncharacterized protein" to "No product recorded", title "" to "No product recorded",
row name "..., Uncharacterized" to "..., No product recorded", arrow "..., uncharacterized protein, ..." to "..., No product recorded, ...";
the 311 genes with a product read the same in both builds and show it as given; 0 console errors. Pass 2, BGC_001 and BGC_007 of the
variant at 1280 / 390 / 320 px, light and dark (12 states per build): a Tab, then the keyboard focus on the arrow of a gene with no product,
gives its popover "Product: No product recorded" inside the window; a click on its row gives the gene panel "No product recorded •
Coordinates: ..."; `documentElement.scrollWidth` never exceeds `clientWidth` (desktop and mobile emulation, `innerWidth` equal to the
width); screenshots read as before. Not verified: Firefox and Safari, a screen reader's announcement, the track's SVG export (it renders
the same arrow component), and the rebuilt-CDS path on a real sample (no host genome reaches it; unit-tested only).

**Merge with T309.** `git merge-tree --write-tree --name-only origin/t309-input-annotations-identity-only-everywhere` (`34ccab7`, PR #256) against this branch merges cleanly (exit 0, no conflicted file): the `genome_io.py` change stays inside `_cds_features_from_genes`.

**Follow-up.** T364 (todo): icsbgc's region GenBank still writes `/product="hypothetical protein"`, the locus tag as `/gene` and
"isocyanide synthase" over an anchor's product; no pipeline result reads them.
