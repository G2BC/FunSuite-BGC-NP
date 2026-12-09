# BGC Annotate gold set and tiny protein set

The fungal genes with a known function that the BGC Annotate benchmark scores against, the proteins its reference
databases leave out in benchmark mode, and a small protein set covering the classes the annotators need. Specification:
`docs/bgc_annotate.md` §4.3 (roles) and §5 rule 5 (leakage-free benchmark), and §10 (benchmark data).

**Status: 125 of the 250 labels are `curation_status=read`, 5 are `doubtful` and 120 are still `auto`.** The benchmark
publishes a metric on a `read` label only. A label becomes `read` or `doubtful` through `label_reading.tsv`, the reading of
the labels against their own pinned sources, which an AI assistant made and a maintainer signed (*The reading of the
labels*); what is still open is listed under *Review*, and the rules already applied to the tables under *Rules applied to
the tables*.

Everything here was written by `make_gold_set.py` from the pinned sources below (last run 2026-12-08) and nothing was
typed by hand: re-running it gives the same bytes.

| file | what it holds |
| --- | --- |
| `make_gold_set.py` | the builder: downloads and checks the pinned files, applies the rules below, writes the rest |
| `uniprot_labels.tsv` | the pins of the Swiss-Prot labels: role, accession, entry version, sequence key, basis and the sentence the role rests on (81 rows, read by the builder) |
| `literature_labels.tsv` | the pins of the labels read from a paper: role, GenBank protein accession (with its version), sequence key, basis, gene, organism, nucleotide record, PubMed id, DOI and the paper's sentence the role rests on (2 rows, read by the builder) |
| `label_reading.tsv` | the reading of the labels: one row a label that was read against its own pinned source, with the verdict (`read` or `doubtful`), a basis and what was read (130 rows, read by the builder; *The reading of the labels*) |
| `label_corrections.tsv` | the MIBiG labels whose expected role is not the one their category maps to: the gene, the category MIBiG records, the role given instead, a basis and the reason (7 rows, read by the builder) |
| `gold/gold_expected.tsv` | 250 proteins: 151 MIBiG-labelled genes, 81 Swiss-Prot-labelled proteins and 2 proteins labelled from a paper (`control=positive`, `label_source` `mibig`, `uniprot` or `literature`), 8 negative controls, 8 class exemplars |
| `gold/leakage.tsv` | every protein of the gold table (sequence key and accessions, 250 rows): the reference databases built in benchmark mode leave them and their ≥ 95 % identity neighbours out; a byte copy is the package's `resources/refhits/leakage.tsv` |
| `gold/selection.tsv` | every MIBiG entry considered: each candidate of the card's 13 compounds with why it was or was not chosen, and the 31 entries of the extension |
| `gold/review.tsv` | genes left out, conflicts, corrected labels with their reason, genes whose MIBiG function has no evidence recorded, review notes, and one row per label the reading read (`label_read`, `label_doubtful`), each with its `disposition` |
| `gold/summary.json` | the counts below (the test recomputes them from the tables) |
| `tiny.faa` | 21 proteins, one per class, each named by its sequence key (spec §1.5) exactly as the BGC Annotate runner writes an annotator's input (`proteins_fasta`) |

## Sources

### MIBiG 4.0

The newest MIBiG release (the download page lists 4.0, 2024-11-15; `mibig_json_5.0rc1.tar.bz2` of 2026-09-21 on
`dl.secondarymetabolites.org` is a release candidate and is not used). The files are those of Zenodo record 14835872
(version 4.0.1, DOI 10.5281/zenodo.14835872, licence `cc-by-4.0` in the record's metadata; the MIBiG site footer says
"This work is licensed under a Creative Commons Attribution 4.0 International License"). Their md5 is the one the record
lists; the sha256 was taken on download and is what the builder checks.

| file | size | sha256 | md5 (Zenodo) |
| --- | --- | --- | --- |
| `mibig_json_4.0.tar.gz` | 10004480 | `d02a387c7d62f8e54d7bcdc03984301e513ce56c1782ecbc9ce957a76039444f` | `ce1736f4fac7168d85dae3b37c77d3d2` |
| `mibig_gbk_4.0.tar.gz` | 83652126 | `43543f9c85316bc44e555dd2c6c37331b1a56150218b204dc14e623ea66e834b` | `4e905ea01e4d8990e24c36161aea5fbd` |
| `mibig_prot_seqs_4.0.fasta` | 31833799 | `4b196343ed82d49f2b8f3babe89d512b92f0e026040fa50b15eeb97950717e8b` | `1dd73356e63d6ba3507f9199cfd22e1c` |

URLs: `https://zenodo.org/records/14835872/files/<file>?download=1`. The Zenodo JSON archive is an uncompressed tar
despite its name; `dl.secondarymetabolites.org/mibig/mibig_json_4.0.tar.gz` is the gzip of the same 3013 files (byte for
byte), and the mirror's GenBank archive and protein FASTA have the Zenodo md5s.

What is read: the JSON entries (compounds, `status`, `completeness`, `genes.annotations[].functions` with their
`function.name`, `details` and `evidence[].method`); the `ORGANISM` lineage of each GenBank record (an entry is fungal
when "Fungi" is one of its lineage ranks; retired entries have no GenBank record); the protein FASTA (header
`<accession>.<version>|<contig>|<location>|<strand>|<gene id>|<product>|<protein id>`) for each gene's protein
accession and translation. The function names are the `name` enum of the MIBiG gene-function schema that
`annotation_vocab.yaml` pins (`mibig-secmet/schema` commit `1af03a0`, file sha256 `b497be63…`, re-read for this card: same
digest).

### UniProtKB/Swiss-Prot

