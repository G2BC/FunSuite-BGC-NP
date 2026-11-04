# T684 · WITHDRAWN · Foldseek structural effector-family assignment

**Status:** withdrawn (the user, 2026-11-04: Foldseek and the other 3D resources are a separate later package; kept for its evidence, imported as pack id T674, decision 79)

**Feature:** BGC Annotate (Step 2) · virulence submodule · structural evidence (deferred)

## Why it was withdrawn

The user's instruction of 2026-11-04: *"After this package of effectors and resistance, I'll address foldseek
and other 3D resources. Exclude this, for now."* Structural search is deferred to a separate, later package
covering Foldseek and the other 3D resources together, rather than entering the virulence submodule piecemeal.

## What the evidence said, kept for that later package

So the work is not lost when the 3D package is written:

- Fungal effectors are defined by fold far more than by sequence, and **Pfam cannot do structural-family
  assignment for them**: the MAX family has **5** Pfam matches (PF23364) against 77 validated orthogroups in
  *Pyricularia oryzae* alone; ToxA (PF11584) has 39. This is the gap structure fills, and nothing in the
  present pack fills it.
- **Foldseek** `10-941cd33` (2025-01-19), GPL-3.0, Bioconda with **osx-arm64** builds, **CPU-only**
  (van Kempen et al. 2023, *Nature Biotechnology*, doi:10.1038/s41587-023-01773-0) is the realistic engine; the
  reference-set download is tens to hundreds of megabytes.
- **Local folding of the query secretome is not an option** and partly not permitted: AlphaFold2 v2.3.2 needs a
  GPU and terabyte-scale databases; **AlphaFold3 v3.0.5** (2026-10-30) has application-gated parameters that
  cannot be redistributed or fetched anonymously, breaking FunSuite's rule 2; ColabFold v1.6.3 needs a
  **run-time** MSA server, which the same rule forbids. ESMFold on a shortlist is feasible at the margin, but
  `facebookresearch/esm` is archived (last push 2024-02-07).
- The reference set would have to be **built in two host-specific halves** — plant (MAX, ToxA-like, FOLD, LARS,
  RALPH, LysM/Ecp6, NLP/NPP1, cerato-platanin, Hce2, KP4/KP6, knottins) and human/animal (the *Asp f* allergen
  series, dermatophyte subtilisins S08 and fungalysins M36, CFEM proteins, fungal LysM proteins, *Histoplasma*
  Cbp1, *A. fumigatus* biofilm-associated virulence factors) — because a blended set would silently give
  plant-track coverage to human-track queries. That set does not exist today and is real work.

Full argument: `evidence/effector_review.md` §7 and §11.4.

## Consequences for the rest of the pack, already applied

- T686 does not carry a `structure` evidence kind and `effector_candidate` does not read a structural hit.
- T688 has five measurements, not six: the Foldseek reference-set coverage measurement is deferred with this
  card.
- T680 notes the structural-assignment gap as open, pointing at the later 3D package rather than at this card.

## Board import (2026-11-04)

Imported by the board on 2026-11-04 (decision 79). The pack's provisional ids moved by ten, because T667 and T668 were already board cards: pack T674 is board **T684**, and every pack id in this file is the board's. The pack's README, the two reviews and the measured tables are in [`../claude_science_pack_2026-11-04/`](../claude_science_pack_2026-11-04/README.md); `effector_review.md` and `resistance_review.md` are the reviews the card cites.

Kept as the record of the evidence for the later Foldseek / 3D-resources package. Nothing is built from it.

## Outcome

Withdrawn before implementation. No branch, no commit.
