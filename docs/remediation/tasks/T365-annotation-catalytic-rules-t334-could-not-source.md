# T365 · Annotation: the catalytic rules T334 could not source, and one decision on the NRPS reductase domain

**Status:** done (t365-catalytic-rules-pf07993-and-the-rest, this commit; decision 43 applied: a rule on PF07993, thioester_reductase_tyr_lys, but on two fungal CARs whose papers source the Tyr and Lys, not on ATR12 and the Nocardia CAR, whose papers do not; the Walker B aspartate added with FhuC and MacB as references (BmrA/HisP references no more); Tgs1 added; CPY stays out (a read source says its Asp449 mutant keeps activity: decision card T388); build: 17 rules on 27 models, 57 references, all competent, every essential mutant degraded; test_annotation_catalytic 155 passed + the integration test on the real install; unit suite 5196 passed; ruff 0; A/B on a copy of the cached NC_007199.1 tree: 3 new competent domains, 2 genes not_assessed -> competent, no level/role/BGC change; every host must rerun funsuite setup --tools catalytic_integrity; unverified: the PF07993 rule on a PKS R domain, and Stennicke 1996 / Mol Cell 2002 / BmrA's JBC paper unread)

**Feature:** BGC Annotate (Step 2)

BGC Annotate (Step 2) · effort S-M · depends on: T334 · helps: T279, T282

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, `docs/bgc_annotate.md` §4.4 and §16, and the
files listed under **Files**. The source rule of T277 and T334 is binding: every residue is cited (an M-CSA entry, a
UniProtKB feature with experimental evidence, or a paper read and quoted by PubMed id); an abstract that does not name
the residue is not a source; a full text that is not open access leaves the item out; a catalytic residue is never
inferred from conservation or from a Pfam model alone. A rule is active only when every reference reads `competent` and
each essential-residue mutant reads `degraded` (the build refuses it otherwise).

## Decided (the user, 2026-10-21, decision 43)

- Item 3, PF07993: **option B, add a rule**, against the recommendation (A, no rule). The rule checks the SDR-like Tyr and Lys of the thioester reductase (R) domain, with the fungal carboxylic acid reductase ATR12 of *A. nidulans* (A0A1U8QWA2, Tyr812, PMID 31061132) and the *Nocardia* CAR (Q6RKB1, Ser689, PMID 17102130) as references once their papers are read. T334's rules apply: every residue cited from a read source, each reference competent and each essential-residue mutant degraded, or the item stays in `left_out` with the reason.
- Spec §16 keeps the rules off NRPS and PKS domains: it gains this exception, stated with the user's decision. On Af293 chromosome 6 the rule labels the R domain of the NRPS-like A-T-R protein AFUA_6G08560; measure it.

## Why this card exists

T334 (2026-10-21) resolved three of T277's five left-out items and wrote rules for PF00450, PF00144 and PF00891. What it
left out, each with its reason in `catalytic_rules.yaml`'s `left_out`:

1. **The Walker B aspartate of ABC nucleotide-binding domains.** Sourced in two ABC proteins that cannot be references:
   PotA (UniProtKB P69874, Asp172, D->N "Loss of ATPase activity and transport", ECO:0000269 PMID 11976340) and MalK
   (P68187, Asp158, D->N "Loss of maltose transport", ECO:0000269 PMID 2007546) have no experimental source for their
   Walker A lysine and catalytic glutamate (a reference must give every essential residue of its model). The rule's
   references, BmrA (O06967, Asp503) and HisP (P02915, Asp178), have no source for their aspartate. The four aspartates
   all align to PF00005 match state 133 (measured). BmrA's paper (Orelle et al. 2003, J Biol Chem, PMID 12968023) is CC
   BY, but `jbc.org` answered T334's download with a browser challenge (Cloudflare), so it was not read.
2. **PF09445 Methyltransf_15 (Tgs1).** No M-CSA entry. Yeast and human Tgs1 carry UniProtKB mutagenesis features with
   experimental evidence (yeast Asp103 and Trp178, PMIDs 11983179, 12907733, 15340060, 18840651; human Asp696, Asp719,
   Trp766, PMIDs 18775984, 19386620: "loss of catalytic activity"), but their papers were not read for what each residue
   does. On Af293 chromosome 6 the family is one gene, AFUA_6G08610.
3. **PF07993 NAD_binding_4 (thioester reductase domain): a decision for the user.** No M-CSA entry. On Af293
   chromosome 6 its one domain is the reductase (R) domain of the NRPS-like A-T-R protein AFUA_6G08560, and spec §16
   keeps the rules off NRPS and PKS domains. UniProtKB has experimental features for the fungal carboxylic acid reductase
   ATR12 of *Aspergillus nidulans* (A0A1U8QWA2, Tyr812, PMID 31061132) and the *Nocardia* CAR (Q6RKB1, Ser689, PMID
   17102130).
   - **A (recommended):** no rule; the R domain stays with the NRPS/PKS domains that BGC Annotate leaves to antiSMASH's
     domain calls, and the reason in `left_out` stays.
   - **B:** a rule on PF07993 (the SDR-like Tyr and Lys of the R domain), with ATR12 and CAR as references once their
     papers are read; it would label the R domains of every NRPS-like reductase.
4. **PF01565 FAD_binding_4 and PF01593 Amino_oxidase: residues of a subfamily.** Each model is one rule (`parse_rules`
   refuses a model in two rules), and no sourced residue is shared by the whole model (measured by T334: PF01565 state
   94, VAO Asp170 and cytokinin dehydrogenase Asp169, is an Ala, Trp or Arg in MurB, cholesterol oxidase, berberine bridge
   enzyme and both Af293 proteins; PF01593 state 286, L-amino-acid oxidase Lys344 and polyamine oxidase Lys328, is a Val
   in phytoene desaturase CrtI and in AFUA_6G08440). Checking a subfamily residue needs a rule keyed by more than the
   Pfam model (for instance a second domain, PF08031 BBE, or a PANTHER family): a design change, out of this card unless
   the user asks for it.
5. **Carboxypeptidase Y as a fungal reference of PF00450.** Its Asp449 is an active site by curator inference only
   (ECO:0000305); the abstract of its structure (PMID 7727362) names Ser146 and His397, not the aspartate. A read source
   for Asp338 (mature numbering) would make it a second, fungal reference.

## Task

1. Items 1, 2 and 5: find a source that meets the rule (for item 1, read PMID 12968023 from a host that can download
   it, or find an ABC protein whose Walker A lysine, Walker B aspartate and catalytic glutamate all have one); add it to
   `CURATION` in `build_catalytic_rules.py`, or update the reason in `LEFT_OUT`. Run the build (`--interproscan` the
   6.0.3.0 install) and commit the regenerated `catalytic_rules.yaml` and fixture models.
2. Item 3: apply the user's answer (A: nothing to do but this card's status; B: as item 1).
3. Item 4 only on the user's request.
4. Measure on T316's tree (§16.8): domains and labels per new or changed rule, and every gene whose integrity, role or
   level changes.

