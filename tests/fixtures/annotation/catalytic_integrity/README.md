# Pfam models, reference proteins and a real InterProScan run for the catalytic-integrity annotator (T277, T334, T365, T388, T486)

Genuine data, trimmed, not hand-written approximations. It exists so that `catalytic_integrity`
(`src/funsuite_bgc_np/bgc_annotate/catalytic.py`, spec `docs/bgc_annotate.md` §16) and its rules
(`src/funsuite_bgc_np/resources/catalytic_rules.yaml`) are tested without `funsuite setup`, InterProScan or the network:
every active rule must pass on each of its cited reference proteins and fail on a copy with an essential residue mutated
(the card's "Done when"), and the annotator must label the real domains of nineteen BGC proteins.

## Files

| File | What it is | Written by |
| --- | --- | --- |
| `pfam_rules.hmm.gz` | the 44 Pfam 38.2 models the rules name (five more for the rules of glycoside hydrolase families 18 and 3, the zinc alcohol dehydrogenases and the protein kinases), each the release's own text from its `HMMER3/f` line to its `//` line (gzip, no time stamp); the tests check each against the version, HMMER checksum and sha256 the rules pin | `src/funsuite_bgc_np/resources/build_catalytic_rules.py --fixture tests/fixtures/annotation/catalytic_integrity` (from the InterProScan 6.0.3.0 install's `data/pfam/38.2/pfam_a.hmm`) |
| `references.faa` | the 115 reference proteins of the rules, each the UniProtKB sequence of the entry version the rules pin (UniSave), named by accession; the tests check each against its pinned sequence key | the same build |
| `negative_controls.faa` | eight stretches of reviewed UniProtKB proteins (UniProtKB is CC BY 4.0) and one protein of a Starship, the proteins the rules of glycoside hydrolase families 18 and 3, the zinc alcohol dehydrogenases and the protein kinases must read otherwise than competent: a chitinase-like lectin, a family 3 protein that lacks the stretch with the nucleophile, two zinc-free reductases and a reductase that lost the catalytic zinc's histidine, two pseudokinases, a kinase with its lysine elsewhere and a pseudokinase the rule does not see; each header names the protein and its stretch | `make_negative_controls.py` (the network is needed once) |
| `interproscan/` | T316's InterProScan 6.0.3.0 run of the 177 BGC proteins of `NC_007199.1` (*A. fumigatus* Af293 chromosome 6, RefSeq `GCF_000002655.1`; InterPro 110.0, the free members and SignalP 6 from the user's licensed copy, `--goterms --pathways`), as `interproscan_ingest` assembled it in `bgc_annotate/interproscan/`, trimmed: `interproscan.json`, `interproscan.tsv`, `proteins.fasta` and the record `NC_007199.1_interproscan_run.json` | `python tests/fixtures/annotation/catalytic_integrity/trim_catalytic_run.py <results>/NC_007199.1 tests/fixtures/annotation/catalytic_integrity` (the same input gives the same bytes) |

## What `interproscan/` keeps

Nineteen proteins (`KEEP` in the script; T334 added the three domains of its new rules, T365 the two of its), with what the annotator labels
them on the real run (spec §16.8):

- `AFUA_6G00290` (PF00155, PLP Schiff-base lysine, `competent`; PIRSR's and CDD's sites at the same lysine);
- `AFUA_6G00310` (PF00450, a serine carboxypeptidase, its Ser-Asp-His triad, `competent`; T334; since T388 its
  aspartate is a supporting site, the user's decision 44);
- `AFUA_6G00680` (PF11807 UstYa, the two HxxHC motifs, `competent`);
- `AFUA_6G03375` (PF00144, a 107-residue fragment of a beta-lactamase-fold domain, 23 % of the model's extent,
  `truncated_model`; T334);
- `AFUA_6G03470` (PF00005, two nucleotide-binding domains of one ABC transporter, two `competent` labels; since T365 the
  Walker B aspartate of each, Asp549 and Asp1208, is a site too);
- `AFUA_6G03490` (PF01494, class A FAD monooxygenase, `competent`);
- `AFUA_6G03520` (PF13561, SDR, `competent`);
- `AFUA_6G08560` (PF07993, the thioester reductase (R) domain of an NRPS-like A-T-R protein of BGC_006, its YxxxK
  Tyr840 and Lys844, `competent`; T365, the rule of the user's decision 43);
- `AFUA_6G08610` (PF09445, a Tgs1-family methyltransferase of BGC_006: Asp80, Glu105 on the ribose acid's state, as
  Giardia Tgs2 has, and Trp157 of its SPPW motif, `competent`; T365);
- `AFUA_6G09520` (PF07859, an alpha/beta-hydrolase domain at 41 % of the model, `truncated_model`);
- `AFUA_6G09610` (the NRPS of BGC_007: no domain of a rule; its active sites are antiSMASH `--asf`'s);
- `AFUA_6G09630` (PF00172, GliZ's Zn2Cys6 cluster, `competent`);
- `AFUA_6G09670` (PF00067, a P450, `competent`);
- `AFUA_6G09680` (PF00891, GliM, the gliotoxin O-methyltransferase, its catalytic histidine, `competent`; T334);
- `AFUA_6G09730` (PF00067, a P450 aligned from match state 175, `truncated_model` with its heme cysteine);
- `AFUA_6G09770` (PF19086, a terpene-synthase domain at 42 % of the model in a 787-residue protein, `truncated_model`);
- `AFUA_6G12060` (PF01494, two InterProScan locations of one domain whose GxGxxG lies before the alignment,
  `truncated_model`);
- `AFUA_6G13790` (PF00743 FMO-like, covered over the model's extent, `competent`);
- `AFUA_6G13970` (PF01494, motif `GGSIAG`: the second glycine of GxGxxG is a serine, `degraded`).

Of every kept result, only the matches the annotator reads: a Pfam match of a rule's model, and a PIRSR, CDD or SFLD
match that annotates sites (cross-referenced in the `catalytic_site` rows). The GO and pathway cross-references of a kept
match are dropped; every other value is InterProScan's. The TSV keeps the rows of the same proteins and signatures,
unchanged; the record's `proteome` and `results` are recomputed for the trimmed files with the product's own
`interproscan.tsv_summary`, and its absolute paths become `<path>/<last part>`. The tests serve this run through
`tests/annotation_interproscan_testkit.py`, which stands in for InterProScan's and `smips.pl`'s processes only.

## Licences

Pfam: CC0 1.0. UniProtKB (the 97 reference sequences, Swiss-Prot and TrEMBL entries): CC BY 4.0. UniProt's statement,
reproduced as its licence asks: "We have chosen to apply the Creative Commons Attribution 4.0 International (CC BY 4.0)
License (https://creativecommons.org/licenses/by/4.0/) to all copyrightable parts of our databases. All databases and
documents in the UniProt FTP directory may be copied and redistributed freely, without advance permission, provided that
this copyright statement is reproduced with each copy." The InterProScan run: small analysis results of InterProScan
(Apache-2.0) on the free members of its set (Pfam, PIRSR, CDD, SFLD here); no PROSITE, SMART or licensed member's match.
