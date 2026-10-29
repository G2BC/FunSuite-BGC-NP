# T524 · The readers of the MIBiG verdict that T503 left: Chemical Structure's G3 nominators and the web's `mibig_analogue`

**Status:** todo

**Feature:** Chemical Structure routing · web · split from T503

Python + web · effort S to M · depends on: T503 · related: T444, T439, T480

This file is self-contained. Board protocol as for every card (one task = one branch = one commit in its own worktree; no download at run
time; every number lives in `TOOL_DEFAULTS`).

## Why this card exists

T503 (board decision 61) made the 0.20 query-coverage floor of the MIBiG label rule read the core extent, gave Chemical Classification no class from a
hit that may not name its BGC, and put the web's reading of a hit's verdict in one place (`web/src/utils/knownCluster.ts`). Two readers were left:

1. **Chemical Structure's G3 nominators** (`structure_routing.g3_nominators`) still read the top hit's **accession** (and its `synteny_genes`) whatever
   the hit's `label_eligible`: a weak hit (`known_cluster` `weak_similarity`) can nominate a core as an iterative-NRPS signature (gate G3) although
   it names nothing. T479 and T503 left it because no route changed on Af293 (0 of 61 under either floor). Decision to take: should an ineligible
   hit nominate? (Recommendation: no, with the route unchanged where the hit is eligible; a hit that records no eligibility is read as it always was.)
2. **The web does not read BGC Annotate's `mibig_analogue`** (T480: the analogue across KnownClusterBlast on MIBiG 4.0 and the fungal entries of
   MIBiG 5.0rc1; `ConsolidatedBGC.annotation.mibig_analogue`, typed in `bgc.ts`). The MIBiG cells draw the consolidation's verdict on the top hit
   only, so a BGC whose analogue is a MIBiG 5 entry (gliotoxin's BGC0003307, nidulanin A in BGC_002b before T503) says "weak similarity" or
   "no reference match" in the cell while its summary names an analogue. One reader, `utils/annotationRecord.ts` (the T281 pattern), a status that
   says which source named it and the release (MIBiG 5.0rc1 is a pre-release), `frontendGuidelines.test.mjs` extended, a headless-Chrome check.

## Task

1. G3: decide and apply (item 1), with a test on Af293's real hits and the routes before and after.
2. The web: item 2, in the Explorer, the dashboard's top-hits table and the BGC's BGC Annotate tab.
3. Docs: `docs/chemical_structure_routing.md` §3.5, `docs/data_dictionary.md` §5 and §8, `docs/bgc_annotate.md` §13.9.

## Acceptance

- No hit that names nothing nominates a core in G3 (if decided so), the routes of the 61 Af293 BGCs are the same or the difference is listed.
- No view says "weak similarity" or "no reference match" for a BGC whose BGC Annotate summary names an analogue without saying so.
