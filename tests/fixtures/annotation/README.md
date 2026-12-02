# BGC Annotate gold set and tiny protein set

The fungal genes with a known function that the BGC Annotate benchmark scores against, the proteins its reference
databases leave out in benchmark mode, and a small protein set covering the classes the annotators need. Specification:
`docs/bgc_annotate.md` §4.3 (roles) and §5 rule 5 (leakage-free benchmark), and §10 (benchmark data).

**Status: every label is `curation_status=auto`, awaiting the maintainers' review.** The benchmark publishes no metric on
an `auto` label. The review changes `curation_status` (to `confirmed`, or `rejected` with the reason) in
`gold/gold_expected.tsv`; what is still open for it is listed under *Review*, and the rules already applied to the tables
under *Rules applied to the tables*.

Everything here was written by `make_gold_set.py` from the pinned sources below (last run 2026-12-02) and nothing was
typed by hand: re-running it gives the same bytes.

| file | what it holds |
| --- | --- |
| `make_gold_set.py` | the builder: downloads and checks the pinned files, applies the rules below, writes the rest |
| `gold/gold_expected.tsv` | 167 proteins: 151 MIBiG-labelled genes (`control=positive`), 8 negative controls, 8 class exemplars |
| `gold/leakage.tsv` | every protein of the gold table (sequence key and accessions): the reference databases built in benchmark mode leave them and their ≥ 95 % identity neighbours out |
| `gold/selection.tsv` | every MIBiG entry considered: each candidate of the card's 13 compounds with why it was or was not chosen, and the 31 entries of the extension |
| `gold/review.tsv` | genes left out, conflicts, genes whose MIBiG function has no evidence recorded, and review notes, each with its `disposition` |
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
translation (spec §1.5) is left out. A negative control and a class exemplar have no expected role. Any biosynthetic
role given to a negative control is a false positive: the biosynthetic roles are the ones that map a MIBiG category
other than `Other` (`biosynthetic_roles()` of the builder, read from `annotation_vocab.yaml`): `scaffold_biosynthesis`,
`tailoring`, `precursor_biosynthesis`, `activation_processing`, `transport`, `regulation` and `resistance_immunity`.
`housekeeping_likely` is not expected for a negative control. Each negative control carries the rule in its `role_rule`
(`control:no-biosynthetic-role`); a class exemplar carries none, as it is not scored.

**Review notes** (`funsuite-heuristic:gold-review-note`, in `gold/review.tsv`) change no label: a product name that
names a PKS or NRPS, a transporter or a regulator under another MIBiG category, and a `Transport` or `Regulation` gene
whose product name names neither. A review note, and a label whose MIBiG function records no evidence, are accepted as
MIBiG records them: the label is neither changed nor dropped (`disposition=label_kept`), and it stays `auto`.

## Counts

| | genes |
| --- | --- |
| labelled (positive) | 151 in 32 entries: 5 in the card tier (viriditoxin), 146 in the extension (31 entries) |
| negative controls | 8 |
| class exemplars | 8 |

By expected role (positives): `tailoring` 78 (card 4), `scaffold_biosynthesis` 39, `precursor_biosynthesis` 13 (card 1),
`regulation` 12, `transport` 7, `activation_processing` 2. No fungal gene of MIBiG 4.0 carries `Resistance/immunity`,
`Maturation`, `Precursor` or `Other`, so `resistance_immunity` and `other_enzymatic` have no gold label, and the two
FunSuite mappings of §4.3 (`Maturation` → `activation_processing`, `Precursor` → `scaffold_biosynthesis`) touch no gene.

By MIBiG evidence method (a gene with two methods counts under each): Knock-out 56, Other in vivo study 52, Activity
assay 26, Heterologous expression 8, none recorded 25 (the function is recorded with an empty evidence list, in 8 entries:
`gold/review.tsv`, kind `no_evidence_recorded`).

Card compounds:

| compound | entry chosen | genes labelled | note |
| --- | --- | --- | --- |
| gliotoxin | none | – | its only entry, BGC0000361, is retired in 4.0 ("Entry is spread over multiple contigs"; 14 gene annotations, none with a function); 5.0rc1 adds an active BGC0003307 with no gene annotation |
| viriditoxin | BGC0001866 | 5 | 4 `tailoring`, vdtA (NR-PKS) `precursor_biosynthesis` as MIBiG records it |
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

