# T242 · `bypass_reason` lists the gate-6 flag among the reasons that decided the route

**Status:** todo (small fix, found in T240; it changes a sentence of the Step 2 output, so it waits for the user's go)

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
