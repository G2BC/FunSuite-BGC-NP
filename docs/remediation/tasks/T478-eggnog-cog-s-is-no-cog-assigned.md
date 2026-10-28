# T478 · eggNOG 7's COG 'S' means "no COG assigned", not "Function unknown", and informs no level

**Status:** todo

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
