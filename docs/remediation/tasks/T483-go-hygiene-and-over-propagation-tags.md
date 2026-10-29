# T483 · GO hygiene (pinned go-basic, alt_id, obsolete, do-not-annotate) and over-propagation tags

**Status:** done (t483-go-hygiene-overpropagation, this commit; unit tier green with the new `test_go_hygiene.py` (95 tests, 2 integration) and `TestTheGoChecks` in `test_annotation_runner.py`; real GO 2026-08-05 installed by the bootstrap function in a scratch directory and the integration tests run against it; Af293 re-annotated from its cache with no tool searching, base against branch; not verified: `funsuite setup --tools go` itself (the bootstrap function it calls was run), a live InterProScan or eggNOG-mapper run, the web (no web file or contract changed))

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

## Outcome

**What was built.** `funsuite setup --tools go` (`go_db.py`) installs the pinned `go-basic.obo` of GO release **2026-08-05** (data-version
`releases/2026-07-26`, 32,227,785 bytes, sha256 `b08d45b268b8c24ccb2513dbbbc7d4df9f6521c099b413f79eb31e06e0fa3bcc`, from the permanent release
archive `release.geneontology.org/2026-08-05/ontology/`, the same file as `current.geneontology.org` served on 2026-10-29) into `third_party/go`
(`FUNSUITE_GO_DIR`), manifest last; the builder refuses a header that no longer carries the CC BY 4.0 line and rules that do not fit the
release. `go_ontology.py` reads it (stdlib and PyYAML): `check(id)` gives `go_primary_id` and `go_status`, `term_tags` the
over-propagation tags of `resources/go/overpropagation_rules.yaml` (the R. edulis filter G1, G1r, G2, G2b, G3; the bulk-transfer number is
`TOOL_DEFAULTS["bgc_annotate"]["go_bulk_transfer_max_terms"]` = 50). `Annotator.go_terms` / `go_bulk_transfer` declare which annotators
carry GO terms (`eggnog_mapper`, `interproscan_ingest`, both now require `go`), and the runner (`_go_checked`) stamps their rows.
Reconciliation (policies **1.14.0**, `go_hygiene`): an obsolete, `obsolete_replaced_by` or `do_not_annotate` row never informs a level,
P14 counts a GO term on `go_primary_id`, a tagged row is never the deciding row of a gene while an untagged one exists, the summary says how
many GO terms are excluded or tagged and names none, and `go_product_evidence` gives T476 the rows a product name may rest on.

**Choice: stamped at assembly in the runner, not by the readers (the card's alternative).** Like the EC check of T489, the status and the tags are a
function of the row and the pinned release, so the runner restamps every row each time it assembles them, cached chunks included. Neither
`eggnog_mapper` nor `interproscan_ingest` changed its reading key, so no chunk is re-read and no tool runs; a new GO release, new rules or a
new threshold cost nothing but the 28 s of reconciliation. The tool's own `feature_id` and `feature_label` stay; `go_name` carries the pinned
release's name.

**Af293** (`GCF_000002655.1`, the 23 Oct tree cloned with `cp -c -R`; a guard made every annotator's search raise, `reference_homology`, `merops`,
`kofamscan`, `ec_predictor_hitec` left out; base code `3ac33b25` then branch code on a clone of the base tree; 0 proteins searched, InterProScan
and eggNOG-mapper not run, 40 s and 28 s, peak 1.4 GB; later branch runs on fresh clones of the base tree gave identical evidence tables and genes):

| | eggNOG | InterPro | PANTHER | all |
| --- | --- | --- | --- | --- |
| GO rows (per locus tag) | 6,289 | 1,570 | 1,332 | 9,191 |
| `current` | 6,264 | 1,563 | 1,292 | 9,119 |
| `obsolete_replaced_by:<id>` | 6 | 0 | 23 | 29 |
| `obsolete` | 7 | 0 | 12 | 19 |
| `do_not_annotate` | 12 | 7 | 5 | 24 |
| `not_in_release` / rows whose id was an `alt_id` | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 |

The card's 48 obsolete (eggNOG 13, PANTHER 35) and 24 do-not-annotate (12, 7, 5) are reproduced exactly.

| Tag | rows | genes | distinct terms |
| --- | --- | --- | --- |
| `go_compound_specific` | 154 (G1 135, G1r 8, G3 11; eggNOG 150, InterPro 4) | 111 | 35 (G1: 26) |
| `go_symbiont_interaction` | 17 (all eggNOG, all G2, the GO:0044403 subtree; no G2b term on Af293) | 15 | 12 |
| `go_bulk_transfer` | 892 (eggNOG) | 9 (53 to 104 non-redundant terms) | 615 |

17 genes carry more than 50 eggNOG GO rows (at most 135, AFUA_6G12170): the card's number. The rule counts **non-redundant** terms (no ancestor of
another, the R. edulis count), so 9 of them exceed 50; the 8 others have more than 50 terms but at most 50 most-specific ones. PANTHER's 1,332 rows
carry `go_basis: phylogenetic_inference`. `helvolic acid biosynthetic process` is on 16 genes in 7 BGCs, `dehydroaustinol biosynthetic process` on 6 genes in 5.
The card's 120 compound-specific rows / 97 genes are the 135 / 101 here without `mycotoxin biosynthetic process` (15 rows): the R. edulis
filter does not list it among its 13 class-level terms (it generalised it), so it is tagged here; the list is data.