## Files

`src/funsuite_bgc_np/resources/build_catalytic_rules.py`, `src/funsuite_bgc_np/resources/catalytic_rules.yaml`,
`tests/fixtures/annotation/catalytic_integrity/` (regenerated by the build), `tests/test_annotation_catalytic.py`,
`docs/bgc_annotate.md` §16.

## Verify

```bash
python -m pytest tests/test_annotation_catalytic.py -q
python -m pytest -m "not integration" -q && ruff check src workflow tests
```

## Outcome

Done on 2026-10-21 (branch `t365-catalytic-rules-pf07993-and-the-rest`, off `origin/docs-board-decision-43` bad22b2,
PR #277). The build (`--interproscan` the main checkout's InterProScan 6.0.3.0 install, read only) wrote **17 rules on 27
models with 57 references** (15, 25 and 53 before); every reference reads `competent` and every essential-residue mutant
`degraded`, and the tests repeat both on all 57. The rules' `version` is 3. Every host needs
`funsuite setup --tools catalytic_integrity` again: the pre-flight refuses a 25-model install ("... holds no PF07993
(NAD_binding_4), a model of the rules"), measured.

**Item 3, PF07993 (decision 43, option B): the rule is written, `thioester_reductase_tyr_lys`** (essential: the Tyr and
the Lys of the R domain's YxxxK, match states 177 and 181). Its references are not the two the decision named:

- **ATR12** of *A. nidulans* (A0A1U8QWA2): its paper (PMID 31061132, read in the eScholarship copy of the published
  PNAS article; PMC's XML holds only its front matter, and PMC's page and bioRxiv answered a challenge) names the R1
  tyrosine only: "we inactivated each reductase domain by
  substituting the conserved catalytic tyrosine residue with phenylalanine (Y811F in R1 and Y1178F in R2)" (UniProtKB
  records it at Tyr812, the sequence's tyrosine; residue 811 is a glycine). No lysine is named, so it cannot be a
  reference (a reference gives every essential residue).
- **The *Nocardia* CAR** (Q6RKB1): PMID 17102130 (the abstract; the JBC full text answered 403) mutates Ser689, the
  phosphopantetheine serine of the carrier domain, outside PF07993; its Tyr956 and Lys960 are HAMAP-rule binding sites
  only (ECO:0000255). Not a reference.
- The references are the two fungal NRPS-like A-T-R reductases whose papers source both residues: ATEG_03630 of
  *A. terreus* (Q0CRQ4: Y863F and K867A, ECO:0000269 PMID 24412543; full text PMC3943900, a PMC author manuscript: "The
  substitution of the catalytic residue lysine with alanine completely abolishes its activity, while mutant Y863F still
  retains 0.060±0.008% activity") and the CAR of *Neurospora crassa* (Q7RW48: Y844A and K848A "Abolishes CAR activity",
  ECO:0000269 PMID 29515539; full text PMC5826065, CC BY: "Tyr 844, and Lys 848 of the GYxxxKxxxE(S) motif ... are
  essential for catalysis"). ATR12 and the *Nocardia* CAR are in the rule's `exceptions`; both read competent (measured).
- antiSMASH 8.0.4's `--asf` checks no reductase domain (its profiles: KS, AT, ACP, KR, DH, ER, thioesterase, P450), so
  the rule duplicates nothing. Spec §16 (and §4.4, §7) states the exception with the decision; the test allows
  PF07993 alone among the NRPS/PKS domain families and requires the rule's rationale to name decision 43.

**Item 1, the Walker B aspartate: added** to `abc_nbd_atpase` (essential, match state 133). BmrA's paper (PMID 12968023)
is still unreadable here (Europe PMC: not in PMC; jbc.org 403; HAL hal-00313606 a notice with no file), so the card's
other route was taken: a survey of the 127 reviewed UniProtKB PF00005 entries with a mutagenesis feature found FhuC
(P07821: K50Q, D172E "Lack of activity", ECO:0000269 PMID 1551849; E173A, ECO:0000269 PMID 34887516, full text
PMC8660799, CC BY 4.0: "the ATPase null-mutant (E173A, in the Walker-B domain of FhuC) ... had no detectable activity")
and MacB (P75831: K47L, D169N "Lack of activity", PMID 17214741; E170Q "Abolishes secretion of enterotoxin STII",
PMID 29109272) of *E. coli*, the two whose three residues each carry an experimental mutant that abolishes the activity
(six entries have an experimental feature on all three; the other four record impaired transport, decreased activity or
a cellular phenotype: ABCD4, MRP1, ABCB10, FtsE). They are the rule's references now; T277's BmrA and HisP,
which have no read source for their aspartate, are references no more (exceptions; both read competent with the three
sites, measured), and BmrA's paper stays the citation for the catalytic glutamate.

**Item 2, Tgs1 (PF09445): added**, `tgs1_cap_methyltransferase` (essential: the Asp contacting the AdoMet amino group,
state 6; the acid holding the AdoMet ribose hydroxyls, state 29, D or E; the Trp stacking on the m7G cap, state 81).
References human TGS1 (Q96RS0: D696A, D719A, W766A "Loss of catalytic activity", ECO:0000269; full texts PMC2581544,
"Four of the mutants, F655A, D696A, D719A, and W766A, had <1% of wild-type specific activity", and PMC2709555, CC BY-NC)
and yeast Tgs1 (Q12052: D103A, D126A, W178A, ECO:0000269; full texts PMC515057, PMC2581544, PMC169889, in vivo). The
Glu alternative is Giardia Tgs2's Glu-91, "the equivalent conserved amino acids in Giardia Tgs2 (Phe-18, Asp-68, Glu-91,
and Trp-143, respectively)" (PMID 18775984); Af293's AFUA_6G08610 has a Glu there. Not read: PMIDs 11983179 and 18840651
(Cloudflare challenges).

**Item 5, carboxypeptidase Y: stays no reference, now with a reason against it.** Two open full texts name its Asp338
(Makino et al. 2019, PMID 31173671, CC BY: "The residues that form the catalytic triad, S146, H397, and D338"), but the
other (Parzych et al. 2018, PMID 29514932) reports from Stennicke et al. 1996 (PMID 8679540, not open access) that
"mutating Asp449 has only a minor effect": a reference whose essential aspartate's mutant keeps its activity would
contradict the rule's essential site. Whether PF00450's aspartate stays essential is a decision for the user: card
**T388** (todo).

**Item 4** was not asked for; the `left_out` reasons of PF01565 and PF01593 already say a subfamily residue needs a rule
keyed by more than the Pfam model.

**Measured (§16.8)** on an APFS copy of T342's cached NC_007199.1 tree, every other annotator from its cache, base
bad22b2 (T334's 25 models) against the branch (its 27 models in a scratch asset root), no network: 35 -> 38 domains,
33 -> 35 genes, 139 -> 153 rows (104 -> 115 sites). New labels, all `competent`: **AFUA_6G08560** PF07993 (BGC_006, the R
domain decision 43 named: Tyr840, Lys844, coverage 1.0), **AFUA_6G03480** PF07993 (FsqF, BGC_003: Tyr1064, Lys1068,
coverage 0.94; T334's survey said PF07993 had one Af293 domain, but it counted only genes without a rule domain and this
one has a PLP domain) and **AFUA_6G08610** PF09445 (BGC_006: Asp80, Glu105, Trp157 of SPPW). The Walker B aspartate is
present on the four ABC domains (AFUA_6G03470 Asp549 and Asp1208, AFUA_6G03580 Asp625 and Asp970): labels unchanged.
The base's 139 rows are all there, same labels, residues and reasons; they differ in `db_version`/`evidence_id` (the
rules' sha256), and the ABC rows in `residues_source` and the labels' `sites`. **Reconciliation: AFUA_6G08560 and
AFUA_6G08610 integrity `not_assessed` -> `competent`; no level, role or flag change; no BGC record changes** (E1 15, E2 1,
E3 156, E5 5 on both sides). A cached re-run aligned nothing and wrote the same evidence table byte for byte.
