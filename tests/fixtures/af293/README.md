# Af293 ground truth (T459)

The 21 characterised secondary-metabolite clusters of *Aspergillus fumigatus* Af293 (RefSeq assembly GCF_000002655.1,
ASM265v1) that the 2026-10-23 audit curated, versioned here so that a regression test (`tests/test_af293_regression.py`, T449)
and every later benchmark measure against one fixed, cited set. The audit's file
(`docs/remediation/audit_2026-10-23/af293_ground_truth.csv`, sha256
`254a579e9814c30b75fa4e35a5b8e952e8648996bb78ca60880bc69b46cf5834`) is copied cell for cell; T459 appended columns and checked
what the file states. Nothing in the audit's 19 columns was changed. The last column, `curation_status`, says `reviewed` for all 21
rows: they were accepted as they stand in the review of the truth sets (2026-12-07).

| file | what it holds |
| --- | --- |
| `af293_ground_truth.csv` | the audit's 19 columns, unchanged and in order, then the 8 appended columns below and `curation_status`; one row per cluster |
| `af293_locus_tags.tsv` | the RefSeq coordinates of the 158 locus tags of the clusters: contig, strand, gene and CDS extents (1-based inclusive, as the GFF3 gives them), RefSeq gene symbol, cluster; written by `build_locus_tags.py` |
| `build_locus_tags.py` | rebuilds the table from the RefSeq GFF3 (`python build_locus_tags.py <gff3> [--check]`); standard library only, downloads nothing |

Tests: `tests/test_af293_ground_truth.py` (schema, unit tier; the loader is `tests/af293_ground_truth.py`) and, on a host that
has the genome, its integration test, which rebuilds the table from the real GFF3 (the scientific regression test that reads a
results tree is described under *Regression test* below):

```bash
FUNSUITE_AF293_GFF3=data/genomes/GCF_000002655.1/GCF_000002655.1_ASM265v1_genomic.gff \
  python -m pytest tests/test_af293_ground_truth.py -m integration -q
```

## Coordinate system

Every coordinate is **1-based inclusive** on the RefSeq chromosome (`contig`, `NC_007194.1` to `NC_007201.1`, chromosomes 1 to
8; the digit after `AFUA_` in a locus tag is the chromosome). `start` and `end` of a cluster are the **minimum CDS start and the
maximum CDS end of its listed locus tags**, the extents the audit's `coordinate_system` column states ("RefSeq GCF_000002655.1
(ASM265v1) 1-based inclusive CDS extents"). They are not MIBiG's coordinates: where the two differ (fumagillin, trypacidin,
pseurotin, endocrocin) the audit's `boundary_basis` and `t459_note` say so. The `gene` extent of a locus tag (UTRs included) is wider than its CDS: the
minimum `gene_start` and maximum `gene_end` of a cluster differ from its `start` and `end` for 12 of the 21 clusters, so a
comparison must say which extent it uses.

## Evidence classes

The plan (`docs/remediation/development_plan_2026-10-27.md`, Q8) and the audit report (section 11, "Ground-truth policy") ask
for two classes that are never pooled unnamed. `evidence_class` is read from the audit's `boundary_defined` and
`boundary_basis` columns, and **where the file does not say, it is `not_stated`, never a guess**:

| `evidence_class` | meaning | clusters |
| --- | --- | --- |
| `experimentally_bounded` | the boundary was delimited by an experiment (for example a deletion or expression map of the cluster's edges) | **none**: the audit's file states no experimental delimitation of any boundary. A cluster is promoted here only by a reviewed change that cites the experiment |
| `literature_gene_set` | the gene set is the one a primary paper (or a database entry curated from it) names, mapped to RefSeq locus tags | 19: every cluster with `boundary_defined = True` |
| `not_stated` | the file leaves the boundary open: a backbone-only cluster has no boundary to class | 2: `ferricrocin`, `fumigermin` |

`boundary_source` records what the audit's `boundary_basis` names as the source of the gene set, so a report can split the 19:
`literature_gene_names` (6: gliotoxin, fumitremorgin, DHN-melanin, fumisoquin/fumipyrrole, fusarinine/TAFC, endocrocin),
`refseq_gene_names` (5: neosartoricin, fumigaclavine, sphingofungin, xanthocillin, fumivaline/crm), `mibig_locus` (8: fumagillin,
pseurotin, helvolic acid, trypacidin, fumiquinazoline, hexadehydroastechrome, pyripyropene, sartorypyrone) and `backbone_only`
(2). It is the audit's statement, not a verified one (see the symbol gaps below).

`scoring_use` is `boundary_and_recall` for a bounded cluster and `recall_only` for the two backbone-only clusters: their one
backbone gene counts for recall (a backbone gene inside a consensus BGC) and no boundary is ever scored against them.

## What was checked (2026-10-28)

1. **Locus tags and coordinates, against the NCBI annotation** (`GCF_000002655.1_ASM265v1_genomic.gff`, sha256
   `ca87ff200736785c93121e7adbf427b8a2843d7acfc71f5562467bef5eac6343`; the matching GenBank record is
   `GCF_000002655.1.gbff`, LOCUS date 11-DEC-2025, sha256 `ce35f972e29bf7bac37f1432bf143d35902e5a2e1a8752746b06bbc1dae63e3a`):
   all 158 listed locus tags exist; every cluster's `contig` is right; `n_genes`, `afu_first` and `afu_last` match the listed
   tags; **`start` and `end` equal the minimum and maximum CDS extent of the listed locus tags for 21 of 21 clusters**
   (1-based inclusive; the `gene` extents would match for only 9 of 21, because they include UTRs); every gene with a CDS inside a
   cluster's span is listed (no unlisted interior gene), and no locus tag is in two clusters. The numbers in the audit's file
   needed no correction.
2. **Citations**: all 31 DOI citations of the 21 rows (28 distinct DOIs) resolve (`doi.org` answers a redirect) and Crossref
   gives each the title the file cites (compared without case, markup and punctuation). Crossref's own title, first author, year
   and journal:

| DOI | Crossref | clusters |
| --- | --- | --- |
| `10.1016/j.femsle.2005.05.046` | Gardiner (first author), 2005, FEMS Microbiology Letters | `gliotoxin` |
| `10.1371/journal.ppat.1000952` | Schrettl (first author), 2010, PLoS Pathogens | `gliotoxin` |
| `10.1073/pnas.1313258110` | Wiemann (first author), 2013, Proceedings of the National Academy of Sciences | `fumagillin`, `pseurotin` |
| `10.1021/ja500881e` | Lin (first author), 2014, Journal of the American Chemical Society | `fumagillin` |
| `10.1002/cbic.200700202` | Maiya (first author), 2007, ChemBioChem | `pseurotin` |
| `10.1002/cbic.200600003` | Maiya (first author), 2006, ChemBioChem | `fumitremorgin` |
| `10.1021/ja8095976` | Mitsuguchi (first author), 2009, Journal of the American Chemical Society | `helvolic_acid` |
| `10.1111/1462-2920.13007` | Throckmorton (first author), 2015, Environmental Microbiology | `trypacidin`, `endocrocin` |
| `10.1007/s00253-015-6898-1` | Mattern (first author), 2015, Applied Microbiology and Biotechnology | `trypacidin` |
| `10.1128/jb.181.20.6469-6477.1999` | Tsai (first author), 1999, Journal of Bacteriology | `DHN_melanin` |
| `10.1007/s00203-006-0144-2` | Sugareva (first author), 2006, Archives of Microbiology | `DHN_melanin` |
| `10.1021/bi1012029` | Ames (first author), 2010, Biochemistry | `fumiquinazoline` |
| `10.1111/cmi.12284` | Lim (first author), 2014, Cellular Microbiology | `fumiquinazoline` |
| `10.1021/ja311145n` | Yin (first author), 2013, Journal of the American Chemical Society | `hexadehydroastechrome` |
| `10.1038/nchembio.2061` | Baccile (first author), 2016, Nature Chemical Biology | `fumisoquin_fumipyrrole` |
| `10.1111/mmi.12926` | Macheleidt (first author), 2015, Molecular Microbiology | `fumisoquin_fumipyrrole` |
| `10.1371/journal.ppat.0030128` | Schrettl (first author), 2007, PLoS Pathogens | `fusarinine_TAFC`, `ferricrocin` |
| `10.1128/aem.07710-11` | Lim (first author), 2012, Applied and Environmental Microbiology | `endocrocin` |
| `10.1021/ol303435y` | Chooi (first author), 2013, Organic Letters | `neosartoricin_fumicycline` |
| `10.1002/cbic.201300070` | König (first author), 2013, ChemBioChem | `neosartoricin_fumicycline` |
| `10.1099/mic.0.27759-0` | Unsöld (first author), 2005, Microbiology | `fumigaclavine` |
| `10.1128/aem.71.6.3112-3118.2005` | Coyle (first author), 2005, Applied and Environmental Microbiology | `fumigaclavine` |
| `10.1038/nchem.764` | Itoh (first author), 2010, Nature Chemistry | `pyripyropene` |
| `10.7554/elife.52541` | Stroe (first author), 2020, eLife | `fumigermin` |
| `10.1021/acschembio.1c00839` | Bissell (first author), 2022, ACS Chemical Biology | `sphingofungin` |
| `10.1128/mbio.00785-18` | Lim (first author), 2018, mBio | `xanthocillin` |
| `10.1038/s41467-022-32394-x` | Won (first author), 2022, Nature Communications | `fumivaline_crm` |
| `10.1039/d3sc02226a` | Lin (first author), 2023, Chemical Science | `sartorypyrone` |

3. **MIBiG status** (the 9 accessions the audit calls active, against the MIBiG 4.0 reference table that `funsuite setup --tools
   refhits` built, `third_party/refhits/mibig.refs.tsv`, release 4.0 of Zenodo record 14835872): each is an active entry for
   *Aspergillus fumigatus* Af293 (entry versions 3 and 5) with 5 to 15 gene rows (`mibig_check` has each count); the four
   accessions the audit calls retired or pending (BGC0000361, BGC0002980, BGC0003024, BGC0002845) have no active entry, which is
   consistent with the audit and is not proof of retirement (MIBiG's own retirement reasons are the audit's text).
4. **Symbol gaps (not a correction; accepted as they stand in the review of the set)**: for four clusters the audit's `boundary_basis` says "RefSeq
   gene names" but the RefSeq file checked gives gene symbols to fewer locus tags than the basis implies: `sphingofungin` 0 of 8
   (the basis says `sphA..sphH`), `fumivaline_crm` 2 of 4, `xanthocillin` 6 of 7, `sartorypyrone` 1 of 9. The locus-tag mapping of
   those clusters rests on the cited paper and the MIBiG entry (an A1163 ortholog for sphingofungin), not on RefSeq symbols.
   `refseq_symbols` counts the symbols per cluster and `t459_note` carries each note.

The checks are in the columns `refseq_check`, `refseq_symbols`, `doi_check` and `mibig_check`; they are a record of what was
verified on that date, not something a test re-runs (CI has neither the genome, nor the network, nor `third_party/`). What a
test does re-run is everything that follows from `af293_locus_tags.tsv` and the audit's cells.

## Changing the ground truth

A change to a cell, a cluster, a locus tag or an evidence class is a **pull request that carries its citation**: the primary
paper's DOI and title, and for a boundary class the experiment that delimits it. Rules:

- The audit's 19 columns are never edited; `tests/test_af293_ground_truth.py` compares them with the audit's file. A correction
  of one of the audit's numbers is a documented separate column or a `t459_note`, and the PR names it.
- A cluster's `evidence_class` becomes `experimentally_bounded` only with the experiment cited in `t459_note`; the schema test
  pins the counts of the classes, so the PR changes that line in the test as well, visibly.
- A new cluster needs a primary DOI with its title, its RefSeq locus tags (rebuild `af293_locus_tags.tsv` with
  `build_locus_tags.py` and the GFF3), its evidence class and its checks.
- A new or changed row says `curation_status: auto` until it has been read, and no metric is published on an `auto` row.
- The files are ignored by `.gitignore` (`*.csv`, `*.tsv`): add them with `git add -f`.

## Regression test (T449 part (b))

`tests/test_af293_regression.py` (integration tier) measures a real results tree of Af293 against this ground truth; its
metrics are the pure functions of `tests/af293_metrics.py` (unit-tested on synthetic data in `tests/test_af293_metrics.py`,
and checked against the audit: on the tree below they reproduce, for all 21 clusters, the best BGC, Jaccard, extra and missing
genes of `audit_2026-10-23/af293_mining_benchmark.csv`, "Consolidated_*"). It reads `consolidated/fungi_bgc_consolidated.{json,tsv,gff3}`,
`antismash/*.region*.gbk` and `chemical_structure/structure_routes.tsv`, read-only, from the directory named by
`FUNSUITE_AF293_RESULTS`; unset, the module skips, naming the variable.

```bash
FUNSUITE_AF293_RESULTS=/path/to/GCF_000002655.1 python -m pytest tests/test_af293_regression.py -m integration -q
```

**A current tree.** The author's host tree (`results/GCF_000002655.1`, written 2026-10-22) predates T447 (annotators are not
detectors: its TSV and GFF3 still count CoreFinder, so `test_the_tsv_and_gff3_count_detectors_only` fails with 159 mismatches,
which is the right answer) and T442. Re-run the consolidation alone on a **copy**, with the checkout's code (about 15 seconds:
BiG-SCAPE and CoreFinder are reused, the MIBiG search takes seconds); the copy's directory must be named `GCF_000002655.1`,
because CoreFinder's summary is keyed by the sample name (under another name CoreFinder runs again: minutes and 6 GB):

