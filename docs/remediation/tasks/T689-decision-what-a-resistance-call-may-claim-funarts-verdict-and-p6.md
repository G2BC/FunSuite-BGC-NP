# T689 · Decision card: what a resistance call may claim, the FunARTS runtime verdict, and the P6 rule (supersedes T288)

**Status:** done (branch `t677-t689-virulence-resistance-foundation`, with T677; P6 rewritten, the R1 / R2 / R3 types declared, `resistance_candidate` retired, the FunARTS verdict and its six evidence items in `docs/bgc_annotate.md` §9.1 and §33; T288 was marked superseded by the import; the lane cards T690-T696 still build every annotator, asset, block and panel)

**Feature:** BGC Annotate (Step 2) · resistance submodule (the whole submodule depends on this card)

Settles the R-track and closes T288. T288 ("LATER: self-resistance targets with FunARTS") was written on
2026-10-19 on the assumption that FunARTS would be wrapped and that its support could feed P6. The review
commissioned for this pack (`resistance_review.md`) measured what FunARTS actually ships, and that assumption
does not survive the measurement.

## Why this card exists

P6 currently reads: *"`resistance_immunity` needs a confirmed E1 reference whose own role is resistance (or
FunARTS support, T288, when built)."* The parenthesis has to go or be replaced, and what replaces it decides
the whole submodule.

## Evidence

All measured for this pack; the full working is in `resistance_review.md` §4, §6 and §9.

**1. FunARTS's known-resistance criterion is bacterial Resfams.** `knownresistance.hmm`, extracted from the
distributed FunARTS reference bundle, holds **137 profiles**, of which the **123 Resfams core clinical-AMR
profiles are an exact subset**, plus 14 additions. Six of the additions (DNA gyrase B, topoisomerase IV,
bacterial RNA polymerase, Qnr pentapeptide repeats, `rpoB`, `dnaN`) describe proteins that **do not exist in a
fungus**. There is **no CYP51/ERG11, no FKS1, no SDH, no β-tubulin and no fungal PDR/CDR** in the set.

**2. Run on fungal proteins at its own threshold, it finds almost nothing, and what it finds is wrong.**

| Protein set | Proteins | Flagged | Profiles that fired |
|---|---|---|---|
| *Rickiella edulis* proteome | 11,077 | 7 (0.06 %) | `ABC_efflux`, `msbA` only |
| MIBiG 5.0rc1 Ascomycota BGC proteins (427 clusters) | 3,949 | 13 (0.33 %) | 10 ABC transporters + 3 MBL-fold **biosynthetic** enzymes |
| 138 curated Starship elements | 3,352 | 1 (0.03 %) | `ABC_efflux`, `msbA` |

The three metallo-β-lactamase-fold hits are **AFUA_4G00220** in the *A. fumigatus* endocrocin cluster and
**FVEG_12526** in the *Fusarium verticillioides* fusaric acid cluster — cluster-resident biosynthetic enzymes,
not β-lactamases.

**3. FunSuite is already carrying this signal, unlabelled.** antiSMASH 8 runs the **same 123 profiles**
(`hmmscan --cut_ga`), maps every hit to `GeneFunction.RESISTANCE`, and applies **no taxon gate**. The Resfams
database is already on disk in antiSMASH's directory (20.1 MB, 123 profiles, plus a 21.7 MB pressed index),
installed and version-pinned with antiSMASH itself.

**4. There is no fungal benchmark.** MIBiG 4.0 and 5.0rc1 each carry **43 `Resistance/immunity` gene
annotations across 25 active BGCs** (21 with experimental evidence). **Every one of the 25 producers is
bacterial**; zero overlap with the 427 Ascomycota entries. The only fungal evaluation data are FunARTS's 13
positive controls, on which strict recall of the duplication-plus-proximity signal is **2/13**, and FRIGG's 72
families. No tool in the lineage reports a precision figure or uses a negative set.

