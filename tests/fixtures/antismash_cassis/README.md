# Real antiSMASH 8.0.4 `full`-profile output with CASSIS subregions (T259)

Genuine antiSMASH output, trimmed, not a hand-written approximation. It exists so that the CASSIS
part of `src/funsuite_bgc_np/consolidation/parsers/antismash.py` (T259: antiSMASH's own CASSIS
predictions read as `CassisBoundaryEvidence`) is tested against what antiSMASH 8.0.4 writes with
`--cassis`. The older `tests/fixtures/antismash/` (a `--minimal` run on a slice) has no CASSIS.

## Provenance

| item | value |
| --- | --- |
| tool | antiSMASH 8.0.4 of the named env `funsuite-antismash`, the user's database tree (`third_party/antismash/databases`), MEME Suite 4.11.2 (a scratch build of `workflow/envs/meme.yaml`, osx-64 under Rosetta 2) |
| input | `data/genomes/GCF_000002655.1/GCF_000002655.1.gbff`, record `NC_007199.1` (*Aspergillus fumigatus* Af293 chromosome 6, 3,778,736 bp) written as a single-record GenBank file `NC_007199.1/NC_007199.1.gbk` |
| command | `funsuite antismash <dir holding NC_007199.1.gbk> --output-dir <out> --cpus 4` (the default profile `full`, T258), which ran `antismash NC_007199.1.gbk --taxon fungi --output-dir <out>/NC_007199.1/antismash --cpus 4 --databases <third_party>/antismash/databases --cb-general --cb-subclusters --cb-knownclusters --cc-mibig --asf --clusterhmmer --fullhmmer --tigrfam --pfam2go --rre --smcog-trees --tfbs --cassis --hmmdetection-strictness relaxed --executable-paths meme=<meme bin>/meme,fimo=<meme bin>/fimo` |
| run date / runtime | 2026-10-20 (card T258's regression run); 4,365 s, of which CASSIS 3,989 s for 10 anchor genes |

Reproduce on a host where `funsuite setup --check-only --tools antismash` reports antiSMASH ready
(MEME 4.11.2 in `FUNSUITE_MEME_DIR`):

```bash
conda activate funsuite-bgc-np
python -c "from Bio import SeqIO; import os; rec = next(r for r in SeqIO.parse('data/genomes/GCF_000002655.1/GCF_000002655.1.gbff', 'genbank') if r.id == 'NC_007199.1'); os.makedirs('data/genomes/NC_007199.1', exist_ok=True); SeqIO.write(rec, 'data/genomes/NC_007199.1/NC_007199.1.gbk', 'genbank')"
funsuite antismash data/genomes/NC_007199.1 --output-dir results --cpus 4
```

## Files and what was trimmed

Every value kept is the one antiSMASH wrote; the sizes went from 14.6 MB (JSON) and 0.2-0.4 MB per
region GenBank to 174 KB in all.

- `NC_007199.1.json`: the run JSON, re-serialised compactly (as antiSMASH writes it) with only
  `version`, `schema`, `input_file` and, of its one record, `id`, `areas` (all six, verbatim: each
  with its `subregions`, the predictions antiSMASH kept) and two modules:
  `antismash.detection.cassis` verbatim except `promoters`, emptied (955 entries of about 1 kb of
  sequence each; the parser does not read them), and `antismash.modules.clusterblast` cut to
  `knowncluster.data_version` and each region's `ranking` cut to its top hit (`total_hits` kept).
  Dropped: the record's `seq`, `features`, `annotations` and every other module, and `timings`.
- `NC_007199.1.region001.gbk` ... `region006.gbk`: the six region GenBank files, every kept line
  byte-identical. Kept: the header and its `##antiSMASH-Data##` block (`Orig. start :: <2273972`
  for region 4: a region grown over a CASSIS subregion starts at a partial gene feature), the
  `region`, `protocluster`, `proto_core`, `cand_cluster`, `subregion` and `CDS` features, the
  `ORIGIN` line and `//`. Dropped: every other feature (`gene`, `mRNA`, `PFAM_domain`, `aSDomain`,
  `aSModule`, `CDS_motif`, `promoter`, `misc_feature`), the `/translation` of each CDS and the
  sequence lines. The parser reads the same CDS, core genes, domains, subregions and region spans
  from these files as from the originals (checked when the fixture was made).

## What antiSMASH's CASSIS wrote here

`records[0].modules["antismash.detection.cassis"].subregions` holds 11 predictions (locations as
antiSMASH writes them: 0-based start, end exclusive; FunSuite's 1-based inclusive span after the
arrow); the six `areas[].subregions` list 10 of them:

| anchor | location | 1-based | border genes | kept in its region |
| --- | --- | --- | --- | --- |
| `AFUA_6G00460` | `[<75193:>124652](+)` | 75,194-124,652 | `AFUA_6G00250`-`AFUA_6G00500` | region 1 |
| `AFUA_6G03480` | `[748326:753617](+)` | 748,327-753,617 | `AFUA_6G03480`-`AFUA_6G03480` | no: the best prediction, inside the next one |
| `AFUA_6G03480` | `[748326:761190](+)` | 748,327-761,190 | `AFUA_6G03480`-`AFUA_6G03510` | region 2 (alternative prediction 1) |
| `AFUA_6G08560` | `[<1971540:>2026507](+)` | 1,971,541-2,026,507 | `AFUA_6G08420`-`AFUA_6G08560` | region 3 |
| `AFUA_6G09610` | `[<2273972:2361541](+)` | 2,273,973-2,361,541 | `AFUA_6G09420`-`AFUA_6G09670` | region 4 |
| `AFUA_6G09660` | `[<2327494:2367679](+)` | 2,327,495-2,367,679 | `AFUA_6G09560`-`AFUA_6G09710` | region 4 |
| `AFUA_6G09770` | `[<2389600:2406212](+)` | 2,389,601-2,406,212 | `AFUA_6G09760`-`AFUA_6G09785` | region 4 |
| `AFUA_6G12050` | `[3001361:>3056265](+)` | 3,001,362-3,056,265 | `AFUA_6G12000`-`AFUA_6G12150` | region 5 |
| `AFUA_6G12080` | `[3001361:>3056265](+)` | 3,001,362-3,056,265 | `AFUA_6G12000`-`AFUA_6G12150` | region 5 |
| `AFUA_6G13930` | `[3551059:>3566752](+)` | 3,551,060-3,566,752 | `AFUA_6G13930`-`AFUA_6G13970` | region 6 |
| `AFUA_6G13950` | `[<3542109:>3566752](+)` | 3,542,110-3,566,752 | `AFUA_6G13880`-`AFUA_6G13970` | region 6 |

`tests/fixtures/cassis/` is the standalone `cassis.pl` run on the same chromosome for anchor
`AFUA_6G09660`; it delimits `AFUA_6G09630`-`AFUA_6G09785` (2,346,513-2,406,212), where antiSMASH's
CASSIS gives `AFUA_6G09560`-`AFUA_6G09710`: the two implementations do not agree on that anchor.
