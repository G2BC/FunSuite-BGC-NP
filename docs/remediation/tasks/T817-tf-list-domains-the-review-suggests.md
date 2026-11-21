# T817 · BGC Annotate: fungal transcription-factor domains the review suggests adding to the list

**Status:** done (branch `t816-resolve-obsolete-regulator-families`, with T816). The user, 2026-11-20: "add them to the list". The 19 rows of *Suggested* and *DNA-binding homologous superfamilies* are in the list, less the MADS-box superfamily IPR036879 (row 17), which the review held back; the *same domain through other member databases* rows are not added (no gene moves; IPR009071 is, as row 1). See *Outcome*.

**Feature:** BGC Annotate · the PI's list of regulator families (BA-14)

Decision · effort S once decided · depends on: T816 · spec: `docs/bgc_annotate.md` §15; `src/funsuite_bgc_np/resources/tf/README.md`

## The request

The user, 2026-11-20: "make a deep review and if you find other domains that are fungal transcription factors, suggest to add."

## Method (read only; no pipeline run)

1. **Reviewed fungal transcription factors.** UniProtKB/Swiss-Prot release 2026_04, taxon Fungi (4751), reviewed: 243 proteins with
   experimental evidence (IDA, IMP, IGI, IPI, EXP) for GO:0003700 "DNA-binding transcription factor activity", 1,041 with that term at any
   evidence, 1,184 with the keywords DNA-binding and Transcription regulation (1,383 in all). Each was matched against the list of T816
   through its InterPro, Pfam, CDD, PANTHER, SUPERFAMILY, Gene3D, SMART and PROSITE cross-references. **The list finds 225 of the 243
   (92.6 %) with a `dbd` entry**, 1,001 of the 1,041 and 990 of the 1,184; the keyword set's misses are mostly chromatin remodellers,
   histones and basal machinery, which are no transcription factors.
2. **InterPro 110.0.** Every entry `mine_tf_candidates.py` finds without its batch filter (365 entries mapped by InterPro2GO to
   transcription-factor terms), every entry carried by a missed reviewed factor, and every entry whose name says a regulator or a
   DNA-binding domain (2,236 entries), kept when a reviewed fungal factor or a gene of the kept runs carries it (363).
3. **The kept runs** (368 curated Starships and *Fusarium avenaceum* `GCA_012959155.1`): the genes that carry each entry and that the
   list of T816 does not call a transcription factor.
4. InterPro's own description of each candidate (the InterPro API, 2026-11-20), and the count of fungal proteins in UniProtKB.

## Suggested (recommended role in the list's own vocabulary)

| # | accession (member signatures) | what it is | fungal proteins | reviewed fungal TFs: carry / missed today | kept runs: genes / not called | suggested |
|---|---|---|---|---|---|---|
| 1 | IPR009071 (PF00505, PF09011, PS50118, SM00398) | High mobility group box domain. The list holds only the two Pfam models, so an HMG box found by SMART or PROSITE alone is missed (the *S. pombe* mating-type factor Mc, Lsd1, Lsd2) | 19,400 | 36 / 4 | 11 / 2 | `dbd` |
| 2 | IPR018608 (PF09729, PTHR28027) | "Global transcription regulator": the fungal WOPR family (Wor1, Gti1, Pac2, Mit1, Sge1 of *Fusarium*) | 4,820 | 4 / 4 | 3 / 3 ("Gti1/Pac2 family transcription factor") | `dbd` |
| 3 | IPR037525 (PF11754, PS51821) with IPR021740 (PTHR33572) | Velvet domain and velvet factor: "the fungus-specific velvet family of regulatory proteins ... coordinating secondary metabolism and differentiation" (VeA, VelB, VosA) | 6,509 | 0 / 0 | 1 / 1 | `dbd` |
| 4 | IPR014842 (PF08731) | Iron-regulated transcriptional activator AFT (InterPro2GO: DNA-binding transcription factor activity) | 420 | 3 / 3 | 0 | `dbd` |
| 5 | IPR007147 (PF04001) | Transcription factor Vhr (Vhr1, Vhr2 of budding yeast) | 187 | 2 / 2 | 0 | `dbd` |
| 6 | IPR057962 (PF25603) | "the DNA-binding domain found in yeast SPT23 and MGA2 transcription factors" | 1,705 | 0 / 0 | 6 / 6 | `dbd` |
| 7 | IPR052973 (PTHR35392) with IPR060413 (PF27566) | Transcription factor kpeA/SAT20-like: secondary-metabolism cluster factors of ascomycetes (satratoxin SAT20, kojic acid KpeA); the genes below lack a Zn(2)Cys(6) match | 5,232 | 2 / 0 | 5 / 4 | `dbd`, `tf_specific_non_dbd` (as PTHR47785) |
| 8 | IPR053175 (PTHR38791) | Transcription factor DbaG family (a cluster co-regulator of *A. nidulans*); two of the three genes are in clusters of the *Fusarium* genome | 7,541 | 0 / 0 | 4 / 3 | `dbd`, `tf_specific_non_dbd` |
| 9 | IPR053261 (PTHR41813) | "Regulatory protein for polyketide-peptide biosynthesis" | 1,104 | 1 / 1 | 0 | `dbd`, `tf_specific_non_dbd` |
| 10 | PTHR45093 (no entry integrates it) | PANTHER family "Transcription activator MSS11" (Flo8, Mss11; their only InterPro entry is the generic LisH motif) | 731 | 3 / 3 | 0 | `dbd`, `tf_specific_non_dbd` |

