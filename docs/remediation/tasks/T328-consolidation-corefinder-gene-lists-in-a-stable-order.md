# T328 · Consolidation: write CoreFinder's core and tailoring gene lists in a stable order

**Status:** done (t328-corefinder-gene-lists-stable-order, this commit; both lists are written in the BGC's gene (genome) order; two consolidations of NC_007199.1 under PYTHONHASHSEED 1, 2 and random write the same 87 files byte for byte but for the report's `created_at` timestamp, base against branch differ only in the order of 6 of 18 lists; unit tests 5041 passed, ruff 0, web tests 1068 passed; nothing stays unverified)

**Feature:** Step 1: one run per tool

Step 1: one run per tool · effort S · depends on: T269 (stacked below) · reproducibility rule (CLAUDE.md "Gotchas")

**Order.** Any time.

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md` and the files listed under **Files**.

## Why this card exists

T269's A/B of the consolidation (base and branch code on two copies of one tree, every tool run reused) found that two
runs of the same consolidation on the same inputs write different bytes: `ConsolidationEngine.integrate_corefinder_results`
(`src/funsuite_bgc_np/consolidation/etl.py`, the `--run-corefinder` path of `funsuite consolidate`, `bgc-mining` and a web
job) writes the CoreFinder `ToolEvidence.metadata.core_genes` and `tailoring_genes` as `list(cf_core)` /
`list(cf_tailoring)` of Python sets, whose order follows the process's string hash seed (`PYTHONHASHSEED`). Measured on
Af293 chromosome 6: the lists of 5 of the 9 BGCs came out in another order in the second run; every other value, and the
TSV, GFF3 and GenBank exports, were identical. No reader depends on the order (BGC Annotate's `context_ingest` only counts
them), but the project asks for byte-reproducible outputs.

## Task

1. Write both lists sorted (or in the order of the BGC's genes), keeping their content.
2. A test that runs the integration twice under two hash seeds (`subprocess` with `PYTHONHASHSEED=1` / `2`, or by giving the
   function a set built in two orders) and compares the JSON bytes.

Files: `src/funsuite_bgc_np/consolidation/etl.py`, `tests/test_consolidation.py`.

Verify: `python -m pytest -m "not integration" -q && ruff check src workflow tests`.

Commit: `fix(consolidation): write CoreFinder's gene lists in a stable order`

## Outcome

**The order chosen.** `integrate_corefinder_results` (`consolidation/etl.py`) writes `core_genes` and `tailoring_genes` through
one helper, `_in_bgc_gene_order(tags, bgc)`: each tag once, in the order of `bgc.genes`, then any tag that names no gene of the
BGC, by locus tag. Why this order: `bgc.genes` is in genome order (`ConsensusMerger` sorts the genes by start; ties keep the
input file's feature order), so the lists read along the cluster and beside the BGC's own `genes`; the result depends on the
set of tags and the BGC only, never on a set's iteration order or on how the summary was made (dict, JSON, TSV or pickles);
and on real data it is CoreFinder's own order (upstream's `gene_name` follows the CDS order of the cluster GenBank it read,
which consolidation writes from `bgc.genes`): on NC_007199.1 all 18 lists of the branch equal the summary's order and name
no tag outside the BGC. A tag that names no gene of the BGC (a summary matched by region name or by overlap whose region is not
the consolidated cluster) has no coordinate in the report, so it goes last, sorted by locus tag (`key=str`, so a malformed
non-string tag cannot raise where the old code did not). The content is unchanged: the same tags, each once, as the set gave.

**Other set-ordered lists.** None found. Code audit of everything the consolidation writes (`consolidation/` `etl.py`,
`merger.py`, `consolidator.py`, `genome_io.py`, `ontology.py`, `parsers/*`, and the readers it calls in `mibig_blast.py`,
`bigscape.py`, `starfish.py`, `corefinder.py`): every other set is used for membership, a count, or is `sorted` before it is
written (`tools_detected`, the GFF3/TSV tool lists, the MIBiG record's `core_genes`); lists built from dicts keep insertion
order. Measured: two consolidations of the branch under `PYTHONHASHSEED` 1 and 2 (and a third, random) write all 87 files of
`consolidated/` byte for byte the same (`fungi_bgc_consolidated.json` differs only in its `created_at` line, the run's
timestamp, by design), so nothing else in this data follows the hash seed. The Snakemake route (`run_corefinder=False`) never
wrote these lists: CoreFinder's roles reach the genes there through the merger's annotations.

**Verification.**
- New tests (`tests/test_consolidation.py`, `TestPostConsolidationCoreFinder`): the lists follow `bgc.genes` with twelve genes
  whose tags are not in alphabetical order, a scrambled summary, a repeated tag and two tags outside the BGC, both for a new
  CoreFinder evidence and for one that already exists; and three processes under `PYTHONHASHSEED` 1, 2 and 3 load one report,
  integrate one summary and write the JSON as consolidation does (`_export_json`): the bytes are equal. Run against the base
  code (`git archive origin/main src`), all three fail (the order assert, and the bytes of the three seeds differ).
- Live A/B on NC_007199.1 (`funsuite consolidate <sample> --run-corefinder --captain-max-distance-bp 100000`, every tool run
  reused): T269's tree no longer reuses CoreFinder with `main`'s code (3 of its 9 cluster GenBank files changed since T269),
  so one consolidation by the base code re-ran CoreFinder (824 s, peak RSS 10.4 GB by `/usr/bin/time`) and that tree became the seed; every compared run
  is an APFS clone of the seed consolidated at the same path (the report records absolute paths), ~3 s each. Base seed 1 against
  base seed 2: only the JSON differs, in 5 of the 18 lists (5 of 9 BGCs: BGC_001, 003, 007, 008, 009; T269 measured 5 of 9
  too). Branch seed 1 against seed 2 and against a random seed: 86 of 87 files byte-identical, the JSON equal but for
  `created_at`. Base against branch (seed 1, and seed 2): only the JSON differs, and it is equal once the CoreFinder lists are
  compared as sets (6 of 18 lists in another order); the TSV, GFF3 and both GenBank exports are byte-identical.
- Gates: `python -m pytest -m "not integration" -q` 5041 passed, 80 deselected, 0 failed; `ruff check src workflow tests` 0
  findings; `npm --prefix web test` 1068 passed, 18 skipped (the same 18 `dataIngestion` skips as the base), 0 failed (the
  web reads the two docs edited). No workflow or web source changed, so snakefmt, `snakemake -n` and the web build were not run.

**Docs.** `docs/data_dictionary.md` (`ToolEvidence.metadata`: what CoreFinder's evidence keeps and in which order) and the
T269 measurement note of `docs/bgc_annotate.md` §13 (the lists "were" in set order until T328).
