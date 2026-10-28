# T445 · Swiss-Prot experimental evidence is read per claim: only an experimentally evidenced activity gives E1

**Status:** in progress (code, patterns file, tests, validation sample, docs and the Af293 base/branch runs are done; remaining: the Outcome section with the final movement table and the 20 hand-read demotions, the doc numbers re-checked against the final run, the full gates (pytest, ruff), the final commit; worktree /private/tmp/claude-501/-Users-alexandre-Documents-work-dev-FunSuite-BGC-NP/7df4fe53-ed65-4925-8ad3-36a9b7451302/scratchpad/wt-t445; scratch /private/tmp/claude-501/-Users-alexandre-Documents-work-dev-FunSuite-BGC-NP/7df4fe53-ed65-4925-8ad3-36a9b7451302/scratchpad/T445)

**Feature:** BGC Annotate

BGC Annotate (Step 2), `reference_homology` · effort M · audit issue C05 · plan section 2 row 6, section 7 "Q3" · decided: board decision 56 (2026-10-28) confirms Q3 as Claude Science gave it

## Why this card exists

- Audit C05 (`audit_2026-10-23/scientific_assessment_report.md`): `refhits_db.swissprot_reference` marks a Swiss-Prot entry `experimental` when *any* `ECO:0000269` sits on its `FUNCTION` text, on an `EC=` of the description or on a `CATALYTIC ACTIVITY`. The flag is per entry, not per claim, and 27 of the 44 Swiss-Prot E1s of Af293 rested on "part of the gene cluster that mediates ..." sentences, whose experimental evidence (a deletion that abolishes the metabolite) says the protein belongs to a cluster, not what it does.
- Rule (plan section 7, Q3, decision 56): only an **experimentally evidenced activity** gives E1. Membership and phenotype claims stay visible as E3 qualifiers.

## Decided (Q3 of the plan, board decision 56)

- **Categories** of a claim: `activity`, `pathway_membership`, `phenotype`, `localisation`, `other`; only `activity` gives E1.
- **An activity sentence** makes the protein the agent of a chemical transformation or of binding, judged from a reviewed verb list. A membership pattern wins unless the protein is the subject of "catalyzes". A hedge *inside* the activity clause gives `activity_hedged`, which supports E2 or E3 only. The patterns are versioned in `resources/refhits/function_sentence_patterns.yaml`.
- **Transporters:** a direct transport assay. **Regulators:** a DNA-binding or direct-control assay (EMSA, ChIP, reporter). A knockout phenotype is enough for neither.
- **Other sections:** `CATALYTIC ACTIVITY` with `ECO:0000269` is enough; an EC alone is not; a Rhea reference counts only on an experimental `CATALYTIC ACTIVITY` line.
- **Validation:** 150 or more randomly drawn sentences read by two annotators; the pass is `activity` precision of 0.90 or more. **The PI approves the verb and pattern lists.**
- **Rollout:** a policy-version bump, the movement table of the 72 Af293 E1 genes, 20 of the demotions read by hand.

## Outcome

(written at the end of the run)
