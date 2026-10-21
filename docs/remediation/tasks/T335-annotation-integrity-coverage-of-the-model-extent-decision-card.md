# T335 · Annotation: `truncated_model` measures coverage of the model's extent, not of the whole model (decision card)

**Status:** done (decided 2026-10-21, decision 42: option A, keep as built; nothing to change)

**Feature:** BGC Annotate (Step 2)

BGC Annotate (Step 2) · effort S · depends on: T277 (stacked below) · helps: T279, T282

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md` and `docs/bgc_annotate.md` §4.4 and §16 item 4.

## Decided (the user, 2026-10-21, decision 42)

- Option A: keep the extent, as T277 built it (a model's extent is measured, never typed, and written beside its sites; spec
  §4.4 says so). Option B is not taken, so the Task's changes for B are not made; AFUA_6G13790 (PF00743) stays `competent`.

## Why this card exists

Spec §4.4 (decision 38) defines `truncated_model` as "the alignment covers less than 70 % of the model". T277 measured
that Pfam's FMO-like model (PF00743, 532 match states) is covered over its states 3-220 only, by every reference of the
BVMO/FMO rule (4-hydroxyacetophenone monooxygenase Q93TJ5, PAMO Q47PU3, CHMO P12015) and by the yeast FMO (P38866):
41 % of the model. Read literally, every BVMO and FMO would be `truncated_model`, whatever its residues. T277 therefore
measures a domain's coverage on the model's **extent**: the span of match states the rule's cited references align to,
recorded per model by the build (`extent` in `catalytic_rules.yaml`). For 21 of the 22 models the extent is the whole
model or all but a few states, so the two readings agree; every `integrity_status` row records both (`coverage`, of the
extent, and `model_coverage`, of the whole model).

Measured on the 32 domains of Af293 chromosome 6's BGC proteins (`docs/bgc_annotate.md` §16.8): one label depends on the
choice, AFUA_6G13790 (PF00743), `competent` on the extent (1.0) and `truncated_model` on the whole model (0.41).

## Options

- **A (recommended, implemented by T277):** keep the extent. A model's extent is measured, never typed, and written
  beside its sites; spec §4.4 says so.
- **B:** the whole model, as §4.4 reads; every PF00743 domain becomes `truncated_model`, and the BVMO/FMO rule then labels
  nothing else.

## Task

Record the answer in a `## Decided` section here; for B, change `catalytic.assess` to use `Alignment.coverage`, drop
`extent` from the rules and the build, and update §4.4, §16 and the tests.
