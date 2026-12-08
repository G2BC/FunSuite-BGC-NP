# The project's transcription-factor list: validation

Written by `src/funsuite_bgc_np/resources/tf/build_tf_resources.py` (every
validation issue is written here; the answers to the six questions it left are recorded below). It checks
the project's list (`TFs_user_list_20260928.xlsx`, 189 accessions with the proposed roles of the annotation pack's
`tf_domains.tsv`) against the InterPro and Pfam releases the InterProScan run of BGC Annotate reads
(InterPro 110.0, Pfam 38.2: InterProScan 6.0.3.0's
`entries.json` and `pfam_a.dat`). **Nothing was dropped**: every accession is in
`src/funsuite_bgc_np/resources/tf/tf_domains.tsv` with the columns this page summarises, the six that InterPro no longer
holds under the valid accession that stands for each (`replaces` names the workbook's; see *Obsolete accessions of the
workbook*). The transcription-factor annotator and `docs/bgc_annotate.md` §15 say how the list is used.

46 entries and signatures of InterPro, CDD and PANTHER that are not in the workbook were added to the list after it
(see *The signatures added after the workbook*), so the list holds 235 accessions; every other
table and count below is of the workbook's own 189.

## The six questions and what was decided

The recommendations were accepted instead of waiting for the maintainers.
The sixth question was answered.
Where no recommendation is written, the resource stays as built; that is said here, never guessed.
A later review asked what those answers left open (the status of rows 4 and 5, the table of row 6); the maintainers
answered it, and the table says so where it applies.

| # | question | decided | effect on the resources |
|---|---|---|---|
| 1 | IPR012294 (deleted, only member SSF55945 integrated nowhere) | keep matching it through SSF55945, `conditional` | none then; the row is named by IPR012295, the TBP domain superfamily entry, and still matches SSF55945 (`replaces` IPR012294; see *Obsolete accessions of the workbook*) |
| 2 | IPR012340 (in the workbook's Shelest sheet, not in Shelest 2017's Table 1) | the maintainers' own addition: keep it, source `PI` | its `source` is `PI` (it was `Shelest2017`) |
| 3 | the 14 homologous superfamilies, seven of them not `conditional` | keep the confirmed roles | none |
| 4 | `te_domains.tsv` | stays as its recorded query built it; that answer stands for the maintainers' confirmation | the 147 rows' `curation_status` is `confirmed` (it was `proposed`) |
| 5 | LovE has no known-regulator entry | add Q9Y7D3 (*Aspergillus terreus*) with a citation; the rest of the question (every characterized ortholog or one organism per seed; the optional `funregulation` lists) has no recommendation written and stays as built | one entry added to `known_regulators.tsv` (60 kept, 33 left out); every other row is unchanged. The rows were `auto` then; they say `reviewed` since the list was read (`docs/bgc_annotate.md` §23 item 25) |
| 6 | genome-wide family counts once InterProScan runs on BGC proteins only | the BGC-gene counts are enough | none to the resources: no genome-wide domain source is added. The annotator's `interproscan_run` counts table, byte for byte the `bgc_genes` one, is dropped |

## Roles

The roles are the maintainers' proposed ones, **confirmed as proposed**: `tf_role` equals
`tf_role_proposed` on every row and `curation_status` is `confirmed`.

| | `dbd` | `coregulator` | `conditional` | all |
|---|---|---|---|---|
| Shelest2017 | 50 | 14 | 15 | 79 |
| PI | 0 | 0 | 1 | 1 |
| MycoCosm | 36 | 41 | 32 | 109 |
| all | 86 | 55 | 48 | 189 |

The source of IPR012340 is `PI`: the maintainers' own addition to the Shelest sheet (question 2; see *The list and its sources*). It is still one of the workbook's 80 Shelest-sheet rows.

Every `conditional` entry (it never makes a protein a transcription factor on its own):

