# T228 · Step 2 classifies each core, applies the gates and the roll-up, and records the structure route beside the old gate (shadow)

**Status:** todo (ready: T226 is done, approved by the user on 2026-10-08; depends on T227; position 2 of 9 in the merge order)

**Feature:** Structure routing

Structure routing phase 1b · effort L · depends on: T227 · spec: `docs/step_02_structure_routing.md` §4, §5, §6, §7

**Order.** The cards of this feature merge in the order T227, T228, T229, T233, T234, T230, T235, T231, T236 (T226 is done; T232 waits for the user's go). This card is position 2 of 9 and depends on T227: start its worktree from the branch of T227 (or from `origin/main` once that card is merged).

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, `docs/step_02_structure_routing.md` and the files listed under **Files**.

## Decided (the user, 2026-10-08)

**D5** (roll-up: `REVIEW` > `B_CLASS` > `B_HOMOLOGY` > `A_PARTIAL` > `A_ASSEMBLE`; `A_PARTIAL` never raises the locus; tailoring cores excluded; export the per-core routes and `mixed_locus`), **D6** (G3 failure gives `B_HOMOLOGY`, every other failure `REVIEW`), **D7** (G1 = at least 2 A-T modules, the initiation module counted; the two sources disagreeing gives `REVIEW`), **D8** (the approved mapping; a test that every rule is classified), **D9** (G3 from the approved MIBiG list; no match passes with `iterative_risk = unknown`), **D10** (CoreFinder and BGC-MAC only raise a conflict; routes come from antiSMASH, FunBGCeX and f-BGM), **D16** (G2 passes with `integrity_not_assessed` as a visible reason), **D17** (any predictor's call counts for G5). T204's rule is subsumed, but retired only in T233.

**Approved on 2026-10-08 (D18, the 29 answers; the list is in card T226) and implemented here:** item 1 (union rule), item 2 (domain order decides NRPS against NRPS-like on one gene, `tool_disagreement`, REVIEW only without a domain order), item 3 (all NRPS proteins of a locus are one group), item 4 (G4 without an antiSMASH region is `REVIEW`), item 5 (the record says which core is `A_ASSEMBLE`, but a mixed locus runs no engine; T233 acts on it), item 6 (G3 decides when another gate fails; the other codes are recorded), item 7 (an unclassified label at run time is `REVIEW` plus a `step2_warnings` entry, and a unit test fails against the pinned antiSMASH snapshot), item 8 (`min_at_modules` = 2 and `assembly_cap` = 8 in `TOOL_DEFAULTS["structure_routing"]`, no CLI option), items 11 to 17 (icsbgc is not read; the G3 match on the core's own locus tag, versions stripped, no similarity threshold; the `NRP-metallophore` label; the FunBGCs list G3b; IT-05 to IT-07 active; IT-08 to IT-10 present but inactive; IT-11 and IT-12 excluded; a test requires every active accession to exist in the shipped `clusters.txt`), items 18 to 29 (the classes and routes of the approved mapping: DMATS and the other non-scaffold classes, bacterial-type rules to REVIEW, lone prenyl diphosphate synthase SKIP, lone prenyltransferase REVIEW, CDPS, PHOSPHONATE, OTHER_FUNGAL_REPORTED, NAPAA and ePLS, the loose-only rules SKIP, RiPP-like, the fungal RiPP precursor, PKS-like) and item 10 (this card is the shadow phase; T233 flips the engines). The canonical class names are those of `docs/step_02_structure_routing_mapping.md` (CC-01 to CC-26), which is authoritative.

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, `docs/step_02_structure_routing.md` (the design; read the sections this card names) and the files the card lists. Do **not** read the audit report, its journals, or other task files (except a dependency card this one names, and only the section it cites).
2. Budget: one task = one branch = one commit, in its own git worktree off the branch of the card it depends on; never touch the main checkout, `~/funsuite-demo/` (read-only), `third_party/` or port 8080.
3. Rules that apply to every card: no downloads at run time; the running frontend never shows mock data; anything marked *unverified* is measured, never guessed (reproduce on the base build first); a data-contract change goes in `consolidation/models.py`, `web/src/types/bgc.ts`, `docs/data_dictionary.md` and `web/src/tests/dataIngestion.test.mjs` together, and old reports on disk must still load; `ruff check src workflow tests` stays at 0 findings. The mapping module is generated from the file the user approved in T226, not from this card.
4. Every task ends with: its `Verify` commands run and their output reported honestly; the docs the card names updated (`AGENTS.md` documentation rule); the Conventional-Commits message printed (commit only when asked); the card's `**Status:**` line set in this file (never edit `docs/remediation/README.md`: it is an index and the decisions, see its "How the board works").

## Why this card exists (state on 2026-10-08, after T225)

T227 records the evidence; nothing yet turns it into a route. This card is the routing itself, split from the user's "classes, gates, roll-up, `structure_route`, alias, engines per route" because that whole list is more than ten files: **this card computes and records the route and leaves every engine and `tractability_tier` to the old gate (shadow)**, so a reviewer can read the 116 routes in the JSON before anything acts on them; T233 then switches the engines and the alias. The expected result is the impact appendix (`docs/step_02_structure_routing_impact.md`), recomputed under the approved mapping: 1 `A_ASSEMBLE`, 20 `A_PARTIAL`, 18 `B_HOMOLOGY`, 27 `B_CLASS`, 10 `REVIEW` and 40 `SKIP`, with 6 mixed loci; no label is unmapped any more, so no row is provisional.

## Task card

**T228 · Classify each core, evaluate G1 to G6, roll up to the locus and record `structure_route`, `route_reasons` and `mixed_locus` beside the old gate** — L · spec §4, §5, §6, §7 —

Files (10, plus one fixture file): `src/funsuite_bgc_np/routing_mapping.py` (new, from the approved mapping), `src/funsuite_bgc_np/structure_routing.py` (new, pure functions), `src/funsuite_bgc_np/defaults.py` (`TOOL_DEFAULTS["structure_routing"] = {"min_at_modules": 2, "assembly_cap": 8}`), `src/funsuite_bgc_np/consolidation/models.py` (the route block, per-core route fields, the report's `route_counts` and `routing`), `src/funsuite_bgc_np/step2_structure_predictor.py` (compute and record only), `web/src/types/bgc.ts`, `docs/data_dictionary.md`, `web/src/tests/dataIngestion.test.mjs`, `tests/test_structure_routing.py` (new), `tests/test_routing_mapping.py` (new), `tests/fixtures/routing/antismash_8.0.4_rules.txt` (new: the 103 rule names).

Do:
0. Check that T226 is `done` and T227 merged; re-verify the design's `file:line` references.
1. `routing_mapping.py`: the approved mapping as data, one entry per row id of the mapping file, with the file's sha256 recorded by `routing` in the report. `tests/test_routing_mapping.py` (unit tier): every rule of the committed antiSMASH 8.0.4 snapshot, every one of the 32 FunBGCeX labels and the 7 f-BGM families is **classified** (tailoring and no-core are classes); the module and the approved file agree row for row; an integration-tier twin compares with the installed antiSMASH rule files and FunBGCeX vocabulary and skips naming what is missing. At run time an unlisted label gives `REVIEW` with `unclassified_label:<tool>:<label>` and a `step2_warnings` entry.
2. `structure_routing.py`: per-protein class resolution (nominations, the union rule of item 1, the mapping's refinements, the domain-order rule of item 2), the NRPS group (all NRPS proteins of a locus, item 3), gates G1 to G6 exactly as design section 5 (G1 from both sources with `min_at_modules`; G2 `not_assessed` for NRPS, recorded `integrity` for PKS, never gating; G3 as in design section 5.1 (the `NRP-metallophore` label; an active accession of the approved MIBiG list whose hit contains the routed core's own locus tag, the version suffix stripped, no similarity threshold; a FunBGCs id of G3b in `funbgcs_similar_bgc`, or in an older report's `mibig_top_hit` found with `is_funbgcs_accession` (`consolidation/models.py:359`), which is never read as a MIBiG accession), the lists as a data file with an `active` flag; G4 from `contig_edge`; G5 any call; G6 a CoreFinder vote only), the failure-to-route table (D6), the roll-up (D5) with `mixed_locus`, tailoring cores listed and excluded, and the reason codes. Pure functions: no I/O, no engine, deterministic, idempotent.
3. Record on every prediction: `structure_route`, `route_reasons`, `mixed_locus`, `cores[]` with `canonical_class`, `structure_route`, `route_reasons`, `contributions`, `iterative_risk`, `tailoring_modelled = false`, `route_method = funsuite-heuristic:structure-routing`; on the report `route_counts` and `routing` (the sha256 of the mapping and of the list, the two parameters). `tractability_tier`, `status`, the engines and every other field stay as the old gate leaves them.
4. Property tests: no core reaches `A_ASSEMBLE` without passing G1 to G6; the same protein found by several tools yields one routed core; a core that is `REVIEW` for one reason keeps every other failing code; routing never changes `bgc_type`, boundaries or `consensus_class` (compare the three fields before and after, which replaces the card's file hash).
5. Real fixtures (trimmed, from the host's reports and from T227's fixtures): the five multi-module NRPS cases and GCF BGC_054 of the impact appendix section 6, demo BGC_009 (HR-PKS, terpene synthase and an excluded `PT (UbiA)`: `B_CLASS`, mixed), demo BGC_005 (a lone `PT (UbiA)`: `REVIEW`), `GCF_000585535.1` BGC_049 (terpene-precursor and `PPPS` only: `SKIP`) and BGC_015 (`betalactone` only: `REVIEW`), `Rickiella_edulis` BGC_007 (fused PKS-NRPS) and BGC_014 (HR-PKS plus a `RiPP PP` protein). The reference card's section 10 fixtures (LovB-type HR-PKS, an NR-PKS, a 6-MSAS-type PR-PKS, a tenellin-type PKS-NRPS, an AcvA-type NRPS, an enniatin-type synthetase) are added only when their sequences and domain orders are taken from FunBGCs or MIBiG and confirmed first (design E34 to E37).
6. Docs: a new subsection of `docs/step_02_structure_prediction.md` §2 (the route, recorded beside the gate), the dictionary section, and the impact appendix's note on what changed once the mapping was approved.

Verify:

```bash
python -m pytest -m "not integration" -q tests/test_structure_routing.py tests/test_routing_mapping.py tests/test_step2.py tests/test_step2_iterative_pks.py
python -m pytest -m "not integration" -q && ruff check src workflow tests
npm --prefix web ci && npm --prefix web test
# shadow A/B on the four samples (the harness of the next section): every field that existed before is identical; the new fields are the routes
for s in NC_007199.1 NC_007198.1 Rickiella_edulis GCF_000585535.1; do
  fs "$S/src-base" structure "$S/base/$s" --skip-bgc-map --log-dir "$(mktemp -d)"
  fs "$WT" structure "$S/branch/$s" --skip-bgc-map --log-dir "$(mktemp -d)"
  diff <(norm "$S/base/$s/structures/step2_predictions.json" 'del(.predictions[].cores)' "$S/base") \
       <(norm "$S/branch/$s/structures/step2_predictions.json" 'del(.predictions[] | .structure_route, .route_reasons, .mixed_locus, .cores) | del(.route_counts, .routing)' "$S/branch") && echo "$s identical"
  jq -r '.predictions[] | [.bgc_id, .structure_route, .mixed_locus] | @tsv' "$S/branch/$s/structures/step2_predictions.json"      # compare with section 10 of the impact appendix
done
```

Done when: the 116 recorded routes equal the impact appendix's under the approved mapping (every difference explained in the Outcome), the old record is byte-identical apart from the new keys, the mapping test passes on a fresh checkout, and the Python and frontend gates pass.

Commit: `feat(step2): classify each core, apply the gates and the roll-up, and record the structure route beside the Tractability Gate`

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

### What the four samples must show (the approved appendix, section 2 and section 10)

| Route | `A_ASSEMBLE` | `A_PARTIAL` | `B_HOMOLOGY` | `B_CLASS` | `REVIEW` | `SKIP` | Total |
| :-- | --: | --: | --: | --: | --: | --: | --: |
| demo NC_007199.1 | 1 | 3 | 0 | 4 | 1 | 0 | 9 |
| demo NC_007198.1 | 0 | 0 | 0 | 0 | 0 | 1 | 1 |
| Rickiella_edulis | 0 | 6 | 13 | 14 | 3 | 3 | 39 |
| GCF_000585535.1 | 0 | 11 | 5 | 9 | 6 | 36 | 67 |
| **All** | **1** | **20** | **18** | **27** | **10** | **40** | **116** |

- `route_counts` of each report equals its row; 6 mixed loci (demo BGC_007 and BGC_009, Rickiella BGC_006 and BGC_014, GCF BGC_014 and BGC_028).
- The NRPS cases: demo BGC_008 `A_ASSEMBLE`; demo BGC_007 has two `A_ASSEMBLE` cores in a `B_CLASS` locus; Rickiella BGC_027 and GCF BGC_019 `B_HOMOLOGY` with the reason `label:NRP-metallophore`; GCF BGC_052 `B_HOMOLOGY` with the FunBGCs id FBGC00374 and `module_count_sources_disagree` recorded; GCF BGC_054 `A_PARTIAL` with `tool_disagreement`.
- Demo `NC_007198.1` BGC_001 (icsbgc only) is `SKIP`; the five GCF BGCs that were Tier A only through a CoreFinder class are `SKIP`.
- **Every one of the 116 routes equals section 10 of the appendix; each difference is a finding to explain in the Outcome.** The old record is identical apart from the new keys (the `diff` of the Verify block is empty on the four samples).

## Outcome

(empty until the card is done)

## Reporting

The final report carries: the branch and the commit hash; what changed per file group; each `Verify` command and its result with counts (pre-existing failures named as such); the base-against-branch evidence this card asks for; what stayed unverified and why; the exact copy-pasteable commands to run and test the feature; the commit message as committed; and any open question of `docs/step_02_structure_routing.md` section 11 that the work touched, with what was found. Include the 116-row comparison with the impact appendix.
