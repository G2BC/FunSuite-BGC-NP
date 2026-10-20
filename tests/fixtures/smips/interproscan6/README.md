# Real InterProScan 6 + `smips.pl` fixture — *A. fumigatus* Af293 chromosome 6, 1248 proteins

The first SMIPS run in FunSuite where the InterProScan step was real (T80). The parent directory's
TSV is a hand-assembled table in the InterProScan layout, because InterProScan 5 could not run on
the development host. Here `funsuite smips` ran InterProScan 6 on the whole proteome (6.0.2.2 in T80; re-measured on
6.0.3.0 in T255, see "Provenance"), and then
the upstream `smips.pl` on its TSV. Every file is what the wrapper, InterProScan and `smips.pl`
wrote, apart from the reduced TSV described under "Files".

**Five of the eight files are not tracked, on purpose (T121).** Git ignores `*.tsv`, `*.csv` and
`*.log`, and these five were never force-added: `proteins.fasta.tsv`, the two
`proteins.fasta.tsv.anchor_*.csv`, `annotation.tsv` and `smips.log`. They exist only on the host
that ran the command below. The reason is licensing, not an oversight: `proteins.fasta.tsv` holds 25
PROSITE-pattern rows (PROSITE is CC BY-NC-ND 4.0) and 15 SMART rows (SMART is free for academic use
only), and this repository is AGPL-3.0-or-later and may be used commercially, so the match rows must
not enter its history (`docs/third_party_licenses.md`, decision 20 of `docs/remediation/README.md`).
The tracked files are `README.md`, `NC_007199.1_smips_runs.json` and `NC_007199.1_smips_anchors.txt`.

A fresh checkout therefore has no such run. The tests that read it are `integration` tests and skip,
naming the missing files, when it is absent:

- `tests/test_cassis.py::test_interproscan6_anchor_types_match_the_reference_transliteration`
- `tests/test_cassis.py::test_real_interproscan6_output_is_the_layout_smips_pl_reads`
- `tests/test_consolidation.py::TestSMIPSParser::test_reads_the_real_interproscan6_run`
- the `[interproscan6]` case of `tests/test_cassis.py::test_real_smips_pl_reproduces_the_fixture_tables`
  (it also needs a perl < 5.24 with `smips.pl`'s modules, `FUNSUITE_SMIPS_ENV`)

The unit tier keeps `smips.pl`'s tables covered through the tracked parent fixture,
[`../`](../README.md). What CI no longer pins is the InterProScan 6 layout (15 columns, the
`PROSITE patterns` and `NCBIFAM` names) and the parse of this run's anchors.

To get the files back, regenerate the run with the command of the provenance table below, on a host
where `funsuite setup --tools smips` is done (InterProScan 6.0.3.0 through the `interproscan` step, Docker or Apptainer, and the
`funsuite-smips` env), and copy its files here from the repository root. `proteins.fasta.tsv` is the
run's TSV reduced to the rows of the proteins that `anchor_gene_domains.csv` lists, the property
`test_real_interproscan6_output_is_the_layout_smips_pl_reads` checks:

```bash
SCRATCH="$(mktemp -d)"
funsuite smips data/genomes/NC_007199.1 --output-dir "$SCRATCH/results" --cpus 8
RUN="$SCRATCH/results/NC_007199.1/smips"; FIX=tests/fixtures/smips/interproscan6
cp "$RUN"/annotation.tsv "$RUN"/smips.log "$RUN"/proteins.fasta.tsv.anchor_*.csv "$FIX"/
awk -F'\t' 'NR == FNR { if (FNR > 1) keep[$1] = 1; next } $1 in keep' \
  "$RUN/proteins.fasta.tsv.anchor_gene_domains.csv" "$RUN/proteins.fasta.tsv" > "$FIX/proteins.fasta.tsv"
python -m pytest -m integration -q tests/test_cassis.py tests/test_consolidation.py \
  -k "interproscan6 or smips_pl_reproduces"
```

Never `git add -f` these five files. A different run (another InterPro release or image) writes
other rows, so the counts the tests pin (202 rows, 10 anchors) and the manifest's versions would
have to be updated together with the two tracked files.

## Provenance

| item | value |
| --- | --- |
| command | `funsuite smips data/genomes/NC_007199.1 --output-dir <scratch>/results --cpus 8`, from the root env with `FUNSUITE_SMIPS_ENV` naming `funsuite-smips` (osx-64 under Rosetta: perl 5.22.0, Nextflow 26.04.3, openjdk 17); the first run (T80) ran inside that env |
| genome | `data/genomes/NC_007199.1/NC_007199.1.gbk` (record `NC_007199.1` of `GCF_000002655.1`); 1248 CDS → 1248 proteins, `annotation.tsv` identical to the parent fixture's |
| InterProScan | **6.0.3.0** (`ebi-pf-team/interproscan6` commit `f3dd58b0`; T255), InterPro data 110.0 (Pfam 38.2, NCBIFAM 20.0, SMART 9.0, SUPERFAMILY 1.75, PROSITE 2026_01), installed by `funsuite setup --tools interproscan` (`interproscan.bootstrap_interproscan`, every free member installed, SMIPS's five run); the first run (T80) used 6.0.2.2 (`d431542d`) on the same data; `-profile docker`, Docker Desktop 29.7.2 on macOS/arm64 running the linux/amd64 member-tool images under emulation; `--applications PROSITE-patterns,SUPERFAMILY,Pfam,SMART,NCBIFAM --formats tsv --interpro 110.0 --skip-interpro-version-check --no-matches-api --max-workers 8`, `NXF_OFFLINE=true`. No `DOWNLOAD` task ran, and there was no network lookup |
| `smips.pl` | clone `cfbd7fc` of https://github.com/lu-p-us/smips (`third_party/smips/`) |
| run date / runtime | 2026-10-20 on 6.0.3.0: InterProScan 666 s, the whole command 673 s. The tracked manifest is this run's. It gave the same 4076 InterProScan rows as the 6.0.2.2 runs of 2026-09-24 (551 s and 623 s) in the same order, the run date of column 11 aside (the 202 rows of the reduced TSV compared one by one), and byte-identical `smips.pl` tables, `annotation.tsv` and anchors list, so the untracked files of the 6.0.2.2 run still match the manifest |
| result | 4076 InterProScan rows (Pfam 1718, SUPERFAMILY 1185, SMART 661, PROSITE patterns 341, NCBIFAM 171); 10 anchor genes: NRPS 4 (`AFUA_6G09610`, gliP `AFUA_6G09660`, fmqC `AFUA_6G12050`, fmqA `AFUA_6G12080`), NRPS-like* 2 (fsqF `AFUA_6G03480`, `AFUA_6G08560`), DMATS 2 (`AFUA_6G07240`, `AFUA_6G13980` of the pyripyropene cluster), PKS 1 (pyr2 `AFUA_6G13930`, `KS-AT-DH-MT-KR-PP`), trans-AT 1 (`AFUA_6G13820`) |

What the TSV shows about the InterProScan 6 layout, which `smips.pl` accepts unchanged:

- 15 columns and no header.
- Column 10 is the match source, the analysis name; InterProScan 5 wrote `T` there.
- Column 4 uses the InterProScan 6 names: `PROSITE patterns`, `NCBIFAM`.
- Columns 14 and 15 are `-`, because the run used no `--goterms` or `--pathways`.

`smips.pl` reads columns 1, 7, 8, 12 and 13 only.

## Files

| file | tracked | what it is |
| --- | --- | --- |
| `proteins.fasta.tsv` | no | **the InterProScan 6 TSV reduced to the 33 proteins that carry an anchor domain**, with every one of their rows (202 of 4076), in the original order. `smips.pl` treats each protein independently, so on this file it writes byte-identical tables. That was checked with the same perl 5.22, and `test_real_smips_pl_reproduces_the_fixture_tables[interproscan6]` checks it again wherever such a perl is on `PATH` and these files are present. The full TSV (727 KB) is left out |
| `proteins.fasta.tsv.anchor_gene_domains.csv`, `proteins.fasta.tsv.anchor_genes.csv` | no | the two `smips.pl` tables of the full run |
| `annotation.tsv` | no | `gene, contig, start, stop, strand` of the 1248 CDS (written by the wrapper) |
| `NC_007199.1_smips_runs.json` | yes | the wrapper's manifest: the exact Nextflow command, the InterProScan release and commit, the InterPro and member-database versions, the engine, Nextflow and perl versions, both exit codes, and the result counts (absolute paths as on the run host) |
| `NC_007199.1_smips_anchors.txt` | yes | the 9 anchors of the types `smips2cassis.pl` forwards to `cassis.pl` (`trans-AT` is not one of them) |
| `smips.log` | no | stdout/stderr of `smips.pl` (no test reads it) |

Left out: `proteins.fasta` (the wrapper rewrites it from the genome), the full TSV, and
`interproscan.log` / `interproscan_nextflow.log` (Nextflow progress and debug output).
