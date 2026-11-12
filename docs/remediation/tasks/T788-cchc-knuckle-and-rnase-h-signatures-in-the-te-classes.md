# T788 · The CCHC zinc knuckle and RNase H domain signatures join the transposable-element classes

**Status:** done (branch t788-cchc-rnaseh-te-signatures, three commits off t785-structure-te-like-flag 875c5a25 (card T785, PR #538): the first moves the four signatures into the TE class, the second ranks them below every functional class ("Rank below functional"), the third makes a confirmed E1 reference outrank them too ("Also an E1 reference"), the user's answers of 2026-11-12; verified: ruff 0, the unit tier, `npm --prefix web test`, read-only replays of the 368 kept Starships (reconciliation) and of T785's measurement; not run: the integration tier, a live run with `--structure-search`, any whole-genome input)

**Feature:** BGC Annotate · transposable-element classes (T776) and the structure-search transposon review flag (T785)

BGC Annotate · effort S · decided · depends on: T776 (`tf/te_signatures_added.tsv`, the TE classes), T785 (`structure_te_like`) · spec: `docs/bgc_annotate.md` §6.1 rule 3 and §34, rules BA-11 and BA-46

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, the spec sections named above and the files listed under **Files**.

## The user's decision (2026-11-12, verbatim)

"include these two CCHC knuckle and RNase H signatures in TE classes."

It reverses part of the user's T776 answer of 2026-11-11 (Q1, "follow recommendations"): twelve ambiguous signatures stayed out of the TE classes because host proteins share them. The decision moves
four of the twelve rows of `src/funsuite_bgc_np/resources/tf/te_signatures_added.tsv` from kind `excluded` to a TE kind (`te_specific` in the first commit, `te_fallback` in the second), `curation_status` `confirmed`:

- **CCHC knuckle:** `IPR001878` (InterPro Znf_CCHC, "Zinc finger, CCHC-type") and `PF00098` (Pfam zf-CCHC, "Zinc knuckle").
- **RNase H:** `IPR002156` (InterPro RNaseH_domain, "Ribonuclease H domain") and `PF00075` (Pfam RNase_H).

Not part of the decision, and unchanged: the other eight excluded rows (chromo and chromo shadow IPR000953, IPR023780, PF00385; BRCT PF00533; the ZBED1 RNase-like domains PF27041, PF27039; PIF1 PF05970; Piwi
PF02171), and the broad structural superfamilies wherever they are listed (RNase H-like IPR012337, SSF53098, CATH 3.30.420.10, IPR036397; the CCHC superfamily IPR036875 and its clan, SCOP and CATH units; the
DNA/RNA polymerase superfamily), which are in no table of the TE classes and in `structure_search/te_like_units.tsv` stay `excluded`.

## The user's second answer (2026-11-12, "Rank below functional", verbatim)

The first form (the four as `te_specific`, the TE class listed before every functional class) made a TF call, an E1 reference's class or a functional family lose to the signature. The user chose the option
"Rank below functional", whose text is: "These four signatures give the transposon class only when the gene has no other protein class (a functional family, a TF call, an E1 reference's class). The 135 genes with
no class still become te_derived; the ABC transporter keeps its class; a cellular RNH1 or Gis2 on a genome keeps its function. The other TE signatures keep their top rank."

## The user's third answer (2026-11-12, "Also an E1 reference", verbatim)

On the gap the second commit left (a cellular RNH1 or Gis2 with an E1 reference but no class of the map was still `te_derived`) the user chose "Also an E1 reference": "The four signatures apply only when the gene has no other class
AND no experimentally characterized (E1) reference. Batch: no change (all 135 movers are at E3, none has an E1 reference). On a genome, a characterized RNH1 or Gis2 homolog keeps its function. Weaker evidence (e.g. the KofamScan
ribonuclease HI at E3) still moves."

## What changed

- `resources/tf/te_signatures_added.tsv`: the four rows are kind `te_fallback` (a new kind: a TE signature that ranks below every functional class); the reason says the user's decision of 2026-11-12 (T788) reverses the exclusion of
  2026-11-11 (T776), cites "Rank below functional", and keeps the old reason as history. Class `transposable_element`, role `te_derived`. Now 12 `te_specific`, 4 `te_fallback`, 1 `domesticated`, 8 `excluded`.
- `resources/annotation_class_map.yaml` 1.13.0: the key `match.fallback` (identifiers that give a class only to a gene with no other class), set on `transposable_element` with `signature_table` kind `te_fallback`; one class name
  and one role come out. `bgc_annotate/reconcile.py`: `ProteinClass.fallback`, the strict reading of the key, `fallback_matches`, and the step in the class cascade: after the classes of the rows (CAZy consensus and P7's
  drops included) and the class of an E1 reference (P1, T534), before the structural neighbour's class (P2, which now also counts a fallback unit when it finds no other class). Any other class outranks at any level;
  the summary says the signature was outranked (`§6.1 rule 3, card T788`) and cites its row; no conflict is raised. The other TE signatures (`any`) keep their place in the class map's order.
  **Third commit (class map 1.14.0):** the fallback also needs no confirmed E1 reference, and the predicate is reconciliation's own `e1_rows` (the E1 `ref_hit`s that P1, T534 and T468 count as a characterized reference, whatever
  the function and whether or not it maps to a class; an E1 candidate that P1 does not confirm, for instance one blocked by a degraded catalytic domain, is not in it). The gene then gets what it would get without the four
  signatures; the summary says "... rank(s) below a characterized (E1) reference and is/are outranked by the characterized reference <name>", cites the signature's row and the reference, and raises no conflict. The structural
  neighbour (P2) yields too: a fallback unit of a structural label names no class beside an E1 reference, a top-ranked TE unit still does (as before the card). The other TE signatures still beat an E1 reference (checked on the
  code before the change: Pfam PF00078 plus an E1 reference of EC 3.1.26.4 is `te_derived` at E1).
- `resources/structure_search/te_like_units.tsv` 1.1.0 and `bgc_annotate/structure_te_like.py`: the four signatures fire the flag through the TE table (`pf:PF00098`, `ipf:IPR001878`, `pf:PF00075`, `ipf:IPR002156`);
  no row of the list names them (it reads `te_fallback` rows as transposon units: the rank means nothing to a flag on a dark gene). The reasons of the rows that said the user kept these signatures out (the CCHC and RNase H name patterns, the CCHC fold units) now say what stays excluded and why. The resolution
  rule for a unit one source signs and another excludes is explicit and tested: an own `excluded` row of the list removes an imported `te_specific` unit (`overridden`), and an own `te_specific` row of a unit a TE
  table excludes is refused (`TeLikeError`). The flag is unchanged by the rank: it is still set only on a gene whose FINAL role is `unknown` or `unknown_conserved`.
- **Not touched, and read to confirm:** `tf/te_domains.tsv` and the TF annotator's `te_confusable` discount (`bgc_annotate/tf.py` `load_te_domains` reads that file only; a test already pins 147 families and no overlap with the
  signatures table).
