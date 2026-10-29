# Real characterized references and DIAMOND hits for the reference-homology annotator (T270)

Genuine data, trimmed, not a hand-written approximation. It exists so that `reference_homology`
(`src/funsuite_bgc_np/bgc_annotate/refhits.py`) and the setup tool `refhits` (`src/funsuite_bgc_np/refhits_db.py`, spec
`docs/bgc_annotate.md` §17) are tested against the four pinned sources in their own layouts and against what DIAMOND
2.2.8 answers for real BGC proteins against the databases `funsuite setup --tools refhits` builds.

## Provenance

| item | value |
| --- | --- |
| sources | MIBiG 4.0 (Zenodo record 14835872, version 4.0.1: `mibig_json_4.0.tar.gz`, `mibig_gbk_4.0.tar.gz`, `mibig_prot_seqs_4.0.fasta`), MITE 1.32 (Zenodo record 23469341: `mite_data-1.32.zip`), UniProtKB/Swiss-Prot release 2026_03's fungal division (`uniprot_sprot_fungi.dat.gz`), FunBGCs (`funbgcex/data/proteins.csv` and `LICENSE` of `ydmatsd/funbgcex` at commit `654b43f`), each checked against the pins of `refhits_db.py` |
| databases | built by `funsuite setup --tools refhits` (`refhits_db.bootstrap_refhits`, builder version 1) into a scratch asset root on 2026-10-20 with DIAMOND 2.2.8 (`funsuite-mibig-blast`) |
| proteins | nine BGC proteins of `NC_007199.1` (*A. fumigatus* Af293 chromosome 6, RefSeq `GCF_000002655.1`), as the BGC Mining GenBank of T277's results tree gives them |
| DIAMOND | 2.2.8, `blastp --ultra-sensitive --evalue 1e-5 --max-target-seqs 25 --max-hsps 1 --query-cover 50 --subject-cover 50`, run by `funsuite bgc-annotate` (the `reference_homology` annotator, 10 CPUs) on the 177 BGC proteins of that tree, queries named by sequence key |
| trimmed by | `python tests/fixtures/annotation/reference_homology/trim_refhits_fixture.py <results>/NC_007199.1 <refhits asset root> <downloads dir> tests/fixtures/annotation/reference_homology` (with the funsuite package importable; the same input gives the same bytes) |

## What was kept

- `proteins.fasta`: the nine proteins, by locus tag:
  - `AFUA_6G09630`, GliZ of the gliotoxin cluster: itself in Swiss-Prot (Q4WMK0, identity 1.0, FUNCTION with
    `ECO:0000269`): what the experiments show is a regulator's knockout phenotype, so T445 made the hit E3 (`e1_withheld`) and
    T468 (decision 61) made it an E1 candidate again with `function_withheld` ("not of an activity"): the level is any
    experimental evidence, the function (a reaction class, an EC, a name) transfers only from a shown activity;
  - `AFUA_6G12080`, the fumiquinazoline NRPS FmqA: itself in MIBiG BGC0000355 (`Scaffold biosynthesis`, with evidence),
    an E1 candidate;
  - `AFUA_6G13950`, the pyripyropene terpene cyclase Pyr4: itself in Swiss-Prot (Q4WLD2) as an E1 candidate through an
    experimentally evidenced activity sentence, and MITE hits (NodB);
  - `AFUA_6G14030`: its MITE hit is PaAT-1 (MITE0000511), whose only evidence is inference, so no E1;
  - `AFUA_6G09760`: a hit to a MITE entry whose organism MITE could not resolve (`taxon_is_fungal` unknown) and the
    *A. fischeri* sesterfisheric acid synthase (Swiss-Prot);
  - `AFUA_6G08560`: its best hit is a FunBGCs protein (never experimental);
  - `AFUA_6G03520`: fungal MIBiG proteins without a gene function (E3 and E4); until T491 its best MIBiG hit was a bacterial
    protein with a `Tailoring` category, which the fungal MIBiG 5.0rc1 set no longer holds;
  - `AFUA_6G00400`: hits under the E3 identity only (E4);
  - `AFUA_6G00330`: no hit at all ("searched, no row").
