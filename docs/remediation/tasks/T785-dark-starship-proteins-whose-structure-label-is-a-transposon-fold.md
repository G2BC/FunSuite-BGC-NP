# T785 · BGC Annotate: dark Starship proteins whose structure label is a transposon fold

**Status:** todo (later: decided after T287's split (b) is built; decision needed, see "Decision needed")

**Feature:** BGC Annotate · structure search (T287) and the transposable-element classes (T776) · opened by the user's G4 answer 7b of
T287 (2026-11-12)

Python · effort S once decided · depends on: T287 split (b) (the structure-search annotator writes the labels) · spec: `docs/bgc_annotate.md`
§6.2 P2 and the class map's `transposable_element` / `domesticated_transposase` classes

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, the spec sections named above and the files listed under **Files**.

## Why this card exists (measured 2026-11-12, read-only, on the kept 368-Starship batch)

T287's study searched the 4,997 dark protein representatives of 100 aa or more (no named family, no informative reference) with ProstT5 3Di
strings and Foldseek against Swiss-Prot, AFDBClusters, PDB and CATH, and the user approved a setting at its gate G4 (all four databases,
E <= 1e-3, >= 150 bits, coverage >= 0.3, any identity, a hit below 0.15 identity needs >= 250 bits). That setting labels 828 of them.
**114 of the 828 (13.8 %; 2.3 % of all 4,997) look like transposon proteins**: 102 by the name of the hit's target (transposase, integrase,
reverse transcriptase, RNase H, Gag, CCHC, Helitron, Copia ...) and 53 by a transposase-like fold unit (RNase H-like, integrase-like
catalytic core, reverse transcriptase). The study's words and units are in `~/funsuite-batch/a11-study/scripts/p4_te_screen.py`, the 114 in
`phase4/te_screen_G4.txt`.

Twenty such hits were read by hand at S1 (`phase4/te_screen_S1.txt`): 11 are clearly retroelement proteins (reverse transcriptase 5,
integrase catalytic domain 4, GAG-pre-integrase 1, Copia protein 1), 2 are transposon-related (an RNase H domain, a Helitron helicase-like
domain), 4 are "CCHC-type domain-containing protein" (the zinc knuckle of Gag, not specific to transposons by name) and 3 are ambiguous (a
DOD-type homing endonuclease, an endonuclease/exonuclease/phosphatase, a CCHC-family transcription regulator).

**T776's signature lists cannot reach them.** These proteins carry no transposon signature in their InterProScan rows (0 of the 7,426 dark
representatives and their members, T287 Phase 2), which is why they are dark. The structure label is their only evidence.

**A transposon role is a role.** Moving such a gene to `te_derived` (classes `transposable_element` or `domesticated_transposase`) is a role
change, and T287's D4 lets a structure hit give a role only through its mechanisms (A) a calibrated level, (B) corroboration or (C) a signed
list of fold-diagnostic classes. Until this card is decided, a structure label stays at E4 and gives a class and a name only.

Two cautions for any rule:
- **The folds are broad.** The RNase H-like superfamily also holds RNase H itself, RuvC, the PIWI domain of Argonaute and exonucleases; the
  endonuclease/exonuclease/phosphatase fold holds many enzymes. A fold alone is not a transposon.
- **The study's fold units include the tyrosine-recombinase superfamily** (InterPro IPR013762 and IPR011010, CATH 1.10.443.10, SCOP
  SSF56349), which is the fold of the Starship captain itself: 33 of 40 captains of the study's fixture carry Pfam clan CL0382 and 9 CATH
  1.10.443.10. A rule built on those units would fire on captain-like proteins, which belong to `starship_machinery`, not `te_derived`.

## Decision needed

- **A. A review flag, no role.** A dark gene whose structure label is a listed transposon unit, or whose hit's target is named as a
  transposon protein, carries a flag (for example `structure_te_like`) on its summary and in the exports; no role, class, level or name
  changes. The list of units is data with `curation_status: proposed`, the PI signs it, and the tyrosine-recombinase units are not on it.
- **B. Mechanism (C) for transposon folds.** A signed list of transposon-specific units casts a role vote of kind `structural` for
  `te_derived`, at E3 at most and below every sequence vote (the T605 pattern). It needs a measured precision for transposon status, which
  the study did not measure (its truth was the InterPro family, not "is a transposon").
- **C. Nothing.** The 114 stay labelled by their structure units only.

Recommendation: **A.** It shows the finding at no risk to any role. B can follow once a truth set of known transposon and non-transposon
proteins of these folds measures the units.

## Files (option A)

- `src/funsuite_bgc_np/bgc_annotate/structure_search.py` (T287 split (b)): where the label's units are known.
- `src/funsuite_bgc_np/annotation_vocab.yaml` (the flag), `src/funsuite_bgc_np/resources/` (the list of units, with `curation_status`).
- `src/funsuite_bgc_np/bgc_annotate/export.py` and the final output's gene table: the flag in the exports.
- `docs/bgc_annotate.md`, `docs/features_and_rules.md`: the rule.
- `tests/test_annotation_structure_search.py`: real cut-down rows, a transposon-fold label, a captain-fold label and a kinase-fold label.

Verify: `python -m pytest -m "not integration" -q && ruff check src workflow tests`, and a read-only replay on the kept batch (the method of
`~/funsuite-batch/combined-replay-2026-11-11/`) giving the flagged count and showing that no role changes.

Commit: `feat(annotation): flag dark genes whose structure label is a transposon fold`

## Outcome

(empty until the card is run)
