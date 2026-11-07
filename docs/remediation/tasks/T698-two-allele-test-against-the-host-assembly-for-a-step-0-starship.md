# T698 · The two-allele test against the host assembly, for a Step 0 Starship whose host was found

**Status:** parked (2026-11-07, the user: "T698 park", board decision 83; the narrowed D5 is built and merged (PR #495); the recount on the 368-Starship batch is recorded below: 234 assessed, 134 carriers, 29 of them on a placed host with a genome package; the host-assembly part is not built and reopens only on the user's go; the whole-sequence BGC stays a BGC, the user's answer of 2026-11-07)
marker-carrying elements is redone; 2026-11-07: the count is redone on the 368-Starship batch, see "Recount on the 368-Starship batch (2026-11-07)" in Outcome: 234 assessed, 134
carriers, 29 of them on a placed host whose genome package was fetched; the user decides whether the host-assembly part is built or parked; the user's answer of 2026-11-07: the whole-sequence BGC stays a BGC, so every gene of a Step 0 Starship counts as a BGC gene)

**Feature:** BGC Annotate (Step 2) · resistance submodule · `self_resistance` (T692) extended

The user's answer to T689 D5 (2026-11-04): on a single-sequence Step 0 input the two-allele test is not assessable (undefined, never
negative), and a separate card plans the test against the host assembly. This is that card.

## Why this card exists

T692's test asks for a copy of a conserved single-copy gene inside a BGC **and** a second copy outside every BGC in the same assembly. A
Step 0 input is one Starship element, so the second copy is not in the input (`claude_science_pack_2026-11-04/evidence/resistance_review.md`
§5.7). For the curated-Starship batch, R2 then says nothing on any of the 368 elements. Step 0 already looks for the host assembly that carries
the element (T564: `host_models`, `gene_prediction/ncbi_fetch.py`, the one decided run-time download exception, user 2026-10-29), so the host
proteome can, where it was found, stand in as "the rest of the assembly".

## What changes, and what must be decided in the card

1. **The unit of analysis changes.** A candidate then means "a BGC gene of this element whose conserved family has another copy in the host
   genome outside the element". The row says so (`allele_source: host_assembly`, the assembly accession, how the element was placed on it)
   and is never worded as the single-assembly test.
2. **The element's own copy must be excluded** from the host's proteome by the placement coordinates (the element is part of the host
   assembly), or every gene would find itself.
3. **Where the host proteome comes from.** Step 0's retrieval keeps the host's annotation in `FUNSUITE_NCBI_CACHE_DIR`; check whether it holds
   the proteins (the genome package) or only windows, and whether fetching the host proteome stays inside the decided exception. If it does
   not, ask the user before any new run-time download.
4. **Only when the host was placed.** A Starship with no sequenced host (T653), a lookup that failed or an `--offline` run stays
   `not_assessable` with the reason, exactly as T692 records today.
5. The host's own annotation is identity data from another assembly: read only its protein sequences (decision 34's rule for input
   annotation applies), never its product names or functions.
6. Level: E3 like T692's row, flagged as a host-assembly allele; calibrated with T696.

## Files

`src/funsuite_bgc_np/bgc_annotate/self_resistance.py`, `src/funsuite_bgc_np/gene_prediction/ncbi_fetch.py` (read only, unless item 3 needs
more), `docs/bgc_annotate.md`, `tests/test_annotation_self_resistance.py`.

## Decided

2026-11-06, the user ("follow recommendations"): build it with these three additions, starting with a count of the hosts (done, below).

1. **The host proteome is kept in the results tree.** Step 0 writes the host's proteins, minus the element's own copy, with their coordinates and the genome package's sha256, into
   `gene_prediction/` (layout 2: `b_step0_gene_prediction/`), and BGC Annotate reads that file. It never reads `FUNSUITE_NCBI_CACHE_DIR`, which can be cleared and does not move with the tree.
   Item 3 is answered: the genome package Step 0 already fetches holds `GENOME_FASTA`, `GENOME_GFF` and `PROT_FASTA` (`ncbi_fetch.PACKAGE_ANNOTATION_TYPES`), so no new download is needed and
   the run stays inside the decided exception.
