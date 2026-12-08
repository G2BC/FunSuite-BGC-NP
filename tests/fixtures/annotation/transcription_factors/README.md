# Real InterProScan 6.0.3.0 matches and DIAMOND hits for the transcription-factor annotator (T276)

Genuine output, trimmed, not a hand-written approximation. It exists so that `transcription_factors`
(`src/funsuite_bgc_np/bgc_annotate/tf.py`, spec `docs/bgc_annotate.md` §15) is tested against what InterProScan 6.0.3.0
writes for the domains of the PI's list (`src/funsuite_bgc_np/resources/tf/tf_domains.tsv`) and what DIAMOND 2.2.8 answers
against the known regulators `funsuite setup --tools tf_known_regulators` installs.

## Provenance

| item | value |
| --- | --- |
| input | `NC_007199.1` (*A. fumigatus* Af293 chromosome 6, RefSeq `GCF_000002655.1`): its 1,248 proteins |
| InterProScan | 6.0.3.0 (`ebi-pf-team/interproscan6` commit `f3dd58b0`), InterPro 110.0, the 20 free members of the default set plus SignalP-Euk from the user's licensed copy; `--goterms --pathways --formats json,tsv` (card T256's run, used by the trees of T268, T269 and T275) |
| DIAMOND | 2.2.8 (`funsuite-mibig-blast`), `blastp --very-sensitive --evalue 0.001 --max-target-seqs 0` against the 60 known regulators of `known_regulators.tsv` (UniProtKB, the entry versions it pins; 59 until T331 added LovE, Q9Y7D3: the same three hits, the E-values only a little larger for the one more entry of the database), run by `tf_known_regulators.KnownRegulatorSearch` on the twelve proteins below, each named by its sequence key |
| trimmed by | `python tests/fixtures/annotation/transcription_factors/trim_tf_run.py <results>/NC_007199.1 tests/fixtures/annotation/transcription_factors <DIAMOND table>` (with the funsuite package importable; the same input gives the same bytes) |

## What was kept and what was dropped

Every value kept is the one InterProScan, the run's record or DIAMOND wrote.

