# T770 · The BGC page's Step 4 and Step 5 tabs are tables of data, and a CHAMOIS class counts at probability >= 0.9

**Status:** done (t770-bgc-tabs-classification-and-bioactivity, this commit; ruff 0; unit tier 13,562 passed and 3 failed (two Ctrl-C tests of `test_starbase_batch.py` that pass alone, and `test_step_words`, fixed and passing); `npm test` 3,421 passed and 0 failed (3,439 tests), `npm run build` ok; both tabs rendered in headless Chrome at 1280 and 390 px, light and dark, over SSB001884.1 and the whole genome Af293 (read-only trees, nothing written), no sideways page scroll, no console error, a collapsed Deep-PK section stays collapsed after a re-render, a real Tab shows the ring on a summary and a region; not verified: the Redulis tree, a Safari run, a base-against-branch pixel comparison)

**Feature:** Web (the BGC page) and Chemical Classification (CHAMOIS)

Web · effort M · depends on: T603 and T604 (the curated compounds' classes and profiles), T629 and T630 (decision 73: data first) · the user, 2026-11-08, on sample SSB001884.1

## Decided (the user, 2026-11-08, verbatim)

> Step 4 BGC tab is ugly. Present information in a better way.
>
> NP-classifier and Classyfire with redundant info. Hard to understand:
>
>     Classes of the 3 curated compounds of this cluster
>     NP-Classifier pathway: Terpenoids
>     NP-Classifier class: Hopane and Moretane triterpenoids
>     ClassyFire class: Prenol lipids
>     KnownClusterBlast class of the top hit (evidence): terpene+saccharide
>     21-β-H-hopane-3beta, 22-diol, curated:mibig:BGC0002173. NP-Classifier: Terpenoids / Hopane and Moretane triterpenoids. ClassyFire: Lipids and lipid-like molecules / Prenol lipids.
>     compound 3, curated:mibig:BGC0002173. NP-Classifier: ... ClassyFire: ...
>     fumihopaside A, curated:mibig:BGC0002173. NP-Classifier: ... ClassyFire: ...
>
> threshold limit for CHAMOIS CHEMONT CLASS to Probability >= 0.9
>
> Step 5 tab is ugly. Present information in a better way.
>
> Deep-PK 73 endpoints. What of this is interesting to show? nothing is showed now.
>
> This information is unnecessary (show only when exists):
> MIBiG records no bioactivity for this compound.
> Not compared: no rule maps a MIBiG bioactivity name to a Deep-PK endpoint (they do not measure the same property), so no predicted activity was compared with a curated observation; this is not agreement.

His answer to the follow-up question on Deep-PK: **"All 73, grouped"** (every endpoint, in its five sections plus General Properties, a compact table per section, each value labelled as Deep-PK's prediction in its own words).

## The problems

- Step 4 listed the set of classes of the curated compounds, then the same classes again for each compound (and NP-Classifier's superclass was dropped from the per-compound line), then trees and cards.
- CHAMOIS showed every ChemOnt class above upstream's own call (0.5): 16 for SSB001884.1, 28 for BGC_015 of Af293.
- Step 5 drew nothing of Deep-PK for a curated cluster: the card read the BGC-level `deeppk`, which is `null` by design when the structure of record is curated (the answers are the curated compounds' own, `curated_compounds[].deeppk`, and only their count was printed). The local properties were two cards of tiles and a QED dial with ratings typed in the browser.
- Two sentences said what is not there ("MIBiG records no bioactivity ...", "Not compared ...").

## What changed

- `TOOL_DEFAULTS["chamois"]["min_probability"] = 0.9` (a `FIXED_SECTIONS` constant), `chamois.MIN_PROBABILITY`: a class is kept at or above it and above upstream's call; `ChamoisPrediction.probability_threshold` records 0.9, the run summary also `upstream_threshold` 0.5; the log line and `funsuite chamois` say the floor. The matrix of every class stays in `chamois_predictions.hdf5` / `.json`. Nothing is cached, so no cached value changes; a report written before keeps its JSON and TSV (classes above 0.5) and loads unchanged; `web/src/utils/chamois.ts` `CHAMOIS_MIN_PROBABILITY` (equal to the Python constant by a test) reads it at 0.9 too.
- Step 4 tab: `CompoundClassesTable` (one row for each compound of the structure of record, NP-Classifier pathway / superclass / class and ClassyFire superclass / class / subclass, a dagger and one footnote for a stereo-free class, a failure line, the benchmark in a closed `<details>`), `ClassificationFacts` (the cluster's own classes once, with KnownClusterBlast's as evidence and the rule-based class, which the tab never showed), `ChamoisClassesCard` (compact, the floor in its heading, the method as a tooltip). `ChemotaxonomyTree`, `CuratedCompoundClasses` and the ClassyFire match note's "exact" and "not recorded" lines are removed (`StereoFreeClassCaption` stays for the gallery).
- Step 5 tab: `CompoundPropertiesTable` (a row for each compound, a column only where some compound has a value, the curated bioactivities a count and a link only where MIBiG records some, a comparison only where a rule made one) and `DeepPkProfileCard` (all 73 endpoints in the service's six categories, an open `<details>` and a table for each with a column for each compound, one line "Predictions of a REST service, not reproducible", a line per compound Deep-PK was asked about and did not answer). `PhysicochemicalMetrics`, `LipinskiAuditCard` and `CuratedCompoundProfiles` are removed. Readers: `classificationTableView`, `clusterClassesView` (`utils/curatedClassification.ts`), `profileTableView` (`utils/curatedProfile.ts`), `deepPkMatrix`, `deepPkReading` (`utils/deeppk.ts`).
- Tests: `bgcTabs.test.mjs` (readers over the real records of SSB001884.1 and two BGCs of the whole genome Af293, `bgcTabs.records.json`, with mutants of four modules), `bgcTabsRender.test.mjs`, `tests/test_chamois.py` (the floor, its boundary, upstream's call), and the T603, T604, T165, T454, T456, T462, T429 blocks of `frontendGuidelines.test.mjs` and the three render tests that named the removed components.
- Docs: `docs/chemical_classification.md`, `docs/bioactivity_properties.md`, `docs/data_dictionary.md`, `docs/features_and_rules.md` (CC-8, CC-10, BP-4, BP-6), `docs/web_app.md`, `CHANGELOG.md`, `CLAUDE.md`.

## Not done

- A business rule is not linked from the tabs: they say no rule in words. The rules page (`#/rules`) is the card that follows this review (T772).