| accession | list | name (the list's) | flags |
|---|---|---|---|
| IPR000571 | Shelest2017 | Zinc finger, CCCH-type | rna_binding |
| IPR001878 | Shelest2017 | Zinc finger, CCHC-type | rna_binding;te_confusable |
| IPR002059 | Shelest2017 | Cold-shock protein, DNA-binding | rna_binding |
| IPR002653 | Shelest2017 | Zinc finger, A20-type | - |
| IPR005011 | Shelest2017 | SART-1 protein | splicing |
| IPR007396 | Shelest2017 | Negative transcriptional regulator | enzyme_fold |
| IPR009057 | Shelest2017 | Homeodomain-like | superfamily_suspected;te_confusable |
| IPR009061 | Shelest2017 | Putative DNA binding | superfamily_suspected |
| IPR009395 | Shelest2017 | GCN5-like 1 | name_confusable |
| IPR010666 | Shelest2017 | Zinc finger, GRF-type | enzyme_fold |
| IPR010921 | Shelest2017 | Trp repressor/replication initiator | superfamily_suspected |
| IPR010982 | Shelest2017 | Lambda repressor-like, DNA-binding | superfamily_suspected |
| IPR010985 | Shelest2017 | Ribbon-helix-helix | superfamily_suspected |
| IPR012295 | Shelest2017 | Transcription factor TFIID, C-terminal/DNA glycosylase, N-terminal | superfamily_suspected;enzyme_fold |
| IPR016177 | Shelest2017 | DNA-binding, integrase-type | superfamily_suspected;te_confusable |
| IPR012340 | PI | Nucleic acid-binding, OB-fold | superfamily_suspected;enzyme_fold |
| PF00097 | MycoCosm | Zinc finger, C3HC4 type (RING finger) | - |
| PF00313 | MycoCosm | 'Cold-shock' DNA-binding domain | rna_binding |
| PF00397 | MycoCosm | WW domain | - |
| PF00498 | MycoCosm | FHA domain | - |
| PF00583 | MycoCosm | Acetyltransferase (GNAT) family | sm_enzyme_confusable |
| PF00642 | MycoCosm | Zinc finger C-x8-C-x5-C-x3-H type (and similar) | rna_binding |
| PF00643 | MycoCosm | B-box zinc finger | - |
| PF00651 | MycoCosm | BTB/POZ domain | - |
| PF00989 | MycoCosm | PAS fold | - |
| PF01125 | MycoCosm | Pre-mRNA-splicing factor BUD31 | splicing |
| PF02373 | MycoCosm | JmjC domain, hydroxylase | sm_enzyme_confusable |
| PF03343 | MycoCosm | SART-1 family | splicing |
| PF03660 | MycoCosm | PHF5-like protein | splicing |
| PF03914 | MycoCosm | CBF/Mak21 family | name_confusable |
| PF04299 | MycoCosm | Putative FMN-binding domain | enzyme_fold |
| PF07691 | MycoCosm | PA14 domain | - |
| PF08445 | MycoCosm | FR47-like protein | sm_enzyme_confusable |
| PF11831 | MycoCosm | pre-mRNA splicing factor component | splicing |
| PF12171 | MycoCosm | Zinc-finger double-stranded RNA-binding | rna_binding |
| PF12874 | MycoCosm | Zinc-finger of C2H2 type | rna_binding |
| PF13302 | MycoCosm | Acetyltransferase (GNAT) domain | sm_enzyme_confusable |
| PF13385 | MycoCosm | Concanavalin A-like lectin/glucanases superfamily | sm_enzyme_confusable |
| PF13445 | MycoCosm | RING-type zinc-finger | - |
| PF13508 | MycoCosm | Acetyltransferase (GNAT) domain | sm_enzyme_confusable |
| PF13523 | MycoCosm | Acetyltransferase (GNAT) domain | sm_enzyme_confusable |
| PF13527 | MycoCosm | Acetyltransferase (GNAT) domain | sm_enzyme_confusable |
| PF13639 | MycoCosm | Ring finger domain | - |
| PF13673 | MycoCosm | Acetyltransferase (GNAT) domain | sm_enzyme_confusable |
| PF13920 | MycoCosm | Zinc finger, C3HC4 type (RING finger) | - |
| PF13923 | MycoCosm | Zinc finger, C3HC4 type (RING finger) | - |
| PF14608 | MycoCosm | RNA-binding, Nab2-type zinc finger | rna_binding |
| PF14634 | MycoCosm | zinc-RING finger domain | - |

## The signatures added after the workbook

The list holds 46 entries and signatures that are not in the workbook: `source` `PI`, role `dbd`,
`curation_status` `confirmed`, appended after the workbook's rows (the workbook is not changed and `check_workbook` still
compares the workbook's two sheets). A protein that carries one gets the TF call and the role `regulation` through P12, as one that
carries a Pfam or InterPro entry of the workbook does. Seven decisions apply:

1. **The signatures InterPro has not integrated** (4 signatures of CDD and PANTHER):
   the bZIP domains cd14688 and cd14686, the fungal TF middle homology region cd12148 and the Zn(II)2Cys6 transcription factor
   family PTHR47785. The two flagged `tf_specific_non_dbd` find no DNA-binding domain (the middle homology region is TF-specific, and
   the PANTHER family is a whole-protein assignment), so a call that rests on them alone is a TF call at E3, as one on PF04082 or
   PF11951 alone is, and keeps P12's review flag `tf_without_dbd_check_gene_model`.
2. **Group A of the mined candidates** (`mine_tf_candidates.py`, "follow all recommendations"; 12 rows): whole-protein transcription-factor families,
   four InterPro entries (IPR051059 verF-like, IPR040167 CP2-like, IPR039355 GATA, IPR050987 ABC-transporter-regulating
   transcription factor-like), their PANTHER member families (PTHR40626, PTHR11037, PTHR10071, PTHR46910) and four PANTHER families
   no InterPro entry integrates (PTHR37012 and PTHR40618, B-ZIP; PTHR37540, ACR-2; PTHR23235, Kruppel-like). Each is `dbd` with the
   flag `tf_specific_non_dbd`, the treatment of PTHR47785: TF-specific, not DNA-binding. A member family is listed beside its entry
   (`integrated_in`), as the workbook lists a Pfam family beside its InterPro entry, so the two are one family on a protein.
3. **Group B** (2 rows): the DNA-binding homologous superfamilies IPR036864 (Zn(2)-C6 fungal-type DNA-binding domain
   superfamily) and IPR046347 (basic-leucine zipper domain superfamily), `dbd` with the flag `superfamily_suspected` that the list's
   superfamily `dbd` entries carry (IPR008917, IPR008967, IPR010919, IPR016032), and the issues `homologous_superfamily` and
   `superfamily_role_kept_dbd` the workbook's superfamilies carry; with `tf_superfamily_only_counts_as_dbd` true, a
   DNA-binding superfamily counts by itself. Their member signatures SSF57701, G3DSA:4.10.240.10 and SSF57959 are integrated in them
   in InterPro 110.0, so a match carries the entry and they have no row of their own.
4. **The AflR region** (1 row): the InterPro entry IPR013700, "Aflatoxin regulatory protein", with the Pfam family PF08493 it integrates
   (a Pfam 38.2 family of type Family; only the entry has a row, because a match carries the entry). InterPro's words: "This domain is
   found in the aflatoxin regulatory protein (AflR) and related fungal sequences ... It occurs together with the fungal Zn(2)-Cys(6)
   binuclear cluster domain". `dbd` with the flag `tf_specific_non_dbd`, the treatment of the middle homology region (cd12148, PF04082): a
   TF-specific region beyond the DNA-binding domain, not DNA-binding itself. It is **not** read as a fungal-specific domain by the
   Zn(2)Cys(6) subtype: InterPro describes the middle homology region (IPR007219) as present "in the large family of fungal zinc cluster
   transcription factors", and this one as a domain of AflR "and related fungal sequences".
5. **The later review** (19 rows): the domains
   behind the reviewed fungal transcription factors of UniProtKB/Swiss-Prot 2026_04 the list did not find (it found 225 of the 243 with
   experimental evidence of DNA-binding transcription factor activity) and behind genes of the kept runs. Three DNA-binding domain
   entries, `dbd` with no flag: the HMG box IPR009071 (the list held its two Pfam models alone, which are integrated in it, so they and
   the entry are one family now), the velvet domain IPR037525 and the SPT23/MGA2 DNA-binding domain IPR057962. Nine family entries or
   regulatory regions, `dbd` with `tf_specific_non_dbd` (the treatment of group A): the velvet factor IPR021740, the WOPR family IPR018608,
   AFT IPR014842, Vhr IPR007147, kpeA/SAT20 IPR052973 and its C-terminal domain IPR060413, DbaG IPR053175, IPR053261 and the PANTHER
   family PTHR45093 (Mss11, Flo8). Seven DNA-binding homologous superfamilies, `dbd` with `superfamily_suspected` (the treatment of group B):
   APSES IPR036887, NHR/GATA-type IPR013088, HMG box IPR036910, helix-loop-helix IPR036638, C2H2 IPR036236, NDT80 IPR037141 and velvet
   IPR038491. The MADS-box superfamily IPR036879 the review held back is **not** added: it alone would make 113 genes of the kept
   Starships regulators, whose only match is that fold model. Each is a row `accepted` (group `T817`) of `tf_candidate_decisions.tsv`.
6. **Two regulator families checked against the literature** (2026-12-02; 2 rows): the Upc2/Ecm22 sterol regulatory family IPR053157 (PANTHER
   PTHR47784; Vik and Rine, Molecular and Cellular Biology 2001, doi:10.1128/MCB.21.19.6395-6405.2001) and the secondary-metabolite
   biosynthesis regulator family IPR052635 (PANTHER PTHR39607; the zearalenone regulator ZEB2, Kim et al., Molecular Microbiology 2005,
   doi:10.1111/j.1365-2958.2005.04884.x, and the leucinostatin regulator LcsF, Wang et al., PLOS Pathogens 2016,
   doi:10.1371/journal.ppat.1005685), each reference checked through doi.org (title, journal, year, first author, and the abstract read for
   what it says of the family). Each is `dbd` with the flag `tf_specific_non_dbd`, the treatment of group A: a whole-protein family assignment
   that finds no DNA-binding domain. The kept Starships' genes that carry them (nine and six) are short, 96 to 401 residues against several
   hundred for the characterised members, and carry no DNA-binding domain: a call on them rests on the family alone and keeps P12's
   review flag `tf_without_dbd_check_gene_model`. They are not rows of `tf_candidate_decisions.tsv` (that table records the mined
   proposals; the mining leaves out what the list already matches).

7. **Group D of the mined candidates** (2026-12-08; 6 rows): the nine proposals that had been deferred because they
   move no gene of the 368-Starship batch, decided on what they are: each is mapped by InterPro2GO to DNA-binding transcription factor
   activity, and every batch gene that carries one also carries the DNA-binding domain the list holds. Three whole-protein families with
   their PANTHER member families, `dbd` with `tf_specific_non_dbd` (the treatment of group A): IPR050815 (Transcription factor, fungi) with
   PTHR47338, IPR000837 (AP-1) with PTHR23351 (Fos-related) and IPR002112 (Jun), whose PRINTS member PR00043 is carried by the entry. The
   copper-fist DNA-binding superfamily IPR036395, `dbd` with `superfamily_suspected` (the treatment of group B), whose members
   G3DSA:3.90.430.10 and SSF57879 are carried by the entry. Each is a row `accepted` (group `D`) of `tf_candidate_decisions.tsv`.

The other proposals are recorded in `src/funsuite_bgc_np/resources/tf/tf_candidate_decisions.tsv` (`rejected`: the PROSITE
conserved sites and the protein-interaction, RNA-binding and keyword-only domains); no proposal is left undecided.

The F-box signature (CDD cd09917, "F-box domain superfamily") is **not** added: it was named with the others and then
removed. The F-box is the substrate-recognition motif of SCF E3 ubiquitin ligases and binds no DNA; it is in neither
Shelest 2017's list nor MycoCosm's, and a protein with it alone gets no TF call.

Each was checked against the install the InterProScan run reads (InterPro 110.0, CDD 3.21, PANTHER 19.0): InterPro's catalogue must
name it (database, type, the entry it is integrated in, if any) and, for a CDD or PANTHER signature, the release's own files must
hold it. The match is on the signature's accession: InterProScan 6 writes a PANTHER match's accession as the family
(`PTHR47785`) and the subfamily model in `model-ac` (`PTHR47785:SF5`), so the family accession matches whichever subfamily scored.

| accession | database (release) | the release's name | type | list role | flags | added by | checked against |
|---|---|---|---|---|---|---|---|
| cd14688 | CDD (3.21) | Basic leucine zipper (bZIP) domain of Yeast Activator Protein (YAP) and similar proteins: a DNA-binding and dimerization domain | Domain | dbd | - | not integrated by InterPro | InterPro 110.0 `entries.json` (database CDD, integrated in no entry); CDD 3.21 `cddid.tbl` (short name bZIP_YAP, 63 positions) |
| cd14686 | CDD (3.21) | Basic leucine zipper (bZIP) domain of bZIP transcription factors: a DNA-binding and dimerization domain | Domain | dbd | - | not integrated by InterPro | InterPro 110.0 `entries.json` (database CDD, integrated in no entry); CDD 3.21 `cddid.tbl` (short name bZIP, 52 positions) |
| cd12148 | CDD (3.21) | fungal transcription factor regulatory middle homology region | Domain | dbd | tf_specific_non_dbd | not integrated by InterPro | InterPro 110.0 `entries.json` (database CDD, integrated in no entry); CDD 3.21 `cddid.tbl` (short name fungal_TF_MHR, 410 positions) |
| PTHR47785 | PANTHER (19.0) | ZN(II)2CYS6 TRANSCRIPTION FACTOR (EUROFUNG)-RELATED-RELATED | Family | dbd | tf_specific_non_dbd | not integrated by InterPro | InterPro 110.0 `entries.json` (database PANTHER, integrated in no entry, 7 subfamily models); PANTHER 19.0 `PAINT_Annotations/PTHR47785.json` and `Tree_MSF/PTHR47785.tree` |
| IPR051059 | InterPro (110.0) | Transcription factor verF-like | Family | dbd | tf_specific_non_dbd | mined, group A | InterPro 110.0 `entries.json` (database InterPro, Family; member signatures: PTHR40626) |
| PTHR40626 | PANTHER (19.0) | MIP31509P | Family | dbd | tf_specific_non_dbd | mined, group A | InterPro 110.0 `entries.json` (database PANTHER, integrated in IPR051059, 20 subfamily models); PANTHER 19.0 `PAINT_Annotations/PTHR40626.json` and `Tree_MSF/PTHR40626.tree` |
| IPR040167 | InterPro (110.0) | Transcription factor CP2-like | Family | dbd | tf_specific_non_dbd | mined, group A | InterPro 110.0 `entries.json` (database InterPro, Family; member signatures: PTHR11037) |
| PTHR11037 | PANTHER (19.0) | TRANSCRIPTION FACTOR CP2 | Family | dbd | tf_specific_non_dbd | mined, group A | InterPro 110.0 `entries.json` (database PANTHER, integrated in IPR040167, 9 subfamily models); PANTHER 19.0 `PAINT_Annotations/PTHR11037.json` and `Tree_MSF/PTHR11037.tree` |
| IPR039355 | InterPro (110.0) | Transcription factor GATA | Family | dbd | tf_specific_non_dbd | mined, group A | InterPro 110.0 `entries.json` (database InterPro, Family; member signatures: PTHR10071) |
| PTHR10071 | PANTHER (19.0) | TRANSCRIPTION FACTOR GATA FAMILY MEMBER | Family | dbd | tf_specific_non_dbd | mined, group A | InterPro 110.0 `entries.json` (database PANTHER, integrated in IPR039355, 17 subfamily models); PANTHER 19.0 `PAINT_Annotations/PTHR10071.json` and `Tree_MSF/PTHR10071.tree` |
| IPR050987 | InterPro (110.0) | ABC-transporter-regulating transcription factor-like | Family | dbd | tf_specific_non_dbd | mined, group A | InterPro 110.0 `entries.json` (database InterPro, Family; member signatures: PTHR46910) |
| PTHR46910 | PANTHER (19.0) | TRANSCRIPTION FACTOR PDR1 | Family | dbd | tf_specific_non_dbd | mined, group A | InterPro 110.0 `entries.json` (database PANTHER, integrated in IPR050987, 24 subfamily models); PANTHER 19.0 `PAINT_Annotations/PTHR46910.json` and `Tree_MSF/PTHR46910.tree` |
| PTHR37012 | PANTHER (19.0) | B-ZIP TRANSCRIPTION FACTOR (EUROFUNG)-RELATED | Family | dbd | tf_specific_non_dbd | mined, group A | InterPro 110.0 `entries.json` (database PANTHER, integrated in no entry, 3 subfamily models); PANTHER 19.0 `PAINT_Annotations/PTHR37012.json` and `Tree_MSF/PTHR37012.tree` |
| PTHR40618 | PANTHER (19.0) | B-ZIP TRANSCRIPTION FACTOR (EUROFUNG)-RELATED | Family | dbd | tf_specific_non_dbd | mined, group A | InterPro 110.0 `entries.json` (database PANTHER, integrated in no entry, 1 subfamily models); PANTHER 19.0 `PAINT_Annotations/PTHR40618.json` and `Tree_MSF/PTHR40618.tree` |
| PTHR37540 | PANTHER (19.0) | TRANSCRIPTION FACTOR (ACR-2), PUTATIVE-RELATED-RELATED | Family | dbd | tf_specific_non_dbd | mined, group A | InterPro 110.0 `entries.json` (database PANTHER, integrated in no entry, 3 subfamily models); PANTHER 19.0 `PAINT_Annotations/PTHR37540.json` and `Tree_MSF/PTHR37540.tree` |
| PTHR23235 | PANTHER (19.0) | KRUEPPEL-LIKE TRANSCRIPTION FACTOR | Family | dbd | tf_specific_non_dbd | mined, group A | InterPro 110.0 `entries.json` (database PANTHER, integrated in no entry, 82 subfamily models); PANTHER 19.0 `PAINT_Annotations/PTHR23235.json` and `Tree_MSF/PTHR23235.tree` |
| IPR036864 | InterPro (110.0) | Zn(2)-C6 fungal-type DNA-binding domain superfamily | Homologous_superfamily | dbd | superfamily_suspected | mined, group B | InterPro 110.0 `entries.json` (database InterPro, Homologous_superfamily; member signatures: G3DSA:4.10.240.10, SSF57701) |
| IPR046347 | InterPro (110.0) | Basic-leucine zipper domain superfamily | Homologous_superfamily | dbd | superfamily_suspected | mined, group B | InterPro 110.0 `entries.json` (database InterPro, Homologous_superfamily; member signatures: SSF57959) |
| IPR013700 | InterPro (110.0) | Aflatoxin regulatory protein | Domain | dbd | tf_specific_non_dbd | mined, AflR region | InterPro 110.0 `entries.json` (database InterPro, Domain; member signatures: PF08493) |
| IPR009071 | InterPro (110.0) | High mobility group box domain | Domain | dbd | - | review, domain or family | InterPro 110.0 `entries.json` (database InterPro, Domain; member signatures: PF00505, PF09011, PS50118, SM00398) |
| IPR037525 | InterPro (110.0) | Velvet domain | Domain | dbd | - | review, domain or family | InterPro 110.0 `entries.json` (database InterPro, Domain; member signatures: PF11754, PS51821) |
| IPR057962 | InterPro (110.0) | SPT23/MGA2-like, DNA-binding domain | Domain | dbd | - | review, domain or family | InterPro 110.0 `entries.json` (database InterPro, Domain; member signatures: PF25603) |
| IPR021740 | InterPro (110.0) | Velvet factor | Family | dbd | tf_specific_non_dbd | review, domain or family | InterPro 110.0 `entries.json` (database InterPro, Family; member signatures: PTHR33572) |
| IPR018608 | InterPro (110.0) | Global transcription regulator | Family | dbd | tf_specific_non_dbd | review, domain or family | InterPro 110.0 `entries.json` (database InterPro, Family; member signatures: PF09729, PTHR28027) |
| IPR014842 | InterPro (110.0) | Iron-regulated transcriptional activator AFT | Family | dbd | tf_specific_non_dbd | review, domain or family | InterPro 110.0 `entries.json` (database InterPro, Family; member signatures: PF08731) |
| IPR007147 | InterPro (110.0) | Transcription factor Vhr | Family | dbd | tf_specific_non_dbd | review, domain or family | InterPro 110.0 `entries.json` (database InterPro, Family; member signatures: PF04001) |
| IPR052973 | InterPro (110.0) | Transcription factor kpeA/SAT20-like | Family | dbd | tf_specific_non_dbd | review, domain or family | InterPro 110.0 `entries.json` (database InterPro, Family; member signatures: PTHR35392) |
| IPR060413 | InterPro (110.0) | Transcription factor KpeA/SAT20-like, C-terminal domain | Domain | dbd | tf_specific_non_dbd | review, domain or family | InterPro 110.0 `entries.json` (database InterPro, Domain; member signatures: PF27566) |
| IPR053175 | InterPro (110.0) | Transcription factor DbaG | Family | dbd | tf_specific_non_dbd | review, domain or family | InterPro 110.0 `entries.json` (database InterPro, Family; member signatures: PTHR38791) |
| IPR053261 | InterPro (110.0) | Regulatory protein for polyketide-peptide biosynthesis | Family | dbd | tf_specific_non_dbd | review, domain or family | InterPro 110.0 `entries.json` (database InterPro, Family; member signatures: PTHR41813) |
| PTHR45093 | PANTHER (19.0) | TRANSCRIPTION ACTIVATOR MSS11 | Family | dbd | tf_specific_non_dbd | review, domain or family | InterPro 110.0 `entries.json` (database PANTHER, integrated in no entry, 4 subfamily models); PANTHER 19.0 `PAINT_Annotations/PTHR45093.json` and `Tree_MSF/PTHR45093.tree` |
| IPR053157 | InterPro (110.0) | Sterol regulatory element-binding protein Upc2/Ecm22 | Family | dbd | tf_specific_non_dbd | family review | InterPro 110.0 `entries.json` (database InterPro, Family; member signatures: PTHR47784) |
| IPR052635 | InterPro (110.0) | Secondary Metabolite Biosynthesis Regulator | Family | dbd | tf_specific_non_dbd | family review | InterPro 110.0 `entries.json` (database InterPro, Family; member signatures: PTHR39607) |
| IPR036887 | InterPro (110.0) | HTH APSES-type DNA-binding domain superfamily | Homologous_superfamily | dbd | superfamily_suspected | review, superfamily | InterPro 110.0 `entries.json` (database InterPro, Homologous_superfamily; member signatures: G3DSA:3.10.260.10, SSF54616) |
| IPR013088 | InterPro (110.0) | Zinc finger, NHR/GATA-type | Homologous_superfamily | dbd | superfamily_suspected | review, superfamily | InterPro 110.0 `entries.json` (database InterPro, Homologous_superfamily; member signatures: G3DSA:3.30.50.10) |
| IPR036910 | InterPro (110.0) | High mobility group box domain superfamily | Homologous_superfamily | dbd | superfamily_suspected | review, superfamily | InterPro 110.0 `entries.json` (database InterPro, Homologous_superfamily; member signatures: G3DSA:1.10.30.10, SSF47095) |
| IPR036638 | InterPro (110.0) | Helix-loop-helix DNA-binding domain superfamily | Homologous_superfamily | dbd | superfamily_suspected | review, superfamily | InterPro 110.0 `entries.json` (database InterPro, Homologous_superfamily; member signatures: G3DSA:4.10.280.10, SSF47459) |
| IPR036236 | InterPro (110.0) | Zinc finger C2H2 superfamily | Homologous_superfamily | dbd | superfamily_suspected | review, superfamily | InterPro 110.0 `entries.json` (database InterPro, Homologous_superfamily; member signatures: SSF57667) |
| IPR037141 | InterPro (110.0) | NDT80, DNA-binding domain superfamily | Homologous_superfamily | dbd | superfamily_suspected | review, superfamily | InterPro 110.0 `entries.json` (database InterPro, Homologous_superfamily; member signatures: G3DSA:2.60.40.1390) |
| IPR038491 | InterPro (110.0) | Velvet domain superfamily | Homologous_superfamily | dbd | superfamily_suspected | review, superfamily | InterPro 110.0 `entries.json` (database InterPro, Homologous_superfamily; member signatures: G3DSA:2.60.40.3960) |
| IPR050815 | InterPro (110.0) | Transcription factor, fungi | Family | dbd | tf_specific_non_dbd | mined, group D | InterPro 110.0 `entries.json` (database InterPro, Family; member signatures: PTHR47338) |
| PTHR47338 | PANTHER (19.0) | ZN(II)2CYS6 TRANSCRIPTION FACTOR (EUROFUNG)-RELATED | Family | dbd | tf_specific_non_dbd | mined, group D | InterPro 110.0 `entries.json` (database PANTHER, integrated in IPR050815, 17 subfamily models); PANTHER 19.0 `PAINT_Annotations/PTHR47338.json` and `Tree_MSF/PTHR47338.tree` |
| IPR000837 | InterPro (110.0) | AP-1 transcription factor | Family | dbd | tf_specific_non_dbd | mined, group D | InterPro 110.0 `entries.json` (database InterPro, Family; member signatures: PR00042, PTHR23351) |
| PTHR23351 | PANTHER (19.0) | FOS TRANSCRIPTION FACTOR-RELATED | Family | dbd | tf_specific_non_dbd | mined, group D | InterPro 110.0 `entries.json` (database PANTHER, integrated in IPR000837, 16 subfamily models); PANTHER 19.0 `PAINT_Annotations/PTHR23351.json` and `Tree_MSF/PTHR23351.tree` |
| IPR002112 | InterPro (110.0) | Transcription factor Jun | Family | dbd | tf_specific_non_dbd | mined, group D | InterPro 110.0 `entries.json` (database InterPro, Family; member signatures: PR00043) |
| IPR036395 | InterPro (110.0) | Copper fist DNA-binding domain superfamily | Homologous_superfamily | dbd | superfamily_suspected | mined, group D | InterPro 110.0 `entries.json` (database InterPro, Homologous_superfamily; member signatures: G3DSA:3.90.430.10, SSF57879) |

## Obsolete accessions of the workbook, resolved to InterPro 110.0 (6)

The workbook names 6 InterPro accessions that InterPro 110.0 no longer holds. Each was looked
up in InterPro's own history (never from memory). **The list names none of them** (the obsolete regulator families are resolved: IPR007087 is obsolete and
IPR013087 is valid with the
subfamilies): the row keeps the workbook's place, name (`name_user`), role and flags, its `accession` is the valid
accession of InterPro 110.0 and `replaces` is the workbook's. A family is therefore named by a valid accession in
every evidence row, summary, export and page (earlier the family carried the obsolete accession and the web
said "deleted from InterPro").

