# T539 · TCDB calls the family floors cannot settle: families that hold enzymes, class 5, and high identity with low coverage

**Status:** done (t539-tcdb-vote-solute-classes-identity-waiver, this commit; the user's answer of 2026-10-29, options A and B together; a TCDB row casts a transport vote only for subclasses 1.A, 1.B, 2.A, 3.A minus a list of 25 families and 3 entries (`resources/tcdb/transport_calls.yaml`, proposed), and a best hit at identity >= 0.30 gets its TC family whatever its coverages (`tcdb_family_coverage_waiver_min_identity`); gold set (T538's, hold-out near95) end-to-end precision 0.727 -> 0.985, sensitivity 0.943 -> 0.925; Af293 against current main `transport` 102 -> 94, P7 conflicts 66 -> 14, the three false roles lose it; unit tier 8,012 passed / 0 failed, ruff 0; no web render, no web change)

**Feature:** BGC Annotate · `tcdb` (T274), the class map's `tcdb_transport_system` (T279, T485), reconciliation P7 · annotation pack, lane Families

Python + class map + resources · effort M · depends on: T538, T540 (merged) · spec `docs/bgc_annotate.md` §21 items 10 and 11, §6.1

## Why this card exists (T538's measurement, 2026-10-29)

T538 calibrated the three TC family floors on held-out fungal proteins (`resources/tcdb/floor_calibration.json`) and could not remove two
kinds of error, because no floor separates them:

1. **False calls from TCDB families that hold enzymes or components of machinery.** At the calibrated floors 540 of 5,290 gold negatives
   (reviewed fungal entries with an experimentally evidenced non-transport function) get a TC family of a membrane class; 18.7 % of them `2.A.57`
   (TCDB's ENT family holds a P450 fusion entry: the best hits of the P450s cover 0.55 to 0.58 of it), 14.8 % `1.I.1` (the nuclear pore complex),
   10.7 % `1.A.115` (Ayr1, an NADPH-dependent reductase), then `4.C.1` (acyl-CoA ligases), `5.B.14`, `4.D.1` (glycosyltransferases), `2.A.108`
   (multicopper oxidases) and `3.A.16`. The class map's `tcdb_transport_system` counts TCDB classes 1 to 5 as a transport system, so on Af293
   three of the nine genes that gained the role `transport` from T538's lower floors are not solute transporters: `AFUA_2G01270` (NADPH
   oxidase / ferric reductase) and `AFUA_5G10060` (cytochrome b5 reductase), both `5.B.1` (class 5, "transmembrane electron carriers"), and
   `AFUA_2G17610` (a sulfatase, `2.A.127`). The domain classes of the enzymes (P450, SDR, multicopper oxidase ...) keep most of these from the
   role, but not a protein with no class of its own.
