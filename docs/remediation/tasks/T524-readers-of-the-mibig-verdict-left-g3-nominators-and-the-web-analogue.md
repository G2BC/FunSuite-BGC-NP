# T524 · The readers of the MIBiG verdict that T503 left: Chemical Structure's G3 nominators and the web's `mibig_analogue`

**Status:** done (branch t524-mibig-verdict-g3-and-web-analogue, this commit; Python unit tier, ruff, web tests and build, Af293 route A/B on 61 BGCs and a headless-Chrome check of the cells on two real served Af293 trees were run; see Outcome for what stayed unverified)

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

## Decided (2026-10-29, the user: option as recommended)

An ineligible MIBiG hit nominates nothing at gate G3. The route is unchanged where the hit is eligible, and a hit that records no eligibility (a report written before T479, or
one the rule could not assess) is read as it always was. **`"borderline"` is read as eligible**: it is a pass of the rule that sits exactly on the one-to-one floor
(`mibig_label.py`: "it passes, and the record says it sits on the floor"), `label_allows` returns `True` for it and `analog_hits`, `choose_analogue`, Chemical Classification's
`mibig_class_of_hit` and the web's `knownCluster()` all read it that way, so G3 asks the same function and no reader of the verdict disagrees with another. The routing record has
no rule or mapping version to move: `RoutingProvenance` holds the sha256 of the label tables and of the two G3 lists (the data, unchanged) and the two constants; a report made
before T524 and one made after differ only where an ineligible hit nominated (none on Af293), which the new `iterative_risk_unknown` sentence records.

## Outcome

**G3 (`structure_routing.py`).** `g3_nominators` matches the MIBiG accession only when `label_allows(hit)` is not `False`; a hit that is an active entry of table G3a, holds a core of the
group and is judged unable to name the BGC is *set aside* (`g3_set_aside`), and the `iterative_risk_unknown` message then says so with the rule's own reason
(`label_refusal`): "no curated iterative NRPS matches this assembly line (the MIBiG hit BGC... is a curated iterative fungal NRPS and holds ..., but it may not name this BGC
(weak_small_reference: ...), so it nominates nothing)". No new reason code, no vocabulary or policy change. FunBGCeX's Similar BGC and the metallophore label are other sources and are
not judged by the MIBiG rule. The trade-off, which the user accepted: an NRPS whose only iterative-signature evidence was an ineligible MIBiG hit now routes by its other gates
(`A_ASSEMBLE` where G1 to G6 pass) instead of `B_HOMOLOGY`.

