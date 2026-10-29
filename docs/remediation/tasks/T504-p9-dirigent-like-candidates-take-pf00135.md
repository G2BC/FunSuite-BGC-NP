# T504 · P9 flags a degraded PF00135 carboxylesterase beside a multicopper oxidase (the VdtD case)

**Status:** done (branch `t504-p9-dirigent-like-pf00135`, off `origin/main` `12812f3c`, this commit; unit tier 7,562 passed and 127 deselected, 0 failed, ruff 0; Af293 re-run on its caches, base `12812f3c` against the branch: no gene changes, `dirigent_like_candidate` stays 0 because Af293 has no degraded PF00135 protein; the VdtD case shown by unit tests and by the real VdtD, aacG and FDB34 sequences through the package's own labels; web, workflow and the data contract untouched)

**Feature:** BGC Annotate · reconciliation P9 (T279) · split off from T486 · annotation pack 2026-10-28, lane Families

Python · effort S · depends on: T486 · spec §4.4, §6.2 P9 · policies `annotation_policies.yaml` P9

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, the spec sections it names and the files under
**Files**. Board protocol as for every card: one task = one branch = one commit in its own worktree; never touch the main checkout,
`~/funsuite-demo/`, `third_party/` or port 8080; no download or configuration at run time (`funsuite setup` does all of it); a missing
binary, package, weight or database is a loud pre-flight failure, never a silent fallback; an upstream value carries
`method: upstream:<tool>@<version>`, a FunSuite rule `method: funsuite-heuristic:<name>`; every number lives in
`TOOL_DEFAULTS["bgc_annotate"]` or `annotation_policies.yaml`, and a change bumps the policy version; reports written before the
card load unchanged; a card lists about ten files, and if the work grows beyond that, split it; set this file's `**Status:**` line.

## Why this card exists

- The spec's example of a non-catalytic partner is the viriditoxin dirigent-like α/β-hydrolase VdtD, which "lacks its catalytic
  serine" (§4.4, and P9 in §6.2). VdtD (UniProtKB A0A443HK52, "Inactive carboxylesterase-like protein VdtD", *Paecilomyces
  variotii*) is a PF00135 (COesterase) protein.
- Until T486, PF00135 had no catalytic rule and was in no class, so P9 could not see it. T486 gave PF00135 the rule
  `carboxylesterase_triad` and put it in the class `alpha_beta_hydrolase`. P9 still reads a fixed list,
  `hydrolase_integrity_pfams: [PF00561, PF07859, PF12697]` (`annotation_policies.yaml`, read by `reconcile.py` at the P9 block), so a
  `degraded` PF00135 protein in a BGC that also holds a multicopper oxidase is **not** flagged `dirigent_like_candidate`, though the
  spec's text ("a `degraded` α/β-hydrolase in a BGC that also holds a multicopper oxidase") covers it and the gene's class is
  `alpha_beta_hydrolase`.
- Measured by T486 (2026-10-28) on the 165 reviewed UniProtKB entries of PF00135: VdtD reads Asp on the serine's state
  (`degraded`, the lost site is the nucleophile); two other fungal cluster members read `degraded` too (aacG of *Aspergillus
  aculeatus*, A0A1L9X9H4, Ser for the histidine; FDB34 of *Fusarium verticillioides*, W7MSI0, Asn for the acid).

## Task

1. Add `PF00135` to P9's `hydrolase_integrity_pfams`, and bump the policies' version (a minor bump, with its one-line note).
2. Test: `tests/test_annotation_reconcile.py::TestP9Dirigent` gains a PF00135 case (a degraded PF00135 beside PF00394, flagged; a
   competent one, not). Check the `rule` text of P9 still says what it does.
3. Decide, and record in the card's Outcome, whether the flag should also require the rule `carboxylesterase_triad`'s `nucleophile` to be
   the lost site (VdtD's case), or any lost site (the spec's wording; recommended: any, as for the other three models).
4. Measure on Af293 (`results/GCF_000002655.1`, cloned): the genes whose flags change (expected: none, AFUA_7G01180 is `competent`).

## Files

`src/funsuite_bgc_np/resources/annotation_policies.yaml` · `tests/test_annotation_reconcile.py` · `docs/bgc_annotate.md` §6.2 P9

## Verify

```bash
python -m pytest tests/test_annotation_reconcile.py -q -m "not integration"
```

## Acceptance

- A `degraded` PF00135 protein in a BGC with a multicopper oxidase carries the flag `dirigent_like_candidate`; Af293's flags are unchanged.

Commit: `feat(bgc-annotate): P9 reads PF00135 (the VdtD case) (T504)`

## Outcome

