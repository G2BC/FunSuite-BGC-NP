# Real consolidated report for the context ingest (T269)

Genuine output of BGC Mining's consolidation (`funsuite consolidate`), trimmed, not a hand-written approximation. It exists
so that `context_ingest` (`src/funsuite_bgc_np/bgc_annotate/context_ingest.py`, spec `docs/bgc_annotate.md` §13) is tested
against what the consolidated report records about CoreFinder (both ways: the gene `origins` of the `corefinder_annotation`
rule's run and the `annotations` of consolidation's own `--run-corefinder` run), BiG-SCAPE, the MIBiG hits, FunBGCeX (its
"Similar BGC" and, since T327, its per-gene core calls), f-BGM's core enzymes and the starfish captains, with the `method`
each one carries.

## Provenance

| item | value |
| --- | --- |
| genome | *A. fumigatus* Af293 chromosome 6 (`NC_007199.1`, RefSeq `GCF_000002655.1`), the tree of card T268 (antiSMASH 8.0.4 `full`, InterProScan 6.0.3.0, SMIPS, f-BGM, FunBGCeX 1.0.1 with its `<genome>_analysis.csv`, icsbgc) |
| CoreFinder | `funsuite corefinder results/NC_007199.1/antismash --output-dir results/NC_007199.1` (BGC-Finder `873bd128`, the six antiSMASH regions), card T269, 2026-10-20 |
| starfish | the single-genome starfish 1.1.0 run of the same genome (`results/NC_007199.1/starfish/` of the demo of 2026-09-30): three candidate captains |
| consolidation | `funsuite consolidate results/NC_007199.1 --run-corefinder --captain-max-distance-bp 100000` (CoreFinder on the nine consolidated clusters, the MIBiG search, BiG-SCAPE 2.0.3 at cutoff 0.3), made again by card T327 (2026-10-21) with `origin/main` `5769ba7` and T327's code, `PYTHONHASHSEED=0`, on that tree after one consolidation by `5769ba7` (the CoreFinder and BiG-SCAPE runs reused); the threshold is raised from the default 1,000 bp so that two BGCs have a captain within it. Since decision 41 SMIPS is no BGC Mining tool, so the report has no SMIPS prediction (T269's first version of this fixture had one per anchor, and the BiG-SCAPE families they joined) |
| trimmed by | `python tests/fixtures/annotation/context_ingest/trim_consolidated_report.py <results>/NC_007199.1 tests/fixtures/annotation/context_ingest BGC_002_NC_007199.1 BGC_007_NC_007199.1 BGC_008_NC_007199.1` (the funsuite package need not be importable; the same input gives the same bytes) |

## What was kept and what was dropped

Every value kept is the one consolidation wrote.

- Three BGCs: `BGC_007_NC_007199.1` (37 genes, the gliotoxin locus: CoreFinder labels both ways, one BiG-SCAPE family
  holding FunBGCeX's `BGC8` and f-BGM's `BGC_1`, f-BGM's NRPS core enzyme `AFUA_6G09660` and an f-BGM prediction with
  none, FunBGCeX's core calls `AFUA_6G09610` (`NRPS`, its `BGC7`), `AFUA_6G09660` (`NRPS`) and `AFUA_6G09770`
  (`chimeric TS`, its `BGC8`), antiSMASH's KnownClusterBlast hit, FunBGCeX's "Similar BGC", the captain `AFUA_6G09300`
  within 100 kb), `BGC_008_NC_007199.1` (27 genes: the metaeuk-predicted captain `tyr1` within 100 kb, no family,
  FunBGCeX's two `NRPS` core calls of its `BGC9`) and `BGC_002_NC_007199.1` (two genes: CoreFinder's own run of the
  cluster only, no family, no MIBiG hit, FunBGCeX's `RiPP PP` core call `AFUA_6G00690`).
- `fungi_bgc_consolidated.json`: the report with those BGCs, its three starfish captains and its metadata (the BiG-SCAPE
  run with the edges that touch them, the CoreFinder run, the tool runs, `captain_max_distance_bp`). Dropped: every gene's
  `domains` and each tool prediction's `metadata.mibig_hits` past the first two; `total_consolidated_bgcs`,
  `tier_summary` and `class_summary` are counted again. An absolute path is made host-free (relative to the tree, or
  `<results>/...`, or `<path>/<its last part>`).
- `proteins.fasta`: the `/translation` of the 66 genes of the three BGCs, from the GenBank consolidation wrote beside the
  report.

The test tree moves the genes to synthetic coordinates in the report and its GenBank alike: the ingest reads no gene
coordinate. The cases the run does not have (a captain that is a gene of a BGC, an icsbgc anchor, a hit of
consolidation's own MIBiG search, a tool the ingest does not know, a source that did not run) are made from this report
inside the tests, and named there as test data.

## Licences

Small analysis results of the tools `docs/third_party_licenses.md` records (antiSMASH, f-BGM, FunBGCeX MIT, CoreFinder,
BiG-SCAPE, starfish AGPL-3.0); the MIBiG accessions, compound names and gene pairings of the KnownClusterBlast hits
are MIBiG 4.0 data (CC BY 4.0, attributed in `docs/third_party_licenses.md` section 4); the FunBGCs entries are the
accessions and metabolite names FunBGCeX's own output writes; the 66 protein sequences are RefSeq's.
