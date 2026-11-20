# T821 · Integrity check: the label of a domain that occurs in several copies

**Status:** done (t820-integrity-check; option A, the user's "follow all recommendations" of 2026-11-20; see the Outcome)

**Feature:** BGC Annotate · the integrity check (BA-9), P16

Python · effort M · depends on: T820 · spec: `docs/bgc_annotate.md` §4.4, §6.2 P16, §16

## What was found

A gene's integrity label is that of its **most severe** domain, and a `degraded` domain blocks E1 (P16) and E2. For a domain
that a protein carries in several copies this reads one variant copy as the state of the whole protein.

**ABC transporters (measured, the kept *Fusarium avenaceum* run, `GCA_012959155.1`).** The rule `abc_nbd_atpase` checks the
Walker A lysine, the Walker B aspartate and the catalytic glutamate of PF00005. Of the 13 genes with two nucleotide-binding
domains, 8 have one `competent` and one `degraded` domain, 3 two `degraded` and 2 two `competent`; at the catalytic
glutamate the 23 domains have Glu 12 times, Asp 7 times and Asn 4 times. A degenerate first nucleotide-binding domain is the
documented state of full-size ABCC (Asp) and ABCG/PDR (Asn) transporters, which hydrolyse ATP at the one consensus site.
Result today: 10 of the 12 genes of the class `abc_transporter` read `degraded`, only the gene with two competent domains is
E1, and P16's E2 source `transporter_tc` (`by_prefix: {"3.A.1": [PF00005]}`) never fires for the others.

**C2H2 zinc fingers.** T820 sourced the four ligands (YY1, UniProtKB P25490; match states 3, 6, 19 and 23 of PF00096) and
measured that every one of the 10,439 reviewed fingers that cover the four states carries them, but 306 of 10,745 fingers
align short, so one finger of an array would label the gene `truncated_model` (and block E1 where the truncation covers a
ligand). The rule is in `left_out` until this card is decided.

**Synthetases.** T820's rules on PF00550, PF00668 and PF00501 read every module of a nonribosomal peptide synthetase; a
synthetase with one variant carrier or adenylation domain reads `degraded` (8 of 2,007 reviewed carrier domains, 11 of 1,560
adenylation domains). T820's `members_without` keeps the E1 of a gene whose reference is one of the measured proteins; a
gene with another reference is still blocked.

## The decision

- **A (recommended).** A rule may say `copies: any`: the gene's verdict for that model is the verdict of its **best** copy,
  and the other copies stay rows of the evidence. Set it for `abc_nbd_atpase` (one consensus site suffices: cite the
  ABCC and ABCG literature in the rule) and write the C2H2 rule with it. Synthetase domains keep the most severe copy
  (a module with a dead carrier domain is a real finding).
- **B.** Keep the most severe copy everywhere; the ABC transporters stay `degraded`.
- **C.** As A, and the label says how many copies read what (`competent (1 of 2)`), a contract change.

## Done when

The rule field is data in `catalytic_rules.yaml` (written by the build script from the curation, with its citation),
reconciliation reads it, the kept *Fusarium* replay shows which genes change label and level (the 8 asymmetric transporters
are expected to become `competent` and to become E1 or E2 candidates), the C2H2 rule is written or stays left out with the
reason, and BA-9, §4.4 and §16 say it.

## Outcome

**Decision:** option A (the user, 2026-11-20: "follow all recommendations").

- `catalytic_rules.yaml` rules carry `copies` (`most_severe` or `best`; `catalytic_rules.COPY_READINGS`); `abc_nbd_atpase` reads its best copy, citing
  Ernst et al. 2008 (PMID 18356296: in yeast Pdr5 "catalysis at only one of the two NBD composite sites is crucial for protein function"); every row
  carries `qualifiers.copies`; policies 1.52.0 `integrity.copies` (order competent, truncated_model, degraded, not_assessed); reconciliation
  (`_integrity`) gives a best-copy model the verdict of its best copy, keeps the other copies as evidence and says them in the summary, and they
  neither label the gene nor block E1. Synthetase domains keep the most severe copy.
- **The C2H2 rule is written** (`c2h2_zinc_finger`, PF00096, kind `domain`, `copies: best`): YY1 (P25490, second finger) and Ikaros (Q13422, second
  finger), Zn2+ binding sites with ECO:0000269. A reference of an array is aligned on one finger (`region`, `Reference.stretch`): aligned whole, HMMER
  picked another finger once a ligand was mutated (measured), and YY1's first finger (C-x4-C) is no reference because a mutated cysteine pulls its
  alignment short. In a finger a mutated ligand can move its pair partner off its state too: the finger reads `degraded` either way (the test says so).
- Measured (replay of the kept *Fusarium avenaceum* run): 8 of the 12 ABC transporters go from `degraded` to `competent` (the 2 left have two
  degenerate domains), 4 of them reach E1 through their characterized references; the C2H2 rule changes 1 regulator's label. On the kept batch of 368 Starships: the C2H2 rule gives 88 regulators a domain verdict (70 `competent`, 18 `degraded`), one more
  ABC transporter reads `competent`, 3 genes rise from E3 to E1 (2 through T822's lists), none falls, no role or class changes.
