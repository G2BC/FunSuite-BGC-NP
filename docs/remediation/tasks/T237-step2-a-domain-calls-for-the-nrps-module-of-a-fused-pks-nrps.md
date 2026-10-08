# T237 · Step 2: the A domain of the NRPS module of a fused PKS-NRPS core gets its substrate call (the `A_PARTIAL` contribution T233 recorded and did not act on)

**Status:** done (t237-step2-a-domain-calls-for-the-fused-pks-nrps-nrps-module, one commit on t234-step2-assembly-alternatives-up-to-the-cap 30e2bae, nothing pushed; verified: unit tier 3373 passed (T234 base 3355 + 18 new), the Step 2/RiPP/routing/pipeline-runner tests with RAIChU importable 823 passed and the 26 real-RAIChU integration tests of `test_step2.py` and `test_step2_assembly_alternatives.py` pass, ruff 0, web 753 passed + 17 skipped and `npm run build`, mutation check of the new tests 15 of 15 mutants killed, and a real-data A/B on the 116 BGCs of the four host samples with the real Step 2 (`funsuite-raichu`): `Rickiella_edulis` BGC_007 is the only BGC with an `nrps_module` contribution and the only record that changes (its A domain `RICKED_000925` now has antiSMASH `Pro`, Stachelhaus-NN `Ala`, and MASPR `Phe` under `--engine maspr` / `funsuite maspr`, no SMILES), every other key of every record and report `jq -S` identical, the TSV differs by that one row, SVGs identical; Steps 3 and 4 outputs identical to the base on `Rickiella_edulis`; headless Chrome render of the BGC page in light and dark; not verified: a web job and a Snakemake run end to end (both call `funsuite structure`, which was run), 390/320 px of the page, BGC-MAP (no SMILES), `snakefmt`/`snakemake -n` (no workflow file changed))

**Feature:** Structure routing

Structure routing phase 1f · effort S · depends on: T233, T234 · spec: `docs/step_02_structure_routing.md` §2.1, §3.1, §3.2 (the `B_HOMOLOGY` row), §5.1 (G5), §5.2

