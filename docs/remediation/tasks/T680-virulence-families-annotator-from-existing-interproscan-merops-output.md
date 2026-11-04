# T680 · The `virulence_families` annotator: effector- and virulence-associated families from output the pipeline already has

**Status:** todo (imported 2026-11-04 from the Claude Science pack as pack id T670, decision 79)

**Feature:** BGC Annotate (Step 2) · virulence submodule · annotator `virulence_families` (default)

The cheapest card in the pack: a curated query over the InterProScan, MEROPS and dbCAN rows Step 2 already
writes. No new tool, no new download, no new licence question.

## Why this card exists

FunSuite already runs InterProScan 6 over every protein in scope, so Pfam/InterPro evidence for
virulence-associated families is already on disk and simply not read as such. On the human/animal track, where
no validated effector predictor exists, family evidence plus curated homology is **the only defensible
machinery** (`effector_review.md` §5.7).

## Evidence

Protein-match counts measured from the InterPro API on 2026-11-04 (Pfam 38.2; InterPro 110.0, released
2026-09-03); the full table is `effector_pfam_entries.tsv` in this pack:

| Pfam | Name | InterPro | Protein matches | Track |
|---|---|---|---|---|
| PF05730 | CFEM domain | IPR008427 | 14,313 | both |
| PF01476 | LysM domain | IPR018392 | 146,382 | both |
| PF30480 | Secreted LysM effector, N-terminal | IPR063594 | 1,612 | both |
| PF25139 | Secreted LysM effector LysM14, C-terminal | IPR057277 | 349 | both |
| PF00187 | Chitin recognition protein | IPR001002 | 12,271 | both |
| PF01185 | Fungal hydrophobin | IPR001338 | 5,464 | both |
| PF06766 | Fungal hydrophobin 2 | IPR010636 | 1,671 | both |
| PF08881 | CVNH domain | IPR011058 | 4,521 | both |
| PF12296 | Hydrophobic surface binding protein A | IPR021054 | 3,919 | both |
| PF11327 | Egh16-like virulence factor | IPR021476 | 3,135 | both |
| PF07249 | Cerato-platanin | IPR010829 | 2,212 | both |
| PF09044 | Kp4 killer toxin | IPR015131 | 916 | both |
| PF05630 | Necrosis inducing protein (NPP1) | IPR008701 | 4,672 | plant |
| PF08995 | Necrosis inducing protein-1 | IPR015087 | 39 | plant |
| PF14856 | Hce2 (Ecp2-like) | IPR029226 | 1,843 | plant |
| PF11584 | Host-selective toxin ToxA | IPR021635 | **39** | plant |
| PF18224 | ToxB N-terminal domain | IPR041450 | 120 | plant |
| PF18661 | Avirulence effector AvrLm4-7 | IPR040621 | 53 | plant |
| PF11529 | *Melampsora lini* AvrL567-A | IPR021608 | 13 | plant |
| PF23364 | MAX effector | IPR057100 | **5** | plant |
| PF00293 | NUDIX domain | IPR000086 | 252,948 | context only |

Two opposite readings, both of which must be encoded:

- **The effector-*specific* entries are tiny.** ToxA has 39 matches; MAX — the best-studied structural effector
  family, with 77 validated orthogroups in *Pyricularia oryzae* alone (Lahfa et al. 2024) — has **five**. Pfam
  cannot do structural-family assignment for effectors; the HMMs do not exist. **That gap stays open in this
  pack:** structural search is deferred to the separate Foldseek / 3D-resources package the user will address
  next (T684, withdrawn 2026-11-04).
- **The effector-*associated* families are large and usable.** CFEM is a fungal-specific eight-cysteine domain
  of proteins implicated in pathogenesis (Kulkarni et al. 2003, doi:10.1016/S0968-0004(03)00025-2); CFEM
  proteins manipulate host immunity in *Verticillium dahliae* (Wang et al. 2022,
  doi:10.1186/s12915-022-01254-x) and a CFEM effector targets NIMIN2 (Shang et al. 2023, doi:10.1111/pbi.14166).
