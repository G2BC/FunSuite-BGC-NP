# T792 · BGC Annotate: the GO terms of the genes, counted by GO slim and tested for over-representation

**Status:** done (t792-go-term-summary-and-over-representation, the branch's last commit; unit tier 14,466 passed in one backgrounded run of 42 minutes, whose 9 failures all pass when run in the foreground (407 passed): two Ctrl-C tests of `test_starbase_batch` (they fail only in a backgrounded run), four `test_funvfpred_retrain` tests whose stand-in `diamond makedb` hit the 10-minute limit in that run (a stall of the backgrounded run, unrelated) and three tests that pinned the job record's thresholds before this card added `go_enrichment`, fixed here; `tests/test_go_summary.py` 31 and the merge test; ruff 0 findings; `npm test` 3,750 tests, 3,732 passed, 0 failed (18 skipped, none new), `goTerms.test.mjs` 41 with 33 mutants; `npm run build`; the live check on the three kept trees below as a replay of `runner._reconcile`, term for term equal to the approved snapshots; not run: a real `funsuite bgc-annotate` of a kept tree (see Outcome) and a browser render, because no page changed)

**Feature:** BGC Annotate · back-end for both dashboards

Python and the data contract · effort M to L · depends on: nothing · spec: `docs/redesign/proposal.md` §6.18 ("GO terms") and decision 17 of §10; `docs/bgc_annotate.md` §18 and §23; rule BA-23 of `docs/features_and_rules.md`

Part of the web redesign: the order, the lanes and the decisions are in [`web_redesign_plan_2026-11-18.md`](../web_redesign_plan_2026-11-18.md).

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, the spec sections named above and the files listed under
**Files**. The approved mock-ups are static pages: open them in a browser, and read `docs/redesign/tools/build_sections.py` where a card
names one of its functions, because that function is the worked example of the tally or the chart.

## Why this card exists

