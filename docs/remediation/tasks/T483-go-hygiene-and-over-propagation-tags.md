# T483 · GO hygiene (pinned go-basic, alt_id, obsolete, do-not-annotate) and over-propagation tags

**Status:** todo

**Feature:** BGC Annotate · `eggnog_mapper`, `interproscan_ingest`, reconciliation P14 · annotation pack 2026-10-28, lane Orthology, position 1

Python · effort M · depends on: none · spec §12, §18, §6.2 P14 · comparison rows A04, A05, A03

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

- **Stale terms.** On Af293 (judged against GO 2026-08-05), 48 of 9,184 GO rows are obsolete and 24 are `gocheck_do_not_annotate`.
- **Bulk transfer.** 17 BGC genes carry more than 50 eggNOG GO terms (at most 135).
- **Compound-specific terms in unrelated BGCs.** "helvolic acid biosynthetic process" sits on 16 genes in 7 BGCs, "dehydroaustinol biosynthetic process" on 6 genes in 5 BGCs.
- *R. edulis* §14 and Table S-F4 generalised or removed such terms for GenBank. FunSuite **tags** them instead: rows are evidence and are never deleted.

## Evidence (comparison table `FunSuite_Step2_vs_Redulis_comparison_rows.tsv`, Claude Science, 2026-10-28)

Measured on the existing Af293 Step 2 output (`results/GCF_000002655.1/bgc_annotate`, 23 Oct 2026; policies 1.5.1, sha256 equal
to HEAD `6121227e`) and on the *R. edulis* NMJ514 Methods Report v2. Re-check every line number before editing.

- **A04 · GO hygiene: alt_id, obsolete, do-not-annotate, release.** FunSuite today: eggNOG GO is labelled from eggNOG's own bundled go-basic.obo (data-version releases/2026-03-25). read_go_terms maps an alt_id to its primary term's name, but the row keeps the original id as feature_id, and the obo_primary_id qualifier is computed and then discarded. The reader never looks at is_obsolete, replaced_by or subset. InterPro and PANTHER GO rows take id and name from the InterProScan JSON as given. So one evidence table mixes two GO releases, and nothing marks an obsolete or do-not-annotate term.
  Measured: §14, F05: 1,072 root occurrences dropped; final 59,361 IEA qualifiers. FunSuite measurement on Af293 output results/GCF_000002655.1/bgc_annotate (23 Oct 2026 03:35; policies 1.5.1, sha256 identical to HEAD; the only later commit to these modules, bfb3132a, is a Python 3.10 compatibility fix), against GO 2026-08-05 (provisional, see A03): of 9,184 GO rows, 48 are obsolete (eggNOG 13, PANTHER 35) and 24 are gocheck_do_not_annotate (eggNOG 12, InterPro 7, PANTHER 5).
  Code: src/funsuite_bgc_np/eggnog.py:764-806; src/funsuite_bgc_np/bgc_annotate/eggnog.py:245-258; src/funsuite_bgc_np/bgc_annotate/interproscan_ingest.py:711-751; docs/bgc_annotate.md:2030; docs/bgc_annotate.md:2080
- **A05 · GO over-propagation: bulk orthology transfer, compound-specific and symbiont terms.** FunSuite today: Every eggNOG GO term becomes an E3 go_term row, with eggNOG's confidence recorded but read by no rule. There is no per-gene term cap and no compound-specific or symbiont rule. go_term rows inform the level and count as P14 support items. GO sets no class or role, and no other step reads go_term. The spec itself lists animal terms on AFUA_6G09770 (oogenesis, Z disc, embryonic heart tube development) at high confidence.
  Measured: R. edulis: §14 and S-F4 counts above. FunSuite measurement on Af293 output results/GCF_000002655.1/bgc_annotate (23 Oct 2026 03:35; policies 1.5.1, sha256 identical to HEAD; the only later commit to these modules, bfb3132a, is a Python 3.10 compatibility fix): 17 BGC genes carry more than 50 eggNOG GO terms (max 135, AFUA_6G12170), with 121 animal-type term rows on them. 120 compound-specific SM-process rows sit on 97 genes, and 16 of the 26 terms span more than one BGC: 'helvolic acid biosynthetic process' on 16 genes in 7 BGCs, 'dehydroaustinol biosynthetic process' on 6 genes in 5 BGCs (A. fumigatus is not known to make it), 'gliotoxin biosynthetic process' in 4 BGCs, 'fumigaclavine C biosynthetic process' on 13 genes in 4 BGCs. 17 rows on 15 genes fall in the GO:0044403 subtree, all from eggNOG.
  Code: src/funsuite_bgc_np/bgc_annotate/eggnog.py:245-258; src/funsuite_bgc_np/resources/annotation_policies.yaml:34-45; src/funsuite_bgc_np/bgc_annotate/reconcile.py:691-698; docs/bgc_annotate.md:2158-2161