**Order.** The cards of this feature merge in the order T227, T228, T229, T233, T234, T237, T230, T235, T231, T236 (T226 is done; T232 waits for the user's go). This card is position 6 of 10 and depends on T233 and T234: start its worktree from the branch of T234 (or from `origin/main` once that card is merged). It was found after phase 1d and added to the design (§8).

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, `docs/step_02_structure_routing.md` and the files listed under **Files**.

## Decided (the user, 2026-10-08)

The PKS-NRPS hybrid: **`B_HOMOLOGY` for the polyketide part plus `A_PARTIAL` for the NRPS module; the amino-acid building block is predictable** (design §2.1 "settled together with D1 to D17", §3.1 and §3.2). **D17**: any predictor's call counts, the confidence is stored as given (`null` allowed), every predictor that called a domain is recorded (`predictor_calls`). **D12**: an `A_PARTIAL` call is substrate only, flagged `low_confidence`, with no SMILES. Approved item 5: RAIChU runs only when the **locus** route is `A_ASSEMBLE`.

## Protocol

1. Start a fresh session. Load only `AGENTS.md`/`CLAUDE.md`, this task file, `docs/step_02_structure_routing.md` and the files the card lists. Do not read the audit report, its journals or other task files (except a dependency card this one names, and only the section it cites).
2. One task = one branch = one commit, in its own git worktree off the branch of the card it depends on; never touch the main checkout, `~/funsuite-demo/` (read-only), `third_party/` or port 8080.
3. No downloads at run time; the running frontend never shows mock data; a data-contract change goes in `consolidation/models.py`, `web/src/types/bgc.ts`, `docs/data_dictionary.md` and `web/src/tests/dataIngestion.test.mjs` together (this card changes no field); `ruff check src workflow tests` stays at 0 findings.
4. The `**Status:**` line is set in this file; `docs/remediation/README.md` is never edited.

## Why this card exists (state on 2026-10-08, after T234)

The design says that a fused PKS-NRPS protein is two contributions, `B_HOMOLOGY` for the protein and `A_PARTIAL` for its NRPS module, and that the second one gets the A domain's substrate: the `B_HOMOLOGY` row of the workflow table lists, under "A-domain calls (antiSMASH consensus, Stachelhaus-NN, MASPR)", "Only the NRPS module of a fused PKS-NRPS core (its `A_PARTIAL` contribution). None for a PKS-only core" (`docs/step_02_structure_routing.md` §3.2, the `B_HOMOLOGY` row; §3.1 lists the module among the `A_PARTIAL` cases "as a contribution inside a `B_HOMOLOGY` locus"). T228 computes the contribution (`structure_routing.py:766-770`: `RouteContribution(..., structure_route=A_PARTIAL, part="nrps_module")`), but T233 followed an over-narrow instruction ("`B_HOMOLOGY` runs nothing beyond the harvest"): `plan_engines` returned `EnginePlan(route)` for every route but `A_ASSEMBLE` and `A_PARTIAL` (`structure_routing.py:955-975`), `predict_bgc` gave every such route `_bypassed_record` with `a_domains=[]` (`step2_structure_predictor.py:3582-3589`), and `RoutingResult.maspr_loci` named no fused protein (`structure_routing.py:893-899`). The T233 Outcome recorded it as decision 3 and as a follow-up, "*B_HOMOLOGY runs no A-domain predictor even for the NRPS module of a fused PKS-NRPS*" (`docs/remediation/tasks/T233-step2-the-route-drives-the-engines.md`, Outcome, decision 3, "Found in the approved documents" and "Follow-up cards suggested" (a)).

On the 116 BGCs of the author's host one record is affected: `Rickiella_edulis` BGC_007 (`RICKED_000925`, FunBGCeX `PKS-NRPS KS-AT-DH-KR-ACP-C-A-T-R/DKC`, antiSMASH `NRPS, T1PKS`). Its locus route is `B_HOMOLOGY` with the `A_PARTIAL` contribution already recorded, and no substrate was predicted for its A domain, although antiSMASH's JSON, Stachelhaus-NN and (when asked) MASPR all have an answer for it.

## Task card

**T237 · Predict and record the A domain(s) of the NRPS module of a fused PKS-NRPS core, with the predictors an NRPS-like core's calls use, in a `B_HOMOLOGY` locus** — S · spec §3.2, §5.1 —

Files (about 10 plus docs and tests; the wording of one job card and of one web text follows): `src/funsuite_bgc_np/structure_routing.py` (`nrps_module_loci`, `EnginePlan.module_loci`, `plan_engines`, `RoutingResult.maspr_loci`), `src/funsuite_bgc_np/step2_structure_predictor.py` (`_substrate_calls` factored out of `_partial_record`, `_predict_routed`, `_bypassed_record`, `LOW_CONFIDENCE_NRPS_MODULE`), `src/funsuite_bgc_np/server/pipeline_runner.py` (the Stachelhaus-NN card said "in Tier A BGCs"), `tests/test_step2_route_engines.py`, `tests/test_step2.py` (the two MASPR route tests that asserted the old behaviour), `tests/test_pipeline_runner.py`, `web/src/utils/step2Record.ts` and `web/src/tests/frontendGuidelines.test.mjs` (the source pins of the Bypassed record), `docs/step_02_structure_prediction.md`, `docs/step_02_structure_routing.md`, `docs/data_dictionary.md`, `README.md`, `CLAUDE.md`, the T233 card's Outcome. No model field changes: `models.py`, `bgc.ts` and `dataIngestion.test.mjs` are untouched.

Do:
0. Check T234 merged (or is the base) and re-verify references.
1. `structure_routing.nrps_module_loci(cores, locus_route)`: the cores of a `B_HOMOLOGY` locus that carry an `A_PARTIAL` contribution of part `nrps_module`. The rule is written once and read twice: `plan_engines` (`EnginePlan.module_loci`) and `route_locus` (`RoutingResult.maspr_loci`, so MASPR is asked about it when, and only when, the user asked for it with `--engine maspr` or `funsuite maspr`). Any other locus route (`B_CLASS`, `REVIEW`) gets none: the design gives those routes no A-domain call, as for an NRPS-like core there.
2. `Step2StructurePredictor._predict_routed`: for such a plan the A domains of those proteins are called by the code the `A_PARTIAL` record already uses (`_substrate_calls`, factored out of `_partial_record`: `_specificity_domains` for antiSMASH's consensus, Stachelhaus-NN and an external `--maspr-output` file, `_ask_maspr` for MASPR), restricted to `domain_type == "A"` and the fused proteins, in protein order, each flagged `metadata.low_confidence` with `LOW_CONFIDENCE_NRPS_MODULE`. The PKS part of the protein gets nothing: no KS or AT domain is recorded, and no AT call is a substrate of the building block.
3. `_bypassed_record(..., domains)`: the record stays the bypassed one (the route, the locus route, `tractability_tier` `Bypassed`, `status`, `metadata.reason`, `cores`, `analog_hit`, `hint_smiles`, `structure_source` `none`, no monomer, no SMILES, no RAIChU) and gains `a_domains` and, in `metadata`, `tools_executed`, `engine` and `total_domains_detected`, and the antiSMASH problems its domains depend on (T115) as an `A_PARTIAL` record has them. A record with no such domain is byte-identical to T234's.
4. Tests (below), then the real-data A/B, then the docs.

Verify:

```bash
python -m pytest -m "not integration" -q tests/test_step2_route_engines.py tests/test_step2.py tests/test_pipeline_runner.py
python -m pytest -m "not integration" -q && ruff check src workflow tests
npm --prefix web ci && npm --prefix web test && npm --prefix web run build
# the real-data A/B: the harness of T233 (read-only scratch copies of the four samples; base = git archive of 30e2bae; Step 2 in funsuite-raichu)
for s in NC_007199.1 NC_007198.1 Rickiella_edulis GCF_000585535.1; do
  fs "$S/src-base" structure "$S/ab/base/$s"   --skip-bgc-map --log-dir "$(mktemp -d)"
  fs "$WT"         structure "$S/ab/branch/$s" --skip-bgc-map --log-dir "$(mktemp -d)"
done
jq '.predictions[] | select(.bgc_id|startswith("BGC_007_RICKED")) | {a_domains: [.a_domains[] | {domain_id, predicted_substrate, predictor_calls}], metadata}' "$S/ab/branch/Rickiella_edulis/structures/step2_predictions.json"
export FUNSUITE_MASPR_ENV="$HOME/miniforge3/envs/funsuite-maspr"
fs "$WT" maspr "$S/ab/branch/Rickiella_edulis" --k 5 -o "$S/maspr.json" --log-dir "$(mktemp -d)"
fs "$WT" structure "$S/ab/maspr-branch/Rickiella_edulis" --engine maspr --skip-bgc-map --log-dir "$(mktemp -d)"
```

Done when: the A domain of `RICKED_000925` has its substrate calls recorded (which predictors, what substrate, confidence as given) and no SMILES; MASPR is asked about it and about nothing it was not asked about before; every other record, the TSV rows of every other BGC, the SVGs and Steps 3 and 4 are unchanged; the route, the locus route and `structure_source` are unchanged; the gates pass.

Commit: `feat(step2): call the A domain of the NRPS module of a fused PKS-NRPS core`

## Real-data A/B (2026-10-08)

The four samples are the 116 BGCs of the author's host: the demo `NC_007199.1` (9) and `NC_007198.1` (1) under `~/funsuite-demo/results-full/`, `Rickiella_edulis` (39) and `GCF_000585535.1` (67) under `results/` of the main checkout, read only through copies (`cassis/` and `icsbgc/` left out). The base is `git archive` of T234's commit 30e2bae; both runs are `funsuite structure <copy> --skip-bgc-map` in the `funsuite-raichu` interpreter with `PYTHONPATH` the tree under test (`funsuite_bgc_np.__file__` asserted under it); each sample takes 1 to 6 s.

**(c) Which BGCs carry an `nrps_module` contribution.** `jq` over the branch reports: **only `Rickiella_edulis` BGC_007** (`BGC_007_RICKED_scaf_4`, core `RICKED_000925`, locus `B_HOMOLOGY`, `mixed_locus` false). None in the demo `NC_007199.1` (9 BGCs), `NC_007198.1` (1) or `GCF_000585535.1` (67). The expected "only Rickiella BGC_007 on the 116" holds.

**(a) `Rickiella_edulis` BGC_007, before and after.**

| | base (T234) | branch |
| :-- | :-- | :-- |
| `structure_route` / `tractability_tier` / `status` | `B_HOMOLOGY` / `Bypassed` / `Bypassed - Non-tractable assembly line` | the same |
| `a_domains` | `[]` | 1: `nrpspksdomains_RICKED_000925_AMP-binding.1` (322488 to 323851, strand -1, signature code `DIVILAAILK`), `metadata.low_confidence` `true` with the module reason |
| calls on that domain | none | antiSMASH NRPSPredictor `Pro` (confidence 1.0, the constant the harvest gives a non-`X` consensus); Stachelhaus-NN `Ala` (0.7, rank 2, `funsuite-heuristic:stachelhaus-nn`); `alternative_substrates` `Ala` 0.8 |
| `predicted_structure_smiles`, `structure_source`, monomers, RAIChU | null, `none`, `[]`, none | the same |
| `metadata` | `reason` only | `reason`, `tools_executed` `["Stachelhaus-NN"]`, `engine` `ensemble`, `total_domains_detected` 1 |
| `--engine maspr` | `a_domains` `[]`; MASPR driver asked 4 sequences and 4 follow-ups | MASPR `Phe` (ranking Phe, Ala, Dab, Pro, Tyr; `maspr_query` `gene`; confidence `null`), `tools_executed` `["Stachelhaus-NN", "MASPR"]`; driver asked **5** sequences and 5 follow-ups |
| `stachelhaus_nn_predictions.tsv` | no row | 1 row for the domain (`Pro`, `Ala:0.8`, `antiSMASH_NRPSPredictor`) |

The three predictors disagree (`Pro`, `Ala`, `Phe`); antiSMASH's own hint for the locus (`hint_smiles`, unchanged) reads `(pk - Pro)`. Nothing here assembles or scores a structure.

**(b) Byte identity, base against branch.** `jq -S` of `structures/step2_predictions.json` and of `fungi_bgc_consolidated_with_structures.json` (`created_at` and the copy's root normalised): with BGC_007's `a_domains` and its three new `metadata` keys deleted, **every other key of every record and of the report is identical on all four samples** (demo 199 and 198 and GCF: no difference at all, 0 diff lines; Rickiella: 54 diff lines, all of BGC_007's new keys). `stachelhaus_nn_predictions.tsv`: byte-identical for three samples, +1 row for Rickiella (0 rows only in the base). The set of files is the same, the two SVGs of demo BGC_008 are identical (the pathway one byte for byte, the product one after normalising matplotlib's date and clip ids). The same holds for an `--engine maspr` run of `Rickiella_edulis`. Steps 3 and 4 (`funsuite classify --skip-bgc-mac --skip-npclassifier --skip-classyfire`, `funsuite bioactivity --skip-admet-ai`) run on the branch report and give JSON identical to those on the base report and byte-identical TSVs: a record without a SMILES gives them nothing to read (`0 of 39 BGC(s) have a predicted structure`).

**(d) MASPR.** `funsuite maspr` (standalone) on `Rickiella_edulis`: base 5 domains asked (the NRPS-like cores of the `A_PARTIAL` loci: 0 called, 4 "No A-domains found in the input sequence" and 1 without a protein sequence), branch 6: the same five plus `RICKED_000925`, called `Phe`. `funsuite structure --engine maspr` asked the driver 4 sequences on the base and 5 on the branch: the extra one is the fused protein, and no PKS-only core, terpene synthase or other protein was asked.

**Rendered.** The built app (`funsuite view` of a scratch copy on port 8237, headless Chrome 154, 1280 px, light and dark): the BGC page of `Rickiella_edulis` BGC_007, tab "Step 2: Structure & Assembly", shows the bypass note unchanged ("Step 2 did not predict a structure for this cluster", the route's reason), `Monomers` "Not predicted: bypassed", `BGC-MAP` "Not run", the ribbon "Step 2 assembled no monomers for this cluster: it was bypassed." and the domain table with one row: A, `RICKED_000925`, `Pro`, 100 %, `DIVILAAILK`, antiSMASH_NRPSPredictor, "1 Alts". BGC_003 (an HR-PKS, no fused core) shows the empty table with the reworded sentence. Not rendered at 390 and 320 px.

## Outcome

Done on 2026-10-08. Branch `t237-step2-a-domain-calls-for-the-fused-pks-nrps-nrps-module`, one commit on `t234-step2-assembly-alternatives-up-to-the-cap` (30e2bae), nothing pushed.

**What was built.**

- `structure_routing.py`: `nrps_module_loci(cores, locus_route)` (the one place the rule is written; a test scans `src/` for the part name), `EnginePlan.module_loci` (in `runs_an_engine` and `describe()`), `plan_engines` for `B_HOMOLOGY`, and `RoutingResult.maspr_loci` extended with the same loci. The `route_locus` result, `mixed_locus`, the contributions and the reasons are untouched.
- `step2_structure_predictor.py`: `_substrate_calls` (the A-domain calls on a set of proteins, flagged `low_confidence`, MASPR asked about those proteins alone under `--engine maspr`), now used by `_partial_record` (same output as before, checked by the tests and the A/B) and by the Bypassed record of a `B_HOMOLOGY` locus with a fused core; `_bypassed_record` takes the calls, writes `a_domains` and `metadata.tools_executed` / `engine` / `total_domains_detected` and the inherited antiSMASH problems of its domains; the `LOW_CONFIDENCE_NRPS_MODULE` reason; log line `structure route B_HOMOLOGY, A-domain predictors on the NRPS module of the fused PKS-NRPS core(s) RICKED_000925`.
- `server/pipeline_runner.py`: the Stachelhaus-NN card counted "A domain(s) in Tier A BGCs"; it now says "kept in the report" (a Bypassed record holds A domains now).
- Web, wording only: `step2Record.ts` (the comment, and `DOMAINS_EMPTY_BYPASSED`, which said a bypassed cluster keeps none: it now says it keeps A-domain calls only for the NRPS module of a fused PKS-NRPS) and the source pins of `frontendGuidelines.test.mjs` (the Bypassed record's `a_domains=list(domains)`, the dispatch, and a new pin that the one predictor call that branch makes is `_substrate_calls` over `plan.module_loci` with the module reason, each with a mutant that must fail). No model field, TypeScript type or component changed.
- Docs: guide §2.1 to §2.4 and the diagram, data dictionary §7 (`a_domains`, `metadata`, the `nrps_module` contribution), design §1.3, §3.2, §8 (this card), `README.md`, `CLAUDE.md`, and the T233 Outcome notes that this card resolves.

**Tests.** `tests/test_step2_route_engines.py` (+18): the plan for every spelling of a fused core (`AS:NRPS`+`AS:T1PKS`, `FB:PKS-NRPS`, `FB:NRPS-PKS`, `FG:PKS-NRPS`, `FB:HR-PKS`+`AS:NRPS-like`), only the fused protein of a locus is asked (not an HR-PKS, not an NRPS-like core, two fused cores in genomic order), the NRPS line beside a fused core, a fused core in a `B_CLASS` and in a `REVIEW` locus is not asked, the record (one A domain, no AT, no other gene's A domain, flagged, `predictor_calls` kept, no SMILES, no RAIChU, route/tier/status/source unchanged, JSON round trip, TSV rows), every engine, `--engine maspr` asks the fused protein alone (the pre-pass and `funsuite maspr` ask the router the same), and the one-place scan. `tests/test_step2.py`: the two MASPR route tests asserted that a fused PKS-NRPS sends MASPR nothing; they now assert that its A domain is asked and called while an iterative PKS, a class-only locus and a gene no tool named a core are not. A mutation check of the new and changed tests (15 mutants: the rule returns nothing / ignores the locus route / ignores the part, `maspr_loci` or the plan forgets the module, the record keeps AT domains or other genes, no flag, wrong reason, domains dropped, no provenance, MASPR not asked, calls not requested, the NRPS-like flag lost) killed all 15.

**Decisions of this card, for the reviewer.**

1. *Scope: a `B_HOMOLOGY` locus only.* The design's table gives A-domain calls to the NRPS module of a fused core under `B_HOMOLOGY` and none under `B_CLASS` or `REVIEW`, and T233 treats an NRPS-like core the same way. A fused core beside a terpene synthase (`B_CLASS`) or in a `REVIEW` locus keeps its recorded contribution and gets no call. The user's text ("for a locus/core whose classification is `PKS_NRPS_FUSED`") can be read as asking for the call whatever the locus route; if the user wants that, `nrps_module_loci` loses one condition. No BGC of the four samples is in that situation.
2. *`low_confidence`.* The design says the `A_PARTIAL` calls of NRPS-like cores are flagged and is silent about the fused module; the module is an `A_PARTIAL` contribution, so it carries the same flag with its own reason.
3. *The record stays Bypassed.* The alias `tractability_tier` is derived from the locus route (`B_HOMOLOGY`: `Bypassed`) and `status` keeps its string; the page therefore draws the bypass note and the domain table together. `metadata` gains `tools_executed`, `engine` and `total_domains_detected` (as an `A_PARTIAL` record has them) so that a reader can tell which predictors made the calls.
4. *Every A domain of the fused protein.* The design speaks of "its single NRPS module"; a fused protein with several A domains has all of them called (the extractor's A domains of that locus tag, AT domains never).
5. *MASPR.* `--engine maspr` replaces the other calls of a domain by MASPR's when it can call it (the existing behaviour for every route), so under it the domain holds MASPR's call alone; the default run holds antiSMASH's and Stachelhaus-NN's.

**Found in the approved documents** (not changed beyond the notes above; for the user).

- The user's decision (cited in the brief) and the design agree that the NRPS module's A-domain substrate is predicted, but they are not worded alike on scope: the design ties it to a `B_HOMOLOGY` locus (§3.1, §3.2), the decision to the core. Decision 1 above.
- The design's "Recorded in the Step 2 record" column for `B_HOMOLOGY` (§3.2) did not list the substrate of the module; it does now. The design (§2.1) says "settled together with D1 to D17" for the `A_PARTIAL` contribution of a fused PKS-NRPS, and no numbered decision states it, so the decision is cited by section.
- A fused core with the substrate calls is "Bypassed" by the alias and still shows A-domain rows on the BGC page: the page's vocabulary (phase 3, T231) says "Homology analog", not "Bypassed", so the mismatch ends there.
- The design (§3.2) says `A_PARTIAL` is "no SMILES"; nothing in this card changes that, and `a_domains` of a `B_HOMOLOGY` record is the first place an A-domain call sits beside a `Bypassed` tier: any consumer that read "Bypassed means no `a_domains`" is wrong now. The web's tab count is the one place the page did (it still shows no count for a Bypassed tab; the table lists the domain).

**Not verified.** A web job and a Snakemake run end to end (both call `funsuite structure`, which was run for real; no workflow file changed, so `snakefmt` and `snakemake -n` were not re-run); 390 and 320 px widths of the Step 2 tab; BGC-MAP and Steps 3 and 4 beyond "no SMILES, nothing to read" (NP-Classifier, ClassyFire, BGC-MAC, ADMET-AI and Deep-PK were skipped); a real fused PKS-NRPS locus with more than one A domain or with a locus tag antiSMASH names differently from FunBGCeX (none on the host).

**Follow-up cards suggested** (task files not written; next free id T238): (a) if the user wants the module's call whatever the locus route, drop the `B_HOMOLOGY` condition in `nrps_module_loci` (one line and its tests); (b) phase 3 (T231, T236): the page shows the module's calls as "Partial" evidence inside a "Homology analog" cluster rather than as a Bypassed cluster's table.

**Commands to run and test.**

```bash
conda activate funsuite-bgc-np
funsuite structure results/Rickiella_edulis --skip-bgc-map        # read the "structure route" log line of BGC_007
jq '.predictions[] | select(.bgc_id|startswith("BGC_007_RICKED")) | {route: .structure_route, smiles: .predicted_structure_smiles, a_domains: [.a_domains[] | {domain_id, predicted_substrate, predictor_calls: [.predictor_calls[] | {tool, substrate, confidence}], low_confidence: .metadata.low_confidence}]}' results/Rickiella_edulis/structures/step2_predictions.json
funsuite maspr results/Rickiella_edulis --k 5                     # MASPR asks the fused protein too (needs FUNSUITE_MASPR_ENV)
funsuite structure results/Rickiella_edulis --engine maspr --skip-bgc-map
python -m pytest -m "not integration" -q && ruff check src workflow tests
npm --prefix web test && npm --prefix web run build
```
