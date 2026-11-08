# T768 · Three step pages after the review of 2026-11-08: Gene Prediction, Chemical Structure, Bioactivity & Properties

**Status:** done (t768-step-pages-gene-prediction-structure-filter-bioactivity, this commit, off origin/main 86acd5d4; `npm test` 3,403 tests, 3,385 pass and 0 fail, `npm run build` clean, `tests/test_docs_layout.py` 31 passed; the three pages reproduced and re-measured on SSB001884.1's real tree and on Af293 in headless Chrome at 1280 and 390 px, light and dark, no sideways scroll; no Python changed, so the Python unit tier was not run; the keyboard focus rings of the new buttons and the table's labelled region are pinned by source scans and were not driven with real key events)

**Feature:** Web (step pages)

Web · effort M · the user, 2026-11-08 (review of the app on sample SSB001884.1, a Starship whose BGC matches MIBiG BGC0002173, so its structure of record is curated)

## The user's words (items 1 to 3 of the review)

> Step 0 general tab http://127.0.0.1:8080/#/gene-prediction
> column Version can be removed, version is repeated in column Method
>
> Step 3 general tab http://127.0.0.1:8080/#/chemical-structure filter is not working. No cluster chosen by the filter holds a structure. 1 cluster is Class only and holds no structure (class recorded, no structure).
>
> Step 5 general tab http://127.0.0.1:8080/#/bioactivity-properties is not working.
> Deep-PK: REST service, not reproducible (3 answers, 3 with a response hash; Server header nginx/1.31.0)
> columns MW (Da) LogP TPSA (Å²) QED Lipinski are empty

Shared rules of the review: decision 73 ("focus on data") and AGENTS.md's web rules; the producer's words as recorded; nothing invented in the browser; the docs hold the explanations a page drops.

## Causes found (reproduced on SSB001884.1's real tree)

1. **Version column.** `PredictorsTable` printed `version` and `method` (`upstream:geneml@1.3.2`) side by side. Removed with the view field.
2. **The route filter.** The gallery drew a cluster only when Chemical Structure's own prediction held a SMILES. BGC_001 is routed "Class only" (no SMILES by design) and its structure of record is the three curated compounds of BGC0002173, kept in `structure_prediction.curated_structures`; the filter chose the cluster and the gallery said "1 cluster is Class only and holds no structure", which is false.
3. **The Bioactivity table.** It read the cluster's own `molecular_weight`, `logp`, `tpsa`, `qed` and `lipinski_violations`. For a cluster whose structure of record is curated they are `null` by design; the compounds' values are in `bioactivity_properties.curated_compounds`. The page said "Not asked" and "0 of 1 Profiled" for a cluster with three profiled compounds.

## What changed

- `StepZeroSections.tsx`, `utils/genePrediction.ts`: no Version column, no `version` in the row view (the Method cell carries it).
- `utils/structureGallery.ts` (new, pure): `galleryEntry` decides each cluster from the record alone: `curated` (the structure of record is curated and the join lists compounds with a structure), `predicted` (the prediction holds a SMILES), `none` (the route's word and the producer's short reason). `MoleculeGallery` draws curated clusters as `CuratedClusterCard` (each compound's PIKAChU drawing as an `<img>`, name and formula, badge "Curated (S1)" or "Curated analogue (S2)", the id a real button to the cluster's page); a chosen route (or the first funnel stage) also lists the clusters without a structure as compact rows (`ClustersWithoutStructure`: cluster, class, route, reason, button). With nothing chosen the gallery is still the library of structures. `routeFilterEmptyNote` now says only that a route no cluster took chooses nothing.
- `utils/curatedProfile.ts` (`curatedPropertyRows`, `hasAnyProperty`), `CuratedPropertyRows.tsx`, `DiscoveryPage.tsx`: one row for each curated compound (name, MW, LogP, TPSA, QED, Lipinski), a Compound column only when a cluster has compounds, the cluster's cells spanning them, the cluster's own prediction for any other cluster, the profiled count including curated clusters; a compound with no value names the tool and its recorded reason.
- The REST line (`StepStatusNote.tsx`, `utils/stepStatus.ts`, Help): "Deep-PK: online service, not reproducible (3 answers, all with a response hash)"; the server's own header is in the tooltip with the full note.
- Tests: `structureGallery.test.mjs` (24, 14 mutants), `structureGalleryRender.test.mjs` (11, over `structureGallery.records.json`: SSB001884.1's BGC_001 and one cluster of each route of Af293, cut down from the served datasets), the T768 block of `frontendGuidelines.test.mjs` (with mutants), and the existing pins moved with the code. Docs: `docs/web_app.md` (Steps 3 and 5), `docs/gene_prediction.md`.

## Not done (noted for the cards that follow)

- The Chemical-space scatter on the Bioactivity page plots a cluster's own MW and QED, so a cluster profiled only through curated compounds is not plotted; the funnel's "Drug-Like Scaffolds" and "High Bioactivity Hits" stages count the same own values.
- The BGC page's tabs (Steps 2 to 5, Synteny) and the rules page are other cards of the review.
