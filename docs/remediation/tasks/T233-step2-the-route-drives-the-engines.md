# T233 · Step 2: the structure route drives the engines, `tractability_tier` becomes a derived alias, and T204's rule retires

**Status:** todo (ready: T226 is done, approved by the user on 2026-10-08; depends on T229; position 4 of 9 in the merge order)

**Feature:** Structure routing

Structure routing phase 1d · effort L · depends on: T229 · spec: `docs/step_02_structure_routing.md` §3.2, §5.2, §7.3

**Order.** The cards of this feature merge in the order T227, T228, T229, T233, T234, T230, T235, T231, T236 (T226 is done; T232 waits for the user's go). This card is position 4 of 9 and depends on T229: start its worktree from the branch of T229 (or from `origin/main` once that card is merged).

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, `docs/step_02_structure_routing.md` and the files listed under **Files**.

## Decided (the user, 2026-10-08)

**D3** (`tractability_tier` is a derived alias kept until the next minor version (item 9): Tier A = assembled or partial, Bypassed = the rest), **D11** (RiPP is `A_PARTIAL`, core-peptide candidates only, no SMILES), **D12** (NRPS-like is `A_PARTIAL`, substrate only, no SMILES; the 13 stored one-residue SMILES disappear), **D14** (`SKIP` means no structure routing only), **D1** (nothing half-wired: this is the card that makes the route act), and the settled point that T204's iterative-PKS rule is subsumed (HR-, NR- and PR-PKS and the PKS part of a fused PKS-NRPS go to `B_HOMOLOGY`).

**Approved on 2026-10-08 (D18, the 29 answers; the list is in card T226) and implemented here:** item 5 (RAIChU runs only when the **locus** route is `A_ASSEMBLE`: in a mixed locus such as demo BGC_007 no engine runs on the `A_ASSEMBLE` cores), item 9 (the alias `tractability_tier` is derived and kept until the next minor version; the repository is 0.1.0 and has no tag), item 10 (this is the engine flip split from T228) and item 28 (a fungal RiPP is `A_PARTIAL` only with a precursor ORF, otherwise `REVIEW`, and the hunter keeps its core-peptide candidates).

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, `docs/step_02_structure_routing.md` (the design; read the sections this card names) and the files the card lists. Do **not** read the audit report, its journals, or other task files (except a dependency card this one names, and only the section it cites).
2. Budget: one task = one branch = one commit, in its own git worktree off the branch of the card it depends on; never touch the main checkout, `~/funsuite-demo/` (read-only), `third_party/` or port 8080.
3. Rules that apply to every card: no downloads at run time; the running frontend never shows mock data; anything marked *unverified* is measured, never guessed (reproduce on the base build first); a data-contract change goes in `consolidation/models.py`, `web/src/types/bgc.ts`, `docs/data_dictionary.md` and `web/src/tests/dataIngestion.test.mjs` together, and old reports on disk must still load; `ruff check src workflow tests` stays at 0 findings.
4. Every task ends with: its `Verify` commands run and their output reported honestly; the docs the card names updated (`AGENTS.md` documentation rule); the Conventional-Commits message printed (commit only when asked); the card's `**Status:**` line set in this file (never edit `docs/remediation/README.md`: it is an index and the decisions, see its "How the board works").

## Why this card exists (state on 2026-10-08, after T225)

After T228 and T229 every record carries a route, routing evidence, an analog hit and a hint, but the old `TractabilityGate` still decides the engines (`predict_bgc` returns a bypassed record before any harvest, `step2_structure_predictor.py:3356-3388`; the MASPR pre-pass `:2037-2038` and `:4013-4014`; the RiPP branch `:3390-3542`). This card, split from the user's T228, is the switch. Expected effect on the 116 BGCs of the author's host (the impact appendix under the approved mapping): Tier A falls from 35 to 21 (the derived alias: 1 `A_ASSEMBLE` and 20 `A_PARTIAL`), 14 BGCs leave Tier A and none enters it, 32 of the 33 stored SMILES go (16 whole, 16 fragments), 1 stays (demo BGC_008, a flagged fragment), and the 5 GCF BGCs that were Tier A only through a CoreFinder class become `SKIP` (D10).

## Task card

**T233 · Run the engines from the route, derive `tractability_tier`, retire the iterative-PKS gate and rewrite its tests** — L · spec §3.2, §5.2, §7.3 —

Files (10, plus the guide): `src/funsuite_bgc_np/step2_structure_predictor.py` (the engines follow the route; `TractabilityGate.route_bgc` becomes a thin wrapper over the router; the T204 metadata goes), `src/funsuite_bgc_np/consolidation/models.py` (report counts; `IterativePksEvidence` stays loadable for older reports and is no longer written), `src/funsuite_bgc_np/cli.py` (the summary line `cli.py:3031`), `tests/test_step2_iterative_pks.py` (rewritten as route tests: the 95 tests of T204 are replaced by the equivalents on the route), `tests/test_step2.py`, `tests/test_ripp.py`, `web/src/tests/frontendGuidelines.test.mjs` (the pins to `TractabilityGate.TIER_A_CLASSES` and to the guide's §2.1 to §2.3 sentences follow the new guide), `web/src/utils/bypassReason.ts` (only what that test needs; T231 does the rest), `docs/step_02_structure_prediction.md` (§2 rewritten), `docs/data_dictionary.md` (§7).

Do:
0. Check T229 merged and re-verify references.
1. Engine selection from the route: the antiSMASH harvest and Stachelhaus-NN for every NRPS core and every NRPS-like core; MASPR (when asked) only for cores that passed G1, G3, G4 and G6 and for `A_PARTIAL` NRPS-like cores (design section 5.2); RAIChU only when the locus route is `A_ASSEMBLE` (item 5: in a mixed locus no engine runs); BGC-MAP only on a whole SMILES (T113); the RiPP hunter keeps its core-peptide candidates and RAIChU's linear peptide goes (D11); nothing runs for `B_*`, `REVIEW` and `SKIP`.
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
# A/B on the four samples (the harness of the next section; --skip-bgc-map in both runs, see the hazards of the protocol)
for s in NC_007199.1 NC_007198.1 Rickiella_edulis GCF_000585535.1; do
  fs "$S/src-base" structure "$S/base/$s" --skip-bgc-map --log-dir "$(mktemp -d)"
  fs "$WT" structure "$S/branch/$s" --skip-bgc-map --log-dir "$(mktemp -d)"
  for d in base branch; do
    jq -r '.predictions[] | [.bgc_id, .tractability_tier, .structure_route, (.predicted_structure_smiles // "-")] | @tsv' "$S/$d/$s/structures/step2_predictions.json" > "$S/$d-$s.tsv"
  done
  jq '[.predictions[] | select(.tractability_tier == "Tier A")] | length' "$S/base/$s/structures/step2_predictions.json" "$S/branch/$s/structures/step2_predictions.json"
done
```

Done when: the alias counts of the four samples equal the impact appendix's under the approved mapping (35 to 21: demo NC_007199.1 5 to 4, demo NC_007198.1 0, Rickiella_edulis 9 to 6, GCF_000585535.1 21 to 11), the SMILES that remain are exactly those of `A_ASSEMBLE` routes, no engine runs for another route (checked in the tool logs), every difference from the appendix is explained, and the Python and frontend gates pass.

Commit: `feat(step2): the structure route decides which engines run; tractability_tier is derived from it`

## Real-data A/B this card must run (approved on 2026-10-08)

The four samples are the 116 BGCs of the author's host: the demo `NC_007199.1` (9) and `NC_007198.1` (1) under `~/funsuite-demo/results-full/`, `Rickiella_edulis` (39) and `GCF_000585535.1` (67) under `results/` of the main checkout. They are read only through copies; the expected figures are those of `docs/step_02_structure_routing_impact.md`.

### The harness

```bash
# Real-data harness. A scratch directory, read-only copies: never the main checkout, never ~/funsuite-demo itself.
# Step 2 runs in the funsuite-raichu env (T87). WT = this card's worktree. The base is the tip of the card this one depends on:
# `git archive HEAD` run in $WT BEFORE the card's commit (HEAD is then the base; use HEAD~1 after the commit).
WT=/path/to/your/worktree; PY="$HOME/miniforge3/envs/funsuite-raichu/bin/python"
S=$(mktemp -d) && cd "$S" && mkdir branch base
for d in branch base; do
  for s in NC_007199.1 NC_007198.1; do rsync -a "$HOME/funsuite-demo/results-full/$s" "$d/"; done
  for s in Rickiella_edulis GCF_000585535.1; do rsync -a --exclude cassis --exclude icsbgc "/Users/alexandre/Documents/work/dev/FunSuite-BGC-NP/results/$s" "$d/"; done
done                                          # cassis/ (14 GB) and icsbgc/ (1.3 GB) are left out; copy them if a run asks for them
git -C "$WT" archive HEAD --prefix=src-base/ | tar -x -C "$S"
fs() { PYTHONPATH="$1/src" "$HOME/miniforge3/envs/funsuite-raichu/bin/funsuite" "${@:2}"; }     # fs "$WT" structure ...   |   fs "$S/src-base" structure ...
norm() { jq -S "del(.created_at) | $2" "$1" | sed "s#$3#<ROOT>#g"; }                          # norm FILE JQ_FILTER ROOT: drops the run time, rewrites the copy's root
PYTHONPATH="$WT/src" "$PY" -c 'import funsuite_bgc_np; print(funsuite_bgc_np.__file__)'       # must print a path under $WT, else the main checkout's code would run
```

### What the four samples must show (the approved appendix, sections 2 to 5)

| Sample | Tier A before (T229 tip, today's gate) | Tier A after (the alias) | Stored SMILES (reports on disk) | SMILES after |
| :-- | --: | --: | --: | --: |
| demo NC_007199.1 | 5 | 4 | 5 | 1 (BGC_008, a flagged fragment) |
| demo NC_007198.1 | 0 | 0 | 0 | 0 |
| Rickiella_edulis | 9 | 6 | 15 | 0 |
| GCF_000585535.1 | 21 | 11 | 13 | 0 |
| **All** | **35** | **21** | **33** | **1** |

- The 14 BGCs that leave Tier A: demo 007199 BGC_007; Rickiella BGC_007, 027, 030; GCF BGC_003, 017, 019, 023, 027, 028, 041, 045, 052, 064. No BGC enters it.
- RAIChU runs for BGC_008 only (check the tool logs: no RAIChU line for any other BGC). The 32 stored SMILES that go are those of every locus that is not `A_ASSEMBLE`: 14 `A_PARTIAL` (the NRPS-like one-residue structures), 15 `B_HOMOLOGY` (13 fragments and the two whole siderophore structures of Rickiella BGC_027 and GCF BGC_019) and 3 `B_CLASS`. A re-run of the base build already drops the 11 fragments of the BGCs T204 bypasses (it keeps 22 of the 33), so compare the branch with the stored reports as well as with the base re-run. The RiPP records keep their candidates and have no SMILES.
- `route_counts` stays 1 / 20 / 18 / 27 / 10 / 40 (T228's table). Every difference from the appendix is explained in the Outcome.

## Outcome

(empty until the card is done)

## Reporting

The final report carries: the branch and the commit hash; what changed per file group; each `Verify` command and its result with counts (pre-existing failures named as such); the base-against-branch evidence this card asks for; what stayed unverified and why; the exact copy-pasteable commands to run and test the feature; the commit message as committed; and any open question of `docs/step_02_structure_routing.md` section 11 that the work touched, with what was found. Include the before/after table per sample (Tier A, alias, SMILES whole and fragment) and the list of BGCs whose engines changed.
