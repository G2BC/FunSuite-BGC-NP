# Real antiSMASH 8.0.4 13-toggle output for the antiSMASH harvest (T267)

Genuine antiSMASH output, trimmed, not a hand-written approximation. It exists so that `antismash_harvest`
(`src/funsuite_bgc_np/bgc_annotate/antismash_harvest.py`, spec `docs/bgc_annotate.md` §11) is tested against what antiSMASH
8.0.4 writes with all 13 analysis toggles (decision 35) on a fungal genome: every module key of the run, every CDS
qualifier and feature type, the genome-wide `--fullhmmer` hits on genes outside the consolidated BGCs, and the
region-level results the consolidated report links to its BGCs.

## Provenance

| item | value |
| --- | --- |
| tool | antiSMASH 8.0.4 of the named env `funsuite-antismash`, the user's database tree (`third_party/antismash/databases`: Pfam 35.0, KnownClusterBlast / ClusterCompare MIBiG 4.0, MITE 1.3), MEME Suite 4.11.2 (a scratch build of `workflow/envs/meme.yaml`, osx-64 under Rosetta 2) |
| input | `data/genomes/GCF_000002655.1/GCF_000002655.1.gbff`, record `NC_007199.1` (*Aspergillus fumigatus* Af293 chromosome 6), as a single-record GenBank |
| command | `funsuite antismash <dir> --output-dir <out> --cpus 4` with the default profile `full` (T258): `antismash NC_007199.1.gbk --taxon fungi ... --cb-general --cb-subclusters --cb-knownclusters --cc-mibig --asf --clusterhmmer --fullhmmer --tigrfam --pfam2go --rre --smcog-trees --tfbs --cassis --hmmdetection-strictness relaxed --executable-paths meme=...,fimo=...` |
| run date | 2026-10-20 (card T258's run; the same run as `tests/fixtures/antismash_cassis/`) |
| trimmed by | `python -I trim_antismash_json.py <antiSMASH output>/NC_007199.1.json NC_007199.1.json` (this directory; the same input gives the same bytes) |

## What was kept and what was dropped

Every value kept is the one antiSMASH wrote. The JSON went from 14.6 MB to 183 KB.

- Top level: `version`, `schema`, `taxon`, `input_file` (dropped: `timings`).
- The one record: `id`, `name`, `description`, `gc_content`, all six `areas` verbatim (dropped: `seq`, `annotations`,
  `dbxrefs`, `letter_annotations`).
- Features: the CDS of ten genes (`KEEP` in the script: one or more per module that emits anything here) and of two
  genes no test BGC holds (`AFUA_6G00100`, `AFUA_6G00110`, whose `--fullhmmer` hits must be counted and not ingested);
  the `aSDomain`, `PFAM_domain`, `CDS_motif` and `aSModule` features of the ten genes, without the domain features'
  `translation`; the `protocluster` and `proto_core` features of protoclusters 1, 4, 5, 7 and 8; every `region` and
  `cand_cluster`; the `source`; the `gene`, `mRNA` and `promoter` (sequence cut to 60 bases) of `AFUA_6G00460`; the CASSIS
  `subregion`s of the kept anchors.
- Modules: all 22 the run wrote, each cut to the kept genes, domains and protoclusters (`hmm_detection`,
  `nrps_pks_domains`, `nrps_pks` domain predictions, `genefunctions` tools, `smcog_trees`, the three hmmer modules without
  hit translations, `pfam2go` to the kept accessions, `active_site_finder`, `terpene`); `nrps_pks` region predictions,
  `tfbs_finder` (three hits each: read and counted, not ingested since T370), `clusterblast` (two ranked references per search, protein lists emptied) and
  `cluster_compare` (two references per mode) cut to regions 1, 4 and 6; `cassis` cut to the kept anchors, its
  `promoters` to `AFUA_6G00460`'s (60 bases); the RiPP modules' CompaRiPPson database descriptions cut to name and
  version. `rrefinder`, `t2pks` and `tta` are as written: they emit nothing for this genome (TTA codons are looked for
  only above a GC content of 0.65; Af293 chromosome 6 is 0.49).

The test tree places the ten kept genes' translations in a synthetic consolidated report and GenBank (four BGCs, three of
them linked to antiSMASH regions 1, 4 and 6), so the coordinates of the consolidated genes are not antiSMASH's: the
harvest ties a gene by locus tag and sequence key, never by position.
