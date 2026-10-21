# Real CASSIS (`cassis.pl`) fixture — *A. fumigatus* Af293 chromosome 6, anchor `AFUA_6G09660`

Genuine output of the upstream driver, not a hand-written approximation. It exists so the
parser in `src/funsuite_bgc_np/consolidation/parsers/cassis.py` (T33) is tested against the
files `cassis.pl` actually writes, including the two cases its format makes special: promoters
shared by two divergent genes (`AFUA_6G09640+AFUA_6G09650`) and a cluster whose two borders come
from different motifs (`upstream_border_+4_-0`, `downstream_border_+10_-1`).

## Provenance

| item | value |
| --- | --- |
| tool | `cassis.pl` + `cassis_meme.pl`, clone `aacb854` of https://github.com/lu-p-us/cassis (`third_party/cassis/`), driven by `funsuite_bgc_np.cassis.run_cassis` (T32) |
| perl | 5.32.1 from a conda env built from `workflow/envs/cassis.yaml` + `cassis.post-deploy.sh` (all eleven modules the driver imports load) |
| MEME Suite | 4.12.0: `meme` and `fimo` compiled from the upstream source tarball `meme_4.12.0.tar.gz` (`./configure --enable-build-libxml2 --enable-build-libxslt --enable-serial`, clang, macOS arm64); `meme -version` and `fimo --version` report `4.12.0`. Bioconda's build of that version is linux-64 only, hence the source build. |
| input | `data/genomes/GCF_000002655.1/GCF_000002655.1.gbff`, record `NC_007199.1` (*Aspergillus fumigatus* Af293 chromosome 6, 3,778,736 bp) written as a single-record GenBank file; its 1277 `gene` features became the 1277 rows of `annotation.tsv`; `cassis.pl` extracted 963 promoters and dropped 7 (`faulty_promoters`) |
| anchor | `AFUA_6G09660` (`gliP`, the gliotoxin NRPS; the upstream `README` uses this very gene, spelled `Afu6g09660`, as its example) |
| command (run from `results/NC_007199.1/cassis/`) | `perl third_party/cassis/cassis.pl --annotation annotation.tsv --genome genome.fasta --dir . --anchor AFUA_6G09660 --cluster AFUA_6G09660 --prediction --meme 1.0e+005 --fimo 0.00006 --frequency 14 --gap-length 2 --num-cpus 8 --verbose` (every cut-off at its upstream default) |
| run date / runtime | 2026-09-23; 2 min 55 s with 8 CPUs (250 MEME promoter sets, 220 FIMO searches) |
| MEME Suite 4.11.2 (T257) | since T257 every CASSIS run uses MEME 4.11.2 (`workflow/envs/meme.yaml`, bioconda build 9). The same anchor re-run on 2026-10-20 with it (osx-64 under Rosetta 2, `--cpus 3`, 8 min 48 s) wrote every file of this fixture byte for byte, apart from the log and the manifest (which records the MEME version); the manifest kept here is the 4.12.0 run's, as recorded |

Reproduce with the wrapper on a host where `funsuite setup --check-only` reports `cassis` ready:

```bash
conda activate funsuite-cassis
python -c "from Bio import SeqIO; rec = next(r for r in SeqIO.parse('data/genomes/GCF_000002655.1/GCF_000002655.1.gbff', 'genbank') if r.id == 'NC_007199.1'); import os; os.makedirs('data/genomes/NC_007199.1', exist_ok=True); SeqIO.write(rec, 'data/genomes/NC_007199.1/NC_007199.1.gbk', 'genbank')"
funsuite cassis data/genomes/NC_007199.1 --anchor AFUA_6G09660 --cpus 8 --meme-bin-dir /path/to/funsuite-meme/bin
funsuite consolidate results/NC_007199.1 --assembly data/genomes/NC_007199.1
```

## Files (verbatim as `cassis.pl` and the wrapper wrote them)

| file | what it is |
| --- | --- |
| `annotation.tsv` | the five-column upstream input (`gene, contig, start, stop, strand`; 1-based inclusive) the wrapper wrote from the GenBank `gene` features; the parser's only source of gene coordinates |
| `PROMOTERS/all_promoter_positions.csv` | the genome-wide promoter table (`cassis.pl` lines 623 and 1292): `#, promoter, start, end, length, contig`, 963 rows; promoter numbers are row numbers |
| `faulty_promoters` | the 7 promoters upstream dropped ("strange length"), which is why promoter numbers are not gene indices |
| `NC_007199.1_cassis_runs.json` | the wrapper's run manifest: clone commit (→ `method: upstream:cassis@aacb854`), perl and MEME versions, parameters, the exact command, exit code and paths |
| `AFUA_6G09660/cassis.log` | the driver's verbose stdout/stderr, including the results table of step 8 that the parser must reproduce |
| `AFUA_6G09660/CLUSTER/AFUA_6G09660_all_predictions.csv` | 79 predictions, one per motif that passed the frequency filter (header line 1722, quoted where a field contains a space) |
| `AFUA_6G09660/CLUSTER/AFUA_6G09630_to_AFUA_6G09785/upstream_border_+4_-0/`, `…/downstream_border_+10_-1/` | the result directory of the reported cluster (lines 2094-2130); of each border motif's copy, `bs_per_promoter_fimo.csv` (963 rows, header line 1643) and `binding_sites.fasta` (the MEME sites) are kept |

Omitted because they are large and the parser never reads them: `genome.fasta` (3.7 MB),
`PROMOTERS/all_promoter_sequences.fasta` (644 KB), the `AFUA_6G09660/meme/` (79 MB, 250
promoter sets) and `AFUA_6G09660/fimo/` (68 MB, 220 motifs) trees, and the `meme/`, `fimo/`
and `promoters.fasta` copies inside the two border directories.

## Upstream result (from `AFUA_6G09660/cassis.log`)

```
Out of 79 cluster prediction(s) in total, this is/are the best for the
anchor gene "AFUA_6G09660", promoter #590:

gene names   promoter numbers   length   motif scores*   abundances**
---------------------------------------------------------------------
AFUA_6G09630 - AFUA_6G09785   588 - 599   12   8.5e-002/7.7e-004   30/27 of 79
```

The parser turns this into one `RawBGC`: `NC_007199.1` 2346513–2406212 (start of
`AFUA_6G09630`, end of `AFUA_6G09785`; 59,700 bp), 17 genes from `AFUA_6G09630` to
`AFUA_6G09785` (the 13 annotated gliotoxin genes `AFUA_6G09630`–`AFUA_6G09745` plus the four
genes downstream that CASSIS includes), `core_genes = ["AFUA_6G09660"]`,
`method = "upstream:cassis@aacb854"`, `score = null`, and in `metadata` the border motifs with
their MEME E-values (`+4_-0`: 8.5e-2, `+10_-1`: 7.7e-4), promoter numbers 588–599, the binding
sites per promoter of both border motifs for those promoters, and all 79 prediction rows.
`tests/test_consolidation.py::TestCASSISParser` asserts these values and re-derives the
results table above from the log to compare.
