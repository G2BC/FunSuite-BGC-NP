# T234 · Step 2: where predictors disagree on an assembled core, try the alternative assemblies up to the cap of 8

**Status:** todo (blocked until T226 is approved)

**Feature:** Structure routing

Structure routing phase 1e · effort M · depends on: T233 · spec: `docs/step_02_structure_routing.md` §5.1 (G5), §7.2

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, `docs/step_02_structure_routing.md` and the files listed under **Files**.

## Decided (the user, 2026-10-08)

**D17**: any predictor's call counts for G5; confidence is stored as the tool gave it (`null` allowed); **where predictors disagree keep the top-k alternatives and the assembly cap of 8**; record which predictors called each domain. The cap and the module minimum are constants of `TOOL_DEFAULTS` and are recorded in the report (open question Q9).

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, `docs/step_02_structure_routing.md` (the design; read the sections this card names) and the files the card lists. Do **not** read the audit report, its journals, or other task files (except a dependency card this one names, and only the section it cites).
2. Budget: one task = one branch = one commit, in its own git worktree off the branch of the card it depends on; never touch the main checkout, `~/funsuite-demo/` (read-only), `third_party/` or port 8080.
3. Rules that apply to every card: no downloads at run time; the running frontend never shows mock data; anything marked *unverified* is measured, never guessed (reproduce on the base build first); a data-contract change goes in `consolidation/models.py`, `web/src/types/bgc.ts`, `docs/data_dictionary.md` and `web/src/tests/dataIngestion.test.mjs` together, and old reports on disk must still load; `ruff check src workflow tests` stays at 0 findings. RAIChU runs in `funsuite-raichu`; a live check needs that interpreter and, for MASPR, `funsuite-maspr` (about 6 GB of memory and 10 to 20 s per sample on this host).
4. Every task ends with: its `Verify` commands run and their output reported honestly; the docs the card names updated (`AGENTS.md` documentation rule); the Conventional-Commits message printed (commit only when asked); the card's `**Status:**` line set in this file (never edit `docs/remediation/README.md`: it is an index and the decisions, see its "How the board works").

## Why this card exists (state on 2026-10-08, after T225)

Step 2 assembles one structure: the top call of each A domain. The ensemble engine disagrees with itself only on a domain two predictors both call (Stachelhaus-NN fills only what antiSMASH left unassigned), so in a default run there is rarely a second opinion; with MASPR (`--engine maspr` or `--maspr-output`) or an external predictions file there is, and each domain already keeps its five `alternative_substrates`. D17 asks that a core whose predictors disagree is not silently assembled from the first answer: try the alternatives, up to 8 assemblies, and say when more exist. On the 116 BGCs only 1 or 3 cores reach `A_ASSEMBLE` (demo BGC_008, and Rickiella BGC_027 and GCF BGC_019 once the `NRP-metallophore` label is classified), so the card is small in effect and needs MASPR to be exercised for real.

## Task card

**T234 · Assemble the alternatives of an `A_ASSEMBLE` core up to `assembly_cap` and flag a larger set** — M · spec §5.1 (G5), §7.2 —

Files (9): `src/funsuite_bgc_np/step2_structure_predictor.py` (`RaichuRunner`: several assemblies for one core), `src/funsuite_bgc_np/consolidation/models.py` (`structure_alternatives` on the record), `src/funsuite_bgc_np/defaults.py` (`assembly_cap` is already a constant from T228; read it here), `web/src/types/bgc.ts`, `docs/data_dictionary.md`, `web/src/tests/dataIngestion.test.mjs`, `tests/test_step2_assembly_alternatives.py` (new), `tests/test_step2.py`, `docs/step_02_structure_prediction.md`.

Do:
0. Check T233 merged and re-verify references.
1. For an `A_ASSEMBLE` core whose A domains have more than one distinct predictor call, enumerate the assemblies from the per-domain calls (each domain's top call from each predictor, then its recorded top-k), in a fixed order, up to `assembly_cap` (8). Each is a RAIChU run on the same region (RAIChU is never reimplemented); the first is the primary `predicted_structure_smiles` exactly as today.
2. `structure_alternatives`: the other assemblies, each with the substrate choice per domain, its SMILES, its `structure_completeness` (T113: a fragment is flagged and scored nowhere) and the predictors behind it. Above the cap: the primary structure only, `combinatorial_cap_exceeded = true` and the number of combinations that were not tried.
3. BGC-MAP scores the primary whole SMILES only; the alternatives are never offered to a scorer or a classifier (they are not "the" structure).
4. Deterministic: the order and the cut depend only on the recorded calls, never on a set's iteration order; a test pins it.
5. Tests: a core with one predictor (no alternatives), two predictors that agree (none), two that disagree on one and on three domains (2 and 8 combinations), 9 combinations (flag), a fragment alternative, an alternative RAIChU cannot assemble (recorded with its error, T115).

Verify:

```bash
python -m pytest -m "not integration" -q tests/test_step2_assembly_alternatives.py tests/test_step2.py
python -m pytest -m "not integration" -q && ruff check src workflow tests
npm --prefix web ci && npm --prefix web test
# live, in funsuite-raichu, on a copy of the demo (BGC_008 has 4 A domains):
funsuite maspr "$COPY/NC_007199.1" --log-dir "$(mktemp -d)"                       # writes structures/maspr_predictions.json (funsuite-maspr)
funsuite structure "$COPY/NC_007199.1" --maspr-output "$COPY/NC_007199.1/structures/maspr_predictions.json" --log-dir "$(mktemp -d)"
jq '.predictions[] | select(.bgc_id|startswith("BGC_008")) | {primary: .predicted_structure_smiles, alternatives: (.structure_alternatives|length), cap: .metadata}' "$COPY/NC_007199.1/structures/step2_predictions.json"
```

Done when: a core with disagreeing predictors records its alternatives up to 8 and the flag above it, a core without disagreement is byte-identical to T233's output, the live MASPR run on the demo is reported (or its absence is), and the gates pass.

Commit: `feat(step2): assemble the alternatives of a core whose predictors disagree, up to the cap of 8`

## Outcome

(empty until the card is done)

## Reporting

The final report carries: the branch and the commit hash; what changed per file group; each `Verify` command and its result with counts (pre-existing failures named as such); the base-against-branch evidence this card asks for; what stayed unverified and why; the exact copy-pasteable commands to run and test the feature; the commit message as committed; and any open question of `docs/step_02_structure_routing.md` section 11 that the work touched, with what was found.
