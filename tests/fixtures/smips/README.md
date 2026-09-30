# Real SMIPS (`smips.pl`) fixture — *A. fumigatus* Af293 chromosome 6, nine proteins

Genuine output of the upstream script, not a hand-written approximation of it. It exists so
the parser in `src/funsuite_bgc_np/consolidation/parsers/smips.py` (T35) is tested against the
two tables `smips.pl` actually writes, including what its format makes special: the quoted
fields, the merged domains that list several InterPro accessions, two neighbouring domains of
the same label that are *not* merged (`PP-PP`), the `:` marker of overlapping domains (`A:PP-TE`)
and the genes that carry anchor domains but reach no anchor type (only in the domains table).

## Provenance

| item | value |
| --- | --- |
| tool | `smips.pl`, clone `cfbd7fc` of https://github.com/lu-p-us/smips (`third_party/smips/`), driven by `funsuite_bgc_np.cassis.run_smips` (T35) with a supplied InterProScan TSV |
| perl | 5.22.2 (conda-forge `perl=5.22`, osx-64 under Rosetta) with `Bio::SeqIO` (bioconda `perl-bioperl` 1.6.924) and `Text::CSV` 2.06, `Sort::Naturally` 1.03, `File::Which` 1.27, `IPC::System::Simple` 1.30, `Text::Autoformat` 1.75 from CPAN. `smips.pl` calls `keys` on hash references, which perl 5.24 removed, so it runs only on perl ≤ 5.22 (`workflow/envs/smips.yaml`) |
| genome | `data/genomes/NC_007199.1/NC_007199.1.gbk`: record `NC_007199.1` of `GCF_000002655.1` (*Aspergillus fumigatus* Af293 chromosome 6), 1248 CDS features → the 1248 rows of `annotation.tsv` and of `proteins.fasta` (not committed) |
| InterProScan | **not run** here (InterProScan 5, then the SMIPS target, is distributed for linux-64 only and this host is macOS/arm64; since T80 SMIPS runs InterProScan 6, and [`interproscan6/`](interproscan6/README.md) holds a real run on the same chromosome; its TSV and tables are not tracked). `NC_007199.1_interproscan.tsv` is a hand-assembled table in the InterProScan TSV layout (13 columns: protein accession, sequence MD5, length, analysis, signature accession, signature description, start, stop, score, status, date, InterPro accession, InterPro description) for nine real chromosome 6 proteins: the accessions, MD5 digests, lengths and coordinates are those of the GenBank CDS features; the InterPro accessions and names are those of the current InterPro release (InterPro API, 2026-09-23); the domain positions are plausible for the annotated enzyme classes but were not computed by InterProScan. `smips.pl` reads columns 1, 7, 8, 12 and 13 only (lines 383-391) |
| command (run by the wrapper) | `funsuite smips data/genomes/NC_007199.1 --output-dir <dir> --interproscan-tsv NC_007199.1_interproscan.tsv`, i.e. `perl third_party/smips/smips.pl proteins.fasta.tsv` from `results/NC_007199.1/smips/` |
| run date / runtime | 2026-09-23; 0.1 s |

The nine proteins and what they were given:

| gene (product in the annotation) | InterPro hits in the table | `smips.pl` result |
| --- | --- | --- |
| `AFUA_6G13930` pyr2, non-reducing polyketide synthase | KS N- and C-terminal Pfam domains + SMART PKS_KS, AT Pfam + SMART + SUPERFAMILY, two ACPs (Pfam) + a ProSite pattern, TE; plus Thiolase-like and ACP-like superfamilies (not in the `smips.pl` table) | `PKS`, `KS-AT-PP-PP-TE`: the three KS hits merge into one `KS` with three accessions, the three AT hits into one `AT`, the first ACP with its pattern, the second ACP stays separate |
| `AFUA_6G09660` gliP, gliotoxin NRPS | two modules of NCBIfam adenylation domain + Pfam AMP-binding + ProSite site + AMP-binding C-terminal, ACP, condensation | `NRPS`, `A-PP-C-A-PP-C`, each `A` merged from four accessions |
| `AFUA_6G12080` fmqA, fumiquinazoline NRPS | three A-PP-C modules | `NRPS`, `A-PP-C-A-PP-C-A-PP-C` |
| `AFUA_6G12050` fmqC, NRPS | A, PP, thioester reductase | `NRPS-like*`, `A-PP-TE` |
| `AFUA_6G03480` fsqF, NRPS-like enzyme | A and PP overlapping, thioester reductase | `NRPS-like*`, `A:PP-TE` (the `:` overlap marker; a `[WARNING] Overlapping domains` line in `smips.log`) |
| `AFUA_6G09610` putative NRPS | C, A (no PP) | `NRPS-like`, `C-A` |
| `AFUA_6G09680` gliM, O-methyltransferase | SAM-dependent methyltransferase superfamily | `MT` in the domains table, **no anchor type** |
| `AFUA_6G09690` gliG, glutathione S-transferase | GST N- and C-terminal | nothing (no anchor domain) |
| `AFUA_6G09650` gliJ, dipeptidase | peptidase M20 | nothing |