- Documentation: `CLAUDE.md`, `docs/bgc_annotate.md` (§6.1 rule 3, §34), `docs/features_and_rules.md` (BA-11, BA-46), `resources/tf/README.md`.
- Tests: `tests/test_annotation_reconcile.py::TestTransposableElementSignatures` (the table's counts, the classes and the `fallback` key, five new real genes in `tests/fixtures/annotation/te_signatures/rows.json`, an A/B against
  the class map without the fallback; `test_t788_the_four_signatures_rank_below_a_functional_class` (the four signatures x a TF call at E3, a P450 family, the class of an E1 reference), `test_t788_the_other_te_signatures_keep_their_top_rank`,
  `test_t788_any_other_class_outranks_at_any_level_and_a_class_that_is_dropped_does_not`, `test_t788_an_abc_transporter_with_an_rnase_h_fragment_keeps_its_class_and_its_name`,
  `test_t788_an_rnase_hi_with_an_assigned_ko_has_no_class_to_outrank_the_signature`, `test_t788_the_class_map_reads_a_fallback_strictly`; the E1 reference: `test_t788_the_four_signatures_yield_to_a_confirmed_e1_reference_whatever_its_function` (RNH1, EC 3.1.26.4, and a Gis2-like CCHC protein, each with the Pfam and the
  InterPro form, and a reference with no shown activity: the gene is the same as without the signature but for the summary and the evidence ids), `test_t788_an_e3_reference_a_kofamscan_ko_or_a_class_less_family_does_not_outrank`,
  `test_t788_the_other_te_signatures_still_beat_an_e1_reference`, `test_t788_an_e1_candidate_that_p1_does_not_confirm_does_not_outrank`), `tests/test_structure_te_like.py` (the four units fire, their broad folds and the other eight signatures do not, the resolution rule, the flag changes nothing but its own fields), and the
  two flipped `expected_flag` values of `tests/fixtures/annotation/structure_te_like.records.json`, and `TestTheClassOfAStructuralNeighbour` (including `test_a_structural_fallback_unit_yields_to_a_confirmed_e1_reference_too`; the four units name the TE class for a dark gene with no class, a
  functional family unit in the same label names that class, a sequence signature of the four names the class before a structural neighbour does).

