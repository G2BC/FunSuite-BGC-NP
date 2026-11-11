# T780 · Product names: a Family entry under the coverage floor, named "domain-containing protein" or left unnamed? (decided: B, built)

**Status:** done (branch t780-family-entry-under-floor-domain-containing-name; option B, the user's decision of 2026-11-11, built: P18 rule version 5, policies 1.46.0; 268 -> 2 genes that carry a signature and stay unnamed, the 2 explained; 0 of 25,294 genes differ in role, level or class and no name of rungs N0 to N5 changes on the re-run of reconciliation over the 368-Starship batch; verified by the unit tier, ruff and the local CI; the web was not touched; no tree with caches was re-run through the annotators)

**Feature:** BGC Annotate

BGC Annotate · effort S · depends on: T778 (the protein-signature rungs of policy P18) · spec: `docs/bgc_annotate.md` §29 item 15 and §6.2 P18,
`src/funsuite_bgc_np/bgc_annotate/product_names.py` (`_analyse`) · opened by the result of T778: after its rules the only genes that carry a protein signature
and stay "hypothetical protein" are the ones below

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, the spec sections named above and the files listed under **Files**.

## Why this card exists (measured 2026-11-11 with `tests/benchmark/product_name_audit.py`, the 368-Starship batch)

T778 keeps the coverage floor of P18 (`product_family_min_coverage` 0.60): an InterPro **Family** entry whose member signatures cover less of the protein names
nothing as "xxx family protein" (the plan's rule 8: such a family is reached through the gene's Domain, Repeat or superfamily entries). With every proposed row of
the two signed tables read as signed, **268 genes** (94 signatures) still carry a signature and are "hypothetical protein", and **all 268 for this one reason**:
the only signature that could name them is a Family entry (or a PANTHER family with a "family protein" name) that covers under 60 % of the protein. The largest:
IPR027796 OTT_1508-like deaminase (20 genes), IPR009311 interferon alpha-inducible protein IFI6/IFI27-like (19), PANTHER PTHR33481 reverse transcriptase (14),
IPR022190 DUF3716 (13), IPR014942 (10), IPR038883 (9), IPR059509 (8).

The Guidelines (3B, 3A d) say a protein that matches a protein signature is named "xxx domain-containing protein" ("Protein names can be based on a single domain
which does not cover the full length protein"), and the user's requirement (2026-11-11) is that a gene with a signature match is not "hypothetical protein". A family
HMM that matches a part of a protein is a region of that protein: "xxx family protein" would claim the whole, "xxx domain-containing protein" claims the part.

## Options

| | Name | Genes named (of 268) | Cost |
|---|---|---|---|
| A | none: the floor stays and the 268 genes stay "hypothetical protein" (what T778 builds) | 0 | the Done criterion of T778 ("no gene with a signature is unnamed") is met except for these |
| B | the entry's cleaned name as "<name> domain-containing protein" (a DUF entry: "DUF3716 domain-containing protein"), the identifier form of N6c when N6 refuses the name | up to 268, measured when built | one more branch in `_analyse` (a Family entry under the floor takes the Domain path); P18 rule version 5 |
| C | the identifier form only ("PF11001 domain-containing protein") | up to 268 | uninformative names for entries whose own names are fine |

**Recommendation: B.** It follows the Guidelines (3B, 3A d), keeps the floor for the claim it protects ("family protein" for a whole-protein match) and uses InterPro's curated
names where they are clean. A gene that has both a Family entry under the floor and a Domain entry keeps the Domain name (the longer coverage first), as today.

## Task card

**T780 · Name a Family entry under the coverage floor as a domain-containing protein (if the user decides B)** — S

Files:
- `src/funsuite_bgc_np/bgc_annotate/product_names.py` (`_analyse`: the Family loop's below-floor branch)
- `src/funsuite_bgc_np/resources/annotation_policies.yaml` (P18 rule text and `rule_version` 5, policies version)
- `docs/bgc_annotate.md` §29 item 15 and §6.2 P18, `docs/features_and_rules.md` BA-24
- `tests/test_product_names_signatures.py`, `tests/test_product_name_rungs.py` (the floor mutant)

Done when: the audit's "unnamed although the gene carries a signature" is 0 on the 368-Starship batch, with the fixture `family_under_the_coverage_floor` expecting its new name.

Commit: `feat(annotation): name a family entry under the coverage floor as a domain-containing protein`

## Outcome

**Decided (the user, 2026-11-11): option B.** An InterPro Family entry, or a PANTHER family of the signed table with a "family protein" name, that covers under `product_family_min_coverage` (0.60) of the protein names the gene
"<entry's cleaned name> domain-containing protein" ("DUF3716 domain-containing protein"). The user also decided (recorded in T778's file): Domain entries keep InterPro's curated names, organism and virus words included (the
word test stays on Family names only), and no list for refusing an InterPro entry name is added.

**Built** (policy P18 rule version 5, policies 1.46.0; `src/funsuite_bgc_np/bgc_annotate/product_names.py` `_analyse`, `_entry_item(as_part=)`, `_identifier_product(as_part=)`, `_family_name_as_part`):
- A Family entry under the floor (no protein length counts as under it) is a **last resort of rung N6**: used only when no Domain or Repeat entry names the gene (the Domain name is kept even where the Family covers more:
  the real record SSB0005212.1_g01080, DUF6606 against an OTU deubiquitinase A20 family covering 58 % of 1,731 residues); several go in the order of their coverage; no refusal `family_below_coverage` is recorded for an
  InterPro entry that named the gene.
- The tests that refuse a Family name (a toxin, a cluster or an organism word, a founding-member symbol, a name no rule makes clean) apply to it; the gene then takes rung N6c in its **`domain-containing protein` form**: the
  identifier of its Pfam (or NCBIfam, SMART, PIRSF, HAMAP, PANTHER) signature, never a locus tag (2.E: only the "family" qualifier may carry one). A clean under-the-floor name outranks the N6c identifier of a covering
  Family entry whose own name was refused, as a clean Domain entry did.
- A PANTHER or CDD family of the signed table under the floor: its signed name "<stem> family protein" becomes "<stem> domain-containing protein" (still only from a SIGNED row).
- The floor stays for "xxx family protein": only at 0.60 or more (a mutant that drops the floor fails seven tests of the new class and the mutants of both rung test files).
- Docs: `docs/bgc_annotate.md` section 6.2 P18 (rows N6, N6a, N6c) and section 29 item 15 (the T780 bullet, the corrected sentence about refusing names, the measurement), `docs/features_and_rules.md` BA-24, `CLAUDE.md`, the fixture
  README, T778's file (a "Decided" section).

**Measured** (`python tests/benchmark/product_name_audit.py ~/funsuite-batch/starbase-curated-ebc-v0.2/results`, base T778 `592b38d1` against this branch; and `reconcile()` re-run on all 25,294 kept evidence tables):

| | T778 | T780 |
|---|---|---|
| Genes named "hypothetical protein", as built (unsigned tables give no name) | 15,603 (61.7 %) | 15,191 (60.1 %) |
| ... if the PI signed every proposed row | 14,521 (57.4 %) | 14,255 (56.4 %) |
| Genes that carry a signature and stay unnamed | 268 | **2** |
| Genes that differ in role, level or class | | 0 of 25,294 |
| Names of rungs N0 to N5 that change | | 0 of 3,719 |
| Names that change | | 412 genes named that were not (239 by N6, 173 by N6c; 266 if every row were signed) and 5 N6c identifier names replaced by a clean N6 name |

The 2 genes (SSB0005214.1_g01320 and SSB0005275.1_g01220) carry only a PRINTS fingerprint (IPR001301, "Geminivirus AL1 replication-associated protein, CLV type"): the entry name is a founding member's and a fingerprint is no HMM
(2.D), so no identifier form exists. The five replaced names: `PF01915 domain-containing protein` -> `cellulose degradation glycosyl hydrolase 3 domain-containing protein` (4 genes), `PTHR31064 family protein` ->
`cation transporter domain-containing protein` (1). The Mac's partial batch (138 trees, 3,352 genes): 40 genes named by N6 and 19 by N6c, no other change. The ten most frequent new names (as built, genes): `OTT_1508-like deaminase
domain-containing protein` 20, `meiotic drive suppressor kinase domain-containing protein` 20, `casein kinase 1/serine/threonine-protein kinase-like domain-containing protein` 16, `PF08613 domain-containing protein` 15,
`PTHR11750 domain-containing protein` 14, `DUF3716 domain-containing protein` 13, `serine/threonine-protein kinase PAK 3-like domain-containing protein` 12, `PF06140 domain-containing protein` 11,
`nucleotide-binding leucine-rich repeat (NLR)-like domain-containing protein` 10, `PF08843 domain-containing protein` 10.

**For the user.** `OTT_1508-like deaminase` (InterPro IPR027796, 20 genes) carries a locus-tag-like token in InterPro's own entry name; the word test of a Family name does not look for locus tags, so it passes (the Guidelines' 2.E
discourages them outside the "family" qualifier). Treating a token that matches the cleaning rules' identifier patterns like a founding-member symbol would send those genes to "PF... domain-containing protein"; it is a rule,
not a list, and was not built because the decision above did not cover it.

**Decided (the user, 2026-11-11): "keep it".** An InterPro entry name that carries a locus-tag-like token of the family's founding protein
(`OTT_1508-like deaminase`) is kept as InterPro writes it; no rule refuses such a token, and the 20 genes keep
`OTT_1508-like deaminase domain-containing protein`.

**Unverified.** A run that reuses BGC Annotate's caches through the annotators (it needs the installed tools; no annotator's rows change); the web (no web file changed; the rung labels are the same).
