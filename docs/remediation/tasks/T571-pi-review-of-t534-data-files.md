# T571 · The PI reviews T534's three data files: the name-to-class table, the EC groups that define a class and the active-site finder's counted domains

**Status:** todo (decision for the principal investigator; split off T534, 2026-10-29)

**Feature:** BGC Annotate · reconciliation P1 (class from a reference) and P16 (`asf`) · board decision 56 (Q2, "the table is the PI's")

Data review · effort S · depends on: T534

## Why this card exists

T534 built the code and left three data files as proposals (`curation_status: proposed`): nothing in them is a measured fact, each is FunSuite's reading of a source.

1. `src/funsuite_bgc_np/resources/refhits/reference_name_to_class.tsv`: eight Swiss-Prot Fungi entries (gliK, gliT, ayg1, arp1, tpcI, tpcK, tpcL, helE), all `proposed`, so **no class is given**.
   Only ayg1 (Q4WZB3) proposes one, `alpha_beta_hydrolase` (Swiss-Prot: "Belongs to the AB hydrolase superfamily"); for the other seven no class of the class map fits the entry's family. To give a
   gene its class: set `status` `signed`, `signed_by`, `signed_on` and a `protein_class` of `annotation_class_map.yaml`; the pipeline's `metadata.reconciliation.reference_class.unmapped` lists
   the 68 E1 references of Af293 (70 genes) still without a class, with the table's row where there is one.
2. `annotation_class_map.yaml` `ec_defines` (`2.1.1.` methyltransferase, `2.4.` glycosyltransferase, `2.5.1.18` glutathione S-transferase, `2.7.8.7` phosphopantetheinyl transferase, `3.4.`
   peptidase): the EC groups whose IUBMB name is the class. Two E1 genes of Af293 get a class from them. Add a group only where the whole EC group is the class (not `ec_prefixes`).
3. `annotation_policies.yaml` P16 `asf.integrity_domains` (KS, AT, ACP, TE): the finder's domains that count toward a gene's integrity and block E1 when degraded. KR and DH are left out
   because the finder's bacterial profiles find no DH triad in 3 of 3 judged *A. fumigatus* domains, and two characterized E1 PKSs of Af293 would lose E1 on it.

## Decide

Per file: accept, correct or reject; sign what is signed. No code change is needed for a row (the table is data, in the reconciliation version); a new class is a class-map change (T348).
