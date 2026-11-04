# T686 · Reconciliation, the gene `virulence` block, the data contract and the exports

**Status:** todo (imported 2026-11-04 from the Claude Science pack as pack id T676, decision 79)

**Feature:** BGC Annotate (Step 2) · virulence submodule · `annotation_reconcile` (T279) + data contract

The card that turns the E-track's evidence rows into one readable per-gene statement, and the only E-track card
that changes the data contract. It lands after T679–T681 and is extended, not rewritten, by T682–T685.

## Why this card exists

T677 D1 decides that virulence is an axis beside the role, not a role. That axis needs a place in
`GeneAnnotation`, a reconciliation policy that fills it, a rule for correlated sources, and a path into every
export. Doing it in one card keeps the four contract places (`models.py`, `web/src/types/bgc.ts`,
`docs/data_dictionary.md`, `web/src/tests/dataIngestion.test.mjs`) in step, as the project requires.

## Task

1. **`GeneAnnotation` gains a `virulence` block** (`VirulenceAnnotation`), every field nullable and absent from
   reports written before this card, following the `gpi_proxy` / `secretion_class` precedent:
   - `association` — `supported` | `candidate` | `tested_negative` | `none` | `null` (not assessed).
   - `association_level` — the E-level of the strongest **positive** row behind it.
   - `evidence_kinds` — the distinct kinds present: `curated_reference`, `family`, `classifier`, `secretion`,
     `cargo_position`. (`structure` is **not** a kind in this pack: T684 is withdrawn. The later 3D package
     adds it as a new kind, which is why this is a list and not a set of booleans.)
   - `host_track` — `plant` | `animal` | `both` | `unknown`, copied from the run's `host_context`.
   - `effector_candidate` — a **boolean, plant track only**, true only when an `effector_specific` family is
     present **and** the secretion class is `classical`. Never set on the animal
     track, where the concept has no reference material (0 of 372 mammalian-host interactions are
     effector-labelled).
   - `predicted_virulence_role` — a free short string from the family entry (`secreted peptidase, MEROPS M36`,
     `CFEM-domain protein`, `GPI-anchored cell-wall protein`), or null.
   - `reference_phenotype`, `reference_species`, `reference_host_kingdom`, `reference_pubmed` — from the
     strongest `phi_hit`, or null.
   - `conflicts_with_tested_negative` — true when a `tested_negative` `phi_hit` is present.
2. **New policy `P19` (virulence axis)** in `annotation_policies.yaml`, versioned bump:
   - `association = supported` needs **one E1–E3 row that is not a classifier**: a `phi_hit` at E2–E3, or an
     `effector_specific` or `virulence_associated` `virulence_family` row.
   - `association = candidate` when the only positive rows are classifier rows (`effector_prediction`,
     `virulence_prediction`) or E4/E5 rows.
   - `association = tested_negative` when the only `phi_hit` rows are tested negatives and no positive family,
     structure or reference row exists.
   - **The virulence axis never changes `role`, `protein_class`, `reaction_class`, `ec` or `level`.** Asserted
     by a contract test. The axis records `association_level` of its own.
   - **Correlated sources are counted once.** Rows carrying `correlated_with` overlapping an already-counted
     source (T682 item 6) add no independent support. The four plant effector classifiers draw positives from
     substantially the same few hundred confirmed effectors, so their agreement measures shared training data;
     the model must record correlated sources as correlated.
   - **Secretion gates strength, never existence** (T681 item 3), restated here as the reconciliation-side rule.
3. **`BgcAnnotationSummary` carries the Starship cargo row of T685** (element id, family, containment,
   `whole_sequence`) beside the gene-level block, so a Starship-borne BGC is visible at cluster level. It
   changes no class, tier, detector or role.
4. `metadata.reconciliation.virulence` records the counts by `association`, by `evidence_kinds`, the
   `host_context` and, when gated tools did not run, the reason — so an absence is explainable from the report
   alone.
5. **Exports.** `fungi_bgc_annotated_genes.tsv` gains `virulence_association`, `virulence_level`,
   `virulence_evidence_kinds`, `effector_candidate` and `predicted_virulence_role`; the annotated GFF3 gains the
   matching `fs_*` attributes; `genes.tsv` in the final output (T636) carries the same columns; and the BGC
   table plus `bgc_summary.tsv` gain `starship_element`, `starship_family` and `starship_containment` from the
   T685 BGC row. A gene outside
   every BGC (the Step 0 Starship case) carries them like any other.
6. The four contract places are changed together, and `docs/data_dictionary.md` documents every new column.
   Reports written before this card must still load unchanged (the project's rule 6), with the block null and
   the reader saying "not recorded", never inferring.

## Files

`src/funsuite_bgc_np/consolidation/models.py`, `src/funsuite_bgc_np/bgc_annotate/reconcile.py`,
`src/funsuite_bgc_np/resources/annotation_policies.yaml`, `src/funsuite_bgc_np/bgc_annotate/export.py`,
`src/funsuite_bgc_np/final_output.py`, `src/funsuite_bgc_np/final_gff3.py`, `web/src/types/bgc.ts`,
`docs/data_dictionary.md`, `web/src/tests/dataIngestion.test.mjs`, `docs/bgc_annotate.md`,
`tests/test_annotation_reconcile.py`, `tests/test_annotation_export.py`.

## Acceptance

A gene with one E3 `phi_hit` and one `virulence_family` row gets `association: supported`, level E3 and both
evidence kinds, with its `role` byte-identical to the pre-card value (asserted against a copy of an existing
results tree); a gene whose only rows are classifier rows gets `candidate`; a gene with only a tested-negative
`phi_hit` gets `tested_negative`; an EffectorP row plus an SSCP-correlated row counts as one support. An
existing Af293 report loads unchanged with the block null.

Verify: `python -m pytest -m "not integration" -q`; `ruff check src workflow tests`; `npm --prefix web test`; `npm --prefix web run build` (web cards only).

## Board import (2026-11-04)

Imported by the board on 2026-11-04 (decision 79). The pack's provisional ids moved by ten, because T667 and T668 were already board cards: pack T676 is board **T686**, and every pack id in this file is the board's. The pack's README, the two reviews and the measured tables are in [`../claude_science_pack_2026-11-04/`](../claude_science_pack_2026-11-04/README.md); `effector_review.md` and `resistance_review.md` are the reviews the card cites.

**Decision 79, T677 D3 = B (the user, against the recommendation: "Allow > E4 once calibrated").** A classifier row starts at its cap (EffectorP 3.0 E4, FunVFPred E5) and reconciliation raises it, with no further decision, to the level T688's measured constants give for that classifier and host track once they exist; until they exist the starting cap holds, and T688's release-gate test enforces that. A classifier still never sets a role (P3), and nothing on the virulence axis touches the role (D1). `association = supported` still needs a row that is not a classifier, whatever its level; a calibrated classifier raises `association_level` only.

T694 changes the same contract places (`models.py`, `bgc.ts`, `data_dictionary.md`, `dataIngestion.test.mjs`, the exports): run it after this card is merged, or expect to merge by hand.

## Decided

(empty until the user decides)

## Outcome

(empty until the card is run)
