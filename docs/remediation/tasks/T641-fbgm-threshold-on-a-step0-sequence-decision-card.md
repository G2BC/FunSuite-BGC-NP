# T641 · f-BGM on a Step 0 sequence: the relative top-1% threshold calls near-zero single genes as BGCs (decision card)

**Status:** done (branch `t641-fbgm-step0-evidence-only`; the user's decision of 2026-11-01, "Rule now, calibrate later": D1 = B without a confidence floor, D3 = Step 0 inputs only; D2 (the calibrated absolute threshold) is the follow-up card T647 and needs the user's approval of about 5 h to 30 h of compute; verified by `tests/test_fbgm_step0_evidence_only.py` (20 tests), the web data-contract test and a live re-consolidation of a copy of the SSB000756.1 reference tree from its kept tool outputs; SSB000352.1 and SSB000034.1 no longer exist as trees and are covered by synthetic tests)

**Feature:** BGC Mining · f-BGM (`fbgm.py`, `defaults.TOOL_DEFAULTS["fbgm"]`)

FunSuite runs f-BGM with `pred_score_top_ratio = 0.01` and no `pred_score_threshold` (`defaults.py`; `fbgm.py` lines 790 and 903-904; the run manifest of SSB000756.1 records the same). Upstream then sets the threshold to the 0.99 quantile of **the input's own** peptide scores (`third_party/fbgm/source/src/model/fbgm/bgc_prediction.py:53`, `np.quantile(l_all_pred_score, 1 - pred_score_top_ratio)`). On a whole genome that is a high bar. On a Starship of 35 genes it sits at the highest-scoring gene, whatever its absolute score. Upstream's README shows the option on whole genomes (`--pred_score_top_ratio 0.05`). Starships are transposons, rich in mobile-element genes.

## Evidence

- SSB000756.1 (run at `main` `2bfe90fe` (2026-11-01 04:26 CET)): the only BGC is f-BGM's `BGC_1` at 19,996-20,978. It is one peptide, g00090, with Pfam `HTH_32`, `HTH_33`, `DDE_3` (a DDE transposase), no putative core enzyme, and confidence mean = max = 0.0006. Consolidation made it `BGC_001_SSB000756.1` (tier Low), counted in `genome_summary.tsv` (`bgcs = 1`).
- SSB000352.1 (earlier code): the only BGC is f-BGM's one-peptide call on g00500, at 93,196-94,068, with Pfam `Ank_2`, `Ank_4`, `Ank_5`, `Ank_3`, `Ank` (ankyrin repeats), no core enzyme, and confidence 0.0022. Consolidation made it `BGC_001_SSB000352.1` (Other, Low).
- SSB000029.1 and SSB000034.1: f-BGM called no BGC.

## Decision

**D1 · What changes.**

- **A (recommended):** for Step 0 inputs only, f-BGM runs with an absolute `--pred_score_threshold` (`TOOL_DEFAULTS["fbgm"]["pred_score_threshold_step0"]`, a versioned policy constant) instead of the top ratio. A peptide score does not depend on the input's size, so an absolute bar treats a 35-gene Starship and a 700 kb one alike. Genome inputs keep `pred_score_top_ratio = 0.01`.
- **B:** f-BGM is unchanged, and consolidation keeps a single-detector f-BGM prediction with no putative core enzyme and maximum confidence below a floor as evidence only, not as a BGC.
- **C:** both A and B.
- **D:** no change; downstream summaries filter such calls. Not recommended, because the outputs and the web would still report the BGC.

**D2 · Where the value comes from (no value is proposed here).**

