# Real MIBiG 5.0rc1 entries and NCBI nuccore records for the fungal reference set (T491)

Genuine data, trimmed, not a hand-written approximation. It exists so that `refhits_db.read_mibig` / `build_databases`
(`src/funsuite_bgc_np/refhits_db.py`) and `ncbi_nuccore` (`src/funsuite_bgc_np/ncbi_nuccore.py`) are tested against the
layouts of the pinned MIBiG 5.0rc1 archive and of the records NCBI's E-utilities return, without the network.
Spec `docs/bgc_annotate.md` §17 item 12.

## Provenance

| item | value |
| --- | --- |
| archive | `mibig_json_5.0rc1.tar.bz2` of `https://dl.secondarymetabolites.org/mibig/` (a **pre-release**, 701,537 bytes, md5 `6fac5c0887854baca0f459b3e922a3bf`, sha256 `a8082602...`, Last-Modified 2026-09-21), six members kept byte for byte |
| NCBI records | the E-utilities answer (`efetch.fcgi?db=nuccore&rettype=gbwithparts&retmode=text`, with `seq_start`/`seq_stop` where the entry names coordinates), fetched on 2026-10-28 by `src/funsuite_bgc_np/resources/refhits/build_mibig5_manifest.py`'s client |
| written by | `python tests/fixtures/refhits/make_mibig5_fixture.py <that script's --cache directory> tests/fixtures/refhits` (the archive is rewritten with fixed member times and owners; the records inside are the source's bytes) |

## What was kept

- `mibig_json_5.0rc1.tar.bz2`, six entries (`mibig-5.0rc1-data/<entry>.json`):
  - `BGC0000355`, fumiquinazoline of *A. fumigatus* Af293, active, `CM000174.1:3010494-3035305`: the locus MIBiG 4.0 recorded
    too, so its five proteins come from the 4.0 FASTA (`annotation/reference_homology/sources/`); FmqA has a `Scaffold
    biosynthesis` function with evidence;
  - `BGC0003307`, gliotoxin of Af293, active, `AY838877.1:1-27768`: new in 5.0rc1 (BGC0000361 is retired in 4.0), no gene
    annotation at all, translated from NCBI (`AY838877.1_1_27768.gb`, 12 proteins, `gliZ` ... `gliT`);
  - `BGC0003175`, omphalotin of *Omphalotus olearius*, active, accession `PV026309` **with no version**, `0..0` (the whole
    record, `PV026309_0_0.gb`, `PV026309.1`, 10 proteins): the case where the content manifest pins the version NCBI served;
  - `BGC0000016`, a *Streptomyces nodosus* entry, active: outside Fungi, left out;
  - `BGC0003024` (pending) and `BGC0001613` (retired), both fungal: left out and counted.
- `CM000174.1_3010494_3035305.gb`: the slice of *A. fumigatus* Af293 chromosome 6 that BGC0000355 names. The test that makes the
  4.0 locus of BGC0000355 differ from the 5.0rc1 one translates this record instead of reading the 4.0 FASTA and finds the same
  five proteins with the same ids and locus tags.
- `mibig_5.0rc1_fungi.tsv`: the content manifest of these three selected entries, written by `read_mibig` +
  `content_manifest_text` (the test compares it with what the build gives).

## Licences

MIBiG: CC BY 4.0 for 4.0 (Zdouc et al. 2025, Nucleic Acids Res. 53:D678-D690, doi:10.1093/nar/gkae1115); the 5.0rc1 archive
states none of its own. NCBI records: "NCBI itself places no restrictions on the use or distribution of the data contained
therein" (NCBI Website and Data Usage Policies); the submitters of the original data may claim rights.