The user asked for a chart of GO terms on both dashboards (2026-11-18: "enrichment GO terms chart would be perfect for both genome and
starship modes", "GO terms from eggnogmapper and interproscan"), and approved the two charts of the mock-ups.

The web cannot build either chart: the dataset holds no GO term, and the evidence endpoint serves a row only when a gene's summary cites it
(18 of the 11,109 GO rows of the *Fusarium avenaceum* example). The web also computes no statistic. So the pipeline computes the summary and
writes it to its report, and the web draws it.

The mock-ups were drawn from a tool of the proposal that does exactly this from the evidence tables on disk:
`docs/redesign/tools/snapshot_go_data.py`. It is the worked example; its outputs `docs/redesign/mockups/data/go_*.json` are the oracles.

## What to do

1. A new pure module `bgc_annotate/go_summary.py` and one call of it in the runner, after reconciliation, on the stamped `go_term` rows of
   the annotators that finished in the run (`eggnog_mapper`, `interproscan_ingest`).
2. **A gene's terms.** The rows whose id the pinned release holds as current (`go_status`), without the rows the over-propagation rules
   tagged (`go_tags`), each by its primary id (`go_primary_id`), with every ancestor by `is_a` and `part_of` (`GoOntology.ancestors`), without
   the three root terms.
3. **The reference set.** The genes of the run's scope that carry at least one such term. On a genome these are genes of the clusters,
   because BGC Annotate annotates no other gene of a genome; on a Gene Prediction input they are the genes of the element. The record says
   which (`reference_set`).
4. **The test.** For a group of genes, each term at least `min_genes` genes of the group carry: the one-sided hypergeometric test (Fisher's
   exact test, upper tail; `scipy.stats.hypergeom.sf`, scipy is already a dependency of the root environment), corrected by Benjamini and
   Hochberg within the group and the aspect (biological process, molecular function, cellular component). The groups: on a genome, the genes
   of the clusters of each consensus class; on a Gene Prediction input, the genes of each detected cluster (never the whole-sequence BGC).
   Every term below `alpha` is kept with its counts and both p-values; `lead` marks, in the order of the p-value, the first term of each line
   of descent (a term that is neither an ancestor nor a descendant of a lead before it).
5. **The GO slim counts.** The genes by term of one slim subset of the same ontology file, in the clusters and outside them.
6. The numbers are one entry of `TOOL_DEFAULTS["bgc_annotate"]` (`go_enrichment`: `alpha` 0.05, `min_genes_genome` 3, `min_genes_sequence` 2,
   `slim_subset` `goslim_yeast`), with no option and no config key, provisional until calibrated.
7. The record: `metadata.reconciliation.go_terms` with `status` (`assessed`, or `not_assessed` with the reason: no GO source finished, the
   ontology is not installed), `method` `funsuite-heuristic:go-over-representation`, `rule_version`, the GO release, the sources read, the
   counts of rows read and left out, `genes`, `annotated_genes`, the parameters as applied, `tests[]` and `slim`. It is derived on every
   run and never cached. **It informs nothing**: no role, class, level, EC, flag, conflict or product reads it, and a test proves it by
   reconciling a tree with and without the block.
8. The merge copies the block into the dataset; the contract in its three places; one reader in the web, `utils/goTerms.ts`, and a scan
   that fails a read of the block elsewhere. No page changes in this card.
9. Docs: a subsection of `docs/bgc_annotate.md`, `docs/data_dictionary.md` §8.O, a new rule in `docs/features_and_rules.md` (the next free
   `BA-` id, its numbers written as `` `bgc_annotate.go_enrichment.alpha = 0.05` `` and so on, which `tests/test_features_and_rules.py` checks),
   `CLAUDE.md`.

**Not built, by decision:** an enrichment of the clusters against the whole genome. It needs GO terms for every gene of a genome, which
BGC Annotate does not produce. A single Starship is compared with nothing outside itself: the user keeps the batch out of a dashboard.

## Files

New `src/funsuite_bgc_np/bgc_annotate/go_summary.py`, `bgc_annotate/runner.py`, `go_ontology.py` (read; a helper for the slim subset if one
is missing), `defaults.py`, `server/pipeline_runner.py`, `consolidation/models.py`, `web/src/types/bgc.ts`, new `web/src/utils/goTerms.ts`, the
docs above, new `tests/test_go_summary.py`, `tests/test_features_and_rules.py` (only if it lists the rule sections), `web/src/tests/dataIngestion.test.mjs`,
new `web/src/tests/goTerms.test.mjs`.

## Tests

Unit tests on an ontology of a dozen terms and a handful of genes, written for the test: propagation to ancestors, the roots left out, a
tagged and a non-current row left out, the minimum of genes, the correction against values computed by hand, `lead`, the slim counts, a
group with no annotated gene, a run with no GO source. A test that the p-values equal `scipy.stats.fisher_exact` on the same tables.

## Done when

On the kept *Fusarium avenaceum* tree: 963 of 1,685 genes carry a term; the significant terms are NRPS 18, PKS 23, Terpene 14,
Isocyanide 4, Alkaloid 1, Other 11, and none for Hybrid PKS-NRPS and RiPP; the record equals `docs/redesign/mockups/data/go_genome_fusarium.json`
term for term. On `SSB002279.1`: 19 of 46 genes, 35 terms tested for its cluster, none significant, and the slim counts of
`go_starship_example.json`. Gene and BGC summaries are unchanged by the block.

## Verify

```bash
python -m pytest -m "not integration" -q
ruff check src workflow tests
npm --prefix web test
npm --prefix web run build
python scripts/local_ci.py --ref <branch>
```

## Outcome

Built on the branch `t791-family-names-in-the-dataset` (9b4f1c0d), branch `t792-go-term-summary-and-over-representation`.

- `bgc_annotate/go_summary.py` (pure) makes `metadata.reconciliation.go_terms` (`GoTermsRecord` and its parts in `consolidation/models.py`, `funsuite-heuristic:go-over-representation`, rule version 1, rule BA-48, data dictionary §8.Q, `docs/bgc_annotate.md` §6.4). `runner._reconcile` writes it after `reconcile()` and `family_names` (`runner._go_terms`: the stamped `go_term` rows of the annotators that finished, by gene, the groups from the scope's BGCs, the pinned ontology); `merge_step_reports` copies it (`pipeline_runner.go_terms_record`). `BgcInput` gains `consensus_class` and `whole_sequence` (in no fingerprint); `GoOntology.subset_terms` is new; the numbers are `TOOL_DEFAULTS["bgc_annotate"]["go_enrichment"]` (`alpha` 0.05, `min_genes_genome` 3, `min_genes_sequence` 2, `slim_subset` `goslim_yeast`, and one number the card did not list, `lowest_listed` 6).
- The web reads the block in `utils/goTerms.ts` alone (`goTerms(metadata)`, `leadTerms`, `groupsWithSignificantTerms`, `slimTerms`, `slimIsSplit`, `GO_NAMESPACE_WORDS`); `frontendGuidelines.test.mjs` fails a read of `go_terms`, `p_adjusted`, `group_genes` ... elsewhere (one appended block); `dataIngestion.test.mjs` compares the seven entities across models.py, bgc.ts and the dictionary. No page changes.
- **Live check (a replay, not a re-run).** As for the card before it, a real `funsuite bgc-annotate` was not made (its pre-flight needs about 25 tools and the container engine). The package's own `runner._reconcile` was run, read-only, on the kept evidence tables and tool runs of the three trees (`tests/fixtures/annotation/go_terms/make_go_terms_fixture.py`; the genome 40 s on one CPU, a Starship a few seconds). The record equals `docs/redesign/mockups/data/go_genome_fusarium.json`, `go_starship_example.json` and `go_starship_typical.json` term for term (group, genes, annotated, terms tested, significant, every listed term with its counts, `p`, `p_adjusted` to 1e-12 and `lead`, the lowest p-values, the rows read and left out, the slim terms in order): *Fusarium avenaceum* 963 of 1,685 genes carry a term and the significant terms are terpene 14, PKS 23, hybrid PKS-NRPS 0, isocyanide 4, NRPS 18, alkaloid 1, RiPP 0 and Other 11 (35 kB); `SSB002279.1` 19 of 46 genes, 35 terms tested for its cluster, none significant, 27 slim terms with the cluster and rest sides of the snapshot (5 kB); `SSB000683.1` 13 of 58 genes, no detected cluster, 36 slim terms. **Gene and BGC summaries are unchanged by the block**: the replay of the base commit (9b4f1c0d) and of this branch give identical `GeneAnnotation` and `BgcAnnotationSummary` lists and the same `reconciliation_version` on the Fusarium genome (1,685 genes, 81 BGCs) and on `SSB002279.1`; the only new thing is the `go_terms` key of the reconciliation record. The server's merge of a copy of the Starship tree, with the block put in its report, serves `metadata.reconciliation.go_terms` equal to it.
- Choices the card left open: `rows` counts each row once for every gene that carries its protein (so `read` equals the `go_term` lines of the two evidence tables, 7,788 + 3,321 = 11,109 on the genome) and splits them into `not_current`, `tagged` and `used`; a gene whose only term is a root carries a term and has none to count (the snapshot's rule: 963); `kind` is `genome` or `starship` (a Gene Prediction input), as the snapshots say; a run whose sources finished and found no term is `assessed` with no annotated gene, and a run with no GO source or an unreadable ontology (or a release with no term in the slim) is `not_assessed` with its reason; a group with no term below `alpha` keeps its `lowest_listed` lowest p-values in `lowest` (the snapshot's `lowest`, for a result of none to be seen with its numbers). **One difference from the snapshots:** the slim of a GENOME counts a gene of a detected cluster as `cluster` (every annotated gene of a genome is in a cluster, so `rest` is 0); the snapshot put them all in `rest` because its script only sets the cluster side for a Starship. The totals per term are equal, and the Starship slims are equal side by side.
- Two older scans of `frontendGuidelines.test.mjs` collide with the words of the block and were left alone: T261's removed-field list bans the word `go_terms` (a GeneFeature field) and T451's scan bans `.reference_set` (BiG-SCAPE's key) outside their helpers, so `utils/goTerms.ts` reads the two keys by destructuring (`const { go_terms: block } = ...`), with a comment. Editing those two scans to name the object they guard would be the cleaner fix and was not made, to keep this branch's edit of that file to one appended block.
- A fault the unit tier found and the card fixed: the job record's `thresholds` is the whole `TOOL_DEFAULTS["bgc_annotate"]`, so the new key needed its dotted names in the data dictionary row (`test_the_data_dictionary_documents_every_key_of_the_record`) and in the three expected dicts (`tests/test_pipeline_runner.py` twice, `tests/test_annotation_tf.py`).
- **To give a kept tree the block**, run BGC Annotate on it again (served from the annotators' caches): `funsuite bgc-annotate results/GCA_012959155.1`. **To see what it will write without a run** (read-only, about 1 minute, 2 GB): `FUNSUITE_GO_DIR=<checkout>/third_party/go FUNSUITE_ENZYME_DIR=<checkout>/third_party/enzyme PYTHONPATH=src python tests/fixtures/annotation/go_terms/make_go_terms_fixture.py /tmp/go_terms.json fusarium=results/GCA_012959155.1`.
