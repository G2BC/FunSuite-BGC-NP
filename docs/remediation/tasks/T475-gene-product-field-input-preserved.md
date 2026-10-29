# T475 · Gene product in Step 2: an informative input product is kept, FunSuite names only the rest, in every export

**Status:** done (t475-gene-product-input-preserved, this commit; unit tier 7,254 passed in three groups (126 deselected: integration and T483's pin that the base already fails), ruff 0, web 1,863 passed / 18 skipped, web build ok; Af293 base-vs-branch A/B on the real cached tree: 795 of 1,066 genes keep their input product byte for byte, 271 `uncharacterized protein` become `hypothetical protein`, nothing else in any gene or BGC summary moves; the web display is card T509, T476 fills the predicted names; the six proposed equivalent names were decided by the user on 2026-10-29, board decision 61, card T523: `curation_status: decided`, file version 1.1.0)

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

## Outcome

**Built (policies 1.17.0).** An informative input product is the gene's `product` verbatim and FunSuite names only the rest; the input `gene` and
`product` stay identity labels (decisions 34 and 38), so nothing in the card contradicts them and no policy reads the product. Spec: `docs/bgc_annotate.md` §29
(the card says "a new §25"; §25 is the ENZYME section since T489, so this is the next free number, §29), `docs/data_dictionary.md` §8.B, §8.I, §8.K.

- **Rule and data.** `bgc_annotate/naming.py` (`UninformativeProducts.judge`, `decide_product`) and `resources/naming/uninformative_products.yaml` (version 1.0.0, `curation_status:
  proposed`): the user's two names, the card's six proposed equivalents (for the user to confirm or trim) and three tight trailing-identifier patterns (a locus-tag-like
  word with an underscore and a digit, a RefSeq protein accession, a GenBank protein accession with its version) besides the gene's own locus tag and protein id. Matching is
  whole-name, case-insensitive, after whitespace normalisation and the removal of trailing identifiers (alone or in parentheses / brackets, repeatedly, never to nothing);
  a missing or blank product, or one that is only the gene's locus tag or protein id, is uninformative; every other product is informative (DUF names and "...domain-containing
  protein" names included, and a bare number after "uncharacterized protein" is not an identifier, so that stays informative: the patterns err toward keeping the input).
- **Contract.** `GeneAnnotation` gets `gene_name`, `product`, `product_source` (`input_annotation | funsuite:<rule> | none`), `predicted_product`, `predicted_product_source`,
  `predicted_product_evidence_ids` and, beyond the card's list, `predicted_product_rule_version` and `predicted_product_inferences` (the GenBank `/note` needs the rule's version and the
  `/inference` values need somewhere to come from: the evidence ids are opaque hashes and the exports read the report alone). All default, so a report written before T475 loads and exports as it
  did (`product` `null` = "not recorded"); the model refuses a product without a source, `none` with another name, a FunSuite-named product that is not the predicted one and an
  `/inference` that is not an INSDC type with a basis. `models.py` -> `web/src/types/bgc.ts` -> data dictionary -> `dataIngestion.test.mjs` (which compares the fields) agree.
- **Reconciliation.** `GeneInput` / `GeneInScope` carry the input `gene_name` / `product` (from the BGC Mining report's `GeneFeature`); `reconcile` calls `naming.decide_product` once per
  gene (also for a gene with no usable translation) and `naming.predict_product`, the one seam, which returns `None` until T476. The list's sha256 is part of `reconciliation_version`, the
  list is a database of the reconciliation tool run, `metadata.reconciliation.product_names` records the split, and `annotation_policies.yaml` is 1.17.0.
- **Exports.** Gene table: `gene_name`, `product`, `product_source`, `predicted_product`, `predicted_product_source` after `protein_id`. GFF3 `CDS`: `product=`, `product_source=`. Cluster GenBank:
  `/product` = the product; `/gene` only from the input (an existing `/gene` is never touched; one is added only where the CDS had none and the input gave a name: 0 times on Af293); for a FunSuite-named CDS
  `/note="product name: FunSuite <rule> (<rule version>)"` and the INSDC `/inference` values; an input-kept CDS gets nothing of the kind. FunSuite writes no `/EC_number` (the accepted ECs are `/fs_ec`,
  T474), so "the EC goes to `/note`" is applied to a `hypothetical protein` with accepted ECs: a `/note` names them and says why. `server/annotation_exports.py` needed no change (it serves the listed files).

**The split under the policy file, Af293** (`GCF_000002655.1`, 1,066 BGC genes of 53 BGCs): **795 informative, 271 uninformative** (Claude Science's regex count was the same); all 271 are exactly `uncharacterized protein`
(the six proposed equivalents match none on Af293, so the user's answer on them changes nothing there); 218 genes have an input gene name. The commonest kept products are "Zn(II)2Cys6 transcription factor" x14,
"putative MFS transporter" x11, "cytochrome P450" x9.

**Acceptance, measured** (the T474 Af293 tree cloned with `cp -c -R`, BGC Annotate run on its caches by the branch and by the base `c56422fa`, `$SCRATCH/T475/scripts/`): all 795 informative genes export the input's product
byte for byte in the gene table, the GFF3 and the cluster GenBank (identical to the consolidation GenBank's own `/product`), with no naming note and no `/inference`; all 271 others export `hypothetical protein`. Base against branch: no field of
any of the 1,066 gene summaries outside the new ones and none of the 53 BGC summaries differs; `reconciliation_version` is the only other change; the BGC table is byte for byte the base's, the GFF3 and the gene table equal it once the new
attributes and columns are removed, and of the 1,066 cluster-GenBank CDS 271 differ, 265 in `/product` only and 6 (AFUA_3G01460, AFUA_4G12010, AFUA_5G12690, AFUA_5G15020, AFUA_6G00310, AFUA_6G09790: `hypothetical protein` with an accepted EC) in `/product`
and one EC `/note`.

**What T476 must fill.** Replace the body of `naming.predict_product(call, gene, res)` (it receives reconciliation's `ProteinCall`, the `GeneInput` and the `Resources`) to return a `naming.PredictedProduct(name, source="funsuite:<rung>",
evidence_ids, rule_version, inferences)`; nothing else is needed for the five predicted fields, `product` / `product_source` (a FunSuite-named gene takes them), the gene table, the GFF3, the GenBank `/note` and `/inference`, and the run summary
(`genes_with_predicted_product`, whose note then drops its "no names yet" clause). P18 itself (rungs, thresholds in `TOOL_DEFAULTS`, `resources/naming/name_rules.yaml` ...) is T476's: `reconcile.parse_resources` requires policies P1-P17 exactly, so T476
extends that check; the policies version it bumps is the next free one after this card's 1.17.0. The new spec section is §29, not §25 (T476's file says §25).

**Not done, and why.** The web does not show the new fields (the card puts it outside the pack): card T509. The list's six proposed equivalents await the user. The per-gene `/inference` strings are validated for form only (T476 builds them from evidence).

**Decided (the user, 2026-10-29; board decision 61; applied by card T523).** The user confirmed the six equivalent names the card proposed
(option A): `conserved hypothetical protein`, `putative uncharacterized protein`, `uncharacterised protein`, `predicted protein`, `unnamed
protein product` and `protein of unknown function` are decided with the two of decision 58 U3. `resources/naming/uninformative_products.yaml`
is version 1.1.0 with `curation_status: decided`, the eight names under `names.decided` and `names.proposed: []`; the loader
(`naming.parse_uninformative_products`) accepts `decided` or `proposed` and requires `decided` exactly when no name is proposed. No product
moves on Af293 (the six match none of its 271 uninformative products); `reconciliation_version` moves because the list's sha256 is part of it.