**Af293 route A/B (61 BGCs after the split, KnownClusterBlast on MIBiG 5.0rc1 and BGC Annotate's cached rows).** `funsuite chemical-structure --skip-raichu --skip-bgc-map --skip-ripp
--no-paras` with `origin/main` code and with this branch on clones of one consolidation: the route, `mixed_locus`, `route_reasons` and `cores` of **0 of 61** BGCs differ and the counts are equal
(A_ASSEMBLE 6, A_PARTIAL 8, B_HOMOLOGY 13, B_CLASS 24, REVIEW 8, SKIP 2). Two BGCs have an ineligible active-accession hit (BGC_005 and BGC_014, BGC0002710.2, `weak_small_reference`); their
NRPS cores (AFUA_1G17200; AFUA_3G03350, AFUA_3G03420) are not among the hit's synteny genes, so the MIBiG nominator never fired for them and both are `B_HOMOLOGY` by the FunBGCs list G3b.
`tests/test_structure_routing.py` pins that on the real fixture (`af293_top_hits.json`) and adds the counterfactual: the weak sesterfisherol hit of BGC_044 given an active accession nominates
without its verdict and nominates nothing with it.

**Web.** `utils/annotationRecord.ts` `mibigAnalogue()` is the one reader of `annotation.mibig_analogue` (chosen with its source, MIBiG release, one-to-one share, same-strain flag and
alternatives; `none_eligible` with the judged counts; `not_assessed`; `not_recorded` for a summary from before T480; `null` where there is no summary or the run had no annotator). It lives
there because the T281 scan keeps `.annotation` and every summary field in that file and the T503 scan's own message says the analogue is read "through utils/annotationRecord.ts"; putting it
in `knownCluster.ts` would have made that file read `.annotation`. `utils/knownCluster.ts` stays the one place that words the consolidation's verdict and, new, `bgcKnownCluster()` joins the two
(it calls `mibigAnalogue()`, it never reads `.annotation`): a **chosen** analogue makes the BGC a curated match named by that reference, with `named` = accession, name, source (KnownClusterBlast, or
BGC Annotate's similarity to the fungal MIBiG entries) and release as the record gives it (`MIBiG 5.0rc1 (pre-release)`, `MIBiG 4.0`; never written in code, a scan fails it); the top hit stays
beside it as evidence (`otherHit`) when it is another reference; an analogue that is `none_eligible` or `not_assessed` changes no status and is added to the wording. `knownCluster()` (the top
hit's own verdict) is unchanged: the Synteny tab's figure is that hit's, so its chip and compound stay the hit's and the analogue's sentence is said beside the figure
(`MibigAnalogueNote`). `KnownClusterCell` (dashboard top hits, BGC Explorer, GCF drawer) draws the BGC's level: the status chip, the bar of the named reference's one-to-one share, a line
"accession · source · release [· same strain or species as the genome]" and "Top KnownClusterBlast hit: X · <word>" where BGC Annotate named another reference. The BGC Annotate tab has a
"MIBiG analogue" block (`MibigAnalogueBlock`). `knownClusterCounts` (the dashboard tile) counts the BGC's level. No novelty claim anywhere (a scan). Since T536 KnownClusterBlast is built from
5.0rc1 where `funsuite setup --tools kcb_mibig5` ran, so both sources are worded by the release each hit records, never by a fixed word.

**Tests.** `web/src/tests/mibigAnalogue.test.mjs` (38 tests: real records of two Af293 trees, derived records, 18 mutants of the two modules) with `mibigAnalogue.records.json` (built by
`tests/fixtures/mibig_label/build_analogue_records.py` from the served datasets); `frontendGuidelines.test.mjs` extended (the T281 scan lists `mibig_analogue`; the T503 scan gives
`annotationRecord.ts` the analogue's field names but not the top hit, pins the cell, the card block and the Synteny note, bans a written release and a novelty word in the analogue's words, with 15
new mutants); `knownCluster.test.mjs`'s count mutant follows `bgcKnownCluster`.

**Headless Chrome (real served datasets).** Two Af293 trees served by `funsuite view` from this branch's code: KnownClusterBlast on 4.0 and on 5.0rc1, BGC Annotate on the cached rows. 4.0: the
gliotoxin BGC (BGC_044a) says "Curated match", 100 %, "BGC0003307 · Fungal MIBiG entries (reference_homology) · MIBiG 5.0rc1 (pre-release) · same strain or species as the genome" and "Top
KnownClusterBlast hit: BGC0002272.2 · Weak similarity" (before: "Weak similarity", "Evidence only: BGC0002272.2"); a weak BGC (BGC_005) says "Weak similarity", "Evidence only: BGC0002710.2 · 25%" and
its title and tabs add "BGC Annotate judged 3 MIBiG references ... none may name it. 26 more entries matched too few of the cluster's genes to be judged"; BGC_047b (no hit, an entry names it) is
a curated match; BGC_045 reads "BGC0000355.5 · KnownClusterBlast · MIBiG 4.0". 5.0rc1: gliotoxin reads "BGC0003307.1 · KnownClusterBlast · MIBiG 5.0rc1 (pre-release)". 1280 and 390 px, light and
dark: no sideways scroll, no console error.

**Not verified / left.** (1) The Chrome check read the Explorer, the dashboard, the BGC Annotate and Synteny tabs and the network's drawer only through the same cell component (the drawer itself was not
opened). (2) BiG-SCAPE was skipped in the A/B (it does not enter routing). (3) The 4 BGCs of 61 (4.0) whose analogue is a fungal entry that outranks a top hit that also names the BGC (BGC_047a:
neosartoricin B at 100 % against hancockinone A at 83 %) now name the entry in the cell; that is T480's own order, shown. (4) **T572** (decision): 13 to 14 BGCs say "No reference match" and 15
"FunBGCs entry only" in the cell while BGC Annotate's `known_cluster` is `weak_similarity` (hits judged below the matched-gene floor); T524 says BGC Annotate's judgement in the wording and leaves the status.