**What changed.** `annotation_policies.yaml` 1.20.0 to 1.21.0: P9's `hydrolase_integrity_pfams` is `[PF00561, PF07859, PF12697, PF00135]`
(PF00135 is T486's COesterase, in the class `alpha_beta_hydrolase`), the policy's `rule` text now says which genes it reads and that any
lost essential site counts, and the version note is added. No code changed: `reconcile.py` reads the list. Tests:
`tests/test_annotation_reconcile.py::TestP9Dirigent` gained five cases (the policy lists the four models and its version is at least
1.21.0; a `degraded` PF00135 protein beside PF00394 is flagged, with the reason, the two cited rows, role `tailoring` and level E3
unchanged and no flag on the partner; a `competent`, `truncated_model`, `not_assessed` or unlabelled one is not; a P450 partner, or a
multicopper oxidase of another BGC, does not flag; the policy list decides, shown by the state before the card on a copy of the policies,
and the flag holds for a lost nucleophile, histidine or acid). Docs: `docs/bgc_annotate.md` §6.2 P9, the T486 note of the same section,
and a new §23 item 17 (the decision, the evidence, the measurements).

**Decision (item 3): any lost essential site, not the nucleophile alone; no switch.** P9 reads the integrity label of the domain, as for
the other three models (whose `degraded` is the loss of the nucleophile or of the histidine; their acid is supporting). The three sites of `carboxylesterase_triad` are
each essential because each one, replaced by alanine, leaves no detectable activity in the two references that were mutated (human
carboxylesterase 1, PMID 12022871; human acetylcholinesterase, PMID 1517212), so a PF00135 protein that lost any of them is
catalytically dead, which is what the flag asserts (plus "a non-catalytic role is possible"). The literature on VdtD names the serine
(Hu, Li and Chooi 2019, PMID 31045362: "lacking the catalytic serine"; Urquhart et al. 2019, PMID 31304040: Asp for the serine of the
G-X-S-X-G motif; UniProtKB's caution: "Lacks the conserved active serine at position 228"), but as the diagnostic of inactivity and as the
case of VdtD itself; it does not show that a hydrolase which lost the histidine or the acid cannot act as a dirigent protein, and none
was found. The evidence thus settles what the flag claims, not a dirigent function for each case, which no policy claims; so the
narrow reading, which would also set PF00135 apart from the three other models, was not adopted and no switch was added. If the PI
prefers the nucleophile alone, it is a small code change in P9's block (the lost site is the `lost_essential_sites` qualifier of the cited
`integrity_status` row), not a policy edit.

**Measured.** The real sequences of the three fungal PF00135 proteins that T486 found `degraded`, aligned to the pinned PF00135 model
with the package's `catalytic.align_to_model` / `assess` (`$SCRATCH/T504/scripts/real_vdtd.py`): VdtD (A0A443HK52, 583 residues)
`degraded`, coverage 0.90, nucleophile substituted (Asp228, the serine's state), histidine H479 and acid E361 present; aacG (A0A1L9X9H4)
`degraded`, histidine substituted (Ser434); FDB34 (W7MSI0) `degraded`, acid substituted (Asn339). **Af293** (`GCF_000002655.1`, 1,066
genes, the 29 October tree cloned twice with `cp -c -R` and reconciled on its caches in 36 s each, base `12812f3c` (policies 1.20.0)
against this branch (1.21.0); `context_ingest`, `p450`, `catalytic_integrity`, `antismash_harvest`, `merops`, `tcdb` and
`transcription_factors` allowed to run, the other annotators forbidden to run a tool, InterProScan never re-run, peak 2.1 GB): no gene
changes in any field, flag, conflict, summary or evidence id, and by-role, by-level and by-class counts are equal;
`dirigent_like_candidate` is 0 on both sides. There was no case to find: AFUA_7G01180 (BGC_048, `competent`) is the genome's only PF00135
protein, and its three multicopper oxidases (AFUA_2G17530 and AFUA_2G17540 in BGC_010, AFUA_4G14490 in BGC_026) share no BGC with any
of its eight `alpha_beta_hydrolase` genes (BGC_012, 016, 018, 028, 044, 048, 050, 051). The target case is therefore shown by the unit
tests and the real-sequence labels above, not by an Af293 gene.

**Not verified.** No genome with a VdtD-like BGC was run (the viriditoxin clusters of *P. variotii* and *A. viridinutans* are not in
`data/genomes`), so the whole path from a genome (InterProScan's PF00135 match, the integrity label, the multicopper oxidase's class
and the BGC membership) has been shown piecewise: T486's annotator test labels a VdtD-like copy, and the reconciliation tests here
flag it. The PI's sign-off of the carboxylesterase residues (T486) is still pending.
