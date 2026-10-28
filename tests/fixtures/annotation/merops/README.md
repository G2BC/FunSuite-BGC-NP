# Real MEROPS data and a real DIAMOND search for the MEROPS annotator (T273)

Genuine data, trimmed, not a hand-written approximation. It exists so that `merops`
(`src/funsuite_bgc_np/bgc_annotate/merops.py`) and the setup tool `merops` (`src/funsuite_bgc_np/merops_db.py`, spec
`docs/bgc_annotate.md` §20) are tested against the pinned MEROPS files' own lines and against what DIAMOND answers for real
proteins with the database `funsuite setup --tools merops` builds.

## Provenance

| item | value |
| --- | --- |
| MEROPS | Release 12.5 (the release the MEROPS site names), `https://ftp.ebi.ac.uk/pub/databases/merops/current_release/`: `meropsscan.lib` (2023-01-19, 1,996,257 bytes, sha256 `300ef75b...`) and `database_files/family.sql` (2022-01-12, 108,782 bytes, sha256 `5283ba2a...`), the two pins of `merops_db.py`, downloaded on 2026-10-21 |
| tool | DIAMOND 2.2.8 (`funsuite-mibig-blast`), `diamond blastp --sensitive --evalue 1e-5 --max-target-seqs 5 --max-hsps 1` against the database built from the two pinned files |
| runs | `funsuite bgc-annotate --annotators merops --cpus 10` on the 177 BGC proteins of `NC_007199.1` (*A. fumigatus* Af293 chromosome 6, RefSeq `GCF_000002655.1`; T272's results tree), proteins named by sequence key; since T477 also the whole-genome run on the 1,065 BGC proteins of `GCF_000002655.1` (its three chunks of `bgc_annotate/raw/merops/`, 2026-10-23: the three non-peptidase homologues below); and `funsuite merops --fasta` on the 9,823 proteins of the Af293 genome (`GCF_000002655.1.gbff`), named by locus tag |
| trimmed by | `python tests/fixtures/annotation/merops/trim_merops_fixture.py <results>/GCF_000002655.1 <proteome.faa> <out>/raw/diamond_merops.tsv meropsscan.lib family.sql tests/fixtures/annotation/merops` (with the funsuite package importable; the same input gives the same bytes). `bgcs.json` keeps the BGC names of T272's chromosome-6 tree for its seven proteins (the whole-genome tree numbers them BGC_038, BGC_043 and BGC_044) and adds the three of T477 under the whole-genome tree's own |

## What was kept

- `proteins.fasta`: twelve proteins, by locus tag, as the BGC Mining GenBank (and, for the two outside any BGC, the
  genome's GenBank) gives them; `bgcs.json`: the consolidated BGCs of the ten BGC proteins:
  - `AFUA_6G09650` (the gliotoxin cluster's dipeptidase GliJ, BGC_007): M19, clan MJ, at 97.4 % identity to MEROPS's own
    GliJ (`M19.013`), the whole unit; second best `M19.001`, the human membrane dipeptidase;
  - `AFUA_6G00310` (BGC_001): S10, carboxypeptidase O of *A. saitoi* at 79.6 %;
  - `AFUA_6G08640` (BGC_006): M03, the mitochondrial intermediate peptidase of *S. cerevisiae* at 39.1 %;
  - `AFUA_6G09600` (BGC_007): M20 at 36.0 %;
  - `AFUA_6G09520` (BGC_007): an alpha/beta-hydrolase whose best hit, S09 at E 3.39e-8, covers 7.3 % of it and 22.9 % of the
    unit (a weak partial match, kept with its coverages);
  - `AFUA_6G09630` (GliZ) and `AFUA_6G09800` (an ankyrin-repeat protein with a weak Pfam PF01828 "Peptidase A4 family"
    match): no hit ("searched, no row");
  - `AFUA_4G12970` (outside any BGC: the kexin, S08.070 at 56.6 %, the KEX2-type peptidase) and `AFUA_3G14940` (the
    *Aspergillus* elastase inhibitor, an inhibitor unit of family I78, at 100 %), put in a test BGC of their own;
  - three BGC proteins of the other chromosomes (T477), each with a **non-peptidase homologue** as its best hit (a MEROPS
    identifier with a nine as the first digit after the dot): `AFUA_4G03270` (S33.971, epoxide hydrolase, 33.3 % identity
    over 29.5 % of the unit), `AFUA_5G02720` (C56.972, phosphoribosylformylglycinamidine synthase, 53.1 % over 97 %) and
    `AFUA_7G01180` (S09.979, acetylcholinesterase, 31.0 % over 94.6 %; second best S09.980, cholinesterase, also a homologue).
    The library holds nine such units (the three, S09.945 among the others).
- `diamond_merops.tsv`: DIAMOND's own rows for those proteins (37), unchanged but for the query of the two genome proteins,
  which is renamed from its locus tag to its sequence key, as the annotator names every query, and in the order of
  `KEEP_BGC` (T477 re-ran the trimming on the whole-genome tree: the 30 earlier rows are all present).
- `meropsscan.sample.lib`: the 37 library records those rows name and seven records kept for their header's shape (an empty
  organism, a unit of two ranges, MEROPS's own `690--727`, an inhibitor unit whose name holds parentheses, brackets inside a
  name, an unsequenced peptidase's code `S9G`, and the Windows-1252 en dash of `34–247`), byte for byte in the library's
  order but for the line ends: MEROPS writes CRLF, the fixture LF (a checkout's `core.autocrlf` would rewrite them; a test
  feeds the parser the CRLF form).
- `family.sample.sql`: 15 statements of `family.sql`, likewise: those of the 13 families of those records (`S9G`, an
  unsequenced peptidase's code, has none) and the table's two `DEL` statements.
- `COPYING.LIB`: the text of the GNU Library General Public License, version 2 (https://www.gnu.org/licenses/old-licenses/lgpl-2.0.txt),
  the licence MEROPS names (see below), conveyed with the two sample files.

## Licences

MEROPS: "The MEROPS database is is [sic] provided under the terms of the GNU Library General Public License and the complete
content of the database is referred to as the 'Library'" (the MEROPS site's *Availability* page, read 2026-10-21; no version
is stated: "GNU Library General Public License" is the title of version 2 of 1991, and the page links
https://www.gnu.org/copyleft/lgpl.html, which serves the GNU Lesser General Public License v3.0 today). The two sample
files are part of that Library and are conveyed under the same licence, unchanged but for their line ends, with its text
(`COPYING.LIB`, version 2); EMBL-EBI's terms of use add no restriction. Cite
Rawlings et al. 2018, *Nucleic Acids Res.* 46:D624-D632, doi:10.1093/nar/gkx1134. The proteins are RefSeq's (NCBI, no
restriction). Recorded in `NOTICE` and `docs/third_party_licenses.md` §3.1, flagged for decision 13's review.