Applied on 2026-12-02; every label stays `curation_status=auto`:

1. **The extension tier is kept.** The 146 labels of the 31 extension entries stay in the gold table (`selection=extension`)
   beside the 5 labels of the card's compounds.
2. **A negative control has no expected role**, and any biosynthetic role given to one is a false positive
   (`housekeeping_likely` is not expected). The eight controls are the ones chosen; each carries
   `role_rule=control:no-biosynthetic-role` (8 rows).
3. **The two FunSuite mappings of §4.3 are approved**: `Maturation` → `activation_processing` and `Precursor` →
   `scaffold_biosynthesis` (read from `annotation_vocab.yaml`; no gene of the MIBiG part uses either).
4. **The 10 review notes and the 25 labels whose MIBiG function records no evidence are accepted as they are**: no label
   changes for them, and each of their 35 rows of `gold/review.tsv` carries `disposition=label_kept`.

## Review

What a reviewer still decides before the benchmark may use the labels (each row of `gold/gold_expected.tsv` stays `auto`
until then):

1. **Each label**: confirm it, or reject it with the reason. The 10 review notes of `gold/review.tsv` (three PKS and two
   PKS–NRPS genes that MIBiG files under `Precursor biosynthesis`: vdtA, encA, elcA and the harzianopyridone and atpenin
   PKS–NRPS; the fumiquinazoline NRPS fmqC under `Tailoring`; the pneumocandin acyl-AMP ligase and tricholignan tlnJ
   under `Transport`; the leporin and asparasone regulators named "(conserved) hypothetical protein") and the 25 labels
   with no evidence recorded (malbrancheamide, pneumocandin, byssochlamic acid, aphidicolin, ...) are accepted as they
   stand, and stay worth a second look.
2. **Whether a role that maps no MIBiG category counts as a false positive for a negative control** (for example
   `other_enzymatic` for CYP51, `other_cellular` for a tubulin, `dna_chromatin` for an actin). The rule above counts only
   the seven biosynthetic roles; the vocabulary now has twenty.
3. **Missing roles**: no gold label for `resistance_immunity` or `other_enzymatic` (no fungal gene of MIBiG carries
   `Resistance/immunity` or `Other` with an enzymatic detail), nor for the seven FunSuite roles that map no MIBiG category
   (`signaling`, `nonself_recognition`, `meiotic_drive`, `virulence`, `stress_resistance`, `dna_chromatin`,
   `other_cellular`); and none from the card's compounds besides viriditoxin.

MIBiG 5.0rc1, for information: 141 of the 151 labels are unchanged; patulin (BGC0000120, 5 genes) and burnettramic acid
(BGC0001857, 5 genes) carry no gene function there.

## Leakage list

`gold/leakage.tsv` lists every protein of the gold table (positives, negative controls and class exemplars) by sequence
key, protein accession, UniProt accession and MIBiG entry. In benchmark mode a reference database leaves out every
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
PYTHONPATH=src python tests/fixtures/annotation/make_gold_set.py --download-dir ~/scratch/t264-sources
PYTHONPATH=src python tests/fixtures/annotation/make_gold_set.py --download-dir ~/scratch/t264-sources --requery
python -m pytest tests/test_annotation_fixtures.py -q
```

The first command downloads about 125 MB (the three MIBiG files and 16 UniSave entries) into the directory named, reuses
what is already there when its checksum matches, and refuses a file whose checksum differs. A run with the pins
unchanged rewrites the same bytes. This is test-fixture tooling: the pipeline never runs it and downloads nothing.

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
  gold table the accessions, entry versions, names and organisms of 16 entries. UniProt's licence
  (`https://ftp.uniprot.org/pub/databases/uniprot/LICENSE`, read 2026-10-20) asks for its statement with each copy:

  > We have chosen to apply the Creative Commons Attribution 4.0 International (CC BY 4.0) License
  > (https://creativecommons.org/licenses/by/4.0/) to all copyrightable parts of our databases.
  >
  > All databases and documents in the UniProt FTP directory may be copied and redistributed freely, without advance
  > permission, provided that this copyright statement is reproduced with each copy.

Nothing else is committed: the downloaded archives stay in the directory given to the builder.
