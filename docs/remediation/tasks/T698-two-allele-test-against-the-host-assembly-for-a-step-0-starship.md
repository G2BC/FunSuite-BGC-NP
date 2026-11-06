# T698 · The two-allele test against the host assembly, for a Step 0 Starship whose host was found

**Status:** in progress (2026-11-06: D5 narrowed and built, see Outcome; the host-assembly part is held until the class-level BUSCO sets are installed and the count of
marker-carrying elements is redone)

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
