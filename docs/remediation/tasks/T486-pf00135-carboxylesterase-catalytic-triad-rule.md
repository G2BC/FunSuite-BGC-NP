# T486 · A cited catalytic-triad rule for PF00135 carboxylesterases (and their α/β-hydrolase class)

**Status:** todo

**Feature:** BGC Annotate · `catalytic_integrity` (T277), class map · annotation pack 2026-10-28, lane Families, position 3

Python · effort M · depends on: T477 · spec §16 · comparison rows B30, B08

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, the spec sections it names and the files under
**Files**. Board protocol as for every card: one task = one branch = one commit in its own worktree; never touch the main checkout,
`~/funsuite-demo/`, `third_party/` or port 8080; no download or configuration at run time (`funsuite setup` does all of it); a missing
binary, package, weight or database is a loud pre-flight failure, never a silent fallback; an upstream value carries
`method: upstream:<tool>@<version>`, a FunSuite rule `method: funsuite-heuristic:<name>`; every number lives in
`TOOL_DEFAULTS["bgc_annotate"]` or `annotation_policies.yaml`, and a change bumps the policy version; reports written before the
card load unchanged; a card lists about ten files, and if the work grows beyond that, split it; set this file's `**Status:**` line.

## Decided (the user, 2026-10-28; board decision 58)

- **U1** The improvement package WP1–WP9 of the comparison report (`FunSuite_Step2_vs_Redulis_Methods_comparison.md` v3) is accepted.
- The PI signs the residues, as for every catalytic rule.

## Why this card exists

- After T477, the carboxylesterase AFUA_7G01180 (PF00135 COesterase only) gets no class: PF00135 is not in the α/β-hydrolase class.
- No integrity rule covers this fold, which is common among BGC tailoring esterases.

## Evidence (comparison table `FunSuite_Step2_vs_Redulis_comparison_rows.tsv`, Claude Science, 2026-10-28)

Measured on the existing Af293 Step 2 output (`results/GCF_000002655.1/bgc_annotate`, 23 Oct 2026; policies 1.5.1, sha256 equal
to HEAD `6121227e`) and on the *R. edulis* NMJ514 Methods Report v2. Re-check every line number before editing.

- **B30 · Catalytic integrity: families the report suggests need rules.** FunSuite today: 17 rules on 27 Pfam models (P450 Cys, α/β-hydrolase triad, SDR, FAD class A, BVMO/FMO, class I terpene synthase, DUF3328, ABC NBD, Zn2Cys6, subtilase, POP, PLP Lys, S10, β-lactamase fold, Methyltransf_2, TGS1, R domain). No CAZy rule. PF01565 FAD_binding_4 was left out because no residue is shared across its M-CSA entries. The α/β-hydrolase triad references include MEROPS-NPH-type enzymes (epoxide hydrolase O31243, haloalkane dehalogenase, brefeldin A esterase).
  Measured: R. edulis: 22 FAD_binding_4/BBE proteins called AA7/AA4 by dbCAN (computed here), and 62 MEROPS NPH best hits. Af293 AFUA_7G01180 carries only PF00135 (COesterase), which has no rule and no class.
  Code: docs/bgc_annotate.md:1718-1751; docs/bgc_annotate.md:475-483 (§5 rule 6); src/funsuite_bgc_np/resources/catalytic_rules.yaml

## Task

1. **The rule.** A PF00135 Ser–Glu/His triad rule in `resources/catalytic_rules.yaml`. Each residue is cited from M-CSA or UniProtKB features with experimental evidence (e.g. acetylcholinesterase entries). `build_catalytic_rules.py` verifies the alignment states.
2. **The class.** Add PF00135 to `alpha_beta_hydrolase` in the class map, with the citation.
3. **Tests.** Fixture alignments: a competent triad and a degraded one.

## Files

`src/funsuite_bgc_np/resources/catalytic_rules.yaml` · `src/funsuite_bgc_np/resources/build_catalytic_rules.py` · `src/funsuite_bgc_np/catalytic_rules.py` · `src/funsuite_bgc_np/resources/annotation_class_map.yaml` · `tests/test_catalytic_integrity.py` · `docs/bgc_annotate.md` §16

## Verify

```bash
python -m pytest tests/test_catalytic_integrity.py -q
```

## Acceptance

- AFUA_7G01180 gets class `alpha_beta_hydrolase` and an integrity label.
- The PI's sign-off is recorded.

Commit: `feat(bgc-annotate): PF00135 carboxylesterase triad rule (T486)`
