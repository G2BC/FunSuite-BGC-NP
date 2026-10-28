# T475 · Gene product in Step 2: an informative input product is kept, FunSuite names only the rest, in every export

**Status:** todo

**Feature:** BGC Annotate · data model and exports · annotation pack 2026-10-28, lane Naming, position 1

Python · effort M · depends on: none (T476 fills the predicted names) · spec §1.4, §2 · comparison row A15

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, the spec sections it names and the files under
**Files**. Board protocol as for every card: one task = one branch = one commit in its own worktree; never touch the main checkout,
`~/funsuite-demo/`, `third_party/` or port 8080; no download or configuration at run time (`funsuite setup` does all of it); a missing
binary, package, weight or database is a loud pre-flight failure, never a silent fallback; an upstream value carries
`method: upstream:<tool>@<version>`, a FunSuite rule `method: funsuite-heuristic:<name>`; every number lives in
`TOOL_DEFAULTS["bgc_annotate"]` or `annotation_policies.yaml`, and a change bumps the policy version; reports written before the
card load unchanged; a card lists about ten files, and if the work grows beyond that, split it; set this file's `**Status:**` line.

## Decided (the user, 2026-10-28; board decision 58)

- **U3** Product naming is a high-priority feature, after EC. Enzyme names come from a specialised enzyme database; the other products are named by a ranked scientific method. **A product already annotated in the input (anything other than 'hypothetical protein' / 'uncharacterized protein') keeps its original product and gene name.**
- Decisions 34 and 38 are unchanged: the input `gene` and `product` stay identity labels. They are never evidence, never set a role, class or level, and are never parsed for function. The only test applied to an input product is the whole-name 'uninformative' match below, which decides **preservation**, not function.
- FunSuite never assigns a gene symbol: `/gene` comes only from the input.

## Why this card exists

- Step 2 writes no product today. `GeneAnnotation` has no product field, and the gene TSV and GFF3 exports carry none.
- The per-cluster GenBank exports copy the input `/product` as given, "uncharacterized protein" included.
- The input labels are held on `GeneFeature.gene_name` / `GeneFeature.product` (`consolidation/models.py:593–602`).
- On Af293 (RefSeq input), 795 of the 1,066 BGC genes carry an informative input product and 271 an uninformative one. This was Claude Science's quick regex count on 2026-10-28; recompute it with the policy file below.
- The most frequent informative names are NCBI PGAP-style: "Zn(II)2Cys6 transcription factor" ×14, "putative MFS transporter" ×11, "cytochrome P450" ×9.
- A genome annotated by BRAKER/Funannotate has mostly uninformative products, and there the predicted names matter.

## Evidence (comparison table `FunSuite_Step2_vs_Redulis_comparison_rows.tsv`, Claude Science, 2026-10-28)

Measured on the existing Af293 Step 2 output (`results/GCF_000002655.1/bgc_annotate`, 23 Oct 2026; policies 1.5.1, sha256 equal
to HEAD `6121227e`) and on the *R. edulis* NMJ514 Methods Report v2. Re-check every line number before editing.

- **A15 · Product names, symbols and inherited compound-specific labels.** FunSuite today: FunSuite writes no product name. GenBank and GFF3 exports add only fs_role, fs_class, fs_subclass, fs_level, fs_integrity, fs_method and a template /note. The summary cites the E1 reference as '<db>:<acc> (<reference name>)', which is attributed and not presented as the gene's name. The eggNOG preferred_name is a qualifier of the primary OG row and a column of the standalone eggnog.tsv; the spec notes 16 numeric preferred names. kegg_ko rows carry no KO definition label. Compound-specific labels can still reach users through the gene 'ec' field (A10) and go_term labels (A05).
  Measured: R. edulis §12 parity emulation: plain Funannotate rules gave 663 symbols on 'hypothetical protein' CDS and 1,158 invented _N suffixes.
  Code: src/funsuite_bgc_np/consolidation/models.py:941; src/funsuite_bgc_np/bgc_annotate/reconcile.py:1000-1003; src/funsuite_bgc_np/bgc_annotate/reconcile.py:1558-1562; src/funsuite_bgc_np/bgc_annotate/eggnog.py:233-237; src/funsuite_bgc_np/bgc_annotate/eggnog.py:589; docs/bgc_annotate.md:2161

