# T240 · Steps 3 and 4: which route reason does the record carry?

**Status:** todo (decision for the user, found in T230; no code until it is answered)

**Feature:** Structure routing

Structure routing follow-up of T230 · effort S · depends on: T230 · spec: `docs/step_02_structure_routing.md` §7.2, §7.6

## Why this card exists

T230 copies into every Step 3 and Step 4 record the **first** entry of the Step 2 record's `route_reasons` (`structure_route_reason`: `code`, `gate`, `core`, `message`, unchanged), as its card asks ("the first reason code and its message"). Step 2 lists the reasons of a locus in the order the routing produced them, and on 9 of the 116 BGCs of the author's host the first one is not why the locus has its route: it records a fact or a flag that comes before the class line.

| First reason of the Step 2 record | BGCs | Route of those BGCs |
| :-- | --: | :-- |
| `integrity_not_assessed` (G2: antiSMASH's active-site finder does not cover NRPS) | 2 | `A_ASSEMBLE` (demo BGC_008), `B_CLASS` (demo BGC_007) |
| `class_vote_conflict` (G6: a CoreFinder or BGC-MAC vote differs from the locus classes) | 6 | `B_HOMOLOGY` 2, `A_PARTIAL` 2, `REVIEW` 1, `B_CLASS` 1 |
| `tool_disagreement` | 1 | `A_PARTIAL` |
| anything else (`class_route`, `no_core_enzyme`, `lone_tailoring_prenyltransferase`, `bacterial_type_profile`, `iterative_nrps_signature:...`, `no_scaffold_forming_core`) | 107 | the route's own reason |

So the field is a true statement in every case but, for 9 BGCs, it is not the explanation a reader of a Step 3 or Step 4 table wants. Nothing is wrong with a value (what is scored and the `metadata.withheld` text do not read it); the Step 2 record's `route_reasons` always holds the full list.

## Options

1. **Keep it** (T230's reading). Simple, deterministic, documented in the dictionary and the guides.
2. **The deciding reason.** The first reason that explains the route, as `structure_routing.bypass_reason` already selects for a bypassed record: the reasons whose code only records a fact or a flag (`integrity_not_assessed`, `iterative_risk_unknown`, `tailoring_not_modelled`, `excluded_from_roll_up`, `class_vote_noted`, `tool_disagreement`, `metallophore_component`) are skipped, and a `class_route` line counts only when it ends in the locus route. It runs today on a `RoutingResult`, so this needs a pure function over the stored `route_reasons` and the route, tested against the 116 routes; whether `class_vote_conflict` (a gate-6 conflict between a vote and the locus classes, recorded beside the route) counts is part of the answer.
3. **All the codes.** A list `structure_route_reason_codes` beside the first entry (or instead of it): no choice is made, a reader sees every code; the messages stay in the Step 2 record.

Recommendation: option 2 if the Step 3 and Step 4 tables are to say why in one phrase (the web phases T231 and T236 will show a reason per route and read Step 2's `route_reasons` directly, so they do not depend on this field); otherwise option 1 and nothing to do.

## Task card (only after the answer)

Files: `src/funsuite_bgc_np/tool_scope.py` (`carried_route`), `tests/test_tool_scope.py`, `docs/data_dictionary.md` (§8.A, §9.A), the Step 3 and Step 4 guides, `web/src/types/bgc.ts` if the shape changes.

Done when: for each of the 116 BGCs the carried reason is the one the answer names, an older report still gives `null`, and the unit tier and the frontend tests pass.

Commit: `feat(steps3-4): carry the reason that decided the route`
