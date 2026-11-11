# T782 · A characterized gene takes its gene symbol and product from the source that records it

**Status:** done (t782-characterized-gene-symbol-and-product-from-the-source, built on T780 `5e494097` and rebased by the orchestrator onto T779 `8dd24377` (the stack T778 → T780 → T776 → T779 → T782; one CLAUDE.md conflict merged word by word); D1-D5 built as decided; verified: `ruff check src workflow tests` 0; unit tier 13,792 passed, with the 2 `test_starbase_batch` Ctrl-C tests failing only when pytest runs backgrounded with SIGINT ignored (43 of 43 pass in the foreground), after four tests that pin the `bgc_annotate` defaults and the job record were given the three new `characterized_*` keys; `npm --prefix web test` 3,627 tests, 3,609 passed, 18 skipped, 0 failed; `npm --prefix web run build` ok; replay of `reconcile()` on the kept 368-Starship batch: 70 genes with a characterized reference, 68 named by N0b, 28 symbols, 0 of 25,294 genes differ in role, level or class; headless-Chrome render of SSB002279.1 light and dark at 1280 and 390 px; unverified: the track popover hover and a full `funsuite bgc-annotate` run's GenBank/GFF3, see Outcome)

**Feature:** BGC Annotate

BGC Annotate · effort M · depends on: T475 / T476 (product names, policy P18), T605 (N1b and the syntenic pairs), T778 and T780 (P18 rule
versions 4 and 5) · spec: `docs/bgc_annotate.md` §29 and §6.2 P18, `docs/features_and_rules.md` BA-24 and BA-37 · opened by the user's
request of 2026-11-11

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, the spec sections named above and the files listed under **Files**.

## The request (the user, 2026-11-11)

"For example: SSB002279.1. 4 characterized genes were found in mibig/funBGCs and probably in Swiss-prot also: g00160 -> afumA (italic);
g00170 -> afumB (italic); g00180 -> afumC (italic); g00190 -> afumD (italic). When characterized genes are found, gene code and gene product
must be retrieved from the source."

This reverses, for characterized genes only, the rule "FunSuite assigns no gene symbol" (T475, decision 58 U3).

## What happens today (measured 2026-11-11, base `aa160648`, the kept EBC batch: 368 curated Starships, 25,294 genes)

SSB002279.1's BGC_001 is an S1 `same_cluster` match to MIBiG BGC0002173 + FunBGCs FBGC00466 (fumihopaside A, *Aspergillus fumigatus* A1163;
relation R2, same species; 4 of 4 reference genes paired, mean identity 0.994, |tau| 1.0). The sources record:

| Gene | FunSuite today (`gene_name` / `product`, source) | FunBGCs (`label` / `name`) | Swiss-Prot Fungi 2026_03 (`gene_names` / RecName) | MIBiG 5.0rc1 |
|---|---|---|---|---|
| g00160 | — / oxidosqualene cyclase (N1b) | afumA / oxidosqualene cyclase AfumA | B0Y565, 98.8 %: afumA / Squalene hopane cyclase afumA | no gene annotation in the entry |
| g00170 | — / cytochrome P450 monooxygenase (N1b) | afumB / cytochrome P450 monooxygenase AfumB | B0Y566, 98.8 %: afumB / Cytochrome P450 monooxygenase afumB | none |
| g00180 | — / glycosyltransferase (N1b) | afumC / glycosyltransferase AfumC | B0Y567, 100 %: afumC / Glycosyltransferase afumC | none |
| g00190 | — / transcription factor (N1b) | afumD / transcription factor AfumD | B0Y568, 100 %: afumD / Zn(2)-C6 fungal-type transcription factor afumD | none |

N1b takes the curated name and the cleaning rules (Guidelines 2.B) strip the symbol. No rung writes a gene symbol. Both values are already
in the kept data:
- the Swiss-Prot gene names are in each `ref_hit` row's `qualifiers.source_details.gene_names`, from `swissprot_fungi.refs.tsv` of the installed
  `refhits`;
- the FunBGCs symbol and product are in the curated table `funbgcs_clusters.jsonl` (`genes[].label`, `genes[].name`) and in T601's curated
  facts (`gene_functions[].name`, `.product`).

So no `funsuite setup` and no new search are needed. MIBiG 5.0rc1 has no `genes` block for BGC0002173. Entries that have one are not read by
the curated tables today; reading them is a `curated_bgc` build change, out of scope here.

**Over the batch** (read-only scripts, session scratchpad `symbols/count.py`, `sp.py`, `sym.py`):
- 8 genes are paired by an S1 curated match (afumA-D on SSB001884.1 and SSB002279.1); all 8 have a FunBGCs symbol and a Swiss-Prot entry at
  >= 95 % identity.
