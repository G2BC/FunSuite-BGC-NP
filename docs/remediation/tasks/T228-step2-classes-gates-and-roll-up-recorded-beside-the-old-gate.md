# T228 · Step 2 classifies each core, applies the gates and the roll-up, and records the structure route beside the old gate (shadow)

**Status:** done (branch `t228-step2-routing-classes-gates-rollup-shadow`, one commit on `t227-step2-per-core-evidence-harvest` 28805cc, not pushed; verified: the unit tier 3221 passed (base 2984 + 237 new), ruff 0, web 748 passed + 17 skipped (765 passed with a demo consolidated report) and the build, the integration twins of the mapping test (antiSMASH 8.0.4 rule files, FunBGCeX vocabulary, f-BGM families, the shipped KnownClusterBlast 4.0 clusters.txt) run and passed, and a real shadow run of `funsuite structure --skip-bgc-map` in `funsuite-raichu` on the 116 BGCs of the four host samples: every recorded route and the six mixed loci equal section 10 of the approved appendix (A_ASSEMBLE 1, A_PARTIAL 20, B_HOMOLOGY 18, B_CLASS 27, REVIEW 10, SKIP 40; 0 differences), the per-core routes equal the appendix's Cores column, and `step2_predictions.json`, `fungi_bgc_consolidated_with_structures.json` and `stachelhaus_nn_predictions.tsv` are identical to the T227 build once the new keys are removed (the 22 RAIChU SVGs differ only by matplotlib's date and clip ids); not verified: a web job and a Snakemake run end to end (both call `funsuite structure`; no workflow file was touched), Firefox/Safari n/a, no component reads the route)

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

Done on 2026-10-08. Branch `t228-step2-routing-classes-gates-rollup-shadow`, one commit on `t227-step2-per-core-evidence-harvest` (28805cc), nothing pushed. Guide: `docs/step_02_structure_prediction.md` §2.4; dictionary: `docs/data_dictionary.md` §7.B, §7.D, §7.H and the new §7.P to §7.R; the design status line and the impact appendix's heading now say the route is recorded in shadow.

**What was built.**

- `src/funsuite_bgc_np/routing_mapping.py`: the approved mapping as code data, one row per row id of `docs/step_02_structure_routing_mapping.md` (26 classes `CC-01..26`, 103 antiSMASH rules `AS-001..103` with their level, 32 FunBGCeX labels `FB-01..32`, the 7 f-BGM families and `Other` `FG-01..08`, the G3 tables `IT-01..14` and `FBGC-01..11` with `active` / `inactive` / `excluded` / `not_listed`), `classify_label` (exact, then folded; a label with no row is `None`, never a guess), `active_mibig_accessions()`, `active_funbgcs_ids()` and the two digests recorded by the report. Generated from the approved file by a one-off script; `tests/test_routing_mapping.py` keeps the two equal row for row (it parses the file).
- `src/funsuite_bgc_np/structure_routing.py`: pure functions. `classify_core` (union rule; specific PKS replaces unresolved; fused PKS-NRPS; NRPS against NRPS-like by domain order with `tool_disagreement`, `tools_disagree` without one; the metallophore *component*), `evaluate_nrps_group` (G1 to G6 on all `NRPS_MODULAR` proteins of the locus as one line; G3 decides over any other failure and the other codes are recorded), `g3_nominators` (label, active MIBiG accession with the core's own locus tag in the hit's `synteny_genes`, active FunBGCs id; also a FunBGCs id kept in `mibig_top_hit` of a pre-T134 report), `conflicting_votes` / `corefinder_votes` (G6), `route_locus` (per-core contributions and the roll-up `REVIEW` > `B_CLASS` > `B_HOMOLOGY` > `A_PARTIAL` > `A_ASSEMBLE`, non-scaffold cores left out, `mixed_locus`). Deterministic, idempotent and independent of the order of the cores (tested).
- `consolidation/models.py`: `StructureRoute`, `RouteReason`, `RouteContribution`, `RoutingProvenance`; route fields on `CoreEvidence` (`canonical_class`, `structure_route`, `route_reasons`, `contributions`, `iterative_risk`, `tailoring_modelled`, `route_method`), on `TierAStructurePrediction` (`structure_route`, `route_reasons`, `mixed_locus`, `tailoring_modelled`, `route_method`) and on `Step2StructureReport` (`route_counts`, `routing`). All default to `None` / empty: an older report loads unchanged.
- `step2_structure_predictor.py`: `predict_bgc` is now a thin wrapper, the old body is `_predict_bgc_gated` (renamed, not edited), then `_record_route` records the route on the same prediction object; `process_sample` adds `route_counts` and `routing`. `defaults.py`: `TOOL_DEFAULTS["structure_routing"] = {"min_at_modules": 2, "assembly_cap": 8}` and `FIXED_SECTIONS` (the sections that are constants of the code: no config key, flag or adapter option, so the tests that tie every section to those leave it out).
- Contract: `web/src/types/bgc.ts` (types only), `docs/data_dictionary.md`, `web/src/tests/dataIngestion.test.mjs` (a T228 test: the three entities field by field, the added fields, every reason code documented, the route vocabulary equal in the model, the TypeScript union and the mapping module, no web file reads the route) and `step2Problems.ts` (labels of the two new warning stages).
- Tests: `tests/test_routing_mapping.py` (15 unit + 4 integration), `tests/test_structure_routing.py` (the 21 real cases of `tests/fixtures/routing/routing_cases.json`, the gate and failure-to-route tables, every subset of route kinds in the roll-up, every non-scaffold combination, a 5,400-combination grid proving that no core reaches `A_ASSEMBLE` without G1 to G6, determinism / idempotence / order independence, the record beside the old gate, older reports), three snapshot files of the vocabularies. Four T227 tests and one frontend anchor were adapted (listed under *Decisions*).

