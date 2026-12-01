# Gene prediction fixtures (T546, T554)

Synthetic inputs of Gene Prediction's input guard (`src/funsuite_bgc_np/gene_prediction/input_guard.py`, `docs/gene_prediction.md` §2).
**Nothing here is real data and no tool wrote it** (unlike the other directories of `tests/fixtures/`): the sequences are
random A, C, G, T from a seeded generator, the organism is "synthetic construct" (NCBI taxon 32630), and no file is a
Starship. `make_synthetic_fixtures.py` writes them deterministically; `tests/test_gene_prediction_input_guard.py` checks that
the committed files equal what the script writes, and builds the cases that are too large to commit (an 81,849 bp record
and a 1,192,581 bp record) in a temporary folder.

| File | Content | The guard |
| --- | --- | --- |
| `synthetic_single.gbk` | one GenBank record, 6,000 bp, a `source` feature only (as Starbase exports a Starship) | accepted |
| `synthetic_single.fasta` | the same sequence as FASTA | accepted, same sequence sha256 |
| `synthetic_two_records.fasta` | two records of 2,000 bp | refused: `record_count` |
| `synthetic_annotated.gbk` | one record with a `gene`, an `mRNA` and a `CDS` feature | refused: `existing_gene_models` |
| `synthetic_protein.fasta` | a protein sequence | refused: `alphabet` |
| `synthetic_iupac.fasta` | lowercase bases, N and the ambiguity codes R, Y, S, W, K, M, B, D, H, V | accepted, uppercased |

Rewrite them with `python tests/fixtures/gene_prediction/make_synthetic_fixtures.py`. `.gitignore` ignores `*.fasta`, so a
new file is tracked with `git add -f`.

## `real/` (T549)

Real data and the logs of real runs, unlike the synthetic files above. `tests/test_geneml_runner.py` and
`tests/test_gene_prediction_regression.py` use them; the tests that run a predictor are `integration` and skip without its helper environment.

