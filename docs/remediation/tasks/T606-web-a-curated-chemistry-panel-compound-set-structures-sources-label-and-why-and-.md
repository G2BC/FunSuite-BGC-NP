# T606 · Web: a curated-chemistry panel (compound set, structures, sources, label and why) and the switch between curated and predicted chemistry

**Status:** todo (pack id T595, renumbered at import)

**Feature:** web · BGC inspector · curated pack 2026-10-30, lane Web

TypeScript · effort M–L · depends on: T599, T601, T602, T603, T604

## Task

1. Panel "Curated match": label (S1–S4) with the rule's reasons; source records (MIBiG and/or FunBGCs, release, status, retired reason, organism, taxon relation, references as links); the metrics (coverage, identity, |τ|, missing genes with roles).
2. Compound set: one card per compound with its drawing, formula, `structure_source`, conflicts, evidence methods, curated classes and curated bioactivities.
3. Chemistry views read `structure_of_record`. A record with `basis: curated` shows the curated compounds first. The predicted scaffold sits behind a "Predicted (superseded)" tab and stays visible for review.
4. Explorer facets: curated label, source, `structure_basis`.
5. Wording: "known compound (curated match)" for S1, "expected analogue" for S2, and "no qualifying curated match (absence is not evidence of novelty)" from decision 56.

## Acceptance

Web tests for S1 with two sources, S2, S3, a retired-entry structure, a name-resolved structure with its flag, and an order-only FunBGCs ladder. Headless check on the NC_007199.1 tree.
