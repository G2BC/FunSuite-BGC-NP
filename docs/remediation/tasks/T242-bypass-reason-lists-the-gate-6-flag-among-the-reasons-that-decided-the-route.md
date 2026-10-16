# T242 · `bypass_reason` lists the gate-6 flag among the reasons that decided the route

**Status:** done (t242-bypass-reason-skips-the-locus-level-gate-6-flag, one commit on t240 `17ce081`; the user answered on 2026-10-16: option 2. Unit tier 3599 passed (T240 tip 3593, +6 new), Step 2 to 4 / routing subset in the root env with the raichu env's site-packages appended 1205, ruff 0, web 761 pass + 18 skip (no web file changed), 9 mutants of the new condition and of `deciding_reason` killed. REAL DATA on the 116 BGCs, Step 2 base (`17ce081`) against branch: exactly 3 `metadata.reason` strings differ (GCF BGC_017, BGC_028, BGC_045), nothing else in `step2_predictions.json`, `fungi_bgc_consolidated_with_structures.json`, `structure_routes.tsv`, `stachelhaus_nn_predictions.tsv` or the RAIChU drawings; Steps 3 and 4 identical to the base and to T240's own output (0 lines), so the 12 changed and 104 unchanged BGCs of T240 are as T240 left them. Not verified: the pages (no UI change), BGC-MAC, ClassyFire and Deep-PK, a Snakemake or web job end to end (no workflow, server or component changed))

**Feature:** Structure routing

Structure routing follow-up of T240 · effort XS · depends on: T240 · spec: `docs/step_02_structure_routing.md` §5.1 (G6), `docs/step_02_structure_prediction.md` §2.3

## Why this card exists

`structure_routing.bypass_reason` words `metadata.reason` of a bypassed record from "the reasons that explain the locus route" and, by its own docstring, leaves out "reasons that only record a fact or a flag". T240 lifted that selection into `explains_route` / `explaining_reasons` (output byte-identical, checked on the 116 BGCs) and found one flag it does not leave out: the gate-6 `class_vote_conflict` that Step 2 records at the locus level when no NRPS assembly line carries the gate ("a flag; the route is unchanged", design §5.1). Its code is not in `INFORMATIONAL_CODES` and it is listed on no core, so it reaches the sentence. On the author's host it does so for three bypassed BGCs of `GCF_000585535.1`:

| BGC | Route | `metadata.reason` today |
| :-- | :-- | :-- |
| BGC_017 | `REVIEW` | `CoreFinder named Polyketide, which no routed class of this locus matches (a flag; the route is unchanged); antiSMASH betalactone -> OTHER_BACTERIAL_TYPE: REVIEW` |
| BGC_028 | `B_CLASS` | `CoreFinder named Terpene, which no routed class of this locus matches (a flag; the route is unchanged); antiSMASH isocyanide-nrp, FunBGCeX ICS, FunBGCeX NRPS-like -> ICS: B_CLASS` |
| BGC_045 | `B_HOMOLOGY` | `CoreFinder named Terpene, which no routed class of this locus matches (a flag; the route is unchanged); antiSMASH T3PKS, FunBGCeX T3PKS -> PKS_T3: B_HOMOLOGY` |

(BGC_025 and BGC_050 carry the flag too but are `A_PARTIAL`, which has no bypass sentence; BGC_038 is worded by the iterative-PKS evidence.) The first clause explains no route, and the web's bypass notice shows the sentence "as recorded". Steps 3 and 4 do not carry it since T240 (`deciding_reason` skips a locus-level `class_vote_conflict`); only this sentence does.

## Options

