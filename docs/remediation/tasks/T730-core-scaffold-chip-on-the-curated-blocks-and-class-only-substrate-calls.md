# T730 · The Core scaffold chip on the curated benchmark blocks and the Explorer, and whether a class-only locus gets A-domain substrate calls

**Status:** part 1 done (t527-t436-t730-t736-small-follow-ups, commit 3 of that branch; `npm --prefix web test` 3,174 pass / 0 fail, `npm --prefix web run build` ok, the three views rendered in headless Chrome at 1280 and 390 px, light and dark); part 2 closed on the user's answer of 2026-11-07, board decision 84: "No", a class-only locus gets no A-domain substrate calls (D11 and D12 stand); nothing built

**Feature:** Chemical Structure (wording of what a structure is) and routing (CHEM-04)

Python + web · effort S · depends on: T454

## Why

T454 labels a predicted structure, its classes and its properties "Core scaffold" (the chip of `components/common/StructureScopeChip.tsx`, the one reader `utils/structureCompleteness.ts`) on the structure card, the chemotaxonomy card, the three
properties cards and the molecule gallery, and carries `structure_scope` into every record and benchmark. Two places were left out, and one question the card's check of the gliP case raised stays open.

## Task

1. **Decision-free.** The curated blocks show the superseded prediction's classes and properties (`PredictedBenchmark.structure_scope`, `PredictedProfileBenchmark.structure_scope` carry the scope already; `utils/curatedClassification.ts` and
   `utils/curatedProfile.ts` do not read it) and the BGC Explorer's Structure cell. Draw the same chip there through `structureScope()` (T454's reader; no new reader of the field), extend `frontendGuidelines.test.mjs`' T454 block and
   `structureScopeRender.test.mjs`.
2. **Decision (user).** A locus routed `B_CLASS`, `B_HOMOLOGY`, `REVIEW` or `SKIP` records its cores' domain architecture and modules (`cores[]`, T227) but no A-domain substrate calls (`a_domains`, `predictor_calls`), because the route decides which
   predictors run (T233, decisions D11 and D12). CHEM-04 asked for domain evidence for every BGC regardless of route; `cores[]` meets that wording (checked at T454 on the real demo records: gliP `AFUA_6G09660` keeps its 14 domains in an unsplit `B_CLASS`
   locus), and since T443 part c the gliotoxin NRPS is an `A_ASSEMBLE` locus. Decide whether the predictors (Stachelhaus-NN, PARAS, MASPR) should also record calls for the NRPS cores of a class-only locus (cost: the predictors' runs on loci that assemble no
   structure; benefit: a reviewer sees what the tools would call), as `A_PARTIAL` does for NRPS-like cores; if yes this reopens D11/D12 and `plan_engines`.

## Outcome (part 1)

The chip of T454 (`StructureScopeChip`, the one reader `structureScope()` of `utils/structureCompleteness.ts`) is drawn on three more places and no new reader of `structure_scope` exists: `utils/curatedClassification.ts` and `utils/curatedProfile.ts`
put `scope: structureScope(benchmark, 'classes' | 'properties')` into the view of the superseded prediction's benchmark (`null` for a benchmark that records no scope, a report written before T454, nothing inferred), and
`CuratedCompoundClasses.tsx` / `CuratedCompoundProfiles.tsx` draw the chip beside the benchmark heading (a `flex-wrap` row: it drops under the heading at 390 px); `BgcDataGrid.tsx`'s Structure cell draws it beside the "2D Model" / "Partial model" badge
(`structureScope(bgc.structure_prediction, 'structure')`, only for a record that holds a SMILES, the cell gained `pr-3` so the chip does not touch the BGC-MAP value). No data contract changed (`PredictedBenchmark.structure_scope` and
`PredictedProfileBenchmark.structure_scope` were already typed, in `models.py`, `bgc.ts` and the dictionary). Tests: the readers' `scope` in `curatedClassification.test.mjs` / `curatedProfile.test.mjs`, the render of the two blocks and the Explorer cell over the real
BGC_008 and BGC_007a records (`curatedChemistryRender.test.mjs`: a benchmark that records no scope is the real record, the scoped one adds the field the producer carries), and the T454 block of `frontendGuidelines.test.mjs` (the three new sites, the two
helper calls, six mutants). The real records are from before T454, so the scoped benchmark is derived (stated in the test).

## Decided (the user, 2026-11-07, board decision 84)

The user's answer to part 2: "No". The predictors (Stachelhaus-NN, PARAS, MASPR) record no A-domain substrate call for the NRPS cores of a class-only
(`B_CLASS`) locus; decisions D11 and D12 and `plan_engines` stand. The cores' domain evidence stays in `cores[]` (CHEM-04's wording is met).
