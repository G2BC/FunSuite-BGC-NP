# T454 · A predicted structure without tailoring is a "core scaffold", and "complete" says only "no wildcard atom"

**Status:** done (t454-structure-scope-core-scaffold, this commit; built on t444-mibig-search-translation-and-status c699602d; unit tier, web tests, build, ruff and a headless-Chrome render of the five affected views verified, see the Outcome; not verified: a fresh `funsuite chemical-structure` / `chemical-classification` / `bioactivity-properties` run on a real genome, which needs RAIChU, NP-Classifier and ADMET-AI)

**Feature:** Chemical Structure (wording of what a structure is)

Python + web · effort S-M · depends on: none · findings CHEM-04, CHEM-06 of `docs/remediation/audit_2026-10-23/`

## Why

`structure_completeness.status` is `complete` or `partial` (`structure_completeness.py`, `STATUS_COMPLETE`), and "complete" means only that the
SMILES has no wildcard atom. No assembled structure models tailoring (`tailoring_modelled` is false for every Af293 record), yet NPClassifier,
BGC-MAP and ADMET-AI score it as if it were the metabolite. Decision 56 (Q9.2): `wildcard_status` (`no_wildcards` / `has_wildcards`) beside a
`structure_scope` (`core_scaffold` / `tailored_product`) carried into every derived record; the scaffolds still go to NPClassifier, BGC-MAP and
ADMET-AI with the label; physicochemical values say "of the predicted core scaffold, not of the final metabolite". Also from the plan: a class-only
locus still harvests its A-domain evidence (gliP had 0 domains harvested on 2026-10-23: check first whether T453 or T617 changed that).

## Task

1. Add `wildcard_status` and `structure_scope` (additive; `status` kept for older readers until the next minor version), wired `models.py` ->
   `bgc.ts` -> `docs/data_dictionary.md` -> `dataIngestion.test.mjs`, and carry the scope into Chemical Classification's and Bioactivity &
   Properties' records like `carried_route` (`tool_scope.py`).
2. The words "core scaffold" where a structure, a class or a property of an untailored structure is shown (web, exports), through the existing
   one-reader helpers (`utils/structureRoute.ts`, `utils/structureCompleteness.ts`).
3. Check the gliP case and say in the Outcome whether it still holds.

## Verify

`python -m pytest -m "not integration" -q -k "completeness or scope or carried"` · `npm --prefix web test` · `npm --prefix web run build`

## Outcome

**What `tailoring_modelled` already records, and what was added.** `tailoring_modelled` (T228) is a hard-coded `False` on every record and every core (`structure_routing.TAILORING_MODELLED`, now the one statement behind those literals): it says what the routing declares, not what a structure is, and a report with no key also loads as `False`, so it cannot give the scope of an older report. The card therefore adds a field beside it and reads nothing from it on load.