## Task

1. **Policy data `resources/naming/uninformative_products.yaml`.** Matching is whole-name and case-insensitive, after whitespace normalisation and removal of a trailing locus tag, protein id or parenthetical id token. The list:
   - the user's two names, "hypothetical protein" and "uncharacterized protein";
   - their equivalents, **proposed for the user to confirm or trim**: "conserved hypothetical protein", "putative uncharacterized protein", "uncharacterised protein", "predicted protein", "unnamed protein product", "protein of unknown function";
   - an empty or missing product, or a product equal to the gene's locus tag or protein id.

   Every other product is informative, DUF names and "...domain-containing protein" names included.
2. **`GeneAnnotation` additions** (defaults keep old reports loadable):
   - `product`: the final name;
   - `product_source`: `input_annotation | funsuite:<rule> | none`;
   - `gene_name`: input only;
   - `predicted_product`, `predicted_product_source`, `predicted_product_evidence_ids`.
3. **The rule.**
   - **Informative input:** `product` is the input product **verbatim** (no cleaning, no case change, no rewording), `product_source: input_annotation`, and `gene_name` is the input gene name.
   - **Otherwise:** `product` is `predicted_product` if T476 gave one, else "hypothetical protein" (`product_source: none`).
   - `predicted_product` is computed for **every** gene (T476), informative-input genes included, and shown beside the input product. It never replaces it.
4. **Exports.**
   - Gene TSV: `product`, `product_source`, `gene_name`, `predicted_product`, `predicted_product_source`.
   - GFF3: `product=`, `product_source=`.
   - Cluster GenBank: `/product` = `product`; `/gene` = input `gene_name` only.
   - For a FunSuite-named CDS: `/note="product name: FunSuite <rule> (<rule version>)"`, plus INSDC-valid `/inference` strings for sources that INSDC recognises (e.g. `similar to AA sequence:UniProtKB:<acc>`, `protein motif:InterPro:<IPR>`).
   - An input-preserved CDS gets nothing added.
   - When `product` is "hypothetical protein" and `ec` is non-empty, the EC goes to `/note`, not `/EC_number` (table2asn `SEQ_FEAT.BadProteinName`; *R. edulis* had 149 such CDS before its names were added).
5. **Until T476 lands,** `predicted_product` is empty. Uninformative inputs show "hypothetical protein"; informative inputs are unchanged.
6. **Tests:**
   - "putative MFS transporter" is kept verbatim;
   - "uncharacterized protein AFUA_1G00910" and "Hypothetical Protein" are uninformative;
   - "DUF3328 domain-containing protein" is kept;
   - a missing product is uninformative;
   - an input `gene_name` is preserved;
   - no symbol is ever invented.

## Files

`src/funsuite_bgc_np/consolidation/models.py` · `src/funsuite_bgc_np/bgc_annotate/naming.py` (new: the preservation rule) ·
`src/funsuite_bgc_np/resources/naming/uninformative_products.yaml` · `src/funsuite_bgc_np/bgc_annotate/reconcile.py` (call) ·
`src/funsuite_bgc_np/bgc_annotate/export.py` · `src/funsuite_bgc_np/server/annotation_exports.py` · `tests/test_product_names.py` ·
`docs/bgc_annotate.md` §2 and a new §25 "Product names" · `docs/data_dictionary.md`

## Verify

```bash
python -m pytest tests/test_product_names.py -q
funsuite bgc-annotate <Af293 run dir>   # check exports: product, product_source columns; cluster .gbk /product
```

## Acceptance

- Every Af293 gene with an informative input product exports that product byte-for-byte.
- The Outcome gives the informative/uninformative split under the policy file.
- A web display of the new columns is a follow-up web card (not in this pack).

Commit: `feat(bgc-annotate): gene product with the input annotation preserved (T475)`