- **72 genes are the same protein as a Swiss-Prot Fungi entry**: best hit at identity >= 0.95 and both coverages >= 0.80. By relation: 69 R2
  (same species), 1 R0, 1 R4 (B0YAH0 pgaB, 100 % identity but another species), 1 not assessed.
  - Today 41 of them are "hypothetical protein", 9 are named by N1, 8 by N1b, 8 by N4, 3 by N6, 2 by N0 and 1 by N5.
  - The 41 are unnamed because N3 transfers a reference name only from a shown activity (T468), and most of these entries record pathway
    membership, phenotype or localisation evidence instead.
  - 29 of the 72 have a Swiss-Prot gene name: afumA-D, hrmB (9 genes), BAS1 (7), PWL2, SPOK3, Vd6LysM, NLP3, pgaB.
  - The others record only ORF names, i.e. the reference strain's locus tags (the HrmA cluster proteins `AFUB_079040` ..., the fgn cluster
    `AFUA_1G00990` ...).

A gene that is the same protein as a characterized one in the same species is that gene (or an allele of it): its name and symbol are its
identity, not a function inferred from homology. That is why the rule below is separate from N3's function transfer.

## Decided (the user, 2026-11-11)

After the five decisions below were explained, the user: "approved". Every decision takes its recommendation: D1 the same protein in the
same species (identity >= 0.95, both coverages >= 0.80, R0-R2) or an S1-paired FunBGCs gene; D2 Swiss-Prot first, then FunBGCs, every
source kept; D3 the source's name verbatim, symbol included, the reference genome's locus tag removed and kept apart; D4 below the
input's own annotation and N0, above every other rung; D5 the symbol only from Swiss-Prot's `GN Name=` or FunBGCs' curated label, in
italics in the web, exported as GenBank `/gene` with `/inference` and a note, GFF3 `gene=`, `genes.tsv` `gene_name` + `gene_name_source`,
read by no role, class, level, flag or conflict.

## Decision needed (answered above)

- **D1. Which genes?** Recommended: a gene whose best Swiss-Prot Fungi hit, or a FunBGCs reference gene paired by an S1 curated match, has
  identity >= 0.95 and query and target coverage >= 0.80, in the same species (taxon relation R0, R1 or R2).
  - The 0.95 is S1's mean-identity floor and the benchmark's neighbour rule.
  - About 70 genes take the product; the 28 with a recorded symbol take the symbol too.
  - Another species (pgaB, R4) or an S2 pair takes neither; it keeps today's name.
  - Alternative: S1 pairs only (8 genes).
- **D2. Which source when several record the gene?** Recommended: Swiss-Prot first (reviewed, its evidence recorded per claim, a pinned
  release), then FunBGCs (the authors' GenBank product). For g00160 that gives "Squalene hopane cyclase afumA", not "oxidosqualene cyclase
  AfumA". Every source's symbol and product are kept beside the chosen one, with their accessions, so the other is never lost.
- **D3. The product text.** Recommended: the source's name verbatim, gene symbol included (the Guidelines' symbol rule 2.B does not apply to
  these genes). Only one thing is removed: a locus tag of the reference genome, which names another genome's gene. For example, "Subtelomeric
  hrmA-associated cluster protein AFUB_079040" becomes "Subtelomeric hrmA-associated cluster protein", with `AFUB_079040` kept apart as the
  reference's locus tag. A name left with nothing informative gives the next rung.
- **D4. Where in the ladder?** Recommended: below the input's own informative product and gene name (identity labels, decisions 34 and 38:
  kept, the reference's shown beside when it differs), and directly below N0 (the Starship component names). Above N1 and every other rung.
  - 2 of the 72 are Starship components today: the HrmA cluster's MYB, A4D9H4, named "Starship MYB (Myb DNA-binding protein)" by N0. They
    keep the N0 name, with the reference's beside.
