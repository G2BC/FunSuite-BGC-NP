# LOCALIZER fixtures (T831)

`effector_testing_results.txt` is the **unedited `Results.txt`** the real LOCALIZER wrote on 2026-11-27 for the four proteins of
its own `Scripts/Effector_Testing.fasta`, run as `python Scripts/LOCALIZER.py -e -i Effector_Testing.fasta -o <dir>` from the
pinned commit `f9ed4cb6061f148ccd8d1142628cfbad168926a8` in the helper environment's runtime (python 3.12, OpenJDK 17.0.21.1,
perl 5.44.0, EMBOSS 6.6.0.0). The only change is that the absolute path of the input file on the machine that produced it was
replaced by `<upstream>/Scripts/` in the `# Proteins analyzed:` line.

It is the parser's oracle: its `ToxA` line, `Y (0.877 | 62-130)`, is character for character the line upstream's own README
documents, and `CRN15`'s `Y (KRKR)` is the NLS the README shows. Keeping the real bytes is what lets
`tests/test_annotation_host_localization.py` prove that `localizer.parse_table` reads the real format — the identifier column is
padded to the longest identifier and every cell is space-padded to 18 characters, which a hand-written sample would get wrong.

Note the file is the output of `-e` (upstream's own fixed 20-residue cut), not of the `-e -M` the annotator uses: the annotator
cuts at the cleavage site `localization` recorded and passes the mature sequence, so its positions are in the mature sequence and
it maps them back to the full protein. Both give the same probability; see the card for the measurement.
