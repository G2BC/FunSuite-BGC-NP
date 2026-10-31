# T606 · Web: a curated-chemistry panel (compound set, structures, sources, label and why) and the switch between curated and predicted chemistry

**Status:** done (t606-curated-chemistry-panel, this commit; web tests 2385 pass / 0 fail, `npm run build` clean, headless Chrome at 1280 and 390 px light and dark on a copy of the NC_007199.1 tree; unverified: per-compound evidence methods (not in the dataset), a drawing of a curated structure (shown as SMILES text, see Outcome), live keyboard walk of the switch beyond focus-ring colours)

**Feature:** web · BGC inspector · curated pack 2026-10-30, lane Web

TypeScript · effort M–L · depends on: T599, T601, T602, T603, T604

## Task

1. Panel "Curated match": label (S1–S4) with the rule's reasons; source records (MIBiG and/or FunBGCs, release, status, retired reason, organism, taxon relation, references as links); the metrics (coverage, identity, |τ|, missing genes with roles).
2. Compound set: one card per compound with its drawing, formula, `structure_source`, conflicts, evidence methods, curated classes and curated bioactivities.
3. Chemistry views read `structure_of_record`. A record with `basis: curated` shows the curated compounds first. The predicted scaffold sits behind a "Predicted (superseded)" tab and stays visible for review.
4. Explorer facets: curated label, source, `structure_basis`.
5. Wording: "known compound (curated match)" for S1, "expected analogue" for S2, and "no qualifying curated match (absence is not evidence of novelty)" from decision 56.

## Acceptance

Web tests for S1 with two sources, S2, S3, a retired-entry structure, a name-resolved structure with its flag, and an order-only FunBGCs ladder. Headless check on the NC_007199.1 tree.

## Outcome

- `web/src/utils/curatedChemistry.ts` (new, the one helper): joins `curatedMatch()`, `structureOfRecordView()`, `curatedClassificationView()` and `curatedProfileView()` by the compound's `key`; headline words S1 "Known compound (curated match)", S2 "Expected analogue", S3, and "No qualifying curated match (absence is not evidence of novelty)"; `referenceLink()` (DOI and PubMed only); the Explorer facets `curatedFacets` / `passesCuratedFacets` / `curatedFacetOptions`. `structureOfRecord.ts` now carries each curated structure's key, source, sources, classes, bioactivities and stereo flag; `annotationRecord.ts` carries `labelSource` and the compound key and sources of a match record.
- `components/structure/CuratedChemistryPanel.tsx` (new): match block (the annotation card's, reused), switch "Curated compounds (N)" / "Predicted (superseded)", one card per compound. The Chemical Structure tab wraps its predicted chemistry as the second pane; `StructureOfRecordNote` no longer lists the structures (the panel does).
- Explorer: three selects (label, source, structure basis) in `FacetedFilters`, state in `BgcDataContext`, drawn only when some cluster records a value.
- **Chose text, not a drawing:** a curated SMILES has no drawing in the dataset and the server was left unchanged; the SMILES is shown as text with its origin (T236/T245 pattern). A drawing would be PIKAChU `draw_smiles_svg` in the producer shown as an `<img>` through `structureImageSrc`: not done, no card made.
- Not shown: MIBiG's per-compound evidence methods (`CuratedMatchCompound.evidence`) are in the BGC-level rows that the server fetches on demand (T350), not in the dataset the tab reads; the card's "evidence methods" item is therefore listed as a gap. The Classification and Bioactivity tabs keep their T603/T604 blocks (set-level class and the benchmark) rather than folding them away.
- Tests: `curatedChemistry.test.mjs` (22), `curatedChemistryRender.test.mjs` (12), a T606 block in `frontendGuidelines.test.mjs` (real-source scan and 15 mutants); the anchors of the T175/T239 scans were re-indented for the wrapped tab; the T602 render assertion follows the structures moving to the panel.
- Live check (copy of `NC_007199.1`, no tool run): gliotoxin S1 panel with two source accounts, 1 compound card, switch to Predicted shows the viewer and removes the cards; text contrast min 9.93:1 light and 12.80:1 dark over 101 texts, no text under 12.33 px, no sideways scroll at 390 px, focus ring 2 px cyan; Explorer facets 10 -> 4 (S1) -> 1 (FunBGCs).
