# T347 · Annotation: the ABC domain order of each TC subfamily, with a source, for P7

**Status:** done (t347-p7-abc-domain-order-with-a-source, this commit; P7's table holds 11 TC subfamilies of 3.A.1 (201-206, 208-212), each from TCDB's own subfamily name (its HUGO letter) and two fungal ABC reviews (PMID 20233411, 34998388), corroborated by 60 TCDB system descriptions and contradicted by none; 3.A.1.207 and the prokaryotic subfamilies left out with the reason; PF12698 added as the ABC-A TMD; tests/test_annotation_reconcile.py 87 passed (79 on origin/main), full unit suite 5046 passed, 10 of 10 mutants killed; real check on NC_007199.1 from the cache: FsqE TMD-NBD = 3.A.1.201, no P7 conflict raised or cleared, no gene record changed, a mutant table raises the one expected conflict; no tree holds an ABC-G in a BGC, so AtrF's real InterPro architecture stands in, in the unit tests)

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

## Outcome

Built on `origin/main` `5769ba7` (2026-10-21).

**Sources read (2026-10-21).** TCDB describes no subfamily of `3.A.1` beyond its name: the subfamily URLs
(`https://www.tcdb.org/search/result.php?tc=3.A.1.201` ...) all serve the same 1.3 MB listing of the whole family, and the
family's description page (`?tc=3.A.1`, the 550,000-character page) groups the exporter subfamilies by the evolutionary
type of their membrane domain (ABC1, ABC2, ABC3; Wang et al. 2009, PMID 19806386), which is not a domain order (ABC2 holds
the NBD-first ABCG subfamilies and the TMD-first ABCA one). What the listing does give is each subfamily's name with its
HUGO letter ("3.A.1.205: The Pleiotropic Drug Resistance (PDR) Family (ABCG)") and, per system, descriptions that often
state the order in TCDB's M (membrane) / C (ATPase) letters ("CMCM domain order", AtrF, `3.A.1.205.30`). Two reviews of
the fungal ABC proteins state each HUGO subfamily's order: Kovalchuk and Driessen 2010 (BMC Genomics 11:177, PMID
20233411, ABC-G's "reverse topology, i.e. the nucleotide-binding domain precedes the transmembrane domain", distinguishing
it "from other subfamilies discussed above", A to F) and Claus et al. 2022 (BMC Genomics 23:22, PMID 34998388, the
others' "'forward orientation' where a TMD is most N-terminal"). The table is that chain, TC subfamily -> HUGO letter
(TCDB) -> order (reviews), quoted entry by entry in `annotation_policies.yaml`; a pattern scan of TCDB's descriptions finds
60 systems of these subfamilies that state an order, all agreeing (201: 17, 203: 2, 204: 18, 205: 8, 208: 7, 210: 4, 211:
3, 212: 1; none for 202, 206, 209). No order comes from a protein's Pfam architecture. Left out with the reason in the
file and in spec §6.2 P7: `3.A.1.207` (E-ABC3: no HUGO letter, no stated order, an FtsX-like membrane domain that is no
P7 TMD Pfam) and the prokaryotic subfamilies (no HUGO letter, no source read). Europe PMC and InterPro were queried with
no user identifier.

**Changes.** `annotation_policies.yaml` (inside the P7 block only; the file's `version` line is untouched so PR #255 merges
cleanly): the 11-entry table with its sources, and PF12698 added to `abc_tmd_pfam` (InterPro's Pfam matches of human ABCA1,
TCDB `3.A.1.211.1`, are PF12698-PF00005-PF12698-PF00005: without it no CPR protein shows a TMD and `3.A.1.211` would
compare nothing). `reconcile.py`: the resources are refused when an entry is not a `3.A.1.<n>` subfamily or its order is
not `NBD-TMD` / `TMD-NBD`, or when a P7 Pfam list is empty or holds a non-Pfam id; `_abc_order` returns the two Pfam rows
it used, and a P7 order conflict now names the TC row and those two rows, with their positions in its note;
`metadata.reconciliation.p7_abc_domain_order` gains `orders` (the table) and a note saying the comparison is on.
`docs/bgc_annotate.md` §6.2 P7 and §23.8 / §23.10, `docs/data_dictionary.md` (`p7_abc_domain_order`).

**Verified.** `tests/test_annotation_reconcile.py` 87 passed (79 on `origin/main`; the order test rewritten, three tests and five
refusal cases added: the conflict with its rows, the first domains and the empty-table case; the table against TCDB's HUGO letters in the file and the sources; FsqE (the tree's real rows), AtrF (UniProt
Q4WDD4) and ABCA1 (O95477) agreeing with their subfamilies and each disagreeing with one of the other order; the run
summary; five refusals); 10 of 10 mutants of the module and the table killed. The reconciliation version moves with the
file (its sha256; `7ba15237d761...` instead of `12832854f63d...` on the tree). Real check on a copy of T280's NC_007199.1
tree, every annotator from its cache, base `origin/main` against the branch: FsqE (`AFUA_6G03470`, `3.A.1.201`, PF00664
55 before PF00005 396) is `TMD-NBD` as recorded; no P7 conflict is raised or cleared, no gene or BGC summary changes, every
other file is byte-identical, only `metadata.reconciliation` changes. The one other protein with an ABC Pfam, `AFUA_6G03580`
(two PF00005, no TMD, no TC row) has no order. A mutant table (`3.A.1.201: NBD-TMD`) raises exactly one P7 conflict, on FsqE,
on that tree. No tree of this host holds an ABC-G in a BGC with Pfam rows (`NC_007198.1` was annotated without
InterProScan, and its one ABC protein reaches only the family), so the ABC-G case rests on AtrF's InterPro architecture in
the unit tests, not on a sample.

**Not done / for the user.** The table is a reading of sources, not a calibration (T282 measures P7 on the gold set).
