# product_names fixtures (T778)

`signature_genes.json`: the InterProScan `domain` rows of 20 genes of the **368-Starship batch** of 2026-11-05 (FunSuite-BGC-NP v0.2.0, run on the EBC
workstation; the kept results trees `results/<sample>/d_step2_bgc_annotate/evidence/interproscan_ingest.tsv`, InterProScan 6.0.3.0, Pfam 38.2), one gene for each
cause that left a gene named `hypothetical protein` under policy P18 rule version 3 (`docs/bgc_annotate.md` section 29 item 15). Each gene keeps its sample, locus tag,
protein length (residues), the product and `product_source` the kept tree gave it (`kept_product`, `kept_source`) and its `domain` rows with the fields the naming reads
(`evidence_id`, `feature_id`, `feature_label`, `db_name`, `db_version`, `q_start`, `q_end`, `level_hint` and the qualifiers `member`, `interpro`, `interpro_description`,
`interpro_type`). The rows are verbatim; every other row of the gene (MobiDB-lite, COILS and the other annotators') is left out because no naming rung reads it.

Written once by a scratch script from the kept trees (not shipped: the trees are 40 GB). The expected names are written in `tests/test_product_names_signatures.py`,
by hand, from the Guidelines and the plan of the card, never read back from the code.
