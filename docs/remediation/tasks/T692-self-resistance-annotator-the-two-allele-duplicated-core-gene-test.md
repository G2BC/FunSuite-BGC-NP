# T692 · The `self_resistance` annotator: the two-allele duplicated-core-gene test (R2)

**Status:** todo (imported 2026-11-04 from the Claude Science pack as pack id T682, decision 79)

**Feature:** BGC Annotate (Step 2) · resistance submodule · annotator `self_resistance` (default)

The criterion with the real track record, built natively from HMMER plus arithmetic on assets FunSuite
controls. It is the one piece of the ARTS/FunARTS method FunSuite can own outright.

## Why this card exists

Of FunARTS's criteria, the duplication-plus-proximity test is the one with published successes; the
known-resistance-model criterion is bacterial Resfams (T689 evidence 1–3) and the phylogeny criterion is not
implemented by FunARTS at all. Reproducing the duplication test from pinned assets gives FunSuite the useful
half without the 6.57 GB image, the antiSMASH 6 pin or the unversioned bundle.

## Evidence

- The two-allele formulation — a cluster-resident copy **plus** at least one out-of-cluster copy of the same
  conserved gene — is the form with the track record; FRIGG's 72 families use it (`resistance_review.md` §4.3).
- FunARTS's own strict recall of duplication-plus-proximity on its 13 fungal positive controls is **2/13**,
  with four misses attributable to the coarse `ascomycota_odb10` core set. That figure is the number to beat,
  and T691's class-level sets are the intended improvement.
- **This is not a reimplementation of a wrapped tool's core algorithm**: it is HMMER plus copy counting plus an
  interval test, and it carries `method: funsuite-heuristic:two-allele-core-duplication` accordingly (the
  project's rule 1).
- **Duplication is background in fungi.** Lineage-specific expansion of CYP51, SDH, HMG-CoA reductase and the
  transporter families means a copy-number threshold is crossed routinely for reasons unconnected to chemistry.
  Copy-number thresholds alone must not be used; the two-allele condition plus the recorded family is the rule.
- ARTS identified **undefined cluster boundaries** as a principal false-positive source, which is directly
  measurable and is T696 measurement 4.

## Task

1. Annotator `self_resistance`, default, running `hmmsearch` (HMMER 3.4) with the **lineage dataset's own
   per-model score cutoffs** against the sample's predicted proteome — the whole proteome, not only the BGC
   scope, because the out-of-cluster allele is the point.
2. New feature type **`self_resistance_candidate`** (owner: this card), gene scope, evidence class
   `genomic_context`. A row is emitted **only when the two-allele condition holds**: the gene is inside a
   consolidated BGC, it matches a BUSCO model above that model's cutoff, and **at least one further copy of the
   same model lies outside every BGC in the same assembly**.
3. `qualifiers` record, per row: the BUSCO model id, the lineage dataset and its version, the genome-wide copy
   count, the number of in-BGC and out-of-BGC copies, the bitscore of each, **the distance from the gene to
   the nearest region boundary**, and the BGC id. The boundary distance is recorded on every row so T696
   measurement 4 is computable from the output alone.
4. **`level_hint` E3, and the row never sets a role** (T689 D1/D3). It flags the **cluster**, not the gene: the
   gene keeps whatever role its own functional evidence gives it (commonly `tailoring`, `transport` or
   `housekeeping_likely`).
5. **A separate, weaker row for proximity without duplication.** A conserved single-copy gene inside a BGC with
   no second allele gets `feature_type` `bgc_colocation`, **E4**, recorded and never a candidate. This keeps
   the two signals distinguishable in the output instead of collapsing them.
6. **Single-sequence input (T689 D5).** On a Step 0 single-Starship input the out-of-cluster allele is not in
   the input. The annotator emits **no candidate** and records `not_assessable: single_sequence_input` in the
   tool-run record. The call is undefined, not negative, and the report must say which.
7. **No HGT / phylogenetic-incongruence criterion is implemented.** FunARTS does not implement it; in
   Pezizomycotina, and especially in Starship-bearing genomes, incongruence indicates **mobility rather than
   resistance**; and it would add RAxML, MAFFT, trimAl, ASTRAL and RANGER-DTL to the dependency surface for a
   signal with no fungal validation. The card records this as a decided exclusion.
8. **No domain-of-unknown-function mode** (FunARTS's): 369 MB of models producing candidates with no resistance
   evidence of any kind.

## Files

`src/funsuite_bgc_np/bgc_annotate/self_resistance.py`, `src/funsuite_bgc_np/bgc_annotate/runner.py`,
`src/funsuite_bgc_np/annotation_vocab.yaml`, `src/funsuite_bgc_np/defaults.py`,
`workflow/envs/self_resistance.yaml`, `workflow/scripts/adapters/self_resistance.py`,
`workflow/scripts/factory.py`, `src/funsuite_bgc_np/server/pipeline_runner.py`, `docs/bgc_annotate.md`,
`tests/test_annotation_self_resistance.py`.

## Acceptance

On a synthetic assembly with one BUSCO model present twice — once inside a BGC and once outside — exactly one
`self_resistance_candidate` row is written at E3 with both copy coordinates, the copy count and the boundary
distance, and the gene's role is unchanged; with the second copy removed, a `bgc_colocation` row at E4 is
written instead; on a single-sequence Step 0 input neither is written and the run records
`not_assessable: single_sequence_input`. Unit tests use a cut-down 20-model HMM set and run well under a second.

Verify: `python -m pytest -m "not integration" -q`; `ruff check src workflow tests`; `npm --prefix web test`; `npm --prefix web run build` (web cards only).

## Board import (2026-11-04)

Imported by the board on 2026-11-04 (decision 79). The pack's provisional ids moved by ten, because T667 and T668 were already board cards: pack T682 is board **T692**, and every pack id in this file is the board's. The pack's README, the two reviews and the measured tables are in [`../claude_science_pack_2026-11-04/`](../claude_science_pack_2026-11-04/README.md); `effector_review.md` and `resistance_review.md` are the reviews the card cites.

The out-of-cluster allele needs the whole proteome of the assembly, while BGC Annotate's scope is the BGC genes (plus every Step 0 gene since T614). Read the assembly's proteins from the input the consolidation read (`genome_io`) and record the proteome's size and source in the tool run. On a Step 0 input the test is not assessable (D5); T698 plans the host-assembly test.

## Decided

(empty until the user decides)

## Outcome

(empty until the card is run)
