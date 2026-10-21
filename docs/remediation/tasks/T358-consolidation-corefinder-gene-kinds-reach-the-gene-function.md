# T358 · Consolidation: CoreFinder's tailoring, transport and regulatory kinds reach the gene's `function`

**Status:** done (t358-corefinder-kinds-reach-the-gene-function, this commit; option A: one rule, `merger.gene_kind_after_label`, writes `function` on both CoreFinder routes; pytest 5053 passed / 0 failed, ruff 0, web 1075 pass / 0 fail / 18 skipped, build ok; live A/B of `funsuite consolidate --run-corefinder` on copies of NC_007199.1 and GCF_000219625.1 (2 and 21 genes change `function`, nothing else); GCF_000585535.1 not re-measured (stopped for the usage quota); no web render, the web is unchanged)

**Feature:** BGC Mining (Step 1) / the BGC Mining role (T353)

Backend · effort S · depends on: T353 · spec: decision 34 and 38 (the BGC Mining role is the BGC Mining tools' own call),
`docs/data_dictionary.md` §3 (`GeneFeature.function`)

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md` and the files listed under **Files**.

## Decided (the user, 2026-10-21, decision 42)

Decision-sheet item T358: **option A, "Write function the same way on both routes"** (the card's recommendation: one rule
shared by the merger and `integrate_corefinder_results`). `function` stays the BGC Mining tools' own kinds; BGC Annotate's
evidence is not imported into it (the web role that combines the evidence sources, sheet item C353, is a separate card).

## Why this card exists (found by T353 on 2026-10-21, not changed there)

T353 made the web's BGC Mining role (gene table, gene panel, MIBiG Synteny tab, the track's BGC Mining colouring) read only what
the BGC Mining tools record: `GeneFeature.is_core`, then the gene kind in `GeneFeature.function` (antiSMASH's vocabulary:
`biosynthetic`, `biosynthetic-additional`, `transport`, `regulatory`, `other`), never the input's `product`. The consolidation
writes CoreFinder's labels into `function` by two routes, and they disagree:

1. **The merger** (`consolidation/merger.py`, `_consolidate_genes`), for a CoreFinder summary given as a prediction's
   `gene_annotations` (`parsers/corefinder.py`): a core gene becomes `biosynthetic`, a tailoring gene `biosynthetic-additional`,
   a `transport` or `regulatory` gene that kind.
2. **The in-consolidation run** (`funsuite consolidate --run-corefinder`, `ConsolidationEngine.integrate_corefinder_results`,
   `consolidation/etl.py` ~1559-1571): a core gene gets `is_core` and `function = "biosynthetic"`, but a tailoring gene gets only
   `is_tailoring = True` and `annotations.corefinder_role`, and any other kind only `annotations.corefinder_function`; `function`
   keeps what it had (`other` for a gene no other tool labelled).

So a gene CoreFinder calls tailoring, transport or regulatory through route 2 has `function` `other`, the BGC Mining role
"Unknown", and the GFF3 export (`function=other`, `etl.py` ~429) says the same. Measured with `jq` on the host's reports
(read only): `results/GCF_000585535.1` 53 genes `is_tailoring` with `function` `other` and 8 with
`annotations.corefinder_function` `transport`; `results/GCF_000219625.1` 13 tailoring, 3 transport and 1 regulatory, plus 2 genes
antiSMASH calls `regulatory` that CoreFinder calls tailoring (`function` stays `regulatory`); T281's `NC_007199.1` tree 1
transport; `NC_007198.1` and `Rickiella_edulis` (no CoreFinder) none.

## Task

Decide, then do:

- **A (recommended):** route 2 writes `function` as route 1 does (`biosynthetic-additional` for a tailoring gene that is not a
  core gene, the CoreFinder kind for `transport` / `regulatory`), keeping `is_tailoring` and `annotations`; one place states the
  rule for both routes (a helper the merger and `integrate_corefinder_results` share), with the order the merger uses (core first,
  then a later tool's kind replaces an earlier one, `other` replaces nothing). Reports change: the genes above move from `other`
  to their CoreFinder kind in the JSON, TSV/GFF3 exports and the web's BGC Mining role. Old reports need not load (decision 30).
- **B:** leave the backend and have the web's `getGeneRoleColor` also read `is_tailoring` and `annotations.corefinder_function`
  when `function` is `other` (a second place that merges the tools' labels, and the exports keep `other`).
- **C:** leave both: the role stays the consolidation's `function` as written.

Then update `docs/data_dictionary.md` §3 (`function`, `is_tailoring`, `annotations`), `docs/bgc_mining.md` (§7 gene table item 3,
which names this card) and the `function` vocabulary test of T353 in `web/src/tests/frontendGuidelines.test.mjs` (it reads the
values `merger.py` and `etl.py` write), add a unit test on a synthetic report for both routes, and re-measure the counts above.

Files: `src/funsuite_bgc_np/consolidation/etl.py`, `src/funsuite_bgc_np/consolidation/merger.py`, `tests/` (consolidation),
`docs/data_dictionary.md`, `docs/bgc_mining.md`, `web/src/tests/frontendGuidelines.test.mjs`.

Commit: `fix(consolidation): CoreFinder's in-consolidation gene kinds reach the gene's function`

## Outcome

- `consolidation/merger.py`: `gene_kind_after_label(function, is_core, *, label_is_core, label_is_tailoring, label_kind)` and
  the kinds `CORE_GENE_KIND`, `TAILORING_GENE_KIND`, `NO_GENE_KIND`, `CARRIED_GENE_KINDS`: the merger's rule, unchanged
  (a core call makes the gene core and `biosynthetic`; a core gene keeps it; otherwise a tailoring call gives
  `biosynthetic-additional` and a `transport` / `regulatory` label that kind, replacing an earlier tool's; `other` changes nothing).
  The merger's core-gene loop and its `gene_annotations` loop call it (route 1 byte-identical in behaviour).
- `consolidation/etl.py` `integrate_corefinder_results` (route 2) calls the same rule for every gene CoreFinder names, after
  recording `is_tailoring` and `annotations` as before.
- Tests: `tests/test_consolidation.py` `TestCoreFinderGeneKindsReachTheGeneFunction` (the rule's table of 12 cases; one synthetic
  region read both ways, the merger from `corefinder/` and `integrate_corefinder_results` after the merge, give the same
  `(is_core, function)` for 9 genes, the same `is_tailoring` / `annotations`, and the GFF3 `function=`; a gene CoreFinder does not
  name keeps its kind); two of them fail on the base code. `frontendGuidelines.test.mjs`: T353's vocabulary test now reads the
  rule (its constants and returns), fails any other write of `function` in `merger.py` / `etl.py` and checks both routes call it,
  with 6 mutants; it fails on the base sources.
- Docs: `docs/data_dictionary.md` §3 (`function`, `is_tailoring`: set by the in-consolidation run only, `annotations`),
  `docs/bgc_mining.md` §2.3 (new bullet, measured numbers) and §7 gene table item 3.
- Live A/B (2026-10-21; base `cdf4b37d` from `git archive`, branch from the worktree, the module path asserted; APFS clones of
  the host samples, the originals read only; CoreFinder had to run once per sample because the cluster files changed since the
  host's runs, the branch reused it): NC_007199.1 (T269's tree) 2 of 177 genes change (`other` to `biosynthetic-additional`
  AFUA_6G07240, to `transport` AFUA_6G06730); web BGC Mining role Unknown 122 to 120, Tailoring 37 to 38, Transport 6 to 7.
  GCF_000219625.1 (48 BGCs with today's code, 66 in the host's report) 21 of 751: 15 `other` to `biosynthetic-additional`, 3 to
  `transport`, 1 to `regulatory`, and 2 genes antiSMASH calls `regulatory` and CoreFinder tailoring (MYCGRDRAFT_98957,
  MYCGRDRAFT_42966) to `biosynthetic-additional` (the rule's "later kind replaces", which the card's option A states; their
  antiSMASH label stays in `origins`); role Unknown 541 to 522, Tailoring 97 to 114, Transport 40 to 43, Regulator 6 to 5. Every
  other JSON field equal (but `metadata.corefinder.reused` / `reused_from` and `metadata.bigscape.reused`, artefacts of the reuse),
  TSV identical, GFF3 only those genes' `function=`. gliZ (AFUA_6G09630) is `other` both ways (neither tool calls it regulatory: the
  C353 card's matter).
- Not done: GCF_000585535.1 was not re-measured (its base CoreFinder run was stopped at the orchestrator's request for the usage
  quota); no web render (no web source changed; the role counts were computed with T353's `getGeneRoleColor`).
- Noticed, not changed: `GeneFeature.function` defaults to `"biosynthetic"` in `models.py` while the consolidation's default is
  `other` (only a report without the field would see it).
