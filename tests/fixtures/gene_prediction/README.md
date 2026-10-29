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
