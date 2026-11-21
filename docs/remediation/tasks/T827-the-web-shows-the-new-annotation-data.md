# T827 — The web shows the new annotation data truthfully

**Status:** done (t827-web-shows-new-annotation-data, stacked on main cfba5e36; all ten items built; verified by the unit tiers, the web tests and a headless-Chrome render of the replayed Fusarium genome and two Starships on the base build and on this branch, light and dark at 1280 and 390 px; not verified: the gates run by `scripts/local_ci.py` are in the commit's summary, and the browser check did not cover the roles `activation_processing` and `resistance_immunity`, which no real run paints).

## Why

The user, 2026-11-21: "ensure the dashboards and all pages are showing all the changes and new data (TFs, integrity check, roles, starship gene annotations) properly."

Two checks were made on main `cfba5e36`:
- a read-only audit of every web reader;
- a headless-Chrome check of three datasets replayed with the current code, with no tool process run:
  - the *Fusarium avenaceum* genome `GCA_012959155.1`;
  - SSB002279.1, a Starship with one cluster;
  - SSB000683.1, a Starship with no detector call, so zero BGCs.

  Light and dark, at 1280 and 390 px: 108 page renders and 68 evidence drawers.

**Found correct:**
- The new data reaches every page, and every count equals the served dataset:
  - the seven T826 roles;
  - the T825 enzyme rule;
  - the integrity kinds and the PIRSR source of T820-T824;
  - T816's regulator families;
  - T823's genes outside every BGC.
- The vocabulary mirrors are complete and tested.
- No sideways scroll, no console error, no text under 12.33 px.

## What to fix

### Decided by the user (2026-11-21)

1. **Role colours (new hues and a distance test).**
   - Today's close pairs, CIEDE2000 from the rendered fills:
     - `other_cellular` stone `#a8a29e` against `unknown_conserved` slate `#94a3b8`;
     - `signaling` orange `#f97316` against `transport` amber `#f59e0b`;
     - `stress_resistance` against `regulation`: 8.9;
     - `meiotic_drive` against `transport`: 9.9;
     - `dna_chromatin` against `tailoring`: 12.3.
   - Give the close roles hues no other role uses. Every chip ink must still be >= 4.5:1 and the swatch outline >= 3:1, in both themes.
   - Add a test that every pair of fills in `ANNOTATION_ROLE_COLORS` (`web/src/utils/colorScales.ts`) differs by at least a stated CIEDE2000 distance. Choose it from the palette (at least ~15) and state it.
   - Keep `unknown` as the dashed outline.
   - Regenerate the fixtures and mock-up snapshots the tests pin, if any pin a colour.
2. **PIRSR in the integrity donuts: a separate slice.** The catalytic donut draws "Competent (PIRSR, positive only)" as its own slice beside "Competent". This applies on the genome and Starship dashboards (`utils/bgcAnnotationDashboard.ts` `integrityPanels`, `utils/genomeBgcAnnotation.ts`), using its own colour token from the `--dv-*` set. The slice reads `GeneAnnotation.integrity_source`. Measured: 81 of Fusarium's 323 competent genes; on SSB000683.1 both competent genes.
3. **E5 beside `virulence` or `resistance_immunity` (wording only).** The level chip and the level words say "Level not informed: the role comes from the virulence track" (resistance: "... the self-resistance track") instead of E5's "Nothing informative". This applies only for those two roles at E5 (`ROLES_WITHOUT_A_LEVEL`). There is no rule change, and no real gene has it yet: all 12 Fusarium virulence genes are E1-E3. Mirror it in the About and How to Use level text in one sentence.
4. **The GO sign of the enzyme and kinase rules: not shown.** Only `docs/data_dictionary.md` §8.R (`metadata.reconciliation.enzyme_role`) is brought up to date:
   - add `by_step`, `p4_collision_cluster_membership_and_housekeeping` and `role_moves`;
   - remove `left_out_as_protein_kinase`;
   - P20 is `rule_version` 2, and `role` is no longer only `other_enzymatic`.

### Corrections (no decision needed)

5. **"Virulence and resistance never set a role" is stale (T826 reversed it).**
   - `utils/annotationRecord.ts` `VIRULENCE_BESIDE_ROLE_WORDS`, printed by `components/annotation/VirulenceAxis.tsx`: for a gene whose association is `supported` and whose role is `virulence`, say that it gives the role (P19). Keep the old words otherwise. `tests/virulenceRender.test.mjs` follows.
   - `pages/AboutPage.tsx`: `ROLE_TAKES.resistance_immunity`, the never-claims card, the PHI-base, virulence-family and self-resistance entries, and the two host-track sentences. `pages/HelpPage.tsx`, the "never set it" sentence.
   - `POLICY_TITLES.P19` and `.P20`: change them with their headings in `docs/bgc_annotate.md` §6.2, which the test mirrors. P20 now gives regulation, signaling and other_cellular too.
   - The comments in `types/bgc.ts`.
   - The backend sentences the web quotes: `bgc_annotate/resistance_block.py` (~303, ~419) and `self_resistance_panel.py` (~58), with their pinned tests.
6. **Family names, not raw ids.** Name families from `metadata.reconciliation.family_names` through `utils/familyNames.ts` (an id with no entry stays the id alone):
   - the cluster's BGC Annotate card (`components/annotation/BgcAnnotationCard.tsx`, transcription-factor and TCDB families);
   - the Clusters Annotation set (`components/explorer/ClusterAnnotationTable.tsx`);
   - the evidence drawer's subclass (`AnnotationEvidenceDrawer.tsx` ~266-270). Also drop the raw class id under the class words.
7. **Role donut legend: one swatch per row.** Today it draws the chart's key and a `RoleSwatch`, which contradict each other for "Unknown" (`components/dashboard/starship/GeneAnnotationSection.tsx` ~96 with `charts/Donut.tsx` ~39).
8. **Empty drawer heading.** "Reaction class and EC numbers" is drawn only when there is an EC, a vote or a reaction class (`AnnotationEvidenceDrawer.tsx` ~274, `annotationRecord.ts` ~2072 `ecConsensus`). Today it is empty on 796 of 1,685 Fusarium genes.
9. **No card number in a sentence reconciliation writes** ("(P5, T621)" in a conflict reason, "card T392", "card T493" ...: `bgc_annotate/reconcile.py`). Policy ids stay. Bump the policies version only if a written text that a version records changes; say which.
10. **Small text and layout fixes.**
    - `pages/AboutPage.tsx` integrity entry: PIRSR as a positive-only source.
    - `utils/annotationExports.ts`: the GFF3 and gene-table meanings name `integrity_source`.
    - `utils/finalOutputFiles.ts` `genes`: genes no BGC lists are rows too.
    - `components/genes/StarshipGenesTable.tsx` caption: list only the columns drawn.
    - `components/common/NoBgcNotice.tsx`: say "sequence" for a Starship.
    - The Clusters Annotation set: a percentage in parentheses must not wrap onto its own line ("3 of 7 (43 %)").
    - The drawer's level line.
    - `utils/annotationRecord.ts` comment "The 13 roles".
    - `docs/web_app.md`: one line each for the twenty-role palette and T823.

## Verify

- The gates: ruff, the unit tier, the web test and build, `scripts/local_ci.py`.
- Render with the replayed datasets kept at `<orchestrator scratchpad>/webcheck/` (served copies, scripts `work/sweep.mjs`, `work/drawers.mjs`, `work/colourcheck.mjs`), light and dark, 1280 and 390 px.
- Check every point above on the pages where it was found, and measure the new colour distances and contrasts from rendered styles.

## Outcome

**Item 1, role colours.** Every pair of the twenty `ANNOTATION_ROLE_COLORS` fills differs by at least **16** in CIEDE2000 (the nearest pair is `precursor_biosynthesis` and `unknown_conserved`, 16.28; the base's nearest pair was 7.16, `precursor_biosynthesis` and `scaffold_biosynthesis`, and the card's five pairs were 8.9, 9.9, 12.3, 12.9 and 15.7). The test is `web/src/tests/roleColours.test.mjs`: CIEDE2000 written out in the test and checked first against the 34 published pairs of Sharma, Wu and Dalal (all to 5e-5), then all 190 pairs, the ink at 4.5:1, the outline at 3:1 on the three light surfaces and the fill at 3:1 on the three dark ones, with nine mutants. The palette was found by a numerical search over the sRGB grid (fill at least 3:1 on dark-800, ink at least 4.5:1) that pinned the seven fills nobody was close to (transport, regulation, resistance / immunity, virulence, starship machinery, housekeeping, unknown conserved) and kept every other role in its own hue window; the five roles of the card moved to a vermilion (signaling), a mustard (meiotic drive), a deep green (stress resistance), a petrol blue (DNA and chromatin) and a tan (other cellular). The darker outline of each role is derived from its fill (5:1 or more on white). The roles `activation_processing` and `resistance_immunity` are not painted by any real run in the browser check; their fills are covered by the unit test.

**Item 2, PIRSR slice.** `DashboardGene.integritySource` and a `competent_pirsr` state in `INTEGRITY_STATES`/`integrityDonut` (so the genome and the Starship dashboards, which share `integrityPanels`), colour token `--dv-pirsr` (`chart.pirsr`, emerald-400 light / emerald-300 dark, told apart from the competent slice by the token test). Measured in the browser: *Fusarium* catalytic donut Competent 242 and Competent (PIRSR, positive only) 81 (323 together, as before); SSB002279.1 1 and 2; SSB000683.1 both competent genes are PIRSR.

**Item 3, E5 words.** `levelNameFor(level, role)`; the chip, the table cells and the drawer. Rendered on the replayed *Fusarium* data with two genes edited in the browser (no real gene has E5 beside either role) and a real E5 gene as the control: the tooltips and the drawer line read "Level not informed: the role comes from the virulence track" / "... the self-resistance track", the control reads "Nothing informative" (base: "Nothing informative" for all three). One sentence each in About and How to Use and in rule BA-5. `ROLES_WITHOUT_A_LEVEL` of `models.py` is read by the test, so the two lists cannot drift.

**Item 4, data dictionary §8.R.** Rewritten to the record the code writes (`by_step`, `p4_collision_cluster_membership_and_housekeeping`, `role_moves`, `rule_version` 2, `role` is the role of step 4c, `left_out_as_protein_kinase` removed).

**Item 5, "never set a role" is stale.** `virulenceRoleWords` (supported association and role `virulence`: "This gene has the role virulence because its association is supported (P19). It sets no protein class, reaction class, EC number or evidence level."; the old words otherwise), the About page (the role of resistance / immunity, the never-claims card now "Virulence and resistance roles need evidence", the PHI-base, virulence-family, virulence-axis and self-resistance entries, the two host-track paragraphs, the section title, the level paragraph), the How to Use host-context and level texts, `POLICY_TITLES` P19 and P20 with their headings in `docs/bgc_annotate.md` §6.2 (and the P19 body sentence that said the axis changes no role), the comments of `types/bgc.ts` on the virulence axis, the resistance track and the candidate, `resistance_block.py` (`candidate_words`, `bgc_words`: a candidate with a matched family says its family gives the role; one without says what it said) and `self_resistance_panel.PANEL_CLAIM`, with the data-dictionary lines, their pinned tests (a new mutant and a new test) and `self_resistance_panel.RULE_VERSION` 2 (the panel's standing sentence is part of its reading key: a cached run re-reads its kept hits and runs no search).

**Item 6, family names.** `components/annotation/FamilyNames.tsx` (`FamilyChips`, `FamilyLabel`) over `utils/familyNames.ts`, in the BGC Annotate card, the Annotation set and the drawer's subclass ("Subclass S08 subtilisin"); the raw class id under the class words is gone. On *Fusarium* BGC_004 the card now reads "PF04082 Fungal specific transcription factor domain", "cd12148 fungal transcription factor regulatory middle homology region" and "2.A.1 The Major Facilitator Superfamily (MFS)". The gene table's own class cell still prints the subclass id (a compact cell: the card did not list it).

**Item 7, role donut legend.** One swatch per row: the donut's key. Measured: base every row had two (the key and the role swatch, "Unknown": a filled key and a dashed outline), after none has two.

**Item 8, empty drawer heading.** Measured over every gene of two clusters of *Fusarium*: BGC_005 base 25 of 25 drawers drew "Reaction class and EC numbers", 8 of them empty; after 17 draw it, none empty. BGC_006 base 16 drawn, 4 empty; after 12, none empty. (Over the 1,685 genes of the served dataset the old condition was true for every gene whose consensus is recorded.)

**Item 9, card numbers in written sentences.** 44 lines of `reconcile.py` and three of `ec_consensus.py` (the vote reasons the drawer prints) no longer carry a card number (`(P5, T621)` is `(P5)`, `(P1, card T534)` is `(P1)`, `card T392`, `card T493` ... removed); the log line's `(card T346)` too. Policy ids and board-decision numbers stay. The metadata mapping `SWITCH_CARDS` (a record of which decision flips each switch, not a sentence) and the loader's own error messages keep their card ids. **No policies version moved**: the sentences are code, and `reconciliation_version` hashes the policies, the class map and the vocabulary, none of which changed. Other modules of `bgc_annotate/` still write card numbers in their own notes (the list is `grep -rn 'card T[0-9]' src/funsuite_bgc_np/bgc_annotate`); the card named `reconcile.py`.

**Item 10, small fixes.** All nine: About's integrity entry names PIRSR as positive only; the exports' words name `integrity_source`; the final output's `genes` words say the genes no BGC lists are rows too; the genes table's caption lists only the drawn columns (`genesTableCaption`); `NoBgcNotice` says "sequence" for a Starship; the integrity cell and the unknown-role cell of the Annotation set do not wrap ("3 of 7 (43 %)": measured in the browser, base 99 of 99 such cells laid out on more than one line at 1280 and 390 px, after none); the drawer's level line carries the words of item 3; the comment "The 13 roles" is "The 20 roles"; `docs/web_app.md` has the line on the palette and the line on a Starship no detector called a cluster on (T823), and CLAUDE.md the T827 paragraph and the two corrected headings.

**Tests.** `roleColours.test.mjs` (7), `newDataRender.test.mjs` (19, real records `newData.records.json` cut by `tests/fixtures/web/new_data/make_records.py` from a replay of the current code; the E5 case and a few variants are derived and say so), the T827 block of `frontendGuidelines.test.mjs` (scan of the wiring with 11 mutants, a token rule and two token mutants), `integrityKinds.test.mjs` (the PIRSR slice, 6 more tests), and the Python tests whose pinned sentences changed.

**Noticed, not done.** The drawer's subclass is named but the gene table's class cell is not; the other modules of `bgc_annotate/` that write card numbers in notes (above); BA-11 of the rules document still says "A role comes only from evidence at E3 or stronger" for class roles without the P20 fallbacks.
