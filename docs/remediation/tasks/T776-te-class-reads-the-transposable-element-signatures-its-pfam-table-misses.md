# T776 · The TE class reads the transposable-element signatures its Pfam table misses

**Status:** todo (decision needed: the PI signs which signatures are transposable-element-specific; the ambiguous ones are listed apart)

**Feature:** BGC Annotate

BGC Annotate · effort S · depends on: T279 (reconciliation and the class map), T401 (decision 48: `tf/te_domains.tsv` confirmed) · spec:
`docs/bgc_annotate.md` §6.1 rule 3, `src/funsuite_bgc_np/resources/annotation_class_map.yaml` class `transposable_element` · opened by the
user's D2 of 2026-11-11 (card T287, Phase 0 of the "A11" plan)

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, the spec sections named above and the files listed under **Files**.

## Why this card exists (measured 2026-11-11, base `aa160648`)

The role `te_derived` comes from one class, `transposable_element`. It matches the Pfam accessions of `tf/te_domains.tsv`: 148 Pfam 38.2
families, chosen by a recorded query on their names and confirmed by decision 48. The TF annotator also reads that table (P12's `te_confusable`
discount), so its meaning stays as it is.

On the kept EBC batch (368 Starships, 25,294 genes), 863 genes are `te_derived`. No gene with a Pfam row in the table was left out. But 1,300
`unknown_conserved` genes carry InterPro or eggNOG labels that a keyword search reads as transposable-element ones. This is an upper bound:
the keywords include broad terms. The most frequent signatures:

- **Not in the table:**
  - Pfam: PF03184 DDE superfamily endonuclease (128 genes), PF13358 DDE superfamily endonuclease (77), PF05699 hAT family C-terminal
    dimerisation region (39), PF14214 Helitron helicase-like domain (20), PF25597 retroviral polymerase SH3-like (17), PF22936 Pol polyprotein
    beta-barrel (11), and the PEG10/RTL capsid and protease domains PF30863, PF30901, PF16297 (9 each).
  - InterPro: IPR038717 Tc1-like transposase DDE domain (77), IPR047655 transposase IS630-like (41), IPR050863 "Centromere and Transposable
    Element-Derived Protein" (125).
- **In the table by Pfam, missed through another member:** IPR001584 "Integrase, catalytic core" (75 genes). Pfam `rve` PF00665 is in the
  table, but these genes match the entry through another member database, and the class matches Pfam accessions only.
- **Ambiguous** (host proteins share them, so they are not TE-specific): chromo / chromo shadow domains (IPR000953, IPR023780, PF00385), CCHC
  zinc knuckles (IPR001878, PF00098), ribonuclease H (IPR002156, PF00075), BRCT (PF00533), the ZBED1 RNase-like domains (PF27041, PF27039),
  PIF1-like helicase (PF05970), Piwi (PF02171). Some of them (ZBED, CENP-B) are domesticated transposases, which raises the question whether
  the role names an origin or a current activity.

## Decision needed

- **Q1.** Which of the signatures above are TE-specific? Recommended: the Pfam and InterPro entries under "Not in the table" and IPR001584, not
  the ambiguous ones.
- **Q2.** Does a domesticated-transposase family (CENP-B, ZBED) take `te_derived`? The role's meaning is "a transposable-element-derived gene",
  an origin. Recommended: yes, with the class label saying "domesticated" where InterPro's family says so.

## Task card

Files:
- `src/funsuite_bgc_np/resources/annotation_class_map.yaml`: `transposable_element` gains an `interpro:` list and a second Pfam table.
- `src/funsuite_bgc_np/resources/tf/te_signatures_added.tsv` (new): the PI-signed additions with their source and `curation_status`. Kept
  apart from `te_domains.tsv`, so the TF annotator's discount does not change.
- `src/funsuite_bgc_np/resources/tf/README.md`
- `docs/bgc_annotate.md` §6.1
- `docs/features_and_rules.md`
- `tests/test_annotation_reconcile.py`, with real cut-down rows of the batch, one per signature family.

Do: add the signed signatures; measure on a tree with kept caches (reconciliation re-reads the rows, no tool runs). Also measure the batch with
a read-only script over its kept rows: genes that move to `te_derived`, and genes whose role changes from another role. The second list must
be empty, or each entry is explained.

Verify: `python -m pytest -m "not integration" -q && ruff check src workflow tests`.

Commit: `feat(annotation): the TE class reads the transposable-element signatures its Pfam table misses`

## Outcome

(empty until the card is run)