## Files (verbatim as `smips.pl` and the wrapper wrote them)

| file | what it is |
| --- | --- |
| `NC_007199.1_interproscan.tsv` | the hand-assembled InterProScan-layout input (45 rows, above) |
| `proteins.fasta.tsv` | the wrapper's copy of that TSV restricted to the genome's CDS IDs (all 45 rows kept); the file `smips.pl` was run on |
| `proteins.fasta.tsv.anchor_gene_domains.csv` | every anchor-domain instance, `"# ID", Domain, Start, Stop, IPR, Type, Annotation` (`smips.pl` 509-532): 40 rows for 7 genes |
| `proteins.fasta.tsv.anchor_genes.csv` | the anchor genes: `#` legend, `## Gene ID ...` head, then 6 ragged rows (`smips.pl` 790-913) |
| `annotation.tsv` | `gene, contig, start, stop, strand` (1-based inclusive) of the 1248 CDS outer spans the wrapper sent to InterProScan; the parser's only source of gene coordinates |
| `NC_007199.1_smips_runs.json` | the wrapper's run manifest: clone commit (→ `method: upstream:smips@cfbd7fc`), perl version, the supplied-TSV step (45 rows, 0 dropped, 9 proteins), the exact `smips.pl` command, exit code, outputs and the result counts (`NRPS 2, NRPS-like 1, NRPS-like* 2, PKS 1`) |
| `NC_007199.1_smips_anchors.txt` | the 6 anchors of the types the upstream `smips2cassis.pl` forwards to `cassis.pl`, one ID per line (`funsuite cassis --anchors-file`) |
| `smips.log` | stdout/stderr of `smips.pl` (its overlap warning, its console summary and perl 5.22's "keys on reference is experimental" warnings) |

Omitted: `proteins.fasta` (658 KB, git-ignored; the wrapper rewrites it from the genome).

## `upstream_types/`: the remaining anchor types

A second `smips.pl` run (same perl, `perl third_party/smips/smips.pl proteins.fasta.tsv`, log in
`smips.log`) on a **synthetic** table of ten proteins `g01`–`g10` built from the same
InterPro accessions, so that every other label of the decision chain (`smips.pl` 544-711) is
covered by real output: `"NRPS-PKS hybrid"` (quoted, it contains a space), `KS-only`, `C-only`,
`trans-AT`, `DMATS`, `PKS-like`, `"NRPS-PKS hybrid-like"`, `"NRPS-PKS hybrid-like*"`,
`PKS-like*`, and `g10` (Prenyltransferase + KR), which upstream lists in the domains table
but gives no type. `annotation.tsv` places them on `ctg1`; there is no run manifest, so the
parser labels them `upstream:smips@unknown`.

## What the parser makes of it

Six single-gene `RawBGC` records for the real run, one per row of `anchor_genes.csv`, each
spanning its CDS from `annotation.tsv` on `NC_007199.1` (e.g. `AFUA_6G09660` 2352620–2359124,
minus strand), `raw_class` the upstream type verbatim, `domains` the merged domains of the row,
`metadata.domain_instances` the rows of the domains table, `metadata.boundary_method`
`not_computed`, `method` `upstream:smips@cfbd7fc`, `score` `null`. `gliM` yields no record.
