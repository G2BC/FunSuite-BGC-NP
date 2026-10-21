# Real InterProScan 6.0.3.0 run and SMIPS output for the InterProScan ingest (T268)

Genuine output of the genome-wide InterProScan run of BGC Mining (`funsuite interproscan`, T256) and of SMIPS on it
(`funsuite smips --interproscan-run`), trimmed, not a hand-written approximation. It exists so that `interproscan_ingest`
(`src/funsuite_bgc_np/bgc_annotate/interproscan_ingest.py`, spec `docs/bgc_annotate.md` §12) is tested against what
InterProScan 6.0.3.0 writes with every free member and SignalP 6: discontinuous domains, sites, MobiDB-lite's sub-features,
InterPro entries with GO terms and pathways, the localization members' matches, a protein with no match, and SMIPS's
anchor table.

## Provenance

| item | value |
| --- | --- |
| input | `glio.gbk`: the 37 CDS of *A. fumigatus* Af293 chromosome 6 (`NC_007199.1`, RefSeq `GCF_000002655.1`) around the gliotoxin cluster, card T256's live-check slice |
| InterProScan | 6.0.3.0 (`ebi-pf-team/interproscan6` commit `f3dd58b0`), InterPro 110.0, installed by `funsuite setup --tools interproscan`; Docker Desktop (linux/amd64 images under emulation); the 20 free members of the default set plus SignalP-Euk from the user's licensed copy (`fast`); `--goterms --pathways --formats json,tsv --no-matches-api` |
| command | `funsuite interproscan <dir with glio.gbk> --output-dir <results>` then `funsuite smips <same dir> --output-dir <results> --interproscan-run` (card T256's live check, 2026-10-20; 2,801 s) |
| `smips.pl` | clone `cfbd7fc` of https://github.com/lu-p-us/smips, perl 5.22 (`funsuite-smips`) |
| trimmed by | `python trim_interproscan_run.py <results>/glio tests/fixtures/annotation/interproscan_ingest` (this directory, with the funsuite package importable; the same input gives the same bytes) |

## What was kept and what was dropped

Every value kept is the one InterProScan, SMIPS or the run's record wrote.

- Five proteins (`KEEP` in the script): `AFUA_6G09610` (an NRPS, SMIPS's anchor), `AFUA_6G09540` (a secreted LPMO with
  DeepTMHMM2's and TMbed's signal peptide, CDD sites), `AFUA_6G09600` (Pfam PF01546 in two fragments with PF07687 in its
  gap, PIRSR sites, NCBIfam, PANTHER, MetaCyc and Reactome pathways), `AFUA_6G09770` (COILS, MobiDB-lite consensus regions
  and sub-features of the same span, SFLD) and `AFUA_6G09530` (no match at all: "searched, no hit").
- **Dropped matches, for licensing**: every PROSITE-patterns and PROSITE-profiles match (PROSITE is CC BY-NC-ND 4.0) and
  every SMART match (SMART is free for academic use only), as for `tests/fixtures/smips/interproscan6/` (T121, board
  decision 20: this AGPL repository may be used commercially), and SignalP 6's predictions (the user's licensed copy,
  board decision 40). The GO terms and pathways those matches' InterPro entries carried went with them. The record still
  lists SignalP-Euk among the members that ran: in the fixture it matched nothing.
- `interproscan/interproscan.json`: InterProScan's JSON of the five results (re-serialised with one-space indentation;
  the ingest reads any layout), its top-level release keys unchanged. `interproscan.tsv`: the rows of the same matches,
  unchanged. `proteins.fasta`: the five proteins as the run sent them.
- `interproscan/glio_interproscan_run.json`: the run's record. `proteome` (proteins, residues, sha256) and `results`
  (sha256 and sizes of the files, rows per analysis) are recomputed for the trimmed files with the product's own
  `interproscan.tsv_summary`; `tasks_by_label` is the original run's. Every absolute path (the install, the input, the
  command line) is `<path>/<its last part>`.
- `smips/`: SMIPS's `proteins.fasta.tsv.anchor_genes.csv` with its legend (counts of the 37-protein run) and the rows of the
  kept anchor, the proteome SMIPS read cut to the five proteins, and SMIPS's record, whose `parameters.interproscan.tsv_sha256`
  names the trimmed TSV (SMIPS read this run) and whose `results` count the kept anchor; absolute paths as above.

The test tree places the five proteins' translations in a synthetic consolidated report and GenBank (two BGCs), so the
coordinates of the consolidated genes are not the genome's: the ingest finds a protein by its sequence key, never by
position or identifier.

## How the tests use it since T316

Since decision 41 (T316) BGC Annotate's `interproscan_ingest` runs InterProScan and SMIPS itself, on the proteins of the
consolidated BGCs, and the other annotators read the run it assembles. The fixture is no longer copied into a results tree:
`tests/annotation_interproscan_testkit.py` stands in for Nextflow's and `smips.pl`'s processes only, and answers a chunk with
this run's results (and SMIPS table) for the proteins the chunk sent, so FunSuite's own run, record, SMIPS run, annotator and
assembly code runs as it does for real. The files themselves are unchanged: they are still the genome-wide run described
above.

## Licences

Small analysis results, not the member databases. InterPro, Pfam, PRINTS and SFLD are CC0 1.0; CATH (the CATH-Gene3D and
CATH-FunFam matches) and the Gene Ontology (GO terms) are CC BY 4.0 and attributed in `docs/third_party_licenses.md`
section 4; the other members' terms are those `docs/third_party_licenses.md` section 3.4.1 records. Reactome and MetaCyc
pathway names are InterPro's cross-references.
