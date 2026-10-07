# T196 · DECIDED (A, 2026-10-07): which genes count as "the BGC's genes" when the captain's first gene is chosen? (found in T192; the user chose option A: no code change)

**Status:** done (decided by the user on 2026-10-07: option A, every CDS of the consensus span, the T192 behaviour; no code change)

Phase 5 · effort S · depends on: T192 (`first_bgc_gene`, `ConsensusMerger._synthesize_component`) · spec: —

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, and the files listed under **Files**. `AGENTS.md` and `CLAUDE.md` apply to every line of this card.

## Decided (the user, 2026-10-07)

**Option A: every CDS of the consensus span counts as a BGC gene for the first gene.** This is what T192 implemented (`first_bgc_gene` over `ConsolidatedBGC.genes`, which `ConsensusMerger._consolidate_genes` fills with every CDS that overlaps `[max_start, max_end]`), so there is **no code change and nothing left to do in this card**. The consequence the user accepted: the consensus span is the union of the tools' predictions, so the first gene read from its edge can be an unclaimed flanking gene (a CDS no tool lists as a member or core gene of the BGC). It is the user's choice, not a bug; B (only genes some tool lists) would have changed the first gene of 4 of the 10 demo BGC / captain pairs and flipped the relation on each, and C (only core genes) was never a candidate.

The rule is stated in `docs/data_dictionary.md` §4.A, `docs/step_01_bgc_mining.md` (the orientation bullet of the captain section) and `CLAUDE.md` (the captain sentence of the data contract), and recorded in decision 29 of `docs/remediation/README.md`. The sections below are the analysis the decision was taken from and are kept as it was.

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, and the files the card lists. Do **not** read the audit report, its journals, or other task files.
2. Budget: one task = one branch = one commit. If the user has not answered, stop and report `blocked (needs the user's choice among A, B, C)`; do not guess.
3. Rules that apply to every card: any value not produced by an upstream tool carries `method: funsuite-heuristic:<name>` or is `null`; the data contract is kept in step across `models.py`, `web/src/types/bgc.ts` and `docs/data_dictionary.md` (+ `dataIngestion.test.mjs`).
4. Every task ends with: its `Verify` commands run and their output reported honestly; docs touched in the card updated; the Conventional-Commits message printed (commit only when asked); the task's status set in `docs/remediation/README.md`.

## Why this card exists (state on 2026-10-06, T192 done)

The user asked that a candidate captain be shown as "oriented in the direction of the first BGC gene" and confirmed that "first BGC gene" is the BGC gene nearest the captain (the first one met walking from the captain into the BGC). T192 implements it over `ConsolidatedBGC.genes`: every CDS of the assembly that overlaps the consensus span `[max_start, max_end]` (`ConsensusMerger._consolidate_genes` step 1), whatever the tools said about it. The consensus span is the UNION of the tools' predictions, so its edge gene can be a flanking gene that no tool called part of the cluster, and the BGC's "first gene" then is not the cluster's. This is what the user's reliability argument is about, and the demo data shows how much it moves (`NC_007199.1` and `NC_007198.1` consolidated from `~/funsuite-demo/results-full`, huge threshold so every BGC has a captain, 10 BGC / captain pairs):

| Genes searched | First gene differs from the current one in |
| :--- | :--- |
| A. every CDS in the consensus span (T192, current) | 0 of 10 |
| B. only genes that at least one tool lists (`gene.origins` not empty: a member or core gene of some prediction) | 4 of 10 (BGC_001, 003, 006, 008 of NC_007199.1: the edge gene of the span is not claimed by any tool; 1 to 2 genes of 13 to 27 are unclaimed); the relation flips in each |
| C. only core / biosynthetic genes (`gene.is_core`) | 9 of 10 (BGC_002 and BGC_004 have no core gene: no first gene, relation `undetermined`; the other BGCs have 1 to 4 core genes, far from the captain: the "first" core gene is not the first gene of the cluster) |

C answers a different question (where the biosynthetic core is), so it is not a candidate unless the user means it. A and B differ by one gene at the span's edge on 4 of 10 pairs, and in all four the relation FLIPS (BGC_001 `opposite` to `same`, BGC_003 `same` to `opposite`, BGC_006 `same` to `opposite`, BGC_008 `opposite` to `same`): the orientation the user wants highlighted depends on this choice for 4 of 10 BGCs, which is why it is a decision and not a detail.

## Task card

**T196 · Choose the gene set `first_bgc_gene` searches, and apply it** — S · spec —

Files (expected): `src/funsuite_bgc_np/consolidation/consolidator.py` (`first_bgc_gene`), `src/funsuite_bgc_np/consolidation/merger.py` (the call), `tests/test_consolidator.py`, `docs/data_dictionary.md` §4.A, `docs/step_01_bgc_mining.md` §4.3, `CLAUDE.md` (the captain sentence of the data contract).

Options for the user (the recommendation is B, and it is a recommendation):
- **A. Keep it (every CDS of the consensus span).** Simple and independent of how many tools agree; the first gene may be an unclaimed flanking gene. No work.
- **B. Only genes some tool lists as part of the BGC** (`origins` not empty), falling back to A when no gene has an origin. The first gene is then one a tool called part of the cluster; for a BGC with one tool it is that tool's edge gene. The relation is `undetermined` for no gene, as now. The captain's own gene stays excluded.
- **C. Only core genes.** Not recommended (above).

Do (after the answer):
1. Reproduce the table above on the base with `funsuite consolidate` on a scratch copy of the demo (the recipe is in the T192 board row) so the numbers are the current ones.
2. Apply the choice inside `first_bgc_gene` (the ONE place the reading lives; the merger passes the genes it consolidated) and extend the oracle test of `tests/test_consolidator.py` with genes that have and have no origins.
3. Re-run the demo consolidation at a huge threshold and report which first genes and relations changed (the T192 table).
4. Docs: say which genes count, in the dictionary, the step doc and CLAUDE.md.

Verify:

```bash
python -m pytest -m "not integration" -q && ruff check src workflow tests
npm --prefix web test            # the data contract is unchanged: the fields keep their names
```

Done when: the user's choice is applied in `first_bgc_gene` only, the oracle test covers genes with and without origins, the demo table is reported before and after, and the docs state the gene set.

Commit: `feat(mobilome): the BGC's first gene is searched among the genes a tool lists as part of the BGC` (for B; reword for the user's choice)

## Reporting

End with: the user's choice, the `Verify` output (honest, including failures), the before/after table on the demo, the docs you updated, the Conventional Commits message, and the status update in `docs/remediation/README.md`. Do not edit `AGENTS.md`.
