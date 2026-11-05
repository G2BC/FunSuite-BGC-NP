# T694 · P6, the BGC-level resistance-candidate block, the data contract and the exports

**Status:** todo (imported 2026-11-04 from the Claude Science pack as pack id T684, decision 79)

**Feature:** BGC Annotate (Step 2) · resistance submodule · `annotation_reconcile` (T279) + data contract

Turns the R-track's rows into one per-cluster statement and makes the P6 change real in code. The asymmetry
with the E-track is deliberate: the resistance signal attaches to the **BGC**, not to the gene.

## Why this card exists

The duplication criterion is good at prioritising clusters and bad at assigning gene roles, because the same
observation is consistent with self-resistance, with biosynthetic recruitment and with ordinary paralogy. The
contract has to put the finding where it belongs.

## Task

1. **P6 is rewritten** per T689 D3: *`resistance_immunity` needs a confirmed E1 reference whose own role is
   resistance. No computational duplication, proximity or AMR-model signal sets this role; such evidence
   populates the BGC-level resistance-candidate block and the gene's `self_resistance` fields, never the role.*
   The FunARTS clause is deleted. Policies version bump.
2. **`BgcAnnotationSummary` gains a `resistance_candidates` block**: the list of candidate genes with their
   BUSCO model, copy counts, boundary distance and, where the panel matched, `target_family`,
   `documented_compound`, `documented_species`, `evidence_type` and the reference; plus `predicted_target`
   (T693 item 5), worded as a documented configuration and never as this cluster's mode of action.
3. **`GeneAnnotation` gains a small `self_resistance` block** — `candidate: bool`, `busco_model`,
   `copies_total`, `copies_outside_bgc`, `nearest_boundary_distance`, `target_family`, `not_assessable_reason`
   — all nullable, absent from earlier reports.
4. **A contract test asserts that no row of `bacterial_amr_model_hit`, `self_resistance_candidate` or
   `bgc_colocation` can produce `role: resistance_immunity`.** This is the central guarantee of the R-track and
   must fail loudly if a future change breaks it.
5. **Exports.** `fungi_bgc_annotated.tsv` (the BGC table) gains `resistance_candidate_count` and
   `resistance_candidate_genes`; `fungi_bgc_annotated_genes.tsv` and the final-output `genes.tsv` gain
   `self_resistance_candidate`, `busco_model` and `target_family`; the annotated GFF3 gains the matching
   `fs_*` attributes. `bgc_summary.tsv` gains `resistance_candidates`.
6. The four contract places change together; `docs/data_dictionary.md` documents every column; reports written
   before this card load unchanged with the blocks null and the reader saying "not recorded", never inferring.

## Files

`src/funsuite_bgc_np/consolidation/models.py`, `src/funsuite_bgc_np/bgc_annotate/reconcile.py`,
`src/funsuite_bgc_np/resources/annotation_policies.yaml`, `src/funsuite_bgc_np/bgc_annotate/export.py`,
`src/funsuite_bgc_np/final_output.py`, `src/funsuite_bgc_np/final_gff3.py`, `web/src/types/bgc.ts`,
`docs/data_dictionary.md`, `web/src/tests/dataIngestion.test.mjs`, `docs/bgc_annotate.md`,
`tests/test_annotation_reconcile.py`, `tests/test_annotation_export.py`.

## Acceptance

A BGC with one two-allele candidate reports it in `resistance_candidates` with the copy counts and boundary
distance, while the gene's role is unchanged; the contract test proving no R-track row can set
`resistance_immunity` passes; an existing Af293 report loads unchanged with the blocks null; on a copy of an
existing results tree every pre-card role and level is byte-identical.

Verify: `python -m pytest -m "not integration" -q`; `ruff check src workflow tests`; `npm --prefix web test`; `npm --prefix web run build` (web cards only).

## Board import (2026-11-04)

Imported by the board on 2026-11-04 (decision 79). The pack's provisional ids moved by ten, because T667 and T668 were already board cards: pack T684 is board **T694**, and every pack id in this file is the board's. The pack's README, the two reviews and the measured tables are in [`../claude_science_pack_2026-11-04/`](../claude_science_pack_2026-11-04/README.md); `effector_review.md` and `resistance_review.md` are the reviews the card cites.

Run after T686 is merged (the same contract places), or expect to merge by hand.

## Decided

(empty until the user decides)

## Outcome

(empty until the card is run)