**The rule.** The valid accession is the InterPro 110.0 entry that integrates the most of the obsolete entry's
former member signatures (a tie stops the build: a person decides); when no entry integrates any, it is the one signature
itself, unless a person decided the entry (below). The row matches (`match_accessions`) through the valid accession, through
the other entries that integrate a former signature and a former signature no entry integrates (*also matched through*),
and through the subfamilies of those entries (the next section). The role is the list's.

| workbook accession (`replaces`) | the list's name | what happened | former signatures | valid accession (`accession`) | also matched through | subfamilies matched | source |
|---|---|---|---|---|---|---|---|
| IPR000005 | Helix-turn-helix, AraC type | deleted 2010-10-28 | PF00165, PR00032, PS01124, PS00041, SM00342 | IPR018060 (AraC-like, DNA binding HTH domain; InterPro, Domain) | IPR018062 (HTH domain AraC-type, conserved site), IPR020449 (Transcription regulator HTH, AraC- type, HTH domain) | - | InterPro API, HTTP 410 (deletion_date 2010-10-28, history.signatures) |
| IPR001808 | Bacterial regulatory protein, Crp | deleted 2015-07-01 | PR00034, PS00042, PF00325, SM00419 | IPR012318 (Crp-type HTH domain; InterPro, Domain) | IPR018335 (Transcription regulator HTH, Crp-type, conserved site) | - | InterPro API, HTTP 410 (deletion_date 2015-07-01, history.signatures) |
| IPR004022 | DDT | merged into IPR018501 in InterPro 57.0 | PF02791 | IPR018501 (DDT domain; InterPro, Domain) | - | - | InterPro API, HTTP 204 (no record); InterPro 56.0 interpro.xml: IPR004022 with member PF02791, and IPR018501 holding IPR004022 as a secondary accession (sec_ac); entry.list of 56.0 lists IPR004022, that of 57.0 does not |
| IPR007087 | Zinc finger, C2H2-type | deleted 2017-02-23 | SM00355, PS00028, PS50157, PF00096, PF16622, PF13465, PF13912 | IPR013087 (Zinc finger C2H2-type; InterPro, Domain) | IPR041697 (Zinc-finger C2H2-type 11), PF13465 (Zinc-finger double domain) | 19 | InterPro API, HTTP 410 (deletion_date 2017-02-23, history.signatures) |
| IPR008895 | YL1 nuclear | deleted 2024-08-20 | PF05764, PTHR13275 | IPR046757 (Vps72/YL1, N-terminal; InterPro, Domain) | PTHR13275 (YL-1 PROTEIN TRANSCRIPTION FACTOR-LIKE 1) | - | InterPro API, HTTP 410 (deletion_date 2024-08-20, history.signatures) |
| IPR012294 | Transcription factor TFIID, C-terminal/DNA glycosylase, N-terminal | deleted in InterPro 35.0 | SSF55945 | IPR012295 (TBP domain superfamily; InterPro, Homologous_superfamily) | SSF55945 (TATA-box binding protein-like) | - | InterPro API, HTTP 204 (no record); InterPro 34.0 interpro.xml: IPR012294 with its only member SSF55945; InterPro 35.0 interpro.xml lists it under deleted_entries (del_ref) and no entry integrates SSF55945 |

