# T354 · Annotation: how P10 counts FunBGCeX's per-gene core calls (decision card)

**Status:** done (t354-p10-counts-funbgcex-core-calls-by-class, <this commit>; decision 42 built: option D, P10 counts FunBGCeX's profile classes as rule-based calls and `RiPP PP` as an ML vote, `ml_labels` in `annotation_policies.yaml`; unit tier, ruff and a `funsuite bgc-annotate` A/B from the cache on NC_007199.1 show exactly the two expected changes plus FunBGCeX's call cited beside antiSMASH's/SMIPS's; see Outcome)

**Feature:** BGC Annotate (Step 2)

BGC Annotate (Step 2) · effort S · depends on: T327 · related: T348 (choice 7, icsbgc and f-BGM) · helps: T282

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, `docs/bgc_annotate.md` §5, §6.2 (P4, P10, P13),
§13 and §23, and the files listed under **Files**.

## Decided (the user, 2026-10-21, decision 42)

- Option D, "Split by class": "the classes FunBGCeX names from its profile HMMs count as rule-based calls, `RiPP PP` as
  an ML vote." This was the card's recommendation. Built below (Outcome); if T348's choice 7 changes how icsbgc and
  f-BGM count, follow it here too.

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

## Outcome

Built on `t327-funbgcex-per-gene-core-calls` (T327, `79eb752`), as decision 42 chose (option D).

- **Policy as data** (`src/funsuite_bgc_np/resources/annotation_policies.yaml` P10): `rule_based_miners: [antiSMASH, SMIPS,
  icsbgc, FunBGCeX]`, `ml_miners: [f-BGM]` and a new entry `ml_labels: {FunBGCeX: [RiPP PP]}`, the labels of a
  rule-based miner that are ML votes, with FunBGCeX 1.0.1's source cited beside it (`data/hmm/core/core.hmm`,
  `BGfinder.Core_extractor`, `CoreAnnotation.Annotation` for the profile classes; `data/signal_peptide_model.keras`,
  `BGfinder.RiPPppFinder` for `RiPP PP`). The rule text names FunBGCeX's `RiPP PP` among the ML votes.
- **Code** (`bgc_annotate/reconcile.py`): `core_call_kind(feature_id, p10)` reads a `miner_core_call` row's kind from its
  feature id `<miner>:<label>` (`rule_based`, `ml`, or `None` for a miner neither list names); `call_protein`'s
  `rule_core` / `ml_core` use it, nothing else of P10 changed. `parse_resources` now checks P10: two lists of miner names
  (each once, no colon), no miner in both, `ml_labels` a table whose keys are rule-based miners and whose values are
  non-empty lists of distinct labels; anything else is a `ReconciliationResourceError`. The P10 checks sit after P9's, away
  from T347's P7 block.
- **Tests** (`tests/test_annotation_reconcile.py`, 98 pass): option D on the package's policies (the two genes measured
  here, a FunBGCeX profile class alone and contradicted by a P450 class, the `RiPP PP` vote beside a rule-based call); the
  four options A-D as P10 data giving the card's measured outcomes; `core_call_kind` over a table of feature ids; a mutant
  (the miner-only reading of T279, `ml_labels` ignored) that turns `RiPP PP` into option B's `core_disagreement`; the
  split equal to `context_ingest.LEVELS` (E3 rule-based, E4 ML) and P10's miners equal to every miner whose core calls BGC
  Annotate ingests; 11 malformed P10 entries refused.
- **Docs**: `docs/bgc_annotate.md` §6.2 P10 (as built), §13 item 2 and item 8 (the measured change), §23 item 5;
  `CLAUDE.md`'s sentence that said P10 did not count FunBGCeX's calls.

**Measured** (2026-10-21, *A. fumigatus* Af293 chromosome 6, `NC_007199.1`): `funsuite bgc-annotate` with the twelve default
annotators, every annotator read from its cache, on two APFS copies of T327's annotated tree (`T327/ann/branch`), base code
`git archive` of `79eb752` against this branch's worktree code, `PYTHONHASHSEED=0`, network denied; 6.1 s / 6.0 s and
0.40 GB a side. Every gene whose record changes (13 of 177):

| Gene | BGC | FunBGCeX call | Change |
| --- | --- | --- | --- |
| `AFUA_6G06710` | BGC_004 | `TC (SHC/OSC)` (alone) | role `unknown_conserved` → `scaffold_biosynthesis` (E3, level unchanged), flagged `core_disagreement` (CoreFinder `other`), +2 evidence ids |
| `AFUA_6G00690` | BGC_002 | `RiPP PP` (alone) | flagged `core_ml_only`; role `unknown_conserved` and level E3 unchanged; +1 evidence id |
| `AFUA_6G00460`, `AFUA_6G13950` | BGC_001, BGC_009 | `TC (Pyr4)` | role source names `FunBGCeX:TC (Pyr4)` beside `antiSMASH:terpene`; existing `core_disagreement` lists its row |
| `AFUA_6G07240`, `AFUA_6G13980` | BGC_005, BGC_009 | `PT (UbiA)` | role source names it beside `SMIPS:DMATS`; existing `core_disagreement` lists its row |
| `AFUA_6G03480`, `AFUA_6G08560`, `AFUA_6G09610`, `AFUA_6G09660`, `AFUA_6G09770`, `AFUA_6G13930` | BGC_003, 006, 007, 007, 007, 009 | `NRPS-like`, `NRPS-like`, `NRPS`, `NRPS`, `chimeric TS`, `HR-PKS` | role source names FunBGCeX's call beside antiSMASH's / SMIPS's; +1 evidence id |
| `AFUA_6G12050` (FmqC) | BGC_008 | `NRPS` | its P10 conflict (the reference gives `tailoring`) names `FunBGCeX:NRPS` too; role `tailoring` unchanged |

`AFUA_6G12080` (FmqA, `FunBGCeX:NRPS`), whose role its characterized reference gives, is unchanged. No level changes.
Totals: roles `scaffold_biosynthesis` 12 → 13, `unknown_conserved` 81 → 80; flags `core_disagreement` 5 → 6,
`core_ml_only` 1 → 2, `membership_support_weak` 71 (unchanged); conflicts P1 1, P8 2, P10 1 (unchanged). BGC_004's
`role_counts` gain one scaffold gene and its `unknown_fraction` goes 0.5 → 0.25; no other BGC summary changes. The evidence
tables are byte-identical; `metadata.reconciliation` changes only in the counts, the policies' sha256 and so the
reconciliation version; the exports (`fungi_bgc_annotated*.tsv`, `.gff3`, the cluster GenBank files of BGC_001-007 and
009) follow the gene records. A second run of the branch wrote the same gene and BGC summaries and byte-identical exports.

**Verified:** `python -m pytest -m "not integration" -q` 5072 passed, 80 deselected (568 subtests); `ruff check src
workflow tests` 0 findings. No workflow or web file changed (no snakefmt, `snakemake -n` or web gate needed).

Mergeability with open PR #260 (`t347-p7-abc-domain-order-with-a-source`, P7's ABC order table): `git merge-tree
--write-tree --name-only origin/t347-p7-abc-domain-order-with-a-source HEAD` merges cleanly (no conflicted file); the merged
tree's `tests/test_annotation_reconcile.py` and `tests/test_annotation_context.py` pass (138). The P10 edits stay out of
T347's lines: the P10 checks follow P9's in `parse_resources`, `core_call_kind` follows `informs_level`, the new resource
test is a separate parametrized test, and the docs change §6.2 P10, §13 and §23 item 5, not P7 or §23 items 8 and 10.
