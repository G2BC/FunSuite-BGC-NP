# T229 · Step 2 records the closest characterised cluster (name only) and antiSMASH's core structure as two separate objects

**Status:** todo (ready: T226 is done, approved by the user on 2026-10-08; depends on T228; position 3 of 9 in the merge order)

**Feature:** Structure routing

Structure routing phase 1c · effort S · depends on: T228 · spec: `docs/step_02_structure_routing.md` §3.2, §7.2

**Order.** The cards of this feature merge in the order T227, T228, T229, T233, T234, T230, T235, T231, T236 (T226 is done; T232 waits for the user's go). This card is position 3 of 9 and depends on T228: start its worktree from the branch of T228 (or from `origin/main` once that card is merged).

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, `docs/step_02_structure_routing.md` and the files listed under **Files**.

## Decided (the user, 2026-10-08)

**D4**: record the **hit only**, no analog SMILES: a separate object with the reference accession, name and similarity from the MIBiG KnownClusterBlast top hit and the FunBGCeX Similar BGC (both are names only; `funsuite setup` downloads no MIBiG structures). A later card may add structures; BGC-MAP candidate ranking for the B routes is deferred. **D15**: the antiSMASH `region_predictions` core structure is recorded as `hint_smiles` with `collinearity_assumed = true`; never scored, never shown as predicted; wildcard fragments flagged (T113); not given to BGC-MAP, NP-Classifier, ClassyFire or ADMET-AI.

**Approved on 2026-10-08 (D18, the 29 answers; the list is in card T226) and implemented here:** item 24 (a NAPAA or ePLS core is `NRPS_ITERATIVE` and its analog hit is the epsilon-poly-L-lysine entry BGC0002174), items 12 and 14 (the analog hit of a locus is the MIBiG top hit and the FunBGCeX Similar BGC; both are cluster-level, with the accession compared without the `.N` suffix) and item 5 (the hint and the hit are recorded for every route that has one, but a record carries a SMILES only on an `A_ASSEMBLE` locus).

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, `docs/step_02_structure_routing.md` (the design; read the sections this card names) and the files the card lists. Do **not** read the audit report, its journals, or other task files (except a dependency card this one names, and only the section it cites).
2. Budget: one task = one branch = one commit, in its own git worktree off the branch of the card it depends on; never touch the main checkout, `~/funsuite-demo/` (read-only), `third_party/` or port 8080.
3. Rules that apply to every card: no downloads at run time; the running frontend never shows mock data; anything marked *unverified* is measured, never guessed (reproduce on the base build first); a data-contract change goes in `consolidation/models.py`, `web/src/types/bgc.ts`, `docs/data_dictionary.md` and `web/src/tests/dataIngestion.test.mjs` together, and old reports on disk must still load; `ruff check src workflow tests` stays at 0 findings.
4. Every task ends with: its `Verify` commands run and their output reported honestly; the docs the card names updated (`AGENTS.md` documentation rule); the Conventional-Commits message printed (commit only when asked); the card's `**Status:**` line set in this file (never edit `docs/remediation/README.md`: it is an index and the decisions, see its "How the board works").

## Why this card exists (state on 2026-10-08, after T225)

The two records are what a `B_*` or `REVIEW` locus offers in place of a structure (design section 3.2). Their sources already exist and nothing reads them. The consolidated BGC carries `mibig_top_hit` (KnownClusterBlast: one hit per BGC above 45 % identity and 40 % query coverage, a compound **name**, no SMILES) and `funbgcs_similar_bgc` (`models.py:369`: an id, a metabolite name, a similarity; a report written before T134 stores that entry in `mibig_top_hit` instead, `models.py:363`). The antiSMASH JSON holds `modules["antismash.modules.nrps_pks"].region_predictions` (`git grep region_predictions src` finds nothing). On the 116 BGCs: 37 have a region prediction (12 with at least one whole SMILES, 25 only a wildcard fragment such as `C([*])C(-O)`), and of the 45 BGCs on a `B_*` route (approved appendix) 17 carry an analog hit in their stored report (8 with a MIBiG accession, 9 with a FunBGCs entry only); 23 BGCs carry one on any route.

## Task card

**T229 · Record `analog_hit` and `hint_smiles` as separate objects on the Step 2 record** — S · spec §3.2, §7.2 —

Files (9): `src/funsuite_bgc_np/routing_evidence.py` (read `region_predictions`, key it to the BGC's region), `src/funsuite_bgc_np/consolidation/models.py` (`AnalogHit`, `HintSmiles`), `src/funsuite_bgc_np/structure_completeness.py` (reuse `completeness_from_record` / `split_wildcard`; add nothing if the existing helpers suffice), `src/funsuite_bgc_np/step2_structure_predictor.py`, `web/src/types/bgc.ts`, `docs/data_dictionary.md`, `web/src/tests/dataIngestion.test.mjs`, `tests/test_routing_analog_hint.py` (new), `docs/step_02_structure_prediction.md`.

Do:
0. Check T226 `done` and T228 merged; re-verify references.
1. `analog_hit`: a list of `{source, accession, name, similarity, similarity_basis, scope, structure}`: from `mibig_top_hit` when its accession is a MIBiG one, from `funbgcs_similar_bgc` or, in an older report, from a `mibig_top_hit` whose accession `is_funbgcs_accession` (`consolidation/models.py:359`: `FBGC#####`, `FPROT#####`). `scope` is `cluster` (neither source is per core); `structure` is always `null`. Attach it to every route that has a hit, `B_*` and `REVIEW` included; it never fills `predicted_structure_smiles`.
2. `hint_smiles`: a list of `{smiles, polymer, region, source, collinearity_assumed, structure_completeness, method}` read from the antiSMASH JSON for the BGC's region (the region number is in the region GenBank's file name and `ToolEvidence.original_id`); `collinearity_assumed` is always `true`; the wildcard check runs on the parsed structure (T113, never a search for `*`); `method` is `upstream:antismash@<version>`. Record it for every route that has one; it is never offered to BGC-MAP, NP-Classifier, ClassyFire, ADMET-AI, Deep-PK or the PIKAChU mass, and `metadata.withheld` says so for the consumer.
3. A JSON that cannot be read is a `step2_warnings` entry (stage `routing-evidence`), not a crash.
4. Models, TypeScript, dictionary and the ingestion test together; older reports load unchanged.
5. Tests: the demo's region 6 (`C([*])C(-O)`, wildcard), region 4 (`(Phe - Ser) + (D-Trp)`, whole), a BGC with a FunBGCs entry only, a pre-T134 report, a BGC with neither.

Verify:

```bash
python -m pytest -m "not integration" -q tests/test_routing_analog_hint.py tests/test_step2.py
python -m pytest -m "not integration" -q && ruff check src workflow tests
npm --prefix web ci && npm --prefix web test
# real data (the harness of the next section): base against branch
for s in NC_007199.1 NC_007198.1 Rickiella_edulis GCF_000585535.1; do
  fs "$S/src-base" structure "$S/base/$s" --skip-bgc-map --log-dir "$(mktemp -d)"
  fs "$WT" structure "$S/branch/$s" --skip-bgc-map --log-dir "$(mktemp -d)"
  diff <(norm "$S/base/$s/structures/step2_predictions.json" . "$S/base") \
       <(norm "$S/branch/$s/structures/step2_predictions.json" 'del(.predictions[] | .analog_hit, .hint_smiles)' "$S/branch") && echo "$s identical"
  jq -r '.predictions[] | [.bgc_id, .structure_route, (.analog_hit|length), (.hint_smiles|length)] | @tsv' "$S/branch/$s/structures/step2_predictions.json"
done
```

Done when: the counts above are reproduced on the four samples, no `hint_smiles` or `analog_hit` ever reaches a scorer or `predicted_structure_smiles`, and the gates pass.

Commit: `feat(step2): record the closest characterised cluster and antiSMASH's core structure as separate objects`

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

### What the four samples must show (the approved appendix, section 7)

- **`hint_smiles`:** 37 of the 116 BGCs have one (12 with at least one whole SMILES, 25 with only a wildcard fragment such as `C([*])C(-O)`); by route 18 `B_HOMOLOGY`, 13 `A_PARTIAL`, 5 `B_CLASS`, 1 `A_ASSEMBLE`. Per sample: demo NC_007199.1 5, Rickiella_edulis 18, GCF_000585535.1 14, demo NC_007198.1 0.
- **`analog_hit`:** 23 BGCs carry one (demo NC_007199.1 5, Rickiella_edulis 6, GCF_000585535.1 12); of the 45 on a `B_*` route 17 do (a MIBiG accession for demo BGC_007, BGC_009, Rickiella BGC_002, GCF BGC_004, 012, 014, 028 and 052; a FunBGCs entry only for Rickiella BGC_003, 015, 017, 027 and GCF BGC_019, 035, 037, 038, 045, of which Rickiella 003, 015, 017 and 027 are older reports that keep the FunBGCs entry in `mibig_top_hit`).
- No `hint_smiles` or `analog_hit` reaches a scorer or `predicted_structure_smiles`; the rest of the record equals the base (the `diff` of the Verify block is empty).

## Outcome

(empty until the card is done)

## Reporting

The final report carries: the branch and the commit hash; what changed per file group; each `Verify` command and its result with counts (pre-existing failures named as such); the base-against-branch evidence this card asks for; what stayed unverified and why; the exact copy-pasteable commands to run and test the feature; the commit message as committed; and any open question of `docs/step_02_structure_routing.md` section 11 that the work touched, with what was found.
