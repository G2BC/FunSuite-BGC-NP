# T694 · P6, the BGC-level resistance-candidate block, the data contract and the exports

**Status:** done (branch `t694-resistance-block-contract`, T701 merged in; unit tier, web tests and build green, ruff 0; live on the real Af293 tree: 0 of 1,066 genes and 0 of 53 BGCs differ in any field but the new blocks; not verified: the web view, which is T695's, and a Linux run)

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

Decision 80 (the user, 2026-11-05, in the orchestrator's brief): **antiSMASH's generic rows for a Resfams hit (the `antismash_gene_function` row of the `resist` genefunctions tool and the `antismash_gene_kind` row `resistance`) are capped at E5** like the `bacterial_amr_model_hit` row (R1: an AMR-profile hit informs no level); a policies bump, and it must move no gene of a real record set. Done here (policies 1.37.0).

Choices of the card agent (not the user's): the gene block also carries the bacterial AMR profile (R1) and cites its row so that the gene rows endpoint serves it (T695 reads it there); one export column beyond the card's list, `resistance_candidate_state`, because a count of nothing would read "not assessable" and "not recorded" as zero; a co-location is `candidate: false` (a gene with no R2 row has `null`), and the Step 0 state is a block on every gene of a BGC with `not_assessable_reason`, not a negative.

## Outcome

Built 2026-11-05 on `t694-resistance-block-contract` (base `vr-pack-wave7`, with `t701-busco-eight-datasets-lean-step0` merged in at the orchestrator's request: its renamed lineage statuses are read from the row, never hard-coded; its new section of the spec is renumbered §33.9 and this card's is §33.10, T693's staying §33.8).

**What changed.**

- `bgc_annotate/resistance_block.py` (new, pure): `parse_rule` (policy `P6.candidate_block`, checked when the resources load), `run_state`, `gene_block`, `bgc_block`, `predicted_target`, `run_summary`.
- `consolidation/models.py`: `SelfResistanceAnnotation` (`GeneAnnotation.self_resistance`), `BgcResistanceCandidates` / `ResistanceCandidate` / `PredictedTarget` / `PredictedTargetFamily` and the panel's records (`BgcAnnotationSummary.resistance_candidates`), the export names (`RESISTANCE_GENE_EXPORT_FIELDS`, `BGC_RESISTANCE_EXPORT_FIELDS`) and facts; `web/src/types/bgc.ts`, `docs/data_dictionary.md` (§8.B4, §8.E23-E25, §8.K, §8.O), `web/src/tests/dataIngestion.test.mjs`.
- `resources/annotation_policies.yaml` 1.37.0: P6's `candidate_block`, the two Resfams caps (decision 80), P15's text; `reconcile.py` (the loader's checks and probe of the Resfams rows, `_apply_caps` gained an exact `feature_ids`, the call and `metadata.reconciliation.resistance`).
- Exports: `bgc_annotate/export.py`, `consolidation/etl.py` (BGC table, `gene_cluster` attributes), `final_output.py` (`genes.tsv`, `bgc_summary.tsv`, region qualifiers); the GFF3 and GenBank take the `fs_*` names from `gene_annotation_export_facts`. `server/annotation_rows.py` serves the rows the gene block cites; `server/pipeline_runner.py` copies the run record into the dataset.
- Docs: `docs/bgc_annotate.md` §6.2 P6 and P15, §33.5, new §33.10; `README.md`, `CLAUDE.md`, `CHANGELOG.md`.
- Tests: `tests/test_resistance_block.py` (75: the contract and its mutants, the blocks, the exports, the real annotator on the synthetic genome, the trimmed real Af293 chromosome 6), two existing tests updated (T690's gene comparison now excludes the new block; the reconcile mutant test also accepts a refusal at load; the P15 test splits the Resfams case).

**Verified.** Live on the real Af293 tree: T692's 53 BGCs (the annotator re-reading its kept hits on the pre-merge commit, 2.1 s; the real search once on the merged head, 150.7 s, 3.1 GB) give 17 candidates in 14 BGCs and 128 co-locations, `predicted_target` on none (no Af293 candidate is in a panel family), 0 genes with `resistance_immunity`, and **0 of 1,066 genes and 0 of 53 BGC summaries differ in any field but the new blocks** against T692's pre-card report (role, level, class and EC identical for all 1,066; the gene table, BGC table, GFF3 and GenBank identical in every column the base wrote). Decision 80 on T690's real Af293 antiSMASH JSON (61 BGCs): the two Resfams genes keep role and level (E3), their summaries count one support item fewer, nothing else moves. Numbers and the commands are in `docs/bgc_annotate.md` §33.10.

**Not verified / follow-ups.** The web view (T695) is not built. No Linux run. T692's kept cache is no longer served after the merge of T701 (its dataset record moved the cache key), so the live check on the merged head ran the real search once (see §33.10).
