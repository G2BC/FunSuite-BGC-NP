# T228 · Step 2 classifies each core, applies the gates and the roll-up, and records the structure route beside the old gate (shadow)

**Status:** todo (blocked until T226 is approved)

**Feature:** Structure routing

Structure routing phase 1b · effort L · depends on: T227 · spec: `docs/step_02_structure_routing.md` §4, §5, §6, §7

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, `docs/step_02_structure_routing.md` and the files listed under **Files**.

## Decided (the user, 2026-10-08)

**D5** (roll-up: `REVIEW` > `B_CLASS` > `B_HOMOLOGY` > `A_PARTIAL` > `A_ASSEMBLE`; `A_PARTIAL` never raises the locus; tailoring cores excluded; export the per-core routes and `mixed_locus`), **D6** (G3 failure gives `B_HOMOLOGY`, every other failure `REVIEW`), **D7** (G1 = at least 2 A-T modules, the initiation module counted; the two sources disagreeing gives `REVIEW`), **D8** (the approved mapping; a test that every rule is classified), **D9** (G3 from the approved MIBiG list; no match passes with `iterative_risk = unknown`), **D10** (CoreFinder and BGC-MAC only raise a conflict; routes come from antiSMASH, FunBGCeX and f-BGM), **D16** (G2 passes with `integrity_not_assessed` as a visible reason), **D17** (any predictor's call counts for G5). T204's rule is subsumed, but retired only in T233.

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, `docs/step_02_structure_routing.md` (the design; read the sections this card names) and the files the card lists. Do **not** read the audit report, its journals, or other task files (except a dependency card this one names, and only the section it cites).
2. Budget: one task = one branch = one commit, in its own git worktree off the branch of the card it depends on; never touch the main checkout, `~/funsuite-demo/` (read-only), `third_party/` or port 8080.
3. Rules that apply to every card: no downloads at run time; the running frontend never shows mock data; anything marked *unverified* is measured, never guessed (reproduce on the base build first); a data-contract change goes in `consolidation/models.py`, `web/src/types/bgc.ts`, `docs/data_dictionary.md` and `web/src/tests/dataIngestion.test.mjs` together, and old reports on disk must still load; `ruff check src workflow tests` stays at 0 findings. The mapping module is generated from the file the user approved in T226, not from this card.
4. Every task ends with: its `Verify` commands run and their output reported honestly; the docs the card names updated (`AGENTS.md` documentation rule); the Conventional-Commits message printed (commit only when asked); the card's `**Status:**` line set in this file (never edit `docs/remediation/README.md`: it is an index and the decisions, see its "How the board works").

## Why this card exists (state on 2026-10-08, after T225)

T227 records the evidence; nothing yet turns it into a route. This card is the routing itself, split from the user's "classes, gates, roll-up, `structure_route`, alias, engines per route" because that whole list is more than ten files: **this card computes and records the route and leaves every engine and `tractability_tier` to the old gate (shadow)**, so a reviewer can read the 116 routes in the JSON before anything acts on them; T233 then switches the engines and the alias. The expected result is the impact appendix (`docs/step_02_structure_routing_impact.md`): under the strict reading 1 `A_ASSEMBLE`, 19 `A_PARTIAL`, 13 `B_HOMOLOGY`, 24 `B_CLASS`, 25 `REVIEW` and 34 `SKIP`; the approved mapping turns its 33 provisional rows into firm ones.

## Task card

**T228 · Classify each core, evaluate G1 to G6, roll up to the locus and record `structure_route`, `route_reasons` and `mixed_locus` beside the old gate** — L · spec §4, §5, §6, §7 —

Files (10, plus one fixture file): `src/funsuite_bgc_np/routing_mapping.py` (new, from the approved mapping), `src/funsuite_bgc_np/structure_routing.py` (new, pure functions), `src/funsuite_bgc_np/defaults.py` (`TOOL_DEFAULTS["structure_routing"] = {"min_at_modules": 2, "assembly_cap": 8}`), `src/funsuite_bgc_np/consolidation/models.py` (the route block, per-core route fields, the report's `route_counts` and `routing`), `src/funsuite_bgc_np/step2_structure_predictor.py` (compute and record only), `web/src/types/bgc.ts`, `docs/data_dictionary.md`, `web/src/tests/dataIngestion.test.mjs`, `tests/test_structure_routing.py` (new), `tests/test_routing_mapping.py` (new), `tests/fixtures/routing/antismash_8.0.4_rules.txt` (new: the 103 rule names).

Do:
0. Check that T226 is `done` and T227 merged; re-verify the design's `file:line` references.
1. `routing_mapping.py`: the approved mapping as data, one entry per row id of the mapping file, with the file's sha256 recorded by `routing` in the report. `tests/test_routing_mapping.py` (unit tier): every rule of the committed antiSMASH 8.0.4 snapshot, every one of the 32 FunBGCeX labels and the 7 f-BGM families is **classified** (tailoring and no-core are classes); the module and the approved file agree row for row; an integration-tier twin compares with the installed antiSMASH rule files and FunBGCeX vocabulary and skips naming what is missing. At run time an unlisted label gives `REVIEW` with `unclassified_label:<tool>:<label>` and a `step2_warnings` entry.
2. `structure_routing.py`: per-protein class resolution (nominations, the mapping's refinements, the approved answer to Q1), the NRPS group (the approved answer to Q2), gates G1 to G6 exactly as design section 5 (G1 from both sources with `min_at_modules`; G2 `not_assessed` for NRPS, recorded `integrity` for PKS, never gating; G3 against the approved list with `is_funbgcs_accession` (`consolidation/models.py:359`), so a FunBGCs entry stored in an older report's `mibig_top_hit` is not read as a MIBiG accession; G4 from `contig_edge`; G5 any call; G6 a CoreFinder vote only), the failure-to-route table (D6), the roll-up (D5) with `mixed_locus`, tailoring cores listed and excluded, and the reason codes. Pure functions: no I/O, no engine, deterministic, idempotent.
3. Record on every prediction: `structure_route`, `route_reasons`, `mixed_locus`, `cores[]` with `canonical_class`, `structure_route`, `route_reasons`, `contributions`, `iterative_risk`, `tailoring_modelled = false`, `route_method = funsuite-heuristic:structure-routing`; on the report `route_counts` and `routing` (the sha256 of the mapping and of the list, the two parameters). `tractability_tier`, `status`, the engines and every other field stay as the old gate leaves them.
4. Property tests: no core reaches `A_ASSEMBLE` without passing G1 to G6; the same protein found by several tools yields one routed core; a core that is `REVIEW` for one reason keeps every other failing code; routing never changes `bgc_type`, boundaries or `consensus_class` (compare the three fields before and after, which replaces the card's file hash).
5. Real fixtures (trimmed, from the host's reports and from T227's fixtures): the five multi-module NRPS cases and GCF BGC_054 of the impact appendix section 5, demo BGC_009 (HR-PKS, terpene synthase, `PT (UbiA)`), `Rickiella_edulis` BGC_007 (fused PKS-NRPS) and BGC_014 (HR-PKS plus a `RiPP PP` protein). The reference card's section 10 fixtures (LovB-type HR-PKS, an NR-PKS, a 6-MSAS-type PR-PKS, a tenellin-type PKS-NRPS, an AcvA-type NRPS, an enniatin-type synthetase) are added only when their sequences and domain orders are taken from FunBGCs or MIBiG and confirmed first (design E34 to E37).
6. Docs: a new subsection of `docs/step_02_structure_prediction.md` §2 (the route, recorded beside the gate), the dictionary section, and the impact appendix's note on what changed once the mapping was approved.

Verify:

```bash
python -m pytest -m "not integration" -q tests/test_structure_routing.py tests/test_routing_mapping.py tests/test_step2.py tests/test_step2_iterative_pks.py
python -m pytest -m "not integration" -q && ruff check src workflow tests
npm --prefix web ci && npm --prefix web test
# shadow A/B on read-only copies of the four samples (scratch cwd): every field that existed before is identical; the new fields are the routes
for s in NC_007199.1 NC_007198.1; do funsuite structure "$COPY/$s" --skip-bgc-map --log-dir "$(mktemp -d)"; done   # the same for Rickiella_edulis and GCF_000585535.1
jq -S 'del(.predictions[] | .structure_route, .route_reasons, .mixed_locus, .cores) | del(.metadata.routing, .route_counts)' "$COPY/NC_007199.1/structures/step2_predictions.json"   # equal to the base build's file
jq -r '.predictions[] | [.bgc_id, .structure_route, .mixed_locus] | @tsv' "$COPY/NC_007199.1/structures/step2_predictions.json"                 # compare with the impact appendix
```

Done when: the 116 recorded routes equal the impact appendix's under the approved mapping (every difference explained in the Outcome), the old record is byte-identical apart from the new keys, the mapping test passes on a fresh checkout, and the Python and frontend gates pass.

Commit: `feat(step2): classify each core, apply the gates and the roll-up, and record the structure route beside the Tractability Gate`

## Outcome

(empty until the card is done)

## Reporting

The final report carries: the branch and the commit hash; what changed per file group; each `Verify` command and its result with counts (pre-existing failures named as such); the base-against-branch evidence this card asks for; what stayed unverified and why; the exact copy-pasteable commands to run and test the feature; the commit message as committed; and any open question of `docs/step_02_structure_routing.md` section 11 that the work touched, with what was found. Include the 116-row comparison with the impact appendix.
