# T348 · Annotation: review the class map's default roles and the reconciliation choices T279 made (decision card)

**Status:** todo (decided 2026-10-21, decision 42: confirm the twelve choices as they are, with the PI, before T282)

**Feature:** BGC Annotate (Step 2)

BGC Annotate (Step 2) · effort S · depends on: T279 (stacked below) · helps: T281, T282

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, `docs/bgc_annotate.md` §6 and §23, and
`src/funsuite_bgc_np/resources/annotation_class_map.yaml`.

## Decided (the user, 2026-10-21, decision 42)

- The sheet's answer A: "Confirm them as they are, with the PI, before T282." The twelve choices stand as T279 built them.
  What remains is the PI's confirmation, then the class map's `curation_status` set to `confirmed` (the Task's last step); no
  change to `annotation_class_map.yaml`, `annotation_policies.yaml` or `reconcile.py` unless the PI asks for one. T282
  calibrates after it.
- Choice 12 (the BGC summary carries every BGC-level row) is about the report; how the web receives those rows is T350's,
  decided B the same day (served per BGC through an endpoint, out of the merged dataset).
- Choice 9 meets T342's switch, which decision 42 turns on: a TCDB family alone no longer gives `transport` on a protein with no
  transmembrane segment (the GRASP AFUA_6G08620).
- Choice 7 (icsbgc's anchor a rule-based core call, f-BGM's an ML vote) sits beside T354's answer (D, card on PR #255):
  FunBGCeX's profile-HMM classes count as rule-based core calls, its `RiPP PP` as an ML vote.

## Why this card exists

Spec §6.1 says the default role comes "from the class map applied to the gene's strongest evidence"; the class map was
T279's to write and is marked `curation_status: proposed`. Writing it, and turning P1, P10 and §6.1 rule 3 into code, meant
choices the spec does not state. They are listed here so the user (with the PI) confirms or changes them; each is data in
the class map or the policies file, so a change is an edit and a test, never a redesign. Measured on NC_007199.1 (spec
§23.10): 27 of the 33 genes of the four known clusters (gliotoxin, fumiquinazoline, pyripyropene, fumisoquin) get the role
their characterized references state or MIBiG records, except the ones named below.

## The choices

1. **Classes whose role the class does not tell are `other_enzymatic`**: PLP-dependent enzymes (aminotransferases), ATP-grasp
   enzymes, peptidases (MEROPS and Pfam), glycoside hydrolases / esterases / lyases (CAZy), CAZy AA, a standalone
   adenylate-forming enzyme. On NC_007199.1 this makes GliI (aminotransferase) and GliJ (dipeptidase) of gliotoxin, FsqD
   (ATP-grasp) of fumisoquin and Pyr1 (nicotinic acid-CoA ligase) of pyripyropene `other_enzymatic`, where the literature
   gives them a tailoring (GliI, GliJ) or a precursor (Pyr1) function. Alternative: map some of them to `tailoring` or
   `precursor_biosynthesis` (a claim the class alone does not make).
2. **No class for a gamma-glutamyl cyclotransferase (AclK-like, PF28338) or a thioredoxin reductase (Pyr_redox_2, PF07992)**:
   GliK and GliT are `unknown_conserved`. Adding a class names a role for every such protein, including primary ones.
3. **UbiA prenyltransferases are `tailoring` but core-compatible** (a SMIPS `DMATS` anchor on one makes it
   `scaffold_biosynthesis`: Pyr6, AFUA_6G07240), and so are polyprenyl diphosphate synthases (`precursor_biosynthesis`).
4. **The order of the role votes at one level**: a characterized reference's own role (an experimental E1 candidate's MIBiG
   category or MITE tailoring reaction, P1), then a rule-based core call (P10), then the class. This makes FmqC
   `tailoring` (MIBiG's own category for it) with P1 and P10 conflicts, as the gold set labels it. Alternative: the class
   first (FmqC would be `scaffold_biosynthesis`).
5. **A reference's role only from an E1 candidate** (identity >= 0.50, both coverages >= 0.80, experimental), never from a
   weaker hit: a MITE "Cyclization" tailoring reaction at low identity would otherwise make Pyr4's terpene cyclase
   `tailoring`.
6. **A role only from evidence at E3 or stronger** (§6.1 rule 3 as built): E4-only genes are `unknown_conserved`.
7. **icsbgc's PF05141 anchor counts as a rule-based core call** (like antiSMASH's and SMIPS's), **f-BGM's as an ML vote**
   (like CoreFinder's): §13 left both to T279.
8. **A gene a miner calls a core gene is never an edge gene** (P4, P13): otherwise core genes at a BGC's end were flagged
   `membership_support_weak`.
9. **TCDB-only classes rank last** (a TC family from DIAMOND's best hit names a transport system less surely than a domain
   class), and **TCDB's class 8 ("Accessory Factors Involved in Transport") gives no role** (the FKBP AFUA_6G12170 is
   `unknown_conserved`). With card T342's switch off (spec), a TCDB family alone still gives `transport` (the GRASP
   AFUA_6G08620, `9.A.48`).
10. **"Class-consistent" is read on the characterized reference's EC numbers** against the class's `ec_prefixes`; a class
    that is no enzyme family (a transporter, a TF) allows none (EC 7, translocases, for transporters).
11. **Integrity of a gene with no `integrity_status` row**: `not_applicable` for a class that is no enzyme family, else
    `not_assessed`; so a characterized transporter or TF reaches E1 (GliA, FmqE, FsqE, GliZ, FsqA), an enzyme with no
    T277 rule never does (GliP, GliK, the NRPSs).
12. **The BGC summary carries every BGC-level row** (`context_rows`, as the contract says): 1,097 rows, most of the 2.2 MB
    report on NC_007199.1 (107 KB before T279), merged into the dataset the web reads. T281 may want ids only.

## Task

Record the answers in a `## Decided` section here; apply them to `annotation_class_map.yaml` / `annotation_policies.yaml`
and `reconcile.py`, with their tests (`tests/test_annotation_reconcile.py`) and spec §6 / §23; set the class map's
`curation_status` to `confirmed` for what is confirmed.

## Board review (2026-11-04)

The class map is version 1.9.0 with 42 classes (the Starship classes included), still `curation_status: proposed`. Choices 7 (T354), 9 (T522, T539, T540) and 12 (T350) were settled since. Book one PI session for this card, T386, T476's naming tables, T571, T535 item 6 and the other `proposed` / `auto` resource files (policies, `reference_name_to_class.tsv`, `taxon_synonyms.tsv`, `function_sentence_patterns.yaml`, `ko_specificity`, `transport_calls.yaml`, `reference_gene_roles.yaml`), and ask in it for the held-out genome list T441 and T619 share.
