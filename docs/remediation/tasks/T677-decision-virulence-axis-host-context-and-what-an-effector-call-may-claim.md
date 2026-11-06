# T677 · Decision card: the virulence axis, host context, and what an effector call may claim

**Status:** done (branch `t677-t689-virulence-resistance-foundation`, with T689; the vocabulary, the policies, `host_context` on every path and the decisions in `docs/bgc_annotate.md` §32; verified by the unit tier, `npm --prefix web test` and `run build`, ruff, snakefmt, `snakemake -n` and a headless-Chrome check of the launcher; the lane cards T678-T688 still build every annotator, asset, reconciliation and panel)

**Feature:** BGC Annotate (Step 2) · virulence submodule (the whole submodule depends on this card)

This card settles the four questions that fix the shape of the virulence submodule (T678–T688). Nothing else in
the E-track should be built before it is decided, because each answer changes the data contract.

## Why this card exists

The user's requirement is a submodule that deep-annotates effector genes and other virulence-related genes, for
Pezizomycotina including **human and animal pathogens** (the user, 2026-11-04). The review commissioned for this
pack (`effector_review.md`, §5.5–§5.7, §10.3, §11) establishes that the evidence that works for plant-pathogenic
Pezizomycotina and the evidence that works for human/animal-pathogenic Pezizomycotina are largely disjoint, and
that the field's classifiers are plant-pathogen artefacts. Three facts drive the decisions below.

## Evidence

- **PHI-base's only effector vocabulary term is `effector (plant avirulence determinant)`.** Measured on the
  pinned release (PHI-base 4.19, `releases/phi-base_v4-19_2026-02-27.csv`, 40,398,816 bytes): of 2,473 fungal
  interactions with animal hosts, **2** carry that label. The whole experimentally validated Pezizomycotina
  effector set is **151 proteins over 33 species** (611 interactions).
- **The Pezizomycotina virulence signal is an order of magnitude larger than the effector signal.** Within
  Pezizomycotina: `reduced virulence` 4,025 interactions, `unaffected pathogenicity` 2,602, `loss of
  pathogenicity` 790, `effector` 611, `increased virulence` 311, `lethal` 142.
- **Mammalian-host Pezizomycotina material exists but is small:** 372 interactions over **258 distinct
  proteins** in 13 species, **0** effector-labelled, of which 182 carry `reduced virulence` or `loss of
  pathogenicity`.
- **Exactly two of the reviewed predictors were trained on human-pathogen material** (FungalRV, adhesins, 2011;
  FunVFPred, *Candida*, 2026). EffectorP 1/2/3, Predector, ApoplastP, LOCALIZER, deepredeff, EffHunter,
  WideEffHunter, FunEffector-Pred, Effector-GAN, DeepEffector, EffectorO and POOE are plant-pathogen trained.
  ApoplastP's positive class is the plant apoplast; LOCALIZER's destinations are plant chloroplast,
  mitochondrion and nucleus. Neither has a meaning for an *Aspergillus fumigatus* or *Trichophyton* protein.
- **There is no independent third-party benchmark of fungal effector predictors**, and no EffectorP 4
  (`effector_review.md` §4.1, §10.1).
- FunSuite's approved role list (`docs/bgc_annotate.md` §4.3, decision 38) is **functional**: it says what a
  gene does in a cluster. The MIBiG gene-function enum it maps has no effector or virulence category.

## Decision

**D1 · Is "effector" a role?**

- **A (recommended):** **No.** Effector and virulence status are carried as typed evidence rows (§4.1) and a new
  gene-level `virulence` block, **alongside** the role, never replacing it. A gene can be `tailoring` in a BGC
  *and* virulence-associated; a Starship cargo gene can be virulence-associated with role `unknown_conserved`.
  Rationale: "effector" is a statement about host interaction, not about a gene's function in a cluster, and
  the approved roles are functional. The existing `localization` / `secretion_class` design (T275, T481) is the
  precedent: a recorded property that never sets a role.
- **B:** add a role `virulence_associated` to the approved list. Defensible wording if a role is ever wanted —
  it matches what PHI-base records and it works on both host tracks — but it collides with the biosynthetic
  roles on exactly the genes that matter most (a BGC tailoring enzyme that is also a virulence determinant).
- **C:** add a role `effector`. **Not recommended under any reading of the evidence:** 0 of 372 mammalian-host
  Pezizomycotina interactions carry the effector label, so the role would be undefined for half the user's
  declared scope.

**D2 · Host context as an input.**

- **A (recommended):** a sample-level parameter `host_context` ∈ `plant` | `animal` | `both` | `unknown`,
  default `unknown`, recorded in `metadata`. Plant-host-specific tools (EffectorP, and ApoplastP/LOCALIZER if
  ever added) run only under `plant` or `both`; animal-track tools only under `animal` or `both`. Under
  `unknown` only the host-agnostic layers run, and the gated tools are recorded `not_requested, "host context
  undeclared"` — a visible, explainable absence.
