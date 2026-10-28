# Five Swiss-Prot fungal enzymes for the HIT-EC integration test (T471)

Genuine UniProtKB/Swiss-Prot entries (CC BY 4.0), as the UniProt REST API served them on 2026-10-28. They exist so that the
integration test of `ec_predictor_hitec` (`tests/test_hitec.py`, `TestTheRealModel`; spec `docs/bgc_annotate.md` §25) runs
the real HIT-EC 2.0.0 checkpoint on proteins whose EC number is experimentally evidenced. HIT-EC was trained on UniProt, so
this is **in-sample**: a smoke test of the whole path (checkpoint, driver, windowing, rows), not a benchmark.

| accession | entry | organism | length | EC (experimental, ECO:0000269) |
| --- | --- | --- | --- | --- |
| P00330 | ADH1_YEAST, alcohol dehydrogenase 1 | *Saccharomyces cerevisiae* S288c | 348 | 1.1.1.1 |
| P00549 | KPYK1_YEAST, pyruvate kinase 1 | *S. cerevisiae* S288c | 500 | 2.7.1.40 |
| P13006 | GOX_ASPNG, glucose oxidase | *Aspergillus niger* | 605 | 1.1.3.4 |
| P07262 | DHE4_YEAST, NADP-specific glutamate dehydrogenase 1 | *S. cerevisiae* S288c | 454 | 1.4.1.4 |
| Q00955 | ACAC_YEAST, acetyl-CoA carboxylase | *S. cerevisiae* S288c | 2233 | 6.4.1.2 |

- `swissprot_fungi_five.fasta`: the five sequences, the header being the accession.
- `swissprot_fungi_five.tsv`: accession, the EC the test expects, entry name, organism, length, every EC of the entry with
  experimental evidence, and the sequence and entry versions read.

`Q00955` is longer than the model's 1,023 residues: it is scored in four windows (starts 0, 512, 1024 and 1210), so the test
exercises the windowing on a real enzyme. What the real checkpoint answered (threshold 0.4, 3 threads, `funsuite hitec --fasta`):
`P00330` 1.1.1.1 (1.000), `P00549` 2.7.1.40 (1.000), `P07262` 1.4.1.4 (1.000), `Q00955` 6.4.1.2 (0.677, 4 windows) and, for the
glucose oxidase `P13006`, only a partial EC `1.1.-.-` (level 2: 0.937; no level-3 class above 0.4), so the test asks for at least
four of the five.

The `.fasta` and `.tsv` files are added with `git add -f` (the repository ignores both suffixes).
