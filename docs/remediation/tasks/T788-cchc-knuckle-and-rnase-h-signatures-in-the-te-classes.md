# T788 · The CCHC zinc knuckle and RNase H domain signatures join the transposable-element classes

**Status:** done (branch t788-cchc-rnaseh-te-signatures, one commit off t785-structure-te-like-flag 875c5a25 (card T785, PR #538, not merged); the user decided on 2026-11-12; verified: ruff 0, the unit tier 14,354 passed and 2 failed (the two Ctrl-C tests of `test_starbase_batch`, which pass in a foreground run on this branch and on the base: a backgrounded run inherits SIGINT-ignored), `npm --prefix web test` 3,624 passed 0 failed, read-only replays of the 368 kept Starships (reconciliation) and of T785's measurement; not run: `npm run build` (no web file changed), the integration tier, a live run with `--structure-search`, and a whole-genome input (the batch is Starships only). Open point for the user, not built: the TE class yields to nothing, so a CCHC-knuckle protein with an E1 reference or an E3 TF call is `te_derived`; see Outcome)

**Feature:** BGC Annotate · transposable-element classes (T776) and the structure-search transposon review flag (T785)

BGC Annotate · effort S · decided · depends on: T776 (`tf/te_signatures_added.tsv`, the TE classes), T785 (`structure_te_like`) · spec: `docs/bgc_annotate.md` §6.1 rule 3 and §34, rules BA-11 and BA-46

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, the spec sections named above and the files listed under **Files**.

## The user's decision (2026-11-12, verbatim)

"include these two CCHC knuckle and RNase H signatures in TE classes."

It reverses part of the user's T776 answer of 2026-11-11 (Q1, "follow recommendations"): twelve ambiguous signatures stayed out of the TE classes because host proteins share them. The decision moves
four of the twelve rows of `src/funsuite_bgc_np/resources/tf/te_signatures_added.tsv` from kind `excluded` to `te_specific`, `curation_status` `confirmed`:

- **CCHC knuckle:** `IPR001878` (InterPro Znf_CCHC, "Zinc finger, CCHC-type") and `PF00098` (Pfam zf-CCHC, "Zinc knuckle").
- **RNase H:** `IPR002156` (InterPro RNaseH_domain, "Ribonuclease H domain") and `PF00075` (Pfam RNase_H).

Not part of the decision, and unchanged: the other eight excluded rows (chromo and chromo shadow IPR000953, IPR023780, PF00385; BRCT PF00533; the ZBED1 RNase-like domains PF27041, PF27039; PIF1 PF05970; Piwi
PF02171), and the broad structural superfamilies wherever they are listed (RNase H-like IPR012337, SSF53098, CATH 3.30.420.10, IPR036397; the CCHC superfamily IPR036875 and its clan, SCOP and CATH units; the
DNA/RNA polymerase superfamily), which are in no table of the TE classes and in `structure_search/te_like_units.tsv` stay `excluded`.

## What changed

- `resources/tf/te_signatures_added.tsv`: the four rows are `te_specific`; the reason says the user's decision of 2026-11-12 (T788) reverses the exclusion of 2026-11-11 (T776) and keeps the old reason as history. They are
  not `domesticated`, so the class is `transposable_element`, role `te_derived`. Now 16 `te_specific`, 1 `domesticated`, 8 `excluded`.
- `resources/annotation_class_map.yaml` 1.12.0: the comment and the version history (the class definitions are unchanged: `signature_table` kind `te_specific` reads the rows).
- `resources/structure_search/te_like_units.tsv` 1.1.0 and `bgc_annotate/structure_te_like.py`: the four signatures fire the flag through the TE table (`pf:PF00098`, `ipf:IPR001878`, `pf:PF00075`, `ipf:IPR002156`);
  no row of the list names them. The reasons of the rows that said the user kept these signatures out (the CCHC and RNase H name patterns, the CCHC fold units) now say what stays excluded and why. The resolution
  rule for a unit one source signs and another excludes is explicit and tested: an own `excluded` row of the list removes an imported `te_specific` unit (`overridden`), and an own `te_specific` row of a unit a TE
  table excludes is refused (`TeLikeError`).
- **Not touched, and read to confirm:** `tf/te_domains.tsv` and the TF annotator's `te_confusable` discount (`bgc_annotate/tf.py` `load_te_domains` reads that file only; a test already pins 147 families and no overlap with the
  signatures table).
- Documentation: `CLAUDE.md`, `docs/bgc_annotate.md` (§6.1 rule 3, §34), `docs/features_and_rules.md` (BA-11, BA-46), `resources/tf/README.md`.
- Tests: `tests/test_annotation_reconcile.py::TestTransposableElementSignatures` (the table's counts, the classes, five new real genes in `tests/fixtures/annotation/te_signatures/rows.json`, an A/B against the
  table as T776 left it), `tests/test_structure_te_like.py` (the four units fire, their broad folds and the other eight signatures do not, the resolution rule, the flag changes nothing but its own fields), and the
  two flipped `expected_flag` values of `tests/fixtures/annotation/structure_te_like.records.json`.

## Measured (read-only, the 368 kept Starships, 25,294 genes; scripts in the orchestrator's scratchpad)

**A. Reconciliation replay**, base (`875c5a25`) against this branch, on the kept evidence tables. 387 genes carry one of the four signatures: 249 were `te_derived` already through another signature, 2 are Starship
machinery and stay so, and **136 change: role `unknown_conserved` -> `te_derived`, protein class -> `transposable_element`** (135 had no class; 1 was `abc_transporter`). Level stays E3 for all. 79 are caused by the CCHC
knuckle (`IPR001878` alone 56, with `PF00098` 23) and 57 by the RNase H domain (`IPR002156` with `PF00075` 52, `IPR002156` alone 5). Nothing else moves but `summary` and the evidence ids the class cites (186 further
genes, already `te_derived`, differ in `evidence_ids` only). **Names:** 135 of the 136 keep their name (134 rung N6, 1 rung N5: "CCHC-type zinc finger domain-containing protein" 74, "ribonuclease H domain-containing
protein" 47, "ribonuclease H family protein" 8, "primate lentivirus group Gag polyprotein-like domain-containing protein" 2, "nucleotide-binding leucine-rich repeat (NLR)-like family protein" 2, "ribonuclease" 1,
"guanine nucleotide binding protein alpha subunit family protein" 1); one changes ("ABC transporter" -> "ABC transporter type 1 transmembrane domain-containing protein", rung N4 -> N6, subclass 3.A.1 -> none, its
`transport_role_withheld` flag gone: the class name no longer feeds the name). **No gene loses its name** (none becomes "hypothetical protein"). The naming ladder was not touched.

**Host proteins among the 136** (other evidence of a cellular function; the batch is Starships, TE-rich, so this undercounts what a whole genome would show). Seven genes have evidence beyond the signature:

| gene | signature | other evidence |
|---|---|---|
| SSB0005255.1_g00190 | RNase H domain | a mitochondrial ABC transporter: TCDB 3.A.1 (E3), reference MDL2/ATM1 (E3, identity 0.30), ABC_tran competent, PANTHER ABC subfamily B; the gene model carries an RNase H fragment (chimeric?). Class `abc_transporter` -> `transposable_element`, name changes |
| SSB000637.1_g01540 | CCHC | a G-protein alpha subunit family protein (PANTHER PTHR10218, PF00503, TCDB 8.A.92) |
| SSB001774.1_g00830, SSB001968.1_g00870 | CCHC | nucleoside phosphorylase-like (PF01048), reference MIBiG BGC0000992 putative nucleoside phosphorylase-like protein (E3, identity 0.51), PANTHER ATP/GTP-binding protein-related |
| SSB000536.1_g01630 | RNase H domain | KofamScan assigns K03469 (ribonuclease HI), PANTHER RIBONUCLEASE H1 PTHR10642, cd13934: the likeliest cellular RNase H1 of the batch; named "ribonuclease" (rung N5) |
| SSB0005229.1_g00280 | CCHC | PANTHER PHD-type domain-containing protein PTHR47331, eggNOG K09250 (CNBP) |
| SSB000637.1_g01370 | RNase H domain | PANTHER PTHR10642, reference "hypothetical protein" (E3, identity 0.3) |

Weaker groups: **30 genes carry PANTHER's RIBONUCLEASE H1 family PTHR10642** (all RNase H domain genes; the name does not say whether they are cellular RNH1 paralogs or retrotransposon RNase H domains); **22 carry eggNOG's
K09250 (CNBP, the Gis2-like zinc-knuckle RNA-binding protein)** with KofamScan at 0.20-0.23 of its threshold (not assigned); 3 are "LDOC1 related" (a domesticated Gag-like family), 15 PANTHER "reverse transcriptase",
4 "Gag-related", 2 "ZINC FINGER CCHC DOMAIN CONTAINING PROTEIN", 1 "ZINC KNUCKLE DOMAINCONTAINING PROTEIN-RELATED". 59 carry the `housekeeping_candidate` flag, which is the uncorroborated eggNOG KO K01593 noise. No
gene of the batch had a regulation, transport or enzyme role before the decision AND one of the four signatures (the 136 were all `unknown_conserved`), so no functional role is lost in the batch.

**What the batch cannot show (probed with synthetic rows, `tests/test_annotation_reconcile.py` helpers, not a result):** the class map lists the TE classes ahead of every functional class, so a gene with a CCHC knuckle
and an E3 transcription-factor call, or with an E1 characterized reference (a regulator, an RNase H1 with its EC), is `te_derived` with the reference cited in its level (E1) and no conflict: the reference or the TF call is
named in the summary only. A genome input with a Gis2/CNBP-like protein or a real RNH1 would show this. The user's decision allows it; a later rule (the TE class yielding to an E1 reference or an E3 TF call) is a separate decision.

**B. The flag** (T785's measurement on this branch, the package's own functions over the study's kept Foldseek tables): 834 labelled dark representatives; **101 are flagged** (166 genes through the study's
cluster members; base 77 and 129), 19 of the 24 newly flagged by the CCHC knuckle, 5 by the RNase H domain. Of the 23 proteins T785 reported as flagged by the study's rule and not by the list (16 CCHC knuckle, 7 RNase H
domain) **21 are flagged now**; the 2 that are not (`SSB0005229.1_g00960`, `SSB000644.1_g00720`) carry only the RNase H-like superfamily, which stays excluded. Two more proteins (`SSB000637.1_g00700`,
`SSB000637.1_g03180`) are flagged through their family-level CCHC label. The reconciliation A/B (injected structure rows, list off against on): 102 genes differ, in `flags`, `summary` and (11) `evidence_ids`, in no other
field; all 102 are `unknown_conserved` and keep their names (101 rung N6d, 1 rung N6). Against the base with the same injected rows 142 genes differ: 116 become `te_derived` by their sequence signatures, 26 gain the
class `transposable_element` at E4 from the structural label alone (a structural neighbour names a class through the class map's identifiers, P2), none changes its name.

## Outcome

Built as decided and nothing else: four rows of one table moved from `excluded` to `te_specific`; the class map, the structure-te flag list, the tests and the documents follow. No code path of the classes changed (the class
`transposable_element` already reads every `te_specific` row), so the reconciliation version moves through the class map's checksum (the table is part of it) and the class map's version (1.12.0), and the flag list's version
is 1.1.0. Policies 1.49.0 and vocabulary 1.26.0 are unchanged.

What the decision costs, in numbers (section Measured): 136 genes of the kept batch change role (all `unknown_conserved` -> `te_derived`, E3), one changes its name (an ABC transporter, class -> InterPro name), none loses a name, no
gene with a functional role is affected in the batch. Seven genes carry cellular-function evidence besides the signature (a mitochondrial ABC transporter with an RNase H fragment, a G-protein alpha subunit, two nucleoside
phosphorylase-like proteins with a MIBiG reference, a PHD-type protein, the RNase HI with KofamScan's K03469, one RNase H domain protein with a weak reference); 30 carry PANTHER's RIBONUCLEASE H1 family and 22 eggNOG's CNBP
KO. The table in Measured lists the seven; `tests/test_annotation_reconcile.py::TestTransposableElementSignatures` pins two of them (the RNase HI and the ABC transporter) so a later change is deliberate.

**Not decided, left for the user (a follow-up card if wanted; T789 is free):** the class map lists the TE classes before every functional class. On a whole-genome input a Gis2/CNBP-like zinc-knuckle protein, or an RNH1 with an
E1 Swiss-Prot reference, would be `te_derived` (synthetic probes: a CCHC knuckle with an E3 `tf` call, or with an E1 characterized reference with a regulation category, gives `te_derived` at E3 / E1, with the reference or the
TF call named in the summary and no conflict). Options: leave it (the decision as given), let the TE class yield to an E1 reference or an E3 TF call, or restrict the CCHC/RNase H signatures to a gene with a second TE
signal (the batch has 387 carriers: 249 already `te_derived`, 136 would need that second signal). The batch cannot say how often it matters on a genome.

**Notes.** (1) A structural neighbour names a class through the class map's own identifiers (P2), so a dark gene whose structural label carries one of the four now has the class `transposable_element` at E4 (no role), with
the flag list on or off: 26 genes in the injected replay. (2) The tests of the two fixtures that said "ambiguous signatures stay out" were changed on purpose: `expected_flag` of `cchc_knuckle` and `rnase_h_domain_protein`
(`structure_te_like.records.json`), `EXCLUDED` and the table's counts (`test_annotation_reconcile.py`), the list's version (1.0.0 -> 1.1.0, six assertions of `test_structure_te_like.py`), the synthetic row `pf:PF00098` that
fired nothing (now `clan:CL0511` + `isf:IPR036875`) and the example of a refused `te_specific` row (`pf:PF00075` -> `pf:PF00385`). (3) The T776 and T785 cards keep their text as history.
