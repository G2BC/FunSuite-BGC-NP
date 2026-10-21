# T342 · Annotation: TCDB families on proteins with no transmembrane helix (decision card)

**Status:** done (t342-p7-at-the-tcdb-family-level, this commit; `reconcile_p7_family_level` = true and TCDB class 9 among P7's membrane classes, so a TCDB family counts as transport only with a membrane segment; verified by the unit suite (5,138 passed, 81 deselected), 12 of 12 mutants killed and a cached `funsuite bgc-annotate` A/B on a real NC_007199.1 tree (5 of the 6 soluble TC-family proteins gain a P7 conflict, the GRASP AFUA_6G08620 goes from `transport` to `unknown_conserved`, the FKBP and the 12-helix MFS AFUA_6G06730 unchanged, every evidence table byte-identical); not verified: the whole-proteome effect, and a web render (no web file changed))

**Feature:** BGC Annotate (Step 2)

BGC Annotate (Step 2) · effort S · depends on: T274 (stacked below), T275 · helps: T279, T282

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md` and `docs/bgc_annotate.md` §5, §6.2 (P7), §7
(the TCDB row) and §21 items 4, 8 and 9.

## Decided (the user, 2026-10-21, decision 43)

- TCDB class 9 among P7's membrane classes, which this card added beyond the switch: **kept** (the recommendation). P7 checks the TC classes the class map counts as transport; class 8 (accessory factors, no role) stays unchecked.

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

## Outcome

Done on 2026-10-21 (branch `t342-p7-at-the-tcdb-family-level`, off T340's `b084cd11`, the tip of T340's PR #271).

- **The switch.** `TOOL_DEFAULTS["bgc_annotate"]["reconcile_p7_family_level"]` is `True` (was `False`). T279's P7 already
  read it: TC family rows are checked as well as subfamily rows, a TC row of a membrane transport class on a protein with
  no transmembrane segment (DeepTMHMM2's, else Phobius's; no check when neither ran) is a P7 conflict, and a class that
  such rows alone name is not the protein's. The `transporter_tc` rows are unchanged, so no annotator's cache key moves;
  the reconciliation version changes (the switch is one of `reconcile.THRESHOLD_KEYS`, and the policies' sha256). A web
  job records the value in `metadata.parameters.bgc_annotate.thresholds` (from `TOOL_DEFAULTS`, nothing retyped).
- **One addition the switch did not have: TCDB class 9 among P7's classes.** P7's `membrane_tc_classes` were 1 to 5, while
  the class map's `tcdb_transport_system` counts the families of classes 1 to 5 **and 9** as transport. Measured with the
  switch alone: the four enzymes gain a P7 conflict and no gene's role changes; the GRASP AFUA_6G08620, whose only class
  is its `9.A.48` family (class 9, Incompletely Characterized Transport Systems), stays E3 `transport` with no conflict.
  It was the one gene of the card's six that reconciliation called a transporter, so the switch alone left exactly the
  case the decision names ("a TCDB family counts as transport only with a membrane segment"). `annotation_policies.yaml`
  (version 1.2.0) adds `"9"`, with TCDB's class names from the TC-System page T274 pinned; class 8 (Accessory Factors
  Involved in Transport: the class map's `tcdb_accessory_factor`, no role) stays unchecked, so the FKBP is no conflict.
  A test keeps P7's classes equal to the TC classes a transport class of the class map can match, so a later class-map
  edit cannot let a TCDB family count as transport unchecked. To undo this part alone: drop `"9"` from
  `membrane_tc_classes` and from that test's expected set.
- **The summary sentence.** T279 wrote "Its TC family gives no transport role: ... (P7, card T342)." whenever the switch
  dropped a row, also on a protein another class makes a transporter. It now names the rows ("TC family 9.A.48 gives no
  transport role: the protein has no transmembrane segment (P7, card T342).", "TC family 2.A.1 and TC subfamily 2.A.1.3
  give ...") and is written only when the gene's role is not `transport`: a protein with, say, an MFS_1 domain keeps its
  role and the P7 conflict, with no sentence contradicting its role. It keeps its place among the notes (before the E1
  candidates P1 does not confirm).
- **Tests.** `tests/test_annotation_reconcile.py`: the autouse fixture starts each test at `True`; a TC family on a
  protein with no transmembrane segment is a P7 conflict, no class, `unknown_conserved`, with the sentence (before a
  reference's "not E1" note); one segment, no TM source, or the switch off give the transport class back; a mismatched
  family and subfamily are named together, and an MFS_1 domain keeps the role with two conflicts and no sentence; P7's
  classes equal the class map's transport TC classes (`{"transport": 1-5, 9}`, `{None: 8}`), the FKBP's class 8 rows are
  no conflict; the six soluble proteins of chromosome 6 and the 12-helix MFS, with their real TC rows, Pfam matches and
  helix counts, get the roles and conflicts the live tree gives, and with the switch off only the GRASP's role differs;
  the switch enters the version. The pins of `tests/test_annotation_tf.py` and `tests/test_pipeline_runner.py` (two
  lines) say `True`. Twelve mutants (the switch, class 9 removed, class 8 added, the family level ignored, `all` turned
  `any`, the drop removed, the sentence always / never / appended / always singular / unsorted / first row only): 12
  killed.
- **Measured** (cached A/B, `docs/bgc_annotate.md` §23 item 10): a NC_007199.1 tree with every annotator served from its
  cache (T340's tree, with antiSMASH's harvest re-run once by the base because T370 changed its key), T340's tip
  `b084cd11` against this branch, about 15 s and 0.44 GB a side, network denied. The 25 `transporter_tc` rows sit on 19
  genes; the 6 with no DeepTMHMM2 helix change as follows, the 13 with 6 to 14 helices not at all:
  - AFUA_6G08620, GRASP, `9.A.48` (PF04495): E3 `transport`, class `tcdb_transport_system`, subclass `9.A.48`, integrity
    `not_applicable` -> E3 `unknown_conserved`, no class, no subclass, integrity `not_assessed`; a P7 conflict; flags
    unchanged (`membership_support_weak`). Its BGC, BGC_006: `transport` 2 -> 1, `unknown_conserved` 17 -> 18, TC
    families `1.A.8`, `9.A.48` -> `1.A.8`, unknown fraction 0.630 -> 0.667.
  - AFUA_6G03520 and AFUA_6G13830, SDRs, `1.A.115` (PF13561): E3 `tailoring`, `short_chain_dehydrogenase`, unchanged; a P7
    conflict; `transport system (TCDB family)` leaves the other classes of their summary, which gains the sentence.
  - AFUA_6G13920, 4-coumarate-CoA ligase, `4.C.1` (PF00501, PF13193): E3 `other_enzymatic`, `adenylate_forming_enzyme`,
    unchanged; a P7 conflict and the sentence, as the SDRs.
  - AFUA_6G09760, P450, `2.A.57` (a fusion entry): E1 `tailoring`, `cytochrome_p450`, `PTHR24305`, unchanged; a P7
    conflict and the sentence.
  - AFUA_6G12170, FKBP, `8.A.11` and `8.A.11.1` (class 8): unchanged (E3 `unknown_conserved`, `tcdb_accessory_factor`).
  - The real 12-helix MFS AFUA_6G06730 (`2.A.1`, best hit over 42 % of a longer TCDB protein): unchanged (E3 `transport`,
    `mfs_transporter`, `2.A.1`, no conflict).

  Roles `transport` 15 -> 14 and `unknown_conserved` 80 -> 81; conflicts P7 0 -> 5; levels and flags unchanged. Every
  evidence table is byte-identical; `bgc_annotate.json` (5 gene records, BGC_006, `reconciliation_version`,
  `metadata.reconciliation`: the policies' version and sha256, the switch, `by_role`, `by_class`, `conflicts`) and the
  exports (the gene and BGC tables, the GFF3, and the GenBank files of BGC_003, BGC_006, BGC_007 and BGC_009) change. A
  second branch run wrote the same gene and BGC records and the same version.
- **Docs.** `docs/bgc_annotate.md` §6.2 P7 (the decided rule, class 9, the sentence), §7 (the TCDB row), §21 items 8 and 9,
  §23 items 9 and 10; `docs/data_dictionary.md` §1.C; `CLAUDE.md` (the switches' sentence and the TCDB sentence);
  `README.md` (the TCDB paragraph). `docs/remediation/README.md` and the feature index are not edited (board rule).
- **Not verified.** The whole-proteome effect (T274 counted 1,543 Af293 proteins with a TC family, 211 of them in class
  9, 186 in class 8; DeepTMHMM2 has not been run on the whole proteome here, so how many lose a transport role is not
  known); no web render (no web file changed). T282 calibrates; T348's class-map review may move the TCDB classes, and
  the new test then says whether P7's classes follow.