```bash
mkdir -p /tmp/af293 && rsync -a --exclude bgc_annotate results/GCF_000002655.1/ /tmp/af293/GCF_000002655.1/
funsuite consolidate /tmp/af293/GCF_000002655.1 --assembly data/genomes/GCF_000002655.1/GCF_000002655.1.gbff \
  --run-corefinder --log-dir /tmp/af293/logs
funsuite chemical-structure /tmp/af293/GCF_000002655.1 --skip-bgc-map --cpus 4 --log-dir /tmp/af293/logs   # 7 s, 0.85 GB
FUNSUITE_AF293_RESULTS=/tmp/af293/GCF_000002655.1 python -m pytest tests/test_af293_regression.py -m integration -q
```

The re-run gave the same 53 BGCs (ids, spans and gene sets) as the old tree; only the TSV and GFF3 changed. Chemical Structure
re-run on the copy with the T442 fix (RAIChU on, BGC-MAP skipped, no PARAS: 7 s, 0.85 GB; `FUNSUITE_RAICHU_ENV` and, from a
worktree, `FUNSUITE_STACHELHAUS_NN_DIR` set) writes a `structure_routes.tsv` that is **byte-identical** to the 2026-10-22 one, so
the gliotoxin route tests read the same values on either.

**What is pinned.** Right today, so a floor or ceiling (a regression fails): the backbone gene of all 21 clusters is inside a
consensus BGC and every gene of the cluster is in its best BGC; the boundary Jaccard of each of the 19 bounded clusters
(`JACCARD_FLOORS`, median 0.2586, floor 0.258; the consensus is a union, so it adds a median of 22 genes: audit C02); no cluster
is split; no more than the one known merge; every BGC's `tool_count` and `tools` count detectors only, in the JSON, the TSV
and the GFF3 (T447), and its tier is the evidence tier its own `tier_basis` and `tier_rule_version` record (T443 part d: 48 `multi_evidence`, 13 `single_evidence` on the 61 BGCs); 43 antiSMASH region files all read, 16 with a fuzzy bound, the gliotoxin region `NC_007199.1.region004`
starting `<2273972`, 8 of the 21 clusters in a fuzzy region (T442); the 158 genes of the clusters are the RefSeq CDS extents,
1-based inclusive, with RefSeq's strand; the gliotoxin cores `AFUA_6G09610` and gliP are `A_ASSEMBLE` at core scope; and, since T443 part (b), the core extent each BGC records (`TestCoreExtent`, in-sample): every gene says whether it is in the core and why, the core is inside the envelope, no backbone gene of the 21 clusters is lost, under-extension stays within 10 % (4 of 158 genes today), the median Jaccard of the 19 bounded clusters with their best core is at least 0.60 (0.722 since part (c), 0.600 before; the envelope's is 0.333, 0.259 before) and each cluster's stays at or above its floor (`CORE_JACCARD_FLOORS`), and the starfish captain genes of the BGCs are flagged. Since T443 part (c) (`TestSplit`): the tree has 61 BGCs, 15 of them parts of 7 consensus BGCs the split rule cut (`split_from`, `BGC_050a_...` to `c`), every one of the 1,066 genes is in exactly one BGC, the fumagillin, pseurotin and fumitremorgin backbones are in three different BGCs (fumagillin's two anchors, `AFUA_8G00370` and `AFUA_8G00520`, held by one curated entry), gliotoxin's `BGC_044a` does not hold the terpene synthase `AFUA_6G09770`, no decision splits a cluster's backbone, and (T473) each part of the supercluster says its own class and its own curated hit (fumitremorgin NRPS, fumagillin PKS with `BGC0001067.5`, a tie with its terpene cyclase that its `class_basis` records, pseurotin Hybrid PKS-NRPS with `BGC0001037.5`, every pair of a part's hit on a gene of the part; a tree consolidated before T473 fails it naming the re-run); no BGC merges two characterised clusters, and the gliotoxin locus routes `A_ASSEMBLE` (it needs `chemical_structure/structure_routes.tsv`). A tree consolidated before part (b) has no core: `TestCoreExtent` fails naming the re-run.
Since T443 part (c) no test is `xfail`: the two it carried (the merge of the three clusters and the gliotoxin route, CHEM-03) pass. Wrong today and fixed by a later card, a test is `xfail(strict=True)` (the card flips it to a plain assertion when it lands).

T443's own acceptance (core median Jaccard 0.60 or more, under-extension 10 % or less, no curated cluster split, at most one
merge per genome, backbone recall losing nothing) is on the held-out genomes (T441); the Af293 values pinned here are
in-sample (Af293 is in MIBiG, FunBGCs and f-BGM's training data), the envelope's in `JACCARD_FLOORS` and the core's (T443 part (b),
`predicted_cores`, `match_clusters` over the genes of each BGC's core runs) in `CORE_JACCARD_FLOORS`. Re-consolidating needs the
tool variables of the pre-flight (`FUNSUITE_BIGSCAPE_ENV`, `FUNSUITE_ANTISMASH_ENV` and `FUNSUITE_ANTISMASH_DIR`,
`FUNSUITE_COREFINDER_ENV` and `FUNSUITE_COREFINDER_DIR`, `FUNSUITE_MIBIG_BLAST_ENV` unless the search is skipped) in a shell that
lacks the stored ones; `rsync` copies the tree's `consolidated/corefinder` and `consolidated/bigscape`, which `--run-corefinder`
reuses (the real tree has no top-level `corefinder/` or `bigscape/`).

## Not done here

- The set is the audit's 21 clusters. The review accepted the rows as they stand; it did not derive them again, and nothing here
  makes the 8 `mibig_locus` boundaries experimental.
- The five held-out genomes have their truth sets in `tests/benchmark/truth_sets/` (the same evidence classes and the same columns the benchmark script reads; that folder's
  README says which rows are reviewed); Af293 is the project's regression fixture and is not a held-out genome.
- The MIBiG and FunBGCs entries are pinned only as far as `mibig_check` records (MIBiG 4.0 entry versions); FunBGCs is not used.