- **B:** infer the host from the organism. Rejected in the review: *Fusarium oxysporum* is in PHI-base with both
  plant (339) and mammalian (13) host interactions, and lifestyle inference from genome content is an open
  research problem, not a pre-flight step.
- **C:** run everything and let the user judge. This is the failure the submodule exists to prevent: an
  ApoplastP probability on a *Trichophyton* protein is not weak evidence, it is a type error.

**D3 · The strength ceiling on classifier output.**

- **A (recommended):** every effector/virulence **classifier** output (EffectorP 3.0, FunVFPred, FungalRV) is
  capped at **E4** and may never set a role, under the existing P3 (`ml_prediction` never sets a role alone).
  A physico-chemical SSCP heuristic (small, secreted, cysteine-rich) is **E5** by definition. Curated-reference
  homology (PHI-base) and domain/family evidence keep their normal E1–E3 strengths.
- **B:** allow a classifier above E4 once calibrated locally. Available later as a policy bump if T688's
  measurements support it; not at first release, because the three facts behind the cap (no independent
  benchmark; sub-25 % precision at realistic prevalence; training positives overlapping the evaluation
  material) are not changed by a local calibration.

**D4 · Which parts are default and which opt-in. — ANSWERED by the user, 2026-11-04: run as default.**

Every annotator of this submodule runs on the **default** path; none is opt-in. That is T679 (PHI-base
homology), T680 (family evidence), T681 (the secretome gate), T682 (EffectorP 3.0), T683 (FunVFPred) and T685
(Starship cargo position). The implementing cards are written to this answer and the earlier opt-in wording is
withdrawn.

Two consequences the implementation must respect, neither of which the answer changes:

- **Default does not mean ungated.** T682 and T683 still run only under the `host_context` D2 allows, and under
  `unknown` they record `not_requested, "host context undeclared"`. Running by default makes the *absence*
  explicit on every run, which is the stronger outcome.
- **A licensed tool cannot be default in the strict sense.** TargetP 2.0 (T681) is distributed on the DTU
  academic licence like SignalP 6, so it follows the existing licensed-tool pattern (T293): installed from the
  user's own copy, "not installed (licensed, optional)" at pre-flight when it is absent, and the run records
  the reason. Everything else is verified at pre-flight like any default annotator.
- `funsuite setup` therefore installs the EffectorP 3.0 + WEKA 3.8.4 assets and the FunVFPred weights
  unconditionally. Both are small and CPU-only, so the cost is install footprint, not runtime.

## Task (after the decision)

1. Record the answers as a board decision and write them into `docs/bgc_annotate.md` §1 (scope), §4 (the
   vocabulary additions), §5 (the level rules) and a new section for the submodule.