**DNA-binding homologous superfamilies** (as the Zn(2)Cys(6) and bZIP superfamilies the user took in T779; flag `superfamily_suspected`;
a protein found only by the SUPERFAMILY or Gene3D model of the fold):

| # | accession | superfamily | reviewed fungal TFs: carry / missed | kept runs: genes / not called | note |
|---|---|---|---|---|---|
| 11 | IPR036887 | HTH APSES-type DNA-binding domain | 36 / 0 | 17 / 4 | |
| 12 | IPR013088 | Zinc finger, NHR/GATA-type | 42 / 0 | 16 / 2 | |
| 13 | IPR036910 | High mobility group box domain | 37 / 4 | 11 / 2 | the same genes as row 1 |
| 14 | IPR036638 | Helix-loop-helix DNA-binding domain | 35 / 1 | 13 / 1 | |
| 15 | IPR036236 | Zinc finger C2H2 | 163 / 0 | 208 / 0 | moves nothing in the data in hand |
| 16 | IPR037141, IPR038491 | NDT80 DNA-binding domain; velvet domain | 7 / 0; 0 / 0 | 0; 1 / 1 | |
| 17 | IPR036879 | Transcription factor, MADS-box (SSF55455, G3DSA:3.40.1810.10) | 13 / 0 | 263 / **113** | **caution**: 113 genes in 98 Starships carry only this fold model and nothing else ("hypothetical protein"); accepting it makes all of them regulators |

**The same domain through other member databases** (the InterPro entry of a Pfam row of the list; no gene moves in the data in hand):
IPR001606 (ARID; PS51011, SM00501), IPR003120 (Ste12-like N-terminal; SM00424), IPR018004 (KilA/APSES; SM01252), IPR007219 (the fungal
TF domain of PF04082; SM00906), IPR021858 (PF11951), IPR022210 (GCR1-like), IPR006774 (BAF1/ABF1). Role: the Pfam row's.

## Looked at and not suggested

- **IPR001005 SANT/Myb domain** (the entry of the list's PF00249): 29 genes of the kept runs would be added, 18 of them the Starship MYB
  component (`starship_machinery`), and the entry holds the SANT domains of chromatin proteins.
- **IPR018818 "Sin3 binding protein"** (Stb3): InterPro says "Stb3 may be a novel RNA-binding protein".
- **IPR061948** (the AflS/AflJ-like N-terminal domain, with PTHR43712): 7 to 14 cluster coactivators carry it, but InterPro finds it "in
  both transcriptional coactivators ... and O-methyltransferases". At most `coregulator`; the known-regulator search already holds AflS.
- **IPR013860** "areA, GATA-like domain": the three genes of the kept runs are DUF3295 proteins of the Ras-cAMP pathway.
- IPR062555 (SUM1 C-terminal, 57 fungal proteins), IPR063297 (MTF1-like, Mucoromycota), IPR028012 (Rua1 C-terminal, also Ecm8 and
  Mug26), IPR040112 (WetA): too little evidence that the entry is a transcription-factor domain; IPR015351 (RBP-J/Cbf11) is found
  already through the p53-like superfamily.
- The LisH motif, WD40 corepressors (Tup1), TBP, Maf1, the Snf2 helicases, histone folds and the TFII/TFIII subunits of the missed
  reviewed proteins: no transcription-factor domain.
- IPR050815 and IPR036395 stay `deferred` (the decisions of 2026-11-11); PTHR13044 stays `rejected`.

## What a decision does

An accepted row goes into `SIGNATURE_ADDITIONS` of `build_tf_resources.py` and `tf_candidate_decisions.tsv` (`accepted`), as in T779; the
list is rebuilt, and the annotator's cache key moves (seconds for a kept tree).

## Outcome

`SIGNATURE_ADDITIONS` of `build_tf_resources.py` (`REVIEW_DECISION`), 19 rows `accepted` of group `T817` in `tf_candidate_decisions.tsv`; the
list is 227 rows (124 `dbd`) in 181 families. The HMG box entry IPR009071 joins the family of its two Pfam rows (keyed IPR009071 now) and has six
subfamilies: BBX IPR049523 and capicua IPR058607 are matched, IPR029215 (lost DNA binding), IPR047443 (NSD2), IPR048016 (HMGXB4) and IPR055339
(WDHD1) are left out (`SUBFAMILIES_LEFT_OUT`). On the kept runs (read only, the annotator's rule rows from each kept `interproscan.json`): 2,264
proteins with a regulator row (2,236 with T816 alone), 28 new transcription-factor calls (26 on Starships, 2 in the *Fusarium* genome), no call of a
protein that had a row changes, 7 HMG proteins have their family renamed PF00505 to IPR009071. `tf_candidates_proposed.tsv` is unchanged.
Tests: `tests/test_annotation_tf.py` (each kind of addition on InterProScan's own match shape, the MADS-box superfamily and the left-out HMG boxes
making no call, the counts), `tests/test_tf_candidates.py` (the T817 decisions). Docs: `docs/bgc_annotate.md` §15 item 16, BA-14,
`docs/tf_list_validation.md`, the resources README, `CHANGELOG.md`, `CLAUDE.md`.
