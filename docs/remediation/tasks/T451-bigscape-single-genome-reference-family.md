# T451 · BiG-SCAPE on a single genome: run with MIBiG references and report a reference family, or report no `gcf_id`; GCFs are kept for multi-genome cohorts

**Status:** in progress (checkpoint 1: card written, upstream facts verified; code, contract, web, docs and the live check remain; worktree `/private/tmp/claude-501/-Users-alexandre-Documents-work-dev-FunSuite-BGC-NP/7df4fe53-ed65-4925-8ad3-36a9b7451302/scratchpad/wt-t451`, branch `t451-bigscape-single-genome-reference-family`)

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

(The rest of the findings, the output reading and the choices, are written in `## Outcome` when the card is finished.)