2. **Other copies of the element in the host are not a second allele.** A host often carries several copies of a Starship, and a conserved gene of the cargo would find its "second copy" in
   another copy of the same element: element duplication, not a resistance allele. A host copy that lies inside another copy of the element (the placement's `alternate_placements`, and a
   neighbourhood test for diverged copies that a 0.99 full-length placement does not find) is excluded or flagged, never counted. On the 58 placed hosts below `alternate_placements` is empty
   every time, so the neighbourhood test is the one that matters; its rule and numbers are recorded constants, provisional until T696.
3. **Only a placed host with an annotation is assessable.** Every other element stays `not_assessable` with the recorded reason, as T692 writes it today. The host search is cached per host
   assembly (one host carries 18 of the elements below).

## Measured (2026-11-06)

**Hosts.** On the 138 Step 0 reports of the Mac batch (`~/funsuite-batch/starbase-curated/results/*/b_step0_gene_prediction/gene_prediction.json`; the EBC run was not reachable):
`host_models.status` `used` 58, `placement_failed` 72, `no_annotation` 4, `no_host` 3, `unavailable` 1. Of the 58, **48 fetched the genome package** (placement route `assembly`); 10 were
placed by the `contig` or `coordinates` route and fetched only a region GenBank, so the host's proteome is not on disk for them. The 58 are on 28 distinct host assemblies (one carries 18
elements). The genome packages (about 14 MB each) are in the NCBI cache only; the results tree keeps the minimap2 PAF files and the placed input.

**Markers on the elements.** The 1,124 Step 0 proteins of those 48 elements were searched with `self_resistance.search_proteome` and `assigned_matches` against `fungi_odb12.2`
(the one dataset installed in the main checkout then, not the dataset each element's lineage selects; the class sets hold 2 to 4 times as many markers with their own cutoffs, so the count can move either way: see the live check in the Outcome): 1.8 s at 3 CPUs. **3 of the 48 elements carry any marker**
(SSB000013.1: 1934212at4751 complete; SSB002305.1: 1828112at4751 very large; SSB002316.1: 1920572at4751 very large). Script:
`scratchpad/t698/markers_on_elements.py` of session 55fafc4d (not kept in the repository).

### The narrowing of D5 (2026-11-06, the user: "follow recommendation: narrow D5 ... hold the host-assembly part of T698 until setup has installed the other marker sets, then redo the count")

On a Step 0 element whose BGC genes carry no marker copy the test cannot fire, with or without the host (the second copy is never asked for). T692 recorded every Step 0 input
`not_assessable: single_sequence_input` because decision 79 (T689 D5) made every single-sequence input undefined. **D5 is narrowed to the elements whose BGC genes carry a
marker copy:** every other element is `assessed` with no candidate, as a genome input with no marker in a BGC is. The host-assembly test (items 1-3 above) then serves only the
elements that carry one, and is **held** until `funsuite setup` has installed the class-level BUSCO sets and the count above is made again with the dataset each element's
lineage selects.

## Outcome

**The narrowing of D5 is built** (branch `t698-step0-element-without-a-marker-is-assessed`, 2026-11-06):

- `bgc_annotate/self_resistance.py`: a Step 0 input is searched like a genome (lineage dataset, taxonomy, the element's proteome from the consolidated GenBank). `_calls` decides from the kept hits;
  with no call (no gene of a BGC carries a marker copy) the run is `done`, no row, summary `status: assessed` with `single_sequence_rule` and `single_sequence_note`; with a call no row is
  written and `finish` returns the tool run `not_requested` with `not_assessable: single_sequence_input: <the new sentence>` and the summary `status: not_assessable` with `marker_carriers`,
  the lineage, the dataset, the proteome and the search. `SINGLE_SEQUENCE_RULE` is in a Step 0 input's reading key only, so a genome's cache and reading key are unchanged.
  `SelfResistance.required_tools_for` is gone: a Step 0 run verifies `busco_lineages` and `taxdump` like a genome's (T701's exemption undone; the generic
  `Annotator.required_tools_for(input_from_step)` and `tools_left_out_for_input` stay, and no annotator leaves a tool out today).
- Unchanged by design: T694's block (`resistance_block.run_state` reads the tool run, so `not_assessable` reaches the genes, the BGC blocks, the exports, the final output and the web
  through the code `single_sequence_input` as before), the web's words for that code, the genome rule and its `rule_version` "1".