| File | Content |
| --- | --- |
| `af293_chr1_frag60k.fasta` | 60,000 bp of *Aspergillus fumigatus* Af293 chromosome 1 (RefSeq NC_007194.1, 1-based 200,001-260,000), one record `Af293_chr1_200001_260000`; 11 RefSeq CDS lie wholly inside it (12 overlap it). Made by slicing the RefSeq record; the sequence is public. |
| `geneml_real_60kb_log.txt` | the log geneML 1.3.2 wrote for that fragment (2026-10-29), the format `parse_geneml_log` reads (named `.txt`: `*.log` is git-ignored) |
| `tiberius_real_60kb_log.txt` | the log Tiberius v2.0.9 wrote for that fragment through the runner (2026-10-29; the run's directories replaced by `/run` and `/assets/tiberius`) |
| `vipsania_real_60kb_log.txt` | the log Vipsania 1.1.0 wrote for that fragment through the runner (2026-10-29; the run's directories replaced by `/run`), the format `parse_vipsania_log` reads |
| `vipsania_af293_chr1_frag60k.cds_structures.txt` | the CDS structures of Vipsania's 18 transcripts (18 genes) for that fragment, recorded 2026-10-29 on macOS arm64 with Vipsania 1.1.0, model `fh1kg88z`, `-T 200000 -B 1`: the regression golden (`python tests/test_gene_prediction_regression.py --record vipsania`) |
| `helixer_real_60kb_console.txt` | the configuration block and the success line `Helixer.py` printed for that fragment through the runner (2026-10-30; the run's directories replaced by `/run`; the 500 lines of data-conversion and neural-network log left out), the format `parse_helixer_config` reads |
| `helixer_af293_chr1_frag60k.cds_structures.txt` | the CDS structures of Helixer's 27 transcripts (27 genes) for that fragment, recorded 2026-10-30 on macOS arm64 with Helixer v0.3.7 + HelixerPost v0.3.0, model `fungi_v0.3_a_0100`, species `unknown`: the regression golden (`python tests/test_gene_prediction_regression.py --record helixer`) |
| `annevo_real_60kb_head.txt` | the seven header comment lines of the GFF3 ANNEVO v2.3.2 wrote for that fragment through the runner (2026-10-30), the format `self_reported_version` reads: it says `v2.3.1`, the tag being v2.3.2 |
| `annevo_af293_chr1_frag60k.cds_structures.txt` | the CDS structures of ANNEVO's 16 transcripts (16 genes) for that fragment, recorded 2026-10-30 on macOS arm64 with ANNEVO v2.3.2 (lineage Fungi): the regression golden (`python tests/test_gene_prediction_regression.py --record annevo`); the same bytes came from an osx-64 environment under Rosetta 2 |
| `geneml_af293_chr1_frag60k.cds_structures.txt` | the CDS structures of geneML's 36 transcripts (22 genes) for that fragment, recorded 2026-10-29 on macOS arm64 with geneML 1.3.2: the regression golden. Record it again with `python tests/test_gene_prediction_regression.py --record geneml`. `tiberius_af293_chr1_frag60k.cds_structures.txt` is the same for Tiberius (14 transcripts in 14 genes, T550) |

| `af293_chr6_gliotoxin60k.fasta` | 60,000 bp of *Aspergillus fumigatus* Af293 chromosome 6 (RefSeq NC_007199.1, 1-based 2,330,001-2,390,000), around the gliotoxin cluster (2,346,986-2,373,250); one record `Af293_chr6_2330001_2390000`. Made by slicing the RefSeq record; the sequence is public (T551). |
| `geneml_af293_chr6_gliotoxin60k.cds_structures.txt` | the CDS structures of geneML's 31 transcripts (24 genes) for that slice, recorded 2026-10-29 on macOS arm64 with geneML 1.3.2 through `funsuite gene-prediction --strategy geneml` (T551). `tests/test_gene_prediction_locus_tags_tools.py` (integration tier) turns them into a Gene Prediction GenBank of a record named `SSB000001.1` and runs antiSMASH, FunBGCeX, CASSIS and BiG-SCAPE on it (the `.`-in-a-locus-tag question of T544 D9), so no predictor runs there |

`.gitignore` ignores `*.fasta`: the fragments are tracked with `git add -f`.

## `real/metaeuk_*` (T563)

Real outputs of MetaEuk 7.bba0d80 (2026-10-29/30) for `tests/test_metaeuk_runner.py`; the stand-in `metaeuk` of `tests/metaeuk_testkit.py` copies them, and the integration tests run the real tool. `.gitignore` ignores `*.tsv`, `*.gff*` and `*.faa`: every file is tracked with `git add -f`.

| Directory | Content |
| --- | --- |
| `metaeuk_af293_frag60k/` | The 60 kb fragment above searched against the light set (Swiss-Prot Fungi 2026_03 and the MIBiG 5.0rc1 Ascomycota proteins): `calls.headersMap.tsv` (16 calls), `groups.tsv`, `predictions.headersMap.tsv` and `.gff` (2 predictions), `predictexons_options_table.txt` (the options table `predictexons` printed), `targetDB.lookup.subset` and `light_set.subset.tsv` (the rows of the database's lookup and of the light-set table for the 16 hit proteins), `targets.faa` (those 16 proteins: the integration tests build a small database from it), and the three files the runner writes from them (`metaeuk_hits.tsv`, `metaeuk_preselection.tsv`, `metaeuk_protein_alignments.gff3`) |
| `metaeuk_af293_frag100k_full_database/` | `predictions.headersMap.tsv` and `predictions.gff` of the 100 kb fragment of Af293 chromosome 1 (NC_007194.1, 1,000,001-1,100,000) against the whole database (T562's measurement): 34 predictions on both strands, with exons that give up codons where they overlap |
| `metaeuk_ssb000004_full_database/` | `funsuite metaeuk` on Starbase Starship SSB000004.1 (*Penicillium roqueforti* CBS 147310, 19,953 bp; the sequence itself is not committed, T554 does that) against the whole database: 974 calls in 10 groups and 9 predictions (one representative suppressed), the lookup rows of the 974 targets (8 from the light set, 966 from OrthoDB), the 23 split lines MetaEuk printed, and the three files the runner wrote |
| `metaeuk_ssb000004_overlap1/` | the same search with `reduceredundancy --overlap 1` (T578, 2026-10-30; 417.6 s at 4 threads): the five files that differ from the directory above, because the calls (`calls.headersMap.tsv`) and the groups (`groups.tsv`) of the two runs are byte-identical: `predictions.headersMap.tsv` and `predictions.gff` (10 predictions, the 6-exon 2,580-bit representative included) and the three files the runner wrote (`metaeuk_hits.tsv`, `metaeuk_preselection.tsv`, `metaeuk_protein_alignments.gff3`) |

Real outputs of miniprot 0.18-r281 (2026-10-30) for `tests/test_miniprot_parse.py`, `tests/test_gene_prediction_lesions.py` and `tests/test_miniprot_runner.py` (`tests/miniprot_testkit.py` replays them):

| Path | What it is |
| --- | --- |
| `miniprot_af293_locus3k/` | six 3 kb windows of *Aspergillus fumigatus* Af293 chromosome 1 and miniprot's GFF3 for each (`miniprot -t1 --gff --outs 0.3 -p 0.3 -N 100 --outn 100 -G 10000` against `metaeuk_af293_frag60k/targets.faa`, 16 proteins of which 11 align). `lesion_intact.fa` is the first 3,000 bp of `af293_chr1_frag60k.fasta` (record `lesion_intact`; a three-exon locus at 213-2379 on the plus strand); `lesion_frameshift.fa` has the base at 1300 deleted (2,999 bp); `lesion_stop.fa` has CAA -> TAA at 1906-1908 (in frame with the gene); the three `_minus` files are the reverse complements (record names `lesion_*_minus`). `miniprot_log.txt` is miniprot's log of the intact window with the command line made neutral. The directory holds the GFF3 of each window beside its FASTA, so the input guard must be given a copy of the FASTA alone (the tests do) |
| `miniprot_ssb000004_excerpt.gff` | five blocks (`##PAF`, `mRNA`, `CDS`, `stop_codon`) of the run on Starship SSB000004.1 (the sequence is not committed): two complete intact alignments on the minus strand, one on the plus strand with six exons, a whole protein with an in-frame stop, and a plus-strand frameshift that ends 204 nt before a stop |

## `real/ssb000429_1_tool_genes.json` (T766)

The 80 kept genes and the 12 run records of the report of the Starbase Starship SSB000429.1 (`funsuite gene-prediction`, strategy `combined`, Linux workstation, 2026-11-07;
`b_step0_gene_prediction/gene_prediction.json`), cut down by `make_tool_genes_fixture.py` to what the counts of the genes per tool read: for each run its tool, label, role,
state, `genes_called`, method, version and reasons; for each gene its locus tag, span, strand, `sources`, `support`, `curation`, `host_source`, `projected_from` and `family`;
the status of the host-model record (`placement_failed`: the sequence did not place on the host assembly, so the host run failed); and the plain tallies (`Counter` over the
report's own fields: geneML 34, Tiberius 23, Vipsania 25, Helixer 37, ANNEVO 23, 39 genes with `curation` none, 16 projected, 55 with an intact miniprot alignment) that
`tests/test_gene_prediction_genes_per_tool.py` compares the rule's counts to. No sequence and no path. `web/src/tests/genePrediction.ssb000429.summary.json` is the summary the
dataset carries for the same report (the script's third argument, which needs the package).

## `real/host_curation_genes.json` (T783)

Nine real genes of the kept 368-Starship workstation batch (the Gene Prediction reports of the v0.2.0 run, read-only), cut to the fields the gene flag `weak_gene_model` reads: sample, locus
tag, `curation`, `host_source`, stored `flags` and `support`. One or two genes of each host curation the batch holds: `host_confirmed` (1 predictor and no intact alignment, and 1 and
1), `host_recovered` and `host_corrected` (1 and 0, and 0 and 0) and `host_model_conflict` (the only shape the batch has: an intact alignment, because the prediction stays only when the
protein evidence favours it), and two `family_domain_choice` genes with no `host_source` and no alignment count. `tests/test_weak_gene_model.py` runs the rule over them; the cases the
batch does not hold (a conflict gene with no alignment, a family choice with a `host_source`) are derived from these records in the test, which says so. No sequence and no path.

## `web/src/tests/genePrediction.support.json` (T790)

The Gene Prediction summaries of two real Starships of the kept 368-Starship workstation batch, SSB002279.1 (46 kept genes) and SSB000683.1 (58), as the server's merge puts them in the dataset
(`gene_prediction_summary`, the code under test), cut down by `make_gene_support_fixture.py` to what the support figure and the tools table read: the strategy, policy version, limit,
input record and length, gene count, level, flags, `gene_flags`, the tools (tool, label, role, state, version, `genes_called`, `genes_kept`, `genes_supported`, `evidence_models`),
`gene_support` whole (one entry for each kept gene) and `weak_flag_source`. Both reports are of policy 1.18.0, written before the flag `weak_gene_model`, so `weak_flag_source` is
`derived`. Their numbers are the approved mock-ups' (8 weak, 36 not weak and 2 not assessed genes, MetaEuk 68 and miniprot 79 models; 12, 42, 4, 61 and 41), and
`tests/test_gene_prediction_report.py` compares every gene to the snapshots `docs/redesign/mockups/data/support_starship_example.json` and `support_starship_typical.json`. No sequence and no path.
`PYTHONPATH=src python tests/fixtures/gene_prediction/make_gene_support_fixture.py web/src/tests/genePrediction.support.json SSB002279.1=<results>/SSB002279.1/b_step0_gene_prediction/gene_prediction.json SSB000683.1=<results>/SSB000683.1/b_step0_gene_prediction/gene_prediction.json`
(read-only on the results folder).

## `starships/` (T554)

Three real **Starbase** Starships, exported unchanged by the user's Starbase export profile `starbase-genbank-funsuite-step0 1` (Starbase 0.4.0-pre, 2026-10-29): one
GenBank record each, with the structured `Starbase-Data` comment and a `source` feature only (no gene is annotated). They are the inputs of the golden runs below and of
`tests/test_gene_prediction_fixtures.py`, which checks each file against the sha256 here and against the `Sequence-SHA256` that Starbase wrote in the export.

| File | Starship | Host | Length | sha256 of the file |
| --- | --- | --- | --- | --- |
| `SSB000004.1.gbk` | Hephaestus, *Penicillium roqueforti* CBS 147310 | `GCA_023141305.1` | 19,953 bp (the smallest) | `d62238265a9e46a769dad5597749088070660188752d25032ab901208b78a571` |
| `SSB000002.1.gbk` | Prometheus, *Penicillium flavigenum* IBT14082 | `Penfla1` (JGI portal name; `GCA_002072365.1` at NCBI) | 32,787 bp (about the median, 50,051 bp, of Starbase 0.4.0-pre) | `6d4bdbe7a08cb5a70308eaeffdce0e45e5477e8cec7386d7a2f3881dc3c61307` |
| `SSB000003.1.gbk` | Prometheus, *Penicilliopsis zonata* CBS 506.65 | `GCF_001890105.1` (RefSeq) | 39,936 bp | `667422b61711dc2c822b7deb285b8d217ed05e6c5452965b1584fcfb2308908f` |

SSB000001.1 (*Aspergillus niger* NRRL3, 115,598 bp, sha256 `bb65e849872f1e7454f31b413308fab45762efef1aaf94d780f411129ccac530`), the one of at least 100 kb that the card T554 asks for
(geneML's dynamic score threshold), is **not committed** and has no golden: its runs are too long for the tests (card T588).

**Source and licence.** Starbase: Forsythe AE, Gluck-Thaler E, Vogan AA (2025), *starbase: A Database and Toolkit for Exploration of Extremely Large Mobile Elements in
Fungi*, bioRxiv, doi:10.64898/2025.12.04.686951 (licence CC BY); its database v0.1.0-pre is on Zenodo, doi:10.5281/zenodo.17533381, **CC BY 4.0** (record metadata
`license: cc-by-4.0`, access `open`, read 2026-10-30), and its code, `FungAGE/starbase`, is MIT. The sequence of each Starship is a stretch of a public host assembly
(INSDC: `GCA_023141305.1`, `GCF_001890105.1`, `GCA_002072365.1`; `tests/fixtures/ncbi/` already holds the whole RefSeq scaffold that contains SSB000003.1).
They are committed under CC BY 4.0 with this attribution. **Not verified:** a licence statement for the 0.4.0-pre snapshot itself (the export is newer than the Zenodo
record) and the JGI data policy for `Penfla1`; if either is not wanted, remove the three files and name a directory that holds them in `FUNSUITE_STEP0_STARSHIPS` (the
integration tests then read them from there and skip when they are not; the unit tests that read the files skip nothing and fail, so also remove those, see the test file).

## `golden/` (T554): the recorded outputs of the real runs

`golden/GOLDEN.tsv` has one row for each run of `GOLDEN_RUNS` in `tests/gene_prediction_golden_kit.py`: the Starship, the strategy, the options, `--cpus` (4), the Gene Prediction policy
version, the number of genes, the sha256 of the GFF3, the GenBank, the proteins and `rejected_models.tsv`, the version, commit and model of every tool that answered,
the evidence identity (the light set's sha256 and the evidence policy) and the platform it was recorded on. `golden/<sample>/<label>/` holds the GFF3 of the kept models of
every run and, for `combined`, also the GenBank, the proteins and the rejections. The labels are `combined` (the default strategy), `geneml`, `tiberius`, `vipsania`,
`helixer`, `annevo` (one predictor each, through the same gate) and, for SSB000003.1, `combined_host_models` (`--use-host-models --offline`: the host models
read from the recorded NCBI responses of `tests/fixtures/ncbi/`).

*Compare:* `python -m pytest tests/test_gene_prediction_regression.py -m integration -q` (measured 2026-10-30 on macOS arm64 with 4 CPUs: the four runs of `combined` take 7 to 9 minutes each, because MetaEuk's search of the whole evidence database takes 5 to 7 of them
and 7.8 GiB; the fifteen single-predictor runs and the BGC Mining hand-off take 10 to 100 seconds each; every output reproduced the recording byte for byte, the first golden having been
recorded under load and the check made unloaded). A difference prints the tool versions that moved first, then the gene lines that changed.
*Lesions and the guard:* `python -m pytest tests/test_gene_prediction_lesions.py -m integration -q` (the three lesion copies run `combined`: 7 to 11 minutes each; `FUNSUITE_AF293_GENOME=<data/genomes/GCF_000002655.1>` for the Af293 refusal).
*Record again* (after a version bump, a platform pin, a thread count or a card that changes the output, such as T565): `python tests/gene_prediction_golden_kit.py --record`
(or `--sample SSB000004.1`, `--label combined`), with the tools installed as the tests need them; commit the files it writes with `git add -f` (`.gitignore` drops
`*.gff3`, `*.faa` and `*.tsv`). Never edit a golden by hand.

## Lesion copies (T554)

`scripts/make_lesion_fixtures.py` breaks the gene `SSB000004.1_g00050` (the three-exon, 1,536-nt model on the minus strand at 7,169-8,815, kept by every predictor that proposes it) of SSB000004.1
by one base on its coding strand: `del1` (a base deleted in the middle codon, 19,952 bp), `ins1` (the same base written twice, 19,954 bp) and `stop` (CAG to TAG at codon 197 of the
gene: a C to T change of the repeat-induced point mutation type, 19,953 bp). The copies are not committed: the script writes them deterministically (`--out-dir`), and the unit
tests check their sha256 here.

| Copy | Change | sha256 of its FASTA |
| --- | --- | --- |
| `lesion_del1` | delete G at 7,971 | `f8d41af72f07452bf3543d00e5d9e2280cdb5864b81cbb1c36544c9a4967334d` |
| `lesion_ins1` | insert G after 7,971 | `15b03ab5ea30b49b277655952b49f2786fe1fc294ded32497f2890a8cde661bc` |
| `lesion_stop` | G to A at 8,152 (CAG to TAG on the coding strand) | `28f7028d19781b12ed4c9b28b64f9dbeb3e4d690804bf2aefbf766e5093f2972` |

*Not built here, because T546 did:* the synthetic set for the guard (a two-record FASTA, an annotated GenBank, a GFF3 beside a FASTA, a 1,192,581-bp record: the files above and
`tests/test_gene_prediction_input_guard.py`). The whole-genome refusal of Af293 (`GCF_000002655.1`) is the integration test `test_the_guard_refuses_the_whole_af293_genome`
of `tests/test_gene_prediction_lesions.py` (`FUNSUITE_AF293_GENOME`, the `.gbff` or `.fna` file of `data/genomes/GCF_000002655.1/`, read only).
