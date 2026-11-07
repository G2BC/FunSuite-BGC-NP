# T736 · P1's reaction class reads a reference's `ec_transferable` as written, not as ENZYME normalised it

**Status:** todo (split from T495 part 2, noticed while making `_consistent` read the normalised ECs; no genome in hand is affected)

**Feature:** BGC Annotate (reconciliation, P1)

Python · effort XS · follow-up of T489 and T495 part 2 (board decision 58)

## Why this card exists

T495 part 2 made P1's class-consistency check (`reconcile._consistent`) read a characterized reference's ECs as the pinned ENZYME release normalised them (`reconcile._stated_ecs`, on the
same `ec_consensus.row_checks` as P17). `reconcile._reaction_class` still builds the reaction class from `row.qualifiers[rule["qualifier"]]` (`ec_transferable`) **as the source wrote it**, so a
reference whose EC the release transferred shows the old number in `GeneAnnotation.reaction_class` (`EC 3.2.1.4` for an EC now `3.2.1.1`), and one whose EC the release deleted still shows it.
P17's REF family and P1's `class_from_reference` (`_reference_ecs`) already read the normalised form, so the three readings of one row disagree for such a reference.

On the Af293 tree (6,816 `ref_hit` rows with an EC, ENZYME 02-Sep-2026) and 40 Starship trees no reference EC is transferred or deleted, so nothing there changes.

## Task

`_reaction_class` reads the EC numbers through `_reference_ecs` (or `ec_consensus.row_checks`), cuts the normalised numbers with decision 56's table as it does now, and treats a dropped EC as
stating none (a reaction class of no EC is `None`). A unit test with a transferred, a deleted and an unstamped reference EC (`tests/test_annotation_reconcile.py`, `ref(enzyme=...)`), shown to
fail on the base. Policies version bump (1.43.0 or the next free), `docs/bgc_annotate.md` §25 item 4 (the last sentence of T495's paragraph), `CHANGELOG.md`.

Verify: `python -m pytest -m "not integration" -q`; `ruff check src workflow tests`.

## Outcome

(Written by the implementer.)