Each entry is pinned by accession and entry version and fetched from UniSave at that version
(`https://rest.uniprot.org/unisave/<accession>?format=txt&versions=<n>`); the builder checks that it is reviewed, fungal
(`OC` lineage), carries the evidence listed and has the pinned sequence key. The queries ran on UniProt release 2026_03
(2026-09-02); `--requery` runs them again and prints what they pick today next to the pins. The rule: the queries of a pick
are tried in order, the first that returns entries decides, and its lowest accession is kept (both entries for the two
FAS subunits).

Negative controls (the card's list: housekeeping proteins with a fungal secondary-metabolism paralogue; *A. fumigatus*
Af293 first, *S. cerevisiae* S288C when Af293 has no reviewed entry):

| control | pinned | query | returned | evidence checked |
| --- | --- | --- | --- | --- |
| CYP51 | E9QY26 v89 (cyp51B, Af293) | `(ec:1.14.14.154) AND (reviewed:true) AND (organism_id:330879)` | E9QY26, Q4WNT5 | Pfam PF00067, EC 1.14.14.154 |
| CYP61 | Q4WK25 v121 (erg5, Af293) | `(ec:1.14.19.41) AND (reviewed:true) AND (organism_id:330879)` | Q4WK25 | Pfam PF00067, EC 1.14.19.41 |
| β-tubulin | Q4WA70 v118 (AFUA_7G00250, Af293) | `(protein_name:"tubulin beta chain") AND (reviewed:true) AND (organism_id:330879)` | Q4WA70 | Pfam PF00091 |
| actin | P60010 v209 (ACT1, S288C) | Af293 `(gene_exact:act1 OR gene_exact:actA)`, then S288C `(gene_exact:ACT1)`, each `AND (reviewed:true)` | Af293 none; P60010 | Pfam PF00022 |
| primary HMG-CoA reductase | Q4WHZ1 v126 (hmg1, Af293) | `(ec:1.1.1.34) AND (reviewed:true) AND (organism_id:330879)` | Q4WHZ1, Q4WSY2 | EC 1.1.1.34 |
| primary IMP dehydrogenase | Q4WHZ9 v120 (AFUA_2G03610, Af293) | `(ec:1.1.1.205) AND (reviewed:true) AND (organism_id:330879)` | Q4WHZ9 | EC 1.1.1.205 |
| FAS subunit β | P07149 v231 (FAS1, S288C) | `(ec:2.3.1.86) AND (reviewed:true)`, Af293 then S288C | Af293 none; P07149, P19097 | EC 2.3.1.86 |
| FAS subunit α | P19097 v242 (FAS2, S288C) | as above | as above | EC 2.3.1.86 |

Class exemplars (tiny-set classes that no MIBiG-labelled gene of the selection names; a protein of one of the card's
compounds when Swiss-Prot has one reviewed). They carry **no expected role**: MIBiG records no function for them.

