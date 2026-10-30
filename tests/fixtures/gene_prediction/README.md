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

`.gitignore` ignores `*.fasta`: the fragment is tracked with `git add -f`.

