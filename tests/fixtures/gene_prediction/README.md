# Gene prediction fixtures (T546)

Synthetic inputs of Step 0's input guard (`src/funsuite_bgc_np/gene_prediction/input_guard.py`, `docs/gene_prediction.md` §2).
**Nothing here is real data and no tool wrote it** (unlike the other directories of `tests/fixtures/`): the sequences are
random A, C, G, T from a seeded generator, the organism is "synthetic construct" (NCBI taxon 32630), and no file is a
Starship. `make_synthetic_fixtures.py` writes them deterministically; `tests/test_gene_prediction_input_guard.py` checks that
the committed files equal what the script writes, and builds the cases that are too large to commit (an 81,849 bp record
and a 1,192,581 bp record) in a temporary folder.

| File | Content | The guard |
| --- | --- | --- |
| `synthetic_single.gbk` | one GenBank record, 6,000 bp, a `source` feature only (as Starbase exports a Starship) | accepted |
| `synthetic_single.fasta` | the same sequence as FASTA | accepted, same sequence sha256 |
| `synthetic_two_records.fasta` | two records of 2,000 bp | refused: `record_count` |
| `synthetic_annotated.gbk` | one record with a `gene`, an `mRNA` and a `CDS` feature | refused: `existing_gene_models` |
| `synthetic_protein.fasta` | a protein sequence | refused: `alphabet` |
| `synthetic_iupac.fasta` | lowercase bases, N and the ambiguity codes R, Y, S, W, K, M, B, D, H, V | accepted, uppercased |

Rewrite them with `python tests/fixtures/gene_prediction/make_synthetic_fixtures.py`. `.gitignore` ignores `*.fasta`, so a
new file is tracked with `git add -f`.

## `real/` (T549)

Real data and the logs of real runs, unlike the synthetic files above. `tests/test_geneml_runner.py` and
`tests/test_gene_prediction_regression.py` use them; the tests that run a predictor are `integration` and skip without its helper environment.

