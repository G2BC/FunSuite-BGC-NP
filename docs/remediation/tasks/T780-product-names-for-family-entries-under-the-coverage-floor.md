# T780 · Product names: a Family entry under the coverage floor, named "domain-containing protein" or left unnamed?

**Status:** todo (a decision for the user, opened by T778; nothing is built)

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