**Contract (additive; `models.py` -> `bgc.ts` -> `docs/data_dictionary.md` -> `dataIngestion.test.mjs`).**
- `StructureCompleteness.wildcard_status` (`no_wildcards` / `has_wildcards`), `status` kept for older readers until the next minor version. A flag written before T454 is read from its own `status` by the model's validator (the same fact, nothing outside the flag is used) and a flag whose two words disagree is refused.
- `structure_scope` (`core_scaffold` / `tailored_product`) on the Chemical Structure record (+ `structure_scope_method` `funsuite-heuristic:structure-scope`), on `structure_alternatives[]` and `curated_reassembly`, and copied with the route (`tool_scope.RouteCarry.scope`, `carried_route`) into `ChemicalClassification`, `BioactivityProperties` and the two benchmarks (`PredictedBenchmark`, `PredictedProfileBenchmark`). The rule is `structure_routing.structure_scope_for` (a SMILES with no tailoring modelled is a core scaffold; none -> `None`); `tailored_product` is in the contract and no version writes it. The scope is `null` for a record with no SMILES and for a report written before T454, never inferred; a Chemical Structure record with no scope leaves both keys out, so its report is byte for byte what it was.
- Exports: both TSVs end with `wildcard_status`, `structure_scope` (classification 28 columns, bioactivity 21; the classification guide listed 23, T603's three columns were missing there), `bgc_summary.tsv` has them after `structure_completeness`, and the three commands print one line counting the core scaffolds (`structure_routing.scope_words`).
- The scaffold still goes to NP-Classifier, BGC-MAP and ADMET-AI (decision 56): the label travels, no value changes (a test per step).

**Web (decision 73: data first).** `utils/structureCompleteness.ts` is the one reader (`structureScope`, `bgcStructureScope`, `wildcardStatus`; `frontendGuidelines.test.mjs` fails a read elsewhere and the words typed elsewhere). `components/common/StructureScopeChip.tsx` is the "Core scaffold" chip (label, the sentence as its tooltip and its screen-reader text) on the structure card, the chemotaxonomy card, the three properties cards (physicochemical, Lipinski, Deep-PK) and once on the molecule gallery; a record with no scope draws nothing and says nothing. The About page's RAIChU note says it once. Not done, split to T730 part 1: a chip on the curated benchmark blocks (their notes already say "predicted scaffold") and on the Explorer.

**Verification.** Unit tier on this branch (`python -m pytest -m "not integration"`, `PYTHONPATH=$WT/src`): 12,491 passed, 2 failed (`tests/test_starbase_batch.py` Ctrl-C tests, the known load flakes: 3 of 3 pass alone); `ruff check src workflow tests` 0 findings. Web: `npm test` 2,926 tests, 0 failed (18 skipped, as on the base), `npm run build` clean. New tests: `tests/test_structure_scope.py` (28), scope assertions in the Chemical Structure producer, alternatives, classification, bioactivity and final-output tests, `structureScope.test.mjs` (22, 10 mutants of the reader over a real record: BGC_008 of Af293 chromosome 6 from `chemicalStructure.scenarios.json`, the T454 fields made by the producing code in `tests/fixtures/structure_scope/build_web_records.py`), `structureScopeRender.test.mjs` (7, SSR of the real components), a T454 block of `frontendGuidelines.test.mjs` (mutated sources) and one of `dataIngestion.test.mjs`. **Live checks:** (1) 71 real records written by the real tools before T454 (every Chemical Structure, Chemical Classification and Bioactivity & Properties record of `chemicalStructure.scenarios.json` and `curatedChemistry.records.json`) load and dump on the base and on this branch with 0 existing fields changed; the additions are `structure_scope: null` on the later steps' records and alternatives and `wildcard_status` on each flag; a Chemical Structure record gains no key. (2) A scratch results tree of the real BGC_008 record served by `funsuite view` of this branch and rendered in headless Chrome 157 (light and dark, 1280 and 390 px, structure, classification, bioactivity and gallery views): the chip is 98 x 24 px at 12.33 px, text contrast 13.98:1 (light) and 13.54:1 (dark), border 4.55:1 and 7.78:1, no sideways scroll, 0 console errors, no chip and no sentence for the same record without a scope.

**The gliP case (CHEM-04) still partly holds, by design.** Checked on the real records of the demo run (`chemicalStructure.scenarios.json`, before T443 part c): the unsplit gliotoxin locus BGC_007 was `B_CLASS` (a swept-in terpene synthase, CHEM-03) with 0 `a_domains`, but its NRPS core `AFUA_6G09660` (gliP) carried its 14 domains (`AMP-binding`, `PP-binding`, `Condensation`, `A`, `T` ...) and its modules in `cores[].domain_architecture` / `modules`, which T227 records for every route. So the domain evidence was harvested; what a class-only locus does not get is the A-domain substrate calls (`a_domains`, `predictor_calls`), because the route decides which predictors run (T233, decisions D11 and D12), and neither T453 nor T617 changed that. Since T443 part c the gliotoxin NRPS is split from the terpene synthase: the T604 live tree of the same chromosome (`curatedChemistry.records.json`) has BGC_007a `A_ASSEMBLE` with a SMILES, so its A domains are called and assembled. Not verified here: a fresh Chemical Structure run on the split gliotoxin locus (no Af293 tree is on this host; the a_domains of the cut-down record were removed when it was cut). Whether other class-only loci (B_CLASS, REVIEW, SKIP) should also get the predictors' substrate calls is a route-design decision, not done: the audit's wording ("harvest domain evidence for every BGC regardless of route") is met by `cores[]`; if the substrate calls are wanted, T730 part 2 (a decision for the user) reopens D11/D12.