**Merged with round 14 (T493, T479, T481; policies 1.14.0).** On the merged tree: `ruff` 0, snakefmt clean, `snakemake -n` plans, `pytest -m "not integration"` 7050 passed and 1
failed, `npm test` 1861 passed / 0 failed / 18 skipped and `npm run build` ok. The one failure is `tests/test_server.py::TestOpeningASampleWritesNothing::
test_concurrent_opens_all_serve_the_same_dataset_and_write_nothing`, a flake of the round-14 base itself (a `URLError: [Errno 22]` in one of eight client
threads): it passes alone, the whole file passed in 2 of 4 runs on the merged tree and failed in 1 of 2 on `t481-localisation-secretion-gpi-proxy` without this card.

**Possible nondeterminism, for a later card to check.** The first branch run on the Af293 tree gave a `genes` list that differed from the one
three later runs on fresh clones of the same base tree produced (those three were identical to each other, and to the evidence tables of
the first run). The comparison script (role, level, class, integrity, flags, conflicts, EC, `evidence_ids`, summaries) found nothing different
in it against the base, and the run was overwritten before the difference could be diffed, so its cause is unknown. It was the only run made while the
full unit tier was running on the same Mac, which points to MMseqs2 (`p450`, the only annotator that ran a tool, with threads) under load, or to
an order dependence in reconciliation. A card should run the same reconcile-only recipe several times, under load and not, and diff `genes`.
Two base runs on pristine clones were identical.

**Acceptance.** No obsolete or do-not-annotate term informs a level: of the 72 excluded rows on 62 genes, 0 pass `informs_level`, 0 are cited in a
gene's `evidence_ids`, and no gene's role, level, class, integrity, flags, conflicts, EC or `evidence_ids` changed (levels E2 27, E3 1,001, E5 38 before and
after). What changed: 62 genes' support-item counts (an excluded row is no item), 178 summaries gained the GO note, and the evidence tables grew
(eggNOG 7.3 to 8.5 MB, InterProScan 36.3 to 36.9 MB). No gene rests on GO rows alone, so no tagged-only level exists.

**Decisions taken where the card was silent.** (1) A fifth status `not_in_release` for an id the pinned release cannot judge (none on Af293); it
informs a level as before, because nothing says it is invalid. (2) Obsolete beats do-not-annotate; `obsolete_replaced_by:<id>` only for exactly one live
`replaced_by` (no obsolete term of this release has several). (3) G1r (regulation of a compound-specific process) is tagged `go_compound_specific` as in the
R. edulis filter (`regulation_of_compound_processes`, one switch). (4) A tagged row may still inform a level (the card excludes only obsolete and
do-not-annotate); measured on Af293 it changes nothing, so excluding the tagged rows too is a policy switch for the user if wanted.
(5) `antismash_go` rows (Pfam-to-GO) are not checked: the card names eggNOG and InterProScan.

**Not done / follow-ups.** `current.geneontology.org` moves; the pin does not (refresh procedure in `go_db.py`). The web shows the new qualifiers
only in the generic evidence drawer; a GO-specific view is not part of this card.