| File | Content |
| --- | --- |
| `af293_chr1_frag60k.fasta` | 60,000 bp of *Aspergillus fumigatus* Af293 chromosome 1 (RefSeq NC_007194.1, 1-based 200,001-260,000), one record `Af293_chr1_200001_260000`; 11 RefSeq CDS lie wholly inside it (12 overlap it). Made by slicing the RefSeq record; the sequence is public. |
| `geneml_real_60kb_log.txt` | the log geneML 1.3.2 wrote for that fragment (2026-10-29), the format `parse_geneml_log` reads (named `.txt`: `*.log` is git-ignored) |
| `tiberius_real_60kb_log.txt` | the log Tiberius v2.0.9 wrote for that fragment through the runner (2026-10-29; the run's directories replaced by `/run` and `/assets/tiberius`) |
| `vipsania_real_60kb_log.txt` | the log Vipsania 1.1.0 wrote for that fragment through the runner (2026-10-29; the run's directories replaced by `/run`), the format `parse_vipsania_log` reads |
| `vipsania_af293_chr1_frag60k.cds_structures.txt` | the CDS structures of Vipsania's 18 transcripts (18 genes) for that fragment, recorded 2026-10-29 on macOS arm64 with Vipsania 1.1.0, model `fh1kg88z`, `-T 200000 -B 1`: the regression golden (`python tests/test_gene_prediction_regression.py --record vipsania`) |
| `helixer_real_60kb_console.txt` | the configuration block and the success line `Helixer.py` printed for that fragment through the runner (2026-10-30; the run's directories replaced by `/run`; the 500 lines of data-conversion and neural-network log left out), the format `parse_helixer_config` reads |
| `helixer_af293_chr1_frag60k.cds_structures.txt` | the CDS structures of Helixer's 27 transcripts (27 genes) for that fragment, recorded 2026-10-30 on macOS arm64 with Helixer v0.3.7 + HelixerPost v0.3.0, model `fungi_v0.3_a_0100`, species `unknown`: the regression golden (`python tests/test_gene_prediction_regression.py --record helixer`) |
| `annevo_real_60kb_head.txt` | the seven header comment lines of the GFF3 ANNEVO v2.3.2 wrote for that fragment through the runner (2026-10-30), the format `self_reported_version` reads: it says `v2.3.1`, the tag being v2.3.2 |
| `annevo_af293_chr1_frag60k.cds_structures.txt` | the CDS structures of ANNEVO's 16 transcripts (16 genes) for that fragment, recorded 2026-10-30 on macOS arm64 with ANNEVO v2.3.2 (lineage Fungi): the regression golden (`python tests/test_gene_prediction_regression.py --record annevo`); the same bytes came from an osx-64 environment under Rosetta 2 |
| `geneml_af293_chr1_frag60k.cds_structures.txt` | the CDS structures of geneML's 36 transcripts (22 genes) for that fragment, recorded 2026-10-29 on macOS arm64 with geneML 1.3.2: the regression golden. Record it again with `python tests/test_gene_prediction_regression.py --record geneml`. `tiberius_af293_chr1_frag60k.cds_structures.txt` is the same for Tiberius (14 transcripts in 14 genes, T550) |

| `af293_chr6_gliotoxin60k.fasta` | 60,000 bp of *Aspergillus fumigatus* Af293 chromosome 6 (RefSeq NC_007199.1, 1-based 2,330,001-2,390,000), around the gliotoxin cluster (2,346,986-2,373,250); one record `Af293_chr6_2330001_2390000`. Made by slicing the RefSeq record; the sequence is public (T551). |
| `geneml_af293_chr6_gliotoxin60k.cds_structures.txt` | the CDS structures of geneML's 31 transcripts (24 genes) for that slice, recorded 2026-10-29 on macOS arm64 with geneML 1.3.2 through `funsuite gene-prediction --strategy geneml` (T551). `tests/test_gene_prediction_locus_tags_tools.py` (integration tier) turns them into a Step 0 GenBank of a record named `SSB000001.1` and runs antiSMASH, FunBGCeX, CASSIS and BiG-SCAPE on it (the `.`-in-a-locus-tag question of T544 D9), so no predictor runs there |

`.gitignore` ignores `*.fasta`: the fragments are tracked with `git add -f`.

## `real/metaeuk_*` (T563)

Real outputs of MetaEuk 7.bba0d80 (2026-10-29/30) for `tests/test_metaeuk_runner.py`; the stand-in `metaeuk` of `tests/metaeuk_testkit.py` copies them, and the integration tests run the real tool. `.gitignore` ignores `*.tsv`, `*.gff*` and `*.faa`: every file is tracked with `git add -f`.

| Directory | Content |
| --- | --- |
| `metaeuk_af293_frag60k/` | The 60 kb fragment above searched against the light set (Swiss-Prot Fungi 2026_03 and the MIBiG 5.0rc1 Ascomycota proteins): `calls.headersMap.tsv` (16 calls), `groups.tsv`, `predictions.headersMap.tsv` and `.gff` (2 predictions), `predictexons_options_table.txt` (the options table `predictexons` printed), `targetDB.lookup.subset` and `light_set.subset.tsv` (the rows of the database's lookup and of the light-set table for the 16 hit proteins), `targets.faa` (those 16 proteins: the integration tests build a small database from it), and the three files the runner writes from them (`metaeuk_hits.tsv`, `metaeuk_preselection.tsv`, `metaeuk_protein_alignments.gff3`) |
| `metaeuk_af293_frag100k_full_database/` | `predictions.headersMap.tsv` and `predictions.gff` of the 100 kb fragment of Af293 chromosome 1 (NC_007194.1, 1,000,001-1,100,000) against the whole database (T562's measurement): 34 predictions on both strands, with exons that give up codons where they overlap |
| `metaeuk_ssb000004_full_database/` | `funsuite metaeuk` on Starbase Starship SSB000004.1 (*Penicillium roqueforti* CBS 147310, 19,953 bp; the sequence itself is not committed, T554 does that) against the whole database: 974 calls in 10 groups and 9 predictions (one representative suppressed), the lookup rows of the 974 targets (8 from the light set, 966 from OrthoDB), the 23 split lines MetaEuk printed, and the three files the runner wrote |
| `metaeuk_ssb000004_overlap1/` | the same search with `reduceredundancy --overlap 1` (T578, 2026-10-30; 417.6 s at 4 threads): the five files that differ from the directory above, because the calls (`calls.headersMap.tsv`) and the groups (`groups.tsv`) of the two runs are byte-identical: `predictions.headersMap.tsv` and `predictions.gff` (10 predictions, the 6-exon 2,580-bit representative included) and the three files the runner wrote (`metaeuk_hits.tsv`, `metaeuk_preselection.tsv`, `metaeuk_protein_alignments.gff3`) |

Real outputs of miniprot 0.18-r281 (2026-10-30) for `tests/test_miniprot_parse.py`, `tests/test_gene_prediction_lesions.py` and `tests/test_miniprot_runner.py` (`tests/miniprot_testkit.py` replays them):

| Path | What it is |
| --- | --- |
| `miniprot_af293_locus3k/` | six 3 kb windows of *Aspergillus fumigatus* Af293 chromosome 1 and miniprot's GFF3 for each (`miniprot -t1 --gff --outs 0.3 -p 0.3 -N 100 --outn 100 -G 10000` against `metaeuk_af293_frag60k/targets.faa`, 16 proteins of which 11 align). `lesion_intact.fa` is the first 3,000 bp of `af293_chr1_frag60k.fasta` (record `lesion_intact`; a three-exon locus at 213-2379 on the plus strand); `lesion_frameshift.fa` has the base at 1300 deleted (2,999 bp); `lesion_stop.fa` has CAA -> TAA at 1906-1908 (in frame with the gene); the three `_minus` files are the reverse complements (record names `lesion_*_minus`). `miniprot_log.txt` is miniprot's log of the intact window with the command line made neutral. The directory holds the GFF3 of each window beside its FASTA, so the input guard must be given a copy of the FASTA alone (the tests do) |
| `miniprot_ssb000004_excerpt.gff` | five blocks (`##PAF`, `mRNA`, `CDS`, `stop_codon`) of the run on Starship SSB000004.1 (the sequence is not committed): two complete intact alignments on the minus strand, one on the plus strand with six exons, a whole protein with an in-frame stop, and a plus-strand frameshift that ends 204 nt before a stop |
