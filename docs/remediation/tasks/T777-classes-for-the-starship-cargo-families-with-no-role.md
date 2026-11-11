# T777 · Classes for the Starship-cargo protein families that give no role today

**Status:** later (deferred by the user, 2026-11-11: the Starship-cargo families are not yet known; the annotation of the whole Starbase records will give the broad view the decision needs)

**Feature:** BGC Annotate

BGC Annotate · effort M · depends on: T279 (reconciliation and the class map, card T348's `curation_status: proposed`), T778 (their names) ·
spec: `docs/bgc_annotate.md` §6.1, `src/funsuite_bgc_np/resources/annotation_class_map.yaml` · opened by the user's D2 of 2026-11-11 (card
T287, Phase 0 of the "A11" plan)

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, the spec sections named above and the files listed under **Files**.

## Why this card exists (measured 2026-11-11, base `aa160648`)

On the kept EBC batch (368 Starships, 25,294 genes), 5,939 genes with the role `unknown_conserved` carry a **named** InterPro family. They are
"unknown" because the class map was written for BGC roles (decision 38: the roles follow MIBiG's gene-function categories), not because
nothing is known.

The most frequent entries (genes):

| Entry | Genes |
|---|---|
| Protein kinase-like superfamily, IPR011009 | 892 |
| Protein kinase domain, IPR000719 | 435 |
| P-loop NTPase, IPR027417 | 435 |
| Ankyrin repeat, IPR036770 / IPR002110 | 270 / 227 |
| TPR-like, IPR011990 | 243 |
| NLR-like, IPR053137 | 184 |
| Aminoglycoside phosphotransferase, IPR002575 / PF01636 | 173 |
| F-box, IPR001810 | 159 |
| BTB/POZ, IPR011333 | 159 |
| RING zinc finger, IPR013083 | 128 |
| Meiotic drive suppressor kinase, IPR052396 | 114 |
| MADS-box superfamily, IPR036879 | 113 |
| Spore killer N-terminal domain, IPR060487 | 99 |
| JmjC, IPR003347 | 98 |
| Pneumocandin cluster protein B-like C-terminal, IPR059857 | 84 |
| Fungal rhodopsin, IPR049326 | 73 |
| SET domain, PF00856 | 46 |

Most are not dark proteins (structure search, T287, adds nothing to them). Some point to Starship cargo biology: meiotic drive and spore killer
(Spok-like), HET / NLR heterokaryon incompatibility, HrmA subtelomeric clusters.

Two things to read before a class is added:

- Why P12 calls none of the 113 MADS-box genes a transcription factor (`tf_superfamily_only_counts_as_dbd` is true since decision 61).
- Whether the 184 NLR-like genes are outside starfish's NLR family profile, which gives `starship_machinery` (decision 72), or below its floor.

## Decided (the user, 2026-11-11)

"This is unknown. Our annotation of the whole Starbase records will give a broad view of the Starship-cargo families in the future." The card
waits for that annotation. When it is done, the table above is measured again over every Starbase record (not only the 368 curated ones),
and Q1-Q3 are put to the user with those numbers. Until then no class is added, and the names of these genes are card T778's.

## Decision needed (when the card reopens)

- **Q1.** Enzymatic families (protein kinase, aminoglycoside phosphotransferase / Kdo kinase, JmjC hydroxylase, SET methyltransferase): a class
  each, with the existing role `other_enzymatic` ("an enzymatic class with no biosynthetic role above")? Recommended: yes for the Domain and
  Family entries; P-loop NTPase is too broad for a class.
- **Q2.** Non-enzymatic families (ankyrin, TPR, WD40, F-box, BTB, RING, NLR / NACHT, HET, spore killer): a class each (protein class and name),
  with no role? Or a new role? A new role is a vocabulary change beside MIBiG's categories (decision 38). Recommended: classes, no new role.
- **Q3.** MADS-box and NLR: settle the two questions above first, then decide whether this card or P12 / P5 changes.

## Task card

Files:
- `src/funsuite_bgc_np/resources/annotation_class_map.yaml`
- `src/funsuite_bgc_np/annotation_vocab.yaml`, only if Q2 adds a role
- `docs/bgc_annotate.md` §6.1
- `docs/features_and_rules.md`
- `tests/test_annotation_reconcile.py`, with real cut-down rows, one per new class

Do: add the classes the PI signs, in the class map's precedence order, so no existing class loses a gene it gives a role to. Measure on a tree
with kept caches and with a read-only script over the batch's kept rows: genes per new class, and genes whose role or class changes from a
role they had. The second list must be empty, or each entry is explained.

Verify: `python -m pytest -m "not integration" -q && ruff check src workflow tests`.

Commit: `feat(annotation): classes for the Starship-cargo protein families`

## Outcome

(empty until the card is run)
