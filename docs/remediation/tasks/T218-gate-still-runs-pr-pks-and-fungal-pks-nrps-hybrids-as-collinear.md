# T218 · The Tractability Gate still runs FunBGCeX's `PR-PKS` and its `PKS-NRPS` / `NRPS-PKS` hybrids as collinear assembly lines (found in T204)

**Status:** todo (a decision for the user: which further labels name an iterative fungal PKS)

Phase 4 · effort S · depends on: T204 · a decision for the user · spec: `docs/step_02_structure_prediction.md` §2.1, §2.2

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, and the files listed under **Files**.

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, and the files the card lists. Do **not** read the audit report, its journals, or other task files.
2. Budget: one task = one branch = one commit.
3. Rules that apply to every card: anything marked *unverified* is measured, never guessed (reproduce on the base build first).
4. Every task ends with: its `Verify` commands run and their output reported honestly; docs touched in the card updated; the Conventional-Commits message printed (commit only when asked); the card's `**Status:**` line set in this file (never edit `docs/remediation/README.md`).

## Why this card exists (state on 2026-10-07, after T204)

T204 made the gate bypass a cluster when ANY tool's raw class has the label `HR-PKS` or `NR-PKS`, the two classes §2.1 names (`TractabilityGate.ITERATIVE_PKS_CLASSES`). Two further kinds of label can name an iterative fungal PKS and are NOT covered; they stay Tier A as the guide's §2.2 table says, which is a decision this card puts to the user instead of taking:

1. **`PR-PKS`**, FunBGCeX's partially reducing PKS (FunBGCeX `CoreAnnotation.py`: KS + AT + ACP and a `TH` domain; HTML classification table "PR-PKS: partially reducing polyketide synthase"). It is an iterative single enzyme like `HR-PKS` and `NR-PKS`, the consolidation maps it to `PKS` (`CLASS_MAP["pr-pks"]`), and §2.1 does not name it, so a cluster whose only iterative evidence is `PR-PKS` is still run as a modular assembly line. Measured on 2026-10-07 over four real consolidated reports (the two demo samples `NC_007199.1` and `NC_007198.1`, `Rickiella_edulis` with 39 BGCs, `GCF_000585535.1` with 67): **no tool wrote `PR-PKS` in any of them**, so the effect of adding it is unmeasured here.
2. **FunBGCeX's `PKS-NRPS` and `NRPS-PKS`** (one enzyme with a KS and an A domain). Fungal PKS-NRPS enzymes are generally described as an iterative highly reducing PKS fused to an NRPS module, not as modular assembly lines (literature knowledge, not verified in this repository), but §2.2 lists `Hybrid PKS-NRPS` / `NRPS-PKS` as Tier A ("interleaved A and AT domains"). The only one in the four reports, `Rickiella_edulis` BGC_007 (antiSMASH `NRPS, T1PKS`, FunBGCeX `PKS-NRPS`), runs Tier A today and gives the fragment `O=C[C@@H]1CCCN1C(=O)C[*]` (flagged partial, T113).

## Task card

**T218 · Decide whether `PR-PKS` and the fungal `PKS-NRPS` / `NRPS-PKS` hybrids are iterative labels of the gate** — S · spec §2.1, §2.2 —

Files: `src/funsuite_bgc_np/step2_structure_predictor.py` (`TractabilityGate.ITERATIVE_PKS_CLASSES`, one tuple), `docs/step_02_structure_prediction.md` §2.1-§2.2, `docs/data_dictionary.md` §7.G, `tests/test_step2_iterative_pks.py` (`LABEL_TABLE`: `PR-PKS`, `PKS-NRPS`, `NRPS-PKS` rows), `web/src/utils/bypassReason.ts` only if the guide sentence changes.

Options for the user (do not choose for them):
1. Leave both as they are (T204's state). The guide says so (§2.1 "Not covered").
2. Add `PR-PKS` to the labels: one constant and the three table rows. The rule stays "any tool's label".
3. Add `PR-PKS` and the `PKS-NRPS` / `NRPS-PKS` labels of FunBGCeX: then §2.2's `Hybrid PKS-NRPS` row would be Tier A only for a hybrid no tool calls `PKS-NRPS` / `NRPS-PKS`, which needs a sentence of its own in §2.1 (it contradicts "interleaved assembly" for exactly the clusters fungal hybrids are) and a measured look at what Step 2 draws for them (a hybrid with a real A domain gets a Stachelhaus-NN call today).

Do (after the decision): the one-constant change, the `LABEL_TABLE` rows, §2.1-§2.2 and the data dictionary's sentence, and a real Step 2 before/after on `Rickiella_edulis` (`funsuite structure <copy> --skip-bgc-map` with the `funsuite-raichu` interpreter, base and branch, `jq -S` per prediction) naming every cluster that changes.

Verify:

```bash
python -m pytest -m "not integration" -q && ruff check src workflow tests
npm --prefix web test
```

Done when: §2.1 and the gate name the same labels, the changed clusters are listed, and the tests pass.

Commit: `fix(step2): the gate bypasses PR-PKS ...` (or `docs(step2): ...` under option 1)