**Named by choice: IPR012294.** No InterPro 110.0 entry integrates its one former signature, SUPERFAMILY SSF55945 (TATA-box binding protein-like); IPR012295, "TBP domain superfamily" (CATH-Gene3D G3DSA:3.30.310.10), is the entry of the same fold that a reader of InterPro names, and it is matched; SSF55945 is still matched (question 1, kept it alone).
The row is `conditional`, as the workbook's was.

**Checked by a test.** `tests/test_annotation_tf.py` reads the InterPro 110.0 state of
the six obsolete accessions, of every accession their rows match through and of every entry below an entry of the list (the fixture
`tests/fixtures/annotation/transcription_factors/interpro_110_resolution.tsv`, from the `entries.json` of the InterPro 110.0
data InterProScan installs and the release's `ParentChildTreeFile.txt`; an `integration` twin re-derives the catalogue's part from an
installed release) and fails an obsolete accession that the release still holds, a row named by an accession the release
does not hold or by another obsolete one, a valid accession that is neither the entry with the most former signatures nor a
recorded decision, a subfamily that is not below an entry of its row, an entry below a row that is neither matched nor left
out with a reason, and a target the release does not hold. The *R. edulis* Methods Report v2 lists
the same six accessions (seven rows) and maps IPR012294 to IPR012295, as this list now does; it maps IPR000005 to IPR018060
only, where this list also matches through IPR018062 and IPR020449, the entries that now integrate the entry's other former
signatures (PS00041, PR00032).

## Subfamilies: the entries below an entry of the list (105 matched, 17 left out)

InterPro arranges its entries in a hierarchy: an entry below another is a more specific kind of it (the Tri6-like C2H2
zinc finger below the C2H2 zinc finger, the INO2 bHLH domain below the bHLH domain). InterProScan names a match by the
entry that integrates its signature and **never by that entry's parent**, so a protein whose only match is a signature of a
subfamily was not found by the list. Every InterPro entry of the list, of the workbook or added after it,
matches through the entries below it in InterPro 110.0's own hierarchy (`subfamilies`, a part of `match_accessions`; read
from the release's `ParentChildTreeFile.txt`, pinned by size and sha256 in the build script, because the InterProScan install holds
no hierarchy). A subfamily takes its row's role on a protein, as a member signature of the entry itself does. The subfamilies of every entry are matched, limited to transcription factors.

**Only transcription factors.** The subfamilies of a `dbd` row were read one by one in InterPro's own description of the entry
(the InterPro API, 2026-11-20). One is **left out** when that description names something that is no transcription factor: RNA
binding or splicing, an enzyme, a ubiquitin ligase, a coactivator or a cofactor's protein-interaction finger, or proteins of
viruses and archaea alone (the row then carries the issue `subfamilies_left_out`; an entry below one that is left out is left
out with it). One whose description states no function is **kept**: nothing says it is not a transcription factor, and it is
a finger or homeodomain of its family's kind, as the family's own signatures are; those are marked *function not stated* so that
the maintainers can take one out. The subfamilies of a `coregulator` or `conditional` row were not judged: such a row never makes a
transcription-factor call, so they take its role as they are.

| entry of the list | the list's role | subfamilies matched | left out |
|---|---|---|---|
| IPR000551 (MerR-type HTH domain) | dbd | 2 | - |
| IPR000571 (Zinc finger, CCCH-type) | conditional | 4 | - |
| IPR000814 (TATA-box binding protein) | coregulator | 3 | - |
| IPR000944 (Transcription regulator Rrf2) | dbd | 3 | - |
| IPR001138 (Zn(2)Cys(6) fungal-type DNA-binding domain) | dbd | 1 | - |
| IPR001356 (Homeodomain) | dbd | 5 | - |
| IPR001387 (Cro/C1-type, helix-turn-helix domain) | dbd | 3 | - |
| IPR001699 (T-box transcription factor) | dbd | 1 | - |
| IPR001766 (Fork head domain) | dbd | 24 | - |
| IPR001878 (Zinc finger, CCHC-type) | conditional | 2 | - |
| IPR002100 (Transcription factor, MADS-box) | dbd | 2 | - |
| IPR004181 (Zinc finger, MIZ-type) | coregulator | 1 | - |
| IPR004645 (DNA-binding protein Tfx, archaea) | dbd | 1 | - |
| IPR004826 (Basic leucine zipper domain, Maf-type) | dbd | 1 | - |
| IPR004827 (Basic-leucine zipper domain) | dbd | 3 | - |
| IPR013087 (Zinc finger C2H2-type) | dbd | 19 | IPR000690, IPR003604, IPR013085, IPR022755, IPR034731, IPR048414, IPR049009, IPR054177, IPR059042 |
| IPR011598 (Myc-type, basic helix-loop-helix (bHLH) domain) | dbd | 25 | IPR028819, IPR028822, IPR056193, IPR056194 |
| IPR013921 (Mediator complex, subunit Med20) | coregulator | 1 | - |
| IPR039355 (Transcription factor GATA) | dbd | 2 | - |
| IPR009071 (High mobility group box domain) | dbd | 2 | IPR029215, IPR047443, IPR048016, IPR055339 |

