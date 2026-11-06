# EffectorP 3.0 recorded output (T682)

`effectors_table.tsv` is the table (`-o`) that the real `python EffectorP.py -i Effectors.fasta` wrote on 2026-11-05 for the nine proteins of `Effectors.fasta`, the self-test
input shipped in the upstream repository (JanaSperschneider/EffectorP-3.0, commit `157a99d54c9ee02101c6b7a4ed5fb55d69193f18`; GPL-3.0 with CSIRO's clause-7 terms), with WEKA 3.8.4 and
OpenJDK 17.0.18 on osx-arm64. It is unedited. The labels equal the output in the upstream README; one probability differs in the third decimal (`Pit2 Ustilago maydis`
0.78 here, 0.779 in the README, which was written with an earlier version of the code).

It is the oracle of `tests/test_annotation_effector_predict.py`'s parser tests (the header, the five columns, the label, and which probabilities a label prints). Nothing else of
EffectorP is in the repository: the program, its models and WEKA are downloaded by `funsuite setup --tools effectorp`.

`*.tsv` is git-ignored: the file is tracked with `git add -f`.
