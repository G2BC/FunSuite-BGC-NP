# Real icsbgc fixture: *A. fumigatus* Af293, chromosomes 5 and 6

The `<sample>_ics_summary.json` and `.tsv` that `funsuite icsbgc` (the `icsbgc_mining` rule of the
Snakemake workflow) wrote, not hand-written approximations. `tests/test_consolidation.py` (T166)
binds the icsbgc consolidation parser to them: both parse with their expected notes (none for the
locus, the "holds no locus" sentence for the empty summary), and the tests that cut them name what
the parser could not read.

## Provenance

| item | value |
| --- | --- |
| tools | the PF05141 anchor scan with `pyhmmer` 0.12.3 (`anchor_method: upstream:pyhmmer-PF05141@0.12.3`) and, where an anchor was found, upstream `cassis.pl` at clone commit `aacb854` (`boundary_method: upstream:cassis@aacb854`) |
| options | `funsuite_icsbgc_run.json` of both runs: `skip_cassis: false`, `evalue_threshold: 0.0001`, `cassis_parameters`: `gap_length` 2, `frequency` 14, `meme_evalue` 100000.0, `fimo_pvalue` 6e-05 |
| run date | 2026-09-30, through the Snakemake workflow (`icsbgc_mining`), `NC_007199.1` as part of the default run (2 s: no anchor, so `cassis.pl` did not run) |

| directory | input | result |
| --- | --- | --- |
| `NC_007198.1/` | *A. fumigatus* Af293 chromosome 5, record `NC_007198.1` | one locus `ics_cluster_01`, anchor `AFUA_5G02660`, delimited by `cassis.pl` (`AFUA_5G02610`-`AFUA_5G02670`, 685654..700845, 8 genes, 83 CASSIS predictions) |
| `NC_007199.1/` | *A. fumigatus* Af293 chromosome 6, record `NC_007199.1` (1248 proteins) | the scan found no PF05141 anchor gene: the JSON is `[]` and the TSV holds its header only |

## Files

Verbatim: `<record>_ics_summary.json` and `<record>_ics_summary.tsv` in each directory, except that the
TSV's line ends are `\n` here: the wrapper writes it with Python's `csv` module (`\r\n`), and git's
end-of-line normalisation stores `\n`. The parser reads both the same.

Left out: `funsuite_icsbgc_run.json`, the locus GenBank/GFF/FASTA files and the `cassis.pl`
`boundaries/` directory of `NC_007198.1` (the parser reads the summary only).
