# T616 · With Step 0, BGC Mining always skips BiG-SCAPE

**Status:** done (branch `t616-step0-skips-bigscape`, on `t599-curated-synteny-pairs`, this commit; verified by 36 new unit tests on tiny synthetic Step 0 trees and the workflow (consolidation, `discover_bgcs`, both CLI commands, the pre-flight, the web job and its endpoint, the Snakemake parse, targets, gate and two real `snakemake -n` plans; 25 mutants of the backend all caught), 9 new web tests (one SSR render over the real record), the unit tier, ruff, snakefmt, `snakemake -n` of both integration configs, the web tests and the build; live on copies of the user's `results/SSB000082.1` (T614's re-consolidated copies, CoreFinder's kept run reused, no tool search) and a headless-Chrome render of the launcher notice, light and dark, 1280 and 390 px; unverified: a real BiG-SCAPE run was never started (that is the point), and `funsuite bgc-mining --from-gene-prediction --tools ...,bigscape` was checked by a unit test only (Step 0 keeps no copy of the original input, so a copied tree is refused as stale there))

**Feature:** Step 1 · BGC Mining · consolidation · CLI, Snakemake, web job · touches T614 (CoreFinder always on with Step 0, the mirror rule), T451 (single-genome BiG-SCAPE: MIBiG reference families), T552 (the Step 0 hand-off)

## The instruction (the user, 2026-10-31)

"When execute step 0, always skip big-scape."

## What happens today

BiG-SCAPE runs inside the consolidation on every input unless `--skip-bigscape` (`funsuite consolidate` / `funsuite bgc-mining`), the Snakemake config or the web job turns it off; a skip is already recorded as `metadata.bigscape` `skipped` with its reason (T431), and the web's GCF network page and BGC Explorer word it ("BiG-SCAPE skipped"). On one genome it reports MIBiG reference families, never GCFs (T451), and its MIBiG scan costs about 15 minutes on a chromosome-sized sample.

## Task

1. When the sample's input came from Step 0 (`--from-gene-prediction`, Snakemake `gene_prediction.enabled: true`, a web job that asked for Step 0), BiG-SCAPE is skipped on every path, the mirror of T614's "CoreFinder always runs with Step 0":
   - CLI `funsuite consolidate` / `funsuite bgc-mining --from-gene-prediction`: BiG-SCAPE is not run; asking for it explicitly with Step 0 (if an option asks for it) is refused with a message naming this rule.
   - `discover_bgcs(from_gene_prediction=True)` and the consolidation entry points skip it.
   - Snakemake: with `gene_prediction.enabled: true` the BiG-SCAPE job is not planned and the onstart gate does not verify `bigscape` (so a host without BiG-SCAPE's MIBiG set can run Step 0 samples); a config that asks for BiG-SCAPE with Step 0 is refused at parse time, naming the rule.
   - Web job: the BiG-SCAPE choice is off and fixed, with the reason, when Step 0 is asked; `metadata.parameters.bgc_mining.bigscape` records the skip and why.
   - The pre-flight (`required_tools_for_consolidation`) does not list `bigscape` for a Step 0 input.
2. The record: `metadata.bigscape` `skipped` with a reason that names the rule (e.g. "BiG-SCAPE is not run on a Gene Prediction (Step 0) input"); the web's existing wording reads it unchanged (`utils/toolStates.ts`, `utils/bigscapeNetwork.ts`); BGC Annotate's `gcf_membership` rows are absent as for any skipped run.
3. A genome input is unchanged (byte-identical consolidation on a cached tree).
4. Docs: `docs/bgc_mining.md` (BiG-SCAPE section and §3 Step 0 input), `docs/gene_prediction.md` hand-off, README, `config/README.md`, CLAUDE.md; card Outcome.

## Acceptance

1. A Step 0 sample (a COPY of `results/SSB000082.1`, consolidated again, Fast & Cheap Tests Rule: no tool search) records BiG-SCAPE `skipped` with the rule's reason and runs no BiG-SCAPE process; the GCF network page says so.
2. Unit tests on tiny synthetic Step 0 trees for the CLI, `discover_bgcs`, the Snakemake parse check and the web job parameters; a genome input still runs BiG-SCAPE when asked.
3. `snakemake -n` with `gene_prediction.enabled: true` plans no BiG-SCAPE job.

## Outcome

**One rule, applied where the report is made, and refused or ignored where a caller could still ask for BiG-SCAPE.** `consolidate_sample` reads `input_from_step` (`from_step_0`): for an input that came from Step 0 it plans no BiG-SCAPE stage, stages nothing, starts no process and records `metadata.bigscape` as `{status: "skipped", reason: etl.BIGSCAPE_STEP_0_REASON}` ("BiG-SCAPE is not run on a Gene Prediction (Step 0) input: BGC Mining always skips it when it reads Step 0's output"), whatever `run_bigscape` / `skip_bigscape` said, with a progress line saying the same. Every path therefore gives the same report; a skip on request of a genome input keeps its own reason (`--skip-bigscape`), and a genome input is byte-identical (the Step 0 branch is the only new one).

- **Pre-flight.** `setup_tools.required_tools_for_consolidation(from_gene_prediction=True)` never lists `bigscape` (the CLI's `consolidate` and `bgc-mining`, the web job, the Snakemake `onstart` gate), so a host without `funsuite setup --tools bigscape` can run a Step 0 sample. Live: with `FUNSUITE_BIGSCAPE_ENV` and `FUNSUITE_BIGSCAPE_DIR` pointing at nothing, `funsuite consolidate <copy> --from-gene-prediction` passed its pre-flight and recorded the skip, and the same command with `--assembly` (a genome input) stopped at the pre-flight naming BiG-SCAPE.
- **Refusal of an explicit request (the CLI and the library).** `funsuite bgc-mining --from-gene-prediction --tools ...,bigscape` is `parser.error` (exit 2) naming the rule; `discover_bgcs(from_gene_prediction=True, run_bigscape=True)` or `bigscape` in its `tools` is a `ValueError` before any tool runs and before anything is written (`etl.BIGSCAPE_STEP_0_REFUSAL`). `--skip-bigscape` and `skip_bigscape=False` are accepted: the second is the default every caller passes, so it cannot be read as a request (the card's "if an option asks for it": the only options are `--tools` naming it and `run_bigscape`).
- **Web job.** `run_pipeline_worker` forces `skip_bigscape` with Step 0 (the mirror of `skip_corefinder` forced false); `job_parameters` records `metadata.parameters.bgc_mining.bigscape` as `{run: false, skipped_with_step_0: true, reason}`; the BiG-SCAPE card is `bypassed` with the reason; `POST /api/pipeline/start` with the Gene Prediction box and `run_bigscape: true` or `bigscape` in `tools` is HTTP 400 naming the rule (`skip_bigscape: false` is no request). The launcher has no BiG-SCAPE box, so the one line that said BiG-SCAPE runs automatically says, while the Gene Prediction box is ticked, `BIGSCAPE_WITH_STEP_0_NOTE` ("Not run with Gene Prediction: BGC Mining always skips BiG-SCAPE for a Gene Prediction input, and the results say it was skipped."); no T405/T408 checkbox rule applies (there is no checkbox).
- **Snakemake: ignored, not refused (a deviation from the card, and why).** The shipped config lists `bigscape` in `tools.bgc_mining` and has `consolidation.skip_bigscape: false`, and so does the integration config the T614 variant is merged onto; neither can be told from a request for BiG-SCAPE, so a parse-time refusal would have made `gene_prediction.enabled: true` fail on the shipped config and contradicted "always skip". With `gene_prediction.enabled: true`: no `bigscape` target, `get_sample_mining_dirs` gives the consolidation no BiG-SCAPE directory (so no `bigscape_clustering` job), `bigscape` is dropped from the gate and `required_tools_for_consolidation(from_gene_prediction=GENE_PREDICTION_ENABLED)` does not list it; the `bgc_consolidation` rule's `funsuite consolidate --from-gene-prediction` records the skip. `snakemake -n` with `.tests/integration/config/config.yaml` + `gene_prediction.yaml` plans 14 jobs and no `bigscape_clustering`; without Step 0 it plans it (as before). If the user wants the refusal anyway, the explicit signal would have to be a new key; no key was invented.
- **Web results.** Nothing to add: `utils/toolStates.ts` (`bigscapeState`, `noGcfWords`) already words `metadata.bigscape` `skipped` with its recorded reason, so the GCF Network page ("BiG-SCAPE was skipped for this dataset (<reason>), so no BGC has a GCF ID", "No Gene Cluster Families"), the Explorer ("GCF ID (BiG-SCAPE) Skipped <reason>") and the Dashboard's tool panel print the rule's sentence unchanged (`resultStates.test.mjs` renders all three over the real record, `bigscapeStep0.records.json`, which `tests/test_step0_skips_bigscape.py` keeps equal to what the consolidation and `job_parameters` write). `frontendGuidelines.test.mjs` gained a block (the notice's branch, the note's words, the readers keep no sentence of the rule, 8 mutants).
- **Data contract.** No field is added: `metadata.bigscape` keeps its `skipped` shape, and `bgc_mining` of `JobParameters` is a free object (`docs/data_dictionary.md` §1.A and §1.C describe the new reason and the `{run: false, skipped_with_step_0: true, reason}` record).
- **Not changed.** BGC Annotate (`context_ingest` already records `gcf_membership` rows as absent for a skipped run, with the reason), the step status (a skipped BiG-SCAPE is `not_requested`, never a failure; the Step 0 consolidation keeps its `complete` level), MIBiG's search (still runs with Step 0), starfish and CoreFinder rules.
- **A test that changed.** `test_whole_starship_bgc.py::test_the_search_and_clustering_say_they_did_not_see_it` asserted that BiG-SCAPE's skip reason for a whole-sequence BGC was "no candidate BGCs ... not a prediction"; with Step 0 BiG-SCAPE is skipped by the rule, so it now asserts the rule's reason for BiG-SCAPE and keeps the MIBiG assertion (the whole-sequence completion of the reason applies to the MIBiG search only).

Docs: `docs/bgc_mining.md` (§2.2 pre-flight paragraph and the BiG-SCAPE item, §3 Step 0 input), `docs/gene_prediction.md` §3.1, `docs/data_dictionary.md` §1.A and §1.C, `config/README.md`, `config/config.yaml` (comment), `README.md`, `CLAUDE.md`.

**Verify (from a worktree on this branch):**

```bash
PYTHONPATH=$PWD/src python -m pytest -m "not integration" -q tests/test_step0_skips_bigscape.py tests/test_workflow_config.py tests/test_server_gene_prediction.py tests/test_whole_starship_bgc.py
snakemake -n --cores 2 --snakefile workflow/Snakefile --configfile .tests/integration/config/config.yaml .tests/integration/config/gene_prediction.yaml   # no bigscape_clustering
npm --prefix web test && npm --prefix web run build
```
