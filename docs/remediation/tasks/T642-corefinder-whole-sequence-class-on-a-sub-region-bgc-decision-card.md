# T642 · CoreFinder's whole-sequence class names the class of a detector BGC that covers a small part of the sequence (decision card; revisits T614 decision 5)

**Status:** done (t637-corefinder-windows, first commit; the window clause with T637, second commit; unit tests green (641 passed in the CoreFinder, consolidation, BGC Annotate-context and step-status modules), ruff 0; live check on a copy of the SSB000756.1 reference tree: BGC_001 `Terpene` becomes `Other` with CoreFinder's Terpene kept as evidence; the web wording of the evidence-only class stays with the web card)

**Feature:** BGC Mining · consolidation (`consolidation/etl.py` `corefinder_names_the_class`, line 342; `integrate_corefinder_sequence_results`)

T614 decision 5 (the user, 2026-10-31, answer "Yes, for detector BGCs") lets CoreFinder's class for the whole sequence become a tool prediction of a BGC a detector called and, when its detectors said `Other`, its class. That is how a genome input's BGC takes its cluster's answer. The analogy has a gap. For a genome input, CoreFinder's input is the cluster itself. With Step 0 it is the whole Starship (or, after T637, a window), so the class describes many genes the BGC does not contain.

## Evidence

- SSB000756.1 (run at `main` `2bfe90fe` (2026-11-01 04:26 CET)): CoreFinder ran once over the 35-CDS sequence and returned `raw_class` Terpene. `BGC_001_SSB000756.1` covers 19,996-20,978, a single gene (g00090, a DDE transposase; see T641). It took that class: its tool predictions are f-BGM (`Other`, 0.0006) and `CoreFinder` (`scope` whole_sequence, 1-62,273, `class_replaced: true`), and its consensus class is Terpene.
- The final output reports `classes = Terpene=1` (`genome_summary.tsv`), `bgc_classes = Terpene` (`starship_summary.tsv`) and a region `/product="Terpene"` (GenBank).
- T614's Outcome noted the same for SSB000352.1.

## Decision

**D1 · CoreFinder's class when its input is larger than the BGC.**

- **A (recommended):** when CoreFinder's input is the whole sequence, or a window of it (T637), and the BGC covers only part of that input, CoreFinder's class is kept as evidence. It is a tool prediction with its scope and span, `class_replaced: false`, and it never names the BGC's class. The BGC keeps its detectors' class. This is what T611 already does for the whole-sequence BGC.
- **B:** the class may name the BGC's class only when CoreFinder labels at least one gene of that BGC `biosynthetic`.
- **C:** keep decision 5 as it is.

## Task (after the decision)

1. `corefinder_names_the_class` (or its sequence-scope caller) applies D1 and records the reason (`class_kept_as_evidence: input larger than the BGC`) in the tool prediction's metadata.
2. `docs/bgc_mining.md` §2.3 and `docs/data_dictionary.md` state the rule. The web's class wording reads the record (`utils/annotationRecord.ts`, the consensus class helpers).
3. Tests (unit tier, the BGC-Finder stand-in): a 35-CDS sequence with a one-gene detector BGC whose detectors said `Other` keeps `Other` under A. A genome input's cluster-scope run still names the class (decision 5 unchanged for cluster scope).

## Files

`src/funsuite_bgc_np/consolidation/etl.py`, `tests/test_step0_every_protein.py` (or a new module), `docs/bgc_mining.md`, `docs/data_dictionary.md`.

## Acceptance

A re-consolidated copy of `results/SSB000756.1` (CoreFinder's kept run reused) gives BGC_001 class `Other` with the CoreFinder Terpene evidence kept, if T641 does not remove the BGC first. Genome inputs are unchanged.

Verify: `python -m pytest -m "not integration" -q`; `ruff check src workflow tests`.

## Decided

**D1 = B, "Only with a biosynthetic gene"** (the user, 2026-11-01). When CoreFinder's input is larger than the BGC (the whole sequence now, a window of it after T637), its class may name the BGC's class (decision 5 of T614, `class_replaced`) only when CoreFinder labels at least one gene of that BGC exactly `biosynthetic` (not `biosynthetic-additional`). Otherwise CoreFinder's answer is recorded as evidence (a tool prediction with its scope and span, `class_replaced: false`, `class_kept_as_evidence: CoreFinder labelled no gene of this BGC biosynthetic`) and the BGC keeps its detectors' class. A genome input (cluster scope) is unchanged. With windows (T637): the class used is that of the window holding the BGC's `biosynthetic` genes; if those genes lie in windows whose classes differ, no class is named (evidence only, reason recorded). The whole-sequence BGC stays evidence only (T611, unchanged).

## Outcome

(Implemented 2026-11-01 on `t637-corefinder-windows`, first commit; T637 follows on the same branch.)

**What was built.** `ConsolidationEngine.integrate_corefinder_sequence_results` (`consolidation/etl.py`) applies D1 = B to every BGC a detector called: CoreFinder's class may replace the BGC's `Other` only when CoreFinder labelled at least one gene of that BGC exactly `biosynthetic` (`biosynthetic-additional` does not count). Otherwise the `CoreFinder` entry stays in `tool_predictions` as evidence, with its scope and span (`whole_sequence`, the sequence's), `class_replaced: false` and the new `metadata.class_kept_as_evidence` = `CLASS_KEPT_NO_BIOSYNTHETIC_GENE` (`CoreFinder labelled no gene of this BGC biosynthetic`), and the BGC keeps its detectors' class. A BGC no detector called is still evidence only (T611, unchanged). The cluster-scope run of a genome input (`integrate_corefinder_results`) is untouched: decision 5 stands there, and a test pins it.

**Tests** (`tests/test_step0_every_protein.py`, `TestCoreFinderNamesTheClassOnlyWithABiosyntheticGene`, real consolidation of the Step 0 sample with the BGC-Finder stand-in, each well under a second): a one-gene detector BGC whose detectors said `Other` keeps `Other` when CoreFinder labels its gene `other` or `biosynthetic-additional` (entry recorded with the reason and the sequence's span) and takes `Terpene` when the gene is `biosynthetic`; a cluster-scope run names the class whatever the labels.

**Live check on a copy** (`scratch/t637/live/SSB000756.1`, a copy of the reference tree; `funsuite consolidate --from-gene-prediction --skip-mibig-blast --cpus 2`, which reused CoreFinder's kept run: no tool was run): CoreFinder labelled no gene `biosynthetic` in the 35-CDS sequence (two `biosynthetic-additional`, the rest `other`), and `g00090`, the BGC's one gene, is `other`. Before: `BGC_001` class `Terpene`, `class_replaced: true`. After: `BGC_001` class `Other`, `class_summary` `{Other: 1}`, CoreFinder `Terpene` kept as evidence (`class_replaced: false`, `class_kept_as_evidence` as above). T641 (f-BGM one-gene call becomes evidence) is another agent's and may remove the BGC before this applies.

**Windows.** The window clause of D1 (the class of the window holding the BGC's `biosynthetic` genes; no class when those windows' classes differ) is implemented with T637, in the next commit (`class_kept_as_evidence` then names the windows and their classes).

**Not done.** The web's wording of the class (`utils/annotationRecord.ts`, the consensus class helpers) is the web card's: the record is `tool_predictions[CoreFinder].metadata.class_kept_as_evidence`.