- **A (recommended): calibrate on whole reference genomes.**
  - On whole-genome f-BGM runs with `pred_score_top_ratio = 0.01`, record the effective threshold of each genome (the 0.99 quantile of its peptide scores, readable from f-BGM's per-peptide output).
  - Genomes: Af293 GCF_000002655.1 plus the benchmark genomes resolved on 2026-10-23 (A. nidulans FGSC A4 GCF_000011425.1, A. terreus NIH2624 GCF_000149615.1, P. rubens Wisconsin GCF_028828025.1, F. graminearum PH-1 GCF_000240135.3, B. cinerea B05.10 GCF_000143535.2).
  - Set the Step 0 threshold to the lowest of these effective thresholds (the most permissive genome-level bar), recorded with the genomes and the f-BGM commit.
  - Check that the characterised Af293 clusters f-BGM calls at `top_ratio 0.01` are still called at that value.
- **B:** a value from the f-BGM publication, if it states one (verify and cite).

**D3 · Scope.**

- **A (recommended):** Step 0 inputs only.
- **B:** every input. This changes genome runs and needs its own re-measurement.

## Task (after the decision)

1. Implement D1 in `fbgm.py` (the Step 0 path chooses the absolute threshold) and/or in consolidation (D1 = B/C), recording `pred_score_threshold` or the floor, and its policy version, in the f-BGM manifest and `metadata`.
2. Run the D2 calibration (integration; whole-genome f-BGM runs are about 40 min each, run by the user). Record the per-genome effective thresholds, the chosen value and the Af293 check in `docs/bgc_mining.md` and in the Outcome.
3. Tests (unit tier, recorded f-BGM outputs): a Step 0 input with scores all below the value gives no f-BGM BGC, so the whole-sequence BGC rule (T589) applies. A score above it gives a call. A genome input still uses the top ratio.

## Files

`src/funsuite_bgc_np/fbgm.py`, `src/funsuite_bgc_np/defaults.py`, `src/funsuite_bgc_np/consolidation/` (for D1 = B/C), `tests/test_fbgm*.py`, `docs/bgc_mining.md`.

## Acceptance

Re-consolidated copies (no other tool re-run) give:

- **SSB000756.1:** no f-BGM BGC; the whole-sequence BGC applies.
- **SSB000352.1:** no f-BGM BGC.
- **SSB000034.1:** unchanged.

The Af293 check is recorded.

Verify: `python -m pytest -m "not integration" -q`; `ruff check src workflow tests`.

## Decided

The user, 2026-11-01: **"Rule now, calibrate later"**, worded to the user as: "Step 0 inputs only: an f-BGM call that no other detector supports and that holds no putative core enzyme is kept as evidence, not a BGC (the pack's option B without a confidence floor, so no number is needed). Removes both cases today. A calibrated absolute threshold becomes a follow-up card you start when you approve the compute."

- **D1 = B without a floor.** f-BGM runs as before (`pred_score_top_ratio` 0.01); consolidation keeps a single-detector f-BGM call with no putative core enzyme as evidence only. No confidence floor and no value of any threshold is invented.
- **D3 = A.** Step 0 inputs only (`metadata.input_from_step` `gene_prediction`, the consolidation's `from_step_0`). f-BGM itself and every genome input are unchanged.
- **D2** is not decided here: the calibrated absolute threshold (the pack's D1 = A / D2 = A) is the follow-up card **T647**, started only when the user approves the compute.

## Outcome

**Built (D1 = B without a floor, D3 = A).**

- `consolidation/fbgm_evidence.py` (new, rule version `1`, `funsuite-heuristic:fbgm-step0-evidence-only`): `set_aside_fbgm_calls(raw_bgcs, min_overlap_bp=, min_overlap_fraction=)` groups the raw predictions of each scaffold with the consensus sweep's own `sweep_consensus_windows` and sets aside the f-BGM predictions of a group whose only detecting tool is f-BGM (`detector_tool_names`: CoreFinder, BiG-SCAPE and the MIBiG search are annotators, T447) and in which no f-BGM prediction names a putative core enzyme (`core_genes` / `metadata.putative_core_enzyme` as `parsers/fbgm.py` records them). A group with one core-enzyme call, or one another detector overlaps, is kept whole. `ConsolidationEngine.consolidate_sample` calls it only when `from_step_0(input_from_step)` and `TOOL_DEFAULTS["fbgm_step0_evidence_only"]["enabled"]` (a switch, no number; `FIXED_SECTIONS`).
- **Where it runs, and why.** On the raw predictions, **before** `_span_candidates`, the MIBiG search and `ConsensusMerger.merge`. (a) The BGC counter has no gap (a later region is `BGC_001`, not `BGC_002`; a post-merge filter would leave one). (b) The split rule (T443 c) never sees the call: it needs a core anchor, and a group with no putative core enzyme has none, so the order relative to it cannot change a decision. (c) The core extent (T443 b) never sees it: it needs detector support. (d) The MIBiG DIAMOND search does not search a call that is not a BGC. (e) The whole-sequence rule (T589) runs after the merge and sees an empty list exactly as when no tool predicted anything, so it applies unchanged: on SSB000756.1 the only BGC disappears and the whole-sequence BGC appears. `whole_sequence.reason` says "f-BGM's N call(s), which no other detector supports and which name no putative core enzyme, are kept as evidence only (metadata.fbgm_evidence_only)" (the sentence is added only when N > 0, so every other reason is byte for byte what it was).
- **Record** (data contract in `models.py` -> `web/src/types/bgc.ts` -> `docs/data_dictionary.md` §1.P / §1.Q -> `web/src/tests/dataIngestion.test.mjs`): `ConsolidatedSampleReport.metadata["fbgm_evidence_only"]` = `FbgmEvidenceOnlyMetadata` (`method`, `rule_version`, `enabled`, `rule`, `records[]`), written for every consolidation of a Step 0 input (records `[]` when nothing was set aside), absent for a genome input and for a report written before T641. Each `FbgmEvidenceOnly`: `tool_name`, `original_id` (f-BGM's `BGC_id`), `scaffold`, `start`, `end` (1-based inclusive), `genes`, `pep_count`, `confidence_score_mean`, `confidence_score_max`, `putative_core_enzyme`, `pfam_domains`, `raw_class`, `tool_method` (`upstream:f-bgm@<commit>`), `run_dir`, and the rule's `method`, `rule_version`, `reason`. It is never a tool prediction, gene origin, class, tier or count of any BGC.
- **f-BGM still ran.** `tool_runs["f-BGM"]` keeps `predictions: 1` (the parser's count) and gains a note naming each call set aside; `tools_detected` still lists f-BGM; the BGC Mining step status counts f-BGM as `answered` (never `failed`); `total_raw_predictions` counts the predictions merged, so it excludes the set-aside call. The consolidation's progress log prints the same note.
- Docs: `docs/bgc_mining.md` (§4.2.5, the f-BGM row of the tool table, rule 3 of §4.2.4), `docs/gene_prediction.md` (one sentence after the T589 paragraph), `docs/data_dictionary.md` (§1.O, §1.P, the `metadata` paragraph, the `reason` row of §2.I), `CLAUDE.md` (one sentence in the T589 / f-BGM paragraph).

**Tests** (`tests/test_fbgm_step0_evidence_only.py`, 20; the real consolidation on the Step 0 kit with the real f-BGM parser; another detector's call is added through `extract_predictions`, the one place a unit test may): a lone no-core call on a Step 0 input -> no f-BGM BGC, the whole-sequence BGC made, the evidence recorded with everything f-BGM wrote, `tool_runs` / step status say f-BGM answered; a core enzyme keeps the BGC (even at confidence 0.0006: no floor); f-BGM + an overlapping antiSMASH call keeps both; a lone call beside a region another detector called leaves `BGC_001` for that region (no gap); a genome input keeps the same lone call and records no key; switch off keeps the BGC; no f-BGM call at all (the SSB000034.1 case) records an empty rule; the pure grouping function (other detectors by name, annotators never keep a call, other scaffold, adjacency, order, span-less record). Three older tests (`test_whole_starship_bgc.py` x2, `test_step0_every_protein.py` x1) use a lone no-core f-BGM call as a stand-in "detector said Other" on a Step 0 input to test CoreFinder's class; they now switch the rule off (`monkeypatch.setitem(TOOL_DEFAULTS["fbgm_step0_evidence_only"], "enabled", False)`) with a comment, since that case is exactly what T641 removes.

**Live check on a COPY of the reference tree** (`.../scratchpad/ref/SSB000756.1`, layout 2; nothing re-run: `consolidate_sample` called in a scratch script, `scratchpad/t641/scripts/reconsolidate.py`, on the copy's kept tool outputs from this worktree's code, asserted by `Path(funsuite_bgc_np.__file__)`; `corefinder.run_process` replaced by a function that raises, and CoreFinder's kept run was REUSED: `corefinder.reused: true`; MIBiG search and BiG-SCAPE skipped, `FUNSUITE_COREFINDER_DIR` / `_ENV` pointed at the main checkout read-only for the pre-flight). With the rule switched off (= the base): 1 BGC `BGC_001_SSB000756.1`, class Terpene (CoreFinder), `tools: [f-BGM]`, 1 gene, 34 genes outside. With the rule: 1 BGC `BGC_001_SSB000756.1`, method `funsuite-heuristic:whole-starship-bgc`, class Other, tier Low, no tool prediction, 35 genes, `whole_starship_bgc.applied: true`; `metadata.fbgm_evidence_only.records` = f-BGM `BGC_1`, SSB000756.1:19996-20978, gene `SSB000756.1_g00090`, confidence 0.0006 / 0.0006, `putative_core_enzyme {}`, Pfam `HTH_32`, `HTH_33`, `DDE_3` (listed twice by f-BGM, as recorded); CoreFinder's Terpene is `corefinder_evidence` of the whole-sequence BGC (`bgcs_evidence_only: 1`), not its class. `funsuite merge-reports` and `funsuite export` on the copy ran and the final JSON carries `metadata.fbgm_evidence_only`; `genome_summary.tsv` reads `bgcs 1`, `Other=1`, `genes_in_bgcs 35` (it read `Terpene=1`, 1 gene). The steps after BGC Mining were not re-run, so the merge says BGC Annotate is stale for the new BGC (expected). **SSB000352.1 and SSB000034.1 no longer exist as trees** (the review's trees were not kept): the lone ankyrin-peptide call and the "f-BGM called no BGC" case are covered by the synthetic tests above.

**Not done / follow-ups.** (1) The calibrated absolute threshold (D2) is **T647**, which needs the user's approval of the compute. (2) The web does not read `fbgm_evidence_only` yet: a view that wants to say "f-BGM called one gene here, kept as evidence" reads `metadata.fbgm_evidence_only.records` through one helper (the data contract and `types/bgc.ts` are ready; no `web/src/components` or page was touched). (3) BGC Annotate's `context_ingest` does not carry the record as BGC-level rows (it is report-level evidence, as T611's CoreFinder record is BGC-level); say so if a BGC-level row is wanted.
