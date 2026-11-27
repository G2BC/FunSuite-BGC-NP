# T830 — A BGC Mining core call prevails over the annotation that follows

**Status:** done (t830-bgc-mining-core-calls-prevail; built and measured by a read-only replay of reconciliation on two kept trees; the unit tests pass; not verified: a run of BGC Annotate itself).

## Why

The user, 2026-11-27, on the *Rickiella edulis* genome (`results/Redulis_NMJ514_genome`): "For BGC_009_Redu_c0009, REDULIS_017590 was Core Biosynthetic and now is Other Enzymatic. Original BGC roles prevail always over downstream annotation."

antiSMASH and FunBGCeX call REDULIS_017590 an `NRPS-like` core gene, so BGC Mining shows it as Core biosynthetic. BGC Annotate's reconciliation (policy P10, since T279) let a protein class or a characterised reference of another role at the same or a stronger level take the role away from a rule-based core call; the gene's class, `adenylate_forming_enzyme` (AMP-binding, no thiolation domain), gives `other_enzymatic` at E3, the core call is E3, so the class decided and the call became a P10 conflict. An ML core vote (f-BGM, CoreFinder `biosynthetic`, FunBGCeX `RiPP PP`) with no rule-based call gave no role at all (E4).

## Decision

The user's answer of 2026-11-27 to the scope question: **"Also ML core votes"**: rule-based core calls and ML core votes with no rule-based call; not the other antiSMASH gene kinds (tailoring, transport, regulatory, resistance).

## What changed

- `resources/annotation_policies.yaml` 1.59.0: P10's rule text and two switches, `core_call_prevails: true` and `ml_core_vote_prevails: true` (`false` is the rule before this card), checked when the policies load.
- `bgc_annotate/reconcile.py`: a prevailing core vote gives `scaffold_biosynthesis` at any level and decides over every reference, class and syntenic vote; a vote of another role is one P10 conflict ("... makes the gene scaffold_biosynthesis, which prevails over ..."); a `core_compatible` class is no conflict; P4 flags a primary-metabolism ortholog of such a gene at a BGC edge and keeps the role; only P5 (Starship machinery) still precedes it. An ML-only core gene stays at most E4 and keeps `core_ml_only`. The protein class, integrity, EC, flags and product name do not change. The policy file's sha256 is in `reconciliation_version`, so the version moves.
- Tests: `TestP10CoreCalls` (the REDULIS_017590 case, the switch off gives the old rule, P4 and P5, the loader check), and the P1, P3, FunBGCeX, T354 and NLR-like tests that pinned the old rule (the T354 options run with the switches off, which is the rule they measured).
- Docs: `docs/bgc_annotate.md` P10, `docs/features_and_rules.md` BA-11, BA-12, BA-13, BA-15.

## Outcome

Read-only replay of `runner._reconcile` on the kept evidence tables (base `b52a4e7c`, T829, against this branch):

| Tree | Genes | Role moved to `scaffold_biosynthesis` | from |
|---|---|---|---|
| *R. edulis* NMJ514 (genome) | 515 | 11 | `other_enzymatic` 3 (adenylate-forming, REDULIS_017590 among them), `tailoring` 3 (UstYa oxidases), `unknown_conserved` 3, `precursor_biosynthesis` 1 (GGPP synthase), `housekeeping_likely` 1 (P4, ML-only core) |
| *F. avenaceum* KA13, GCA_012959155.1 (genome) | 1,685 | 21 | `tailoring` 11 (UstYa oxidases, DMATS, UbiA, Pyr4 cyclase, MDRs, an alpha/beta hydrolase), `unknown_conserved` 5, `other_enzymatic` 3, `regulation` 1 (ML-only core), `precursor_biosynthesis` 1 |

Every gene that BGC Mining calls a core gene now has the role `scaffold_biosynthesis` on both trees (11 of 11 and 21 of 21 that differed before). Only those genes' `role`, `summary`, `conflicts` and one gene's `evidence_ids` change; no level, class, EC, integrity, flag or name moves. A kept results tree keeps its roles until BGC Annotate is run again (reconciliation is made on every run, so no tool runs again for it).
