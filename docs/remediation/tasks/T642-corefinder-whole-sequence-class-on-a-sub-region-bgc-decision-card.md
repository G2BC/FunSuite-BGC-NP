# T642 · CoreFinder's whole-sequence class names the class of a detector BGC that covers a small part of the sequence (decision card; revisits T614 decision 5)

**Status:** todo (decision needed: D1 below; scientific; proposed by Claude Science 2026-11-01 against `main` `2bfe90fe` (2026-11-01 04:26 CET))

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

## Outcome

(Written by the implementer: what was built, the tests, the live check on a copy, what was not done.)