- `diamond_<db>.tsv`: DIAMOND's own rows for those queries (`qseqid` the sequence key), unchanged, from the run's
  `bgc_annotate/raw/reference_homology/<chunk>/diamond_<db>.tsv`. **`diamond_mibig.tsv` is T491's** (2026-10-28, DIAMOND 2.2.8,
  the same options, the fungal MIBiG 5.0rc1 database of builder version 4: 120 rows instead of 125, no bacterial reference, GliZ
  `AFUA_6G09630` finding itself in BGC0003307 `AAW03310.1`); the other three tables are what the same search gave against the
  other three databases before and after T491 (byte for byte).
- `refs/<db>.refs.tsv`: the installed metadata (`<ref id>\t<json>`) of every reference those rows name. Since T445 these are
  the lines of the databases of builder version 2 (the Swiss-Prot evidence read per claim, the two new keys
  `experimental_claims` and `activity_claims` for every source), and since T490 of builder version 3 (the three keys
  `ec_evidence`, `ec_experimental` and `kegg_ko`: lists for Swiss-Prot, `null` for the other sources), taken for the same
  reference ids from a rebuild of the four pinned sources on 2026-10-28; DIAMOND's tables are unchanged. Since T491
  `refs/mibig.refs.tsv` holds the lines of the fungal MIBiG 5.0rc1 database (builder version 4: `release` `5.0rc1
  (pre-release)`, `taxon_is_fungal` true for every reference, `source_details.protein_source` and `mibig_status`).
- `sources/`: records of each source in its own layout, unchanged:
  - `mibig_json_4.0.tar.gz` and `mibig_prot_seqs_4.0.fasta` (the loci and the proteins of MIBiG 4.0, which T491's build still
    reads; `mibig_json_5.0rc1.tar.bz2` and the NCBI records are in `tests/fixtures/refhits/`; `mibig_gbk_4.0.tar.gz` is no
    longer read): three entries, BGC0000355 (fumiquinazoline, fungal, functions with evidence), the first
    active entry whose gene function carries an empty evidence list (BGC0000016, bacterial) and the first pending entry
    (BGC0002136, left out by the parser); `mibig_gbk_4.0.tar.gz`: their GenBank records cut after the `ORGANISM` block
    (all the parser reads); `mibig_prot_seqs_4.0.fasta`: their protein records;
  - `mite_data-1.32.zip`: MITE0000001 (AviG2, bacterial, knock-out studies), MITE0000511 (PaAT-1, inference only), the
    first active fungal entry (MITE0000011) and the first retired entry (MITE0000025, no FASTA), with their FASTA files
    and `summary.csv` rows, in the release's directory layout;
  - `uniprot_sprot_fungi.dat.gz`: Q4WMK0 (GliZ), Q4WMK2 (NRPS9, no experimental evidence) and the first entry of the
    division whose only experimental evidence is its EC number or catalytic activity (Q01284, 2-nitropropane dioxygenase of *Neurospora crassa*), each whole;
  - `proteins.csv`: the header and five rows of FunBGCs' table (Pyr1, Pyr2, PtsG, PaAT-2 and KntS, whose sequence holds
    an internal stop), and `LICENSE`, the repository's MIT licence.

The archives are rewritten with fixed member times and owners; the records inside are the sources' bytes.

## Licences

MIBiG 4.0: CC BY 4.0 (Zdouc et al. 2025, Nucleic Acids Res. 53:D678-D690, doi:10.1093/nar/gkae1115; Zenodo
10.5281/zenodo.14835872). MITE 1.32: CC0 1.0 (Zenodo 10.5281/zenodo.23469341). UniProtKB/Swiss-Prot: CC BY 4.0 (The
UniProt Consortium 2025, Nucleic Acids Res. 53:D609-D617, doi:10.1093/nar/gkae1010; each entry carries its own copyright
lines), whose statement is reproduced as its licence asks: "We have chosen to apply the Creative Commons Attribution 4.0
International (CC BY 4.0) License (https://creativecommons.org/licenses/by/4.0/) to all copyrightable parts of our
databases. All databases and documents in the UniProt FTP directory may be copied and redistributed freely, without
advance permission, provided that this copyright statement is reproduced with each copy." FunBGCs: MIT, Copyright (c) 2025 Yudai Matsuda (the
repository's `LICENSE`, kept here as `sources/LICENSE`). The Af293 proteins are RefSeq translations. DIAMOND (GPL-3.0)
output is analysis results. `NOTICE` and `docs/third_party_licenses.md` record all of them.