- **PF11917 (DUF3435)** in the same scan is the Starship captain domain FunSuite already uses (T621): one scan,
  two purposes, and the captain keeps its existing `starship_machinery` role untouched.
- Peptidases: MEROPS **S08** subtilisins and **M36** fungalysins are canonical dermatophyte and *Aspergillus*
  virulence classes — direct, family-level human-track evidence (`effector_review.md` §5.7, §8.2).

## Task

1. A curated resource `resources/virulence/virulence_families.yaml`: one entry per family with its Pfam and
   InterPro accessions, the display name, the **track** (`plant` | `animal` | `both`), the **class**
   (`effector_specific` | `virulence_associated` | `context_only`), the measured protein-match count with the
   date it was read, and at least one primary reference (DOI) for the virulence association. Every entry in the
   table above, plus MEROPS S08 and M36 by family id. No entry without a reference.
2. New feature type **`virulence_family`** (owner: this card), gene scope, evidence class
   `sequence_model_match`, written from the existing `domain` / `peptidase_family` / `cazy_family` rows — never
   from a new scan. The row's `feature_id` is the Pfam or MEROPS id; `qualifiers` carry `family_class`, `track`,
   `source_feature_type` and the source row's `evidence_id`, so the provenance chain is explicit.
3. **Level hints**, applying the review's rule that domain presence means nothing without secretion and size:
   - `E2` — an `effector_specific` family **and** the gene's `secretion_class` is `classical` (T681).
   - `E3` — an `effector_specific` family without classical secretion, or any `virulence_associated` family.
   - `E5` — a `context_only` family (NUDIX, bare LysM, bare chitin-binding). Recorded, never informing a level.
4. Plant-track entries are emitted only under `host_context` `plant` or `both` (T677 D2); under `unknown` they
   are not written and the tool-run record says why.
5. **No SSCP rule is implemented.** A "small, secreted, cysteine-rich" flag is explicitly out of scope: it is
   E5 by T677 D3, and EffectorP's features *are* size, cysteine content and charge, so carrying both would be
   double-counting (`effector_review.md` §11.5 item 4).

## Files

`src/funsuite_bgc_np/bgc_annotate/virulence_families.py`,
`src/funsuite_bgc_np/resources/virulence/virulence_families.yaml`,
`src/funsuite_bgc_np/annotation_vocab.yaml`, `src/funsuite_bgc_np/bgc_annotate/runner.py`,
`workflow/scripts/adapters/virulence_families.py`, `workflow/scripts/factory.py`,
`docs/bgc_annotate.md`, `tests/test_annotation_virulence_families.py`.

## Acceptance

On a fixture carrying a PF05730 domain row and a classical secretion class, one `virulence_family` row is
written at E3 (`virulence_associated`); a PF11584 row with classical secretion gives E2; a PF00293 row gives
E5; under `host_context: unknown` no plant-track row is written and the run records the reason. Every YAML
entry has a resolvable DOI, checked by a unit test.

Verify: `python -m pytest -m "not integration" -q`; `ruff check src workflow tests`; `npm --prefix web test`; `npm --prefix web run build` (web cards only).

## Board import (2026-11-04)

Imported by the board on 2026-11-04 (decision 79). The pack's provisional ids moved by ten, because T667 and T668 were already board cards: pack T670 is board **T680**, and every pack id in this file is the board's. The pack's README, the two reviews and the measured tables are in [`../claude_science_pack_2026-11-04/`](../claude_science_pack_2026-11-04/README.md); `effector_review.md` and `resistance_review.md` are the reviews the card cites.

The E2 rule reads the secretion class T481 already writes (`classical`); T681's `targetp_only` is a later addition and is not needed to build this card.

## Decided

(empty until the user decides)

## Outcome

(empty until the card is run)
