# T617 · Chemical Structure: re-assemble an S2 or S3 record's structure with the curated A-domain substrates (alternatives)

**Status:** done (t617-curated-substrate-reassembly, this commit; join rule version 5; unit tests, ruff, web tests/build and `snakemake -n` green; real RAIChU verified in funsuite-raichu on BGC_008's real domains through the real subprocess; NC_007199.1 has no BGC whose curated architecture matches, so the join itself assembles none there)

**Feature:** Chemical Structure · `curated_substrate_calls` · RAIChU alternatives · curated pack 2026-10-30, lane Chemistry

Python · effort M · depends on: T602

## Why this card exists

T602 task 4 asked that MIBiG's A-domain substrates enter `predictor_calls` as `curated:mibig` calls ranked first and feed the alternatives of S2 and S3 records. T602 recorded the curated substrate calls (`TierAStructurePrediction.curated_substrate_calls`, `curated_architecture`, data dictionary §7.Z2) beside the predictor calls, where the curated module architecture equals the predicted A domains in number and gene order, because (1) the prediction is the benchmark and Chemical Structure's report is never rewritten by the join, and (2) the join runs in the root environment, which has no RAIChU, so it cannot assemble anything. Measured on NC_007199.1 after T453: FmqA's first A domain is *called* anthranilic acid (PARAS vote fraction 0.915) but *drawn* as Ala (Stachelhaus-NN, `first_drawable_call`), because RAIChU has no anthranilate unit (`raichu_substrate: null`; open card T469 part 1); MIBiG BGC0000355 module 1 supplies the substrate with its SMILES.

## Task

1. Decide where a re-assembly with the curated substrates runs (a second pass of `funsuite chemical-structure` in `funsuite-raichu` that reads the join, which breaks "Chemical Structure never reads BGC Annotate" unless it reads only `structure_of_record.json`; or a step of the join in the RAIChU environment): the user decides.
2. For an S2 or S3 record with a matching architecture, assemble the structure with the curated substrates as the first option (`score_type: curated`, `rank` 1) and record it as a ranked alternative of the record (never the headline, never scored or sent to a service), with the substrate RAIChU cannot draw (anthranilate) named in the record.
3. The architecture rule (`curated_join.curated_substrate_calls`) is conservative (equal number and gene order); T607 may relax it after measuring.

## Acceptance

NC_007199.1 BGC_008: the alternative assembled with MIBiG BGC0000355's substrates, or the record says which substrate RAIChU cannot draw. Chemical Structure's headline fields are byte-identical.

## Decided

User decision of 2026-10-31 (task 1): **In the curated join (Recommended).** The re-assembly is a step of the join, run in the `funsuite-raichu` environment as one subprocess started by the join (root environment) through `FUNSUITE_RAICHU_ENV`. Chemical Structure stays unchanged and never reads BGC Annotate.

## Outcome

- `curated_reassembly.py` (new): `plan_choices` (what RAIChU is told per A domain: `RaichuRunner.map_substrate_at`, the first A domain opens the line), `due` (matched architecture, route `A_ASSEMBLE`, a RAIChU structure in Chemical Structure's record), `reassemble` (puts a `CuratedReassembly` on each entry; one worker run for all due BGCs), `subprocess_runner` (pre-flight `ensure_tools_ready_with(chemical_structure_python(), ["raichu"])`, then `python -m funsuite_bgc_np.curated_reassembly request result` under `TimeLimit` `chemical_structure`, through `reporting.run_process`) and `worker_main` / `assemble_item` (RAIChU side: the prediction's own domains, each curated substrate forced through `RaichuRunner.predict_structure(forced_domains=...)`, the same call as T234's alternatives).
- Recorded where: a new field `curated_reassembly` on `StructureOfRecordEntry` and, through `join_payloads`, on the dataset's `structure_prediction` (not in `structure_alternatives`, whose contract is "Chemical Structure's predictors disagree"); `StructureOfRecordReport.reassembly` says what the join did. `score_type` `curated`, `rank` 1, `withheld` for the six consumers; the headline fields and Chemical Structure's report are untouched (its serialiser leaves the six join fields out). Join rule version 5.
- Undrawable substrates are named, never guessed: MIBiG's own spelling is kept (`anthanillic acid`), an acid RAIChU draws only as a starter is refused at a later module, the module is RAIChU's wildcard and the structure is flagged partial (T113); a structure RAIChU drew with other substrates than asked for is an error (`check_modules`, as T234).
- Wiring: CLI `funsuite curated-join [--skip-reassembly]` (a missing RAIChU environment raises `ReassemblyError` before anything is written, exit 1); the web job's join calls the same function (its Chemical Structure pre-flight already verifies RAIChU in that interpreter); the Snakemake rule runs `funsuite curated-join` (the `onstart` gate already verifies RAIChU); `ensure_join` (Steps 4 and 5) makes the join with `reassemble=False` (`not_requested`).
- Contract: `models.py` (`CuratedReassembly`, `CuratedReassemblyChoice`), `bgc.ts`, `docs/data_dictionary.md` §7.Z4, `dataIngestion.test.mjs` together. No view reads `curated_reassembly` yet (follow-up, not a card: the Chemical Structure tab's curated panel could show the alternative).
- Live (copy of the T618 NC_007199.1 tree + antiSMASH region files, cache only): `funsuite curated-join` finds **no due BGC** (BGC_008: curated 3 A domains on `AFUA_6G12080`, predicted 4 on two genes: `matched` false, said in `curated_architecture`), so nothing is assembled and the headline is byte-identical. The mechanism was run for real with a scratch request on BGC_008's real domains (the three A domains of `AFUA_6G12080` told MIBiG BGC0000355's first substrates): the worker ran in `funsuite-raichu` (RAIChU 1.0.2) and answered a partial structure, `anthanillic acid` named undrawable, tryptophan and alanine drawn, headline unchanged. T607 may relax the architecture rule so that BGC_008 is due.