## Measured (read-only, the 368 kept Starships, 25,294 genes; scripts in the orchestrator's scratchpad)

**A. Reconciliation replay**, base (`875c5a25`, the tree of main `f062981a`) against the second commit, on the kept evidence tables. 387 genes carry one of the four signatures: 249 were `te_derived` already through another
signature, 2 are Starship machinery and stay so, 1 is an ABC transporter that keeps its class, and **135 change: role `unknown_conserved` -> `te_derived`, protein class None -> `transposable_element`** (exactly these
transitions; level unchanged; `transitions.py`: `role {(unknown_conserved, te_derived): 135}`, `class {(None, transposable_element): 135}`, level none, **0 name changes, 0 names lost**). 79 are caused by the CCHC knuckle
and 56 by the RNase H domain (the first form's 136 less the ABC transporter, which carried the RNase H domain). Other fields: `summary` and `evidence_ids` only (136 genes with a summary change: the 135 and the ABC transporter, whose summary gains
the outranked sentence). **SSB0005255.1_g00190 keeps `abc_transporter`, subclass 3.A.1, the role withheld (`transport_role_withheld`) and the name "ABC transporter".** The 135 keep the name they had (134 rung N6, 1 rung N5).
The first form had moved 136 genes and renamed that transporter.

**Host proteins among the 135.** "Rank below functional" protects a gene that HAS a class; the 135 have none by construction (the class map has no class for them), so the genes with cellular-function evidence that is not a class
of the map still become `te_derived`. Six: SSB000637.1_g01540 (a G-protein alpha subunit: PANTHER PTHR10218, PF00503, TCDB 8.A.92 is an accessory family, no class), SSB001774.1_g00830 and SSB001968.1_g00870 (nucleoside
phosphorylase-like PF01048 with a MIBiG BGC0000992 reference at E3, identity 0.51: a reference's E3 row, not an E1 class), SSB000536.1_g01630 (RNase HI: KofamScan-assigned K03469, PTHR10642, cd13934; named "ribonuclease"),
SSB0005229.1_g00280 (PHD-type PTHR47331, eggNOG K09250) and SSB000637.1_g01370 (PTHR10642, a weak E3 reference). Weaker groups among the 135: 30 carry PANTHER's RIBONUCLEASE H1 family PTHR10642, 22 eggNOG's K09250 (CNBP, the
Gis2-like zinc-knuckle protein; KofamScan at 0.20-0.23 of its threshold, not assigned), 3 "LDOC1 related". None had a functional role before (all `unknown_conserved`), so no role is lost in the batch.

**What the rank protects (the unit tests above; after the third commit the E1 reference protects as well):** a CCHC knuckle or RNase H domain gene with an E3 `tf` call is `regulation` / `transcription_factor`; with a P450 domain `tailoring` / `cytochrome_p450`;
with an E1 reference whose EC lies in a group that defines a class (EC 2.1.1.-: `methyltransferase`, T534) `tailoring` / `methyltransferase` at E1; each with the signature named as outranked and no conflict. **What the second commit alone did not protect:**
a gene that has no CLASS in the map. An RNH1 with an E1 Swiss-Prot reference (EC 3.1.26.4) was still `te_derived` at E1 (no class of the map is defined by EC 3.1.26 and the signed name table has no RNase H entry); the third commit
closes that gap. Still unprotected, by the user's choice: weaker evidence (an E3 reference, a KofamScan KO such as K03469, a PANTHER family) and an E4 `tf_candidate` `conditional_only` row (79 genes of the batch), which is no class.

**B. The flag** (T785's measurement on this branch, the package's own functions over the study's kept Foldseek tables): 834 labelled dark representatives; **101 are flagged** (166 genes through the study's
cluster members; base 77 and 129), 19 of the 24 newly flagged by the CCHC knuckle, 5 by the RNase H domain. Of the 23 proteins T785 reported as flagged by the study's rule and not by the list (16 CCHC knuckle, 7 RNase H
domain) **21 are flagged now**; the 2 that are not (`SSB0005229.1_g00960`, `SSB000644.1_g00720`) carry only the RNase H-like superfamily, which stays excluded. Two more proteins (`SSB000637.1_g00700`,
`SSB000637.1_g03180`) are flagged through their family-level CCHC label. The reconciliation A/B (injected structure rows, list off against on): 102 genes differ, in `flags`, `summary` and (11) `evidence_ids`, in no other
field; all 102 are `unknown_conserved` and keep their names (101 rung N6d, 1 rung N6). Against the base with the same injected rows 142 genes differ: 116 become `te_derived` by their sequence signatures, 26 gain the
class `transposable_element` at E4 from the structural label alone (a structural neighbour names a class through the class map's identifiers, P2, only for a gene with no other class: all 26 have none), none changes its name. The
second commit changes none of these numbers: the flagged set (101 proteins, 166 genes; 102 in the replay) and the 142 are the first commit's.

## Outcome

Built as decided: four rows of `te_signatures_added.tsv` moved from `excluded` to the new kind `te_fallback`, ranked below every functional class by the class map's new `match.fallback` key (the user's answer "Rank below functional"
of 2026-11-12, verbatim above) and below a confirmed E1 reference (the answer "Also an E1 reference", verbatim above). The reconciliation version moves through the class map (1.14.0), the table's checksum and the code; the flag
list is 1.1.0; policies 1.49.0 and vocabulary 1.26.0 are unchanged.

