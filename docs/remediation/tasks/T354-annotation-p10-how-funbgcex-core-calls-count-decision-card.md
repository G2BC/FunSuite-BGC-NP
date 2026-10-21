# T354 · Annotation: how P10 counts FunBGCeX's per-gene core calls (decision card)

**Status:** todo (decision needed: FunBGCeX's core calls in P10 as rule-based calls, as ML votes, split by class, or not at all; recommendation: split by class, option D)

**Feature:** BGC Annotate (Step 2)

BGC Annotate (Step 2) · effort S · depends on: T327 · related: T348 (choice 7, icsbgc and f-BGM) · helps: T282

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, `docs/bgc_annotate.md` §5, §6.2 (P4, P10, P13),
§13 and §23, and the files listed under **Files**.

## Why this card exists

T327 made FunBGCeX's core genes genes: consolidation now records, per FunBGCeX prediction, the locus tags FunBGCeX 1.0.1
calls core in its `<genome>_analysis.csv` (`metadata.core_genes`) with their classes (`metadata.core_labels`), and
`context_ingest` writes one `miner_core_call` row per gene and class (`FunBGCeX:NRPS`, `FunBGCeX:RiPP PP`, ...). Their level
hints follow spec §5 and FunBGCeX's source: **E3** for every class FunBGCeX names from a hmmscan against its own
core-enzyme profiles and its domain rules (`BGfinder.Core_extractor`, `CoreAnnotation.Annotation`, `data/hmm/core/core.hmm`),
**E4** for `RiPP PP`, which a signal-peptide model and a repeat search name (`BGfinder.RiPPppFinder`,
`data/signal_peptide_model.keras`).

P10 decides which `miner_core_call` rows vote `scaffold_biosynthesis`. The approved spec text names antiSMASH's and SMIPS's
calls; T279 counted icsbgc's PF05141 anchor (a profile HMM) as a rule-based call and f-BGM's as an ML vote, an
interpretation T348 (choice 7) puts to the user. FunBGCeX is in neither list (`annotation_policies.yaml`
`P10.rule_based_miners` / `ml_miners`), so T327 left it out of P10: its rows raise a gene's level as any row does and, as
every `miner_core_call` does by P4 and P13 as written, anchor their BGC (a core-called gene is never an edge gene), but they
cast no P10 vote and raise no `core_ml_only` / `core_disagreement` flag. Counting them is a policy choice, not T327's.

## Measured (T327, 2026-10-21, *A. fumigatus* Af293 chromosome 6)

`funsuite bgc-annotate` with the twelve default annotators, every annotator but `context_ingest` read from the cache, on the
consolidation of T327's branch (9 BGCs, 177 genes; FunBGCeX: 10 predictions, 14 core genes, 13 E3 rows and 1 E4 row), with
`annotation_policies.yaml` changed in a scratch copy only:

| Option | P10 lists | What changes against T327 as committed (option A) |
| --- | --- | --- |
| A (T327, committed) | FunBGCeX in neither | — (against the base without T327: 14 genes gain one support item, `AFUA_6G00690` and `AFUA_6G06710` lose `membership_support_weak`, no role or level changes) |
| B | `rule_based_miners: [antiSMASH, SMIPS, icsbgc, FunBGCeX]` | `AFUA_6G06710` (FunBGCeX `TC (SHC/OSC)`, BGC_004, called core by FunBGCeX alone) `unknown_conserved` → `scaffold_biosynthesis`, flagged `core_disagreement` (CoreFinder labels it otherwise); `AFUA_6G00690` (`RiPP PP`, E4: no vote above E3) flagged `core_disagreement`; roles otherwise unchanged (scaffold_biosynthesis 12 → 13) |
| C | `ml_miners: [f-BGM, FunBGCeX]` | `AFUA_6G00690` and `AFUA_6G06710` flagged `core_ml_only`; no role changes |
| D (recommended) | the profile-HMM classes rule-based, `RiPP PP` an ML vote | expected: `AFUA_6G06710` as in B, `AFUA_6G00690` `core_ml_only` as in C (not run: P10 reads the miner from the `feature_id`'s prefix only, so D needs a per-class entry, e.g. `ml_labels: {FunBGCeX: [RiPP PP]}`, and its code) |

The other 12 FunBGCeX core genes already carry an antiSMASH or SMIPS core call in BGC Annotate (antiSMASH's from its JSON,
T267; SMIPS's from the InterProScan run of the BGC proteins, T268/T316), so no option changes their role.

## Decision needed

How P10 counts FunBGCeX's core calls: A (not at all, as now), B (rule-based, as icsbgc's), C (ML votes, as f-BGM's) or D
(rule-based for the classes FunBGCeX names from its profile HMMs, an ML vote for `RiPP PP`). **Recommendation: D**, the
reading T279 applied to icsbgc (a profile-HMM call counts as antiSMASH's) and to f-BGM (an ML call as CoreFinder's), per
class because FunBGCeX names its RiPP precursors by another method; if T348's choice 7 is changed, follow it here.

## Task (after the decision)

1. Apply it to `src/funsuite_bgc_np/resources/annotation_policies.yaml` (P10) and, for D, to `bgc_annotate/reconcile.py`
   (the per-class split), with tests in `tests/test_annotation_reconcile.py` (one per option kept, and a mutant).
2. Update `docs/bgc_annotate.md` §6.2 P10 ("As built"), §13 item 2 and §23, and record the measured change on NC_007199.1.

Files: `src/funsuite_bgc_np/resources/annotation_policies.yaml`, `src/funsuite_bgc_np/bgc_annotate/reconcile.py`,
`tests/test_annotation_reconcile.py`, `docs/bgc_annotate.md`.

Verify: `python -m pytest -m "not integration" -q && ruff check src workflow tests`; a `funsuite bgc-annotate` rerun from the
cache on NC_007199.1 (T327's scripts `ann.sh` / `ann_policy.sh` in its scratch directory) shows only the changes the
decision implies.