- **A03 · PANTHER (TreeGrafter) GO terms merged.** FunSuite today: interproscan_ingest writes PANTHER's own goXRefs as go_term rows (db_name PANTHER) beside the InterPro2GO rows. P14 counts a term once per gene whatever its source (T400). go_term is not in never_informs_level, so these rows inform the level at E3.
  Measured: The R. edulis report gives no measured reason for the exclusion. FunSuite measurement on Af293 output results/GCF_000002655.1/bgc_annotate (23 Oct 2026 03:35; policies 1.5.1, sha256 identical to HEAD; the only later commit to these modules, bfb3132a, is a Python 3.10 compatibility fix), checked against GO 2026-08-05 (the R. edulis release, not the release each tool used, so provisional): PANTHER has 1,367 GO rows, 35 of them obsolete (2.6 %) and 37 secondary-metabolite-process descendants. eggNOG has 13 obsolete of 6,289 (0.2 %); InterPro2GO has 0 of 1,570.
  Code: src/funsuite_bgc_np/bgc_annotate/interproscan_ingest.py:519-530; src/funsuite_bgc_np/bgc_annotate/interproscan_ingest.py:711-751; docs/bgc_annotate.md:1001; docs/bgc_annotate.md:694-700; src/funsuite_bgc_np/resources/annotation_policies.yaml:34-45

## Task

1. **Pin one ontology.** Pin `go-basic.obo` at setup (GO data CC BY 4.0) by size and sha256, and record its `data-version`.
2. **Status qualifiers.** Every `go_term` row gets `go_primary_id` (alt_id resolved), `go_status` (`current | obsolete | obsolete_replaced_by:<id> | do_not_annotate`) and `go_release`. Obsolete and do-not-annotate rows never inform the level. P14 counts on `go_primary_id`.
3. **Over-propagation tags (`funsuite-heuristic:go-overpropagation`):**
   - `go_bulk_transfer`: the gene has more than `go_bulk_transfer_max_terms` (50) non-redundant eggNOG terms;
   - `go_compound_specific`: descendants of GO:0019748 that name one compound, plus GO:0050637, GO:0046572 and GO:0140398 (*R. edulis* G1/G3);
   - `go_symbiont_interaction`: the GO:0044403 subtree and the G2b name patterns.

   A summary never cites a tagged term as product evidence.
4. **PANTHER GO** rows are kept and tagged `go_basis: phylogenetic_inference`.
5. **Tests on a tiny obo fixture.** The Outcome gives the Af293 counts per status and tag.

## Files

`src/funsuite_bgc_np/go_db.py` (setup) · `src/funsuite_bgc_np/setup_tools.py` · `src/funsuite_bgc_np/bgc_annotate/eggnog.py` · `src/funsuite_bgc_np/bgc_annotate/interproscan_ingest.py` · `src/funsuite_bgc_np/bgc_annotate/reconcile.py` (P14) · `src/funsuite_bgc_np/resources/go/overpropagation_rules.yaml` · `src/funsuite_bgc_np/resources/annotation_policies.yaml` · `tests/test_go_hygiene.py` · `docs/bgc_annotate.md` §12, §18 · `docs/third_party_licenses.md`

## Verify

```bash
funsuite setup --tools go && python -m pytest tests/test_go_hygiene.py -q
```

## Acceptance

- No obsolete or do-not-annotate term informs a level on Af293.
- The tag counts are reported in the Outcome.

Commit: `feat(bgc-annotate): GO hygiene and over-propagation tags (T483)`
