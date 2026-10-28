# T478 · eggNOG 7's COG 'S' means "no COG assigned", not "Function unknown", and informs no level

**Status:** done (branch `t478-eggnog-cog-s-no-cog-assigned`, off `origin/t477-merops-non-peptidase-homologues` (PR #355), this commit; unit tier 6,344 passed and 1 failed (`test_server.py` concurrent opens, a socket `OSError` under host load: it passes alone, on the branch and on the base), ruff 0, 6 source mutants caught, Af293 `GCF_000002655.1` re-annotated from its caches with eggNOG-mapper not run, base against branch; not verified: the web (no UI change), `snakemake -n` (no workflow file touched), a real eggNOG-mapper run (none needed: the rows are re-read from the kept files; the standalone `funsuite eggnog` and the integration tests were not run))

**Feature:** BGC Annotate · `eggnog_mapper` (T271) · annotation pack 2026-10-28, lane Bugs, position 2

Python · effort S · depends on: none · spec §18 item 9 · comparison row A06

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, the spec sections it names and the files under
**Files**. Board protocol as for every card: one task = one branch = one commit in its own worktree; never touch the main checkout,
`~/funsuite-demo/`, `third_party/` or port 8080; no download or configuration at run time (`funsuite setup` does all of it); a missing
binary, package, weight or database is a loud pre-flight failure, never a silent fallback; an upstream value carries
`method: upstream:<tool>@<version>`, a FunSuite rule `method: funsuite-heuristic:<name>`; every number lives in
`TOOL_DEFAULTS["bgc_annotate"]` or `annotation_policies.yaml`, and a change bumps the policy version; reports written before the
card load unchanged; a card lists about ten files, and if the work grows beyond that, split it; set this file's `**Status:**` line.

## Decided (the user, 2026-10-28; board decision 58)

- **U1** The improvement package WP1–WP9 of the comparison report (`FunSuite_Step2_vs_Redulis_Methods_comparison.md` v3) is accepted.

## Why this card exists

- eggNOG 7 assigns 'S' to every orthologous group without a COG mapping, functional groups included (*R. edulis* §14).
- FunSuite labels it with NCBI's "Function unknown", and the row raises the level: 630 of 997 Af293 genes with a COG row carry it.
- The spec text itself says 'S' only means that eggNOG mapped no COG.

## Evidence (comparison table `FunSuite_Step2_vs_Redulis_comparison_rows.tsv`, Claude Science, 2026-10-28)

Measured on the existing Af293 Step 2 output (`results/GCF_000002655.1/bgc_annotate`, 23 Oct 2026; policies 1.5.1, sha256 equal
to HEAD `6121227e`) and on the *R. edulis* NMJ514 Methods Report v2. Re-check every line number before editing.

- **A06 · COG 'S' semantics in eggNOG 7.** FunSuite today: cog_rows_values keeps eggNOG's 'S' as a cog_category row with from=eggnog_category, but labels it with NCBI's cog-24.fun.tab description, 'Function unknown'. The spec text says the opposite: 'S' says only that eggNOG mapped no COG. cog_category is not in never_informs_level, so the row informs the gene's level at E3.
  Measured: R. edulis §14: letters only for 2,505 genes with a COG id. FunSuite measurement on Af293 output results/GCF_000002655.1/bgc_annotate (23 Oct 2026 03:35; policies 1.5.1, sha256 identical to HEAD; the only later commit to these modules, bfb3132a, is a Python 3.10 compatibility fix): 630 of 997 genes with a COG row carry 'S | Function unknown' from eggNOG's 'S'; 5 more carry 'S' from a real NCBI COG definition. Spec §18 item 9 (chr 6): 112 of 167 genes.
  Code: src/funsuite_bgc_np/bgc_annotate/eggnog.py:118-136; src/funsuite_bgc_np/bgc_annotate/eggnog.py:243-244; src/funsuite_bgc_np/eggnog.py:721-741; docs/bgc_annotate.md:2072-2079; src/funsuite_bgc_np/resources/annotation_policies.yaml:34-45

## Task

1. **Relabel 'S'.** For value 'S' with `from=eggnog_category`, write `feature_label` "no COG assigned (eggNOG 7 'S')" and qualifier `cog_assigned: false`.
2. **No level from it.** Add a `never_informs_level` qualifier rule for that case in `annotation_policies.yaml`.
3. **Keep the real letters.** NCBI-derived letters from a real COG id are unchanged.
4. **Rows version bump through the reading key.** Re-read the kept `.emapper.annotations`; no new search.
5. **Tests.** An 'S' fixture does not raise the level; a COG0439 fixture still gives its NCBI categories.

## Files

`src/funsuite_bgc_np/bgc_annotate/eggnog.py` · `src/funsuite_bgc_np/resources/annotation_policies.yaml` · `src/funsuite_bgc_np/annotation_vocab.yaml` · `tests/test_eggnog_annotator.py` (or the existing eggNOG test file) · `docs/bgc_annotate.md` §18

## Verify

```bash
python -m pytest tests -q -k eggnog
funsuite bgc-annotate <Af293 run dir>
```

## Acceptance

The Outcome reports the Af293 genes whose level changes because their only informing row was COG 'S', and their new levels.

Commit: `fix(bgc-annotate): eggNOG 7 COG 'S' is no COG assigned (T478)`

## Outcome

**What changed.** `cog_rows_values` (`bgc_annotate/eggnog.py`) writes eggNOG 7's `S` (the whole `COG_category` value, `from`
`eggnog_category`) as one row `S` labelled "no COG assigned (eggNOG 7 'S')" with the qualifier `cog_assigned: false`; a COG accession
still gives NCBI's categories (no `cog_assigned` qualifier, a COG whose only category is S keeps "Function unknown") and any other
letters are kept as written. `annotation_policies.yaml` 1.7.0 to **1.8.0**: `never_informs_level` gains `qualifiers`
(`cog_category: {cog_assigned: [false]}`), read by `reconcile.informs_level` and validated when the resources load (a feature
type of the vocabulary, `{qualifier: [values]}`). The summary gains `genes_no_cog_assigned` and the run log says how many of the
genes with a COG row are the no-COG `S`. The vocabulary is untouched (no new feature type, qualifier or version).

**The rows version, through the reading key.** `eggnog_mapper` had none: `rows_version` was in the cache key, so a bump (2 to 3)
would have searched every protein again (DIAMOND against the 23 GB eggNOG database, about 40 minutes for Af293's 1,065 BGC
proteins). It now has T399's `dbcan` shape, small because the rows were already made from the chunk's kept files alone: `rows_version`
moves from `parameters` to `reading_parameters` (with the vocabulary version), `eggnog.read_run` is split out of `run_emapper` and
`EggnogMapper.reread` makes the rows from a chunk's `emapper.emapper.annotations`, `.seed_orthologs` and `.dropped`. A tree written
with rows version 2 is recognised by the runner from its manifest (the old parameters minus the reading ones give this run's cache
key) and re-read; a chunk whose raw files are gone runs again. Docs: `docs/bgc_annotate.md` (4.1 table, 5 rule 3, 6.2 card T478,
the reading-key paragraph, 18 items 5, 7 and 9, the reconciliation item 1), `docs/data_dictionary.md` (the summary key, the feature
type row), `CLAUDE.md`.

**Acceptance, Af293** (`results/GCF_000002655.1` of 2026-10-23, cloned with `cp -c -R`, 1,066 genes; base `bf954028` (T477) against
the branch on a copy of the base run's tree, the same 12 annotators, `reference_homology` left out of both (the host's refhits is
builder 1); an in-process guard made every annotator but `merops`, `p450`, `antismash_harvest` and `context_ingest` raise if it tried
to search, so InterProScan, eggNOG-mapper, dbCAN, CUPP, DeepLoc and the others could not run; base 36 s, branch 32 s):