**5. FunARTS as a runtime fails the project's asset rules.** GPL-3.0; one release, **v1.0.0, 13 Nov 2023**; last
commit **Feb 2024**; no PyPI and no Bioconda package; a **6,572 MB linux/amd64-only** image (so Rosetta on the
project's Mac); **antiSMASH 6.1.1 pinned**, against FunSuite's antiSMASH 8; and a **397,579,876-byte** reference
bundle at an **unversioned URL with no published checksum** (the review hashed it: sha256 `158c3e6d…83e47b`,
stable since 2023-11-10). It has **no phylogeny module** — ARTS-DB 2.0 records `N/A` for fungal HGT. Its core
set is BUSCO `ascomycota_odb10` (**1,706 markers**), which is why four of its own thirteen controls missed.

**6. Every criterion it applies can be reproduced from assets FunSuite already has or can pin cleanly**
(`resistance_review.md` §9.4): BGC proximity is an interval operation on data in hand; the known-resistance
models are antiSMASH's own Resfams copy; core-gene duplication is HMMER 3.4 plus a BUSCO lineage dataset and
arithmetic — correctly labelled a FunSuite heuristic, not a reimplementation of a wrapped tool's algorithm.
Class-level odb12.2 sets are **3,424–4,064 markers** against FunARTS's 1,706, and are pinnable by the MD5s in
the BUSCO `file_versions.tsv` manifest.

## Decision

**D1 · The three claims, kept apart.** Recommended: **A**, adopt the R1/R2/R3 separation as the submodule's
spine, each with its own evidence class, because the evidence model collapses if they share one.

| | Claim | Evidence class | Max level unaided | May set `resistance_immunity`? |
|---|---|---|---|---|
| **R1** | resembles a known resistance determinant | `bacterial_amr_model_hit` | **E5** | **No** |
| **R2** | duplicated core/essential gene inside a BGC | `self_resistance_candidate` | **E3** | **No** — it flags the cluster, not the gene's role |
| **R3** | is the self-resistance target of this cluster's product | — | not computable | Only from a characterised reference (today's P6) |

**D2 · FunARTS as a runtime.** Options: **A (recommended)** — do not wrap it; build the criteria natively
(T691–T693) and record the verdict with the measurements above. **B** — wrap the container anyway, accepting
6.57 GB under emulation, an antiSMASH 6 pin conflicting with the pipeline's antiSMASH 8 and an unversioned
asset. **C** — defer until the authors publish the antiSMASH 8-compatible version used for ARTS-DB 2.0.
Under A, T288 is closed as superseded and this card records why, so the decision is not revisited blindly.

**D3 · The P6 parenthesis.** Options: **A (recommended)** — delete "or FunARTS support, T288, when built" and
replace it with: *`resistance_immunity` needs a confirmed E1 reference whose own role is resistance. No
computational duplication, proximity or AMR-model signal sets this role; such evidence populates the BGC-level
resistance-candidate block (T694) and the gene's `self_resistance` fields, never the role.* **B** — let a
duplication hit at E3 set the role. Rejected: the same observation is consistent with self-resistance, with
biosynthetic recruitment and with ordinary paralogy, and letting it set a role converts a prioritisation
heuristic of unmeasured precision into an annotation downstream steps will trust.

**D4 · Clinical antifungal resistance.** Options: **A (recommended)** — keep it out of this module entirely,
and keep the two phenomena verbally and structurally separate (T695). **B** — add it as a separate annotation
with its own evidence class and its own licence conversation. FungAMR is the only current, pinnable-format
resource (35,792 rows, 95 species) but **59.9 % of its rows carry negative confidence scores**, Pezizomycotina
genera are **6.9 %** of rows, and it and ChroQueTas v1.0.1 are **CC BY-NC-ND 4.0** (verified from their LICENSE
files), which blocks vendoring in an AGPL distribution. MARDy and AFRbase are unverified as maintained,
licensed, downloadable assets.

**D5 · Single-element Starship input.** Recommended: **A** — on a Step 0 single-sequence input the second
allele is not in the input, so the two-allele test is **undefined, not negative**. R2 records
`not_assessable: single_sequence_input` and emits no candidate. **B** — run it against the host assembly when
one is available; possible later, but it changes the unit of analysis and needs its own card.

## Task (after the decision)

1. Record the answers as a board decision; rewrite P6 in `annotation_policies.yaml` and `docs/bgc_annotate.md`
   §6.2 and §9.
2. Set T288's `**Status:**` to superseded by this card, naming the measurement that superseded it.
3. Remove the `resistance_candidate` vocabulary entry's `source: FunARTS (opt-in)` and re-own it per T690/T692,
   or retire it in favour of the two new types (decide in the PR and document).
4. Record the FunARTS verdict and all six evidence items in `docs/bgc_annotate.md` §9 so the decision travels
   with the code.

## Files

`src/funsuite_bgc_np/resources/annotation_policies.yaml`, `src/funsuite_bgc_np/annotation_vocab.yaml`,
`docs/bgc_annotate.md`, `docs/remediation/tasks/T288-later-self-resistance-targets-with-funarts.md`.

## Acceptance

The decision is recorded; T288 is marked superseded; no R-track card is opened before it is.

