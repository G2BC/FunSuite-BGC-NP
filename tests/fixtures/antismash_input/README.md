# Excerpts of two NCBI RefSeq GenBank files that antiSMASH 8.0.4 refuses

Used by `tests/test_derive_antismash_input.py`. Each file is the verbatim text of the RefSeq GenBank file of the assembly (`*_genomic.gbff`, fetched from NCBI's FTP and
checked against the directory's `md5checksums.txt`), cut to the lines that carry the fault, so that the tool is tested on NCBI's own layout (multi-line locations and
qualifiers, `/translation` blocks) and not on a layout of ours. The `LOCUS` length is the length of the cut sequence; the sequence is a few made-up bases and the feature
coordinates are the genome's, so antiSMASH itself would refuse the excerpts for their coordinates: they are read by Biopython and by the tool only.

| file | assembly | record | what it holds | the fault |
| --- | --- | --- | --- | --- |
| `botrytis_cinerea_repeated_location.gbff` | GCF_000143535.2, *Botrytis cinerea* B05.10 | NC_037310.1 | the header, the `source` feature and the genes BCIN_01g00440 and BCIN_01g00450 (lines 1-4, 8-10, 81-89 and 1510-1668 of the file) | BCIN_01g00450 has two CDS features at `join(198918..204108,204159..205270)`, the proteins XP_024545929.1 and XP_024545930.1 of two alternative transcripts, with one locus tag, one product and one translation |
| `penicillium_rubens_long_translation.gbff` | GCF_000226395.1, *Penicillium rubens* Wisconsin 54-1255 | NW_003020110.1 | the header, the `source` feature and the CDS features and genes of Pc21g00370 to Pc21g00400 (lines 1-5, 9-10, 43-49 and 793-864 of the file) | Pc21g00390 has a 333-residue `/translation` (999 bases) for a CDS of 757 bases (`complement(79203..79959)`, the exception "reasons given in citation") |