- the branch logs "1 cached chunk(s) of this tool run were read by another reading (a cache stored before its reading key): re-read
  from their raw files, eggNOG-mapper not run"; a second branch run reuses the chunk and writes the same evidence bytes;
- 997 genes have a `cog_category` row (the card's count), **630 of them the no-COG `S`**, 5 an `S` of a real COG (unchanged);
  the eggNOG evidence table differs in exactly those 630 rows; every other annotator's table is byte-identical;
- **no gene's level changes** (E2 29, E3 999, E5 38 before and after; no role, class, flag or conflict changes either): none of the 630
  had the `S` as its only informing row, since each also has `orthology_og` rows at E3. What changes is the text and the citation:
  630 summaries count one informative row fewer (for AFUA_1G00890 "8 support item(s) in 9 informative row(s)" became "7 ... in 8"),
  and 185 genes cite their orthology rows in `evidence_ids` where they cited the `S` row (the first row of the annotator at the level).
  The card's expected level changes do not occur on Af293; the rule matters for a gene whose only eggNOG row is the `S` (none here)
  and for the report's honesty about what the row says.

**Verify.** `python -m pytest -m "not integration" -q`, `ruff check src workflow tests` (0). New tests: `tests/test_annotation_eggnog.py`
(the `S` row and its label and qualifier, NCBI rows unchanged, `cog_rows_values` over its cases, the summary count, `TestTheReadingKey`
with the cache of an earlier run re-read and relabelled, a chunk without files, `read_run`) and `tests/test_annotation_reconcile.py`
(`TestEggnogNoCogAssigned`: an `S`-only gene is E5 unknown, a real COG's row still E3, no change beside other evidence, the
policy's shape, a mutant of the rule, four malformed rules refused). Six source mutants (rows version back in the cache key, no
reading parameters, no `cog_assigned`, the old label, the policy value flipped, the summary count off) each fail a test.

```bash
funsuite bgc-annotate results/GCF_000002655.1 --annotators antismash_harvest,interproscan_ingest,context_ingest,eggnog_mapper,dbcan,merops,tcdb,localization,transcription_factors,catalytic_integrity,p450 --cpus 4
```
