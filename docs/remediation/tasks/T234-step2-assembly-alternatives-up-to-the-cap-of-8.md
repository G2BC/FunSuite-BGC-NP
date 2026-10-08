# T234 · Step 2: where predictors disagree on an assembled core, try the alternative assemblies up to the cap of 8

**Status:** todo (ready: T226 is done, approved by the user on 2026-10-08; depends on T233; position 5 of 9 in the merge order)

**Feature:** Structure routing

Structure routing phase 1e · effort M · depends on: T233 · spec: `docs/step_02_structure_routing.md` §5.1 (G5), §7.2

**Order.** The cards of this feature merge in the order T227, T228, T229, T233, T234, T230, T235, T231, T236 (T226 is done; T232 waits for the user's go). This card is position 5 of 9 and depends on T233: start its worktree from the branch of T233 (or from `origin/main` once that card is merged).

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, `docs/step_02_structure_routing.md` and the files listed under **Files**.

## Decided (the user, 2026-10-08)

**D17**: any predictor's call counts for G5; confidence is stored as the tool gave it (`null` allowed); **where predictors disagree keep the top-k alternatives and the assembly cap of 8**; record which predictors called each domain. The cap and the module minimum are constants of `TOOL_DEFAULTS` and are recorded in the report (decided, item 8: no CLI option).

**Approved on 2026-10-08 (D18, the 29 answers; the list is in card T226) and implemented here:** item 8 (`assembly_cap` = 8 is a `TOOL_DEFAULTS["structure_routing"]` constant with no CLI option, recorded in `metadata.parameters`; this card reads the constant T228 created) and item 5 (alternatives are assembled only for a core of an `A_ASSEMBLE` **locus**).

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, `docs/step_02_structure_routing.md` (the design; read the sections this card names) and the files the card lists. Do **not** read the audit report, its journals, or other task files (except a dependency card this one names, and only the section it cites).
2. Budget: one task = one branch = one commit, in its own git worktree off the branch of the card it depends on; never touch the main checkout, `~/funsuite-demo/` (read-only), `third_party/` or port 8080.
3. Rules that apply to every card: no downloads at run time; the running frontend never shows mock data; anything marked *unverified* is measured, never guessed (reproduce on the base build first); a data-contract change goes in `consolidation/models.py`, `web/src/types/bgc.ts`, `docs/data_dictionary.md` and `web/src/tests/dataIngestion.test.mjs` together, and old reports on disk must still load; `ruff check src workflow tests` stays at 0 findings. RAIChU runs in `funsuite-raichu`; a live check needs that interpreter and, for MASPR, `funsuite-maspr` (about 6 GB of memory and 10 to 20 s per sample on this host).
4. Every task ends with: its `Verify` commands run and their output reported honestly; the docs the card names updated (`AGENTS.md` documentation rule); the Conventional-Commits message printed (commit only when asked); the card's `**Status:**` line set in this file (never edit `docs/remediation/README.md`: it is an index and the decisions, see its "How the board works").

## Why this card exists (state on 2026-10-08, after T225)

Step 2 assembles one structure: the top call of each A domain. The ensemble engine disagrees with itself only on a domain two predictors both call (Stachelhaus-NN fills only what antiSMASH left unassigned), so in a default run there is rarely a second opinion; with MASPR (`--engine maspr` or `--maspr-output`) or an external predictions file there is, and each domain already keeps its five `alternative_substrates`. D17 asks that a core whose predictors disagree is not silently assembled from the first answer: try the alternatives, up to 8 assemblies, and say when more exist. On the 116 BGCs only one locus reaches `A_ASSEMBLE` under the approved mapping (demo BGC_008; Rickiella BGC_027 and GCF BGC_019 are `B_HOMOLOGY` by the `NRP-metallophore` label, and demo BGC_007 is a `B_CLASS` locus where no engine runs), so the card is small in effect and needs MASPR to be exercised for real.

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
# live, on the demo copy of the harness below (BGC_008 has 4 A domains; MASPR runs in funsuite-maspr, Step 2 in funsuite-raichu):
export FUNSUITE_MASPR_ENV="$HOME/miniforge3/envs/funsuite-maspr"
fs "$WT" maspr "$S/branch/NC_007199.1" --log-dir "$(mktemp -d)"          # writes structures/maspr_predictions.json
fs "$WT" structure "$S/branch/NC_007199.1" --maspr-output "$S/branch/NC_007199.1/structures/maspr_predictions.json" --skip-bgc-map --log-dir "$(mktemp -d)"
jq '.predictions[] | select(.bgc_id|startswith("BGC_008")) | {primary: .predicted_structure_smiles, alternatives: (.structure_alternatives|length), flag: .metadata}' "$S/branch/NC_007199.1/structures/step2_predictions.json"
```

Done when: a core with disagreeing predictors records its alternatives up to 8 and the flag above it, a core without disagreement is byte-identical to T233's output, the live MASPR run on the demo is reported (or its absence is), and the gates pass.

Commit: `feat(step2): assemble the alternatives of a core whose predictors disagree, up to the cap of 8`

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

### What the real data can and cannot show

- **Only demo BGC_008 is `A_ASSEMBLE`** in the 116 BGCs (the approved appendix, section 6); demo BGC_007's two NRPS cores are `A_ASSEMBLE` inside a `B_CLASS` locus, where no engine runs, and Rickiella BGC_027 and GCF BGC_019 are `B_HOMOLOGY`. The real-data run therefore has one case, with 4 A domains; alternatives exist only when a second predictor (MASPR, `--maspr-output`) disagrees with antiSMASH on a domain, so the live run needs the MASPR driver (ESM-2 weights are cached on the author's host; run it on the demo only, one process).
- A core without disagreement must be byte-identical to T233's output: diff the demo's `step2_predictions.json` of the base and the branch with `norm` (as in the card above, filter `del(.predictions[] | .structure_alternatives)`), and say in the report what the MASPR run changed and what it did not. The combinatorial cases (2, 8 and 9 combinations, a fragment alternative, an alternative RAIChU cannot assemble) are covered by the unit tests, and the report says so.

## Outcome

(empty until the card is done)

## Reporting

The final report carries: the branch and the commit hash; what changed per file group; each `Verify` command and its result with counts (pre-existing failures named as such); the base-against-branch evidence this card asks for; what stayed unverified and why; the exact copy-pasteable commands to run and test the feature; the commit message as committed; and any open question of `docs/step_02_structure_routing.md` section 11 that the work touched, with what was found.