1. **Leave it.** The sentence is true (it is the flag's own message) and merely says more than the route needs.
2. **Skip the locus-level flag in `explaining_reasons`**, the one place both readers share: a `class_vote_conflict` counts only when a core lists it (the gate that made an assembly line `REVIEW`). One condition plus a test; `deciding_reason`'s own skip then goes away. After a Step 2 rerun the three sentences above lose their first clause; nothing else changes (the Step 2 report differs in 3 `metadata.reason` strings). The web's quoted bypass sentences (`DOCUMENTED_BYPASS_REASONS`) are about the iterative-PKS and terpene/indole/alkaloid classes and are not touched.

Recommendation: option 2.

## Task card (only after the answer)

Files: `src/funsuite_bgc_np/structure_routing.py` (`explaining_reasons`, `deciding_reason`), `tests/test_structure_routing.py`, `docs/step_02_structure_prediction.md` (the sentence rule of §2.3 if it names the flag), `docs/data_dictionary.md` §7.P.

Done when: the three records above no longer start with the flag and every other `metadata.reason` of the 116 is unchanged (Step 2 A/B on the four read-only copies).

Commit: `fix(step2): leave the gate-6 flag out of the bypass sentence`

## Outcome

Done on 2026-10-16, one commit on `t242-bypass-reason-skips-the-locus-level-gate-6-flag` (base `t240-steps-3-and-4-carry-the-deciding-route-reason`, `17ce081`). The user answered the card on 2026-10-16 ("follow recommendation"): **option 2**.

**What changed.**
- `structure_routing.py`: one condition in `explaining_reasons`, the list `bypass_reason` joins and `deciding_reason` takes the first of. A locus-level reason (one no core lists) is kept only if it is not a `class_vote_conflict` and `explains_route` says so; the reasons of the cores are read as before, so a `class_vote_conflict` that a core lists (the gate that made an NRPS assembly line `REVIEW`) still explains the route and still opens the sentence. `deciding_reason`'s own skip of the flag went away (it is the first entry of `explaining_reasons`, or the first listed reason when nothing explains the route), with its docstring and those of `explains_route`, `explaining_reasons` and `bypass_reason`. A record that lists no cores reads every conflict as the flag, as before, so no reason is invented.
- Tests: `tests/test_structure_routing.py` (+6: no `explaining_reasons` / `bypass_reason` of a real fixture case carries the flag (GCF BGC_028 is the one flagged locus the committed fixtures hold; the other five of the host are in the stored records of `tests/test_tool_scope.py`, which only `deciding_reason` reads); the sentence of a `B_HOMOLOGY`, `B_CLASS` and `REVIEW` (bacterial-type profile) locus beside the flag is its class line alone; a vote that failed the assembly line stays in the sentence; the flag is read by where it stands and not by its words (a locus-level conflict with no "flag" in its message is left out, a core-listed one with those words is kept); `test_bypass_reason_is_the_messages_of_the_same_explaining_reasons` no longer needs its exception for the flag). The T240 oracle of `tests/test_tool_scope.py` (19 stored records) is unchanged and still passes: the 12 BGCs that T240 moved and the 104 it did not give the same reason.
- Docs: `docs/step_02_structure_prediction.md` §2.3 (the `reason` row names what is left out, the flag since T242, and what stays), `docs/data_dictionary.md` (the `metadata` row of the Step 2 record, the `class_vote_conflict` row of §7.P, and the place of the rule in `structure_route_reason`), `docs/step_02_structure_routing_impact.md` (the open finding of section 16 is closed; new section 17 with the before and after of the 116 BGCs), and the pointer in the T240 Outcome. The web quotes neither the sentences nor the clause (`DOCUMENTED_BYPASS_REASONS` is about the iterative-PKS and terpene / indole / alkaloid classes), so no web file changed.

**Before and after on the 116 BGCs** (Step 2 with `17ce081` and the branch on two clones of the same read-only inputs, `funsuite structure --skip-bgc-map` in `funsuite-raichu`; Steps 3 and 4 in the root env; `jq -S`, `created_at` and the run's directory removed):

| BGC | Route | `metadata.reason` before | after |
| :-- | :-- | :-- | :-- |
| GCF BGC_017 | `REVIEW` | `CoreFinder named Polyketide, which no routed class of this locus matches (a flag; the route is unchanged); antiSMASH betalactone -> OTHER_BACTERIAL_TYPE: REVIEW` | `antiSMASH betalactone -> OTHER_BACTERIAL_TYPE: REVIEW` |
| GCF BGC_028 | `B_CLASS` | `CoreFinder named Terpene, which no routed class of this locus matches (a flag; the route is unchanged); antiSMASH isocyanide-nrp, FunBGCeX ICS, FunBGCeX NRPS-like -> ICS: B_CLASS` | `antiSMASH isocyanide-nrp, FunBGCeX ICS, FunBGCeX NRPS-like -> ICS: B_CLASS` |
| GCF BGC_045 | `B_HOMOLOGY` | `CoreFinder named Terpene, which no routed class of this locus matches (a flag; the route is unchanged); antiSMASH T3PKS, FunBGCeX T3PKS -> PKS_T3: B_HOMOLOGY` | `antiSMASH T3PKS, FunBGCeX T3PKS -> PKS_T3: B_HOMOLOGY` |

Those are the only differences of the Step 2 report (3 lines in `step2_predictions.json`, the same 3 in `fungi_bgc_consolidated_with_structures.json`); `structure_routes.tsv`, `stachelhaus_nn_predictions.tsv` and the RAIChU drawings are identical (the drawing of demo BGC_008 differs from run to run by matplotlib's date and random clip-path ids, also between two runs of the same build). BGC_025 and BGC_050 (`A_PARTIAL`, no bypass sentence) and BGC_038 (worded by the iterative-PKS evidence) carry the flag in `route_reasons` and are unchanged, as the card said. Steps 3 and 4: 0 lines differ from the base and from T240's own output on all four samples.

**Mutants** (`tests/test_structure_routing.py`, `tests/test_tool_scope.py`, `tests/test_step2_route_engines.py`): the condition removed, inverted, read from the message words instead of from where the reason stands, applied to a core-listed conflict, applied only when the record lists no cores or only when it lists some, and `deciding_reason` taking the last entry, no fallback or the first listed reason, 9 of 9 killed (each by 2 to 34 tests of the three files; the six that touch the condition each also fail at least one of the new tests, the three on `deciding_reason` are killed by T240's tests).

**Not verified.** The pages (no UI change), BGC-MAC, ClassyFire and Deep-PK, a Snakemake or web job end to end, and a Step 2 run with live MASPR (the oracle runs use the antiSMASH calls only, as in T240).
