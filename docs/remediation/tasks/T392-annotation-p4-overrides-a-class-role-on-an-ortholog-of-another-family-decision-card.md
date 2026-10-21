# T392 · Annotation: P4 overrides a gene's own class role on a KEGG ortholog of another family (decision card)

**Status:** done (t392-p4-keeps-a-class-role-and-only-flags, this commit; decision 44's option B applied: P4 keeps a role the gene's own class gives at E3 or stronger, read as reconciliation's class vote, and only adds its flag, which now names the ortholog and its listed maps, and P13's at an edge; verified by 11 new unit tests on T346's measured cases with 6 source mutants each caught, the non-integration suite, ruff 0, and a reconciliation-only A/B on a copy of T346's cached NC_007199.1 tree, T346's tip against the branch: AFUA_6G00510 back to `tailoring`, AFUA_6G09470 `te_derived`, AFUA_6G08440 `tailoring` and AFUA_6G00300 `other_enzymatic`, `housekeeping_likely` 9 to 5, `housekeeping_candidate` 15 and `membership_support_weak` 75 unchanged, a re-run identical; not verified: P4 against T282's gold set (T282's work), the web pages (no web or contract change); follow-up decision card T396)

**Feature:** BGC Annotate (Step 2)

BGC Annotate (Step 2) · effort S (A, B), M (C, D) · depends on: T346 (the KO list it measured) · helps: T282, T348

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, `docs/bgc_annotate.md` §6.2 (P4) and §23 item 10
(*T346's KO list*), and `src/funsuite_bgc_np/bgc_annotate/reconcile.py` (`reconcile`, the P4 block).

## Decided (the user, 2026-10-21, decision 44)

Option **B**, the recommendation: "**P4 keeps a role the gene's own class gives at E3 or better and only adds its flag**
(it no longer takes that role away on a primary-metabolism KO)."

The orchestrator's brief for the card added: define "the gene's own class gives a role at E3 or better" from the code (the
class map and the level the class evidence reaches in reconciliation), not by hand; P4's flag is still recorded with its
KO and map; a gene whose role came from nothing stronger than the KO still becomes `housekeeping_likely` as before.

## Why this card exists

T346 (decision 42) filled P4's KO list (`resources/primary_metabolism_kos.yaml`: 2,900 orthologs of 49 KEGG maps). P4 as
the spec writes it and T279 built it flags a gene whose eggNOG KEGG ortholog is listed and that no miner calls a core
gene, and gives it the role `housekeeping_likely` at a BGC edge **whatever role its own evidence gave** (only
`starship_machinery` is kept). Measured on NC_007199.1 (T346, §23 item 10: 15 genes flagged, 9 `housekeeping_likely`):

- **AFUA_6G00510** (BGC_001, gene 26 of 28): a zinc medium-chain dehydrogenase (UniProt Q4W905, "Zinc-containing alcohol
  dehydrogenase family"), `tailoring` E3 by its class, closest reference the BGC medium-chain dehydrogenase SubH
  (FunBGCs, identity 0.465). eggNOG-mapper gives it K00002, an aldo-keto reductase's ortholog (AKR1A1), listed through
  glycolysis (00010), pyruvate (00620) and glycerolipid (00561) metabolism. P4 makes it `housekeeping_likely` and BGC_001
  loses its only tailoring gene.
- **AFUA_6G09470** (BGC_007, gene 5 of 37): `te_derived` E3 (transposase / RNase H domains, eggNOG COG category X), with
  K01593 (aromatic amino acid decarboxylase), K07188 and K20703 from its seed ortholog at 0.687. P4 makes it
  `housekeeping_likely`.
- **AFUA_6G09590** (BGC_007, gene 15 of 37): a zinc alcohol dehydrogenase (Q4WMK4), `tailoring`, references BGC
  trans-enoylreductases (TazJ 0.34, XenG 0.315); eggNOG gives it K01113 (alkaline phosphatase D, folate map 00790). In the
  middle of its BGC, so only the `housekeeping_candidate` flag.
- On the other side, **AFUA_6G08440** (BGC_006, gene 3 of 27): `tailoring` by its FAD-dependent amine oxidase class, but
  UniProt's Q4WMW9 is a protoporphyrinogen oxidase (its subfamily rule) and Swiss-Prot's yeast and fission yeast
  oxidases are its references (0.27, 0.33); K00231 (porphyrin metabolism). Here P4's `housekeeping_likely` is probably
  right and the class map's role (card T348) the doubtful one.

The left-out maps of T346 (00061, 00100, 00130, 00440, 00460, 00480) already keep four genes off (a mutant list measured
it: the GST AFUA_6G03390, two beta-glucosidases and pyripyropene's Pyr1); these three cases are not a map's: the ortholog
eggNOG transfers is of another enzyme family than the gene's own evidence.

## Options

- **A. Keep P4 as built.** Accept these cases until T282's benchmark measures P4; the summaries say "Role from P4".
- **B. P4 keeps a role the gene's own class gave at E3 or stronger** (`tailoring`, `scaffold_biosynthesis`,
  `precursor_biosynthesis`, `te_derived`, ...): such a gene gets the `housekeeping_candidate` flag (and P13's flag at an
  edge) but keeps its role; only a gene with no role-giving class (`unknown_conserved`, `other_enzymatic`?, `unknown`)
  becomes `housekeeping_likely`. A spec change (§6.2 P4). On NC_007199.1: AFUA_6G00510 stays `tailoring`, AFUA_6G09470
  `te_derived`, and AFUA_6G08440 `tailoring` with the flag (its role is then T348's question).
- **C. P4 counts an ortholog only when it agrees with the gene's class**: the EC numbers eggNOG gives with the ortholog
  must begin as the class's `ec_prefixes` allow (P1's rule), and a class that is no enzyme family (TE-derived,
  transporter, TF) counts none. Catches AFUA_6G09590 (EC 3.1.3.1 on a dehydrogenase) and AFUA_6G09470; not
  AFUA_6G00510 (K00002's EC 1.1.1.2 is an alcohol dehydrogenase's).
- **D. Leave out, in the build script, the orthologs of generic oxidoreductase families** that BGC tailoring enzymes
  share with primary metabolism (alcohol and aldehyde dehydrogenases such as K00001, K00002, K00121, K00128), each with
  its reason. A curation of the list, not of the rule; catches AFUA_6G00510 only.

Recommendation: **B** (a role the gene's own evidence gave is not taken away by an ortholog transfer; the flag still
says what P4 saw), with T282 measuring P4 on the gold set before any further tuning.

## Task

Record the answer in a `## Decided` section here. For B or C, change the P4 block of `reconcile.py` and its policy text in
`annotation_policies.yaml` (the reconciliation version changes with the policies), spec §6.2 P4 and §23, and add tests on
synthetic rows in `tests/test_annotation_reconcile.py`; for D, the curation of `build_primary_metabolism_kos.py` and the
file it writes. Measure on a copy of the cached NC_007199.1 tree (T346's recipe: `$SCRATCH/T346/live.sh`,
`T346/scripts/compare.py`), base against branch.

## Outcome

Done on `t392-p4-keeps-a-class-role-and-only-flags` (off T346's tip `7a010691`), one commit.

- **The rule** (`reconcile.py`, `annotation_policies.yaml` 1.3.0 P4 and P13). "The gene's own class gives a role at E3 or
  better" is reconciliation's class vote, nothing else: the gene's class (§6.1 rule 3, after P7 and the E2 re-read) has
  a role in the class map and its rows reach `role_giving_max_level` (E3) or stronger. `call_protein` keeps that vote as
  `ProteinCall.class_vote`; P4, at a BGC edge, keeps the gene's role when the vote exists (or when the gene is the
  candidate captain, P5, as before) and otherwise gives `housekeeping_likely` as T346 did. So every role the class map
  gives counts, `te_derived` and `other_enzymatic` included; a class with no role (`tcdb_accessory_factor`) or reached at
  E4 only (a MEROPS family under T340's floor) protects nothing. The policy carries the switch as data
  (`class_role_kept: true`; `false` gives back T346's rule, which a test checks), refused when it is not a boolean.
- **The flag** (`housekeeping_candidate`) names each listed ortholog with the KO list's maps that hold it ("a
  primary-metabolism KEGG ortholog (P4): K00002 (map00010, map00561, map00620)"; `Resources.ko_maps` indexes the KO
  file's `maps`). A gene P4 acts on at an edge says so in its summary, after the role's source: "Role from P4: a
  primary-metabolism KEGG ortholog at a BGC edge, K01613 (map00564)." or "P4 keeps the role: the class medium-chain
  dehydrogenase/reductase gives tailoring at E3 (card T392), at a BGC edge with the primary-metabolism KEGG ortholog
  K00002 (map00010, map00561, map00620)."
- **P13** flags every edge gene P4 flags, whether P4 gave or kept its role (option B's "and P13's flag at an edge"); its
  reason now states the rule ("an edge gene with a primary-metabolism KEGG ortholog (P4) or that CoreFinder calls other,
  with no co-evolution support (P13)"). A side effect, no case on any tree read: a candidate captain at a BGC edge with a
  listed ortholog now carries P13's flag too (T346 gave it `housekeeping_candidate` only).
- **The KO file's header** (and the build script's `HEADER`, which a test keeps equal) says the class exception; its
  sha256 changes, its data do not.
- **Tests** (`tests/test_annotation_reconcile.py`, `TestP4KeepsAClassRole`, 11 tests): T346's seven measured genes as
  synthetic rows (their InterProScan Pfam matches, listed ortholog, CoreFinder label and, for AFUA_6G00300, the competent
  PLP domain and Swiss-Prot's LCB2 at 0.53) at an edge or in the middle as on NC_007199.1, the switch off giving T346's
  roles, an E4 class, a reference's role with no class role, the captain, and six source mutants of `reconcile.py`
  (loaded as a module of their own), each caught: P4 taking every class role (T346 in code), any class protecting at
  any level, the kept roles listed by hand (P4's biosynthetic roles), T346's P13, the flag without its ortholog, and
  `housekeeping_likely` in the middle of a BGC.
- **Measured** (spec §23 item 10, *T392's kept class roles*; `$SCRATCH/T392/live.sh`, T346's recipe on a copy of
  `T346/trees/branch`, `scripts/compare.py` and `scripts/breakdown.py`): roles back for AFUA_6G00510 `tailoring`
  (BGC_001 26/28), AFUA_6G09470 `te_derived` (BGC_007 5/37), AFUA_6G08440 `tailoring` (BGC_006 3/27) and AFUA_6G00300
  `other_enzymatic` (BGC_001 6/28, E1); `housekeeping_likely` 9 to 5 (AFUA_6G00260, AFUA_6G03530, AFUA_6G03540,
  AFUA_6G03590, AFUA_6G09440); flags unchanged (`housekeeping_candidate` 15, `membership_support_weak` 75, the four
  kept-role genes keep P13's); AFUA_6G09590 and the five other mid-BGC candidates unchanged. 81 gene records differ, 4 by
  role, the rest by the flag reasons (66 by P13's reason alone) and the summaries of the 9 edge genes P4 acted on.
  **AFUA_6G08440** (UniProt Q4WMW9, protoporphyrinogen oxidase subfamily), the one case T346 judged P4 right on, is now
  `tailoring` with both flags: what decision 44 asks (the card's option B said so), but probably not the biology; its FAD
  amine oxidase class giving `tailoring` is card T348's question. **AFUA_6G00300** keeps `other_enzymatic` although its
  own E1 reference is the primary-metabolism serine palmitoyltransferase LCB2: the card's option B wrote
  "`other_enzymatic`?", the code's class map gives that role, so it counts; card T396 puts the question to the user.
- **Follow-up**: decision card T396 (does P4 keep `other_enzymatic`, and a characterized reference's own role on a gene
  whose class gives none?). Not done: P4 against T282's gold set (T282).
