# T737 · Curated entries of the genome's own strain are retrieved whenever their matched genes are near-identical (S1 by the own-strain rule)

**Status:** done (branch t731-t737-t723-holdout-kcb-own-strain-min-n, the `T737` commit; the user's rule of 2026-11-07, board decision 83, built as written; verified by 247 curated-match tests (33 new, 10 mutants of the new block killed) and a re-read of the kept Af293 tree, not on a fresh run; the web does not word the basis yet; two choices that the rule leaves open are named in the Outcome for the user)

**Feature:** BGC Annotate · `curated_match` (T600, spec `docs/bgc_annotate.md` §31) · curated retrieval pack · board decisions 56, 68 and 83

Python + data contract · effort S · depends on: T600, T601, T602, T605, T510 (the rule's `rule_version` 2)

This file is self-contained. Board protocol as for every card (one worktree, one commit, numbers in `TOOL_DEFAULTS`, old reports load, the data contract in three places).

## The user's rule (2026-11-07, board decision 83)

> Curated gene annotations and known clusters from MIBiG and FunBGCs are retrieved for an entry of the genome's **own strain** (taxon relation R0 or R1) whenever its matched genes are
> **near-identical** (mean identity at least 0.95 over the matched pairs, the same locus), **whatever the coverage, missing genes and gene order**; an entry of **another strain** (R2 and beyond)
> is retrieved only within the existing similarity thresholds (S1, S2, S3).

## Why

T600's S1 asks, besides the taxon (R0-R2) and a mean identity of 0.95, for 0.90 of the reference's genes matched, no missing backbone or tailoring gene and an unbroken gene order (|tau| at least 0.80). Those checks
are what makes a match of ANOTHER strain or species a claim about the same cluster. For an entry of the genome's own strain they cost the wrong thing: the entry's genes are the genome's genes, so a match at 0.95 identity
or more is the same locus whatever the cluster's boundaries (a BGC split in two by T443c, a cluster a detector cut short, an entry that lists genes the genome's gene models do not have, a rearranged contig). Such an entry was
S2 or S3 on Af293 only because a threshold written for strangers rejected the genome's own cluster.

## What exists (read 2026-11-07, base `t512-t507-t510-reference-reading-small-follow-ups` c55a98cd)

- `curated_match.label_of(Measures, MatchRule)` returns `(label, label_failed)`. S1's checks: `reference_genes_below_minimum`, `backbone_not_matched` (the two "common" checks of S1 to S3), `taxon_relation` (R0-R2), `reference_coverage` (0.90),
  `mean_identity` (0.95), `backbone_missing` (0), `tailoring_missing` (0), `collinearity` (|tau| 0.80 over at least three positioned pairs), `reference_gene_list_incomplete`. A supercluster reference is capped at S3 after the label.
- `judge_source` gives `Measures.taxon_relation` from `TaxonomyRelations` over the entry's NCBI taxid (a curated entry has no per-hit identity, so the taxa give R1 for the genome's strain, never R0).
- `consolidate` / `_record` make one record per locus from the DECIDING sources (D-C3); `known_cluster` follows the label; S1 stores the curated facts (T601), is the structure of record in the join (T602, T617), and gives the syntenic
  names of N1b (T605) and the curated compound classification (T603).

## Task

