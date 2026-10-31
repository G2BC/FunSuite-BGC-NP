# T604 · Bioactivity & Properties: profile curated compounds; show MIBiG's curated bioactivities as observations beside predictions

**Status:** done (branch t604-profile-curated-compounds, base t603-classify-curated-compounds; unit tier, web tests and build green; verified live on a copy of results/NC_007199.1 (T603's tree, join made again) with ADMET-AI run for real and Deep-PK STUBBED (no external job): acceptance 1 to 3; not verified: a live Deep-PK answer for the curated compounds, a Snakemake/web run, Chrome rendering of the new note)

**Feature:** Bioactivity & Properties · Deep-PK client · curated pack 2026-10-30, lane Chemistry

Python · effort M · depends on: T602

## Why this card exists

Step 5 profiled the predicted cyclic peptide of BGC_007a (MW 420.47, QED 0.41, Deep-PK ADMET job) in place of gliotoxin. Deep-PK is an external service, so FunSuite sent it a molecule the curated record contradicts. MIBiG holds curated bioactivities for 272 fungal compounds, with references; FunSuite reads none of them.

## Task

1. Properties, ADMET-AI and Deep-PK run on the structures of record (T602), one record per compound, each with `structure_origin`. Unique SMILES are sent once. Superseded predictions are never sent to an external service, and local property calculation for them is benchmark-only.
2. `curated_bioactivities[]` per compound: MIBiG `bioactivities` (name, observed true/false, references), labelled `observed (curated)`. Predicted activity scores stay `predicted`, and the web shows both. A predicted activity that contradicts a curated observation gets `contradicts_curated`.
3. Docs and data dictionary.

## Acceptance

NC_007199.1: no Deep-PK job is submitted for the predicted structures of BGC_007a and BGC_008. Gliotoxin and the three fumiquinazolines are profiled. Any MIBiG bioactivities of these entries are listed with their references.

Verify: unit tier with a recorded Deep-PK response; Step 5 re-run from cached Step 4.


## Outcome

Built (branch `t604-profile-curated-compounds`, base `t603-classify-curated-compounds`):

- `curated_bioactivity.py` (pure: `observations`, `compare`, `predicted_benchmark`); `bioactivity_properties.py` profiles each curated compound of the join (`profile_curated_compound`: PIKAChU, ADMET-AI, Deep-PK, with `structure_origin`) beside MIBiG's `curated_bioactivities` labelled `observed (curated)`; the unique SMILES of the curated compounds and of the other BGCs' predictions join one ADMET-AI run and one Deep-PK job, once each; a superseded prediction is never sent to Deep-PK and its local mass and ADMET-AI profile are only in `predicted_benchmark` (the BGC's own physchem and `deeppk` fields are `null`, `metadata.withheld` says why); T113 fragments are listed and nothing is computed or sent.
- `curated_join.py` / `defaults.py`: the join's rule version is 3 (`CuratedStructure.bioactivities`, from T601's `CuratedMatchCompound.bioactivities`; a version-2 join is stale and made again); `TOOL_DEFAULTS["curated_bioactivity"]` (`FIXED_SECTIONS`) holds the contradiction rules.
- **Contradictions.** `contradicts_curated` is `true`/`false` only under an explicit rule (MIBiG name, Deep-PK endpoint, the predictions that agree with an observed activity); the table ships EMPTY, because no MIBiG bioactivity name (antibacterial, antifungal, cytotoxic, antioxidant, inhibitor ...) measures the same property as a Deep-PK endpoint (PK and organ toxicity of a human drug candidate) or an ADMET-AI endpoint (numbers): nothing is invented. Every compound has `null` (not compared, never agreement) with `activity_comparison.reason`; tests inject rules to prove the mechanism. Needs the PI's decision if a mapping is wanted.
- Step status (T452): three tallies counted in compounds; TSV `curated_compound_properties.tsv` (the 19-column TSV is unchanged).
- Contract: `models.py` -> `bgc.ts` -> `data_dictionary.md` (§7.Z, §10.A, §10.F to §10.I) -> `dataIngestion.test.mjs`; older reports load (new fields default null). Web: `utils/curatedProfile.ts` (the one reader), `CuratedCompoundProfiles.tsx` on the Bioactivity & Properties tab; tests with mutants. The panel is T606.
- Docs: `docs/bioactivity_properties.md` §2.4, `docs/pipeline_five_steps.md` §5.2, `docs/chemical_classification.md`, README, CLAUDE.md.

Live (copy of T603's NC_007199.1 tree, `$SCRATCH/T604/live.py`, ADMET-AI real in `funsuite-admet-ai`, Deep-PK stub): the Deep-PK stub was asked for 6 SMILES, all curated compounds (gliotoxin, fumiquinazolines A, C, D, pyripyropene A, fumisoquin C), none of the predicted scaffolds of BGC_007a and BGC_008 (their local mass 420.47 / 399.45 and QED are in `predicted_benchmark`); ADMET-AI profiled 8 of 8 SMILES (6 curated and the 2 benchmark scaffolds); gliotoxin lists five MIBiG bioactivities (antibacterial, antifungal, antioxidant, cytotoxic, inhibitor), the three fumiquinazolines cytotoxic; step `complete`.

Not done / found: MIBiG's references for the bioactivities are empty in the curated tables of this tree (`references: []` in `bgc_annotate.json` already: T597/T601 data, not lost here), so no reference could be listed; the field and the display carry them when a table has them. The five bioactivity propensity scores stay `not_computed`.
