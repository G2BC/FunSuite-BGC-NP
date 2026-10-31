# T602 · Chemical Structure: curated compounds become the structures of record for reliable matches; predictions are kept for benchmarking

**Status:** done (branch t602-curated-structures-of-record, base t601-curated-match-facts; unit tier, web tests and build green; verified live on a copy of results/NC_007199.1 (BGC Annotate as re-derived from cache by T601, Chemical Structure's report as it is in the tree, no tool run): acceptance 1, 2 and 3; not verified: a full Snakemake run (dry run only), a web job through the real server and Chrome rendering of the note and the badge (SSR render tests only), Step 5's Deep-PK on a real tree (stub client), a whole-genome tree)

**Feature:** Chemical Structure · `structure_routing.analog_hits` · curated pack 2026-10-30, lane Chemistry

Python · effort L · depends on: T601, T453, T455

## Why this card exists

The run of NC_007199.1 (2026-10-29, current code before T473) shows curated chemistry discarded in all four curated loci:

| BGC | curated compound(s) | Step 3 | Tanimoto (Morgan-2) to curated |
| --- | --- | --- | --- |
| BGC_007a gliotoxin (MIBiG 12/12, FunBGCs 12/12) | C13H14N2O4S2 | assembled cyclic Phe–Trp–Ser, C23H24N4O4 (420.47 Da) | 0.105 |
| BGC_008 fumiquinazolines (5/5, 5/5) | C24H21N5O4 / C24H23N5O4 | assembled peptide C20H25N5O4 | 0.240 |
| BGC_009 pyripyropene A (9/9, 9/9) | C31H37NO10 | none (B_CLASS) | — |
| BGC_003 fumisoquin (FunBGCs 7/7) | (name) | none (A_PARTIAL) | — |

`analog_hit[*].structure` is null by design ("by name only", T229 / decision D4). Steps 4 and 5 then classify the two wrong scaffolds and send them to Deep-PK.

## Decided

**The architecture (the user, 2026-10-31, answer "Join after both"; binding).** The curated match is decided in BGC Annotate (T598 to T601), which runs side by side with Chemical Structure (decision 30: Chemical Structure never reads BGC Annotate; Steps 4 and 5 had no DAG edge to it, card T349). So **Chemical Structure keeps predicting in parallel, unchanged** (its prediction is the benchmark), and **a join runs when both have ended**: it sets each record's `structure_of_record`, `curated_structures[]`, `superseded_by_curated` and the curated module substrates and writes `curated_vs_predicted.tsv`. **Chemical Classification and Bioactivity & Properties then run on the structure of record**, so they wait for BGC Annotate: the new edge of card T349 is deliberate (`pipeline_steps.STEPS`, `web/src/utils/steps.ts`, the Snakemake rule `chemical_classification`, the web runner, and the pins of `tests/test_annotation_export.py` say so). Recorded in `docs/pipeline_five_steps.md` §5.2.

Choices of this card (the card left them to the builder):

- **The join is its own command, `funsuite curated-join <sample>`, and its own Snakemake rule `curated_join`**, not the first thing Step 4 does: Step 4's rule runs in `bgc_mac_map.yaml`, which would then need RDKit and BGC Annotate's report; the join has no tool; a rule of its own keeps the edge visible. Steps 4 and 5 still call `curated_join.ensure_join` (the join is made when both reports exist and it is missing or stale), so a tree run by hand is joined too.
- **The join writes `chemical_structure/structure_of_record.json` and `curated_vs_predicted.tsv`** (`step_reports.STRUCTURE_OF_RECORD_REPORT`, `CURATED_VS_PREDICTED_TABLE`): files of their own beside Chemical Structure's report, never inside it. `TierAStructurePrediction` gains the five fields (`structure_of_record`, `curated_structures`, `superseded_by_curated`, `curated_substrate_calls`, `curated_architecture`) with a wrap serializer that leaves them out when None, so Chemical Structure's own report is byte for byte what it was; the server's merge (`merge_step_reports`) puts the join into the dataset's `structure_prediction` (a stale join, made from other reports than the tree's, is a warning and is not merged: the join records the sha256 of the two reports).
- **`curated` needs a structure.** An S1 record whose compounds have none (T597 found none) has basis `predicted` (or `none`) with the compound names and the reason, never an invented structure; `curated_analogue` is S2 with the claim `curated_analogue` (D-C2), and the reversion `analog_of` gives `predicted`.
- **No predicted scaffold of a curated BGC goes to an external service (D-C1).** For a superseded BGC Step 4 skips ClassyFire and Step 5 skips Deep-PK for the predicted scaffold (`metadata.withheld.classyfire` / `.deeppk`, the reports count them); NP-Classifier, PIKAChU and ADMET-AI are local and still read it as the benchmark. No curated structure is sent anywhere by this card: classifying and profiling the curated compounds is T603 and T604.
- **Curated module substrates are recorded beside `predictor_calls`, not in them** (`curated_substrate_calls`, `curated_architecture`): the card's task 4 asked for `curated:mibig` calls ranked first in `predictor_calls`, but the prediction is the benchmark and Chemical Structure's report is never rewritten; the calls carry `score_type` `curated`, `rank` 1. They exist only where the curated A domains equal the predicted ones in number and gene order (a conservative rule); S3 stores no module. Feeding them to RAIChU for the alternatives of S2 and S3 records needs a re-assembly the join cannot run (root env, no RAIChU): card T617.

## Task

1. `structure_of_record` on every record: `basis` = `curated` (S1), `curated_analogue` (S2, if D-C2 = A), `predicted` or `none`; the compound ids it holds (T601); the reason.
2. `curated_structures[]`: the T601 compounds with structures, each with `structure_origin: curated:<source>:<accession>` and its label.
3. Prediction is unchanged. RAIChU and the routes still run, and `predicted_structure_smiles` keeps its meaning (constraint 6). For a `curated` record the prediction is `superseded_by_curated: true` and is offered to the benchmark only.
4. **Curated module substrates.** For an S1–S3 NRPS match whose module architecture matches (same module count and order on the paired genes), MIBiG's A-domain substrates enter `predictor_calls` as `curated:mibig` with `score_type: curated`, ranked first. They feed the alternatives on S2–S3 records. Measured on NC_007199.1 after T453: FmqA's first A domain is *called* anthranilic acid (PARAS vote fraction 0.915, `substrate_called`) but *drawn* as Ala (Stachelhaus-NN, `substrate_drawn`, `first_drawable_call`), because RAIChU has no anthranilate unit (`raichu_substrate: null`; open card T469 part 1). For an S1 locus the curated structure supersedes the drawing; for S2–S3 loci the curated module record supplies the substrate with its SMILES (MIBiG BGC0000355 module 1).
5. **Benchmark output** `curated_vs_predicted.tsv`: for every record with both, formula agreement, skeleton agreement and Tanimoto between predicted and curated structures. This is a free structure-engine validation (no threshold claimed).
6. Fix the docstrings that say no structure is downloaded or recorded (`structure_routing.analog_hits`, `chemical_structure.py` module text).

## Acceptance

1. NC_007199.1: BGC_007a, BGC_008 and BGC_009 have `basis: curated` with their MIBiG structures. BGC_003 has `basis: curated` with fumisoquin C's PubChem structure (`structure_source: pubchem_name`, if D-C4 = A). BGC_007b is not gliotoxin.
2. `curated_vs_predicted.tsv` reproduces the 0.105 and 0.240 values for BGC_007a and BGC_008.
3. Every predicted field of the base run is byte-identical except the new ones.

Verify: unit tier; Af293 Step 3 re-run from cached Step 2.

## Outcome

Built (branch `t602-curated-structures-of-record`, base `t601-curated-match-facts`):

- `src/funsuite_bgc_np/curated_join.py` (new): `decide_structure_of_record`, `curated_structures_of`, `curated_substrate_calls`, `build_join`, `benchmark_rows`, `run_curated_join`, `read_join` (stale join refused: `StaleJoinError`), `ensure_join`, `superseded_by_curated`, `join_payloads`; `consolidation/models.py` (`StructureOfRecord`, `CuratedStructure`, `CuratedSubstrateCall`, `CuratedArchitecture`, `StructureOfRecordEntry`, `StructureOfRecordReport`, the five optional fields of `TierAStructurePrediction`), `step_reports.py`, `defaults.py` (`TOOL_DEFAULTS["curated_join"]`, a `FIXED_SECTIONS` constant), the command `funsuite curated-join` (`cli.py`).
- Order: `pipeline_steps.STEPS` (Step 4 after Steps 2 and 3), `workflow/rules/curated_join.smk` + `workflow/scripts/run_curated_join.py`, `chemical_classification.smk` (input `join`), `Snakefile` (target), `merged_dataset.smk`, the web runner (`_run_chemical_steps` waits for the BGC Annotate thread, joins, then starts Step 4; the T266/T305 stop semantics are unchanged: a BGC Annotate failure while the branch waits fails the job with its reason, a cancel ends the branch).
- Steps 4 and 5 (`chemical_classification.py`, `bioactivity_properties.py`): `ensure_join`; ClassyFire and Deep-PK never see the predicted scaffold of a curated BGC; each record carries `metadata.structure_of_record`; the Step 4 report records `metadata.curated_join`.
- Web: `types/bgc.ts`, `utils/structureOfRecord.ts` (the one reader), `components/structure/StructureOfRecordNote.tsx` (the basis, the reason, the curated structures as text with their origin, the substrates; for a superseded prediction, that it is a benchmark and not the chemistry of the cluster), a "Benchmark prediction" badge on the gallery card, `steps.ts`; the drawing of a curated structure and the panel are T606.
- Docstrings fixed (`structure_routing.analog_hits`, `AnalogHit`, `chemical_structure.py`, `docs/chemical_structure.md` §4.10, data dictionary §7.S); docs: `docs/pipeline_five_steps.md` §5.2, `docs/chemical_structure.md` §4.14, `docs/data_dictionary.md` §7.B, §7.Y to §7.Z2, README, CLAUDE.md, `docs/bgc_annotate.md`.
- Tests: `tests/test_curated_join.py` (34, synthetic records), Step 4 and Step 5 tests, the pins of T349 and the web runner's order tests rewritten for the new edge, `web/src/tests/structureOfRecord.test.mjs`, the contract test, the one-reader and wiring scan with mutants in `frontendGuidelines.test.mjs`, an SSR render in `resultStates.test.mjs`.

Live (a copy of `results/NC_007199.1`, no tool run): the join gives BGC_003 (fumisoquin C, `curated:pubchem_name:FBGC00189`), BGC_007a (gliotoxin, `curated:mibig:BGC0003307`), BGC_008 (fumiquinazolines A, C and D) and BGC_009 (pyripyropene A) basis `curated`; BGC_007b is an S3 match (terpestacin-like), `none`, not gliotoxin; `curated_vs_predicted.tsv` has 4 rows and reproduces the Tanimoto 0.105 (gliotoxin, C23H24N4O4 against C13H14N2O4S2) and 0.240 (fumiquinazoline A, C20H25N5O4 against C24H23N5O4; C 0.185, D 0.173); Chemical Structure's report is byte for byte unchanged (sha256 before and after); Step 4 on the copy asked ClassyFire about none of the two predicted structures of curated BGCs; the merge puts the join into the dataset. BGC_008's curated module architecture does not match the prediction (3 curated A domains on one gene against 4 predicted on two), so it gets no curated substrate call and says why.

Not done: the drawing of the curated structures, the Chemistry panel and the per-compound classification and profiling (T606, T603, T604); re-assembly with the curated substrates for S2 and S3 (T617).
