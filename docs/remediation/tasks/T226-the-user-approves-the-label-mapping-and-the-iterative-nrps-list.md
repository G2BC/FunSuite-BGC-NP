# T226 · Approval gate: the user approves the label mapping and the iterative-NRPS list before any structure-routing code

**Status:** done (approved by the user on 2026-10-08: all 29 recommendations; docs-structure-routing-approved)

**Feature:** Structure routing

Structure routing, approval gate · effort S · depends on: `docs-structure-routing-design` and `docs-structure-routing-mapping` merged (both are in `origin/main`: PR #192 and PR #193) · spec: `docs/step_02_structure_routing.md` §4.4, §5.1 (G3), §11

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, `docs/step_02_structure_routing.md` and the files listed under **Files**.

## Decided (the user, 2026-10-08)

- **D8.** The label table is completed (all 97 active antiSMASH rules, the 32 FunBGCeX labels, f-BGM's 7 families) and **the user approves the mapping before any code**. A test requires every rule to be *classified*; it replaces the reference card's "fail the build on any rule missing".
- **D9.** G3 is a curated list of MIBiG accessions of iterative fungal NRPS (enniatin, beauvericin, bassianolide, ferricrocin-type, ...), every accession verified from the literature and **shown to the user for approval**, matched against the cluster's MIBiG top hit; no match passes the gate with `iterative_risk = 'unknown'`.

### D18: the 29 answers (the user, 2026-10-08: "Approve all 29 recommendations")

Each answer is the recommendation of its question. `M-Qnn` is a question of section (h) of `docs/step_02_structure_routing_mapping.md`, `D-Qn` one of section 11 of `docs/step_02_structure_routing.md` (items 3, 4, 5, 7, 8, 9 and 10 answer design questions; M-Q21 is item 11 and M-Q22 is item 2). The earlier decisions D1 to D17 stand.

| # | Question in one line | Answer (2026-10-08) | Mapping / design question | Where it lands |
| --: | :-- | :-- | :-- | :-- |
| 1 | Is a core named by only one routing tool routed? | Yes: a core named by ANY of antiSMASH, FunBGCeX, f-BGM is routed; another tool's silence is not a conflict | M-Q01 | mapping DP-02, DP-07; design 4.1, 4.5; T228 (class resolution) |
| 2 | Same gene called NRPS by one tool and NRPS-like by another? | The domain order decides; REVIEW only when there is none (flag `tool_disagreement`) | M-Q22, D-Q1 | mapping DP-05; design 4.5; T227 (domain order harvested), T228 |
| 3 | Are the NRPS proteins of one locus one assembly line for G1? | Yes, all NRPS proteins of a locus are one group and their modules are summed | D-Q2 | design 5.1 (G1); T227 (per-protein counts), T228 |
| 4 | G4 for an NRPS group with no antiSMASH region? | REVIEW (`no_antismash_region`) | D-Q4 | design 5.1 (G4); T227 (`region_file: null`), T228 |
| 5 | RAIChU in a mixed locus? | RAIChU runs only when the LOCUS route is `A_ASSEMBLE` | D-Q5 | design 3.2, 6; T233 (engines), T236 (display) |
| 6 | G3 and another gate fail together? | G3 decides: `B_HOMOLOGY`, the other codes are recorded | M-Q04, D-Q10 | design 5.3; T228, T236 |
| 7 | A label that is not in the table at run time? | REVIEW plus a `step2_warnings` entry, and a failing unit test against the pinned antiSMASH snapshot | D-Q7 | design 4.4; T228 (`tests/test_routing_mapping.py`) |
| 8 | `min_at_modules` and `assembly_cap`? | `TOOL_DEFAULTS` constants (2 and 8), no CLI option, recorded in `metadata.parameters` | D-Q9 | design 7.1; T228 (defaults), T234 (cap), T235 (job parameters) |
| 9 | How long is the alias `tractability_tier` kept? | Until the next minor version (the repository is 0.1.0, no tag) | D-Q8 | design 7.3; T233 (derived alias), T231 (fallback for older reports), a later card removes it |
| 10 | One big T228 or the split? | The split stays: T228 = shadow phase (route computed and recorded beside the old gate), T233 = engine flip | phases | design 8; T228, T233 |
| 11 | Does icsbgc nominate an ICS core? | No (D10 holds: the routing tools are antiSMASH, FunBGCeX and f-BGM); demo NC_007198.1 BGC_001 becomes SKIP | M-Q21, D-Q3 | mapping SG-06, SK-01; design 4.2; T227 and T228 (icsbgc not read) |
| 12 | How is the G3 match made on the MIBiG hit? | The routed core's OWN locus tag in the hit's `synteny_genes`, accession compared without the `.N` suffix, no cluster-similarity threshold (the search's own floor, identity > 45 and query coverage > 40, stays) | M-Q05 | mapping MP-1 to MP-4; design 5.1 (G3); T228 |
| 13 | Is the antiSMASH `NRP-metallophore` label an iterative nominator? | Yes: on a fungal NRPS it fails G3 by label | M-Q03 | mapping AS-022, MP-7; T228 |
| 14 | Also match FunBGCeX "Similar BGC"? | Yes, against a second curated list of FunBGCs ids (table G3b; FBGC00372, SidA only, is not in it) | M-Q06 | mapping MP-6, FBGC-01 to FBGC-11; T228 (data file), T229 (analog hit) |
| 15 | Include the "proposed" entries? | Yes: IT-05, IT-06, IT-07 are in the G3 list | M-Q07 | mapping IT-05 to IT-07; T228 (data file) |
| 16 | Only accessions present in the shipped KnownClusterBlast 4.0 database? | Yes, a test enforces it; BGC0002884, BGC0003130, BGC0003047 stay in the data file as inactive | M-Q08 | mapping MP-8, IT-08 to IT-10; T228 (unit test against `clusters.txt`) |
| 17 | The two "ferrichrome" patent entries? | Excluded: BGC0000900 and BGC0000901 | M-Q09 | mapping IT-11, IT-12; T228 |
| 18 | DMATS: scaffold or tailoring core? | A tailoring core, excluded from the roll-up when another scaffold-forming core exists; a DMATS-only locus is B_CLASS | M-Q02 | mapping AS-078, FB-23, SF-06; design 4.6, 6; T228 |
| 19 | Bacterial-type rules that fire in a fungal genome? | REVIEW (65 rules; `betalactone` alone decides GCF BGC_015, 017, 031, 033) | M-Q10 | mapping CC-04, CC-12, CC-18, CC-23; T228 |
| 20 | A locus whose only core is a prenyl diphosphate synthase? | SKIP (antiSMASH `terpene-precursor`, FunBGCeX `PPPS`, f-BGM `PPPS`) | M-Q11 | mapping AS-027, FB-25, FG-07; design 4.6; T228 |
| 21 | A locus whose only core is a tailoring prenyltransferase? | REVIEW (FunBGCeX `PT (UbiA)`, `PT (PaxC)`, `PT (CosA)`; f-BGM `PT`) | M-Q12 | mapping FB-21, FB-22, FB-24, FG-04; design 4.6; T228 |
| 22 | Cyclodipeptide synthases? | Add the class `CDPS` (antiSMASH `CDPS`, `fungal_CDPS`, `RCDPS`; FunBGCeX `RCDPS`): B_CLASS | M-Q13 | mapping CC-20, AS-016 to AS-018, FB-27; T228 |
| 23 | PEP mutases? | Add the class `PHOSPHONATE` (antiSMASH `phosphonate`, `phosphonate-like`; FunBGCeX `PEPM`): B_CLASS | M-Q14 | mapping CC-21, AS-086, AS-101, FB-29; T228 |
| 24 | Poly-amino-acid polymerases? | NAPAA and ePLS are `NRPS_ITERATIVE`: B_HOMOLOGY (analog: the epsilon-poly-L-lysine entry BGC0002174) | M-Q15 | mapping CC-02, AS-020, FB-32; T228, T229 |
| 25 | Rules whose own paper is about fungi? | Add the class `OTHER_FUNGAL_REPORTED` (`nitropropanoic_acid`, `cytokinin`): B_CLASS | M-Q16 | mapping CC-22, AS-073, AS-094; T228 |
| 26 | The five loose-only rules? | `fatty_acid`, `lysine`, `quinone_isoprenoid_chain`, `halogenated`, `saccharide` are SKIP | M-Q17 | mapping CC-24, AS-025, AS-028, AS-030, AS-102, AS-103; T228 |
| 27 | antiSMASH `RiPP-like`? | `RIPP_BACTERIAL_TYPE`: REVIEW | M-Q18 | mapping AS-061; T228 |
| 28 | A fungal RiPP without a precursor ORF? | A_PARTIAL needs a precursor ORF; otherwise REVIEW | M-Q19 | mapping CC-17, AS-057, AS-063; T228, T233 |
| 29 | antiSMASH `PKS-like`? | `PKS_BACTERIAL_TYPE`: REVIEW | M-Q20 | mapping CC-12, AS-013, NM-1; T228 |

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, `docs/step_02_structure_routing.md` (the design; read the sections this card names) and the files the card lists. Do **not** read the audit report, its journals, or other task files (except a dependency card this one names, and only the section it cites).
2. Budget: one task = one branch = one commit, in its own git worktree off the branch of the card it depends on; never touch the main checkout, `~/funsuite-demo/` (read-only), `third_party/` or port 8080.
3. Rules that apply to every card: no downloads at run time; the running frontend never shows mock data; anything marked *unverified* is measured, never guessed (reproduce on the base build first); a data-contract change goes in `consolidation/models.py`, `web/src/types/bgc.ts`, `docs/data_dictionary.md` and `web/src/tests/dataIngestion.test.mjs` together, and old reports on disk must still load; `ruff check src workflow tests` stays at 0 findings. This card changes no code.
4. Every task ends with: its `Verify` commands run and their output reported honestly; the docs the card names updated (`AGENTS.md` documentation rule); the Conventional-Commits message printed (commit only when asked); the card's `**Status:**` line set in this file (never edit `docs/remediation/README.md`: it is an index and the decisions, see its "How the board works").

## Why this card exists (state on 2026-10-08, after T225)

The design (`docs/step_02_structure_routing.md`) fixes what the user decided and leaves two inputs to the user's approval, because every route of the feature is only as good as the table that classifies a label and the list that recognises an iterative NRPS:

- **The mapping** (`docs/step_02_structure_routing_mapping.md`, written on the branch `docs-structure-routing-mapping`): one row per antiSMASH 8.0.4 rule (103, of which 97 are active by default), per FunBGCeX label (32) and per f-BGM family (7). Without it a core with a label the reference card does not name is `REVIEW`: on the 116 BGCs of the author's host that is 33 BGCs whose route is **provisional**, 24 of them `REVIEW` in the strict reading (impact appendix, section 7), among the causes `PT (UbiA)` (7 BGCs), `PPPS` with `terpene-precursor` (5), `betalactone` (4), `PKS-like` (2) and `NRP-metallophore` (2).
- **The G3 list**: the impact appendix shows that three of the five multi-module NRPS loci are siderophore-like by their FunBGCs hit (FBGC00372, FBGC00374: "triacetylfusarinine C/hydroxyferricrocin") and that G3 as decided cannot see them (question Q6).

Ten open questions (design section 11, Q1 to Q10) are not settled by the 17 decisions; each has a proposal that the impact appendix already used.

## Task card

**T226 · The user approves the label mapping and the G3 accession list (docs/step_02_structure_routing_mapping.md) before phase 1 code** — S · spec §4.4, §5.1, §11 —

Files: `docs/step_02_structure_routing_mapping.md` (the approved tables and the approved list), `docs/step_02_structure_routing.md` (section 11: an answer for each question; sections 4.3 and 5.1 only if an answer changes them), this card file.

Do:
1. Start the worktree from `docs-structure-routing-design` (the design, the cards, the impact appendix) with `docs-structure-routing-mapping` (the mapping and the G3 list) merged in, or from `origin/main` once both are merged. Both branches are documentation only.
2. The user reads the mapping's numbered "Questions for you", the G3 list (each accession with its citation and its verified-or-proposed mark; GliP must not be on it, design E35) and design section 11 (Q1 to Q10), and answers. Do not decide for the user: a question left unanswered stays open and is written as open.
3. Record the answers: in the mapping file, the approved class of every row (changed rows edited, removed accessions removed, each remaining accession marked approved); in design section 11, an `Answer` column with the user's words and the date. If an answer changes a decision's reading (for example Q3: SMIPS anchors count), edit the sections it touches and the impact appendix's note on it, and say so in the Outcome.
4. Write the card's `## Outcome`: what was approved, what changed, which questions stay open, and which code cards the answers change (for example Q2 changes T228's grouping rule).
5. The code cards T227 to T231 and T233 to T236 change from the blocked status to `todo (ready ...)` in the approval commit, each stating its place in the merge order; T232 stays `todo (later: only after the user's go)`. Their step 0 checks that this card is `done`.

Verify:

```bash
grep -H -m1 '^\*\*Status:\*\*' docs/remediation/tasks/T226*.md        # done, with the date of the approval
grep -c '^| AS-' docs/step_02_structure_routing_mapping.md           # 103 antiSMASH rules
grep -c '^| FB-' docs/step_02_structure_routing_mapping.md           # 32 FunBGCeX labels
grep -c '^| FG-' docs/step_02_structure_routing_mapping.md           # 8 f-BGM rows (7 families + Other)
grep -c '^| .*DECIDED 2026-10-08' docs/step_02_structure_routing_mapping.md   # 128: one per row that needed a decision
grep -c 'YES: Q' docs/step_02_structure_routing_mapping.md           # 0: no undecided row
git diff --stat origin/main | tail -1                                # documentation only
python -m pytest -m "not integration" -q                             # some tests scan the guide and the dictionary
npm --prefix web ci && npm --prefix web test
```

Done when: the user has answered the mapping's questions and the G3 list, every row of the mapping has an approved class (or is listed as open), design section 11 carries an answer or an explicit "open" for Q1 to Q10, and the Outcome names what T227 and T228 must read.

Commit: `docs(structure-routing): record the user's approval of the label mapping and the iterative-NRPS list`

## Outcome

**Approved on 2026-10-08** by the user: "Approve all 29 recommendations". Nothing stays open: the 22 questions of the mapping (section (h)) and the 10 questions of the design (section 11) are answered, and the answers are the 29 items of the table under **Decided**.

**What changed (documentation only; no code, no test, no schema).**

- `docs/step_02_structure_routing_mapping.md`: marked **approved and authoritative** for the canonical class names (CC-01 to CC-26, the 9 added classes included) and the route of every class; all 128 rows whose `Decision needed?` cell was `YES` now read `DECIDED 2026-10-08: <answer> (Qnn, item N)`; the G3 lists carry their status (IT-01 to IT-07 ACTIVE, IT-08 to IT-10 INACTIVE, IT-11 and IT-12 EXCLUDED, IT-13 and IT-14 not in G3a, FBGC-01 to FBGC-11 ACTIVE in G3b except FBGC-08); the matching procedure MP-1 to MP-8 is approved; section (h) is marked ANSWERED; row ids are unchanged.
- `docs/step_02_structure_routing.md`: decision block D18 (section 2.2); section 11 answered; the working class names reconciled with the mapping (4.3); icsbgc is not a routing source (4.2); G3, G4 and the failure-to-route table follow items 4, 6 and 12 to 17 (5.1, 5.3); non-scaffold classes (4.6, 6); alias lifetime = the next minor version (7.3); the T228/T233 split confirmed (8); section 10 holds the final numbers.
- `docs/step_02_structure_routing_impact.md`: recomputed under the approved mapping (no strict and lenient readings). Final routes of the 116 BGCs: `A_ASSEMBLE` 1, `A_PARTIAL` 20, `B_HOMOLOGY` 18, `B_CLASS` 27, `REVIEW` 10, `SKIP` 40; 6 mixed loci; the derived Tier A falls from 35 to 21 (14 leave, none enters); 1 of the 33 stored SMILES stays (demo BGC_008, a flagged fragment) and 32 go; the only genuine `A_ASSEMBLE` is demo BGC_008, GCF BGC_052 is caught by the FunBGCs list and Rickiella BGC_027 and GCF BGC_019 by the `NRP-metallophore` label.
- Cards T227 to T231 and T233 to T236: `todo (ready ...)` with their place in the merge order, the items they implement and the real-data A/B they must run; T232 stays `todo (later)`. `docs/remediation/BACKLOG.md`: the Structure routing section marked ready.

**What changed in the readings of the design.** Two answers differ from what the design document proposed: item 2 (the domain order decides NRPS against NRPS-like on one gene, so GCF BGC_054 is `A_PARTIAL` and not `REVIEW`) and item 11 (icsbgc does not nominate a core, so demo `NC_007198.1` BGC_001 is `SKIP` and not `B_CLASS`). The design's working class names are replaced by the mapping's (for example `NRPS` is `NRPS_MODULAR`).

**What T227 and T228 must read.** T227: items 2, 3, 4, 11 (what to harvest: the per-protein domain order, per-protein module counts, `region_file: null`; icsbgc is not read). T228: items 1 to 8 and 11 to 29, the canonical-class table and the G3 lists of the mapping file, and section 10 of the impact appendix as the oracle of its 116 routes. T229: items 12, 14, 24. T233: items 5, 9, 28. T235: item 8. The whole approval is in `docs/step_02_structure_routing_mapping.md` (rows marked DECIDED) and in the design's section 2.2.

**Interpretation stated, not decided silently.**

- The user answered the 29 items. The mapping rows whose `Decision needed?` cell was `no` are read as approved as drafted (they follow the reference card, a decision D4 to D14 or a plain consequence of the tool's own definition); that includes the pairing of CoreFinder families with classes (SG-01).
- FBGC00372 (the SidA gene only) is not in the FunBGCs list G3b, as the recommendation of M-Q06 says; the other ten ids are.
- Item 9 says "the next minor version"; the repository is 0.1.0 with no tag, so the card that removes the alias goes with the bump to the next minor version. No date is invented.
- Items the recompute left to the implementation are listed in section 9 of the impact appendix (the per-protein class from each gene's own evidence, the cluster-level match of the FunBGCs list, the precursor ORF of the RiPP-only loci, the combination of two lone non-scaffold kinds). They are not decisions; the cards T227 and T228 report what they find.

## Reporting

The final report carries: the branch and the commit hash; what changed per file group; each `Verify` command and its result with counts (pre-existing failures named as such); the base-against-branch evidence this card asks for; what stayed unverified and why; the exact copy-pasteable commands to run and test the feature; the commit message as committed; and any open question of `docs/step_02_structure_routing.md` section 11 that the work touched, with what was found.
