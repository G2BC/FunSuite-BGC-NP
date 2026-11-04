# T693 · A curated fungal self-resistance target panel: the interpretation layer that does not exist anywhere

**Status:** todo (imported 2026-11-04 from the Claude Science pack as pack id T683, decision 79)

**Feature:** BGC Annotate (Step 2) · resistance submodule · curated resource + annotator extension

The highest-value new asset identified by the resistance review, and the card that makes T692's output readable
by a mycologist.

## Why this card exists

T692 can say *"duplicated BUSCO `123456at4890` inside BGC_017"*. What a user needs is *"duplicated CYP51
paralogue inside BGC_017, a configuration documented in the restricticin and lanomycin clusters"*. The panel's
purpose is **interpretation, not detection** — BUSCO already detects most of these proteins. No released model
set covers the fungal self-resistance target families, and building one is feasible.

## Evidence

`resistance_review.md` §3.3, §9.4:

- **No released model set** covers CYP51/ERG11, β-1,3-glucan synthase, succinate dehydrogenase subunits,
  HMG-CoA reductase, β-tubulin, methionine aminopeptidase, IMPDH, DHAD, acetolactate synthase, the proteasome
  β-subunits or the aminoacyl-tRNA synthetases **as fungal self-resistance target families**. This is the one
  component of the FunARTS method that cannot be sourced; it has to be built.
- The documented fungal target–resistance pairs number **fifteen to twenty**, by the review's own judgement of
  what counts as demonstrated — a stricter or looser reading moves it by several entries either way, so the
  panel must record the evidence type per entry rather than assert a count.
- FunSuite already curates one such pair: the CYP51 self-resistance copies of the restricticin and lanomycin
  clusters are in `resources/p450/housekeeping.yaml` as `bgc_self_resistance`, each with the PubMed ids that
  report it, and `build_housekeeping.py` **refuses an entry whose UniProt FUNCTION does not say so**. That
  curation pattern is the model for this panel and the P450 entries must be reconciled with it, not duplicated.

## Task

1. `resources/resistance/self_resistance_targets.yaml`: one entry per target family, each carrying the family
   name, the enzyme and its EC where defined, the identifying Pfam/InterPro accessions, the **compound** whose
   target it is, the **producing species**, the **primary reference with a resolvable DOI and PubMed id**, and
   an **evidence type** (`experimental_self_resistance`, `inferred_from_cluster_content`, `target_only`).
   Twenty families is a realistic first version. **No entry without a reference**, and a build-time check in
   the style of `build_housekeeping.py` that refuses an entry whose cited reference does not support it.
2. The existing `bgc_self_resistance` CYP51 entries of `resources/p450/housekeeping.yaml` are **referenced, not
   copied**: the panel points at them and the P450 annotator's behaviour (T278) is unchanged.
3. A `self_resistance_target` qualifier added to T692's rows: when a candidate's protein matches a panel
   family, the row gains `target_family`, `documented_compound`, `documented_species`, `evidence_type` and the
   reference. **The level does not change** — the panel interprets, it does not strengthen.
4. **The panel never creates a candidate on its own.** A panel match without the two-allele condition is not a
   candidate; it is an ordinary gene of that family. Asserted by a test.
5. A `predicted_target` field on the BGC-level block (T694) populated from the panel, worded as a
   *configuration documented elsewhere*, never as a mode-of-action claim for this cluster: R3 is not computable
   (T689 D1).
6. `docs/bgc_annotate.md` gains the panel section with the entry schema and the curation rule.

## Files

`src/funsuite_bgc_np/resources/resistance/self_resistance_targets.yaml`,
`src/funsuite_bgc_np/resources/resistance/build_self_resistance_targets.py`,
`src/funsuite_bgc_np/bgc_annotate/self_resistance.py`, `src/funsuite_bgc_np/annotation_vocab.yaml`,
`docs/bgc_annotate.md`, `tests/test_annotation_self_resistance_targets.py`.

## Acceptance

Every panel entry has a resolvable DOI and a PubMed id, checked by a unit test; a two-allele candidate whose
protein matches the CYP51 entry gains `target_family: CYP51/ERG11` with the restricticin and lanomycin
references and **the same E3 level** as before; a panel match without a second allele produces no candidate.

Verify: `python -m pytest -m "not integration" -q`; `ruff check src workflow tests`; `npm --prefix web test`; `npm --prefix web run build` (web cards only).

## Board import (2026-11-04)

Imported by the board on 2026-11-04 (decision 79). The pack's provisional ids moved by ten, because T667 and T668 were already board cards: pack T683 is board **T693**, and every pack id in this file is the board's. The pack's README, the two reviews and the measured tables are in [`../claude_science_pack_2026-11-04/`](../claude_science_pack_2026-11-04/README.md); `effector_review.md` and `resistance_review.md` are the reviews the card cites.

## Decided

(empty until the user decides)

## Outcome

(empty until the card is run)
