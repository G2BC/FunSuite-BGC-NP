# T229 · Step 2 records the closest characterised cluster (name only) and antiSMASH's core structure as two separate objects

**Status:** done (t229-step2-analog-hit-and-hint-smiles, one commit on t228-step2-routing-classes-gates-rollup-shadow 4b6c19b, nothing pushed; verified: unit tier 3268 passed (base 3221), the Step 2/RiPP/completeness/pipeline-runner tests with RAIChU importable 662 passed, ruff 0, web 749 passed + 17 skipped (766 with a demo report) and `npm run build`, and a real-data A/B on the 116 BGCs of the four samples (analog hit 23 and 17 of 45 on a `B_*` route as the approved appendix says; hints 33, not 37, the four extra being empty antiSMASH predictions; `jq -S` byte identity with the new keys deleted, TSV byte-identical, 66 SVGs identical after normalising matplotlib ids, 115 older stored predictions load); not verified: a web job and a Snakemake run end to end, BGC-MAP scoring with a hint present, Step 3 on real data)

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

Done on 2026-10-08. Branch `t229-step2-analog-hit-and-hint-smiles`, one commit on `t228-step2-routing-classes-gates-rollup-shadow` (4b6c19b), nothing pushed. Guide section: `docs/step_02_structure_prediction.md` §4.10; dictionary: `docs/data_dictionary.md` §7.S and §7.T (and the two new rows of §7.B). About 20 files against the card's 9 (accepted: the contract triple, three trimmed real fixtures, the READMEs and the docs the card names).

**What was built.**

- `consolidation/models.py`: `AnalogHit` and `HintSmiles`, and `TierAStructurePrediction.analog_hit` / `.hint_smiles` (both `[]` by default, so every older report loads). `AnalogHit` carries `{source, accession, name, cluster_type, similarity, similarity_basis, scope, structure, method}` (`structure` can only be `None`); `HintSmiles` carries `{smiles, polymer, region, candidate_cluster, ordering, docking_used, source, collinearity_assumed, structure_completeness, withheld, method}` (`collinearity_assumed` can only be `True`).
- `structure_routing.analog_hits(mibig_top_hit, funbgcs_similar_bgc)`: pure; the MIBiG top hit and/or the FunBGCs entry, told apart by `is_funbgcs_accession` on the accession (a report written before T134 keeps a FunBGCs entry in `mibig_top_hit`), no structure, nothing derived.
- `routing_evidence.py`: the antiSMASH JSON is now read once for both the `active_site_finder` pairings and the `nrps_pks` `region_predictions` (`AntismashJsonTable`, `read_antismash_json_table`, `RoutingEvidenceSources.antismash_json()`; renamed from `ActiveSiteTable` / `active_site()`, used nowhere else), keyed `(record id, region number)`; `region_hints()` picks the BGC's region from the file name of the region GenBank `antismash_region_lookup` chose (`<record id>.region<NNN>.gbk`), counts the wildcard atoms with PIKAChU through `structure_completeness.assess_structure`, and `harvest_core_evidence` returns the hints in `CoreHarvest.hints`.
- `step2_structure_predictor.py`: `_routing_evidence` also returns the hints, and the Bypassed, RiPP and Tier A record constructors take `hint_smiles=hints` and `analog_hit=analog` (the old body and the engines are untouched otherwise).
- Contract: `web/src/types/bgc.ts` (types only, no component), the dictionary, and `web/src/tests/dataIngestion.test.mjs` (a T229 test: the two entities field by field, the invariants in model and type, the three vocabularies, the producer sites, the consumers named in `withheld`, no web file reads either).
- Tests: `tests/test_routing_analog_hint.py` (47 unit tests on the real fixtures: the demo's region 6 `C([*])C(-O)` wildcard, region 4 `(Phe - Ser) + (D-Trp)` whole with two candidate clusters, region 5, `RICKED_scaf_74` regions 1 and 2, `GCF` single unknown residue; the analog hit of a MIBiG hit, a FunBGCs entry, both, an older report, neither; unreadable and malformed JSON; PIKAChU missing; every route; older reports; and that neither reaches a consumer: Steps 3 and 4 inputs, BGC-MAP's queue, a scan of `src/` for the name), two existing T227 tests adapted (the older-report re-save lists the two new keys; "the cores change no other field" lists `hint_smiles`, which is read from the same antiSMASH files), three trimmed real antiSMASH JSON excerpts under `tests/fixtures/routing/` (no `git add -f` needed: `.json`).
- Docs: guide §4.10, dictionary, the design doc (status, Code row, §7.2, §8), a note in the impact appendix, `README.md`, `CLAUDE.md`, the fixtures READMEs.

