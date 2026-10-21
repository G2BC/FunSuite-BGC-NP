# T342 · Annotation: TCDB families on proteins with no transmembrane helix (decision card)

**Status:** todo (decided 2026-10-21, decision 42: option A, P7 at the family level through `reconcile_p7_family_level = true`)

**Feature:** BGC Annotate (Step 2)

BGC Annotate (Step 2) · effort S · depends on: T274 (stacked below), T275 · helps: T279, T282

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md` and `docs/bgc_annotate.md` §5, §6.2 (P7), §7
(the TCDB row) and §21 items 4, 8 and 9.

## Decided (the user, 2026-10-21, decision 42)

- Option A: the TCDB rows stay as built, and P7 is widened to the family level by T279's switch, as the sheet worded it: set
  `TOOL_DEFAULTS["bgc_annotate"]["reconcile_p7_family_level"]` to `True`. A TC family row on a protein with no transmembrane
  segment is then a P7 conflict and gives no `transport` role. No annotator change.
- The Task's "note it in T279's card and spec §6.2 P7" becomes: flip the switch; update spec §6.2 P7 and §23 item 9 and
  `docs/data_dictionary.md` §1.C; update the tests that pin it at `False` (`tests/test_annotation_reconcile.py`,
  `tests/test_annotation_tf.py`, `tests/test_pipeline_runner.py`); the reconciliation version changes with it. The measured case
  is the 6 of 19 chromosome 6 genes with a TC family and no helix (two SDRs, a GRASP, an FKBP, an acyl-CoA ligase, a P450).

## Why this card exists

T274's card gives the family level its thresholds: DIAMOND's best hit at identity >= 0.25 and query coverage >= 0.60
(no target coverage), E3. TCDB classifies transport systems, but its classes 4 (group translocators, among them acyl-CoA
ligases, `4.C.1`), 8 (accessory factors, among them FKBP-type immunophilins, `8.A.11`) and 9 (incompletely
characterized systems) and a few families of class 1 (`1.A.115`, the pore-forming NADPH-dependent reductase Ayr1) hold
enzymes and accessory proteins; and a TCDB entry can be a fusion of a transporter with an enzyme.

Measured by T274 on the 177 BGC proteins of *A. fumigatus* Af293 chromosome 6 (TCDB as of 2026-10-21, DIAMOND 2.2.8):
19 genes get a family. The 13 with DeepTMHMM2 helices (6 to 14, T275's `tm_topology` rows) are transporters by their
InterProScan domains too (six MFS, an ABC-B, an APC permease, a ZIP, a MIP, a P-type ATPase, an RTA1-like LTE, a fungal
rhodopsin 7DCP). The other 6 have no helix and no transporter domain: two SDR oxidoreductases (`1.A.115`), a GRASP
(`9.A.48`), an FKBP (`8.A.11`, with subfamily `8.A.11.1`), a 4-coumarate-CoA ligase (`4.C.1`) and a P450, AFUA_6G09760,
that aligns over 93.5 % of its length to the P450 region of a TCDB fusion entry of the ENT family (`2.A.57.3.3`, 746
residues, target coverage 0.568). Each is what TCDB's best hit says; a reconciliation that took them as transporters
would call two reductases, a ligase and a P450 of these BGCs "transport".

Spec P7 ("the TC subfamily, the TM count (T275) and the ABC domain order must agree; a mismatch is a conflict") is where
the topology is compared, and on this chromosome it separates the 6 from the 13 exactly (0 helices against 6 or more).
But P7 as written names the subfamily, and 4 of the 6 have only a family row.

## Options

- **A (recommended):** keep the rows as built (they are TCDB's answer, with `tc_class`, `tc_class_name` and the hit in
  their qualifiers) and widen P7 in T279's policy file to the family level: a `transporter_tc` row on a gene with no
  DeepTMHMM2 helix is a conflict and gives no `transport` role. No annotator change.
- **B:** in the annotator, hint E4 a family row of TCDB classes 4, 8 and 9 (and record why), so a non-transporter class
  never reaches E3 on its own; a level-hint change (spec §5), its rows version raised. Leaves the fusion case (class 2)
  to P7.
- **C:** require target coverage at the family level too (for instance 0.60): removes the fusion row and the GRASP's, but
  also a real 12-helix MFS whose best hit covers 42 % of a longer TCDB protein (AFUA_6G06730); departs from the card's
  thresholds.

## Task

Record the answer in a `## Decided` section here; for A, note it in T279's card and spec §6.2 P7; for B or C, change
`bgc_annotate/tcdb.py` (and `defaults.py` for C) with its tests (the fixture holds the P450's and the FKBP's real hits),
and update spec §21 and the data dictionary.