| subfamily | its name | type | directly below | member signatures | entry of the list | matched or left out |
|---|---|---|---|---|---|---|
| IPR037392 | YfmP, Helix-Turn-Helix DNA binding domain | Domain | IPR000551 | cd04774 | IPR000551 | matched |
| IPR048225 | MlrA-like, HTH domain | Domain | IPR000551 | cd04763 | IPR000551 | matched |
| IPR041367 | E3 ligase, CCCH-type zinc finger | Domain | IPR000571 | PF18044 | IPR000571 | matched |
| IPR054361 | Zinc finger CCCH domain-containing protein 4/6/8, CCCH zinc finger | Domain | IPR000571 | PF22623 | IPR000571 | matched |
| IPR054429 | Muscleblind-like, CCCH zinc finger | Domain | IPR000571 | PF22628 | IPR000571 | matched |
| IPR057674 | RBM22, CCCH zinc finger domain | Domain | IPR000571 | PF25584 | IPR000571 | matched |
| IPR015445 | TATA-Box binding protein-like 1 | Family | IPR000814 | cd04517 | IPR000814 | matched |
| IPR033710 | TATA-box binding protein, eukaryotic | Family | IPR000814 | cd04516 | IPR000814 | matched |
| IPR033711 | TATA-box binding protein, archaea | Family | IPR000814 | cd04518 | IPR000814 | matched |
| IPR010242 | Transcription factor HTH, IscR | Family | IPR000944 | MF_01176, TIGR02010 | IPR000944 | matched |
| IPR014290 | SUF system FeS cluster assembly regulator | Family | IPR000944 | TIGR02944 | IPR000944 | matched |
| IPR023761 | Transcriptional repressor HTH, NsrR | Family | IPR000944 | MF_01177 | IPR000944 | matched |
| IPR020448 | Maltose fermentation regulatory protein, DNA-binding domain | Domain | IPR001138 | PR00054 | IPR001138 | matched |
| IPR000747 | Homeodomain engrailed | Domain | IPR020479 | PR00026 | IPR001356 | matched |
| IPR008422 | KN homeodomain | Domain | IPR001356 | PF05920 | IPR001356 | matched |
| IPR020479 | Homeodomain, metazoa | Domain | IPR001356 | PR00024 | IPR001356 | matched |
| IPR056560 | Nodulin homeobox, homeobox-like domain | Domain | IPR001356 | PF24426 | IPR001356 | matched; *function not stated*: the homeobox-like domain of the plant Nodulin homeobox proteins: "detectable sequence similarity to known homeobox domains" |
| IPR058631 | Teashirt homolog 1-3-like, homeodomain | Domain | IPR001356 | PF26094 | IPR001356 | matched |
| IPR039554 | HigA2-like, helix-turn-helix domain | Domain | IPR001387 | PF13744 | IPR001387 | matched |
| IPR055172 | RsaL-like, HTH domain | Domain | IPR001387 | PF22495 | IPR001387 | matched |
| IPR057937 | Transcription regulator HVO_2718-like, helix-turn-helix domain | Domain | IPR001387 | PF24250 | IPR001387 | matched |
| IPR002070 | Transcription factor, Brachyury | Family | IPR001699 | PR00938 | IPR001699 | matched |
| IPR047364 | Forkhead box protein S1, Forkhead domain | Domain | IPR001766 | cd20037 | IPR001766 | matched |
| IPR047366 | Hepatocyte nuclear factor 3-gamma, forkhead domain | Domain | IPR001766 | cd20040 | IPR001766 | matched |
| IPR047388 | Protein fork head-like, forkhead domain | Domain | IPR001766 | cd20041 | IPR001766 | matched |
| IPR047389 | Forkhead box protein B1/B2, forkhead domain | Domain | IPR001766 | cd20043 | IPR001766 | matched |
| IPR047391 | Forkhead box protein C1/C2-like, forkhead domain | Domain | IPR001766 | cd20044 | IPR001766 | matched |
| IPR047392 | Forkhead box protein D3, forkhead domain | Domain | IPR001766 | cd20047 | IPR001766 | matched |
| IPR047393 | Forkhead box protein J2, forkhead domain | Domain | IPR001766 | cd20051 | IPR001766 | matched |
| IPR047394 | Forkhead box protein K1, forkhead domain | Domain | IPR001766 | cd20054 | IPR001766 | matched |
| IPR047397 | Forkhead box protein K2, forkhead domain | Domain | IPR001766 | cd20055 | IPR001766 | matched |
| IPR047401 | Forkhead box protein N1, forkhead domain | Domain | IPR001766 | cd20056 | IPR001766 | matched |
| IPR047403 | Forkhead box protein N2, forkhead domain | Domain | IPR001766 | cd20058 | IPR001766 | matched |
| IPR047408 | Forkhead box protein O1, forkhead domain | Domain | IPR001766 | cd20060 | IPR001766 | matched |
| IPR047409 | Forkhead box protein O4, forkhead domain | Domain | IPR001766 | cd20062 | IPR001766 | matched |
| IPR047410 | Forkhead box protein O6, forkhead domain | Domain | IPR001766 | cd20063 | IPR001766 | matched |
| IPR047412 | Forkhead box protein P1/P2, forkhead domain | Domain | IPR001766 | cd20065 | IPR001766 | matched |
| IPR047413 | Forkhead box protein P3, forkhead domain | Domain | IPR001766 | cd20066 | IPR001766 | matched |
| IPR047414 | Forkhead box protein P4, forkhead domain | Domain | IPR001766 | cd20067 | IPR001766 | matched |
| IPR047511 | Forkhead box protein H1, forkhead domain | Domain | IPR001766 | cd20022 | IPR001766 | matched |
| IPR047512 | Forkhead box protein J1, forkhead domain | Domain | IPR001766 | cd20023 | IPR001766 | matched |
| IPR047514 | Forkhead box protein L1, forkhead domain | Domain | IPR001766 | cd20027 | IPR001766 | matched |
| IPR047515 | Forkhead box protein L2, forkhead domain | Domain | IPR001766 | cd20028 | IPR001766 | matched |
| IPR047516 | Forkhead box protein M1, forkhead domain | Domain | IPR001766 | cd20029 | IPR001766 | matched |
| IPR047518 | Forkhead box protein Q1, forkhead domain | Domain | IPR001766 | cd20034 | IPR001766 | matched |
| IPR047519 | Forkhead box protein Q2-like, forkhead domain | Domain | IPR001766 | cd20035 | IPR001766 | matched |
| IPR025829 | Zinc knuckle CX2CX3GHX4C | Domain | IPR001878 | PF13696 | IPR001878 | matched |
| IPR054081 | Lin-28A-like, second zinc knuckle | Domain | IPR001878 | PF21890 | IPR001878 | matched |
| IPR033896 | MADS MEF2-like, N-terminal | Domain | IPR002100 | cd00265 | IPR002100 | matched |
| IPR033897 | SRF-like, MADS-box | Domain | IPR002100 | cd00266 | IPR002100 | matched |
| IPR031141 | E3 SUMO-protein ligase SIZ1/2, SP-RING finger | Domain | IPR004181 | cd16792, cd16793 | IPR004181 | matched |
| IPR018384 | DNA-binding protein Tfx, euryarchaeota | Family | IPR004645 | MF_00620, PIRSF004932 | IPR004645 | matched |
| IPR043321 | BACH, basic leucine zipper (bZIP) domain | Domain | IPR004826 | cd14719 | IPR004826 | matched |
| IPR044759 | RF2-like transcription factor, bZIP domain | Domain | IPR004827 | cd14703 | IPR004827 | matched |
| IPR045314 | G-box binding factor 1-like, bZIP domain, plant | Domain | IPR004827 | cd14702 | IPR004827 | matched |
| IPR047106 | Nuclear factor interleukin-3-regulated protein-like , bZIP domain | Domain | IPR004827 | cd14694 | IPR004827 | matched |
| IPR000690 | Matrin/U1-C, C2H2-type zinc finger | Domain | IPR003604 | PS50171 | IPR013087 | **left out**: RNA binding and splicing: the Matrin/U1-C zinc finger, below IPR003604 |
| IPR003604 | Matrin/U1-C-like, C2H2-type zinc finger | Domain | IPR013087 | SM00451 | IPR013087 | **left out**: RNA binding and splicing: "U1-type zinc finger domains ... present in matrin, U1 small nuclear ribonucleoprotein C and other RNA-binding proteins" |
| IPR013085 | U1-C, C2H2-type zinc finger | Domain | IPR000690 | PF06220 | IPR013087 | **left out**: splicing: the zinc finger of the U1 small nuclear ribonucleoprotein C, below IPR000690 |
| IPR022755 | Zinc finger, double-stranded RNA binding | Domain | IPR013087 | PF12171 | IPR013087 | **left out**: RNA binding: the JAZ "dsRNA-binding ZF protein" zinc fingers; its one signature, PF12171, is a row of the list (`conditional`, `rna_binding`) and stays a family of its own |
| IPR031514 | Aberrant zinc-finger domain | Domain | IPR013087 | PF17017 | IPR013087 | matched; *function not stated*: "an aberrant zinc-finger motif of Cx(4)C2H repeated found in a group of largely microsporidia-specific proteins" |
| IPR034729 | Zinc finger CCHC HIVEP-type | Domain | IPR013087 | PS51811 | IPR013087 | matched |
| IPR034731 | Zinc finger CCHC FOG-type | Domain | IPR013087 | PS51810 | IPR013087 | **left out**: protein interaction of a cofactor: the fingers of the Friend of GATA (FOG) transcriptional cofactors that "mediate interactions with GATA N-terminal zinc fingers", not DNA binding |
| IPR041057 | ZHX, C2H2 finger domain | Domain | IPR013087 | PF18387 | IPR013087 | matched |
| IPR048403 | Zinc finger 512, zinc finger | Domain | IPR013087 | PF21367 | IPR013087 | matched; *function not stated*: the zinc fingers of human ZNF512 and related chordate proteins: "The function of these domains is unknown" |
| IPR048414 | Histone-lysine N-methyltransferase PRDM9-like, C2H2 zinc finger-like | Domain | IPR013087 | PF21225 | IPR013087 | **left out**: an enzyme: the zinc finger of the histone-lysine N-methyltransferase PRDM9 |
| IPR048420 | Zap1-like, C2H2 zinc finger 1 | Domain | IPR013087 | PF21816 | IPR013087 | matched |
| IPR049009 | Protein arginine N-methyltransferase 3, C2H2 zinc finger | Domain | IPR013087 | PF21336 | IPR013087 | **left out**: an enzyme: the zinc finger of protein arginine N-methyltransferase 3 |
| IPR054177 | Uncharacterized protein B-129, C2H2 zinc finger | Domain | IPR013087 | PF22034 | IPR013087 | **left out**: no eukaryotic protein: "a group of poorly characterised viral and archaeal proteins" (protein B-129 of Sulfolobus spindle-shape virus 1) |
| IPR055186 | BIRD-IDD transcription factor, second C2H2 zinc finger | Domain | IPR013087 | PF22996 | IPR013087 | matched |
| IPR055187 | BIRD-IDD transcription factor, third C2HC zinc finger | Domain | IPR013087 | PF22995 | IPR013087 | matched |
| IPR056380 | ASCIZ, forth C2H2 zinc finger domain | Domain | IPR013087 | PF24761 | IPR013087 | matched |
| IPR056436 | ZIC1-5/GLI1-3like, C2H2 zinc finger | Domain | IPR013087 | PF23561 | IPR013087 | matched |
| IPR056438 | CTCF-like, C2H2 zinc finger | Domain | IPR013087 | PF23611 | IPR013087 | matched |
| IPR056545 | ASCIZ, first and second C2H2 zinc finger domains | Domain | IPR013087 | PF24757 | IPR013087 | matched |
| IPR057829 | ZNF142, C2H2 zinc finger 21/23 | Domain | IPR013087 | PF23612 | IPR013087 | matched |
| IPR059009 | C2H2-domain containing protein, first zinc finger domain | Domain | IPR013087 | PF26177 | IPR013087 | matched; *function not stated*: "the first C2H2 zinc finger domain in C2H2 domain-containing proteins found in fungi" |
| IPR059042 | ZNF598, C2H2 zinc finger domain | Domain | IPR013087 | PF23208 | IPR013087 | **left out**: a ubiquitin ligase: the zinc finger of the "E3 ubiquitin-protein ligase ZNF598", of the ribosome quality control |
| IPR059058 | Zinc finger protein 462, C2H2 zinc finger | Domain | IPR013087 | PF23075 | IPR013087 | matched |
| IPR059059 | Zinc finger protein 462-like, seventh C2H2 zinc finger | Domain | IPR013087 | PF23225 | IPR013087 | matched |
| IPR059074 | Z280C/D-like, C2H2 zinc finger | Domain | IPR013087 | PF25414 | IPR013087 | matched |
| IPR059095 | C2H2-domain containing protein, second zinc finger domain | Domain | IPR013087 | PF26176 | IPR013087 | matched; *function not stated*: "the second C2H2 zinc finger domain in putative C2H2 domain-containing proteins found in fungi"; "also includes putative Rrn9 domain-containing protein" |
| IPR060130 | CASZ1-like, zinc finger | Domain | IPR013087 | PF26743 | IPR013087 | matched |
| IPR060750 | Tri6-like, C2H2 zinc finger domain | Domain | IPR013087 | PF27716 | IPR013087 | matched |
| IPR015789 | Twist-related, basic helix-loop-helix domain | Domain | IPR011598 | cd11464 | IPR011598 | matched |
| IPR024098 | Transcription factor EB, bHLHzip domain | Domain | IPR011598 | cd18927 | IPR011598 | matched |
| IPR024100 | Transcription factor E3, bHLHzip domain | Domain | IPR011598 | cd18928 | IPR011598 | matched |
| IPR028819 | Nuclear receptor coactivator 1, basic helix-loop-helix | Domain | IPR056193 | cd18948 | IPR011598 | **left out**: a coactivator: nuclear receptor coactivator 1 (InterPro2GO: transcription coactivator activity), below IPR056193 |
| IPR028822 | Nuclear receptor coactivator 2, basic helix-loop-helix | Domain | IPR056193 | cd18950 | IPR011598 | **left out**: a coactivator: nuclear receptor coactivator 2 (InterPro2GO: transcription coactivator activity), below IPR056193 |
| IPR032644 | Transcription factor HES-7, basic helix-loop-helix-orange domain | Domain | IPR011598 | cd11462 | IPR011598 | matched |
| IPR032655 | Neurogenin-2, basic helix-loop-helix domain | Domain | IPR011598 | cd19717 | IPR011598 | matched |
| IPR032656 | Neurogenin-3, basic helix-loop-helix domain | Domain | IPR011598 | cd19718 | IPR011598 | matched |
| IPR032657 | Oligodendrocyte transcription factor 1, basic helix-loop-helix domain | Domain | IPR011598 | cd18942 | IPR011598 | matched |
| IPR032658 | Oligodendrocyte transcription factor 2, basic helix-loop-helix domain | Domain | IPR011598 | cd18940 | IPR011598 | matched |
| IPR032659 | Oligodendrocyte transcription factor 3, basic helix-loop-helix domain | Domain | IPR011598 | cd18941 | IPR011598 | matched |
| IPR032660 | Transcription factor ATOH8, basic helix-loop-helix domain | Domain | IPR011598 | cd11421 | IPR011598 | matched |
| IPR032661 | Transcription factor ATOH1, basic helix-loop-helix domain | Domain | IPR011598 | cd19713 | IPR011598 | matched |
| IPR033348 | Aryl hydrocarbon receptor, basic helix-loop-helix domain | Domain | IPR011598 | cd11436 | IPR011598 | matched |
| IPR039092 | Aryl hydrocarbon receptor repressor, basic helix-loop-helix domain | Domain | IPR011598 | cd11435 | IPR011598 | matched |
| IPR040106 | Protein Esc1, basic helix-loop-helix-zipper domain | Domain | IPR011598 | cd19690 | IPR011598 | matched |
| IPR045239 | Transcription factor bHLH95-like, basic helix-loop-helix domain | Domain | IPR011598 | cd11393 | IPR011598 | matched |
| IPR045896 | Transcription factor MYC1-like, bHLH domain | Domain | IPR011598 | cd18918 | IPR011598 | matched |
| IPR047093 | Twist-related protein 1, basic helix-loop-helix domain | Domain | IPR011598 | cd11412 | IPR011598 | matched |
| IPR047094 | Twist-related protein 2, basic helix-loop-helix domain | Domain | IPR011598 | cd19700 | IPR011598 | matched |
| IPR047206 | Centromere-binding protein 1-like, bHLHzip domain | Domain | IPR011598 | cd11398 | IPR011598 | matched |
| IPR047265 | Transcription factor PIF1-like, basic helix-loop-helix domain | Domain | IPR011598 | cd11445 | IPR011598 | matched |
| IPR048064 | Upstream transcription factor 3, basic helix-loop-helix domain | Domain | IPR011598 | cd18910 | IPR011598 | matched |
| IPR056192 | NPAS4, bHLH domain | Domain | IPR011598 | PF23183 | IPR011598 | matched |
| IPR056193 | Nuclear receptor coactivator 1-3, bHLH domain | Domain | IPR011598 | PF23172 | IPR011598 | **left out**: a coactivator: the bHLH domain of the nuclear receptor coactivators NCOA1 to NCOA3, which "bind to nuclear hormone receptors" |
| IPR056194 | Nuclear receptor coactivator 3, basic helix-loop-helix | Domain | IPR056193 | cd18949 | IPR011598 | **left out**: a coactivator: nuclear receptor coactivator 3, below IPR056193 |
| IPR057071 | INO2 bHLH domain | Domain | IPR011598 | PF23179 | IPR011598 | matched |
| IPR057072 | INO4, bHLH domain | Domain | IPR011598 | PF23181 | IPR011598 | matched |
| IPR057075 | Iron-related transcription factor 3, bHLH domain | Domain | IPR011598 | PF23177 | IPR011598 | matched |
| IPR016532 | Mediator of RNA polymerase II transcription subunit 20 | Family | IPR013921 | PIRSF007945 | IPR013921 | matched |
| IPR016374 | Transcription factor, GATA-2/3 | Family | IPR039355 | PIRSF003027 | IPR039355 | matched |
| IPR016375 | Transcription factor GATA-4/5/6 | Family | IPR039355 | PIRSF003028 | IPR039355 | matched |
| IPR029215 | High mobility group box domain 5 | Domain | IPR009071 | PF14887, cd22002 | IPR009071 | **left out**: no DNA binding: the fifth HMG box of the nucleolar transcription factor UBF, which "has lost DNA-binding ability" |
| IPR047443 | Nuclear SET domain-containing protein 2, HMG box | Domain | IPR009071 | cd21991 | IPR009071 | **left out**: an enzyme: the HMG box of the histone-lysine N-methyltransferase NSD2 |
| IPR048016 | HMG domain-containing protein 4, HMG-box | Domain | IPR009071 | cd21982 | IPR009071 | **left out**: a chromosomal protein: the HMG box of HMGXB4, "a non-histone chromosomal protein" |
| IPR049523 | HMG box transcription factor BBX, HMG-box domain | Domain | IPR009071 | cd21989 | IPR009071 | matched |
| IPR055339 | WD repeat and HMG-box DNA-binding protein 1, HMG-box | Domain | IPR009071 | PF24815, cd21993 | IPR009071 | **left out**: DNA replication: the HMG box of WDHD1 (AND-1), "a replication initiation factor" |
| IPR058607 | Protein capicua homolog-like, high mobility group box | Domain | IPR009071 | cd21990 | IPR009071 | matched |

