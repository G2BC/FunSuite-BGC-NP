# T396 · Annotation: which roles P4 keeps, `other_enzymatic` and a reference's own role (decision card)

**Status:** done (decided 2026-10-22, decision 46: option A, as built by T392; nothing to change)

**Feature:** BGC Annotate (Step 2)

BGC Annotate (Step 2) · effort S · depends on: T392 (stacked below) · helps: T282, T348

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, `docs/bgc_annotate.md` §6.2 (P4) and §23 item 10
(*T392's kept class roles*), and `src/funsuite_bgc_np/bgc_annotate/reconcile.py` (`reconcile`, the P4 block).

## Decided (the user, 2026-10-22, decision 46)

- Option A (the recommendation): P4 keeps every role a class gives at E3 or stronger, `other_enzymatic` included (AFUA_6G00300 stays `other_enzymatic` on Af293 chromosome 6), and does not keep a characterized reference's own role on a gene whose class gives none. As T392 built it; revisit after T282 measures P4.

## Why this card exists

Decision 44 (card T392, option B): "P4 keeps a role the gene's own class gives at E3 or better and only adds its flag".
T392 read "the gene's own class gives a role at E3 or better" from the code, as reconciliation's class vote: the gene's
class (§6.1 rule 3) has a role in `annotation_class_map.yaml` and its rows reach `role_giving_max_level` (E3) or
stronger. Two questions the decision left open follow from that reading:

1. **`other_enzymatic`.** Card T392's option B listed the roles of genes P4 still changes as "`unknown_conserved`,
   `other_enzymatic`?, `unknown`". The class map gives `other_enzymatic` to six classes (adenylate-forming enzyme, PLP
   enzyme, ATP-grasp enzyme, peptidase, CAZyme, CAZy auxiliary activity), so by the code it is a class role and P4 keeps
   it. Measured on NC_007199.1 (§23 item 10): **AFUA_6G00300** (BGC_001, gene 6 of 28), a PLP enzyme at E1 from
   Swiss-Prot's serine palmitoyltransferase LCB2 (P40970, identity 0.53, EC 2.3.1.50), eggNOG's K00654 (sphingolipid
   metabolism, map00600): `housekeeping_likely` under T346's rule, `other_enzymatic` with `housekeeping_candidate` and
   `membership_support_weak` under T392. Its own reference says the same as P4 (a primary-metabolism enzyme), so here
   `housekeeping_likely` is the more informative role. On the other side, the class map's `other_enzymatic` classes hold
   BGC genes too (gliotoxin's GliI aminotransferase and GliJ dipeptidase are `other_enzymatic` by their class, §23
   item 10): none of them carries a listed ortholog at an edge on NC_007199.1.
2. **A characterized reference's own role** (P1: an E1 candidate's MIBiG gene-function category or MITE tailoring
   reaction) on a gene whose class gives no role is no class role, so P4 still gives `housekeeping_likely` at an edge
   (`tests/test_annotation_reconcile.py`, `test_a_reference_s_role_with_no_role_giving_class_is_not_a_class_role`). Card
   T392's recommendation reasoned "a role the gene's own evidence gave is not taken away by an ortholog transfer", which
   would keep it. No such gene on NC_007199.1 (the 9 edge genes P4 flags have a class role or none at all).

## Options

- **A. As built by T392.** Every role a class gives at E3 or stronger is kept (`other_enzymatic` too); a reference's own
  role alone is not. AFUA_6G00300 stays `other_enzymatic` with both flags.
- **B. `other_enzymatic` is not kept.** P4 keeps only the roles of classes that name a BGC function (every class role but
  `other_enzymatic`). AFUA_6G00300 becomes `housekeeping_likely` again (`housekeeping_likely` 5 to 6 on NC_007199.1);
  a BGC gene of an `other_enzymatic` class (an aminotransferase, a peptidase) with a listed ortholog at an edge would
  lose its role.
- **C. A reference's own role is kept too.** P4 keeps any role a vote at E3 or stronger gave (the class's, a reference's,
  the captain's), so it changes only `unknown_conserved` genes. No change on NC_007199.1.
- **D. B and C together.**

Recommendation: **A** until T282 measures P4 on the reviewed gold set (T392's recommendation: no further tuning before
that measurement); C costs one condition and changes nothing measured, so it can join any option.

## Task

Record the answer in a `## Decided` section here. For B, C or D, change the P4 block of `reconcile.py` (the condition
that reads `call.class_vote`) and its policy text in `annotation_policies.yaml` (the reconciliation version changes with
the policies), spec §6.2 P4 and §23, and extend `TestP4KeepsAClassRole` in `tests/test_annotation_reconcile.py` (its
measured cases and mutants). Measure on a copy of the cached NC_007199.1 tree (T392's recipe: `$SCRATCH/T392/live.sh`,
`T392/scripts/compare.py`, `T392/scripts/breakdown.py`), base against branch.