| class | pinned | query (all `AND (reviewed:true)`) | evidence checked |
| --- | --- | --- | --- |
| C2H2 TF | Q00856 v79 (TRI6, *F. sporotrichioides*, trichothecene) | `(gene_exact:TRI6) AND (ft_zn_fing:C2H2) AND (organism_id:5514)` | zinc finger "C2H2-type" |
| ABC-G transporter | B6RAL1 v60 (patM, *P. expansum*, patulin; MIBiG's patulin entry BGC0000120 records no function for its ABC transporter) | `(gene_exact:patM) AND (organism_id:27334)` | Pfam PF00005, PF01061 |
| GST | A4GYZ0 v92 (gliG, Af293, gliotoxin) | `(gene_exact:gliG) AND (organism_id:330879)` | Pfam PF00043 |
| S8 peptidase | P28296 v165 (alp1, Af293) | `(gene_exact:alp1) AND (organism_id:330879)`; no reviewed fungal S8 has a secondary-metabolite pathway | Pfam PF00082 |
| S9 peptidase | P9WEN5 v11 (ophP, *O. olearius*, omphalotin) | `(gene_exact:ophP) AND (taxonomy_id:4751)` | Pfam PF00326 |
| DUF3328 | B8NM67 v62 (ustYa, *A. flavus*, ustiloxin B) | `(gene_exact:ustYa) AND (taxonomy_id:4751)` | Pfam PF11807 |
| Pyr4-family cyclase | E3UBL6 v24 (paxB, *P. paxilli*, paxilline) | `(gene_exact:paxB) AND (taxonomy_id:4751)` | Pfam PF25129 (UniProt family "paxB family") |
| PLP enzyme | B8NM72 v76 (ustD, *A. flavus*, ustiloxin B) | `(gene_exact:ustD) AND (taxonomy_id:4751)` | keyword "Pyridoxal phosphate" |

### Swiss-Prot labels

MIBiG gives no label to a gene of these nine roles: no fungal gene of MIBiG 4.0 records `Resistance/immunity` or an
enzymatic `Other`, and seven FunSuite roles (`signaling`, `nonself_recognition`, `meiotic_drive`, `virulence`,
`stress_resistance`, `dna_chromatin`, `other_cellular`) map no MIBiG category. They are labelled from reviewed
UniProtKB/Swiss-Prot fungal entries instead. A protein is labelled when a statement of its FUNCTION comment, tagged
ECO:0000269 (experimental evidence in a publication), says what the role says; the role is the one that statement
describes (read from the role's rule in `docs/features_and_rules.md` and its class in `annotation_class_map.yaml`, and
chosen for a function that holds whatever way FunSuite reaches the role), never one a keyword gave. Each protein is
pinned in `uniprot_labels.tsv` by accession and entry version, with `basis` (why that role, `uniprot:<basis>`, written
to `role_rule`) and the sentence of the statement the role rests on, quoted verbatim (`evidence_sentence`). The builder
fetches each entry at its version from UniSave and refuses the pin unless the entry is reviewed and fungal, has the
pinned sequence key, holds the sentence in a FUNCTION statement tagged ECO:0000269, and (when the statement also
carries another code: ECO:0000250 "by similarity", ECO:0000305 "curator inference", ECO:0000255 "sequence analysis")
the sentence cites a reference of its own that is tagged ECO:0000269 and does not say it rests on similarity. The row
records the statement's evidence codes (`evidence_code`) and its experimental references (`evidence_references`: all
of an ECO:0000269-only statement's, or the ones the sentence cites); `label_source` is `uniprot`, `selection` is
`uniprot_label:<role>` and `curation_status` is `auto`. No sequence is committed (`seq_key` is the key of the
sequence at that version).

The candidates came from the queries of `LABEL_QUERIES` in the builder (UniProt REST on release 2026_04, 2026-11-04; reviewed fungal entries,
Pezizomycotina first); each protein was then picked by reading its entry, so the queries list candidates and do not
regenerate the pins (`--requery` prints how many pinned proteins each still returns). Pezizomycotina proteins fill every
role but `stress_resistance`, where Swiss-Prot has no experimentally evidenced arsenic or formaldehyde detoxification
enzyme of that subphylum and four *Saccharomyces* and *Schizosaccharomyces* proteins stand beside four *Fusarium* enzymes of
the benzoxazolinone-detoxification clusters and the copper metallothionein cmtA of *Aspergillus fumigatus* (a protein
that sequesters a toxic metal: "Copper-binding metallothionein that has a minor role in copper resistance", four
papers tagged ECO:0000269).

| role | labels | taxa | proteins (gene, accession and entry version) |
| --- | --- | --- | --- |
| `signaling` | 10 | *Aspergillus* 8, *Neurospora* 2 | mkk2 B0XPE4 v81, mpkB B0Y8W7 v99, cmkA Q00771 v149, mpkA Q4WQR3 v147, sakA Q4WSF6 v146, pkcA Q4WVG0 v148, bck1 Q4WXY0 v125, cka Q8TG13 v126, hog-1 Q96TL5 v146, cmkB Q9Y899 v119 |
| `nonself_recognition` | 6 | *Podospora* 4, *Neurospora* 2 | het-S B2ACC7 v55, het-Q1 B2AXJ5 v45, het-Q2 P0DW09 v12, rcd-1-2 P0DW10 v9, het-s Q03689 v85, rcd-1-1 Q7SBA0 v67 |
| `meiotic_drive` | 4 | *Podospora* 4 | SPOK1 A0A447CCJ8 v22, SPOK3 A0A516F180 v18, SPOK4 A0A516F183 v16, SPOK2 B2AFA8 v60 |
| `virulence` | 10 | *Pyricularia* 2, *Ustilaginoidea* 2, *Aspergillus* 1, *Beauveria* 1, *Fulvia* 1, *Parastagonospora* 1, *Verticillium* 1, *Zymoseptoria* 1 | SCRE2 A0A063CBJ7 v29, SCRE7 A0A8E5HUI0 v10, Tox1 A9JX75 v53, ECP6 B3VBK9 v66, Mg1LysM F9XHX3 v48, SSR1 G2X321 v59, BAS1 G5EHI7 v41, PWL2 G5EI71 v48, Blys2 J4URT3 v47, cipC Q4WUQ8 v81 |
| `stress_resistance` | 9 | *Gibberella* 3, *Saccharomyces* 3, *Aspergillus* 1, *Fusarium* 1, *Schizosaccharomyces* 1 | cmtA A4DA78 v51, FDB1 K3VFR8 v44, SFA1 P32771 v202, YJL068C P40363 v181, AMD1 P9WEP6 v13, ARR2 Q06597 v164, SPAC3H1.10 Q10075 v134, MBL1 W7MLD5 v43, FDB2 W7NDP8 v31 |
| `dna_chromatin` | 10 | *Thermochaetoides* 3, *Metarhizium* 2, *Neurospora* 2, *Aspergillus* 1, *Fusarium* 1, *Verticillium* 1 | KMT1 A0A1L7TZE5 v32, rtt109 A0A364LXP7 v32, RAD10 E9ENZ6 v59, RAD1 E9EV02 v57, SUZ12 G0RYC6 v52, EZH2 G0SDW4 v64, RAD50 G0SHW7 v72, BRE1 G2XHL4 v70, mus-53 Q7SB49 v145, dim-5 Q8X225 v139 |
| `other_cellular` | 10 | *Neurospora* 6, *Aspergillus* 2, *Pyricularia* 2 | PEX5 G4MYV5 v71, PEX19 G4ND53 v55, ro-11 O13335 v111, nudE O74689 v113, dewA P52750 v107, hex-1 P87252 v148, eas Q04571 v132, PEX14 Q1K602 v70, PEX7 Q1K8F8 v70, wsc U9W802 v46 |
| `other_enzymatic` | 10 | *Aspergillus* 8, *Sodiomyces* 1, *Trichoderma* 1 | chiA G5EB30 v72, faeA O42807 v130, lipA P0CT91 v18, gox P13006 v149, phyA P34752 v127, cbh1 P62694 v119, xlnC Q00177 v146, pepA Q06902 v151, pel1 Q2TWM1 v88, pgaA Q9P4W4 v108 |
| `resistance_immunity` | 12 | *Aspergillus* 5, *Penicillium* 4, *Cladosporium* 1, *Fusarium* 1, *Pyrenophora* 1 | pbrD A0A0F7TWW9 v31, rstn2 A0A0L1JEW4 v41, cla4 A0A120HYZ1 v28, cfoL A0A2I2F2I5 v36, gliT E9RAH5 v72, mpaF F1DBB2 v58, TRI101 O94197 v79, ORF1 P0DXV0 v6, astD Q0CPG9 v93, af410 Q4WAY7 v121, mlcD Q8J0F4 v104, mpaF W6QIT2 v54 |

What was not checked: the sentence is Swiss-Prot's, and no label was checked against its paper. The role of each
label rests on a reading of one entry; the points a reviewer should look at first are under *Review*.

### Literature labels

A protein whose function a paper shows by experiment, and that Swiss-Prot does not hold, is labelled from the paper.
Each is pinned in `literature_labels.tsv` by the GenBank protein accession its authors deposited, with its version (a
record at a version never changes), and by its sequence key, with `basis` (why that role and what kind of experiment,
`literature:<basis>`, written to `role_rule`), the gene name the paper gives, the organism, the nucleotide record, the
PubMed id, the DOI and the sentence of the paper the role rests on, quoted verbatim (`evidence_sentence`). The builder
fetches the protein from NCBI
(`https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi?db=protein&id=<accession>&rettype=fasta&retmode=text`)
and refuses the pin unless the record is that accession and version, of that organism, with the pinned sequence key.
The row's `label_source` is `literature`, its `selection` `literature_label:<role>`, its `evidence_references`
`PubMed:<id>;doi:<doi>;GenBank:<nucleotide record>`, and its `evidence_code` is empty: no curator tagged the
sentence with an evidence code. `curation_status` is `auto`. No sequence is committed.

| role | labels | protein | pinned | paper | what the paper shows |
| --- | --- | --- | --- | --- | --- |
| `meiotic_drive` | 2 | FuSpok1 (FPOAC1_003985, chromosome 2) and FuSpok2 (FPOAC1_012971, an accessory contig) of *Fusarium poae* DAOMC 252244 | XKR89370.1 (823 aa, GenBank PQ540985.1, sequence key `15c52007c284a0c46fdcc7b62dc8a8f07fa8f59cd7fa4681f034d50d34470221`); XKR89369.1 (851 aa, GenBank PQ540984.1, sequence key `c9c58f01a9a1b836370eddc65631482198801f9aca4577641746353e7a5bfa61`) | Sandell, Forsythe, Mirandola, Jorayev, Urquhart, Granger Farbos, Saupe and Vogan, "The role of toxin/antidote genes in the maintenance and evolution of accessory chromosomes in *Fusarium*", *Genetics* 2025, 231(4): iyaf197, doi:10.1093/genetics/iyaf197, PubMed 40973630 | each gene with a point mutation in its resistance domain (the change that corresponds to D667A of *Podospora* SPOK3) strongly inhibits the growth of *Saccharomyces cerevisiae*: a toxin that its own antidote function holds in check |

They are the first labels of the role outside *Podospora*, so the benchmark's `meiotic_drive` labels are no longer only
the four proteins the family was defined on: each is 29 to 31 % identical to the four *Podospora* SPOK labels over 80 %
or more of its length (DIAMOND 2.2.8 `--very-sensitive` against the installed Swiss-Prot Fungi references, 2026-12-08),
and no reference of the four reference databases or of TCDB is 80 % identical to either. No annotator has run on them:
whether the pipeline's spore-killer class reads them is what the benchmark measures. **What the paper does not show:**
drive in a cross. The experiment is a
toxicity assay in yeast, and the authors propose that the genes maintain accessory chromosomes during vegetative
growth; the label says that the protein is a spore-killer toxin and antidote, which is what the role's class reads, not
that the gene distorts the transmission of alleles in *F. poae*. Four other genes the paper tested had no effect in
yeast (NECHADRAFT_82228 of *F. vanettenii*, FOXG_14281, FOXG_14774 and FOXG_07107 of *F. oxysporum* f. sp.
*lycopersici*) and are not labelled, in either direction. The deposited FuSpok1 differs from the RefSeq model of the
same locus (XP_044707250.1, 805 aa): the authors found one more G at positions 1,848 to 1,851 than the reference
assembly has, so the pin is their record and not the RefSeq protein. FuSpok2 is identical to RefSeq XP_044701496.1.

## Rules

**Entries.** *Card tier*: for each of the card's 13 compounds, the MIBiG entries whose compound names match its pattern
(`CARD_COMPOUNDS` in the builder; "a trichothecene" and "aflatoxin or sterigmatocystin" match every member name listed
there). Among the active fungal ones, the card's rule takes the one with the most gene annotations; ties go to the most
labelled genes, then a complete entry, then the most proteins in the FASTA, then the lowest accession. Retired and pending
entries are not used. *Extension tier* (not in the card, kept): every other active fungal entry
whose genes carry a MIBiG function.

**Labels.** A gene is labelled when MIBiG records a function for it. Its expected role is the role
`annotation_vocab.yaml` maps the category to (spec §4.3: the builder reads the vocabulary, it does not copy the table).
`Other` gives `other_enzymatic` only when its `details` name an enzymatic activity (a word in *-ase*), else the gene is
left out; a gene whose categories map to two roles is left out as a conflict; a gene with no FASTA record or no usable
translation (spec §1.5) is left out. A gene named in `label_corrections.tsv` takes the role written there (see *Label
corrections*). A negative control and a class exemplar have no expected role. Any biosynthetic
role given to a negative control is a false positive: the biosynthetic roles are the ones that map a MIBiG category
other than `Other` (`biosynthetic_roles()` of the builder, read from `annotation_vocab.yaml`): `scaffold_biosynthesis`,
`tailoring`, `precursor_biosynthesis`, `activation_processing`, `transport`, `regulation` and `resistance_immunity`.
`housekeeping_likely` is not expected for a negative control. Each negative control carries the rule in its `role_rule`
(`control:no-biosynthetic-role`); a class exemplar carries none, as it is not scored.

**Review notes** (`funsuite-heuristic:gold-review-note`, in `gold/review.tsv`) change no label: a product name that
names a PKS or NRPS, a transporter or a regulator under another MIBiG category, and a `Transport` or `Regulation` gene
whose product name names neither. A review note, and a label whose MIBiG function records no evidence, are accepted as
MIBiG records them: the label is neither changed nor dropped (`disposition=label_kept`). Every one of them was read
afterwards (*The reading of the labels*), five of them as `doubtful`.

**Label corrections** (`label_corrections.tsv`). A MIBiG label is the role its category maps to, with one exception: a
gene named in this table takes the role written there. The category MIBiG records stays in `mibig_functions`, the
row's `role_rule` ends with the correction's basis (`mibig:Precursor biosynthesis;correction:megasynthase-builds-the-scaffold`),
and `gold/review.tsv` holds the reason (kind `label_corrected`, `disposition=label_corrected`). The table holds 7 rows: the 5
megasynthases and the 2 trans-acting enoyl reductases the reading corrected. A correction is written against the categories MIBiG records for the gene: the builder stops when
they differ, when the gene name differs, or when a correction names no labelled gene, so a later MIBiG release is read
again by a person and never corrected blindly. Five of the seven genes are megasynthases that MIBiG files under
`Precursor biosynthesis`: the non-reducing polyketide synthases encA (endocrocin, BGC0001118), elcA (elsinochrome C,
BGC0001865) and vdtA (viriditoxin, BGC0001866), and the PKS–NRPS hybrids KKP04599.1 (harzianopyridone, BGC0002066) and
EPS34234.1 (atpenin B, BGC0002067). Each assembles the chain its compound is built from, which `annotation_vocab.yaml`
calls `scaffold_biosynthesis` ("builds the core scaffold"); `precursor_biosynthesis` is "a building block the scaffold
enzyme uses". MIBiG itself files the same enzyme types under `Scaffold biosynthesis` in most entries: of the 435
antiSMASH core genes with a ketosynthase or condensation domain whose function MIBiG 5.0rc1 curates, 414 are filed
under `Scaffold biosynthesis` and 14 under `Precursor biosynthesis`. The other two rows are the trans-acting enoyl
reductases of those two PKS–NRPS clusters (KKP04596.1, EPS34237.1), which the reading corrected: such an enzyme
reduces the growing chain on its megasynthase and makes no building block, and MIBiG files the same enzyme of the
aspyridone cluster (apdC) and of the burnettramic acid cluster (BuaC) under `Scaffold biosynthesis`. The same seven
genes are references of the MIBiG database, and reconciliation reads them the same way (policy P1,
`reference_roles.MIBiG.role_corrections` of `annotation_policies.yaml`; a test keeps the two lists equal).

**Swiss-Prot labels** follow the rules of *Swiss-Prot labels* above. A label is never a protein another row already is:
the builder stops when the sequence key or the accession of a label is one of a MIBiG gene, a control or an exemplar.
**Literature labels** follow the rules of *Literature labels* above, and the same check: a literature label is no
protein another row, a Swiss-Prot label included, already is.

## Counts

| | genes |
| --- | --- |
| labelled (positive) | 234: 151 from MIBiG in 32 entries (5 in the card tier, viriditoxin, and 146 in the extension, 31 entries), 81 from Swiss-Prot and 2 from a paper |
| negative controls | 8 |
| class exemplars | 8 |

By expected role (MIBiG positives): `tailoring` 78 (card 4), `scaffold_biosynthesis` 44 (card 1; 5 by a label correction), `precursor_biosynthesis` 8,
`regulation` 12, `transport` 7, `activation_processing` 2. No fungal gene of MIBiG 4.0 carries `Resistance/immunity`,
`Maturation`, `Precursor` or `Other`, so the two FunSuite mappings of §4.3 (`Maturation` → `activation_processing`,
`Precursor` → `scaffold_biosynthesis`) touch no gene, and `resistance_immunity`, `other_enzymatic` and the seven roles
that map no category are labelled from Swiss-Prot (81 labels, the table above): `resistance_immunity` 12, `signaling`
10, `virulence` 10, `dna_chromatin` 10, `other_cellular` 10, `other_enzymatic` 10, `stress_resistance` 9,
`nonself_recognition` 6, `meiotic_drive` 4; and 2 more `meiotic_drive` labels come from a paper (*Literature labels*).

By MIBiG evidence method (a gene with two methods counts under each): Knock-out 56, Other in vivo study 52, Activity
assay 26, Heterologous expression 8, none recorded 25 (the function is recorded with an empty evidence list, in 8 entries:
`gold/review.tsv`, kind `no_evidence_recorded`).

Card compounds:

| compound | entry chosen | genes labelled | note |
| --- | --- | --- | --- |
| gliotoxin | none | – | its only entry, BGC0000361, is retired in 4.0 ("Entry is spread over multiple contigs"; 14 gene annotations, none with a function); 5.0rc1 adds an active BGC0003307 with no gene annotation |
| viriditoxin | BGC0001866 | 5 | 4 `tailoring`, vdtA (NR-PKS) `scaffold_biosynthesis` by a label correction (MIBiG files it under `Precursor biosynthesis`) |
| lovastatin | BGC0000088 | 0 | no gene annotation (BGC0000098, monacolin K, also none) |
| compactin (ML-236B) | BGC0000039 | 0 | no gene annotation |
| paxilline | BGC0001082 | 0 | 8 gene annotations, none with a function |
| ustiloxin B | BGC0000627 | 0 | no gene annotation |
| a trichothecene | BGC0001278 (T-2 toxin) | 0 | 5 active candidates, none annotated; the most proteins wins |
| aflatoxin or sterigmatocystin | BGC0000011 | 0 | 8 active candidates, none annotated; the most proteins wins |
| fumigermin | none | – | no MIBiG entry (4.0, 3.1 or 5.0rc1) |
| xanthocillin | none | – | BGC0001990 (3.1) is absent from 4.0 and 5.0rc1 |
| mycophenolic acid | BGC0000104 | 0 | 5 active candidates, none annotated; the complete entry wins |
| aspterric acid | BGC0001475 | 0 | no gene annotation |
| fellutamide B | BGC0001399 | 0 | no gene annotation |

Left out: 0 labelled genes (every function-carrying gene matched one FASTA record and has a sequence key); 0 conflicts.

## Rules applied to the tables

These rules are applied to every label, before the reading:

1. **The extension tier is kept.** The 146 labels of the 31 extension entries stay in the gold table (`selection=extension`)
   beside the 5 labels of the card's compounds.
2. **A negative control has no expected role**, and any biosynthetic role given to one is a false positive
   (`housekeeping_likely` is not expected). The eight controls are the ones chosen; each carries
   `role_rule=control:no-biosynthetic-role` (8 rows). **Only the seven biosynthetic roles count.** The vocabulary has
   twenty roles, and one of the other thirteen is a right answer for such a protein (`other_enzymatic` for CYP51, IMP
   dehydrogenase or a fatty acid synthase subunit, `other_cellular` for a tubulin): the controls exist to catch the
   claim "this protein belongs to a secondary-metabolite cluster", and counting a correct "enzyme of no stated pathway
   role" would penalise a right call. **A report of the benchmark must list the role every control
   received**, so a role of
   the thirteen that is wrong for the protein (`virulence` on an actin) is seen and not silently passed. The two
   fatty-acid-synthase subunits are the controls that ask whether a ketosynthase domain alone makes a polyketide
   synthase: the class map reads the domains only the two subunits carry before the polyketide-synthase class (class
   `fatty_acid_synthase`, `other_enzymatic`).
3. **The two FunSuite mappings of §4.3 are approved**: `Maturation` → `activation_processing` and `Precursor` →
   `scaffold_biosynthesis` (read from `annotation_vocab.yaml`; no gene of the MIBiG part uses either).
4. **The 5 review notes and the 25 labels whose MIBiG function records no evidence are accepted as they are**: no label
   changes for them, and each of their 30 rows of `gold/review.tsv` carries `disposition=label_kept`.
5. **Seven genes that MIBiG files under `Precursor biosynthesis` are labelled `scaffold_biosynthesis`**
   (`label_corrections.tsv`; *Label corrections* above): the megasynthases encA, elcA, vdtA, KKP04599.1 and EPS34234.1,
   and the two trans-acting enoyl reductases KKP04596.1 and EPS34237.1 the reading corrected. Each has a
   `label_corrected` row in `gold/review.tsv` with the reason, and the product-name review note a megasynthase carried
   is gone.

## The reading of the labels

`label_reading.tsv` holds the reading of the labels: one row a label that was read against its own pinned source, with
the verdict and what was read. The reading was made by an AI assistant from the pinned sources alone (the MIBiG gene
annotations and their evidence methods, the Swiss-Prot function statements and evidence codes, the paper of a literature
label), and a maintainer signed it as it stands, the 2 corrections and the 5 `doubtful` verdicts with it (`signed_by` and
`signed_on` in the table's header). The signature covers the rows it was given on: the header records their sha256
(`signed_rows_sha256`), and a row added or changed later stops the build until it is read again and the table signed
again.

**What was read, in this order**: the 8 negative controls; the 7 labels a core call would reverse; the 27 labels with a
review note or with no evidence method recorded; the 26 Swiss-Prot labels this file says to read first (below); a random
sample of 59 of the 171 labels left (seed 837 over the table sorted by source, accession and gene); and the 3 labels
added after that list was drawn (cmtA and the two literature labels). **130 labels**: 125 `read` and 5 `doubtful`.

**What the reading changed.** Two labels: the trans-acting enoyl reductases of the harzianopyridone and atpenin clusters
(KKP04596.1, EPS34237.1), which MIBiG files under `Precursor biosynthesis`. Such an enzyme reduces the growing chain on
its megasynthase and makes no building block, so "a building block the scaffold enzyme uses" does not describe it, and
MIBiG files the same enzyme of the aspyridone cluster (apdC, on an activity assay and heterologous expression) and of
the burnettramic acid cluster (BuaC) under `Scaffold biosynthesis`. Both labels are `scaffold_biosynthesis`
(`label_corrections.tsv`), and `P1`'s MIBiG `role_corrections` carry the same two rows, so a real run and the
benchmark's expected answer cannot drift apart. Every row of the table whose product names an enoyl reductase was then
read: these two are the only ones of their kind, so the pattern is settled for the whole table and not estimated from
the sample.

**The 5 labels the reading does not support** (`doubtful` in `gold/gold_expected.tsv`, `label_doubtful` in
`gold/review.tsv`): the pneumocandin acyl-AMP ligase GLligase and the tricholignan tlnJ under `Transport`, the leporin
and asparasone regulators named "(conserved) hypothetical protein" under `Regulation`, and the byssochlamic acid bfR2,
a 219 aa record of a symporter family whose proteins are three times as long. Each label is left exactly as its source
records it, and the benchmark publishes no metric on it.

**What a `read` label means for the benchmark**: the benchmark publishes a metric on a `read` label only. A `doubtful`
label and a label the reading does not name (`auto`, 120 of the 250 rows) are left out. Of the 59 sampled labels, 2
were corrected and the other 57 were read as they stand, so the labels that were not read carry an error rate below
about 5 % with 95 % confidence.

## Review

The reading in `label_reading.tsv` is signed. A verdict a maintainer corrects later is written with its reason, and the
table is signed again. What a maintainer may still decide is in the rows below:

1. **The 81 Swiss-Prot labels**, read as the reading records them (26 of them one by one). What to look at:
   - `stress_resistance` (9): Swiss-Prot has no experimentally evidenced arsenic or formaldehyde detoxification enzyme
     of Pezizomycotina. SFA1 and YJL068C (formaldehyde), ARR2 (its statement says only "Involved in resistance to
     arsenic compounds", no enzyme) and the *S. pombe* phytochelatin synthase (cadmium and arsenate) are yeast proteins;
     FDB1, MBL1, AMD1 and FDB2 detoxify a plant benzoxazolinone, not one of the two compounds the role's rule names;
     cmtA binds copper and its statement calls its role in copper resistance "minor".
   - `nonself_recognition` (6): only het-s and het-S have the HeLo / prion-forming domain the role's rule reads; het-Q1,
     rcd-1-1 and rcd-1-2 are gasdermin-like and het-Q2 is a subtilisin-like protease, all of them non-self-recognition
     proteins by their statements (a function the rule does not read by family).
   - `resistance_immunity` (12): the cluster's own copy of the inhibited target for mpaF (two), astD, pbrD, mlcD,
     cla4, cfoL, af410, rstn2 and ORF1; gliT and TRI101 are self-protection genes that detoxify the product and are not a
     copy of a target. The self-resistance pumps are left out (a pump that exports the product is `transport`).
   - `virulence` (10) and `signaling` (10): effectors and kinases chosen so that a label is not also the other role: a
     kinase whose statement is about infection (PMK1, MPS1, MST7, SNF1 of *F. virguliforme*) is not a `signaling` label.
   - `other_cellular` (10): non-enzymes (Woronin body, peroxisome import, nuclear migration, hydrophobin proteins). A
     hydrophobin and a peroxin are `other_cellular`: each is a protein of known cellular function (the cell-surface coat;
     the peroxisomal import machinery) that no biosynthetic, transport or regulatory role covers, and neither is read as a
     virulence family any more (the two hydrophobin families are `context_only`, so such a gene keeps this role).
     `dna_chromatin` (10): histone modifiers and DNA-repair proteins.
2. **The 2 literature labels** (`meiotic_drive`): the reading keeps them. The paper shows that each protein kills
   yeast once its resistance domain is mutated, which is the toxin and the antidote the role's class reads, and the
   label claims that and nothing more: drive in a cross of *F. poae* is not shown, and *Literature labels* above says
   so beside the rows. What a maintainer may still decide is whether the role should rest on drive shown in the
   organism itself, which would drop both labels (and with them the only `meiotic_drive` labels outside *Podospora*).
3. **The 13 compounds of the card tier** (of them lovastatin, compactin, mycophenolic acid, aspterric acid, fellutamide B): MIBiG records no
   gene function for them (see *Counts*); Swiss-Prot gives the self-resistance genes mlcD (compactin), the mpaF pair
   (mycophenolic acid) and astD (aspterric acid) as `resistance_immunity` labels, and no label for the others.

MIBiG 5.0rc1, for information: 141 of the 151 labels are unchanged; patulin (BGC0000120, 5 genes) and burnettramic acid
(BGC0001857, 5 genes) carry no gene function there.

## Leakage list

`gold/leakage.tsv` lists every protein of the gold table (MIBiG, Swiss-Prot and literature positives, negative controls and class
exemplars) by sequence key, protein accession, UniProt accession and MIBiG entry (`source` is `uniprot` for the
Swiss-Prot ones, which are references of the Swiss-Prot Fungi database the annotator searches, and `genbank` for the
literature ones, which are in none of the reference databases today and are listed so that they stay out). The package ships a byte
copy, `src/funsuite_bgc_np/resources/refhits/leakage.tsv`, that a test keeps equal; the benchmark databases record its
sha256, so a database built from an older list is refused until it is built again. In benchmark mode a reference database leaves out every
protein with one of these sequence keys or accessions and every protein at ≥ 95 % identity to one of them (a DIAMOND
self-search of the reference set, spec §5 rule 5; the reference-database builders do it).

## The tiny protein set

One protein per class, every one a row of the gold table (`tiny_class`):

| class | protein | source | expected role |
| --- | --- | --- | --- |
| p450 | hasH EAL92287.1 | MIBiG BGC0000372 | tailoring |
| zn2cys6_tf | hasA EAL92294.1 | MIBiG BGC0000372 | regulation |
| c2h2_tf | TRI6 Q00856 | Swiss-Prot exemplar | – |
| mfs_transporter | bfL12 ANF07276.1 | MIBiG BGC0001340 | transport |
| abc_g_transporter | patM B6RAL1 | Swiss-Prot exemplar | – |
| gst | gliG A4GYZ0 | Swiss-Prot exemplar | – |
| s8_peptidase | alp1 P28296 | Swiss-Prot exemplar | – |
| s9_peptidase | ophP P9WEN5 | Swiss-Prot exemplar | – |
| duf3328 | ustYa B8NM67 | Swiss-Prot exemplar | – |
| pyr4_family_cyclase | paxB E3UBL6 | Swiss-Prot exemplar | – |
| nr_pks | tropA EED18001.1 | MIBiG BGC0000154 | scaffold_biosynthesis |
| hr_pks | bfpks1 ANF07288.1 | MIBiG BGC0001340 | scaffold_biosynthesis |
| nrps | hasD EAL92291.2 | MIBiG BGC0000372 | scaffold_biosynthesis |
| ab_hydrolase | psoB EAL85114.1 | MIBiG BGC0001037 | tailoring |
| sdr | vdtF XP_028481816.1 | MIBiG BGC0001866 | tailoring |
| o_methyltransferase | hasC EAL92292.1 | MIBiG BGC0000372 | tailoring |
| fad_monooxygenase | fmqB EAL89047.1 | MIBiG BGC0000355 | tailoring |
| multicopper_oxidase | vdtB XP_028481812.1 | MIBiG BGC0001866 | tailoring |
| plp_enzyme | ustD B8NM72 | Swiss-Prot exemplar | – |
| cyp51 | cyp51B E9QY26 | Swiss-Prot negative control | – |
| actin | ACT1 P60010 | Swiss-Prot negative control | – |

A MIBiG protein stands for its class when its MIBiG `product` names it (the builder checks the pattern of `TINY`); a
Swiss-Prot protein when its entry carries the evidence listed above. No annotator has run on these proteins yet: the
annotator cards measure what each tool says about them.

## Regenerate

```bash
PYTHONPATH=src python tests/fixtures/annotation/make_gold_set.py --download-dir ~/scratch/gold-sources
PYTHONPATH=src python tests/fixtures/annotation/make_gold_set.py --download-dir ~/scratch/gold-sources --requery
cp tests/fixtures/annotation/gold/leakage.tsv src/funsuite_bgc_np/resources/refhits/leakage.tsv
python -m pytest tests/test_annotation_fixtures.py -q
```

The first command reads `uniprot_labels.tsv`, `literature_labels.tsv` and `label_corrections.tsv` and downloads about 125 MB (the three MIBiG
files, 97 UniSave entries, 16 controls and exemplars and 81 labels, and the 2 GenBank protein records of the literature labels) into the directory named, reuses what is already there when its checksum matches, and refuses a file whose
checksum differs or whose entry is not the version pinned. A run with the pins unchanged rewrites the same bytes. This is test-fixture tooling: the pipeline never runs it and downloads nothing.

## `characterized_gene/rows.json`

Real, cut-down evidence rows of five genes' clusters from the kept 368-Starship batch (`starbase-curated-ebc-v0.2`: SSB002279.1's `afumA` to `afumD` genes, a `BAS1` effector of SSB0005223.1, an HrmA cluster protein of
SSB000034.1, a `pgaB` gene of SSB000654.1 whose every Swiss-Prot Fungi hit is of another family, and the Starship MYB of SSB000395.1): the `reference_homology` `ref_hit` rows with an identity of at least 0.9 (Swiss-Prot Fungi 2026_03,
FunBGCs, MIBiG 5.0rc1 pre-release), the `starship_family_gene` row of the MYB, and the FunBGCs symbol and protein name of each S1 pair (from the installed `curated_bgc` table). The qualifiers are cut to the keys the rule of
`bgc_annotate/characterized_gene.py` reads. `tests/test_characterized_gene.py` is the only reader; the same cases, as the GeneAnnotation reconciliation wrote, are `web/src/tests/characterizedGene.records.json`.

## Licences and attribution

- **MIBiG**: CC BY 4.0. Zdouc, Blin, Louwen, Navarro et al., "MIBiG 4.0: advancing biosynthetic gene cluster curation
  through global collaboration", *Nucleic Acids Research* 2025, 53(D1): D678–D690, doi:10.1093/nar/gkae1115; data
  Zenodo 10.5281/zenodo.14835872 (MIBiG 4.0.1). The gold table copies MIBiG accessions, compound and gene names,
  products and function categories; `tiny.faa` copies 11 MIBiG protein translations (INSDC translations as MIBiG
  distributes them). Changes: selected, mapped to FunSuite roles, keyed by sequence.
- **UniProt**: CC BY 4.0. The UniProt Consortium, "UniProt: the Universal Protein Knowledgebase in 2025", *Nucleic
  Acids Research* 2025, 53(D1): D609–D617, doi:10.1093/nar/gkae1010. `tiny.faa` copies 10 Swiss-Prot sequences and the
  gold table the accessions, entry versions, names and organisms of 97 entries and, for the 81 labels, one quoted
  sentence of each FUNCTION comment with its evidence codes and references. UniProt's licence
  (`https://ftp.uniprot.org/pub/databases/uniprot/LICENSE`, read 2026-10-20) asks for its statement with each copy:

  > We have chosen to apply the Creative Commons Attribution 4.0 International (CC BY 4.0) License
  > (https://creativecommons.org/licenses/by/4.0/) to all copyrightable parts of our databases.
  >
  > All databases and documents in the UniProt FTP directory may be copied and redistributed freely, without advance
  > permission, provided that this copyright statement is reproduced with each copy.

- **The literature labels**: the gold table copies, for two proteins, the GenBank accession, the protein name and the
  organism of the record, and one sentence of the paper. The paper is open access under CC BY 4.0 (Sandell et al.,
  *Genetics* 2025, 231(4): iyaf197, doi:10.1093/genetics/iyaf197; the sentence is quoted unchanged, with its markup
  removed). GenBank: NCBI places no restrictions on the use or distribution of GenBank data, and a submitter may
  claim rights of their own in a record (`https://www.ncbi.nlm.nih.gov/genbank/`); no sequence of the two records is
  committed, only its sequence key.

Nothing else is committed: the downloaded archives stay in the directory given to the builder.
