# T690 · antiSMASH's Resfams `resistance` call recorded as a bacterial AMR model hit at E5

**Status:** todo (imported 2026-11-04 from the Claude Science pack as pack id T680, decision 79)

**Feature:** BGC Annotate (Step 2) · resistance submodule · annotator `antismash_harvest` (T267) extended

Zero-cost card, and the one that stops an existing signal being both invisible and over-readable. It is the
first R-track card to land after the decision.

## Why this card exists

antiSMASH 8 already emits a `resistance` gene function on every FunSuite run, derived from Resfams, with no
taxon gate. Today that call is either dropped or absorbed into `antismash_gene_function` without a statement of
what the model set is. A reader who sees "resistance" on a fungal gene has no way to know it came from a
bacterial clinical-AMR profile.

## Evidence

Measured for this pack (`resistance_review.md` §4.4, §6.1); the full numbers are in T689's evidence section:

- antiSMASH 8 runs the 123 Resfams profiles with `hmmscan --cut_ga` and maps **every** hit to
  `GeneFunction.RESISTANCE`, with **no taxon gate**. The database is already installed and version-pinned with
  antiSMASH (20.1 MB, 123 profiles, plus a 21.7 MB pressed index), so this card adds **no download**.
- On fungal protein sets the profiles fire on **0.03–0.33 %** of proteins, and what fires is **ABC transporters
  and MBL-fold biosynthetic enzymes** — in the MIBiG Ascomycota set, 10 ABC transporters plus 3 cluster-resident
  biosynthetic enzymes (endocrocin AFUA_4G00220, fusaric acid FVEG_12526), and nothing else.
- Resfams is distributed by the Dantas Lab; **its licence terms could not be verified from a primary source**.
  Using the copy antiSMASH already installs avoids the question entirely — this card must not vendor or
  redistribute Resfams independently.

## Task

1. New feature type **`bacterial_amr_model_hit`** (owner: this card), gene scope, evidence class
   `imported_tool_output`, **`level_hint` E5 — recorded, never informing a level, never setting a role**, under
   the existing P15 (antiSMASH's bacterial-trained predictions are capped and TTA-style rows never inform).
2. Written by `antismash_harvest` from the antiSMASH `resistance` gene function, with `qualifiers` carrying the
   Resfams profile name and accession, the bitscore, the threshold mode (`--cut_ga`) and the explicit field
   `model_set: "Resfams (bacterial clinical AMR)"`.
3. **The row's own prose is part of the card.** The summary sentence is of the form *"matches bacterial AMR
   profile `<name>`"* and must never read "resistance gene". A unit test asserts the string.
4. The gene's role is unchanged. A BGC-resident ABC transporter keeps `transport` (its TCDB/Pfam evidence),
   which is the correct annotation: efflux pumps are both the commonest real fungal self-protection mechanism
   and the commonest meaningless hit, and without expression or knock-out evidence the two are
   indistinguishable.
5. `docs/bgc_annotate.md` §11 (the antiSMASH harvest) and §9 (fungal applicability) record the model set, the
   measured fungal yield and the reason for E5.

## Files

`src/funsuite_bgc_np/bgc_annotate/antismash_harvest.py`, `src/funsuite_bgc_np/annotation_vocab.yaml`,
`src/funsuite_bgc_np/resources/annotation_policies.yaml`, `src/funsuite_bgc_np/bgc_annotate/reconcile.py`,
`docs/bgc_annotate.md`, `tests/test_annotation_antismash_harvest.py`.

## Acceptance

On a fixture antiSMASH JSON carrying a `resistance` gene function, one `bacterial_amr_model_hit` row is written
at E5 with the profile name and `model_set`; the gene's role and level are byte-identical to the pre-card
values on a copy of the Af293 results tree; the summary string test passes.

Verify: `python -m pytest -m "not integration" -q`; `ruff check src workflow tests`; `npm --prefix web test`; `npm --prefix web run build` (web cards only).

## Board import (2026-11-04)

Imported by the board on 2026-11-04 (decision 79). The pack's provisional ids moved by ten, because T667 and T668 were already board cards: pack T680 is board **T690**, and every pack id in this file is the board's. The pack's README, the two reviews and the measured tables are in [`../claude_science_pack_2026-11-04/`](../claude_science_pack_2026-11-04/README.md); `effector_review.md` and `resistance_review.md` are the reviews the card cites.

Verify first where antiSMASH's `gene_functions` `resistance` goes today: on the recovery head neither `bgc_annotate/antismash_harvest.py` nor `antismash_module_map.yaml` names it, so it is either an `antismash_gene_function` row with no statement of its model set or a mapped-to-other snippet.

## Decided

(empty until the user decides)

## Outcome

(empty until the card is run)
