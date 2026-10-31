# T616 · With Step 0, BGC Mining always skips BiG-SCAPE

**Status:** todo, decided (the user's instruction of 2026-10-31; queued right after T599, before T600)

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
