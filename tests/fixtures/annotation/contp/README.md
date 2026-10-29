# Six Aspergillus fumigatus Af293 BGC proteins for the ConTP integration test (T540)

Six real proteins of the BGC proteins of *A. fumigatus* Af293 (RefSeq GCF_000002655.1; their locus tags are the FASTA headers). They exist so that the
integration test of the `contp` annotator (`tests/test_contp.py`, `TestTheRealModel`; spec `docs/bgc_annotate.md` §30) runs the real ConTP 1.0.0
checkpoints and ESM-2 650M on proteins whose answer is known: five of the eight genes that T522 withheld the role `transport` from (four MFS proteins and
the cation diffusion facilitator, whose nearest TC prototypes are the right families) and an unrelated protein.

- `af293_six.fasta`: the six sequences.
- `af293_six.tsv`: the nearest TC prototype, its distance (the Euclidean distance between L2-normalised vectors, 4 decimals) and whether it is within 0.55,
  as `funsuite contp` wrote them on 2026-10-29 with `--device mps` (the Apple GPU); the test allows 0.005 (the CPU and the GPU agree to 1e-5 on the
  embeddings and the vote was the same on the 38 proteins compared, card T540).

The `.fasta` and `.tsv` files are added with `git add -f` (the repository ignores both suffixes).
