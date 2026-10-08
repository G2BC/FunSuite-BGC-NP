# T233 · Step 2: the structure route drives the engines, `tractability_tier` becomes a derived alias, and T204's rule retires

**Status:** todo (blocked until T226 is approved)

**Feature:** Structure routing

Structure routing phase 1d · effort L · depends on: T229 · spec: `docs/step_02_structure_routing.md` §3.2, §5.2, §7.3

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, `docs/step_02_structure_routing.md` and the files listed under **Files**.

## Decided (the user, 2026-10-08)

**D3** (`tractability_tier` is one release's derived alias: Tier A = assembled or partial, Bypassed = the rest), **D11** (RiPP is `A_PARTIAL`, core-peptide candidates only, no SMILES), **D12** (NRPS-like is `A_PARTIAL`, substrate only, no SMILES; the 13 stored one-residue SMILES disappear), **D14** (`SKIP` means no structure routing only), **D1** (nothing half-wired: this is the card that makes the route act), and the settled point that T204's iterative-PKS rule is subsumed (HR-, NR- and PR-PKS and the PKS part of a fused PKS-NRPS go to `B_HOMOLOGY`).

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, `docs/step_02_structure_routing.md` (the design; read the sections this card names) and the files the card lists. Do **not** read the audit report, its journals, or other task files (except a dependency card this one names, and only the section it cites).
2. Budget: one task = one branch = one commit, in its own git worktree off the branch of the card it depends on; never touch the main checkout, `~/funsuite-demo/` (read-only), `third_party/` or port 8080.
3. Rules that apply to every card: no downloads at run time; the running frontend never shows mock data; anything marked *unverified* is measured, never guessed (reproduce on the base build first); a data-contract change goes in `consolidation/models.py`, `web/src/types/bgc.ts`, `docs/data_dictionary.md` and `web/src/tests/dataIngestion.test.mjs` together, and old reports on disk must still load; `ruff check src workflow tests` stays at 0 findings.
4. Every task ends with: its `Verify` commands run and their output reported honestly; the docs the card names updated (`AGENTS.md` documentation rule); the Conventional-Commits message printed (commit only when asked); the card's `**Status:**` line set in this file (never edit `docs/remediation/README.md`: it is an index and the decisions, see its "How the board works").

## Why this card exists (state on 2026-10-08, after T225)

After T228 and T229 every record carries a route, routing evidence, an analog hit and a hint, but the old `TractabilityGate` still decides the engines (`predict_bgc` returns a bypassed record before any harvest, `step2_structure_predictor.py:3356-3388`; the MASPR pre-pass `:2037-2038` and `:4013-4014`; the RiPP branch `:3390-3542`). This card, split from the user's T228, is the switch. Expected effect on the 116 BGCs of the author's host (impact appendix, strict reading, with the approved mapping): Tier A falls from 35 to 20 (the derived alias), 32 of the 33 stored SMILES go (16 whole, 16 fragments), 1 stays (demo BGC_008, a fragment), and the 5 GCF BGCs that were Tier A only through a CoreFinder class become `SKIP` (D10).

## Task card

**T233 · Run the engines from the route, derive `tractability_tier`, retire the iterative-PKS gate and rewrite its tests** — L · spec §3.2, §5.2, §7.3 —

Files (10, plus the guide): `src/funsuite_bgc_np/step2_structure_predictor.py` (the engines follow the route; `TractabilityGate.route_bgc` becomes a thin wrapper over the router; the T204 metadata goes), `src/funsuite_bgc_np/consolidation/models.py` (report counts; `IterativePksEvidence` stays loadable for older reports and is no longer written), `src/funsuite_bgc_np/cli.py` (the summary line `cli.py:3031`), `tests/test_step2_iterative_pks.py` (rewritten as route tests: the 95 tests of T204 are replaced by the equivalents on the route), `tests/test_step2.py`, `tests/test_ripp.py`, `web/src/tests/frontendGuidelines.test.mjs` (the pins to `TractabilityGate.TIER_A_CLASSES` and to the guide's §2.1 to §2.3 sentences follow the new guide), `web/src/utils/bypassReason.ts` (only what that test needs; T231 does the rest), `docs/step_02_structure_prediction.md` (§2 rewritten), `docs/data_dictionary.md` (§7).

Do:
0. Check T229 merged and re-verify references.
1. Engine selection from the route: the antiSMASH harvest and Stachelhaus-NN for every NRPS core and every NRPS-like core; MASPR (when asked) only for cores that passed G1, G3, G4 and G6 and for `A_PARTIAL` NRPS-like cores (design section 5.2); RAIChU only for `A_ASSEMBLE` (under the approved answer to Q5); BGC-MAP only on a whole SMILES (T113); the RiPP hunter keeps its core-peptide candidates and RAIChU's linear peptide goes (D11); nothing runs for `B_*`, `REVIEW` and `SKIP`.
2. `tractability_tier` is derived from `structure_route` in one place and `status` gets one display string per route (an old report keeps the three old strings); `tier_a_eligible_count` and `tier_a_bypassed_count` count the alias.
3. Retire `ITERATIVE_PKS_CLASSES`, `iterative_pks_evidence`, `bypass_metadata` and the web pins that read them; the rule's cases survive as route tests: every label spelling of `LABEL_TABLE` and every real cluster of `REAL` in T204's test file maps to the same decision it had (HR-PKS, NR-PKS to `B_HOMOLOGY`), and the cases T204 left Tier A (PR-PKS, PKS-NRPS, NRPS-PKS) now route as D5 and the card say.
4. Keep the "one code path" tests: the web `step2_command` and the Snakemake `EnsembleStructureStrategy` both shell out to `funsuite structure`; `predict_bgc`, `process_sample` and `predict_sample_with_maspr` all ask the router; no other module spells the labels.
5. Steps 3 and 4 are untouched: a record without a SMILES already gets nothing to classify (check this on the real output, do not assume it).
6. A/B on the four samples (below). Docs: the guide's §2 states the route as the gate, §2.3 what a record holds per route.

Verify:

```bash
python -m pytest -m "not integration" -q tests/test_step2_iterative_pks.py tests/test_step2.py tests/test_ripp.py tests/test_pipeline_runner.py
python -m pytest -m "not integration" -q && ruff check src workflow tests
npm --prefix web ci && npm --prefix web test && npm --prefix web run build
# A/B, base = the T229 tip (git archive, its __file__ asserted), branch = the worktree, on read-only copies of the four samples, funsuite-raichu as the Step 2 interpreter
funsuite structure "$COPY/NC_007199.1" --log-dir "$(mktemp -d)"            # then the same for NC_007198.1, Rickiella_edulis, GCF_000585535.1
jq -r '.predictions[] | [.bgc_id, .tractability_tier, .structure_route, (.predicted_structure_smiles // "-")] | @tsv' "$COPY/NC_007199.1/structures/step2_predictions.json"
```

Done when: the alias counts of the four samples equal the impact appendix's under the approved mapping (35 to 20 in the strict reading), the SMILES that remain are exactly those of `A_ASSEMBLE` routes, no engine runs for another route (checked in the tool logs), every difference from the appendix is explained, and the Python and frontend gates pass.

Commit: `feat(step2): the structure route decides which engines run; tractability_tier is derived from it`

## Outcome

(empty until the card is done)

## Reporting

The final report carries: the branch and the commit hash; what changed per file group; each `Verify` command and its result with counts (pre-existing failures named as such); the base-against-branch evidence this card asks for; what stayed unverified and why; the exact copy-pasteable commands to run and test the feature; the commit message as committed; and any open question of `docs/step_02_structure_routing.md` section 11 that the work touched, with what was found. Include the before/after table per sample (Tier A, alias, SMILES whole and fragment) and the list of BGCs whose engines changed.
