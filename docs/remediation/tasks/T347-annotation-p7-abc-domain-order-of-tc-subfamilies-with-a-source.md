# T347 · Annotation: the ABC domain order of each TC subfamily, with a source, for P7

**Status:** todo

**Feature:** BGC Annotate (Step 2)

BGC Annotate (Step 2) · effort S · depends on: T279 (stacked below) · helps: T282

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md` and `docs/bgc_annotate.md` §6.2 (P7), §21 and §23.

## Why this card exists

Spec P7: "The TC subfamily, the TM count (T275) and the ABC domain order must agree; a mismatch is a conflict." T279 built
the TM-count check and the ABC order check's code (`reconcile._abc_order`: the protein's first NBD, Pfam PF00005, against
its first TMD, PF00664 or PF01061, gives `NBD-TMD` or `TMD-NBD`), but left the table it compares with empty
(`annotation_policies.yaml`, `P7.abc_domain_order: {}`), because no source T279 read maps a TCDB subfamily of `3.A.1` to a
domain order: Kovalchuk and Driessen 2010 (BMC Genomics 11:177, PMID 20233411, read on Europe PMC) state the "reverse
topology" of the fungal ABC-G (PDR) transporters ("the nucleotide-binding domain precedes the transmembrane domain") in
the HUGO A-H nomenclature, never in TCDB's numbers, and TCDB's `3.A.1` page is one 550 000-character page that was not read
in full. Every report says the check compares nothing (`metadata.reconciliation.p7_abc_domain_order`).

## Task

1. For each `3.A.1` subfamily a fungal BGC protein can reach (at least `3.A.1.201` MDR, `3.A.1.204` EPP, `3.A.1.205` PDR,
   `3.A.1.208` DMT/MRP, `3.A.1.211` CPR), read TCDB's own description of the subfamily (or a cited review that names the
   TC number) and record its domain order with the citation, in `P7.abc_domain_order` of `annotation_policies.yaml`
   (keyed by TC subfamily, value `NBD-TMD` or `TMD-NBD`, a comment with the source).
2. Test it on a real ABC-B (FsqE, AFUA_6G03470: `PF00664-PF00005-PF00664-PF00005`, TCDB `3.A.1.201`, expected
   `TMD-NBD`, no conflict) and an ABC-G if a sample has one; keep the synthetic test of `tests/test_annotation_reconcile.py`.
3. Update spec §6.2 P7 and §23 (the note that the table is empty) and the summary note in `reconcile._run_summary`.

Verify: `python -m pytest tests/test_annotation_reconcile.py -q`; the reconciliation version changes with the policies.