**Checked by a test.** `tests/test_annotation_tf.py` reads the InterPro 110.0 state of
the six obsolete accessions and of every accession their rows match through (the fixture
`tests/fixtures/annotation/transcription_factors/interpro_110_resolution.tsv`, from the `entries.json` of the InterPro 110.0
data InterProScan installs and the release's `ParentChildTreeFile.txt`; an `integration` twin re-derives the catalogue's part from an
installed release) and fails an obsolete accession that the release still holds, a row named by an accession the release
does not hold or by another obsolete one, a valid accession that is not the entry with the most former signatures, a
subfamily that is not below an entry of the row, a target the release does not hold, and a `no_successor_entry` issue
that does not match what the release has. The *R. edulis* Methods Report v2 lists
the same six accessions (seven rows); two of its mappings differ from this list's in detail: it maps IPR012294 to
IPR012295 (the choice above) and IPR000005 to IPR018060 only, where this list also matches through IPR018062 and IPR020449,
the entries that now integrate the entry's other former signatures (PS00041, PR00032).

## Homologous superfamilies (15)

A homologous-superfamily entry is made `conditional` by default; the proposed roles were confirmed,
so each keeps its role, and all fourteen InterPro entries are kept as they are (question 3), the seven whose role is
not `conditional` included (marked below). The table also holds IPR012295, the superfamily that stands for the obsolete IPR012294 (question 1 above), `conditional`.

| accession | current name | confirmed role | flags |
|---|---|---|---|
| IPR008917 | Transcription factor, Skn-1-like, DNA-binding domain superfamily | dbd (not conditional, kept) | superfamily_suspected |
| IPR008967 | p53-like transcription factor, DNA-binding domain superfamily | dbd (not conditional, kept) | superfamily_suspected |
| IPR009044 | ssDNA-binding transcriptional regulator | coregulator (not conditional, kept) | superfamily_suspected |
| IPR009057 | Homeodomain-like superfamily | conditional | superfamily_suspected;te_confusable |
| IPR009061 | Putative DNA-binding domain superfamily | conditional | superfamily_suspected |
| IPR010919 | SAND-like domain superfamily | dbd (not conditional, kept) | superfamily_suspected |
| IPR010921 | Trp repressor/replication initiator | conditional | superfamily_suspected |
| IPR010982 | Lambda repressor-like, DNA-binding domain superfamily | conditional | superfamily_suspected |
| IPR010985 | Ribbon-helix-helix | conditional | superfamily_suspected |
| IPR012295 | TBP domain superfamily | conditional | superfamily_suspected;enzyme_fold |
| IPR015988 | STAT transcription factor, coiled coil | coregulator (not conditional, kept) | - |
| IPR016032 | Signal transduction response regulator, C-terminal effector | dbd (not conditional, kept) | bacterial_type;superfamily_suspected |
| IPR016177 | DNA-binding domain superfamily | conditional | superfamily_suspected;te_confusable |
| IPR025659 | Tubby-like, C-terminal | dbd (not conditional, kept) | - |
| IPR012340 | Nucleic acid-binding, OB-fold | conditional | superfamily_suspected;enzyme_fold |

## Names that differ from the current release (53)

The list's name (`name_user`, kept verbatim) and the release's (`current_name`). A difference of case or of
a trailing `*` is not one. The accession is what is matched; the names are for reading.

