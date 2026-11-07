# T750 · A curated supercluster entry is cut along its MIBiG entries, and each part is its own reference

**Status:** done (branch t750-t587-supercluster-split-same-strain-host, the `T750` commit; the user's rule of 2026-11-07, board decision 84, built as written; verified by 404 tests of the curated-match, join, facts, holdout, classification and syntenic modules (11 supercluster tests, 20 new mutants of the decision killed by the scenarios) and a re-read of the kept Af293 tree, not on a fresh run; the web wording is tested on records derived from real ones, not rendered in a browser)

**Feature:** BGC Annotate · `curated_match` (T600, spec `docs/bgc_annotate.md` §31 items 1, 4, 5 and 9) · curated retrieval pack · board decisions 56, 68, 83 and 84

Python + data contract (free-form `supercluster` dict, no new field) + web wording · effort S · depends on: T600, T601, T605, T737 (the rule's `rule_version` 3)

This file is self-contained. Board protocol as for every card (one worktree, one commit, numbers in `TOOL_DEFAULTS`, old reports load, the data contract in three places).

## The user's rule (2026-11-07, board decision 84), on T737's open choice

T737 made an entry of the genome's own strain S1 when its matched genes are near-identical, but kept a **supercluster** reference capped at S3: a FunBGCs entry that the crosswalk places over two or more
MIBiG entries, or whose name joins compounds with no MIBiG entry. On Af293 that held FBGC00287 (fumagillin + pseurotin, 20 of 21 genes at 0.997) and FBGC00374 (triacetylfusarinine C + hydroxyferricrocin,
6 of 6 at 1.0) at S3. The user: "Should be split in two BGCs and both becoming S1", and, asked how, chose to **split along the MIBiG entries the crosswalk places inside it**: each part is the FunBGCs entry's genes
that pair with ONE MIBiG entry, judged as its own reference by the existing rule (S1 under the own-strain rule when near-identical, else the thresholds), its compounds that MIBiG entry's; **where a compound of the
supercluster has no MIBiG entry of its own, that entry stays capped at S3 and the record says why.** The three-gene reference floor and the matched-backbone check stay.

## What was measured first (the kept Af293 tree, re-read, no search)

`$SCR/T512/af293tree` (53 unsplit BGCs, 14,305 `ref_hit` rows of MIBiG and FunBGCs re-read; the entry rows derived again with no search; scripts `$SCR/T750/probe1.py`, `measure750.py`, `count750.py`). The tree
predates T443 part c, so BGC_050 (fumitremorgin, fumagillin, pseurotin; 58 genes) is whole; no split Af293 tree is on this host, so the split was emulated by cutting the gene list of BGC_050 where T443c cuts it
(fumagillin genes 21 to 40, pseurotin genes 41 to 57).

| Supercluster entry in Af293 | The crosswalk puts inside it | Each MIBiG entry's own source today | The locus record today | Why |
|---|---|---|---|---|
| FBGC00287 (BGC_050) | BGC0001067 (12 of 21 genes shared, 15-gene entry) and BGC0001037 (5 of 21, 5-gene entry), both `overlapping_locus`, active | BGC0001067 S1 (15 of 15, 0.998) and BGC0001037 S1 (5 of 5, 0.987), both by the thresholds | `BGC0001067+FBGC00287` S1 (label source `mibig`), `BGC0001037` S1 (MIBiG alone) | the MIBiG entries already decide S1; the FunBGCs source of the entry is capped at S3 and joined to ONE record (the best-sharing partner), so the pseurotin record has no FunBGCs side and the fumagillin record carries the junk compound "fumagillin/pseurotin" |
| FBGC00374 (BGC_014) | nothing (name joins TAFC and hydroxyferricrocin, no MIBiG entry) | none | `FBGC00374` S3 (FunBGCs alone) | the cap, and no MIBiG entry to cut along |
| FBGC00373 (BGC_005) | nothing (same name) | none | `FBGC00373` S4 | the three-gene floor (2 genes) |

So **the MIBiG entries already decide S1 for both pathways of FBGC00287 and the consolidation does not hide that at the level of the record**; what the cap keeps from the user is the FunBGCs side: the entry's 20 genes,
its curated names (T605 reads a source's pairs only when that source is itself S1 or S2) and its curated facts, in the fumagillin record only and with a compound set polluted by the joined name. The cut gives the
outcome the user asked for at the level of the source and the record: both parts S1, each in its own record.

## What exists after

- `bgc_annotate/curated_match.py`: `split_supercluster(candidate, supercluster, mibig, rule)` returns the pieces an entry is judged as in one BGC. A **part** is the entry's pairs whose gene of the BGC is also paired with a gene
  of ONE of the MIBiG entries the crosswalk puts inside it (the crosswalk records how many genes two entries share, not which; the BGC's pairs say which). The parts are a **partition**: a gene two MIBiG entries both pair
  goes to the entry that pairs most of the entry's genes (then the accession), so an entry that MIBiG describes twice (the aflatoxin cluster: FBGC00042, 00051, 00053 each list five MIBiG partners) is ONE part, not five
  clusters. `judge_source(..., split=, foreign=)` judges a part as its own reference: no cap (`supercluster.max_label` `null`), the contiguous sub-span of the part's genes less the genes the other parts match (they are not its
  missing genes), the order of the part's own pairs (T599's `collinearity`, from the row's pair records kept in `EntryCandidate.pair_records`). `consolidate` attaches a part to the MIBiG entry it was cut along (one entry is then
  in as many records as it has parts) and a `remainder` stands alone. `merge_compounds` leaves a part's compounds out (the compounds of the record are the MIBiG entry's; the joined name still takes part in `name_agreement`).
- What cannot be cut stays capped and says why in `supercluster.split` (`state` `not_split` or `remainder`, `reason`): a name that joins compounds no MIBiG entry covers; an entry none of whose MIBiG entries shares a paired gene
  with it in the cluster; the cut turned off; and the paired genes no MIBiG entry pairs, as a `remainder` record when there are at least `mibig_label_min_ref_genes` (3) of them (fewer are listed on the parts,
  `split.entry_genes_outside_parts`, and judged by nobody).
- `TOOL_DEFAULTS["curated_match"]`: `rule_version` `"4"` and `supercluster_split` `true` (false restores the T600 behaviour; the record's `supercluster.split` then says it is turned off). The rule record (`as_record()`) carries
  `split_along_mibig_entries`, `split_basis` and what the cut keeps (the reference floor, the matched backbone).
- Flags: `supercluster_part` (a source of the record is a part) beside `supercluster_reference` (a source that is capped). `bgc_annotate/syntenic_ortholog.py` takes from a part only the pairs of its own part
  (`query_genes_paired`). The annotator's summary has `supercluster_sources_by_split` and `supercluster_sources_by_bgc`.
- Contract: `CuratedMatchSourceRecord.supercluster` is a free-form dict, so no field changes (`models.py` docstrings, `docs/data_dictionary.md` §8.E6 and the flag list, `web/src/types/bgc.ts` unchanged); a report written
  before has no `split` and loads and reads as before. Web: `utils/annotationRecord.ts` words a part, a remainder and an entry that could not be cut (`superclusterWords`) and the new flag.
- Docs: `docs/bgc_annotate.md` §31 items 1, 4, 5 and 9, `CLAUDE.md` (the curated-match paragraph), `CHANGELOG.md`.

## Outcome

*2026-11-07.* Built as the rule says. Measured on the kept Af293 tree with the cut OFF (T737's behaviour, same code with `supercluster_split` false) and ON:

- **Best label of every BGC: unchanged** (S1 14, S2 2, S3 7, S4 12, none 18 in both): the MIBiG entries already decided S1 on both pathways.
- **Supercluster sources**: 31 source records (22 distinct entry-and-relation groups) before (29 S4, 2 S3: FBGC00287 and FBGC00374), 32 after (2 S1 parts of FBGC00287, 23 S4 parts, 6 S4 and 1 S3 `not_split`). FBGC00287 goes from ONE S3 source (in the
  fumagillin record) to TWO S1 sources: the fumagillin part (14 of 15 genes at 0.999; own-strain rule, `label_waived` `tailoring_missing`: the one unknown-role gene PsoG, which the entry's order puts inside the fumagillin span) and the pseurotin part (5 of 5
  at 0.990, by the thresholds), in two S1 records, `BGC0001067+FBGC00287` and `BGC0001037+FBGC00287`, whose label source is now `both`; the fumagillin record's compounds lose "fumagillin/pseurotin" and the pseurotin record
  gains the FunBGCs side. FBGC00374 and FBGC00373 stay capped (S3 and S4, `not_split`: "no MIBiG entry covers a compound of this entry"), as the user's rule says. PsoE (PROT002644, the entry's gene 21) pairs with neither MIBiG
  entry and is listed in `entry_genes_outside_parts`, not judged.
- **With BGC_050 cut where T443c cuts it** (emulated): the fumagillin part and the pseurotin part each hold S1 records from both databases with the cut ON; with it OFF the pseurotin part's FunBGCs source is a 6-of-6 S3 source with
  the joined name in its compounds.
- **Downstream** (T737's list): the curated facts and the syntenic names now come from FunBGCs too for the 14 + 5 genes of the two parts (T605 reads a source's pairs when its own label is S1 or S2); the structure of record, the
  compound classification and `known_cluster` follow the record's label, which does not move; the compound set of each record is its MIBiG entry's.
- **Side effects**: the other supercluster entries of the tree are 2-to-3-gene hits (the aflatoxin entries and others) that stay S4; the record ids of some S4 groups change (a FunBGCs entry now attaches to the MIBiG
  partner that pairs most of its genes, not the one with the most shared genes in the crosswalk): BGC_010, 015, 026 and 047 differ in S4 record ids and nothing else, BGC_050 also in the S1 records above, and in BGC_011 the S3
  record `BGC0001241+FBGC00180` loses the FunBGCs-only compound name "ergot alkaloid" from its compounds (FBGC00180 is a part there: its compounds are BGC0001241's); no label moves.

**Not built**: a gene of the entry between two parts or beyond the last one is not assigned (the rule is literal: genes that pair with ONE MIBiG entry); the web does not draw the parts differently from any source record
(the sentence under the source is the producer's `split.reason`, the flag has its words); the exports carry the label only.

## Verify

`python -m pytest -m "not integration" -q` · `ruff check src workflow tests` · `npm --prefix web test` · `npm --prefix web run build`