**Real-data run** (`funsuite structure <copy> --skip-bgc-map --log-dir <scratch>`, `funsuite-raichu` interpreter, `PYTHONPATH` the tree under test with its `__file__` asserted, base = `git archive` of 28805cc, read-only copies of the demo `NC_007199.1` and `NC_007198.1` and of the main checkout's `Rickiella_edulis` and `GCF_000585535.1`; each sample takes 0.4 to 3 s):

| BGCs per route (all equal the appendix) | A_ASSEMBLE | A_PARTIAL | B_HOMOLOGY | B_CLASS | REVIEW | SKIP | mixed |
| :-- | :-- | :-- | :-- | :-- | :-- | :-- | :-- |
| demo NC_007199.1 (9) | 1: 008 | 3: 002 003 006 | 0 | 4: 001 004 007 009 | 1: 005 | 0 | 007 009 |
| demo NC_007198.1 (1) | 0 | 0 | 0 | 0 | 0 | 1: 001 | none |
| Rickiella_edulis (39) | 0 | 6: 009 010 025 028 034 035 | 13: 003 007 014 016 018 019 020 022 024 026 027 030 032 | 14: 001 002 004 005 006 011 012 015 017 021 029 033 038 039 | 3: 013 036 037 | 3: 008 023 031 | 006 014 |
| GCF_000585535.1 (67) | 0 | 11: 006 010 022 024 025 039 042 043 050 054 058 | 5: 012 019 038 045 052 | 9: 004 014 028 034 035 037 047 056 059 | 6: 005 015 017 029 031 033 | 36 (the rest) | 014 028 |
| **All (116)** | **1** | **20** | **18** | **27** | **10** | **40** | **6** |

**Differences between the recorded routes and the approved table: none.** All 116 locus routes and the six `mixed_locus` flags equal section 10 of `docs/step_02_structure_routing_impact.md`, and the multiset of core routes of every BGC equals its *Cores (class:route)* column (checked by a scratch script that parses the appendix). The cases the card names read as expected: demo BGC_008 the one `A_ASSEMBLE` (reasons `integrity_not_assessed`, `iterative_risk_unknown`, `tailoring_not_modelled`); demo BGC_007 two `A_ASSEMBLE` NRPS cores in a `B_CLASS` locus; `Rickiella_edulis` BGC_027 and `GCF_000585535.1` BGC_019 `B_HOMOLOGY` by `iterative_nrps_signature:label:NRP-metallophore` (the siderophore enzyme `RICKED_008327` / `A1O5_02288` is a component with no route); GCF BGC_052 `B_HOMOLOGY` by `iterative_nrps_signature:funbgcs:FBGC00374` with `module_count_sources_disagree` (1 against 2) recorded; GCF BGC_054 `A_PARTIAL` (`NRPS_LIKE` by its `A-T-R` domain order, `tool_disagreement`); demo `NC_007198.1` BGC_001 and the five GCF BGCs that were Tier A only through a CoreFinder class (003, 023, 027, 041, 064) `SKIP`; Rickiella BGC_007 fused PKS-NRPS `B_HOMOLOGY` with an `A_PARTIAL` NRPS-module contribution and not mixed; GCF BGC_028 one protein with two classes (`ICS` `B_CLASS`, `NRPS_LIKE` `A_PARTIAL`), mixed.

**Byte identity, base against branch**, on the four samples: `jq -S` of `structures/step2_predictions.json` and of `structures/fungi_bgc_consolidated_with_structures.json` (`created_at` and the copy's root normalised; the branch's `predictions[].structure_route`, `.route_reasons`, `.mixed_locus`, `.tailoring_modelled`, `.route_method`, the route fields of `predictions[].cores[]` and the report's `route_counts` and `routing` deleted) is **empty** on all four, `stachelhaus_nn_predictions.tsv` is byte-identical, and the 44 RAIChU SVGs are identical once matplotlib's `<dc:date>` and its random `p<10 hex>` clip ids are normalised (22 differ byte-wise, as in T227). Without the deletions the diff is not empty (584 lines on the demo: the new keys), so the comparison is not vacuous. `tractability_tier`, `status`, `a_domains`, every SMILES and every engine output are therefore what the old gate leaves.

**Decisions of this card, for the reviewer** (everything the approved documents leave open, taken in the narrowest way).

1. *A core caught by G3 stays `NRPS_MODULAR`* with `iterative_risk = signature` and the route `B_HOMOLOGY`; the class `NRPS_ITERATIVE` is only for the polymerase labels NAPAA and ePLS (which also get `iterative_risk = signature`). The class stays a fact about the labels and the architecture, the flag the outcome of a gate. `iterative_risk` is `null` for a core that is not an NRPS core.
2. *Two lone non-scaffold cores of different kinds* combine by the roll-up's precedence, `REVIEW` > `B_CLASS` > `SKIP` (the route `SKIP` is ranked below the others in `ROLL_UP_ORDER`); no host case. Tested for every combination of DMATS, prenyltransferase, prenyl diphosphate synthase and primary-metabolism rule.
3. *The alias lifetime* is not a T228 matter (the alias is derived in T233); it stays "until the next minor version", which for a repository at 0.1.0 with no tag is 0.2.0.
4. *The contribution model.* The card lists `contributions` without defining it. A `RouteContribution` is `(canonical_class, structure_route, part, scaffold_forming)`; a protein adds one per class it resolved to (a protein with two classes is one core with two contributions) and the fused PKS-NRPS adds a second one with `part = nrps_module` (`A_PARTIAL`). The core's route is the worst of its scaffold-forming contributions; `mixed_locus` compares the `part = protein` contributions of the scaffold-forming classes, so the NRPS module of a fused protein never makes a locus mixed (design §6 item 3) while the two classes of `A1O5_05364` do (the six mixed loci of the appendix need that).
5. *`OTHER` (CC-26) is scaffold-forming for the roll-up although the approved table's `scaffold` column says `no`.* The approved text (§4.6 and section e) lists the non-scaffold classes as `INDOLE_DMATS`, `PT_TAILORING`, `TERPENE_PRECURSOR`, `PRIMARY_OR_ACCESSORY` and `NO_CORE`, not `OTHER`; excluded from the roll-up, an unclassified label beside a PKS would vanish, which contradicts item 7 (REVIEW). A core that no label names is also `OTHER` (it cannot come from the harvest).
6. *Components.* A protein only the `NRP-metallophore` rule named and that has neither an A nor a C domain in its architecture is a siderophore-pathway component (`canonical_class` and `structure_route` null, `contributions` empty, reason `metallophore_component`); one that has an A or C domain is the `NRPS_MODULAR` the rule describes. The label nominator of G3 reads the rules of **every** core of the BGC (the component carries it too), so the NRPS line fails G3 by label whichever protein carries it. A locus whose only routed thing is a component is `REVIEW` (`component_without_core`; no host case).
7. *The precursor ORF of a fungal RiPP* is FunBGCeX's `RiPP PP` label on any protein of the BGC (mapping FB-26: the label is the precursor); the antiSMASH `fungal-RiPP` / `fungal-RiPP-like` enzymes are `A_PARTIAL` beside it and `REVIEW` (`no_precursor_orf`) without it. The RiPP hunter's candidate is not read.
8. *G5 is read only when G1, G3, G4 and G6 leave the line a candidate* (design §5.2). A G3-decided or REVIEW line therefore does not list `a_domain_uncalled`; the calls come from `prediction.a_domains` or, for a record the old gate bypassed, are computed in process (`_specificity_domains`, antiSMASH's consensus and Stachelhaus-NN, `ensemble` also for a `maspr` run) and not recorded. No host BGC needs the second path (all six NRPS lines are Tier A today); it is tested.
9. *G4 reads `contig_edge is None`* as "no readable region", so a region file that could not be read is `no_antismash_region` too, not a pass.
10. *`evidence_missing:<file>`* (design §5.3) is produced for an assembly candidate when a `routing-evidence` warning names a file of its BGC; it makes the line `REVIEW`. No host case.
11. *The reason codes* are fixed in dictionary §7.P; a code may carry a detail after the first colon, as the design writes `unclassified_label:<tool>:<label>`. Each core gets a `class_route` reason ("antiSMASH T1PKS, FunBGCeX HR-PKS -> PKS_HR: B_HOMOLOGY"), so no record has an unexplained route. A non-scaffold core keeps the route its class gets alone and the reason `excluded_from_roll_up`; it does not count in the locus.
12. *`structure_source` is not carried.* The orchestrator's brief lists it; the approved design (§7.2) says it "is not carried: with D4 and D15 it could only be `assembled` or `none`, which `predicted_structure_smiles` and `structure_route` already say", and in a shadow phase the old gate still produces SMILES the route would not, so the field could not be true. `integrity_flag` is the `integrity.flag` T227 already records per core (not duplicated).
13. *`min_at_modules` and `assembly_cap`* are recorded in the Step 2 report (`routing`); the web job's `metadata.parameters` is T235's (its card says so), so `server/pipeline_runner.py` is untouched. `FIXED_SECTIONS` keeps them out of `config/config.yaml` and the CLI.
14. *The route never stops the old gate.* A failure of `route_locus` is a `routing` entry of `step2_warnings` and empty route fields; an unclassified label is a `routing-mapping` entry. Both stages are labelled by the web (`step2Problems.ts`).
15. *Existing tests adapted* (each states why): `test_every_step2_route_asks_the_same_gate` looks in `_predict_bgc_gated` (and requires `predict_bgc` to call it); `test_the_gate_decision_is_made_in_one_module` lets `routing_mapping.py` spell FunBGCeX's `HR-PKS` / `NR-PKS` rows beside `ontology.py` (the gate's own rule retires in T233); T227's `test_the_cores_change_no_other_field_of_the_record` and the older-report re-save test list the new route keys; `frontendGuidelines.test.mjs` anchors its "the Bypassed record is made first" scan on `_predict_bgc_gated`; `test_workflow_patterns.py` leaves `FIXED_SECTIONS` out of the three tests that tie every `TOOL_DEFAULTS` section to a config key and a flag.

**Found in the approved documents** (not changed; for the reviewer).

- The brief and the card's *Do* item 3 name `structure_source`; design §7.2 says it is not carried (item 12 above).
- The approved class table marks `OTHER` `scaffold = no`, while the approved text lists five other non-scaffold classes (item 5 above).
- The closing "Counts per canonical class" table of the mapping counts `isocyanide-nrp` once, under `ICS`, although the row maps it to two classes (`ICS`, `NRPS_LIKE`); the test counts by the first class.
- The impact appendix writes the NRP-metallophore reason as `label:NRP-metallophore` and the design as `iterative_nrps_signature:<id or label>`; the code writes `iterative_nrps_signature:label:NRP-metallophore`.
- The card asks for the mapping module's "file sha256"; the approved file is not shipped in an installed package, so the report records the sha256 of the canonical JSON of the code tables (and names the file). A reviewer can compare the module with the file with `tests/test_routing_mapping.py`.
- Nothing in the approved documents was found wrong against the 116 real BGCs: the appendix's figures were reproduced exactly.

**Not verified.** A web job and a Snakemake run end to end (both call `funsuite structure`, which auto-detects `<sample>/funbgcex`; no workflow, server or frontend component changed, so `snakefmt` and `snakemake -n` were not run); the second G5 path on a real bypassed record (no host BGC needs it); the BGC-MAP-enabled run (`--skip-bgc-map` as in the card's harness: the route does not read BGC-MAP).

## Reporting

The final report carries: the branch and the commit hash; what changed per file group; each `Verify` command and its result with counts (pre-existing failures named as such); the base-against-branch evidence this card asks for; what stayed unverified and why; the exact copy-pasteable commands to run and test the feature; the commit message as committed; and any open question of `docs/step_02_structure_routing.md` section 11 that the work touched, with what was found. Include the 116-row comparison with the impact appendix.
