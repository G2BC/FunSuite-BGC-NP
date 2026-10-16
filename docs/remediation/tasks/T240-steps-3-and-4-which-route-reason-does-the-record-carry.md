# T240 · Steps 3 and 4: which route reason does the record carry?

**Status:** done (t240-steps-3-and-4-carry-the-deciding-route-reason, one commit on t235 `8cc7582`; the user answered on 2026-10-16: option 2, the deciding reason. Unit tier 3593 passed (base 3488, +105 new), Step 2 to 4 tests with raichu site-packages 1125, ruff 0, web 761 pass + 18 skip and the build (a comment of `bgc.ts` only), 13/13 mutants of the new logic killed. REAL DATA on the 116 BGCs: Step 2 byte-identical to the base, Steps 3 and 4 identical but for `structure_route_reason`, 12 of 116 differ from the first entry (the card's 9 and 3 mixed loci), the other 104 keep it, Step 3 and Step 4 agree on every BGC, 115 older records give `null`. Not verified: the pages (no UI change), BGC-MAC, ClassyFire and Deep-PK, a Snakemake or web job end to end (no workflow, server or component changed))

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

## Outcome

Done on 2026-10-16, one commit on `t240-steps-3-and-4-carry-the-deciding-route-reason` (base `t235-cli-snakemake-and-web-runner-carry-the-structure-route`, `8cc7582`). The user answered the card on 2026-10-16: **option 2, the deciding reason**. Backend and docs; `web/src/types/bgc.ts` changed in one comment only (the shape of `structure_route_reason` is the same: `code`, `gate`, `core`, `message`).

**What changed.**
- `structure_routing.py`: the selection `bypass_reason` made inline is now three pure functions, so there is one definition. `explains_route(reason, route)` (a code that only records a fact or a flag, `INFORMATIONAL_CODES`, explains nothing; a `class_route` line explains the route only when it ends in it), `explaining_reasons(route, route_reasons, cores)` (the locus-level reasons first, then those of the cores whose own route is the locus route and that were not excluded from the roll-up; `cores` are `CoreRoute(route, reasons)` tuples) and `deciding_reason(route, route_reasons, cores=())` (the first of those; a `class_vote_conflict` counts only when a core lists it; the first listed reason when nothing explains the route; `None` only for an empty list). `bypass_reason` calls `explaining_reasons` and joins the messages as before: **a faithful refactor** (Step 2 report byte-identical to the base on the 116 BGCs, and every existing test passes unchanged).
- `tool_scope.py`: `carried_route` takes the Step 2 record's `structure_route_reason` as it is (a Step 3 record) and otherwise `deciding_reason_of(record, route)`, which reads the stored `route_reasons` and, when the record lists them, its `cores` (route and reasons). Entries that are not reasons are skipped, not raised. `RouteCarry.reason`'s comment and the docstrings of `models.py`, `step3_chemical_classifier.py` and `step4_bioactivity_properties.py` say "the reason that decided the route".
- Tests: `tests/test_tool_scope.py` (the committed oracle: 19 hand-built stored records with the real reasons, cores and messages of the host, trimmed: the nine BGCs of the card's table, the three mixed loci, seven patterns of the other 104; plus the fallbacks, an older record, malformed entries and a record with no `cores`), `tests/test_structure_routing.py` (the 21 real cases of `tests/fixtures/routing/routing_cases.json`: the deciding reason, equal through the stored-record path; `bypass_reason` equal to the join of `explaining_reasons`; the gate-6 conflict as the cause and as the flag; a signature of a lower-route core), `tests/test_step3.py` and `tests/test_step4.py` (the two-reason helper now expects the class line, one mixed-locus record each). No unit test reads a host file.
- Docs: `docs/data_dictionary.md` §8.A and §9.A (the rule, the cases, the fallback, what an older report holds), the Step 3 guide §2.4d and the Step 4 guide, `docs/step_02_structure_routing.md` (status paragraph, §7.6, the T230 row, the ids), the impact appendix (section 14's last sentence and the new section 16 with the table below), `README.md` and a pointer in the T230 card.

**The reading of `class_vote_conflict`, from the data and the design (gate 6, §5.1 and §5.3).** The code is written in two places. In an NRPS assembly line it is a gate failure that makes the line `REVIEW`: it is appended to the cores' own reasons, and on any other route it is only a flag. Where no NRPS line carries the gate it is a flag recorded at the locus level ("a flag; the route is unchanged"). All 6 of the host are the flag (`B_HOMOLOGY` 2, `A_PARTIAL` 2, `B_CLASS` 1, `REVIEW` 1): the class decided each of those routes, and on GCF BGC_017 (`REVIEW`) the bacterial-type profile of its two cores did (counting a conflict on a `REVIEW` route as deciding would have been wrong exactly there; the host has no locus where the gate is the cause, "no `A_ASSEMBLE` candidate has a conflict"). So a conflict decides only when a core lists it, which is the same distinction `bypass_reason` makes by `on_cores`; a record that lists no cores reads every conflict as the flag, so nothing is invented. A unit test builds the gate case with `route_locus` (an NRPS line with a Terpene vote is `REVIEW` and the conflict decides).

**Before and after on the 116 BGCs** (Step 2 of the T235 build once, Steps 3 and 4 with the base build and the branch on the same report; full table in the impact appendix, section 16):

| BGC | Route | T230 (first entry) | T240 |
| :-- | :-- | :-- | :-- |
| demo BGC_007 | `B_CLASS` | `integrity_not_assessed` | `class_route` `AFUA_6G09770` (terpene synthase) |
| demo BGC_008 | `A_ASSEMBLE` | `integrity_not_assessed` | `class_route` `AFUA_6G12050` |
| GCF BGC_017 | `REVIEW` | `class_vote_conflict` | `bacterial_type_profile` `A1O5_02061` |
| GCF BGC_025 | `A_PARTIAL` | `class_vote_conflict` | `class_route` `A1O5_04348` |
| GCF BGC_028 | `B_CLASS` | `class_vote_conflict` | `class_route` `A1O5_05364` (`ICS: B_CLASS`) |
| GCF BGC_038 | `B_HOMOLOGY` | `class_vote_conflict` | `class_route` `A1O5_08091` |
| GCF BGC_045 | `B_HOMOLOGY` | `class_vote_conflict` | `class_route` `A1O5_09430` |
| GCF BGC_050 | `A_PARTIAL` | `class_vote_conflict` | `class_route` `A1O5_11679` |
| GCF BGC_054 | `A_PARTIAL` | `tool_disagreement` | `class_route` `A1O5_11141` |
| demo BGC_009 | `B_CLASS` | `class_route` `AFUA_6G13930` (HR-PKS, `B_HOMOLOGY`) | `class_route` `AFUA_6G13950` (terpene synthase) |
| Rickiella BGC_014 | `B_HOMOLOGY` | `class_route` `RICKED_003351` (RiPP, `A_PARTIAL`) | `class_route` `RICKED_003353` (HR-PKS) |
| GCF BGC_014 | `B_CLASS` | `class_route` `A1O5_01363` (NR-PKS, `B_HOMOLOGY`) | `class_route` `A1O5_01371` (terpene synthase) |

**Where the card's count and the rule part: 12 change, not 9.** The card's table counted by the first reason's code and put the other 107 BGCs under "the route's own reason". Under the rule it states ("a `class_route` line counts only when it ends in the locus route", exactly what `bypass_reason` reads) three of those 107 are mixed loci whose first `class_route` line is a lower-route core's (an HR-PKS before a terpene synthase in a `B_CLASS` locus, a RiPP precursor before an HR-PKS, an NR-PKS before a terpene synthase): such a line explains its core, not the locus, so the carried reason moves to the line that ends in the locus route. The other 104 keep their first entry, unchanged. If the user prefers the 9 only, the change is to stop applying the suffix test to a line that is not first; it was not done because it would carry a line that says `B_HOMOLOGY` on a `B_CLASS` record, the same defect the card describes for the other 9.

**What a Step 4 run on an old Step 3 report does.** A Step 3 report written by the T230 build holds the first entry in `structure_route_reason`, and Step 4 copies the field of a Step 3 record as it finds it (as before); rerun `funsuite classify` to get the new one. A Step 2 report written before T228 holds no reason: `null`, as before (115 records of the stored reports checked).

**Not done, and one finding.** `bypass_reason` still lists the gate-6 flag in its sentence for GCF BGC_017, BGC_028 and BGC_045 (its output was kept byte-identical on purpose): card T242, since done on `t242-bypass-reason-skips-the-locus-level-gate-6-flag` (option 2, answered 2026-10-16: the sentence leaves the flag out; Steps 3 and 4 unchanged). Not verified: the pages (no UI change), BGC-MAC, ClassyFire and Deep-PK, a Snakemake or web job end to end.

**To see it.** On a Step 2 report written by this build (the stored reports of the host predate the route; `funsuite structure` on a scratch copy writes one):

```bash
cd /Users/alexandre/Documents/work/dev/FunSuite-BGC-NP   # on branch t240-steps-3-and-4-carry-the-deciding-route-reason
SCR=$(mktemp -d) && mkdir "$SCR/GCF_000585535.1"
for d in consolidated antismash funbgcex; do cp -Rc results/GCF_000585535.1/$d "$SCR/GCF_000585535.1/$d"; done
~/miniforge3/envs/funsuite-raichu/bin/funsuite structure "$SCR/GCF_000585535.1" --skip-bgc-map --log-dir "$SCR/logs"
funsuite classify -i "$SCR/GCF_000585535.1/structures/step2_predictions.json" -o "$SCR/step3.json" --skip-bgc-mac --skip-npclassifier --skip-classyfire --log-dir "$SCR/logs"
funsuite bioactivity -i "$SCR/step3.json" -o "$SCR/step4.json" --skip-admet-ai --log-dir "$SCR/logs"
jq -r '.classifications[] | select(.bgc_id | test("BGC_(014|017|025|028|038|045|050|054)_")) | [.bgc_id, .structure_route, .structure_route_reason.code, (.structure_route_reason.core // "-")] | @tsv' "$SCR/step3.json"
jq -r '.predictions[] | select(.bgc_id | test("BGC_(014|017|025|028|038|045|050|054)_")) | [.bgc_id, .structure_route, .structure_route_reason.code] | @tsv' "$SCR/step4.json"
```

The demo (`BGC_007`, `BGC_008`, `BGC_009`) is the same with `~/funsuite-demo/results-full/NC_007199.1` (also copy `corefinder`) and `BGC_00[789]_`.
