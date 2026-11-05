# T679 · The `phibase` annotator: virulence-phenotype homology transfer, kept apart from function transfer

**Status:** todo (imported 2026-11-04 from the Claude Science pack as pack id T669, decision 79)

**Feature:** BGC Annotate (Step 2) · virulence submodule · annotator `phibase` (default)

The search half of T678. A DIAMOND search of the scope's proteins against the pinned PHI-base partitions,
emitting a new feature type `phi_hit` that transfers a **virulence phenotype**, never a function.

## Why this card exists

PHI-base must not be added as a fifth database of `reference_homology` (T270). T270's `ref_hit` rows transfer
*function* and feed P1, the reaction-class and protein-class machinery; a PHI-base record states that deleting a
gene changed a pathogen's virulence, which is a **phenotype of a mutant**, not a molecular function. Folding the
two together would let "reduced virulence in *Fusarium graminearum*" set a biosynthetic class. A separate
annotator and a separate feature type keep the two axes apart, which is the whole point of D1 in T677.

## Evidence

- Phenotype distribution within Pezizomycotina in the pinned release: `reduced virulence` 4,025 interactions,
  `unaffected pathogenicity` 2,602, `loss of pathogenicity` 790, `effector (plant avirulence determinant)` 611,
  `increased virulence (hypervirulence)` 311, `lethal` 142.
- `unaffected pathogenicity` is **2,602 interactions of tested negatives** — genes assayed and found not to
  matter. These are the most valuable rows in the file and must be transferred as such, not discarded: a hit to
  a tested-negative reference is evidence *against* a virulence association.
- Mammalian-host Pezizomycotina: 372 interactions / 258 distinct proteins / 13 species; 182 carrying `reduced
  virulence` or `loss of pathogenicity`; **0** effector-labelled.
- A pipeline claim for a human-pathogen gene is defensible at E1–E2 only in the form *"homologous to a PHI-base
  protein with phenotype reduced virulence / loss of pathogenicity in <species> on a mammalian host"*
  (`effector_review.md` §5.7).

## Task

1. New feature type **`phi_hit`** (owner: this card), gene scope, evidence class `sequence_similarity`,
   annotator `phibase`, added to `annotation_vocab.yaml` and `docs/bgc_annotate.md` §4.1 in T677's bump.
2. One DIAMOND search per enabled partition over the scope's distinct sequence keys, through the runner's cache
   like every other annotator. Under `host_context` `plant` or `animal` only that partition is searched; under
   `both` or `unknown` both are, and the row records which.
3. `qualifiers` carry, per hit: `phi_base_id`, `pathogen_species`, `pathogen_taxid`, `host_species`,
   `host_kingdom`, `phenotype`, `pubmed`, `same_genus` (the query organism's genus equals the reference's, from
   the pinned NCBI taxdump), `host_dual`, and `tested_negative: true` for an `unaffected pathogenicity`
   reference. `identity`, `q_coverage`, `t_coverage`, `evalue` and `score` use the standard columns.
4. **`level_hint` by the rule below**, which reconciliation (T686) may cap but not raise:
   - `E2` — phenotype `loss of pathogenicity` or `effector`, identity ≥ the policy floor, both coverages ≥ the
     policy floor, **and** `same_genus`. (`E1` is reserved: see item 5.)
   - `E3` — the same phenotypes cross-genus, or `reduced virulence` / `increased virulence` at any distance.
   - `E4` — an alignment below the identity or coverage floor.
   - A `tested_negative` row is **E3 evidence against** and is never a positive vote; it is recorded with
     `polarity: negative` and reconciliation reports it in the gene's summary.
5. **`E1` is not claimed by this annotator at first release.** Rationale: FunSuite's E1 means a characterized
   reference whose *function* is experimentally shown (§5); a knock-out phenotype is experimental evidence of a
   *contribution to virulence*, which is a different claim. Whether a within-genus `loss of pathogenicity`
   transfer earns E1 on the virulence axis is a measurement T688 makes and a policy bump then applies.
6. The identity, coverage and bitscore floors are **named constants** in
   `TOOL_DEFAULTS["bgc_annotate"]["phibase"]`, starting at the T270 values and calibrated by T688 separately
   for the plant and animal tracks and for within- vs cross-genus transfer (T688 measurement 1).
7. One tool-run record per partition searched, with `db_version` = the pinned release tag.

## Files

`src/funsuite_bgc_np/bgc_annotate/phibase.py`, `src/funsuite_bgc_np/bgc_annotate/runner.py`,
`src/funsuite_bgc_np/annotation_vocab.yaml`, `src/funsuite_bgc_np/defaults.py`,
`workflow/scripts/adapters/phibase.py`, `workflow/scripts/factory.py`,
`src/funsuite_bgc_np/server/pipeline_runner.py`, `docs/bgc_annotate.md`,
`tests/test_annotation_phibase.py`.

## Acceptance

On a fixture of 10 proteins with a planted PHI-base homologue, the annotator writes one `phi_hit` row per hit
with the qualifiers above; a `tested_negative` reference gives a `polarity: negative` row; a cross-genus
`loss of pathogenicity` hit is hinted E3 and a within-genus one E2; no row carries E1. Unit tests use a
cut-down database and run well under a second.

Verify: `python -m pytest -m "not integration" -q`; `ruff check src workflow tests`; `npm --prefix web test`; `npm --prefix web run build` (web cards only).

## Board import (2026-11-04)

Imported by the board on 2026-11-04 (decision 79). The pack's provisional ids moved by ten, because T667 and T668 were already board cards: pack T669 is board **T679**, and every pack id in this file is the board's. The pack's README, the two reviews and the measured tables are in [`../claude_science_pack_2026-11-04/`](../claude_science_pack_2026-11-04/README.md); `effector_review.md` and `resistance_review.md` are the reviews the card cites.

`same_genus` and the host track need the query organism and the host context: read the organism with the taxon relation of `reference_homology` (`taxon_relation.py`, T437) and the host context from T677.

## Decided

(empty until the user decides)

## Outcome

(empty until the card is run)
