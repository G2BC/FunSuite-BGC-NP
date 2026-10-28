# T459 · The Af293 ground truth versioned in the repository, with its citations

**Status:** done (branch `t459-t449b-af293-ground-truth-and-regression`, commit 1 of 2; fixture `tests/fixtures/af293/`, schema test 94 passed; all 21 clusters' start/end and all 158 locus tags checked against the RefSeq annotation, all 28 DOIs against Crossref; no number of the audit's file changed; the PI's cluster-by-cluster sign-off and four clusters' symbol gaps are open)

**Feature:** Reproducibility

Tests + data · effort S · development plan `development_plan_2026-10-27.md` section 7 ("Issues the plan missed" row 7, the "New cards" table, and the "Ground truth" bullet of Q8) · audit report section 11 ("Ground-truth policy") · comes before the Af293 regression test of T449 (part (b))

## Why this card exists

- The audit curated 21 characterised clusters of *A. fumigatus* Af293 (`audit_2026-10-23/af293_ground_truth.csv`) and every later measurement (the Af293 regression of T449, the benchmark of T441 and T282, T443's merge-split check) scores against them. The file sat in `docs/` as one attachment of the audit, with no test, no stated coordinate system and no check that its locus tags and DOIs were right (plan issue 7: "The Af293 ground truth is not versioned").
- Policy (audit section 11, plan Q8): the ground truth is characterised clusters with a primary-literature gene set; the classes `experimentally_bounded` and `literature_gene_set` are **never pooled unnamed**; the minimum evidence is a primary DOI, a locus-tag mapping and the evidence class; backbone-only clusters count for recall only; a change to the set is a pull request with its citation.

## What was done

- **Fixture** `tests/fixtures/af293/` (indexed in `tests/fixtures/README.md`; `.gitignore` ignores `*.csv` and `*.tsv`, so the files are added with `git add -f`):
  - `af293_ground_truth.csv`: the audit's 19 columns **unchanged and in order**, then 8 T459 columns: `evidence_class`, `boundary_source`, `scoring_use`, `refseq_check`, `refseq_symbols`, `doi_check`, `mibig_check`, `t459_note`.
  - `af293_locus_tags.tsv`: the RefSeq contig, strand, gene and CDS extents and gene symbol of the 158 locus tags, written by `build_locus_tags.py` (standard library only; `--check` compares with the committed table) from GCF_000002655.1's GFF3, so the coordinate check runs in CI without the genome.
  - `README.md`: provenance (file hashes), the coordinate system, the evidence classes and what was checked, and the rule for a change.
- **Coordinate system, stated and checked**: 1-based inclusive RefSeq CDS extents on the chromosomes `NC_007194.1` to `NC_007201.1`; a cluster's `start`/`end` are the minimum CDS start and the maximum CDS end of its listed locus tags. Against `data/genomes/GCF_000002655.1/GCF_000002655.1_ASM265v1_genomic.gff` (sha256 in the fixture README): all 158 locus tags exist, `contig`, `n_genes`, `afu_first` and `afu_last` agree, and `start`/`end` equal the CDS min/max for **21 of 21** clusters (the `gene` extents, which include UTRs, would match for 9 of 21, so a comparison must name its extent); every CDS gene inside a cluster's span is listed; no locus tag is in two clusters.
- **Evidence class** read from `boundary_defined` / `boundary_basis` only: 19 `literature_gene_set` (every bounded cluster; `boundary_source` splits them: 6 literature gene names, 5 RefSeq gene names, 8 MIBiG locus), **0 `experimentally_bounded`** (the audit's file states no experimental delimitation of any boundary), 2 `not_stated` (`ferricrocin`, `fumigermin`: backbone only, `scoring_use` `recall_only`). Where the file does not say, the value is `not_stated`, never a guess.
- **Citations**: all 31 DOI citations (28 distinct DOIs) resolve at `doi.org` and Crossref gives each the title the file cites (README table: Crossref's first author, year, journal, and the clusters citing it).
- **MIBiG status** (read-only, against the MIBiG 4.0 reference table that `funsuite setup --tools refhits` built): the 9 accessions the audit calls active are active entries for Af293 with entry versions 3 or 5 and 5 to 15 gene rows (counts in `mibig_check`); the 4 it calls retired or pending have no active entry.
- **Tests**: `tests/test_af293_ground_truth.py` (94 unit tests: the audit's cells equal the audit's file, 21 unique clusters, per-cluster coordinates, gene set, minimum evidence, boundary and scoring rules, the class counts, no shared locus tag, the table agrees with `start`/`end`, the derived columns agree with the table, the README states how a change is made) and one integration test (`FUNSUITE_AF293_GFF3`) that rebuilds the table from the real GFF3. The loader is `tests/af293_ground_truth.py`. Three mutants (a changed start, a cluster promoted to `experimentally_bounded`, a wrong `n_genes`) each fail the schema test.

## Not changed, found (listed for the PI; none is a correction of the audit's numbers)

- **Symbol gaps.** Four clusters' `boundary_basis` rests on "RefSeq gene names", but the RefSeq file gives gene symbols to fewer locus tags than the basis implies: `sphingofungin` 0 of 8 (the basis says `sphA..sphH`), `fumivaline_crm` 2 of 4, `xanthocillin` 6 of 7, `sartorypyrone` 1 of 9. Their locus-tag mapping rests on the cited paper and the MIBiG entry, not on RefSeq symbols; `t459_note` says so and the PI's sign-off is needed.
- **Differences from MIBiG** the audit's own columns already state, recorded in `t459_note`: fumagillin's end is the RefSeq CDS end of `AFUA_8G00520` (114481), 43 bp past MIBiG's 114438, and its gene set includes `psoF` (`AFUA_8G00440`), which the audit's note calls a pseurotin gene; trypacidin's extents are 3 bp inside MIBiG's; endocrocin's MIBiG entry has 9 genes against the row's 4; pseurotin's MIBiG entry has 5 genes against the row's 6.
- **No cluster is `experimentally_bounded`.** The policy wants the two classes kept apart; with the audit's file alone nothing can be promoted. A promotion is a reviewed change with its citation.

## Not done

- The PI's cluster-by-cluster sign-off of the 21 (plan: "PI: sign off each genome's set"); the hold-out genomes of T441 have no ground truth yet; FunBGCs entries are not used by this set, so none is pinned.
- Re-running the checks is manual (genome, network and `third_party/` are not in CI): `build_locus_tags.py --check` and the integration test cover the RefSeq part; the DOI and MIBiG columns are a record of 2026-10-28.

## Run it

```bash
python -m pytest tests/test_af293_ground_truth.py -q
FUNSUITE_AF293_GFF3=data/genomes/GCF_000002655.1/GCF_000002655.1_ASM265v1_genomic.gff \
  python -m pytest tests/test_af293_ground_truth.py -m integration -q
python tests/fixtures/af293/build_locus_tags.py data/genomes/GCF_000002655.1/GCF_000002655.1_ASM265v1_genomic.gff --check
```