**Real-data A/B** (`funsuite structure <copy> --skip-bgc-map` with the `funsuite-raichu` interpreter, `PYTHONPATH` the tree under test with `__file__` asserted, base = `git archive` of 4b6c19b, read-only scratch copies of the demo `NC_007199.1` (9) and `NC_007198.1` (1) and of the main checkout's `Rickiella_edulis` (39) and `GCF_000585535.1` (67); each sample takes 0.4 to 3 s):

| | demo 199 | demo 198 | Rickiella | GCF | all | the appendix |
| :-- | --: | --: | --: | --: | --: | --: |
| BGCs with an `analog_hit` | 5 | 0 | 6 | 12 | **23** | 23 (5 / 6 / 12) |
| ... by source | MIBiG 3, FunBGCs 2 | | MIBiG 1, FunBGCs 5 | MIBiG 6, FunBGCs 11 | MIBiG 10, FunBGCs 18, FunBGCs only 13, both 5 | |
| ... on a `B_*` route | 2 | 0 | 5 | 10 | **17** of 45 (MIBiG 8, FunBGCs only 9) | 17 (8 + 9) |
| ... older reports (a FunBGCs entry in `mibig_top_hit`) | 2 | | 5 | | 7 | Rickiella 003, 015, 017, 027 on a `B_*` route |
| BGCs with a `hint_smiles` | 5 | 0 | 16 | 12 | **33** (36 entries) | **37** (5 / 0 / 18 / 14) |
| ... whole / wildcard-only | 1 / 4 | | 5 / 11 | 2 / 10 | 8 / 25 | 12 / 25 |
| ... by route | | | | | `B_HOMOLOGY` 16, `A_PARTIAL` 11, `B_CLASS` 5, `A_ASSEMBLE` 1 | 18 / 13 / 5 / 1 |

Every difference is the same four BGCs: antiSMASH wrote an **empty** SMILES (`""`) for the region of `Rickiella_edulis` BGC_009 (`A_PARTIAL`) and BGC_022 (`B_HOMOLOGY`) and `GCF_000585535.1` BGC_025 (`A_PARTIAL`) and BGC_045 (`B_HOMOLOGY`), which the scratch count behind the appendix took for a "whole" SMILES (no wildcard atom in an empty string). 37 - 4 = 33, 12 - 4 = 8 whole, 18 - 2 = 16 and 13 - 2 = 11 by route, Rickiella 18 - 2 = 16, GCF 14 - 2 = 12. An empty string is no structure, so those four carry no hint (decision 1 below).

**Byte identity, base against branch**, on the four samples: `jq -S` of `structures/step2_predictions.json` and of `structures/fungi_bgc_consolidated_with_structures.json` (`created_at` and the copy's root normalised; the branch's `predictions[].analog_hit` and `.hint_smiles` deleted) is **empty** on all four; `stachelhaus_nn_predictions.tsv` is byte-identical; the 66 RAIChU SVGs are identical after normalising matplotlib's `<dc:date>` and random clip ids (22 differ byte-wise, as in T227 and T228). Without the deletions the diff is 278 / 4 / 739 / 856 lines (demo 199 / demo 198 / Rickiella / GCF), so the comparison is not vacuous. `funsuite bioactivity -i <the branch's Step 2 report> --skip-admet-ai` on `Rickiella_edulis` (16 BGCs with a hint) gives a Step 4 report and TSV equal to the base's (apart from `created_at` and the TSV's own path) and containing none of the hint SMILES nor the key. The 115 stored Step 2 predictions written between 2026-09-30 and 2026-10-02 load with both lists empty and re-save every old key and value.

**Decisions of this card, for the reviewer.**

1. *An empty antiSMASH prediction is no hint.* Explained above; the card and the appendix say "37". Recording `smiles: ""` would put a hint with nothing in it in front of the Step 2 tab; the fact is still in the antiSMASH JSON. If the user wants the four recorded, `smiles` would have to allow `""` and the web would have to handle it.
2. *`withheld` lives on the hint, not in the record's `metadata.withheld`.* The card says "`metadata.withheld` says so for the consumer". The record's `metadata.withheld.bgc_map` already holds the wildcard reason of its **predicted SMILES** (T113): a hint written there would collide with it for a record that has both (demo BGC_008 has a partial SMILES and a hint), and `bgc_map_withheld` of the report counts the key, so the counter would change. `HintSmiles.withheld` has the same `{consumer: reason}` shape and the six consumer names, so a reader of `metadata.withheld` reads it the same way.
3. *`method` is `upstream:antiSMASH@<version>`* (the repository's spelling, dictionary §0 and the MIBiG hit), not the card's lower-case `antismash`. The version is the JSON's `version` (`unknown` if it writes none).
4. *Added fields the card does not list:* `HintSmiles.candidate_cluster` (the JSON's `sc_number`), `ordering` and `docking_used` (antiSMASH's own, they say what was assumed), `withheld` (decision 2), `AnalogHit.cluster_type` (the MIBiG class, null for FunBGCs) and `method` (the source record's label). `similarity_basis` is `null` when there is no number (a legacy MIBiG record written before T41 holds `funsuite_synteny_score` instead).
5. *One hint per upstream entry, no deduplication:* demo region 4 holds two candidate clusters (4 and 5) with the same structure, so BGC_007 has two hints; Rickiella BGC_006 and GCF BGC_014 likewise.
6. *A BGC that merges several antiSMASH regions* reads the hint of the one region RAIChU reads, with the T227 `routing-evidence` warning that says so; none of the 116.
7. *A PIKAChU that cannot be imported* keeps the hint with `structure_completeness: null` and records one `routing-evidence` entry; it does not stop Step 2 (the old SMILES path never needed PIKAChU for `--skip-raichu` or `--engine maspr`).
8. *The unreadable-JSON message* now says "active-site checks and region predictions"; one entry covers both, and a BGC with a region but no NRPS/PKS domains now also gets it (it did not before, because only a core with domains read the table).

**Found in the approved documents** (not changed beyond the notes in the appendix and the design; for the user).

- The appendix's hint count (37, 12 whole) includes the four empty predictions (above): the true figures are 33 and 8. The per-route and per-sample figures shift by exactly those four BGCs.
- The orchestrator's brief said "9 of the 37 B-route BGCs with an analog hit, 4 with a MIBiG accession": the appendix and this card say 17 of the 45 BGCs on a `B_*` route, 8 with a MIBiG accession and 9 with a FunBGCs entry only. The code reproduces the appendix (the brief's "9" is the FunBGCs-only count).
- The design's `metadata.withheld` for the hint and the card's lower-case `upstream:antismash@` (decisions 2 and 3).
- Design §3.2 lists the analog hit under `B_HOMOLOGY`, `B_CLASS` and `A_ASSEMBLE` only, and the card says "every route that has a hit": the code follows the card (23 BGCs on six routes: `B_CLASS` 10, `B_HOMOLOGY` 7, `A_PARTIAL` 2, `REVIEW` 2, `A_ASSEMBLE` 1, `SKIP` 1).

**Not verified.** A web job and a Snakemake run end to end (both call `funsuite structure`; no workflow, server or component changed, so `snakefmt` and `snakemake -n` were not run); BGC-MAP with a hint present (the real runs used `--skip-bgc-map` as the card's harness does; the hint cannot be queued, a test shows `_pending_map` stays empty); Step 3 on real data (its input reader is tested; Step 4 was run).

## Reporting

The final report carries: the branch and the commit hash; what changed per file group; each `Verify` command and its result with counts (pre-existing failures named as such); the base-against-branch evidence this card asks for; what stayed unverified and why; the exact copy-pasteable commands to run and test the feature; the commit message as committed; and any open question of `docs/step_02_structure_routing.md` section 11 that the work touched, with what was found.