| accession | the list's name | current name |
|---|---|---|
| IPR000327 | POU-specific | POU-specific domain |
| IPR000418 | Ets | Ets domain |
| IPR000551 | Bacterial regulatory protein, MerR | MerR-type HTH domain |
| IPR000792 | Bacterial regulatory protein, LuxR | Transcription regulator LuxR-like, C-terminal |
| IPR000814 | TATA-box binding | TATA-box binding protein |
| IPR000818 | TEA/ATTS | TEA/ATTS domain |
| IPR000835 | Bacterial regulatory protein, MarR | MarR-type HTH domain |
| IPR000843 | Bacterial regulatory protein, LacI | LacI-type HTH domain |
| IPR000944 | Transcriptional regulator, Rrf2 | Transcription regulator Rrf2 |
| IPR001034 | Bacterial regulatory protein, DeoR N-terminal | DeoR-type HTH domain |
| IPR001083 | Copper fist DNA-binding | Copper fist DNA-binding domain |
| IPR001138 | Zn_cluster | Zn(2)Cys(6) fungal-type DNA-binding domain |
| IPR001275 | DM DNA-binding | DM DNA-binding domain |
| IPR001289 | CCAAT-binding transcription factor, subunit B | Nuclear transcription factor Y subunit A |
| IPR001356 | Homeobox | Homeodomain |
| IPR001387 | Helix-turn-helix type 3 | Cro/C1-type, helix-turn-helix domain |
| IPR001471 | Pathogenesis-related transcriptional factor and ERF, DNA-binding | AP2/ERF domain |
| IPR001523 | Paired box protein, N-terminal | Paired domain |
| IPR001699 | Transcription factor, T-box | T-box transcription factor |
| IPR001766 | Fork head transcription factor | Fork head domain |
| IPR001845 | Bacterial regulatory protein, ArsR | HTH ArsR-type DNA-binding domain |
| IPR002059 | Cold-shock protein, DNA-binding | Cold-shock domain, DNA-binding |
| IPR002197 | Helix-turn-helix, Fis-type | DNA binding HTH domain, Fis-type |
| IPR003150 | DNA-binding RFX | DNA-binding RFX-type, winged-helix domain |
| IPR003163 | APSES-type DNA-binding domain | Transcription regulator HTH, APSES-type DNA-binding domain |
| IPR003316 | Transcription factor E2F/dimerisation partner (TDP) | E2F/DP family, winged-helix DNA-binding domain |
| IPR003656 | Zinc finger, BED-type predicted | Zinc finger, BED-type |
| IPR003657 | DNA-binding WRKY | WRKY domain |
| IPR003902 | Transcriptional regulator, GCM-like | Transcription regulator GCM domain |
| IPR003958 | Transcription factor CBF/NF-Y/archaeal histone | Transcription factor CBF/NF-Y/archaeal histone domain |
| IPR004333 | Transcription factor, SBP-box | SBP domain |
| IPR004645 | DNA-binding protein Tfx | DNA-binding protein Tfx, archaea |
| IPR004823 | TATA box binding protein associated factor (TAF) | TATA box binding protein associated factor (TAF), histone-like fold domain |
| IPR004826 | Maf transcription factor | Basic leucine zipper domain, Maf-type |
| IPR004827 | Basic-leucine zipper (bZIP) transcription factor | Basic-leucine zipper domain |
| IPR005011 | SART-1 protein | SNU66/SART1 family |
| IPR006856 | Mating-type protein MAT alpha 1 | Mating-type protein MAT alpha 1, HMG-box |
| IPR007196 | CCR4-Not complex component, Not1 | CCR4-Not complex component, Not1, C-terminal |
| IPR007396 | Negative transcriptional regulator | Transcriptional regulator PAI 2-type |
| IPR007889 | Helix-turn-helix, Psq | DNA binding HTH domain, Psq-type |
| IPR008917 | Eukaryotic transcription factor, Skn-1-like, DNA-binding | Transcription factor, Skn-1-like, DNA-binding domain superfamily |
| IPR008967 | p53-like transcription factor, DNA-binding | p53-like transcription factor, DNA-binding domain superfamily |
| IPR009057 | Homeodomain-like | Homeodomain-like superfamily |
| IPR009061 | Putative DNA binding | Putative DNA-binding domain superfamily |
| IPR009395 | GCN5-like 1 | Biogenesis of lysosome-related organelles complex 1 subunit 1 |
| IPR010770 | SGT1 | Ecd family |
| IPR010919 | SAND-like | SAND-like domain superfamily |
| IPR010982 | Lambda repressor-like, DNA-binding | Lambda repressor-like, DNA-binding domain superfamily |
| IPR011598 | Helix-loop-helix DNA-binding | Myc-type, basic helix-loop-helix (bHLH) domain |
| IPR013921 | TATA-binding related factor | Mediator complex, subunit Med20 |
| IPR016177 | DNA-binding, integrase-type | DNA-binding domain superfamily |
| IPR024061 | NDT80 DNA-binding domain | NDT80, DNA-binding domain |
| IPR025659 | Tubby C-terminal-like domain | Tubby-like, C-terminal |

## Entry types and Pfam clans

| database | type | entries |
|---|---|---|
| InterPro | Domain | 54 |
| InterPro | Family | 11 |
| InterPro | Homologous_superfamily | 15 |
| Pfam | Coiled_coil | 2 |
| Pfam | Conserved_site | 1 |
| Pfam | Domain | 77 |
| Pfam | Family | 24 |
| Pfam | Repeat | 5 |

All 109 Pfam accessions are Pfam 38.2 families; the description of 109
is the list's name (case aside); 80 belong to a clan (`pfam_clan`, the clan accession of `pfam_a.dat`: the clan names
are not in the install). 33 are integrated in an InterPro entry of the list (`integrated_in`):
the annotator counts such a pair as one family on a protein and lists both entries.

## One family, several roles (1)

List entries the release ties into one family (a Pfam family integrated in a listed InterPro entry, or in an entry
or subfamily that a row matches through) whose roles differ. On a protein the
family's role is the strongest role among the entries that matched it (`dbd`, then `coregulator`, then `conditional`);
each entry keeps its own count. A protein that matches only a `conditional` Pfam family of such a family still matches
the family's InterPro entry through the entry that integrates it, so the family is `dbd` on it.

| family | entries (role) |
|---|---|
| IPR013087 | IPR013087 (dbd), PF00096 (dbd), PF12874 (conditional), PF13894 (dbd), PF13912 (dbd) |

## The list and its sources

Shelest 2017 (Front. Genet. 8:53, doi:10.3389/fgene.2017.00053, PMID 28523015, CC BY), Table 1 "TF-type
DNA-binding domains typically found in fungal species": 79 accessions; the list's Shelest
sheet holds 80, in the table's order.

