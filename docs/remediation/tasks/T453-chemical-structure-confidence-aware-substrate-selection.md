# T453 · Chemical Structure: confidence-aware, fungal-aware A-domain substrate selection with explicit score types

**Status:** done (branch `t453-confidence-aware-substrate-selection`, this commit; base `origin/main` 78737f4e; pytest (5,961 passed), ruff (0), `npm test` (1,750 passed), `snakefmt`, `snakemake -n` and `npm run build` green; Af293 Chemical Structure run base vs branch and a headless-Chrome render of the BGC_045 / BGC_018 pages (light, dark, 1280, 390 px) done; FmqA is CALLED anthranilic acid and, because RAIChU draws an acid only as the first module, DRAWN with Ala: the record says why, card T469; the provisional 0.60 floor awaits T441)

**Feature:** Chemical Structure (A-domain predictor reconciliation)

Python · effort M · essential · audit issues C25, C29 (CHEM-01, CHEM-02) · depends on T243 (PARAS integration)

## Decided (board decision 56, 2026-10-28, answer Q7; development plan §7 "Q7, T453")

- **PARAS is default-on** (`funsuite chemical-structure --no-paras` turns it off, wired in the CLI, in Snakemake's `chemical_structure.paras.enabled` and in the web launcher, whose box is ticked by default and sent as `paras: false` when unticked) and **first in the order PARAS > antiSMASH > Stachelhaus-NN > MASPR**.
- Its **vote fraction has a provisional 0.60 floor**, recorded in `selection_basis`, to be replaced by T441's precision curve; the floor lives in `TOOL_DEFAULTS["substrate_selection"]` with a `version`.
- PARAS alternatives **under a vote fraction of 0.05 are dropped and the top 3 kept**; the full top 5 stays recorded (`metadata.paras_domain.ranked`).
- A PARAS **driver or env failure still stops the step**; a domain PARAS declines to call is recorded without a PARAS call (`null` substrate for that predictor) and the run continues.
- `score_type` per call: antiSMASH `none` (FunSuite constants), Stachelhaus-NN `match_rank`, MASPR `none`, PARAS `vote_fraction` (a monotone score, not a calibrated probability), PARASECT `interaction_probability`. **Two fields, `substrate_called` and `substrate_drawn`** (a data-model change). `implausible_for_taxon` is derived from the fungal entries of the pinned references: a review marker, never a veto. Constants and probabilities are never compared.
- **"For fungal genomes" (a choice of this card, not of the decision):** the pipeline has no taxon input (T458's taxdump reader is not on `main`), FunSuite is a fungal pipeline and a rule that guessed a taxon would be a second, unreviewed decision, so PARAS is on for every run and `--no-paras` is how a non-fungal genome opts out. The numbered decision of the card text ("config `chemical_structure.substrate_selection`") became a versioned `TOOL_DEFAULTS` constant with no config key, as the decision says ("the floor lives in `TOOL_DEFAULTS`, with a version").

## Why this card exists
`first_drawable_call` (`chemical_structure.py:3110`) takes the first call in a fixed rank order that RAIChU can draw, and PARAS is appended last (`:4405`, `:2301-2318`). Measured on Af293:
* FmqA (AFUA_6G12080, BGC_045, fumiquinazoline): antiSMASH `4clBza` confidence 1.0 (RAIChU: `**Unknown**`), Stachelhaus-NN `Ala` used in the assembly, PARAS `anthranilic acid` 0.915 kept only in `structure_alternatives` rank 2. Published chemistry: anthranilate + L-Trp + L-Ala.
* Across 18 A domains, PARAS differs from the chosen substrate at 10; at 8 its confidence is 0.10-0.26, where the current order is reasonable. Two are not: FmqA anthranilic acid 0.915 and BGC_035_NC_007198.1 alanine 0.653 against the chosen Pro.
* `confidence` is 1.0 for antiSMASH at 10 domains and for Stachelhaus-NN at 5, while PARAS reports a vote fraction.

Literature: Terlouw et al. 2026 (JACS Au, doi:10.1021/jacsau.5c01636) report about 70% (PARAS) and 66% (PARASECT) observed accuracy on fungal A domains versus about 23% for AdenPredictor, and a drop on taxonomy-stratified splits.

## Task
1. Add `score_type` to every predictor call: `vote_fraction` (PARAS), `interaction_probability` (PARASECT), `match_rank` / `none` (Stachelhaus-NN, antiSMASH, MASPR). Never compare across types implicitly.
2. Selection rule (config `chemical_structure.substrate_selection`, default documented as a numbered decision):
   * among drawable calls, prefer the one with the highest calibrated score when a calibrated score exists above a configurable floor (proposed 0.60, to be calibrated);
   * otherwise keep the present rank order;
   * record `selection_basis` per domain.
3. Emit a warning when the substrate used in the assembly differs from the headline call, and when a non-drawable call outranks a drawable one.
4. Plausibility flag: substrates absent from fungal NRPS chemistry (halogenated benzoates and similar) are marked `implausible_for_taxon` and never silently win.

## Acceptance criteria
* On Af293, BGC_045 module 1 resolves to anthranilate, or the run records why not; the diff of all 4 assembled SMILES is reviewed in the PR.
* Every predictor call carries `score_type`; no code path compares a constant with a probability.

## Validation / tests
Fixtures from the four assembled Af293 loci; a regression asserting selection on the FmqA call set. Against characterised fungal NRPS products, report how many assembled cores match the literature monomer set.

## Outcome

**What was built** (guide §4.3c, dictionary §7.O3 / §7.O4, `CLAUDE.md` "Which substrate the structure uses"):

- `src/funsuite_bgc_np/substrate_selection.py` (pure): the order, the floor, `select_substrate` (called / drawn / basis / warnings), `paras_alternatives`, `score_type_for`, `FungalSubstrateReference` (the marker). `models.py`: `PredictorCall.score_type` / `implausible_for_taxon` (a T243 `score_kind` is read into `score_type`), `SubstrateChoice`, `SubstrateSelectionBasis`, `ADomainFeature.substrate_called` / `substrate_drawn` / `selection_basis` (left out of an AT domain and of an older report). `defaults.py`: `TOOL_DEFAULTS["substrate_selection"]` (a `FIXED_SECTIONS` constant).
- `chemical_structure.py`: every call gets its `score_type`; `_select_substrates` after PARAS and before RAIChU, `_finalize_drawing` from RAIChU's own module records, `_not_drawn` for a record with no structure, `substrate-selection` warnings, `metadata.substrate_selection`; `RaichuRunner.map_substrate_at` / `STARTER_ONLY_SUBSTRATES` (an acid only as the first module: RAIChU raises an `AssertionError` otherwise, measured), `_resolve_selected`, `region_substrate_set_aside` (the region file's substrate is set aside only where the called substrate is drawable and different), 14 PARAS names added to `SUBSTRATE_MAP` (36 of PARAS's 37 are drawable; the names are verbatim in RAIChU's `metadata.txt`, checked); `assembly_alternatives.DomainCalls.to_raichu` (positional drawability for the alternatives). D19's `first_drawable_calls` / `substrate_source` are kept true (`top_call` is now the called call).
- PARAS default-on: CLI `--paras` / `--no-paras`, Snakemake (`paras_enabled`, `chemical_structure_paras_from_config`, `run_structure_prediction.py`, `config/config.yaml`, the integration config keeps it off), the web (`paras` defaults to true in the handler and the runner; `--no-paras` when unticked; the PARAS card is a result card, no longer `optIn`; the launcher's box is ticked by default).
- Web: `utils/substrateSelection.ts` (the one reader), `CatalyticDomainTable` ("Called Substrate", a "Drawn Substrate" column only while a structure was assembled, typed scores, the plausibility marker as words and a border, the note row), `AssemblyRibbon` (typed score and note beside the drawn monomer), `CoreRouteTable` (score type, marker, called / drawn lines); an older report renders as before (checked by serving the base run's report).

**Verification.** `ruff check src workflow tests`: 0. `pytest -m "not integration"`: 5,961 passed, 107 deselected, 0 failed (new: `tests/test_substrate_selection.py`, 37 tests and one `integration` check of the substrate map against RAIChU's `metadata.txt`, run by hand in `funsuite-raichu`: every mapped name is in the file and the two `acid` names are `STARTER_ONLY_SUBSTRATES`; the PARAS, alternatives, runner, server and workflow tests were updated for the new defaults). `npm --prefix web test`: 1,750 passed (new: `substrateSelection.test.mjs` over 8 real Af293 domains with 29 mutants, a T453 block of `frontendGuidelines.test.mjs`, a contract test of `dataIngestion.test.mjs`); `npm --prefix web run build`: green. `funsuite setup --check-only --tools paras` with `FUNSUITE_PARAS_ENV=~/miniforge3/envs/funsuite-paras` and `FUNSUITE_PARAS_DIR=<main>/third_party/paras`: `paras: ready` (read-only; the stored variable `FUNSUITE_PARAS_ENV` is not in the shell until the user's fresh activation, so a default run needs it exported or stored).

**Af293 acceptance (GCF_000002655.1, read-only source cloned three times with `cp -c`; `funsuite chemical-structure --skip-bgc-map --cpus 4` in `funsuite-raichu` through a wrapper that asserted the code under test: base `78737f4e`, base `--paras`, this branch's default).** Base 5.9 s and 0.84 GB, base `--paras` 21.1 s and 0.93 GB, branch default (PARAS on) 20.6 s and 0.93 GB. Routes, `structure_routes.tsv`, `stachelhaus_nn_predictions.tsv` and the 31 hint drawings are identical in the three runs (4 Assembled, 7 Partial, 11 Homology analog, 21 Class only, 8 Needs review, 2 Skipped). 18 A domains carry a selection (14 in the 4 Assembled records, 4 in Partial records where nothing is drawn): 7 are called by PARAS at or above 0.60 (6 drawn as called, FmqA drawn with the next drawable call) and 11 by the order of the other predictors (5 drawn as called, 2 drawn with the next drawable call, 4 in Partial records where nothing is drawn).

| BGC | domain | runner's headline | called (tool, number, type) | drawn | rule |
| :-- | :-- | :-- | :-- | :-- | :-- |
| BGC_015 | AFUA_3G12920 .1 | Trp (antiSMASH) | tryptophan (PARAS, 0.699, vote_fraction) | tryptophan | PARAS above floor |
| BGC_015 | AFUA_3G12920 .2 | Ala (antiSMASH) | alanine (PARAS, 0.700) | alanine | PARAS above floor |
| BGC_018 | AFUA_3G15270 .1 | Tyr (Stachelhaus-NN) | Tyr (Stachelhaus-NN, 0.5, match_rank) | Tyr | order |
| BGC_018 | AFUA_3G15270 .2 | dHpg (antiSMASH) | dHpg (antiSMASH, none) | Pro (Stachelhaus-NN, 0.7) | order; drawn differs; **implausible_for_taxon** (dHpg: only other taxa in the table) |
| BGC_035 | AFUA_5G12730 .1, .2, .3, .5 | Asn, Trp, Ile, Val | the same (antiSMASH) | the same | order |
| BGC_035 | AFUA_5G12730 .4 | Aad (antiSMASH) | Aad (antiSMASH, none) | Ser (Stachelhaus-NN, 0.6) | order; drawn differs (Step 2 has no name for `Aad`, as before) |
| BGC_035 | AFUA_5G12730 .6 | Pro (antiSMASH) | **alanine (PARAS, 0.653, vote_fraction)** | alanine | PARAS above floor; `region_substrate_set_aside` proline |
| BGC_045 | AFUA_6G12050 .1 | Ala (antiSMASH) | alanine (PARAS, 0.782) | alanine | PARAS above floor |
| BGC_045 | AFUA_6G12080 .1 (FmqA) | 4clBza (antiSMASH) | **anthranilic acid (PARAS, 0.915)** | Ala (Stachelhaus-NN, 0.6) | PARAS above floor; RAIChU draws an acid only as the first module and FmqA's is the second |
| BGC_045 | AFUA_6G12080 .2, .3 | Trp, Ala (antiSMASH) | tryptophan (PARAS, 0.875), alanine (PARAS, 0.817) | the same | PARAS above floor |

**The four assembled SMILES, base against branch:** BGC_015, BGC_018 and BGC_045 are byte-identical to base (and to base `--paras`); **BGC_035 changes**: module 6 (AFUA_5G12730 .6) is drawn with alanine (PARAS 0.653, at or above the provisional floor) in place of the antiSMASH proline the region file had resolved (base `NC(=O)C[C@H](NC(=O)[C@H]1CCCN1C(=O)[C@@H](NC(=O)[C@@H](NC(=O)[C@@H]4[C@@H](C)CC)CO)C(C)C)C(N[C@@H](C(N4)=O)Cc(c[nH]3)c2c3cccc2)=O`, branch `OC[C@H](NC3=O)C(N[C@H](C(N[C@@H](C(NC(=O)C[C@H](N)C(N[C@@H](C(N[C@H]3[C@@H](C)CC)=O)Cc(c[nH]2)c1c2cccc1)=O)=O)C)=O)C(C)C)=O`). This is the audit's second review case and the one place the new rule moves a structure: **review it** (the floor is provisional; with a floor above 0.653 the structure would not change). The eight PARAS calls under 0.30 leave the present order alone, as the audit asked.

**BGC_045 module 1 (FmqA):** *called* anthranilic acid, *not drawn with it*: RAIChU 1.0.2 raises an `AssertionError` for an `acid` substrate at any module but the first (reproduced with the bare API: `['alanine','anthranilic acid','tryptophan','alanine']` fails, `['anthranilic acid','tryptophan','alanine']` draws), and FmqA's first module is the second of the locus because FmqC (`AFUA_6G12050`) lies before it. The first version of this change let the call through and BGC_045 lost its structure (3 of 53 BGCs with a SMILES); the position-aware mapping (`map_substrate_at`) keeps the structure and the record says why in `selection_basis.reason` (`RAIChU draws anthranilic acid only as the first module of a line, and this module is not the first`). Whether the line should start at FmqA is a collinearity question: card T469 (part 1, a decision).

**Not done / limits, stated.** (1) `implausible_for_taxon` is read from the Stachelhaus table alone (MIBiG 4.0 and FunBGCs hold no per-domain substrate as built): `anthranilic acid` and the halogenated benzoates carry no flag and `Orn` / `N5-hydroxyornithine` are marked: T469 part 2. (2) The floor is provisional (T441). (3) A `--maspr-output` file's MASPR calls now come after antiSMASH's and Stachelhaus-NN's (decision 56's order), a change for users of that option: the tests that encoded the old rank were rewritten. (4) The `stachelhaus_nn_predictions.tsv` export is unchanged (it lists the runner's headline); the selection is in the report. (5) The web's "Not requested (opt-in)" line still prefixes PARAS (it names PARAS among the tools a run left out, with a sentence that says PARAS is on by default and why a run lacks it): the prefix is the shared component's and T455 edits the same views, so it is left; the Explorer, funnel and the BGC-MAP card are untouched; BGC-MAP was skipped in every run (`--skip-bgc-map`: it needs 38-50 GB on a whole sample).
