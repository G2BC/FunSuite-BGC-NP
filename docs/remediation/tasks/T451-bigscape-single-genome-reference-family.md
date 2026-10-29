# T451 · BiG-SCAPE on a single genome: run with MIBiG references and report a reference family, or report no `gcf_id`; GCFs are kept for multi-genome cohorts

**Status:** done (branch `t451-bigscape-single-genome-reference-family`, this commit; see the Outcome for the gate counts; live: a real `funsuite consolidate` of the Af293 Step 1 output with BiG-SCAPE 2.0.3 and the pinned MIBiG 4.0 set, 835 s; headless Chrome 156 at 1280 / 390 px, light and dark; not run: the whole Snakemake DAG, a web job through `POST /api/pipeline/start`, `funsuite setup --tools bigscape` through the named env (the install function ran against a scratch overlay of the package directory), Firefox / Safari)

**Feature:** BGC Mining (BiG-SCAPE) and the web views of `gcf_id`

Python + Snakemake + web · effort M · audit issue C12 · plan section 3 row 16 · Claude Science answer Q9.3 · decision 56

## Why this card exists

Audit C12 (`audit_2026-10-23/scientific_assessment_report.md` §3, §8): on the single-genome Af293 run BiG-SCAPE compared the staged
candidates of one genome with one another. Its only edges were the same locus seen by two tools (25 of 25 f-BGM to FunBGCeX edges on one
locus), `--classify category` never compares an antiSMASH region with a non-antiSMASH record (a record staged from the assembly is read as
one region of product `other` and lands in the `Categoryless` bin), and the `gcf_id` the report carries therefore says nothing about a
family: of 53 BGCs, 19 hold a `gcf_id` and each of the 19 is the only consolidated BGC of its family. A "GCF" of one genome is a record of
tool agreement, not a gene cluster family, and the web draws it as one.

## Decided

**Q9.3 (Claude Science, in `development_plan_2026-10-27.md` §7; not flagged for the user; board decision 56 confirms §7):** a single genome
runs BiG-SCAPE with MIBiG references and reports a `reference_family` at cutoff 0.30. `gcf_id` is reserved for cohorts.

## What upstream does (BiG-SCAPE 2.0.3, read from the installed `funsuite-bigscape` package, `big_scape/`)

