# T539 · TCDB calls the family floors cannot settle: families that hold enzymes, class 5, and high identity with low coverage

**Status:** todo (decision for the user)

**Feature:** BGC Annotate · `tcdb` (T274), the class map's `tcdb_transport_system` (T279, T485), reconciliation P7 · annotation pack, lane Families

Python + class map · effort M · depends on: T538 · spec `docs/bgc_annotate.md` §21 items 10 and 11, §6.1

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

(empty until the card is run)
