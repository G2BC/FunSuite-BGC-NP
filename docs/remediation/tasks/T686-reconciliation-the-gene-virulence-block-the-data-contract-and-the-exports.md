# T686 · Reconciliation, the gene `virulence` block, the data contract and the exports

**Status:** done (t686-virulence-reconciliation-contract; policy P19 and the gene `virulence` block, `BgcAnnotationSummary.starship_cargo`, the exports and the served dataset, with the three contract places and the tests; `supported` is gated by T688's release gate, which is data and empty, so it is not reachable until T688 records its measurements; 78 new tests in tests/test_virulence_axis.py (10 of 10 mutants of the rule killed), unit tier 11,887 passed and 2 failed (tests/test_starbase_batch.py ctrl-c tests, order-dependent and passing alone, as T680 and T685 reported), ruff 0, npm test 2,699 passed, build ok; live on two real trees against the previous commit: 0 differing fields outside the block; see Outcome)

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

Binding at the start (decision 79, the user): **D1 = A** (an axis beside the role: the block never changes `role`, `protein_class`, `reaction_class`, `ec` or `level`) and **D3 = B** (a classifier starts at its cap and rises, with no further decision, to the level T688's measured constants give; none exist, so the mechanism reads them as data and applies none). The orchestrator's brief for this card: T688's release gate forbids `supported` until its measurements exist, implemented as data a test can see. The choices below were left to the card and are the card agent's, open to the PI:

- **E5 non-classifier rows.** The card says "candidate when the only positive rows are classifier rows or E4/E5 rows". A non-classifier row at E5 (T680's `context_only` families: NUDIX, LysM, chitin-binding) makes **no association**: E5 is "no informative evidence" (spec §5) and the domains sit overwhelmingly in non-effector proteins, so a candidate would label every NUDIX protein. `policies.P19.candidate_floor` (`E4`) is the one value; `E5` gives the card's literal reading. An E4 non-classifier row is a candidate; the number of E4 claims is not counted (T679: 40 E4 claims on one Af293 gene is one candidate at E4).
- **`unknown` and `both` host contexts need every measurement** (1, 2 and 3) before `supported` may be set (plant: 1 and 2; animal: 1 and 3): the evidence may come from either track. One line of the policies for T688 or the PI to relax.
- **A classifier row is a claim only when its `polarity` is `positive`**; T682 and T683 write `none` on a non-effector call (their rows exist for every protein in scope). A row with no `polarity` makes no claim: nothing is inferred.
- `conflicts_with_tested_negative` is true whenever a tested-negative row exists, as the card says, also when it is the gene's only association. `effector_candidate` is `false` (assessed) on the plant track and `null` elsewhere and when `virulence_families` did not run.
- T681 was merged into the branch as asked: P19 **reads** `policies.virulence.secretion_gate` (the classes it raises for) and refuses a gate that disagrees with `virulence_family_table.family_level`; policies are 1.36.0 (T681 took 1.35.0); T681's section is `docs/bgc_annotate.md` §32.10 and this card's §32.11.

## Outcome

**Built.** `bgc_annotate/virulence_axis.py` (the pure rule, `parse_rule` for `policies.P19`, `assess_gene`, `bgc_cargo`, `run_summary`), P19 in `annotation_policies.yaml` (policies 1.36.0, `reconciliation_version` moves), `reconcile.reconcile(host_context=)` (the runner passes the run's host context; `_apply_caps` is the caps loop of `row_level`, unchanged in behaviour), and the contract: `GeneAnnotation.virulence` (`VirulenceAnnotation`), `BgcAnnotationSummary.starship_cargo` (`BgcStarshipCargo`) in `models.py` -> `web/src/types/bgc.ts` -> `docs/data_dictionary.md` §8.B3 / §8.E22 / §8.K / §8.O -> `dataIngestion.test.mjs`, every field nullable and absent from a report written before the card (the 93 real Af293 summaries of `localizationSecretion.records.json` load unchanged and export nothing of it).

**What it says.** `association` `supported` | `candidate` | `tested_negative` | `none` | `null`; `association_level`; `evidence_kinds` (`curated_reference`, `family`, `classifier`, `secretion`, `cargo_position`); `host_track`; plant-only `effector_candidate`; `predicted_virulence_role` (the strongest family's display name); `reference_*` of the strongest PHI-base claim; `conflicts_with_tested_negative`; `independent_supports` and `correlated_evidence_ids` (correlated sources count once: `correlated_with`, the same PHI-base protein); `association_withheld` (the release gate); `level_raised_by_secretion` (T681's gate records what raised a level); the gene's own cargo row (`cargo_*`, picked by `locus_tags`); `evidence_ids` (a cargo row is not in the gene's own); `summary`. A gene with a cargo row and a claim ends its summary with T685's sentence. `BgcAnnotationSummary.starship_cargo` is T685's BGC row copied. `metadata.reconciliation.virulence` records the host context, the state of each annotator of the axis with the reasons of the ones that did not run, the release gate, the classifier constants (all `null`), the secretion gate, the counts by association and evidence kind; the server's merge copies it into the dataset (`pipeline_runner.virulence_record`), and the gene rows endpoint serves the block's rows.

**Exports.** Gene table, GFF3 and GenBank (`fs_virulence_association`, `fs_virulence_level`, `fs_virulence_evidence_kinds`, `fs_effector_candidate`, `fs_predicted_virulence_role`, written by `gene_annotation_export_facts`, so the cluster GenBanks and the final output's GBK and GFF3 carry them too), the final `genes.tsv` (a gene outside every BGC included); the BGC table, the `gene_cluster` attributes, the final region features and `bgc_summary.tsv` (`starship_element`, `starship_family`, `starship_containment`).

**Verified.** Unit tier (11,887 passed; the 2 ctrl-c tests of `tests/test_starbase_batch.py` fail in the full run and pass alone, as on the base), ruff 0, `npm test` (2,699 passed, 0 failed), `npm run build`; 78 tests in `tests/test_virulence_axis.py`, 10 mutants of the rule killed, the invariant on the trimmed real Af293 tree (every field outside the block, the summary text and the evidence ids is identical with and without PHI-base rows); live: the real Step 0 tree SSB000003.1 (T685's) and the planted PHI-base tree SYN_AFUM (T679's) re-run with real DIAMOND against PHI-base 4.19 at 3 CPUs on this branch and on the previous commit (0 differing fields of 26 and 15 genes, 0 BGC summary differences), the exports and the final output read back. SYN_AFUM by association: unknown host 10 candidate, 3 none (9 of them would be supported with the gate open); plant 6 candidate, 1 tested_negative, 6 none; animal 8 candidate, 1 tested_negative, 4 none; both 10 candidate, 3 none. SSB000003.1 (host both): 1 candidate at E4 (a PHI-base hit to a *Verticillium dahliae* reduced-virulence protein on the Starship machinery gene `SSB000003.1_g00130`, which has no cargo row), 25 none, 23 genes with a cargo row, 1 BGC with its position.

**Not verified.** The classifiers (T682, T683) and TargetP have no annotator yet or no licensed copy: their rows are synthetic in the tests, with the `polarity`, `correlated_with` and `track` qualifiers they must write. No browser render (the web has only types here; the panel is T687).

**Follow-ups.** T682 and T683: write `polarity` (`positive` / `none`), `correlated_with` and `track` on the rows (spec §32.11). T687: reads `virulence`, `starship_cargo` and `metadata.reconciliation.virulence` through `utils/annotationRecord.ts` (no reader yet: the scans pass because no component reads them). T688: records its measurements under `policies.P19.release_gate.measurements` and the classifier constants under `classifier_calibration`; a test of its own must fail while a constant exists without its measurements (the code already ignores such a constant). T694 adds the resistance block beside these in the same contract places.
