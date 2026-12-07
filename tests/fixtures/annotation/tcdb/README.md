# Real TCDB data and DIAMOND output for the TCDB annotator (T274)

Genuine data, trimmed, not a hand-written approximation. It exists so that `tcdb`
(`src/funsuite_bgc_np/bgc_annotate/tcdb.py`) and the setup tool `tcdb` (`src/funsuite_bgc_np/tcdb_db.py`, spec
`docs/bgc_annotate.md` §21) are tested against what TCDB serves and what DIAMOND answers for real proteins.

## Provenance

| item | value |
| --- | --- |
| TCDB | the four downloads `tcdb_db` pins, as tcdb.org served them on 2026-10-21 (the snapshot date the pins recorded until T428, which renewed the substrate table on 2026-10-22; none of its lines here changed): `/public/tcdb` (every protein, `Last-Modified` 2025-08-04), `/cgi-bin/projectv/public/families.py`, `/cgi-bin/substrates/getSubstrates.py` and `/browse.php` (the TC-System page) (T665, 2026-11-04: `tcdb_db` now pins the files TCDB serves that day; the FASTA is the same bytes, and every line kept here, the 91 FASTA records, the 12 family lines, the 71 substrate lines and the 66 name lines of the page, is also in the 2026-11-04 files, so the fixture needs no new cut) |
| tool | DIAMOND 2.2.8 (`funsuite-mibig-blast`), against the database `funsuite setup --tools tcdb` builds from those downloads (`bootstrap_tcdb` into a scratch `FUNSUITE_TCDB_DIR`), with the options of `TOOL_DEFAULTS["tcdb"]` (`--more-sensitive --evalue 1e-5 --max-target-seqs 10 --max-hsps 1`) |
| runs | `funsuite bgc-annotate --annotators tcdb --cpus 10` on the 177 BGC proteins of `NC_007199.1` (*A. fumigatus* Af293 chromosome 6, RefSeq `GCF_000002655.1`; T273's results tree), one chunk, proteins named by sequence key; and `funsuite tcdb --fasta` on the 9,823 proteins of the Af293 proteome (named by locus tag) |
| trimmed by | `python tests/fixtures/annotation/tcdb/trim_tcdb_fixture.py <results>/NC_007199.1 <af293_proteome.faa> <proteome run>/raw/diamond_tcdb.tsv <tcdb FASTA> <families.tsv> <substrates.tsv> <browse.html> tests/fixtures/annotation/tcdb` (with the funsuite package importable; the same input gives the same bytes) |

## What was kept

- `proteins.fasta`: twelve proteins, by locus tag, as the BGC Mining GenBank (chromosome 6) or the proteome gives them;
  `bgcs.json`: the consolidated BGCs of the chromosome 6 proteins (BGC_007 the gliotoxin cluster):
  - `AFUA_6G09710` (GliA, the gliotoxin efflux pump): MFS `2.A.1` and its subfamily `2.A.1.3` (DHA2) at 47.2 % identity
    (best hit `2.A.1.3.79`, an *Alternaria alternata* MFS);
  - `AFUA_6G03470`: ABC `3.A.1` and `3.A.1.201` (ABC-B, MDR) at 43.9 % to *A. fumigatus* Mdr1 (`3.A.1.201.10`);
  - `AFUA_6G08480`: MIP `1.A.8`, `1.A.8.9` and its system's one substrate, water (`CHEBI:15377`), at 77.5 %: the only
    substrate row of the 177 BGC genes;
  - `AFUA_6G13880`: MFS `2.A.1` at 25.2 % (just above the family's 0.25), no subfamily;
  - `AFUA_6G09760`, a P450 with no transmembrane helix: `2.A.57` (ENT) because its best hit, `2.A.57.3.3|OXN28687`
    (746 residues), carries a P450 region the protein aligns to (query coverage 0.935, target 0.568);
  - `AFUA_6G12170`, an FKBP: `8.A.11` and `8.A.11.1` (an accessory factor), with another family among its targets;
  - `AFUA_6G00440`, a cation-efflux protein: its best hit, `2.A.4.5.1` (CDF) at 38.7 %, covers 55.3 % of it, under the
    family's query coverage of 0.60: no row;
  - `AFUA_6G09630` (GliZ): no hit at all ("searched, no row");
  - four proteome proteins outside any BGC, the subfamilies of the card: `AFUA_3G01400` ABC-G/PDR `3.A.1.205` (AtrB of
    *A. nidulans*, `3.A.1.205.7`, 77.6 %, with its many drug substrates), `AFUA_5G06070` ABC-B `3.A.1.201` (Mdr1 itself,
    99.9 %, cilofungin), `AFUA_4G01140` DHA1 `2.A.1.2` (74.9 %, phenylacetate and phenoxyacetic acid) and `AFUA_5G00340`
    ABC-C `3.A.1.208` (FUM19 of the fumonisin cluster of *Gibberella moniliformis*, `3.A.1.208.40`, 41.1 %: a subfamily
    and no substrate).
- `diamond_tcdb.tsv`: DIAMOND's own rows for those proteins (queries named by sequence key), unchanged.
- `tcdb.sample.fasta`: the 81 records of the TCDB FASTA those rows name and ten records kept for their header alone
  (`1CN3_F`, a PDB chain; `OLS27678` and `OLS27679` of `3.A.1.157.1`, each written twice, under a tab and under a space;
  `P00387 ` and `WP_133465347 `, a space after the accession, the second of family `1.B.162`, which the family table does
  not name; `P22609`, an old Swiss-Prot description "NAME - Organism."; `Q39253`, the TC number of six components
  `1.A.1.9.2.3`; `Q8I5I0` of `2.A.89.1.13`, whose substrate line writes the id with a space after it), byte for byte.
- `families.sample.tsv`, `substrates.sample.tsv`: the lines of the two tables for those records (12 families, 71 systems,
  among them the substrate lines `1.A.165.1..1`, which is no TC number, and `2.A.89.1.13 `), unchanged. The substrate
  script writes its lines in another order at each request; the pin is of the sorted lines.
- `browse.sample.html`: the 64 lines of the TC-System page that name a class or a subclass (`&#945;-Type Channels`
  among them) and two family lines (`1.A.2`, which holds `<sup>` markup, and `2.A.1`), unchanged.

## Licence

TCDB (the Saier Lab, UCSD) states one licence, in the footer of every page of tcdb.org: "The text of this website is
available for modification and reuse under the terms of the Creative Commons Attribution-Sharealike 3.0 Unported License
(https://creativecommons.org/licenses/by-sa/3.0/) and the GNU Free Documentation License". The downloads carry no header
of their own. The TCDB records, family names, substrates and class names kept here are TCDB's, unchanged, reused under
CC BY-SA 3.0 with this attribution: Saier M.H. Jr *et al.* (2021) The Transporter Classification Database (TCDB): 2021
update. *Nucleic Acids Res.* 49:D461-D467, doi:10.1093/nar/gkaa1004; TCDB, https://www.tcdb.org/ (downloaded
2026-10-21). The sequences TCDB holds are UniProtKB's (CC BY 4.0), NCBI's (no restriction) and the PDB's (CC0); the
Af293 proteins are RefSeq's. The DIAMOND table is DIAMOND's output (Buchfink et al. 2021, *Nat. Methods* 18:366,
doi:10.1038/s41592-021-01101-x). Recorded in `NOTICE` and `docs/third_party_licenses.md`; that the footer's licence covers the files is
FunSuite's reading, and no confirmation is requested from TCDB.