- Tests (`tests/test_annotation_self_resistance.py`, 40): an element carrying a marker copy is not assessable after a search (`marker_carriers`, the run and reconciliation's
  `not_assessable`), one with none is assessed (BGC block `assessed`, 0 candidates), a genome's summary and cache manifest carry nothing of the Step 0 rule, and the pre-flight asks the
  same tools for both inputs on the shared function and the CLI; the web job (`tests/test_server_gene_prediction.py`) and the Snakemake `onstart` gate (`tests/test_workflow_patterns.py`) verify
  `busco_lineages` for a Step 0 run as for a genome. `web/src/tests/resistanceRender.test.mjs` pins the About page's new sentence. Gates: the unit and heuristic tiers (12,436 tests), ruff, the
  frontend tests (2,866, 0 failed) and the web build.
- Docs: `docs/bgc_annotate.md` §33 (D5 summary, §33.7, §33.9, §33.10), `docs/data_dictionary.md`, `docs/linux_host.md` (the batch host now needs the BUSCO datasets), `README.md`,
  `CLAUDE.md`, `CHANGELOG.md`, the About page.
- **Live check** (2026-11-06, the real annotator alone on copies of three Mac-batch trees, `run_bgc_annotate` with `SelfResistance()` and no pre-flight, the BUSCO root a scratch combination of the
  T691 class sets and this host's `fungi_odb12.2` / `basidiomycota_odb12.2`, the pinned taxdump, 3 CPUs, about 4 s each): **SSB001935.1** (`eurotiomycetes_odb12.2`, 34 proteins) assessed, 0
  candidates; **SSB002305.1** (`sordariomycetes_odb12.2`, 15 proteins) not assessable, `marker_carriers` `SSB002305.1_g00090` / `369266at147550` (very large) in `BGC_001_SSB002305.1`, the BGC
  block `not_assessable`; **SSB000013.1** (`dothideomycetes_odb12.2`, 32 proteins) assessed, 0 candidates, although it carries a `fungi_odb12.2` marker: the count of the measurement above is
  not a lower bound, and is to be redone with each element's own dataset before the host-assembly part.
- Noticed, not changed: reconciliation's branch for a gene with no evidence row of any annotator (`reconcile.py`, `call is None`) writes no `self_resistance` block, so in a run where
  only `self_resistance` ran a gene of a not-assessable BGC has no `not_assessable_reason` (the BGC's block has it). It is the same on `main` and does not arise in a real run, where other
  annotators write rows for every gene.

### Recount on the 368-Starship batch (2026-11-07)

A measurement, no code change. **Input:** the EBC batch of FunSuite v0.2.0 (commit `b2695045`), all 368 curated Starships `completed`, copied to this Mac read-only
(`~/funsuite-batch/starbase-curated-ebc-v0.2/results/<SSB id>/`, layout 2). **Method:** for each element the annotator's own functions, in process, on the tree's files only
(`runner.load_scope(locate(tree, BGC_MINING_REPORT))` for the BGCs and the sample taxon; `TaxonResolver.sample` + `busco_lineages.select_lineage_for_taxid` for the element's own
dataset; `self_resistance.read_proteome` of `bgc_mining.gbk`; `search_proteome` of that dataset's profiles at BUSCO's cutoffs, pyhmmer, 2 CPUs; `assigned_matches`; `decide` with
the consolidated BGCs' genes as membership). An element is a **carrier** when `decide` returns any call, which is when `self_resistance` writes `not_assessable:
single_sequence_input` (T698's narrowed D5); otherwise it is **assessed** with no candidate. The host state is read from `gene_prediction.json` `host_models` (`status`,
`placement.route`, and whether a `genome_package` fetch is recorded: the host's proteome was retrieved, in the NCBI cache of the EBC host, not in the results tree). The BUSCO
datasets are the eight installed in the main checkout, the taxonomy the pinned taxdump. 1,012 s in all (2.75 s an element), at most 1.6 GB resident. The per-element table is
`docs/remediation/tasks/T698-recount-2026-11-07.tsv` (368 rows; columns: `sample`, `length_bp`, `dataset`, `proteins`, `whole_sequence_bgc`, `state`, `marker_genes_in_bgcs`,
`markers`, `host_status`, `host_route`, `host_assembly`, `host_package`; `host_assembly` is what the report records, a candidate when the host was not placed).

**Totals.** 368 elements: **234 assessed (63.6 %), 134 carriers (36.4 %)**, 0 errors, 0 with no BGC. The 134 carry 284 marker genes in BGCs (1 gene in 72 elements, 2 in 27, 3 in
13, 4 in 10, 5-8 in 11, 12 in 1; 195 complete, 89 very large); all 284 are co-locations, none is a candidate (no marker has a counted copy outside a BGC in any element).
The share of carriers rises with the element: 0 of 25 under 30 kb, 19 of 75 at 30-60 kb, 29 of 117 at 60-100 kb, 36 of 72 at 100-200 kb, 50 of 79 from 200 kb up.

**Dataset each element selects** (all 368): `eurotiomycetes_odb12.2` 185, `sordariomycetes_odb12.2` 155, `dothideomycetes_odb12.2` 20, `ascomycota_odb12.2` 3, `leotiomycetes_odb12.2` 1 and the
kingdom fallback `fungi_odb12.2` 4 (their Starbase organism is "." and has no NCBI name: `fallback_lineage_not_resolved`; all four assessed). No element selects
`basidiomycota_odb12.2` or `agaricales_odb12.2`. **Carriers by dataset:** sordariomycetes 71 of 155, eurotiomycetes 49 of 185, dothideomycetes 12 of 20, ascomycota 1 of 3,
leotiomycetes 1 of 1, fungi 0 of 4.

**Where the carrying BGC is.** 344 of the 368 elements have the whole-sequence BGC (T589: no detector called a BGC, so the one BGC spans the record and holds every gene), and
24 have a BGC a detector called. The carriers are **129 on a whole-sequence BGC and 5 on a detector-called BGC** (SSB000190.1, SSB0005217.1, SSB000598.1, SSB000637.1,
SSB001649.1); of the 234 assessed, 215 are whole-sequence and 19 detector-called. So for 129 of the 134 carriers a "gene of a BGC" is any gene of an element that no tool
called a cluster.

**Host state, all 368 elements** (`host_models.status`): `placement_failed` 206 (the genome package was fetched and the element did not place on the assembly at identity
>= 0.99), `used` 131 (99 by the `assembly` route, all with a genome package; 17 `contig` and 15 `coordinates`, which fetched a region GenBank only), `unavailable` 17 (NCBI answered
HTTP 500 or no answer after 4 attempts; a transient failure of the EBC run), `no_annotation` 11, `no_host` 3.

**Carriers (134) by host state:**

| host state | carriers | of which the genome package was fetched |
|---|---|---|
| `used`, `assembly` route (placed on the assembly) | 29 | 29 |
| `used`, `contig` route (placed on a contig, region GenBank only) | 2 (SSB000190.1, SSB000551.1) | 0 |
| `used`, `coordinates` route (region GenBank only) | 3 (SSB0005232.1, SSB0005234.1, SSB0005261.1) | 0 |
| `placement_failed` | 80 | 80 (the element is not on the package) |
| `unavailable` (NCBI request failed) | 11 | 1 |
| `no_annotation` (NCBI records none for the assembly) | 9 | 0 |
| `no_host` | 0 | 0 |

**The carriers whose host package is on disk and whose element was placed (the ones the host-assembly part could test): 29 elements, 67 marker genes, 19 host assemblies.**
`alternate_placements` is 0 for all 29; the host annotation is GenBank's for 25 and RefSeq's for 4; the host was found by organism name for 20 and by DBLINK for 9.

| host assembly | elements (carriers) |
|---|---|
| GCA_051938685.1 (*Gaeumannomyces tritici*) | SSB002304.1, SSB002305.1, SSB002306.1, SSB002307.1, SSB002308.1, SSB002310.1 |
| GCA_051938625.1 (*G. tritici*) | SSB002312.1, SSB002313.1, SSB002315.1, SSB002316.1, SSB002319.1 |
| GCA_040142865.1 (*Aspergillus fumigatus*) | SSB000643.1, SSB000644.1 |
| one element each | SSB000068.1 (GCA_001890685.1), SSB000075.1 (GCA_016952355.1), SSB000115.1 (GCA_055697485.1), SSB000145.1 (GCA_001675295.1), SSB000179.1 (GCF_000184455.2), SSB000318.1 (GCF_000003125.1), SSB000323.1 (GCF_000359705.1), SSB000390.1 (GCA_028858655.1), SSB000405.1 (GCA_023141145.1), SSB000432.1 (GCA_013138035.1), SSB000514.1 (GCA_028564845.1), SSB000524.1 (GCA_023141115.1), SSB0005242.1 (GCF_000002495.2), SSB0005295.1 (GCA_020726535.1), SSB000637.1 (GCA_028828895.1), SSB001649.1 (GCA_040142845.1) |

Of the 29, **SSB000637.1 and SSB001649.1 carry the marker copy on a detector-called BGC** and 27 on a whole-sequence BGC. Eleven of the 29 are Starships of two *G. tritici*
assemblies (the decided item 2, other copies of the element or of a sibling element in the host, applies to them first). This Mac's NCBI cache
(`~/.cache/funsuite/ncbi/datasets/package/`) holds the genome package of 7 of the 19 hosts (GCA_023141115.1, GCA_028828895.1, GCA_051938625.1, GCA_051938685.1, GCA_055697485.1,
GCF_000002495.2, GCF_000003125.1), which cover 16 of the 29 elements; the other 12 hosts' packages are in the EBC host's cache.

**Comparison with the Mac count (138 trees).** The 138 elements of the Mac batch are among the 368, and on them this recount **reproduces the Mac count exactly**: 112 assessed, 26
carriers, 5 with a placed host and a package (SSB000318.1, SSB002305.1, SSB002310.1, SSB002316.1, SSB002319.1), the 26 carriers split 17 `placement_failed`, 5 `used` with a package, 3
`no_annotation`, 1 `used` without one (`contig`). The EBC trees agree with the Mac trees on those 138 for the state of every element, the genes and markers of every carrier, the
dataset and the proteome size; the only difference is the host state of SSB000004.1 (`used` on the Mac, `unavailable` on EBC after an NCBI HTTP 500; assessed either way). The other
230 elements are 122 assessed and **108 carriers (47 %)**, 24 of them on a placed host with a package; the Mac batch had run the 138 shortest elements (7.7-76.0 kb, median 24.5 proteins;
the other 230 are 76.1-697.9 kb, median 66.5 proteins), so the carrier share is 19 % there and 36 % overall. The earlier measurement against `fungi_odb12.2` alone (3 of 48 elements with a package) is superseded: the element-by-element
dataset count on the same Mac trees is the 26 above.

**Numbers that bear on the host-assembly part** (no recommendation; the user decides to build or park):
- It could test **29 of the 134 carriers (22 %), that is 8 % of the 368 elements**, on 19 host assemblies (7 in this Mac's cache). 105 carriers cannot be tested under the decided
  rule "only a placed host with an annotation": 80 do not place on their assembly, 9 have no annotation, 11 hit an NCBI failure (a re-run could move some of them), 5 are placed
  without a genome package (2 `contig`, 3 `coordinates`: their proteome would need a different retrieval).
- 129 of the 134 carriers, and 27 of the 29 testable ones, are genes of a whole-sequence BGC that no detector called; only 5 (2 testable) are on a BGC a tool predicted.
- Without the host part the test already gives a result for every element: 234 `assessed` (no candidate), 134 `not_assessable`.
- Not measured here: how many of the 67 marker genes have another copy in their host. A BUSCO marker is a conserved single-copy gene of the lineage, so its core copy is expected
  in the host genome whatever the element carries; the host part would have to separate that expectation from a duplicated allele, which T696's calibration would measure.

**The user's answer (2026-11-07).** Asked whether the two-allele test should count the whole-sequence BGC (the one BGC of a Step 0 Starship no
detector called, T589) as a BGC at all, given that it holds 129 of the 134 carriers, the user answered: "every gene of the Starship counts as a
BGC gene". The rule stays as built: no change to `self_resistance`, its reading key or `rule_version`, and an element whose genes carry a marker
copy stays `not_assessable: single_sequence_input`. Whether the host-assembly part is built or parked is still open.

**Parked (2026-11-07).** The user parked the host-assembly part after the recount ("T698 park"). Nothing in the code changes: a Step 0 element whose BGC genes carry a marker copy stays `not_assessable: single_sequence_input`.