- In the list and not in Table 1: IPR012340 (IPR012340: the paper's full text does not name it; its Table S9, "List of DNA-binding domains used for the definition of TFs", could not be fetched here, so the paper's own list is not checked. Question 2: the maintainers' own addition, kept, source `PI`)
- In Table 1 and not in the list: none
- Names expanded or shortened in the workbook (13): IPR000571 "Zinc finger CCCH-type" -> "Zinc finger, CCCH-type"; IPR001083 "Copper fist DNA-binding*" -> "Copper fist DNA-binding"; IPR001138 "Zn2 Cys6 Zn_cluster*" -> "Zn_cluster"; IPR001289 "CCAAT-binding TF, subunit B" -> "CCAAT-binding transcription factor, subunit B"; IPR001471 "Pathogenesis-related TF and ERF, DBD" -> "Pathogenesis-related transcriptional factor and ERF, DNA-binding"; IPR003163 "APSES-type DNA-binding domain*" -> "APSES-type DNA-binding domain"; IPR003316 "E2F/dimerisation partner (TDP)" -> "Transcription factor E2F/dimerisation partner (TDP)"; IPR003958 "TF CBF/NF-Y/archaeal histone" -> "Transcription factor CBF/NF-Y/archaeal histone"; IPR004827 "Basic-leucine zipper (bZIP) TF" -> "Basic-leucine zipper (bZIP) transcription factor"; IPR006856 "Mating-type protein MAT alpha 1*" -> "Mating-type protein MAT alpha 1"; IPR008917 "Eukaryotic transcription factor, Skn-1-like" -> "Eukaryotic transcription factor, Skn-1-like, DNA-binding"; IPR012294 "Transcription factor TFIID, C-terminal" -> "Transcription factor TFIID, C-terminal/DNA glycosylase, N-terminal"; IPR016032 "Signal transduction response regulator, C-term. effector" -> "Signal transduction response regulator, C-terminal effector"
- MycoCosm sheet: 109 Pfam families of MycoCosm's "Transcription Factors" view (JGI). The page read was
  not reached here (MycoCosm needs a login); every name is Pfam's own description, and Pfam is CC0.

## Transposable-element families (`te_domains.tsv`)

A `te_confusable` DBD does not make a protein a transcription factor when the protein also matches one of these
families. They are chosen by a recorded query, not by hand: Pfam 38.2 families (pfam_a.dat) whose description (DE) or identifier (ID) matches /transpos\|integrase\|reverse transcriptase/i, less those whose description matches /telomerase/i (telomerase reverse transcriptase: a host enzyme, not a transposable element); /regulator of ty1 transposition/i (a host protein that regulates Ty1 transposition (RTT105, RTT107), not a transposable element); /conjugative\|conjugal/i (an accessory protein of bacterial conjugative transposons (conjugation machinery, no transposase or integrase)); /retro-transposon transporting motif/i (a nucleoporin motif named after the retrotransposon it binds, not a transposable-element domain).
147 families are kept. By question 4 the list stays as the recorded query built it, and
that answer is taken for the maintainers' confirmation: `curation_status` is `confirmed` on every
row. Left out by the query's exclusions (15):

| accession | description | why |
|---|---|---|
| PF06122 | Conjugative relaxosome accessory transposon protein | an accessory protein of bacterial conjugative transposons (conjugation machinery, no transposase or integrase) |
| PF07863 | Homologues of TraJ from Bacteroides conjugative transposon | an accessory protein of bacterial conjugative transposons (conjugation machinery, no transposase or integrase) |
| PF10599 | Retro-transposon transporting motif | a nucleoporin motif named after the retrotransposon it binds, not a transposable-element domain |
| PF10626 | Conjugative transposon protein TraO | an accessory protein of bacterial conjugative transposons (conjugation machinery, no transposase or integrase) |
| PF11474 | Telomerase reverse transcriptase, TEN domain | telomerase reverse transcriptase: a host enzyme, not a transposable element |
| PF12508 | Conjugative transposon, TraM | an accessory protein of bacterial conjugative transposons (conjugation machinery, no transposase or integrase) |
| PF12642 | Conjugative transposon protein TcpC | an accessory protein of bacterial conjugative transposons (conjugation machinery, no transposase or integrase) |
| PF12988 | TraQ conjugal transfer protein | an accessory protein of bacterial conjugative transposons (conjugation machinery, no transposase or integrase) |
| PF13150 | Conjugative transposon protein TraL | an accessory protein of bacterial conjugative transposons (conjugation machinery, no transposase or integrase) |
| PF16770 | Regulator of Ty1 transposition protein 107 BRCT domain | a host protein that regulates Ty1 transposition (RTT105, RTT107), not a transposable element |
| PF16771 | Regulator of Ty1 transposition protein 107 BRCT domain | a host protein that regulates Ty1 transposition (RTT105, RTT107), not a transposable element |
| PF17984 | Telomerase reverse transcriptase thumb DNA binding domain | telomerase reverse transcriptase: a host enzyme, not a transposable element |
| PF21399 | Telomerase reverse transcriptase, C-terminal extension | telomerase reverse transcriptase: a host enzyme, not a transposable element |
| PF23119 | Telomerase reverse transcriptase, CTE domain | telomerase reverse transcriptase: a host enzyme, not a transposable element |
| PF29694 | Regulator of Ty1 transposition protein 105 | a host protein that regulates Ty1 transposition (RTT105, RTT107), not a transposable element |

## Known regulators (`known_regulators.tsv`)

From the seed names, by a recorded rule: reviewed UniProtKB/Swiss-Prot entries of Fungi (taxon 4751) whose gene names hold the seed's name exactly, kept when their FUNCTION comment carries experimental evidence (ECO:0000269) and says what a regulator does (/regulat\|transcription\|coactivator\|activator\|repressor/i); the citation is the PubMed ids of that experimental evidence. Each kept entry is
pinned by accession, entry version, sequence version and sequence key (UniSave at that entry version);
`funsuite setup --tools tf_known_regulators` downloads exactly those sequences and builds the DIAMOND database.

| seed | class | kept | left out |
|---|---|---|---|
| AflR | pathway_specific | 4 (M2YIY2, P41765, P52957, Q6UEG8) | 1 |
| AflS/AflJ | coactivator | 3 (A0A7U2QXY7, O42716, M2YJ20) | 1 |
| GliZ | pathway_specific | 1 (Q4WMK0) | 0 |
| LovE | pathway_specific | 1 (Q9Y7D3 (added)) | 1 |
| Tri6 | pathway_specific | 2 (G0KYB3, Q00856) | 0 |
| Tri10 | pathway_specific | 1 (Q9C1B5) | 1 |
| Fum21 | pathway_specific | 1 (W7LKW1) | 0 |
| LaeA | global | 14 (A0A0H4LJX8, A0A0J9UBD6, A0A194W185, A0A437A6S9, A2SUH3, B6H9U8, B8N406, C8VQG9, G3XRG4, I1RAW4, Q2HDL4, Q2ULA2, Q4WRY5, Q6TLK5) | 0 |
| VeA | global | 14 (A0A086T5L8, A0A0D2Y4S0, B8NIF0, C8VTV4, E9RCK4, G0RL42, G3YHA8, G4N5X8, I1S537, N1PZ58, Q2GNT4, Q2UNT7, Q69B22, W7MRI4) | 0 |
| VelB | global | 9 (A0A0J9U3L6, B6HU70, B8MYL0, C8VTS4, G4MUB2, I1RCN9, L0PQJ9, Q2GSH7, W7LFK5) | 3 |
| CreA | global | 2 (A7EX74, Q01981) | 12 |
| PacC | global | 6 (Q00202, Q01864, Q4WY67, Q6H8R9, Q870A3, Q96X49) | 10 |
| AreA | global | 2 (O13415, P17429) | 4 |

**Not sourced by the rule:** LovE. No reviewed entry carries experimental evidence in its FUNCTION comment: UniProt describes the protein as a regulator from other evidence.

**Added (question 5; `curation_status` `confirmed`, the other rows are `auto`):**

- LovE: Q9Y7D3 (LOVE_ASPTE, Aspergillus terreus; entry version 78, sequence version 1, 503 residues), citation PMID:10334994 and PMID:19781329. The papers, checked on 2026-10-22 against the entry's own references in UniProtKB and the abstracts in PubMed:
  - PMID:10334994: Kennedy J, et al. Modulation of polyketide synthase activity by accessory proteins during lovastatin biosynthesis. Science 284:1368-1372 (1999), the lovastatin cluster paper the entry's sequence comes from (UniProt: nucleotide sequence, identification, pathway, probable function)
  - PMID:19781329: Huang X, Li HM. Cloning and bioinformatic analysis of lovastatin biosynthesis regulatory gene lovE. Chin Med J 122:1800-1805 (2009), whose abstract concludes that lovE is a regulatory gene and LovE a GAL4-like transcriptional factor (a cloning and a bioinformatic analysis)

The rest of question 5 (every characterized ortholog or one organism per seed; the optional `funregulation` lists
the pack mentions) has no recommendation written and stays as built: every characterized ortholog the rule keeps is
listed, and no other list is read. The rule's rows stay `auto`: they are kept
as built, but the maintainers never reviewed the rule's choices (every characterized ortholog it keeps) entry by entry,
so nothing says they are confirmed. Only the row a decision added is.

Left out, with the reason:

| seed | accession | organism | reason |
|---|---|---|---|
| AflR | P43651 | Aspergillus parasiticus | its FUNCTION comment carries no experimental evidence (ECO:0000269) |
| AflS/AflJ | Q6UEG5 | Aspergillus parasiticus (strain ATCC 56775 / NRRL 5862 / SRRC 143 / SU-1) | its FUNCTION comment does not describe a regulator: Versiconal hemiacetal acetate esterase; part of the gene cluster that mediates the biosynthesis of aflatoxins, a group o |
| LovE | Q0C8L8 | Aspergillus terreus (strain NIH 2624 / FGSC A1156) | its FUNCTION comment carries no experimental evidence (ECO:0000269) |
| Tri10 | G0KYB0 | Trichoderma arundinaceum | its FUNCTION comment carries no experimental evidence (ECO:0000269) |
| VelB | A8NYG2 | Coprinopsis cinerea (strain Okayama-7 / 130 / ATCC MYA-4618 / FGSC 9003) | its FUNCTION comment carries no experimental evidence (ECO:0000269) |
| VelB | B0CXQ2 | Laccaria bicolor (strain S238N-H82 / ATCC MYA-4686) | its FUNCTION comment carries no experimental evidence (ECO:0000269) |
| VelB | D8PJU0 | Schizophyllum commune (strain H4-8 / FGSC 9210) | its FUNCTION comment carries no experimental evidence (ECO:0000269) |
| CreA | A1C6L9 | Aspergillus clavatus (strain ATCC 1007 / CBS 513.65 / DSM 816 / NCTC 3887 / NRRL 1 / QM 1276 / 107) | its FUNCTION comment carries no experimental evidence (ECO:0000269) |
| CreA | A1DH89 | Aspergillus fischeri (strain ATCC 1020 / DSM 3700 / CBS 544.65 / FGSC A1164 / JCM 1740 / NRRL 181 / WB 181) | its FUNCTION comment carries no experimental evidence (ECO:0000269) |
| CreA | A2QCJ9 | Aspergillus niger (strain ATCC MYA-4892 / CBS 513.88 / FGSC A1513) | its FUNCTION comment carries no experimental evidence (ECO:0000269) |
| CreA | B0XSK6 | Aspergillus fumigatus (strain CBS 144.89 / FGSC A1163 / CEA10) | its FUNCTION comment carries no experimental evidence (ECO:0000269) |
| CreA | B8NGC8 | Aspergillus flavus (strain ATCC 200026 / FGSC A1120 / IAM 13836 / NRRL 3357 / JCM 12722 / SRRC 167) | its FUNCTION comment carries no experimental evidence (ECO:0000269) |
| CreA | O94130 | Botrytis cinerea | its FUNCTION comment carries no experimental evidence (ECO:0000269) |
| CreA | O94131 | Fusarium fujikuroi | its FUNCTION comment carries no experimental evidence (ECO:0000269) |
| CreA | O94166 | Aspergillus aculeatus | its FUNCTION comment carries no experimental evidence (ECO:0000269) |
| CreA | Q05620 | Aspergillus niger | its FUNCTION comment carries no experimental evidence (ECO:0000269) |
| CreA | Q4X0Z3 | Aspergillus fumigatus (strain ATCC MYA-4609 / CBS 101355 / FGSC A1100 / Af293) | its FUNCTION comment carries no experimental evidence (ECO:0000269) |
| CreA | Q9HFS2 | Cochliobolus carbonum | its FUNCTION comment carries no experimental evidence (ECO:0000269) |
| CreA | Q9P889 | Aspergillus oryzae (strain ATCC 42149 / RIB 40) | its FUNCTION comment carries no experimental evidence (ECO:0000269) |
| PacC | Q00203 | Aspergillus niger | its FUNCTION comment carries no experimental evidence (ECO:0000269) |
| PacC | Q5XL24 | Aspergillus giganteus | its FUNCTION comment carries no experimental evidence (ECO:0000269) |
| PacC | Q874A5 | Penicillium expansum | its FUNCTION comment carries no experimental evidence (ECO:0000269) |
| PacC | Q8J1U9 | Fusarium fujikuroi | its FUNCTION comment carries no experimental evidence (ECO:0000269) |
| PacC | Q8J256 | Penicillium echinulatum | its FUNCTION comment carries no experimental evidence (ECO:0000269) |
| PacC | Q8J257 | Paracoccidioides brasiliensis | its FUNCTION comment carries no experimental evidence (ECO:0000269) |
| PacC | Q96UW0 | Aspergillus parasiticus | its FUNCTION comment carries no experimental evidence (ECO:0000269) |
| PacC | Q9C1A4 | Trichophyton rubrum | its FUNCTION comment carries no experimental evidence (ECO:0000269) |
| PacC | Q9HFB3 | Aspergillus oryzae (strain ATCC 42149 / RIB 40) | its FUNCTION comment carries no experimental evidence (ECO:0000269) |
| PacC | Q9P8G9 | Colletotrichum sublineola | its FUNCTION comment carries no experimental evidence (ECO:0000269) |
| AreA | O13412 | Aspergillus niger | its FUNCTION comment carries no experimental evidence (ECO:0000269) |
| AreA | O13508 | Penicillium roqueforti | its FUNCTION comment carries no experimental evidence (ECO:0000269) |
| AreA | P78688 | Fusarium fujikuroi | its FUNCTION comment carries no experimental evidence (ECO:0000269) |
| AreA | Q01582 | Penicillium chrysogenum | its FUNCTION comment carries no experimental evidence (ECO:0000269) |

## Licences

Shelest 2017 is CC BY (Europe PMC's licence field of PMC5415576 and the article's licence statement). Pfam is
CC0 (Pfam 38.0 release notes). InterPro's names and types are copied under InterPro's terms ("This manual and
the accompanying database may be copied and redistributed freely, without advance permission, provided that
this Copyright statement is reproduced with each copy", InterPro 110.0 release notes; the statement is in the
resources' README). UniProtKB is CC BY 4.0; only accessions, versions, names and sequence keys are committed,
never a sequence. The workbook is project data.