**What it does, in numbers (section Measured):** 135 genes of the kept batch go from `unknown_conserved` with no class to `te_derived` at E3, none changes its name, none has an E1 reference; the ABC transporter keeps its class and name;
249 carriers were already `te_derived` and 2 Starship machinery genes are unchanged. The third commit changes no gene of the batch against the second (the replay is identical field for field, 25,294 genes, 370 BGCs), and T785's flag
fires on the same 101 of the 834 labelled dark representatives (77 before).

**What stays outside the rule, by the user's choice:** a gene with a cellular function and neither a class of the map nor an E1 reference still becomes `te_derived`: in the batch six genes with evidence beyond the signature (listed in
Measured: the G-protein alpha protein, two nucleoside phosphorylase-like proteins with an E3 MIBiG reference, the PHD-type protein, the RNase HI with KofamScan's K03469, one with a weak E3 reference) and 30 with PANTHER's RIBONUCLEASE
H1 family. Any other class outranks at any level, an E4 class included (a P450 domain row at E4 gives the class and no role, and the E3 signature does not take it back); the batch has no such gene.

**Notes.** (1) A structural neighbour names a class through the class map's own identifiers (P2): a dark gene whose structural label carries one of the four has the class `transposable_element` at E4 (no role) when it has no other
class and no E1 reference, with the flag list on or off. (2) The tests of the two fixtures that said "ambiguous signatures stay out" were changed on purpose: `expected_flag` of `cchc_knuckle` and `rnase_h_domain_protein`
(`structure_te_like.records.json`), `EXCLUDED` and the table's counts (`test_annotation_reconcile.py`), the list's version (1.0.0 -> 1.1.0, six assertions of `test_structure_te_like.py`), the synthetic row `pf:PF00098` that
fired nothing (now `clan:CL0511` + `isf:IPR036875`) and the example of a refused `te_specific` row (`pf:PF00075` -> `pf:PF00385`). (3) The T776 and T785 cards keep their text as history.