2. **A real transporter lost to a coverage floor at a very high identity.** `AFUA_5G10140` (MFS, `2.A.1.3.68`) is 70.9 % identical over 80.3 % of the
   protein and covers 34.6 % of a long TCDB entry: below the target-coverage floor of 0.40, so, since T522, it has no transport role. No floor in the
   calibrated range settles it without admitting the false calls above; a rule that waives the coverage floors at a high identity, or takes the
   best hit that reaches the floors (T538 measured it: no gain in the target clade's recall at the calibrated floors, 108 more false calls), is a
   change of rule, not of a floor.

## The user's answer (2026-10-29): A and B together

"A TCDB call counts as transport only for the solute-transport subclasses 1.A, 1.B, 2.A and 3.A (excluded: 1.C toxins, 1.I nuclear pore, 3.D
respiratory complexes, class 4 group translocators, class 5 electron carriers), and within those subclasses a named list of families does not
count (enzyme- or machinery-holding families measured from the record's `false_calls_by_family`; each with its reason, the list is data,
`curation_status: proposed`, the threshold for listing a family stated and measured). This applies everywhere a TCDB call makes transport: the
class map's transport classes and P7's TCDB call (T522's gate). The TC rows of excluded families stay as evidence. **And** a TCDB hit at an
identity of at least X waives the coverage floors of a TC family call, X measured on T538's gold set and hold-out by a rule in the spirit of T538
("do not miss a transporter" first, then precision); if no X helps without real damage, say so with the numbers and set the switch off by default."

## The decision as it was put to the user (2026-10-29, before the answer)

- **A.** TCDB families that name no solute transport system give no transport class: the class map's `tcdb_transport_system` takes TCDB
  subclasses 1.A, 1.B, 2.A and 3.A (not 1.C toxins, 1.I nuclear pore, 3.D respiratory complexes, class 4 group translocators, class 5
  electron carriers) minus a named list of families (TCDB's protein and RNA machinery of T538's gold set, 1.A.115, 2.A.57's P450 fusion,
  ...), each with its reason; the other TC rows stay as evidence.
- **B.** A hit at an identity of at least X waives the coverage floors (X measured on the same gold set; 0.50 is the first candidate).
- **C.** Neither: the family floors and the TM check stay the only filters (today).

Recommendation: A for the families the gold set names (a measured list, `false_calls_by_family` of the record), B only with its own
measurement.

## Verify

```bash
python -m pytest tests/test_annotation_reconcile.py tests/test_tcdb_floor_calibration.py -q
```

## Outcome

Built on origin/main `64d8d4a3` (T540, T538, T437, T438, T536 merged); policies **1.29.0**, class map **1.6.0**, no vocabulary change, `ROWS_VERSION` 3.

**What was built.** `bgc_annotate/tcdb_transport.py` (the one answer to "does this TCDB row count as a transport vote": `TransportRules.verdict`; the rules for the list
and for the waiver as functions; the loader and the record's checks), `resources/tcdb/transport_calls.yaml` (the data, `curation_status: proposed`), 
`resources/tcdb/transport_call_calibration.json` (the record), `tests/benchmark/tcdb_transport_calls.py` (the maintainer script: T538's gold set and hold-out, the unit table,
the list, the cross-validation, the waiver's grid with cluster-bootstrap intervals, the Af293 section). Reconciliation writes `tcdb_transport_vote` on its own view of each
`transporter_tc` row once per protein; the class map's four TCDB-fed transport classes (and their subclass), P7's mismatch, T485's unchecked cap, **the TCDB vote of T540's
`transport_role.votes` (`qualifier: {tcdb_transport_vote: true}`, so "ConTP and TCDB together" too)** and the BGC summary's TC families read it; the data's sha256 is in the
reconciliation version and the tool run's databases. The `tcdb` annotator gets the identity waiver (`levels_reached`, `family_floors_waived` on the row, the two numbers in the cache
key, `ROWS_VERSION` 3), and reconciliation ignores a waived row whose hit casts no vote. Docs: spec §21 item 12, §6.2 P7, items 4/10/11, `CLAUDE.md`, `README.md`, the data dictionary.

**A. The rule and the list.** Solute subclasses 1.A, 1.B, 2.A, 3.A only; out: 1.C, 1.I, 3.D, class 4, class 5 (the user's words) and, since the rule says "only", every other
subclass and **TCDB class 9** (T485's putative class; its calls on the gold set are 2 true to 57 false with a helix; `putative_classes: ["9"]` restores T485: a decision of mine, flagged
below). The list has three bases, each with a stated rule in the module: 20 families whose TCDB name says protein or RNA machinery (T538's stratum), 5 families whose TCDB
entries are named as enzymes (>= 50 % enzyme-named, <= 10 % transport-named, >= 5 entries: `1.A.115`, `2.A.127`, `2.A.50`, `1.A.54`, `1.B.84`), and the units the gold set measures
as false (>= 5 false calls and >= 3 in 4 of the calls false; a family only when its false calls come from >= 2 systems, else its entries): `2.A.57.3.3|OXN28687` (the P450 fusion
entry, 101 of 101), `2.A.108.1.7|Q1P9T1` (a Fet3 oxidase, 7 of 8) and `3.A.23.6.1|B3ET62` (a GAPDH in a T6SS, 6 of 6). The user named `2.A.57`'s P450 fusion **entry**, and the
measurement agrees: the unit is the TCDB protein (`ref_id`), so the family's real ENT transporters keep the vote.

**Gold set** (T538's 5,912 proteins, hold-out near95, floors 0.20/0.40/0.40; cluster bootstrap 95 %): end-to-end precision (a TC call AND a helix) 0.727 [0.662, 0.782] -> **0.985 [0.969,
0.997]**; false calls with a helix 199 -> 8; end-to-end sensitivity 0.943 [0.918, 0.962] -> **0.925 [0.897, 0.948]** (-0.018 [-0.030, -0.008]); the TCDB-listed transporters of the target
clade keep their call (34 of 35). Cost, stated: T538's recall of its 543 "known Pezizomycotina transporters" falls 0.993 -> 0.866, because 46 are respiratory-complex subunits (3.D), 13 autophagy
and tether proteins (9.A), 9 protein-import translocase subunits and 1 a group translocase, which the decision says are no solute transport system. 5-fold cross-validation over the protein clusters (list
derived without a fold): out-of-fold false calls 96 -> 8, precision 0.844 -> 0.985; a looser threshold lists more units and gains nothing out of fold.

**B. The waiver.** Rule (`choose_waiver`, T538's spirit): among the identities whose end-to-end precision is within 0.005 of the precision without the waiver, the one that calls the most
transporters. **X = 0.30**: +13 true calls (sensitivity +2.3 points [+1.1, +3.7]) for +2 false (precision -0.3 points [-0.9, +0.04]); the same under the other two hold-outs; the rule picks
0.25, 0.30 and 0.35 in 39 %, 37 % and 20 % of the bootstrap resamples, so the data fix X within 0.25 to 0.35 and the gain is small. It does help (not set off).

**Af293 against current main** (1,066 genes; the cached tree, reference homology, p450 and tcdb searched again; main `64d8d4a3`): `transport` 102 -> 94, P7 conflicts 66 -> 14. The three false
gains lose it (`AFUA_2G01270`, `AFUA_5G10060`: 5.B.1; `AFUA_2G17610`: 2.A.127). Six more lose it: `AFUA_1G17270`, `AFUA_3G13650`, `AFUA_5G14940` (class 5) and `AFUA_3G02585`, `AFUA_5G10250`,
`AFUA_6G09550` (the three class 9 genes that kept the role through a TC subfamily). One gains it: `AFUA_2G17475` (the waiver; a 1.A.131 putative TRP-like channel, unverified). `AFUA_5G10140` and
`AFUA_8G00140` keep the role they already had from T540's Pfam and ConTP votes and gain their own TCDB family row (`2.A.1`). Two genes go E3 -> E1 (a characterized reference no longer class-
inconsistent). Full gene-by-gene list in spec §21 item 12.

**Decisions of mine, for the user to overturn** (each one data line): (1) TCDB class 9 is out of the vote (the literal "only 1.A, 1.B, 2.A, 3.A"; costs the three class 9 roles above and 2 gold
transporters; `putative_classes: ["9"]` in `transport_calls.yaml` restores T485); (2) the `enzyme_named_entries` basis, mine, added because the decision names `2.A.127`'s sulfatase and the gold set
has no call to that family (TCDB's own entry names, independent of the gold set; 5 families); (3) a waived TC row whose hit casts no vote is ignored by reconciliation (the waiver mints no evidence for
non-transporters: without it the waiver added E3 rows to 30 non-transport genes); (4) the list's unit is the TCDB protein, not the system.

**ConTP (the user agreed on 2026-10-29, after the report).** A ConTP call votes through the same data, by its nearest TC prototype (`TransportRules.prototype_verdict`, one data source for both
votes): a prototype of 1.A, 1.B, 2.A or 3.A that is not in a family on the list; entries (TCDB proteins) do not apply to a prototype. Reconciliation writes `tcdb_transport_vote` on a called ConTP row;
T540's `contp` vote reads it (`qualifier: {status: called, tcdb_transport_vote: true}`, `tc_classes` gone). On Af293, 20 of the 154 ConTP calls have a class 1-5 prototype in a non-solute subclass; none had
the role or a transport flag, and re-running reconciliation alone on the same rows changes no gene.

**Not verified**: the web (nothing changed), the gold set's target labels (keyword and GO based), Swiss-Prot's `FT TRANSMEM` for DeepTMHMM2, the list on genomes other than Af293 (it is measured
on the negatives it is derived from; the cross-validation is the out-of-sample number), a full pipeline run (the user was running one).

