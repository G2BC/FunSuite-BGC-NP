# T230 · Steps 3 and 4 carry the structure route and say why a compound-level value is absent

**Status:** todo (ready: T226 is done, approved by the user on 2026-10-08; depends on T233; position 6 of 9 in the merge order)

**Feature:** Structure routing

Structure routing phase 2a · effort M · depends on: T233 · spec: `docs/step_02_structure_routing.md` §3.2, §7.6

**Order.** The cards of this feature merge in the order T227, T228, T229, T233, T234, T230, T235, T231, T236 (T226 is done; T232 waits for the user's go). This card is position 6 of 9 and depends on T233: start its worktree from the branch of T233 (or from `origin/main` once that card is merged).

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, `docs/step_02_structure_routing.md` and the files listed under **Files**.

## Decided (the user, 2026-10-08)

**D1** (phase 2: carry the route into Steps 3 and 4 and the exports), **D14** (`SKIP` means no structure routing only: BGC-level tools, BGC-MAC, CHAMOIS and the bioactivity step, still run on `SKIP` loci). The compound-level rule is the existing one (T113): NP-Classifier, ClassyFire, the PIKAChU mass, ADMET-AI and Deep-PK see only a non-empty, non-partial SMILES.

**Approved on 2026-10-08 (D18, the 29 answers; the list is in card T226) and implemented here:** item 5 (only an `A_ASSEMBLE` locus has a SMILES, so on 115 of the 116 BGCs the compound-level values are empty and must say why), item 9 (the report still carries `tractability_tier`, the derived alias; this card reads `structure_route` and treats an older report without it as `null`) and D14 (`SKIP` is no structure routing only: BGC-level tools still run on the 40 `SKIP` loci).

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, `docs/step_02_structure_routing.md` (the design; read the sections this card names) and the files the card lists. Do **not** read the audit report, its journals, or other task files (except a dependency card this one names, and only the section it cites).
2. Budget: one task = one branch = one commit, in its own git worktree off the branch of the card it depends on; never touch the main checkout, `~/funsuite-demo/` (read-only), `third_party/` or port 8080.
3. Rules that apply to every card: no downloads at run time; the running frontend never shows mock data; anything marked *unverified* is measured, never guessed (reproduce on the base build first); a data-contract change goes in `consolidation/models.py`, `web/src/types/bgc.ts`, `docs/data_dictionary.md` and `web/src/tests/dataIngestion.test.mjs` together, and old reports on disk must still load; `ruff check src workflow tests` stays at 0 findings.
4. Every task ends with: its `Verify` commands run and their output reported honestly; the docs the card names updated (`AGENTS.md` documentation rule); the Conventional-Commits message printed (commit only when asked); the card's `**Status:**` line set in this file (never edit `docs/remediation/README.md`: it is an index and the decisions, see its "How the board works").

## Why this card exists (state on 2026-10-08, after T225)

Steps 3 and 4 do not read the tier: they read the SMILES (`None` for a bypassed record) and `structure_completeness` (`step3_chemical_classifier.py`, `step4_bioactivity_properties.py`; design section 3.2). After T233 most records have no SMILES (on the 116 BGCs 115 of 116 under the approved mapping: only demo BGC_008 keeps one; at T233 it was a flagged fragment, and since T238 (decision D19: the headline uses the first call RAIChU can draw) it is a whole cyclic tetrapeptide that Step 3 and Step 4 receive as any whole structure), and a record that merely lacks one says nothing about why: `metadata.withheld` exists only for a partial structure (T113), and a bypassed record has "nothing to withhold". A person reading the Step 3 or Step 4 table cannot tell "Class only" from "the SMILES was withheld". Step 4 has no BGC-level tool today (its bioactivity scores and targets are `null`), BGC-MAC and CHAMOIS read the region GenBank, not the Step 2 record, and Step 3's `funsuite_rule_based_class` comes from the consolidated class; none of that changes.

## Task card

**T230 · Carry `structure_route` and the reason into the Step 3 and Step 4 records and their TSVs** — M · spec §3.2, §7.6 —

Files (10): `src/funsuite_bgc_np/step3_chemical_classifier.py`, `src/funsuite_bgc_np/step4_bioactivity_properties.py`, `src/funsuite_bgc_np/consolidation/models.py` (`ChemicalClassification` and `BioactivityProperties`), `web/src/types/bgc.ts`, `docs/data_dictionary.md` (§8, §9), `web/src/tests/dataIngestion.test.mjs`, `tests/test_step3.py`, `tests/test_step4.py`, `docs/step_03_chemical_classification.md`, `docs/step_04_bioactivity_and_properties.md`.

Do:
0. Check T233 merged; re-verify references.
1. Step 3 and Step 4 read `structure_route` and `route_reasons` from the Step 2 record they already read, and write them on their own record (`structure_route`, `structure_route_reason`: the first reason code and its message). A Step 2 report without a route (older) gives `null`, never an inferred route.
2. A compound-level value left empty because the route has no SMILES says so in `metadata.withheld[<consumer>]` (`route <name>: no structure is predicted for this route`), in the T113 pattern and for the same consumers (`npclassifier`, `classyfire`, `molecular_weight`, `admet_ai`, `deeppk`); a partial structure keeps its own reason. Nothing is withheld for a BGC-level tool.
3. BGC-level tools run for every route, `SKIP` included: a test feeds a `SKIP` record through Step 3 and checks that BGC-MAC and CHAMOIS get their inputs and that `funsuite_rule_based_class` is unchanged.
4. TSVs: `chemical_classification.tsv` and `bioactivity_predictions.tsv` get a `structure_route` column appended at the end; every existing column keeps its place and name.
5. Dictionary and guides (`docs/step_03_*`, `docs/step_04_*`) say what the new fields mean, that Step 4 has no BGC-level tool today, and that the value is the Step 2 route and not a Step 3 or Step 4 judgement.

Verify:

```bash
python -m pytest -m "not integration" -q tests/test_step3.py tests/test_step4.py
python -m pytest -m "not integration" -q && ruff check src workflow tests
npm --prefix web ci && npm --prefix web test
# real data (the harnesses below): Step 2 of the merged backend first, then Steps 3 and 4 on the demo copy
fs "$WT" structure "$S/branch/NC_007199.1" --skip-bgc-map --log-dir "$(mktemp -d)"
fr "$WT" classify "$S/branch/NC_007199.1" --skip-bgc-mac --skip-npclassifier --skip-classyfire --log-dir "$(mktemp -d)"
fr "$WT" bioactivity "$S/branch/NC_007199.1" --log-dir "$(mktemp -d)"            # without --deeppk; ADMET-AI through FUNSUITE_ADMET_AI_ENV
column -t -s$'\t' "$S/branch/NC_007199.1/classification/chemical_classification.tsv" | cut -c1-200
```

Done when: every Step 3 and Step 4 record of the demo carries its route, an empty compound-level value names the route as its reason, a `SKIP` record still reaches the BGC-level tools, an older Step 2 report gives `null`, and the gates pass.

Commit: `feat(steps3-4): carry the Step 2 structure route and say why a compound-level value is absent`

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

```bash
# Same harness as above, plus the root env for Steps 3 and 4 (it holds the funsuite package, ClassyFire's RDKit and the web server):
fr() { PYTHONPATH="$1/src" "$HOME/miniforge3/envs/funsuite-bgc-np/bin/funsuite" "${@:2}"; }    # fr "$WT" classify ...
export FUNSUITE_ADMET_AI_ENV="$HOME/miniforge3/envs/funsuite-admet-ai"                            # Step 4's ADMET-AI (T86); Step 3 needs the tool envs it runs: pass --skip-* for the rest
```

### What the data must show (the approved appendix, sections 4 and 5)

- 115 of the 116 BGCs have no SMILES: each record's `metadata.withheld[<consumer>]` names its route (`route <name>: no structure is predicted for this route`). Demo BGC_008 keeps a SMILES, a whole one since T238 (decision D19), so none of its compound-level values is withheld on account of the route or of a partial structure (its record carries `structure_alternatives`, among them the `4clBza` fragment, and Steps 3 and 4 read none of them); re-measure the expected counts of this card with that whole structure in the A/B.
- The 40 `SKIP` loci (36 in GCF_000585535.1, 3 in Rickiella_edulis, 1 in demo NC_007198.1) still reach the BGC-level tools: BGC-MAC and CHAMOIS get their inputs and `funsuite_rule_based_class` is unchanged (a test feeds a `SKIP` record through Step 3; on the demo, check `classification/` for BGC_001's neighbours that are `B_CLASS`).
- An older Step 2 report (the base build's file) gives `structure_route: null`, never an inferred route.

## Outcome

(empty until the card is done)

## Reporting

The final report carries: the branch and the commit hash; what changed per file group; each `Verify` command and its result with counts (pre-existing failures named as such); the base-against-branch evidence this card asks for; what stayed unverified and why; the exact copy-pasteable commands to run and test the feature; the commit message as committed; and any open question of `docs/step_02_structure_routing.md` section 11 that the work touched, with what was found.
