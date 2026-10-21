# T358 · Consolidation: CoreFinder's tailoring, transport and regulatory kinds reach the gene's `function`

**Status:** todo

**Feature:** BGC Mining (Step 1) / the BGC Mining role (T353)

Backend · effort S · depends on: T353 · spec: decision 34 and 38 (the BGC Mining role is the BGC Mining tools' own call),
`docs/data_dictionary.md` §3 (`GeneFeature.function`)

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md` and the files listed under **Files**.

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