Verify: `python -m pytest -m "not integration" -q`; `ruff check src workflow tests`; `npm --prefix web test`; `npm --prefix web run build` (web cards only).

## Board import (2026-11-04)

Imported by the board on 2026-11-04 (decision 79). The pack's provisional ids moved by ten, because T667 and T668 were already board cards: pack T679 is board **T689**, and every pack id in this file is the board's. The pack's README, the two reviews and the measured tables are in [`../claude_science_pack_2026-11-04/`](../claude_science_pack_2026-11-04/README.md); `effector_review.md` and `resistance_review.md` are the reviews the card cites.

**Run together with T677 as ONE foundation branch** (see T677's import note): one vocabulary bump for both tracks and one policies bump with this card's P6.

Task item 2 (T288 superseded) was done by the import itself.

## Decided

Decided by the user on 2026-11-04 (decision 79):

- **D1 + D3 = A:** the R1 / R2 / R3 separation, and P6 becomes: `resistance_immunity` needs a confirmed E1 reference whose own role is resistance; no computed duplication, proximity or AMR-model signal sets it. The FunARTS clause is deleted.
- **D2 = A:** FunARTS is not wrapped; its useful criterion is built natively (T691, T692). T288 is closed as superseded.
- **D4:** clinical antifungal resistance stays out of this module, and a separate card plans it: **T697**.
- **D5 = A**, plus a card: on a single-sequence input the two-allele test is not assessable (undefined, never negative), and **T698** plans the test against the host assembly when Step 0 found one.

## Outcome

Built as ONE foundation branch with T677 (`t677-t689-virulence-resistance-foundation`, based on `vr-pack-base`): both lanes (virulence, resistance) start from it.

**What changed**
- `annotation_vocab.yaml` 1.23.0 to **1.24.0**: five annotators declared (`phibase` T679, `virulence_families` T680, `effector_predict` T682, `funvfpred` T683, `self_resistance` T692; all `default: true`, each `built: false`) and nine feature types (`phi_hit`, `virulence_family`, `effector_prediction`, `virulence_prediction`, `starship_cargo_position`, `starship_cargo_bgc`, `bacterial_amr_model_hit`, `self_resistance_candidate`, `bgc_colocation`), each with its scope, evidence class and owner. `resistance_candidate` is **retired** by T689 (FunARTS is not wrapped; it never had an annotator, so no report can hold a row of it). The contract gained the optional annotator key `built: false` (`AnnotationVocabulary.unbuilt_annotators`), which keeps a declared-but-unbuilt annotator out of the registry, the default list and the web's list; the card that builds one deletes the line (a test fails while the registry and the file disagree).
- `resources/annotation_policies.yaml` 1.33.0 to **1.34.0**: P6 rewritten (T689 D3), all nine types in `never_informs_level`, starting caps in `caps` (`virulence_prediction` E5, `bacterial_amr_model_hit` E5, `starship_cargo_*` E5, `self_resistance_candidate` E3, `bgc_colocation` E4; `effector_prediction` E4 by P3). No P19 (T686).
- `host_context` (`plant` | `animal` | `both` | `unknown`, default `unknown`; `src/funsuite_bgc_np/host_context.py`): `funsuite bgc-annotate --host-context`, Snakemake `bgc_annotate.host_context` (`CONFIG_SECTION_KEYS`, parse-time check, `config/config.yaml`, `config/README.md`, rule param, strategy, script), the web job JSON string (HTTP 400 otherwise), the launcher's labelled list; handed to every annotator in `AnnotatorContext.options["host_context"]`, recorded in `metadata.host_context` and in a web job's `metadata.parameters.bgc_annotate.host_context`.
- Docs: `docs/bgc_annotate.md` (§1 item 7, §3.4, §4 intro and §4.1 rows, §5 rule 7, §6.2 P6, §8 tables, §9.1 the FunARTS verdict with its six evidence items, new §32 virulence and §33 resistance), `docs/data_dictionary.md` §8.J and the `host_context` fields, `README.md`, `CLAUDE.md`, `config/README.md`.
- Tests: new `tests/test_virulence_resistance_foundation.py` (40 tests), `tests/test_server.py` (host_context request), `web/src/tests/frontendGuidelines.test.mjs` (the launcher list, 2 tests with 30 mutants); version pins in three tests loosened to minimums, `web/src/tests/annotationRecord.test.mjs` and `annotateStates.test.mjs` skip `built: false` annotators.

**Nothing of either submodule is built beyond the declarations and `host_context`.** The batch (`scripts/starbase_batch`) was not changed: it passes no host context, so its runs are `unknown`; a per-sample host would need a table of hosts per Starship that does not exist.