2. `annotation_vocab.yaml` gains the feature types the E-track cards own (T679, T680, T682, T683, T685 —
   including T685's BGC-scope `starship_cargo_bgc`) in one versioned bump, with each card named as owner.
3. `host_context` is added to the sample metadata, the CLI, the Snakemake config and the web launcher, with the
   pre-flight recording it in every run's `metadata`.
4. The default annotator table of `docs/bgc_annotate.md` §8 gains `phibase`, `virulence_families`,
   `effector_predict` and `funvfpred`; none is listed under "Opt-in".

## Files

`docs/bgc_annotate.md`, `src/funsuite_bgc_np/annotation_vocab.yaml`,
`src/funsuite_bgc_np/resources/annotation_policies.yaml`, `src/funsuite_bgc_np/consolidation/models.py`,
`web/src/types/bgc.ts`, `docs/data_dictionary.md`, `tests/test_annotation_contract.py`.

## Acceptance

The decision is recorded; no E-track card is opened before it is.

Verify: `python -m pytest -m "not integration" -q`; `ruff check src workflow tests`; `npm --prefix web test`; `npm --prefix web run build` (web cards only).

## Board import (2026-11-04)

Imported by the board on 2026-11-04 (decision 79). The pack's provisional ids moved by ten, because T667 and T668 were already board cards: pack T667 is board **T677**, and every pack id in this file is the board's. The pack's README, the two reviews and the measured tables are in [`../claude_science_pack_2026-11-04/`](../claude_science_pack_2026-11-04/README.md); `effector_review.md` and `resistance_review.md` are the reviews the card cites.

**Run together with T689 as ONE foundation branch.** Both tracks then run as parallel lanes, and two vocabulary or policies bumps made side by side would clash. The foundation makes one vocabulary bump that declares every feature type of both tracks, each with the card that owns it (virulence: `phi_hit` T679, `virulence_family` T680, `effector_prediction` T682, `virulence_prediction` T683, `starship_cargo_position` and `starship_cargo_bgc` T685; resistance: `bacterial_amr_model_hit` T690, `self_resistance_candidate` and `bgc_colocation` T692), and one policies bump with T689's P6.

**Decision 79, T677 D3 = B (the user, against the recommendation: "Allow > E4 once calibrated").** A classifier row starts at its cap (EffectorP 3.0 E4, FunVFPred E5) and reconciliation raises it, with no further decision, to the level T688's measured constants give for that classifier and host track once they exist; until they exist the starting cap holds, and T688's release-gate test enforces that. A classifier still never sets a role (P3), and nothing on the virulence axis touches the role (D1).

**Licensed tools changed since the pack was written.** D4's "not installed (licensed, optional)" is gone: since T668 (board decision 77; on `main` through the recovery of 2026-11-04) `funsuite setup` first asks which licensed tools to use, a tool chosen is required and one not chosen is `not_requested` "not chosen at setup". TargetP 2.0 joins that list (T681).

`host_context` reaches every path: the CLI, the Snakemake config (`CONFIG_SECTION_KEYS` and the parse-time check), the web job and the launcher, and every run's `metadata`. Say how a batch gives it per sample: the curated-Starship batch (`scripts/starbase_batch`) passes none today, so its runs are `unknown`.

## Decided

Decided by the user on 2026-11-04 (decision 79):

- **D1 = A:** effector and virulence status are an axis beside the role (typed evidence rows and a gene-level `virulence` block); "effector" is not a role.
- **D2 = A:** `host_context` is an explicit sample parameter, `plant` | `animal` | `both` | `unknown`, default `unknown`, recorded in every run's `metadata`.
- **D3 = B** (against the recommendation): a classifier may rise above its starting cap once T688's local calibration exists (see the import note).
- **D4:** answered before the import: every annotator of the submodule runs by default, host-gated where its positive class needs a host.

## Outcome

Built as ONE foundation branch with T689 (`t677-t689-virulence-resistance-foundation`, based on `vr-pack-base`): both lanes (virulence, resistance) start from it.

**What changed**
- `annotation_vocab.yaml` 1.23.0 to **1.24.0**: five annotators declared (`phibase` T679, `virulence_families` T680, `effector_predict` T682, `funvfpred` T683, `self_resistance` T692; all `default: true`, each `built: false`) and nine feature types (`phi_hit`, `virulence_family`, `effector_prediction`, `virulence_prediction`, `starship_cargo_position`, `starship_cargo_bgc`, `bacterial_amr_model_hit`, `self_resistance_candidate`, `bgc_colocation`), each with its scope, evidence class and owner. `resistance_candidate` is **retired** by T689 (FunARTS is not wrapped; it never had an annotator, so no report can hold a row of it). The contract gained the optional annotator key `built: false` (`AnnotationVocabulary.unbuilt_annotators`), which keeps a declared-but-unbuilt annotator out of the registry, the default list and the web's list; the card that builds one deletes the line (a test fails while the registry and the file disagree).
- `resources/annotation_policies.yaml` 1.33.0 to **1.34.0**: P6 rewritten (T689 D3), all nine types in `never_informs_level`, starting caps in `caps` (`virulence_prediction` E5, `bacterial_amr_model_hit` E5, `starship_cargo_*` E5, `self_resistance_candidate` E3, `bgc_colocation` E4; `effector_prediction` E4 by P3). No P19 (T686).
- `host_context` (`plant` | `animal` | `both` | `unknown`, default `unknown`; `src/funsuite_bgc_np/host_context.py`): `funsuite bgc-annotate --host-context`, Snakemake `bgc_annotate.host_context` (`CONFIG_SECTION_KEYS`, parse-time check, `config/config.yaml`, `config/README.md`, rule param, strategy, script), the web job JSON string (HTTP 400 otherwise), the launcher's labelled list; handed to every annotator in `AnnotatorContext.options["host_context"]`, recorded in `metadata.host_context` and in a web job's `metadata.parameters.bgc_annotate.host_context`.
- Docs: `docs/bgc_annotate.md` (§1 item 7, §3.4, §4 intro and §4.1 rows, §5 rule 7, §6.2 P6, §8 tables, §9.1 the FunARTS verdict with its six evidence items, new §32 virulence and §33 resistance), `docs/data_dictionary.md` §8.J and the `host_context` fields, `README.md`, `CLAUDE.md`, `config/README.md`.
- Tests: new `tests/test_virulence_resistance_foundation.py` (40 tests), `tests/test_server.py` (host_context request), `web/src/tests/frontendGuidelines.test.mjs` (the launcher list, 2 tests with 30 mutants); version pins in three tests loosened to minimums, `web/src/tests/annotationRecord.test.mjs` and `annotateStates.test.mjs` skip `built: false` annotators.

**Nothing of either submodule is built beyond the declarations and `host_context`.** The batch (`scripts/starbase_batch`) was not changed: it passes no host context, so its runs are `unknown`; a per-sample host would need a table of hosts per Starship that does not exist.