- `-m/--mibig-version V` (`cli/cli_common_options.py`) is the only MIBiG mode. `run_bigscape.py` calls `file_input.get_mibig(V, bigscape_dir)`
  where `bigscape_dir` is **the installed package directory** (`site-packages/big_scape/`), not an option. `get_mibig` returns
  `<bigscape_dir>/MIBiG/mibig_antismash_<V>_gbk` **without any network access when that directory already exists** ("we assume that if a
  folder is here, that it is uncompressed and ready to use"); only when it is missing does it scrape
  `https://dl.secondarymetabolites.org/mibig/` and download `mibig_antismash_<V>_gbk*.tar.bz2`. So an offline run needs the antiSMASH-processed
  MIBiG GenBank set in place before the run, which is an installation step.
- The files of that directory are read with `include_gbk = ["BGC"]` and `SOURCE_TYPE.MIBIG`, which only relaxes two parse checks (a region with no
  `candidate_cluster_numbers`, a translation that differs from Biopython's). Every other step treats them as any other record.
- `-r/--reference-dir` (what FunSuite passes today as `FUNSUITE_BIGSCAPE_REFERENCE_DIR`) is documented as "user defined, non-MIBiG"
  antiSMASH-processed references; its files are `SOURCE_TYPE.REFERENCE` and read with the run's `--include-gbk`.
- The released antiSMASH-processed MIBiG sets on `dl.secondarymetabolites.org/mibig/`: `mibig_antismash_3.1_gbk.tar.bz2` (55.2 MiB) and
  `mibig_antismash_4.0_gbk_as8b1.tar.bz2` (63.0 MiB, 2025-01-27, processed with antiSMASH 8 beta 1). FunSuite's pinned MIBiG is 4.0
  (refhits, antiSMASH 8.0.4's KnownClusterBlast data), so 4.0 is the version that matches. No antiSMASH-processed 5.0 set exists (the 5.0rc1 release
  is JSON only).

## What I chose (the card text leaves these open)

1. **How the MIBiG set reaches BiG-SCAPE offline: `--mibig-version 4.0` with the set linked into BiG-SCAPE's package directory.** Upstream's only MIBiG mode;
   `--reference-dir` is documented "non-MIBiG" and takes one directory, so it stays the user's own option. `funsuite setup --tools bigscape` downloads the
   antiSMASH-processed MIBiG 4.0 GenBank set (`mibig_antismash_4.0_gbk_as8b1.tar.bz2`, 66,068,532 bytes, sha256 pinned, 2,632 records; the release FunSuite pins
   everywhere else; the antiSMASH-processed set is 4.0, the Zenodo release 4.0.1) into `third_party/bigscape` (`FUNSUITE_BIGSCAPE_DIR`), writes a manifest
   (every record's size and sha256) and links `<big_scape>/MIBiG/mibig_antismash_4.0_gbk` to it. A run refuses a missing set, another release, a changed
   record or a missing link (`bigscape.mibig_references_problem`), naming `funsuite setup --tools bigscape`; it never downloads. A `funsuite-bigscape` rebuilt from
   its spec has no link until setup runs again.
2. **Every BiG-SCAPE run compares with MIBiG** (consolidation, `funsuite bigscape`, the rule, a web job): the set is a required asset like Pfam, so an
   existing installation fails the pre-flight until `funsuite setup --tools bigscape` is rerun (the repository's usual consequence of a new asset). No option
   switches it off: without references a single genome would report neither, which is `--skip-bigscape`.
3. **How the code knows it is one genome:** `genomes` is how many genomes the staged candidates come from, a parameter of `run_and_integrate_bigscape`
   (default 1: a consolidation reads one assembly), recorded as `metadata.bigscape.genomes`; `gcf_id` is written only from `bigscape.GCF_MIN_GENOMES` (2) on
   (`gcf_reported`, `gcf_reason`). Nothing builds a two-genome run today, so the cohort half is a tested code path with no caller (T472, dropped by the user on 2026-10-29).
4. **`reference_family`** (one per consolidated BGC, additive): the MIBiG entries in the BiG-SCAPE family of any of the BGC's tool predictions, each with BiG-SCAPE's
   own pair distance (`null` when in the family through another record), family id, and the records/tools it came through; `method: upstream:big-scape@2.0.3`;
   `null` when none. Held once on the BGC and stripped from `tool_predictions[].metadata`. `metadata.bigscape.edges` keeps the pairs without a MIBiG end.
5. **BGC Annotate** writes no `gcf_membership` row for a run with `gcf_reported` false (its summary says why); a report written before T451 is unchanged.
6. **Web:** the GCF network page of one genome says why in the recorded words and lists the reference families; the Explorer's GCF ID column becomes
   "MIBiG reference family"; the dashboard tile counts them; a report written before T451 is drawn as recorded (the `full` scenario of T431 is a real one).

## Verify

```bash
cd /path/to/worktree
PYTHONPATH=$PWD/src python -m pytest -m "not integration" -q
ruff check src workflow tests
uvx snakefmt==2.0.3 --check workflow Snakefile && snakemake -n --configfile .tests/integration/config/config.yaml
npm --prefix web ci && npm --prefix web test && npm --prefix web run build
funsuite setup --tools bigscape          # installs the MIBiG 4.0 set and links it (the only step that downloads)
funsuite consolidate results/GCF_000002655.1 --assembly data/genomes/GCF_000002655.1/GCF_000002655.1.gbff --skip-mibig-blast
```

Commit: `feat(bigscape): a single genome reports MIBiG reference families, not GCFs`

## Outcome

**Upstream, verified in the installed 2.0.3 package** (see "What upstream does"): `--mibig-version` reads `<package>/MIBiG/mibig_antismash_<V>_gbk` when it
exists and downloads when it does not, so the offline route is the install-time link above (possible with 2.0.3: nothing was split off for it). BiG-SCAPE removes a
component made only of references, so every family holds a candidate; the references share the network and clustering files (`GBK` = `BGC0000001`).

**Live check (real tools, in-sample).** `funsuite consolidate --skip-mibig-blast --cpus 6` on a copy of the Step 1 output of `GCF_000002655.1` (Af293; 123 staged
records, 53 BGCs), the branch's code (asserted), BiG-SCAPE 2.0.3 in `funsuite-bigscape` through a scratch overlay of its package directory (the named env was not
touched), the MIBiG set installed by `install_mibig_references` with the real download: **835 s, peak 2.7 GB** (the raw upstream run, 4 cores: 934 s, 2.9 GB; about 15 s
without references). Result: `gcf_id` on **0** of 53 BGCs (19 before), `reference_family` on **15** (16 distinct entries). Against the ground truth
(`tests/fixtures/af293/af293_ground_truth.csv`, 21 clusters, 15 with a MIBiG accession; **in-sample: MIBiG holds Af293's own clusters, so a distance 0.00 is the same
cluster, not independent evidence**): the BGC of **9 of the 15** has the ground-truth accession in its family (helvolic acid BGC0000686, trypacidin BGC0001403, DHN-melanin
BGC0002175, fumiquinazoline BGC0000355, hexadehydroastechrome BGC0000372, endocrocin BGC0001118, fumigaclavine BGC0000811, pyripyropene BGC0000129, fumivaline BGC0003024);
**3** miss with their accession in the set (fumagillin BGC0001067 and pseurotin BGC0001037, both in the merged BGC_050, and neosartoricin BGC0001144); **3** accessions
are not in the antiSMASH-processed 4.0 set (gliotoxin BGC0000361, retired in 4.0; sphingofungin BGC0002980; sartorypyrone BGC0002845); two BGCs get another entry than
the ground truth (fusarinine/TAFC BGC0000900, ground truth none; sartorypyrone BGC0002604). Only a record with an antiSMASH region meets entries of its own class: 14 of the 43 staged antiSMASH regions are in a family, each with a MIBiG entry (the 15th BGC reached
its entry, BGC0003024, through FunBGCeX and icsbgc records in the `Categoryless` bin); the 44 other non-antiSMASH records that are in a family (`Categoryless`) are in
families of candidates only, the same locus seen by two tools.

**Gates (the tree merged with `origin/main` `656823e2`).** `python -m pytest -m "not integration" -q`: 6285 passed, 115 deselected, 0 failed (5 min); `ruff check src workflow tests`: 0; `uvx snakefmt==2.0.3 --check workflow Snakefile`: unchanged; `snakemake -n --configfile .tests/integration/config/config.yaml`: ok; `npm --prefix web test`: 1859 tests, 1841 pass, 0 fail, 18 skipped; `npm --prefix web run build`: green. New tests: 15 for the MIBiG set (install, pins, link, refusals), 4 for the run and the reference-family reading, 1 per consumer changed (consolidation, setup, pipeline runner card and parameters, BGC Annotate), the T451 block of `frontendGuidelines.test.mjs` (one reader, wiring, 8 mutants) and 7 render tests over the real single-genome record (`bigscapeReference.records.json`).

**Found and not done (card T472, dropped by the user on 2026-10-29: cross-genome families are not needed).** (1) A cohort run: no command builds a BiG-SCAPE run over more than one genome, so `gcf_id` has no producer; the user chooses what a cohort is.
(2) The MIBiG scan is repeated per sample (about 14 minutes): a seeded BiG-SCAPE database could share it; to be measured. (3) A non-antiSMASH candidate meets only
`Categoryless` entries; `--mix` or `--classify class` to be measured. (4) The TSV, GFF3 and GenBank exports do not carry `reference_family` (`gcf_id` was a column and a GenBank
qualifier there); the BGC page has no tab for it (the network page and the Explorer show it).
