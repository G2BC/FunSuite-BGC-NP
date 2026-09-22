# Real antiSMASH 8.0.4 fixtures

These are genuine antiSMASH outputs, not hand-written approximations. They exist so the
parser in `src/funsuite_bgc_np/consolidation/parsers/antismash.py` is tested against the
schema antiSMASH actually emits.

## Provenance

| item | value |
| --- | --- |
| tool | antiSMASH 8.0.4 (conda env `funsuite-bgc-np`) |
| input | `data/genomes/GCF_000002655.1/GCF_000002655.1.gbff`, record `NC_007199.1` (*Aspergillus fumigatus* Af293 chromosome 6), 0-based slice `[2300000:2420000]` — the gliotoxin locus |
| command | `antismash --taxon fungi --genefinding-tool none --minimal --cb-known --cpus 4 <slice>.gbk` |
| run date | 2026-09-22 |

`--minimal --cb-known` runs region detection plus KnownClusterBlast only, which is what the
parser reads; the remaining analysis modules would only add weight.

## Files

- `NC_007199.1.region001.gbk` — the per-region GenBank file, **verbatim** as antiSMASH wrote it.
  Its `##antiSMASH-Data##` structured comment records `Orig. start :: 9537` and
  `Orig. end :: 110042`.
- `NC_007199.1_gliotoxin_slice.json` — the run's JSON report, **trimmed**. Everything kept is
  byte-identical to the antiSMASH output; the following were dropped because they are large
  and the parser never reads them:
  - `records[0].seq`, `.features`, `.annotations`, `.letter_annotations`, `.dbxrefs`
  - `timings`
  - the `antismash.detection.hmm_detection` and `antismash.detection.nrps_pks_domains` modules
  - `knowncluster.proteins` and `knowncluster.mibig_entries`
  - each region's `ranking` truncated to its top 3 hits (`total_hits` still reports all 10)
  - `input_file` rewritten to a bare filename (the original held an absolute scratch path)

## Coordinates

antiSMASH uses Biopython conventions throughout: `areas[].start` and `Orig. start` are
0-based inclusive, `areas[].end` and `Orig. end` are exclusive. Verified here by slicing:
`region.seq == slice.seq[9537:110042]`. FunSuite stores 1-based inclusive coordinates, so the
region is `9538..110042` (100 505 bp, which matches `len(region.seq)`).