- Twelve proteins (`KEEP` in the script). The tests put the first nine in two consolidated BGCs of a synthetic tree and
  leave the other three outside every BGC (the fixture's run still holds them, as a genome-wide run would; since
  decision 41 the pipeline never sends them to InterProScan, and since decision 48 no table counts them):
  - `AFUA_6G09630`, GliZ of the gliotoxin cluster: a Zn(2)Cys(6) domain with canonical cysteine spacing and no
    fungal-specific domain; DIAMOND finds it as itself (UniProt Q4WMK0, identity 1.0);
  - `AFUA_6G07230`: a Zn(2)Cys(6) domain and a fungal-specific domain (PF04082);
  - `AFUA_6G03430`: the Zn(2)Cys(6) entry IPR001138 through CDD and PROSITE only (no Pfam PF00172 match), cysteine
    spacing not canonical;
  - `AFUA_6G12150`: a bZIP protein, one family of the list (IPR004827 of Shelest 2017 and PF00170 of MycoCosm);
  - `AFUA_6G00400`: the fungal-specific domain PF11951 alone;
  - `AFUA_6G08450`: a Nab2-type zinc finger (PF14608), a `conditional` entry only;
  - `AFUA_6G09530`: no match at all ("searched, no row");
  - `AFUA_6G09940`: a Psq helix-turn-helix (IPR007889, a `te_confusable` DBD) on a protein that also matches the Tc5
    transposase DNA-binding domain PF03221 of `te_domains.tsv`: the DBD does not count;
  - `AFUA_6G05070`: the C2H2 family of the list (IPR013087, the valid entry for the workbook's obsolete IPR007087, and PF12874: a `dbd` and a `conditional` entry);
  - outside the BGCs: `AFUA_6G07800` (Zn(2)Cys(6)), `AFUA_6G02690` (C2H2, PF00096) and `AFUA_6G12522` (HSF and a
    response-regulator receiver domain).
- Of every kept result, only the matches the annotator reads: a signature or InterPro entry of the list
  (`match_accessions`), a fungal-specific domain, a COILS coiled coil and a transposable-element Pfam family. SignalP 6's
  predictions are dropped with the rest (the user's licensed copy, board decision 40). The GO and pathway
  cross-references of a kept match (`goXRefs`, `pathwayXRefs`) are dropped: the annotator reads none.
- `interproscan/interproscan.json`: InterProScan's JSON of the twelve results (re-serialised with one-space
  indentation), its top-level release keys unchanged. `interproscan.tsv`: the rows of the same proteins and signatures,
  unchanged. `proteins.fasta`: the twelve proteins as the run sent them.
- `interproscan/NC_007199.1_interproscan_run.json`: the run's record, `proteome` and `results` recomputed for the trimmed
  files with the product's own `interproscan.tsv_summary`; every absolute path is `<path>/<its last part>`.
- `diamond_known_regulators.tsv`: DIAMOND's table for the twelve proteins, unchanged: GliZ against itself, and two hits
  the thresholds refuse (CreA Q01981 at 45 % identity over 31 residues, Fum21 W7LKW1 at 35 %).

## How the tests use it since T316

Since decision 41 (T316) BGC Annotate's `interproscan_ingest` runs InterProScan and SMIPS itself, on the proteins of the
consolidated BGCs, and the other annotators read the run it assembles. The fixture is no longer copied into a results tree:
`tests/annotation_interproscan_testkit.py` stands in for Nextflow's and `smips.pl`'s processes only, and answers a chunk with
this run's results (and SMIPS table) for the proteins the chunk sent, so FunSuite's own run, record, SMIPS run, annotator and
assembly code runs as it does for real. The files themselves are unchanged: they are still the genome-wide run described
above.

## The InterPro 110.0 resolution of the obsolete accessions (T488, T816)

`interpro_110_resolution.tsv` is not InterProScan output on proteins: it is InterPro 110.0's own state of the six
accessions of the PI's workbook that the release no longer holds (`in_interpro_110` `no`; the list `replaces` each), of every
accession their rows match through, and of **every entry below an entry of the list** in the release's hierarchy, with the entry
itself (`yes`, with the catalogue's `database`, `type`, `name`, `description` and `integrated_in`, and `parent`, the entry directly
above it, empty at the top and for a member signature): 153 rows, among them the 116 subfamilies of 19 rows, the 103 the list matches
and the 13 it leaves out alike. `tests/test_annotation_tf.py` reads it in the unit tier, so the test needs no network and no install. Made by
`python tests/fixtures/annotation/transcription_factors/trim_interpro_resolution.py <InterProScan install>/data/interpro/110.0/entries.json
<InterPro 110.0's ParentChildTreeFile.txt> tests/fixtures/annotation/transcription_factors/interpro_110_resolution.tsv` (the same inputs
give the same bytes; the hierarchy file is `https://ftp.ebi.ac.uk/pub/databases/interpro/releases/110.0/ParentChildTreeFile.txt`,
671,496 bytes, the file `build_tf_resources.py` pins by sha256, which no InterProScan install holds), and the
`integration` test `test_the_installed_interpro_110_agrees_with_the_resolution_fixture` re-derives the catalogue's columns from an
installed release. The file is `.tsv`, so `git add -f` it.

## A protein that matches only subfamilies of an entry of the list (T816)

`signatures/interproscan.subfamilies.json` is real InterProScan 6.0.3.0 output (InterPro 110.0) for one protein of a curated Starship,
`SSB000343.1_g00370` (211 residues), taken from the kept run of the 368-Starship batch and trimmed by
`trim_tf_signatures.py <results folder> .../signatures/interproscan.subfamilies.json --subfamilies` (the matches of the whole list; GO and
pathway cross-references dropped). Its only matches of the list are Pfam PF26177 and PF26176, integrated in IPR059009 and IPR059095
("C2H2-domain containing protein, first / second zinc finger domain"), two entries directly below IPR013087 in InterPro's hierarchy; it has no
signature of IPR013087 itself. Until T816 the list did not find it (the kept report: `unknown_conserved`, no class); it is now a `tf` call of
the family IPR013087, and a whole run gives it the role `regulation` and the name the C2H2 template gives. The tests also use its match as a
template (InterProScan's own JSON shape, the accessions replaced) for the subfamilies the list leaves out, the fungal bHLH subfamilies and the TBP fold.

## The CDD and PANTHER signatures (T779)

`signatures/interproscan.json` is real InterProScan 6.0.3.0 output (InterPro 110.0) for eight proteins of curated Starships, taken from
the kept InterProScan runs of the 368-Starship batch (`results/<sample>/d_step2_bgc_annotate/interproscan/interproscan.json`, read only),
trimmed by `python tests/fixtures/annotation/transcription_factors/trim_tf_signatures.py <results folder> tests/fixtures/annotation/transcription_factors/signatures/interproscan.json`
(the funsuite package importable, not isolated mode; the same input gives the same bytes). Of each result only the matches the annotator reads are
kept, plus the F-box match; the GO and pathway cross-references are dropped. `tests/test_annotation_tf.py` reads it with `tf.read_run` and runs it
through BGC Annotate (a stand-in InterProScan serving it, one BGC per protein). The proteins (`xref` ids, sample and MD5 in `KEEP`):

| protein | what it shows |
| --- | --- |
| `SSB000034.1_g00060` | CDD cd14688 alone (the YAP bZIP): a `tf` call, `dbd` basis |
| `SSB000568.1_g00040` | CDD cd14686 alone (a bZIP): a `tf` call, `dbd` basis |
| `SSB000369.1_g00210` | cd14686 beside IPR004827 / PF00170 / SMART / PROSITE: two families, `dbd` basis |
| `SSB000322.1_g00320` | CDD cd12148 alone (the middle homology region): `tf_specific_non_dbd` basis, the review flag |
| `SSB000145.1_g00660` | PANTHER PTHR47785 alone, the model being the family itself (`model-ac` `PTHR47785`): the same |
| `SSB000318.1_g00120` | cd12148 and PTHR47785 with the model `PTHR47785:SF4` (a subfamily): the family accession matches |
| `SSB000331.1_g00070` | Zn(2)Cys(6) (IPR001138, PF00172, CDD cd00067) and cd12148: `dbd` basis, no review flag |
| `SSB0005206.1_g00870` | the F-box signature (CDD cd09917) alone: no match of the list, no TF call |

## The mined families and superfamilies (T779, third part)

`signatures/interproscan.groups.json` is real InterProScan 6.0.3.0 output (InterPro 110.0) for eight more proteins of curated Starships, taken
from the kept runs of the 368-Starship batch and trimmed by `trim_tf_signatures.py ... --groups` (as for the first file, but keeping the
matches of the whole list: the 208 rows of `tf_domains.tsv`; the first file keeps the matches of its first 193 rows so it does not change when the
list grows, and the script reproduces it byte for byte). `tests/test_annotation_tf.py` reads both:

| protein | what it shows |
| --- | --- |
| `SSB002298.1_g00550` | group A: PTHR10071 (model `PTHR10071:SF281`) with the InterPro entry IPR039355, the GATA transcription factor family, alone: a `tf` call, basis `tf_specific_non_dbd`, the review flag |
| `SSB000034.1_g00030` | the Zn(2)Cys(6) domain (IPR001138, PF00172, CDD, PROSITE, SMART) beside the superfamily IPR036864 (SSF57701, G3DSA:4.10.240.10): two DNA-binding families, still a Zn(2)Cys(6)-only call; no middle homology region (a neighbour that makes an MHR-only gene a `possible_split_tf`) |
| `SSB000621.1_g00310` | group B: the Zn(2)-C6 superfamily IPR036864 alone: a `tf` call, basis `homologous_superfamily`, no subtype row |
| `SSB000508.1_g00050` | group B: the bZIP superfamily IPR046347 alone: the same, not a Zn(2)Cys(6) call |
| `SSB000251.1_g00430` | a rejected candidate: the BTB domain (CDD cd18186) alone is no TF call (the protein's one list entry is the conditional BTB/POZ domain) |

Three more proteins (the fourth part, the AflR region and the family label):

| protein | what it shows |
| --- | --- |
| `SSB0005258.1_g00750` | the AflR region (Pfam PF08493, InterPro entry IPR013700) alone: a `tf` call, basis `tf_specific_non_dbd`, the review flag |
| `SSB0005216.1_g01630` | the Zn(2)Cys(6) domain, its superfamily IPR036864 and the AflR region: three families, the subtype still `no_fungal_specific_domain` (the AflR region is not read as a fungal-specific domain) |
| `SSB000142.1_g00190` | cd14688 (the bZIP domain) beside the bZIP superfamily IPR046347: the family label is `cd14688`, not the longer superfamily id |

The cd12148 subtype case uses `SSB000331.1_g00070` and `SSB000322.1_g00320` of the first file.

## The candidate mining (T779)

`mining/` is what `src/funsuite_bgc_np/resources/tf/mine_tf_candidates.py` reads, cut down from the real files by
`python tests/fixtures/annotation/transcription_factors/trim_tf_mining.py <InterProScan install> <GO asset root> <results folder of the
Starbase batch> tests/fixtures/annotation/transcription_factors/mining` (the same input gives the same bytes): `entries.json` and
`goterms.ipr.json`, verbatim records of InterPro 110.0 for eight entries (a listed one, IPR001138; unlisted tier 1 and 2 ones; a GntR
regulator; a homologous superfamily; a protein kinase; the CenpB-type HTH domain that InterPro2GO does not map), their member signatures
(PANTHER subfamilies left out), every accession six batch genes match and the three member signatures that the decisions of
group D accept through their entries (G3DSA:3.90.430.10, SSF57879, PR00043); `go-basic.obo`, the header and the stanzas of the GO terms
they name with their ancestors; and `batch/<sample>/d_step2_bgc_annotate/{interproscan/interproscan.json,bgc_annotate.json}` for six
genes of the batch (their InterProScan result as the kept run holds it, GO and pathway cross-references dropped; of `bgc_annotate.json`
only each gene's `locus_tag` and `role`, the two keys the script reads): `SSB000034.1_g00030` (IPR001138, `regulation`),
`SSB000145.1_g00830` (IPR051059 beside the list's C2H2 and PF04082, `regulation`), `SSB002298.1_g00550` (GATA, IPR039355,
`unknown_conserved`), `SSB000115.1_g01090` and `SSB000142.1_g00190` (the bZIP superfamily and cd14688, which the list holds since T779),
`SSB000251.1_g00430` (a BTB domain, `unknown_conserved`). 84 KB in all.

## Licences

Small analysis results of InterProScan (Apache-2.0) on the free members of its default set, and of DIAMOND (GPL-3.0)
against UniProtKB entries (CC BY 4.0: the accessions and coordinates of the hits, no sequence of theirs). No member
database, no model and no prediction of a licensed tool.
