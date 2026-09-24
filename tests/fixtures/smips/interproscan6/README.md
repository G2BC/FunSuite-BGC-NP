# Real InterProScan 6 + `smips.pl` fixture — *A. fumigatus* Af293 chromosome 6, 1248 proteins

The first SMIPS run in FunSuite where the InterProScan step was real (T80). The parent directory's
TSV is a hand-assembled table in the InterProScan layout, because InterProScan 5 could not run on
the development host. Here `funsuite smips` ran InterProScan 6.0.2.2 on the whole proteome, and then
the upstream `smips.pl` on its TSV. Every file is what the wrapper, InterProScan and `smips.pl`
wrote, apart from the reduced TSV described under "Files".

## Provenance

| item | value |
| --- | --- |
| command | `funsuite smips data/genomes/NC_007199.1 --output-dir <scratch>/results --cpus 8`, inside an env built from `workflow/envs/smips.yaml` (osx-64 under Rosetta: perl 5.22.0, Nextflow 26.04.3, openjdk 17.0.18) |
| genome | `data/genomes/NC_007199.1/NC_007199.1.gbk` (record `NC_007199.1` of `GCF_000002655.1`); 1248 CDS → 1248 proteins, `annotation.tsv` identical to the parent fixture's |
| InterProScan | 6.0.2.2 (`ebi-pf-team/interproscan6` commit `d431542d`), InterPro data 110.0 (Pfam 38.2, NCBIFAM 20.0, SMART 9.0, SUPERFAMILY 1.75, PROSITE 2026_01), installed by `funsuite setup` (`bootstrap_interproscan`); `-profile docker`, Docker Desktop 29.7.2 on macOS/arm64 running the linux/amd64 member-tool images under emulation; `--applications PROSITE-patterns,SUPERFAMILY,Pfam,SMART,NCBIFAM --formats tsv --interpro 110.0 --skip-interpro-version-check --no-matches-api --max-workers 8`, `NXF_OFFLINE=true`. No `DOWNLOAD` task ran, and there was no network lookup |
| `smips.pl` | clone `cfbd7fc` of https://github.com/lu-p-us/smips (`third_party/smips/`) |
| run date / runtime | 2026-09-24; InterProScan 551 s, `smips.pl` 0.4 s. A first run (623 s for InterProScan) gave byte-identical `smips.pl` tables and the same InterProScan rows |
| result | 4076 InterProScan rows (Pfam 1718, SUPERFAMILY 1185, SMART 661, PROSITE patterns 341, NCBIFAM 171); 10 anchor genes: NRPS 4 (`AFUA_6G09610`, gliP `AFUA_6G09660`, fmqC `AFUA_6G12050`, fmqA `AFUA_6G12080`), NRPS-like* 2 (fsqF `AFUA_6G03480`, `AFUA_6G08560`), DMATS 2 (`AFUA_6G07240`, `AFUA_6G13980` of the pyripyropene cluster), PKS 1 (pyr2 `AFUA_6G13930`, `KS-AT-DH-MT-KR-PP`), trans-AT 1 (`AFUA_6G13820`) |

What the TSV shows about the InterProScan 6 layout, which `smips.pl` accepts unchanged:

- 15 columns and no header.
- Column 10 is the match source, the analysis name; InterProScan 5 wrote `T` there.
- Column 4 uses the InterProScan 6 names: `PROSITE patterns`, `NCBIFAM`.
- Columns 14 and 15 are `-`, because the run used no `--goterms` or `--pathways`.

`smips.pl` reads columns 1, 7, 8, 12 and 13 only.

## Files

| file | what it is |
| --- | --- |
| `proteins.fasta.tsv` | **the InterProScan 6 TSV reduced to the 33 proteins that carry an anchor domain**, with every one of their rows (202 of 4076), in the original order. `smips.pl` treats each protein independently, so on this file it writes byte-identical tables. That was checked with the same perl 5.22, and `test_real_smips_pl_reproduces_the_fixture_tables` checks it again wherever such a perl is on `PATH`. The full TSV (727 KB) is left out |
| `proteins.fasta.tsv.anchor_gene_domains.csv`, `proteins.fasta.tsv.anchor_genes.csv` | the two `smips.pl` tables of the full run |
| `annotation.tsv` | `gene, contig, start, stop, strand` of the 1248 CDS (written by the wrapper) |
| `NC_007199.1_smips_runs.json` | the wrapper's manifest: the exact Nextflow command, the InterProScan release and commit, the InterPro and member-database versions, the engine, Nextflow and perl versions, both exit codes, and the result counts (absolute paths as on the run host) |
| `NC_007199.1_smips_anchors.txt` | the 9 anchors of the types `smips2cassis.pl` forwards to `cassis.pl` (`trans-AT` is not one of them) |
| `smips.log` | stdout/stderr of `smips.pl` |

Left out: `proteins.fasta` (the wrapper rewrites it from the genome), the full TSV, and
`interproscan.log` / `interproscan_nextflow.log` (Nextflow progress and debug output).
