# T736 · P1's reaction class reads a reference's `ec_transferable` as written, not as ENZYME normalised it

**Status:** done (t527-t436-t730-t736-small-follow-ups, commit 4 of that branch; 5 new unit tests in `tests/test_annotation_reconcile.py`, 4 shown to fail on the base; A/B on the 6,816 real Swiss-Prot Fungi reference rows of the kept Af293 tree, re-read with the pinned ENZYME release, no search: every reaction class identical; the 40 Starship trees were not re-read, T495 had found no transferred or deleted reference EC in them)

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

`reconcile._reaction_class` now reads the reference's `ec_transferable` through `ec_consensus.row_checks` (the reader `_stated_ecs` and P17 use), cuts the normalised ECs with decision 56's table as before, and a dropped EC states none
(a reference whose ECs were all dropped has no reaction class: `None`). When the release followed or dropped an EC, the note that flows into the gene's summary names it (`... the release follows 3.1.1.1 to 2.1.1.4 and drops ... (P1, card T736).`);
a row with no change, and a row written before the check (read as written), writes none. Policies 1.43.0: P1's rule text and the version line say so (`reconciliation_version` moves with the file). Docs: `docs/bgc_annotate.md` §25 item 4, `CHANGELOG.md`.

**A/B** (`$SCR/T736/ab_reaction_class.py`, the branch's code asserted by path; the kept Af293 `reference_homology.tsv` of the user's Downloads tree, read-only, 6,816 Swiss-Prot Fungi rows with an EC, stamped with the pinned ENZYME release 2026-09-02 as T495's script does):
0 rows have an EC the release changed or dropped, the reaction class of all 6,816 is identical to the base's reading, no note is written. The tree predates T468, so a row has no `ec_transferable`: it was set to all of the row's ECs (the upper bound).
The unit tests plant the transferred (written `3.1.1.1`, followed to `2.1.1.4`: the base printed `EC 3.1.1.1`), the dropped (deleted, unknown, ambiguous transfer: the base printed `EC 2.1.1.4`), a survivor beside a dropped EC, the cut after following and the row written before the check.
