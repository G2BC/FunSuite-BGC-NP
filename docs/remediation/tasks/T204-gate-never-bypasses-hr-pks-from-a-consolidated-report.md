# T204 · The Tractability Gate never bypasses HR-PKS / NR-PKS from a consolidated report: the class is `PKS`, which it processes (found in T188)

**Status:** todo (decided 2026-10-07: option 2, bypass by the raw tool classes; this changes results)

Phase 4 · effort S · depends on: T188 · a decision for the user · spec: `docs/step_02_structure_prediction.md` §2.1, §2.2

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, and the files listed under **Files**. `AGENTS.md` (frontend accessibility, dual-theme, typography and testing rules) applies to every line of this card.

## Decided (the user, 2026-10-07)

**Option 2: bypass by evidence, so the gate does what the guide says** (§2.1, §2.2): HR-PKS and NR-PKS are bypassed by the raw classes the tools recorded (`raw_class` of each `ToolEvidence`: FunBGCeX writes `HR-PKS` / `NR-PKS`, antiSMASH `T1PKS`, f-BGM `PKS`), as the card's option 2 words it: bypass a `PKS` cluster when the tools that name a PKS subtype name an iterative one. Options 1 (leave the behaviour, correct the guide) and 3 are not taken. The card says this option "needs a rule for disagreeing tools, and for antiSMASH, whose `T1PKS` ... does not say whether the enzyme is iterative", and the user's decision does not give that rule: implement the one that follows from the guide's own words, state it (including whether "the tools that name a PKS subtype name an iterative one" means all of them or any) in §2.1 and in the report, and flag any case it leaves undecided. **This changes results**: the card's A/B on the demo `NC_007199.1` BGC_009 (tier, status, A and AT domains and SMILES before and after, `funsuite structure` rerun) must be in the report, `web/src/utils/bypassReason.ts` and the Step 2 tab wording (T188, T203) are re-checked against the new rule, and the guide's §2.3 (written by T188 to document the old behaviour) is rewritten.

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, and the files the card lists. Do **not** read the audit report, its journals, or other task files.
2. Budget: one task = one branch = one commit.
3. Rules that apply to every card: the running frontend never shows mock data; anything marked *unverified* is measured, never guessed (reproduce on the base build first).
4. Every task ends with: its `Verify` commands run and their output reported honestly; docs touched in the card updated; the Conventional-Commits message printed (commit only when asked); the card's `**Status:**` line set in this file (never edit `docs/remediation/README.md`: it is an index and the decisions, see its "How the board works").

## Why this card exists (state on 2026-10-07, after T188)

The Step 2 guide (§2.1, §2.2) and the module docstring say that fungal HR-PKS and NR-PKS are iterative single enzymes with no collinear domain order and are **bypassed** by the Tractability Gate (`step2_structure_predictor.TractabilityGate`). From a consolidated report that never happens, because the gate compares `consensus_class`, and the consolidation's ontology (`consolidation/ontology.py`, `CLASS_MAP`) has already turned `hr-pks`, `nr-pks`, `t1pks`, `t2pks`, `t3pks`, `pks-like` and the others into the canonical `PKS`, which is in `TIER_A_CLASSES`. Verified on 2026-10-07 (`standardize_product_class` then `TractabilityGate.is_tier_a_eligible`): `hr-pks` -> `PKS` -> eligible, `nr-pks` -> `PKS` -> eligible, `indole` -> `Alkaloid` -> bypassed, and the canonical classes the gate bypasses are `Terpene`, `Isocyanide`, `Saccharide`, `Alkaloid` and `Other`. The gate's own `HR-PKS`, `NR-PKS` and `Indole` strings are reached only by a report whose class was not written by the consolidation.

Real data: the demo report `NC_007199.1`, BGC_009. Its tools' own raw classes are antiSMASH `T1PKS, terpene`, SMIPS `trans-AT` and `PKS`, f-BGM `PKS, TC` and **FunBGCeX `HR-PKS, TC (Pyr4), PT (UbiA)`**; the consensus is `PKS`, so Step 2 ran it as a collinear assembly line: tier `Tier A`, status `Eligible - Processed`, an A and an AT domain, and the SMILES `OC(=O)C[*]` (a fragment with a wildcard atom). That is the output the guide says is not meaningful for an iterative PKS.

T188 worded the BGC page's bypass note from §2.1 for HR-PKS and NR-PKS too (the gate's keys), and documented the above in §2.3 without changing behaviour: whether an HR-PKS should be bypassed is a design decision, not a web fix.

## Task card

**T204 · Decide what the gate does with a cluster a tool calls HR-PKS / NR-PKS: make the guide true, or make the gate do what the guide says** — S · spec §2.1, §2.2 —

Files: depends on the decision. Candidates: `docs/step_02_structure_prediction.md` §2.1-§2.3, `src/funsuite_bgc_np/step2_structure_predictor.py` (`TractabilityGate`), `src/funsuite_bgc_np/consolidation/ontology.py`, `tests/test_step2_*.py`, `web/src/utils/bypassReason.ts`.

Options for the user (do not choose for them):
1. Leave the behaviour and correct the guide: the table says what the gate does with the consolidated vocabulary (HR-PKS / NR-PKS are `PKS`, processed; the A and AT domains of an iterative PKS are harvested and a SMILES with wildcard atoms follows, which T113 already flags as a fragment).
2. Bypass by evidence: keep the raw classes (`raw_class` of each `ToolEvidence` is in the report: FunBGCeX writes `HR-PKS`, `NR-PKS`, antiSMASH `T1PKS`, f-BGM `PKS`) and bypass a `PKS` cluster when the tools that name a PKS subtype name an iterative one. Needs a rule for disagreeing tools, and for antiSMASH, whose `T1PKS` on BGC_009 above does not say whether the enzyme is iterative.
3. Bypass every fungal `PKS` that is not trans-AT or modular: not decidable from the report today.

Do (after the decision): reproduce on BGC_009 of the demo, apply the chosen option with a unit test that pins the class of each canonical and raw string, update §2.1-§2.3, and rerun `funsuite structure` on the demo to show the BGC_009 outcome before and after.

Verify:

```bash
python -m pytest -m "not integration" -q && ruff check src workflow tests
npm --prefix web test   # bypassReason.ts keys are checked against TIER_A_CLASSES
```

Done when: the guide and the gate agree for the class strings a consolidated report can carry, the BGC_009 outcome is as the decision says, and the tests pass.

Commit: `fix(step2): the Tractability Gate and the guide agree on HR-PKS and NR-PKS` (or `docs(step2): ...` under option 1)
