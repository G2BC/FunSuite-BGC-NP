# T504 · P9 flags a degraded PF00135 carboxylesterase beside a multicopper oxidase (the VdtD case)

**Status:** todo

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