1. **The rule.** `TOOL_DEFAULTS["curated_match"]` gains `s1_own_strain_relations` `["R0", "R1"]`, `s1_own_strain_min_mean_identity` `0.95` and `s1_own_strain_requires_backbone_hit` `true`, and `rule_version` is `3`. A source whose entry is of
   an own-strain relation and whose mean identity over the matched pairs is at least the floor is **S1**. It waives `taxon_relation` (replaced by the own-strain relations), `reference_coverage`, `mean_identity` (replaced by the own floor),
   `backbone_missing`, `tailoring_missing`, `collinearity` and `reference_gene_list_incomplete`. It keeps the two common checks: a reference of at least `mibig_label_min_ref_genes` genes (T479's floor; a one- or two-gene entry is not a cluster)
   and a matched backbone (decision 56: a hit propagates only when the backbone is hit; `ripp_exempt` still waives it; the switch above is the user's to turn off). A supercluster reference stays capped at S3 (its entry joins several compounds,
   so "this cluster" is not its compound set). A retired or pending entry still never decides (D-C3). The paralog guard is the 0.95 mean over THAT entry's matched pairs: a same-strain entry under it falls to the ordinary rule.
2. **Which rule labelled it, on the record.** `CuratedMatchSourceRecord.label_basis` (`thresholds` | `own_strain_near_identical`) and `label_waived` (the S1 checks the thresholds would have failed and the own-strain rule waived, in `label_of`'s words), and
   `CuratedMatchRecord.label_basis` (the basis of the deciding source(s) that gave the record's label: `thresholds` if any winning source reached it by the thresholds). `models.py` -> `web/src/types/bgc.ts` -> `docs/data_dictionary.md`
   §8.E5 / §8.E6 + `dataIngestion.test.mjs`; an older report has neither field and loads as `thresholds`. The rule's `as_record()` carries the three numbers.
3. **Tests.** Own-strain near-identical at low coverage, with missing genes and with a broken order is S1; the same entry at mean identity 0.94 is not; a R2 entry at 0.99 and full coverage with a missing tailoring gene is not S1 (the ordinary rule);
   a reference of two genes, an unmatched backbone, a supercluster reference and a retired entry are not made S1; `label_failed` has no `S1` key for an own-strain S1; the consolidated record carries the basis; the downstream effects (curated facts, `known_cluster`).
4. **Measure** on the smallest real input that shows it (the kept Af293 BGC Annotate tree on this host, re-read, no search): which BGCs change label, and why. Write it in the Outcome.

## Out of scope (named)

- An entry curated on the genome's own record id (T731 item 3's `same_locus_record`) is `R0` for a KnownClusterBlast hit; for a curated-table entry the relation is the taxa's, and the shared-record test is not applied to it (a follow-up if a genome ever needs it).
- The web does not word the basis yet (`utils/annotationRecord.ts` `curatedMatch()` is the one reader; a sentence is the card that owns the page), and the exports carry the label only.
- The thresholds themselves (T607 / T619 calibrate them).

## Verify

`python -m pytest -m "not integration" -q` · `ruff check src workflow tests` · `npm --prefix web test` · `npm --prefix web run build`

## Outcome

*2026-11-07.* Built as the Task says: `TOOL_DEFAULTS["curated_match"]` has `s1_own_strain_relations` `["R0","R1"]`, `s1_own_strain_min_mean_identity` `0.95`, `s1_own_strain_requires_backbone_hit` `true` and `rule_version` `"3"`;
`curated_match.decide_label` (with `label_of` as its two-value view) is the rule, `LabelDecision` carries `basis` and `waived`; `CuratedMatchSourceRecord.label_basis` / `label_waived` and `CuratedMatchRecord.label_basis` are in `models.py`, `bgc.ts` and
data dictionary §8.E5 / §8.E6 (a report from before has neither and loads as `thresholds`); the annotator's summary has `records_by_label_basis` and `own_strain_records_by_bgc`; docs: `docs/bgc_annotate.md` §31 item 1, `CLAUDE.md`, `CHANGELOG.md`.

**Measured** (the kept Af293 BGC Annotate tree of the T512 session, `$SCR/T512/af293tree`: 53 unsplit BGCs, 14,305 `ref_hit` rows of MIBiG and FunBGCs re-read, the 372 MIBiG and 433 FunBGCs entry rows derived again with no search, the real curated tables and
taxonomy; script `$SCR/T737/measure.py`, old rule = the same code with `s1_own_strain_relations` empty):
- **No label changes on Af293 as it stands.** Best label per BGC old = new: S1 14, S2 2, S3 7, S4 12, none 18. Of the 39 source records of an own-strain relation (R1: Af293's own entries) 17 are S1 by the thresholds already (the entry is matched whole: Af293 is the
  source of its own references); 19 are under the 0.95 floor, mean identity 0.32 to 0.60 (hits of an entry of ANOTHER cluster of the same strain: pyripyropene A's entry in BGC_011, trypacidin and endocrocin in each other's BGC, fumisoquin C ...; and MIBiG's
  helvolic acid entry BGC0000686, 9 of 9 at 0.60, whose locus is S1 through FunBGCs' FBGC00467 at 1.0), which the guard keeps out, as it should; the last three are held by the checks the rule keeps: FBGC00287 (fumagillin/pseurotin, 20 of 21 genes at 0.997) and
  FBGC00374 (triacetylfusarinine C/hydroxyferricrocin, 6 of 6 at 1.0) are supercluster references capped at S3, and FBGC00373 (2 of 2 at 1.0) is a two-gene entry under the three-gene floor (S4).
- **What the rule is for**, emulated: each BGC with an own-strain S1 record was cut in two halves (what a detector, or T443c's split, does) and each half decided with the old and the new rule: 17 half-BGC records, 4 S2 and 7 S3 become S1 (own strain,
  mean identity 0.984 to 1.0, coverage 0.20 to 0.89: fumigaclavine C 10 of 11, endocrocin 7 of 9, pyripyropene A 8 of 9, fumiquinazoline 2 of 5 ...), 4 stay S4 (the half holds no backbone gene) and 2 stay S1 by the thresholds.

**Two choices the rule leaves open, for the user** (neither blocks; each is one value of `TOOL_DEFAULTS["curated_match"]` or one line of `decide_label`): (1) the rule keeps the **three-gene reference floor** (T479's `mibig_label_min_ref_genes`) and a **supercluster reference's S3 cap**, because a
two-gene entry is no cluster and a supercluster's compound set is not one cluster's; FBGC00373, FBGC00374 and FBGC00287 above are the three records held by them on Af293, so waiving either would move exactly those three records (to S1 for a 2-gene entry only if the cap goes too).
(2) it keeps the **matched-backbone** check (`s1_own_strain_requires_backbone_hit`, true): the four half-BGCs that hold no backbone gene stay S4; turn the switch off to give a backbone-less near-identical part the label as well.

**Not built:** the web wording of the basis (one reader, `utils/annotationRecord.ts` `curatedMatch()`, is the card that owns the page), the export columns, and the shared-record R0 for a curated-table entry (named under Out of scope).

