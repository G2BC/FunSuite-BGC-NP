# T365 · Annotation: the catalytic rules T334 could not source, and one decision on the NRPS reductase domain

**Status:** todo (decided 2026-10-21, decision 43: item 3 option B, add a rule on PF07993; items 1, 2, 4 and 5 as the card says)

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
