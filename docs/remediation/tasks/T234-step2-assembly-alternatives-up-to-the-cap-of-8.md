# T234 · Step 2: where predictors disagree on an assembled core, try the alternative assemblies up to the cap of 8

**Status:** done (t234-step2-assembly-alternatives-up-to-the-cap, one commit on t233-step2-the-route-drives-the-engines e29f61b, nothing pushed; verified: unit tier 3355 passed (T233 base 3288 + 67 new), ruff 0, the Step 2/RiPP/routing/pipeline-runner tests with RAIChU importable 888 passed and the 2 real-RAIChU integration tests of the new file pass, web 753 passed + 17 skipped (770 with the demo Step 1 report) and `npm run build`, mutation checks of the new tests (10 of 10 mutants killed), and a real-data A/B with the real RAIChU on the 116 BGCs of the four host samples: `step2_predictions.json` and `fungi_bgc_consolidated_with_structures.json` identical to the T233 build once the new fields are removed, TSV byte-identical, SVGs identical (also with a live `funsuite maspr` predictions file fed in); BGC_008 has 2 combinations by default and 5 with MASPR's calls, never the cap; the exceed path was exercised live with the cap patched in process; unverified: Steps 3 and 4 on the new reports (a unit test shows they read no alternative), a web job and Snakemake end to end (no workflow file changed), BGC-MAP on a real whole SMILES, a rendered page (no component reads the fields))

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

Done on 2026-10-08. Branch `t234-step2-assembly-alternatives-up-to-the-cap`, one commit on `t233-step2-the-route-drives-the-engines` (e29f61b), nothing pushed. Guide: `docs/step_02_structure_prediction.md` §4.11 (the rule, the real data, the commands) and §2.4, §4.4, §4.8; dictionary: `docs/data_dictionary.md` §7.U to §7.W, §7.B, §7.D, §7.F, §7.R; design: `docs/step_02_structure_routing.md` (status, G5 row, §7.2, T234 row) and a new §12 in `docs/step_02_structure_routing_impact.md`.

**What was built.**

- `src/funsuite_bgc_np/assembly_alternatives.py` (new, pure): `domain_options` (the options of one disagreeing A domain), `plan_search` (the product, the cap, the ranked picks), `search_record`. No RAIChU, no file, no integer literal that could be a cap.
- `step2_structure_predictor.py`: `RaichuRunner.predict_structure(..., forced_domains=())` and `build_cluster_from_region(..., forced=())` (a forced Step 2 call wins over the substrate antiSMASH's region file had already resolved; the module takes the call's RAIChU substrate or the sentinel; the headline passes none, so its code path is unchanged); `Step2StructurePredictor._alternative_assemblies` (called from `_assembled_record` only, after the headline), `_with_choices`, `_unrealised_choices`; two report counters in `metadata`.
- `consolidation/models.py`, `web/src/types/bgc.ts` (types only; plus the label `raichu-alternative` in `utils/step2Problems.ts`, which the existing T115 test requires for every stage Step 2 records), `docs/data_dictionary.md`, `web/src/tests/dataIngestion.test.mjs` (new T234 test; the T115 stage list gained `raichu-alternative`).
- `tests/test_step2_assembly_alternatives.py` (new, 69 tests): options, plan (0, 1, 2, 8, 9 combinations, ordering, determinism, idempotence), the record through a stand-in RAIChU (agree, one predictor, no call, 1 and 3 disagreeing domains, nine combinations, a fragment, a failed alternative, a duplicate, an unapplied choice, the cap read from `TOOL_DEFAULTS`, headline byte-identity), nothing scores an alternative (BGC-MAP queue, Steps 3 and 4, a scan of `src/`), the cap spelled once, the contract, and two real-RAIChU integration tests on the trimmed region of demo BGC_008. `tests/test_routing_evidence.py` allows the two new keys.

**Decisions where the card left room (all written in guide §4.11).**

1. Shape: `structure_alternatives` is the flat list of the card; the flag, the counts and the options live in a second typed object, `alternatives_search`, so that `[]` (the predictors agree, or above the cap) and `null` (nothing examined) stay different. The card's verify line printed `.metadata` for the flag; there is no such key.
2. The cap counts the headline: up to 8 combinations are all assembled (1 headline + 7 alternatives), above 8 none is. A BGC costs at most 8 RAIChU assemblies.
3. Options: the headline's substrate first (read from RAIChU's own `raichu_details.modules`, not assumed to be rank 1: RAIChU keeps antiSMASH's region value for a module it resolved), then each predictor's call in `predictor_calls` order, then the headline tool's recorded top-k. Substrates RAIChU is told the same thing are one option (`4clBza` and `2clBza` are both the sentinel).
4. Ranking: fewest domains changed from the headline first, then the option index of each domain in genomic and protein order. Duplicate SMILES are dropped and counted (`duplicates_dropped`), ranks stay contiguous.
5. A SMILES is never kept under a combination it is not: a changed domain that RAIChU's record does not show drawn with the asked substrate makes the alternative an error entry.

**Real data** (116 BGCs, `funsuite structure --skip-bgc-map` in `funsuite-raichu`, `PYTHONPATH` the tree under test with `__file__` asserted, base = `git archive` of e29f61b, read-only scratch copies; 0 to 4 s per sample). Only demo BGC_008 is `A_ASSEMBLE`:

| Run | Disagreeing domain `AFUA_6G12080_AMP-binding.1`: options | Combinations | RAIChU assemblies | Headline | Alternatives |
| :-- | :-- | --: | --: | :-- | :-- |
| default | `4clBza` (+ `2clBza`) antiSMASH, sentinel; `Ala` Stachelhaus-NN 0.6 | 2 | 2 | fragment (`[*]`) | rank 2 `Ala`: whole cyclic tetrapeptide |
| MASPR calls fed in (`funsuite maspr`, `--maspr-output`) | `Trp` MASPR (headline), `4clBza` (+ `Hyv-d`) antiSMASH, `Ala` Stachelhaus-NN, `Phe`, `Pro` (MASPR top-k) | 5 | 5 | whole (`Trp`) | 2 `4clBza` fragment, 3 `Ala`, 4 `Phe`, 5 `Pro`, all whole |

Cap exceeded: never on the host; the live check patched the cap in process (8, 5, 4) on the MASPR case: 5 combinations stay under 5 and are all assembled, under 4 none is (`combinatorial_cap_exceeded` true, `not_tried` 4, counters 0 and 1). Identity: both runs equal the T233 build in every key once `predictions[].structure_alternatives` and `.alternatives_search` (and the two metadata counters) are removed, in `step2_predictions.json` and `fungi_bgc_consolidated_with_structures.json` of all four samples; the TSV is byte-identical; BGC_008's pathway SVG is byte-identical, the product SVG differs by matplotlib's date and clip ids only. Two more runs with the same MASPR file give the same alternatives (`jq -S`).

**Found, not decided.**

- In the default run the headline of BGC_008 is a fragment because the top call (`4clBza`) is one RAIChU cannot draw, while the second reading (`Ala`) gives a whole structure that is, by design, never scored. Whether the headline should prefer a call RAIChU can draw over an unmappable top call is a decision for the user (D17 keeps the top-1). **Decided on 2026-10-08 (D19, card T238): yes, the headline uses the first call RAIChU can draw; BGC_008's default headline is now the whole cyclic tetrapeptide and the `4clBza` fragment is its rank 2 alternative. The same answers made the recorded top-k join the options only while the combinations fit the cap (the first decision of the T234 report) and kept the cap at 8 in total, the headline included (the second).**
- `structure_completeness.unassigned_modules` of BGC_008's headline lists module 4, the C-terminal module without an A domain, although RAIChU draws no wildcard atom for it (the whole alternative has none): the T113 list over-reports there. Not touched.
- With `--maspr-output`, `predicted_monomer_sequence` follows the first call while RAIChU keeps antiSMASH's value for a module its region file resolved, so the monomers and the SMILES can differ for a domain (identical on BGC_008). The search takes its option 0 from RAIChU's record for this reason.
- The T228 sentence "recorded now; nothing reads it yet" for `assembly_cap` is replaced in the dictionary (§7.R).

## Reporting

The final report carries: the branch and the commit hash; what changed per file group; each `Verify` command and its result with counts (pre-existing failures named as such); the base-against-branch evidence this card asks for; what stayed unverified and why; the exact copy-pasteable commands to run and test the feature; the commit message as committed; and any open question of `docs/step_02_structure_routing.md` section 11 that the work touched, with what was found.
