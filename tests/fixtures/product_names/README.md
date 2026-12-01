# product_names fixtures (T778)

`signature_genes.json`: the InterProScan `domain` rows of 27 genes (20 of T778, 7 of T780) of the **368-Starship batch** of 2026-11-05 (FunSuite-BGC-NP v0.2.0, run on the workstation
workstation; the kept results trees `results/<sample>/d_step2_bgc_annotate/evidence/interproscan_ingest.tsv`, InterProScan 6.0.3.0, Pfam 38.2), one gene for each
cause that left a gene named `hypothetical protein` under policy P18 rule version 3 (`docs/bgc_annotate.md` section 29 item 15). Each gene keeps its sample, locus tag,
protein length (residues), the product and `product_source` the kept tree gave it (`kept_product`, `kept_source`) and its `domain` rows with the fields the naming reads
(`evidence_id`, `feature_id`, `feature_label`, `db_name`, `db_version`, `q_start`, `q_end`, `level_hint` and the qualifiers `member`, `interpro`, `interpro_description`,
`interpro_type`). The rows are verbatim; every other row of the gene (MobiDB-lite, COILS and the other annotators') is left out because no naming rung reads it.

Written once by a scratch script from the kept trees (not shipped: the trees are 40 GB). The expected names are written in `tests/test_product_names_signatures.py`,
by hand, from the Guidelines and the plan of the card, never read back from the code.

T780 added seven genes of the same batch, cut the same way (`kept_product` / `kept_source` are what the kept trees, policy P18 rule version 3, gave them): a Family entry under the
0.60 coverage floor (`family_under_the_floor_duf`: IPR022190, DUF3716; `family_under_the_floor_name_refused_pfam` and its covering twin
`family_covering_the_protein_name_refused_pfam`: IPR009311 on two genes at 188 and 125 residues), a Domain entry that names the gene although a Family under the floor covers more
(`domain_wins_over_a_longer_family_under_the_floor`), a PANTHER family of the signed table under and at the floor (`panther_family_under_the_floor`,
`panther_family_covering_the_protein`) and the only kind of gene of the batch that still carries a signature and is unnamed (`family_fingerprint_named_after_a_virus_protein`: a PRINTS
fingerprint of a Geminivirus replication protein family, SSB0005214.1_g01320). `family_under_the_coverage_floor` (T778) now names its gene by the identifier of its PANTHER signature.