- **D5. The symbol.** Recommended:
  - Only Swiss-Prot's gene `Name=` (never an ORF name, an ordered locus name or the entry name mnemonic such as `HAC2_ASPFC`) or FunBGCs'
    curated `label`. Never invented, never derived from a product name.
  - Shown in italics in the web, as the fungal convention writes a gene.
  - Written as GenBank `/gene` with `/inference="similar to AA sequence:UniProtKB:<accession>"` (or the FunBGCs protein id) and a `/note`
    naming the source, release, identity and relation.
  - Written as GFF3 `gene=` and `genes.tsv` `gene_name` with a `gene_name_source` column.
  - Roles, classes, levels, flags and conflicts never read it (T475's rule stands).

## Task card

Files (about 15; the contract and the exports make it M):
- `src/funsuite_bgc_np/bgc_annotate/product_names.py` and `naming.py`: the new rung (rule version 6) and the symbol, from the rows'
  `source_details.gene_names` and the curated table; `resources/annotation_policies.yaml` P18.
- `src/funsuite_bgc_np/consolidation/models.py` (`GeneAnnotation`: `gene_symbol`, `gene_symbol_source`, `gene_symbol_evidence`, the reference
  values of every source) -> `web/src/types/bgc.ts` -> `docs/data_dictionary.md` §8 -> `web/src/tests/dataIngestion.test.mjs`
- `bgc_annotate/export.py`, `final_output.py`, `final_gff3.py`, `final_genes.py` (GenBank `/gene`, `/inference`, `/note`; GFF3; TSVs)
- `web/src/utils/annotationRecord.ts` (`geneProduct`, `geneIdentity`: the symbol in italics, with its source) and the gene table's Gene cell
- `docs/bgc_annotate.md` §29 and §6.2 P18, `docs/features_and_rules.md` BA-24 / BA-37, CLAUDE.md where stale
- `tests/test_product_names.py` and a new test with the real cut-down rows of SSB002279.1 g00160-g00190 (Swiss-Prot and FunBGCs), a
  BAS1 gene (Swiss-Prot only), an HrmA cluster protein (no symbol, locus tag removed), pgaB (R4: nothing transferred) and an S2 pair
  (nothing transferred)

Do: build the rung; replay reconciliation on the kept batch (memory file `reconcile-replay-on-kept-trees.md`), base against branch. Report:
- the genes that take a symbol and a product, by source;
- the names that change and the names that stay (the N0 genes);
- zero changes of role, level or class.

Verify: `python -m pytest -m "not integration" -q && ruff check src workflow tests && npm --prefix web test && npm --prefix web run build`,
and a headless-Chrome render of a gene table with a symbol, light and dark.

Commit: `feat(annotation): a characterized gene takes its gene symbol and product from the source`

## Outcome

Built as decided (D1-D5 take their recommendations), stacked on T780 (`5e494097`):

- **The rung.** `bgc_annotate/characterized_gene.py` (pure) finds the sources that record a gene as a characterized gene of the same species: a Swiss-Prot Fungi `ref_hit` (identity >= `characterized_min_identity` 0.95,
  both coverages >= `characterized_min_coverage` 0.80, `taxon_relation` in `characterized_relations` R0-R2; the best one: highest identity, then the closest relation, then the bit score) and a FunBGCs gene an S1
  curated match pairs with the gene (`SyntenicGene.source_label` is new: the pair's own source record must be S1 too) at the same numbers. P18 rung `N0b_characterized_gene` (rule version 6, policies 1.47.0) sits directly
  below N0 and above N1: the source's name verbatim, only the reference genome's locus tag removed (`reference_locus_tags`, the cleaning rules' identifier patterns), a name left uninformative gives the next rung.
  The numbers are `TOOL_DEFAULTS["bgc_annotate"]` (`characterized_*`, in `THRESHOLD_KEYS` so they are in `reconciliation_version`) read through P18's `settings`.
- **The symbol** is Swiss-Prot's `GN Name=` first, then FunBGCs' curated label, each field from the first source that has it; a word that the identifier patterns match (an ORF name) or that holds a blank is no symbol.
  `GeneAnnotation` gains `gene_symbol`, `gene_symbol_source` (`swissprot_fungi:<accession>` / `funbgcs:<protein id>`), `gene_symbol_evidence_ids`, `gene_symbol_inferences` and `characterized_references`
  (`CharacterizedReference`, every qualifying source with its own symbol and product); `gene_name` stays the input's. A Starship component keeps its N0 name and an informative input product wins, with the reference
  recorded beside them. Contract: `models.py` -> `web/src/types/bgc.ts` -> `docs/data_dictionary.md` §8.B, §8.B5, §8.K, §16 -> `dataIngestion.test.mjs`; an older report loads unchanged.
- **Exports.** GenBank `/gene` (only where the CDS and the input have none; the `gene` feature of the locus too), `/inference` (`similar to AA sequence (same species):UniProtKB:<acc>` or `...:FunBGCs:<PROT id>`) and a
  `/note`; annotated GFF3 `gene=` and `gene_source=`; the annotated gene table and the final `genes.tsv` `gene_name` + new `gene_name_source`; the final GFF3 `Name` of the `gene` line. `metadata.reconciliation.product_names`
  counts `genes_with_characterized_reference`, `genes_with_gene_symbol` and `gene_symbol_by_source`.
- **Web.** `utils/annotationRecord.ts` `geneSymbol` / `geneCharacterizedReferences` (the one reader: the T281 scan lists the five fields; `geneIdentity` and the search use the symbol), the gene table's Gene cell (name in
  italics with its source), the evidence drawer (heading in italics, a table of the sources under Rule BA-42: `components/annotation/CharacterizedReferences.tsx`) and the track popover (italic name). The gene table's first column
  is `min-w-[11.5rem]` (a locus tag wrapped at 10 rem once the source line shortened the column's widest row).
- **Docs.** `docs/bgc_annotate.md` §6.2 P18 table and §29 item 16 (D1-D5, the measurement), `docs/features_and_rules.md` BA-42 (+ BA-24), `docs/data_dictionary.md`, `docs/web_app.md`, CLAUDE.md (the "assigns no gene symbol" sentence).
- **Rule-version pins 5 -> 6, each deliberate:** `tests/test_product_names.py:476`, `tests/test_product_name_rungs.py:193` and `:510`, `tests/test_product_names_signatures.py:569`,
  `tests/test_syntenic_ortholog.py:195` and `:226` (plus its rung tuple and the N1b-before-N1 mutant, which now keep N0 and N0b on top).

**Measured** (replay of `reconcile()` on the kept 368-Starship batch, 25,294 genes, read-only, one CPU per code version; the base is T780's `5e494097`, which reproduces role, level and class of 25,294 of 25,294 genes and
T780's names): **70 genes have a characterized reference** (62 Swiss-Prot Fungi alone, 8 Swiss-Prot Fungi + FunBGCs: afumA-D of SSB001884.1 and SSB002279.1; pgaB at R4 and one relation not assessed take nothing, which is why
the card's 72 is 70); **68 take a product from N0b**, **28 take a symbol** (all Swiss-Prot: hrmB 9, BAS1 7, afumA-D 2 each, SPOK3, PWL2, Vd6LysM, NLP3), FunBGCs records the same symbol for the 8 afum genes. Names that change
(old -> new): `HAC6 domain-containing protein` / `YDR124W family protein` / `PF28515 family protein` / `mitochondrial inheritance protein 9 family protein` -> `Subtelomeric hrmA-associated cluster protein` (24 genes),
`HrmA-C domain-containing protein` -> `Hypoxia responsive morphology factor B` (9), `non-specific serine/threonine protein kinase` (ENZYME, N1) -> `Serine/threonine protein kinase` (8), `hypothetical protein` -> `Biotrophy-associated
secreted protein 1` (7) / `Secreted effector PWL2`, `2OG-Fe(II) oxygenase family protein` -> `2-oxoglutarate-dependent dioxygenase` (2), `SDR family oxidoreductase` -> `Short-chain dehydrogenase/reductase` (3), `MFS transporter` ->
`MFS-type transporter` (3), `spore killer domain-containing protein` -> `Meiotic driver SPOK3`, `LysM domain-containing protein` -> `Secreted LysM effector Vd6LysM`, `PF05630 family protein` -> `Type I NLP effector protein 3`, and the
curated names `oxidosqualene cyclase` / `cytochrome P450 monooxygenase` / `glycosyltransferase` / `transcription factor` of afumA-D (N1b) -> Swiss-Prot's `Squalene hopane cyclase afumA`, `Cytochrome P450 monooxygenase afumB`,
`Glycosyltransferase afumC`, `Zn(2)-C6 fungal-type transcription factor afumD`. **Names that stay: the 2 Starship MYB genes (A4D9H4: SSB000395.1_g00130, SSB000597.1_g00130) keep `Starship MYB (Myb DNA-binding protein)`**
with the reference recorded beside it. **0 of 25,294 genes differ in role, level, protein class, subclass, integrity, EC, flags, conflicts or reaction class.** `hypothetical protein`: 15,191 (60.06 %) -> 15,183 (60.03 %);
`tests/benchmark/product_name_audit.py` (signature rungs only) is the same under both commits.

**Verified:** the gates are in the Status line; a headless-Chrome render (SSB002279.1 copy patched with this branch's gene summaries, light and dark, 1280 and 390 px):
the gene names `afumA`-`afumD` are `font-style: italic` with `Swiss-Prot Fungi B0Y565` ... under them, the drawer heading and the references table (8 scoped columns, two rows: Swiss-Prot Fungi then FunBGCs) render, no sideways page
scroll. **Not verified:** the track popover was not hovered in the browser (its italic class is pinned by `frontendGuidelines.test.mjs` and the SSR tests); the GenBank/GFF3 export is checked on cut-down features, not on a
full `funsuite bgc-annotate` run.

**Left out on purpose:** MIBiG (no gene names in the curated tables: reading MIBiG's `genes` block is a `curated_bgc` build change); a `gene=` attribute on the final GFF3's `CDS` line (its `gene` line carries `Name`).
