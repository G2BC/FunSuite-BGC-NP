# T468 · Annotation: a MIBiG gene function recorded by a knock-out alone is no activity assay (decision card)

**Status:** todo (decision needed: does a MIBiG reference whose only evidence is a knock-out or an "other in vivo study" give E1? Found by T445; the recommendation is A)

**Feature:** BGC Annotate

BGC Annotate (Step 2), `reference_homology` · effort S once decided · found by T445 (decision 56, plan section 7 "Q3")

## Why this card exists

- T445 stopped a Swiss-Prot entry from being an E1 reference because of an experiment that shows cluster membership or a phenotype: only an experimentally evidenced *activity* gives E1, and "a knockout phenotype is not enough" for a regulator or a transporter (decision 56).
- MIBiG is read the old way. `refhits_db.parse_mibig` marks a reference `experimental` when its gene function carries any evidence method of the pinned schema (`gene/function.json`: `Activity assay`, `Heterologous expression`, `Knock-out`, `Other in vivo study`), all four treated as experiments. A `Knock-out` says that the gene is needed for a product, which is the cluster-membership evidence T445 removed from Swiss-Prot.
- Measured on the pinned MIBiG 4.0 (908 experimental proteins of 40,007): `Knock-out` alone 497, `Knock-out` with `Other in vivo study` 23, `Other in vivo study` alone 112 (together 632, 70 %); the methods that are assays or expression (`Activity assay`, `Heterologous expression`, alone or together) 276. On the Af293 tree of T445's measurement (29 E1 genes left): 4 rest on MIBiG alone, three of them on a `Knock-out` only (`AFUA_3G12890`, the has cluster's C6 transcription factor, `AFUA_3G12910`, its O-methyltransferase, and `AFUA_3G12960`, its P450), one has an `Activity assay` (`AFUA_8G00540`, psoA).
- The same reading is in two more places that do not give E1: the MIBiG category of a reference is a role vote (P1, E1 candidates only), and T276's known regulators (`resources/tf/known_regulators.tsv`) were chosen by "a FUNCTION comment with `ECO:0000269` that describes a regulator", whose rows are E3 and never E1, so their level does not move.

## Options

- **A (recommended).** A MIBiG gene function is experimental for E1 only when one of its methods is `Activity assay` or `Heterologous expression`. `Knock-out` and `Other in vivo study` stay on the reference as a qualifier (`experimental_claims`-style) and give E3, with the reason on the row and in the summary, as T445 does for Swiss-Prot. Cost: 632 of 908 MIBiG references stop being E1 references; 3 of the 4 MIBiG-only E1 genes of Af293 go to E3 (or E2 where a family and a competent site support it).
- **B.** Leave MIBiG as it is: MIBiG's curators tie a gene to a function with the chemistry of the knock-out's products, which is stronger than a Swiss-Prot sentence's. Cost: the audit's circularity (C03, C05) stays for the 70 %.
- **C.** Knock-out counts for the role vote (E3) and not for E1. Cost: the same as A for the level, plus a rule to keep.

## Do (once decided; A)

1. `refhits_db.parse_mibig`: `experimental` from the methods that are assays; the methods that are not are `experimental_claims` (`knock_out`, `other_in_vivo`) with the reason. Builder version 3 (users re-run `funsuite setup --tools refhits`), `ROWS_VERSION` 3.
2. `reconcile`: the withheld reason is already said in the gene's summary (T445's `e1_withheld`); MIBiG rows get the same qualifier.
3. Docs: spec §17 item 10, the data dictionary, README, CLAUDE.md; the movement table on Af293 (T445's script) and a check of the demoted MIBiG-only genes by hand.

## Verify

```bash
python -m pytest tests/test_annotation_refhits.py tests/test_refhits_claims.py tests/test_annotation_reconcile.py -q
```
