# T829 — P13 flags weak cluster membership only with both signals

**Status:** done (t829-p13-needs-both-signals; built and measured by a read-only replay of reconciliation on two kept trees; the unit tests of reconciliation pass; not verified: a run of BGC Annotate itself).

## Why

The user asked on 2026-11-22 why the *Rickiella edulis* genome (`results/Redulis_NMJ514_genome`) lists 332 genes under the review flag `membership_support_weak` (P13, rule BA-15 / BA-29). The flag was set on an edge gene with **either** a primary-metabolism KEGG ortholog that P4 flags **or** CoreFinder's gene label `other`, and the co-evolution support that would clear it (T290) is not built. On that genome:

| Signal on the flagged gene | Genes |
|---|---|
| CoreFinder `other` only | 293 |
| CoreFinder `other` and a listed KO | 28 |
| Listed KO only | 10 |
| Neither found in the evidence tables | 1 |

CoreFinder labels 377 of the 487 genes it labels `other`, and most genes outside a cluster's core are edge genes, so the flag said little: 332 of the 515 cluster genes (64 %).

## Decision

The user's option B of 2026-11-23: flag only an edge gene that carries **both** signals.

## What changed

- `resources/annotation_policies.yaml` 1.58.0: P13's rule text and a new key `require_both_signals: true` (`false` is the rule before this card: either signal).
- `bgc_annotate/reconcile.py`: P13 reads the key; the flag's reason is "an edge gene with a primary-metabolism KEGG ortholog (P4) that CoreFinder also calls other, with no co-evolution support (P13)". The policy file's sha256 is in `reconciliation_version`, so the version moves.
- Tests: `TestP13Membership` (both signals flag an edge gene, either alone does not, an inner gene never; the switch off gives back the old rule), and the P4, P8 and T823/T825 tests that expected the flag from a KO alone.
- Docs: `docs/bgc_annotate.md` P13, `docs/features_and_rules.md` BA-15.

## Outcome

Read-only replay of `runner._reconcile` on the kept evidence tables (base `d7de0842` against this branch):

| Tree | Genes | Flagged before | Flagged after |
|---|---|---|---|
| *Rickiella edulis* NMJ514 (genome) | 515 | 332 | 28 |
| *Fusarium avenaceum* KA13, GCA_012959155.1 (genome) | 1,685 | 630 | 34 |

Only the flag, the evidence ids it cited and the summary's list of flags change; no role, level, protein class, subclass, EC, integrity, conflict, product name or other flag moves on either tree. A kept results tree keeps its flags until BGC Annotate is run again (reconciliation is made on every run, so no tool runs again for it).
