# T243 · Step 2 calls PARAS / PARASECT as a fourth A-domain predictor (`predictor_calls`), opt-in, in the CLI, Snakemake and the web runner

**Status:** todo

**Feature:** Structure routing

Structure routing, part (b) of T232 · effort L · depends on: T232 part (a) (the standalone `funsuite paras`, merged), T238 (the first-drawable headline) · spec: `docs/step_02_structure_routing.md` §4.2, §9.2 (E28), decisions D13, D17, D19 · `docs/step_02_structure_prediction.md` §4.3b

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, `docs/step_02_structure_prediction.md` §4.3b (what part (a) built and measured) and §4.3 (MASPR, the pattern to copy), `docs/step_02_structure_routing.md` for the sections named above, and the files listed under **Files**.

## Why this card exists

T232 part (a) wrapped PARAS and PARASECT as a local predictor (env, models fetched at setup and checksummed, a batch driver, `funsuite paras`, an adapter registered in `ToolAdapterFactory`, the licence record). Nothing in Step 2 calls it: `predictor_calls` still lists antiSMASH, Stachelhaus-NN and MASPR, the routing gate G5 counts only those, no RAIChU assembly uses a PARAS substrate, and neither the `funsuite structure` options, the `step2_structure_prediction` rule nor the web runner can ask for it. D17 already makes "any predictor's call counts" for G5 and records every predictor per A domain, so a fourth predictor adds calls and needs no routing change. This card does that.

## What part (a) measured that this card depends on

(Details and the evidence are in `docs/step_02_structure_prediction.md` §4.3b item 9.)

1. **Join key.** PARAS finds the A domains of whole proteins itself. On the demo sample it found the same ten as antiSMASH, and its `domain_nr` (counted from the protein's N terminus) equals the number of antiSMASH's `AMP-binding.N` in 10 of 10 (the gene on the minus strand included). The answer carries 1-based inclusive protein coordinates (`domain_start`, `domain_end`) to check the join against the domain Step 2 isolated; where the number of PARAS domains of a protein differs from the number Step 2 isolated (an A-OX domain, a partial domain, a second pHMM hit), no domain of that protein gets a PARAS call and a `step2_warnings` entry says why, as MASPR's window logic does. Never force a pairing by order.
2. **Send whole proteins.** The ten domains cut out of their proteins read the same in nine of ten; the 263-residue partial domain `AFUA_6G08560` read `proline 0.120` alone and `anthranilic acid 0.109` in its protein. Ask for the same proteins `funsuite maspr` asks about (`_maspr_loci_for`, the route's A-domain-allowing proteins), with the consolidated gene translation or the parent CDS translation (`metadata.protein`), keyed by `locus_tag`. Upstream's own GenBank mode keys by `protein_id`; do not use it.
3. **Vocabulary.** PARAS names its substrates in words (`proline`, `anthranilic acid`, `2-chlorobenzoic acid`; 37 for the standard model, 249 for all-substrates, 38 for PARASECT), antiSMASH and MASPR in three-letter codes (`Pro`, `4clBza`). `RaichuRunner.map_substrate` lower-cases and already names 22 of the 37 standard-model names directly (RAIChU uses the same words); 15 have no RAIChU name (`anthranilic acid`, `beta-alanine`, `homoserine`, `2,3-dihydroxybenzoic acid`, ...), and the first-drawable rule (D19) already handles a call RAIChU cannot draw. What is open is the three-letter codes of the other predictors against PARAS's words when `assembly_alternatives` decides whether two calls **agree**: `domain_options` must treat `Pro` and `proline` as one option (it compares RAIChU names, so this should hold; prove it with a test over all 37 names), and the web must show the call as the tool wrote it.
4. **What the number is.** PARAS's `confidence` is the proportion of its 1000 trees that vote for the substrate (sums to 1 over the domain; the standard model's 0.5 is upstream's own 96.9 % reliability line, no such line exists for the all-substrates model); PARASECT's is an independent interaction probability per substrate. `PredictorCall.confidence` stays as given and the record says which (`score_kind`), never rescaled and never compared with antiSMASH's constant 1.0 or Stachelhaus-NN's similarity. On the demo the three calls PARAS is least sure of (0.10 to 0.14) are the domains no other predictor settles; do **not** turn that into a rule in this card (a possible heuristic is a user decision).
5. **Cost.** One driver process per run, the model loaded once: `paras` 13.7 s and 0.94 GB for the demo's 136 proteins, `parasect` 10.5 s and 0.48 GB, `paras-all-substrates` 12.8 s and **7.3 GB**. The all-substrates model must not be offered in the web launcher by default.
6. **Version.** The environment pins PyPI `paras` 2.0.2. GitHub `main` (tag `release-2026.10.04`, version 2.0.3, not on PyPI at 2026-10-16) fixes hit-group and A-OX domain tracking and checks the exit status of `hmmpfam2` / `hmmscan`; if PyPI has 2.0.3 when this card runs, moving to it is the pin in `paras.py`, the hashes in `paras.post-deploy.sh` and `paras.yaml` together (a new environment, rebuilt by `funsuite setup` through the spec fingerprint), plus a rerun of the A/B against upstream's own commands (§4.3b item 9).

## Decisions the card needs from the user (ask before coding; recommendations in bold)

1. **Which models enter `predictor_calls`.** **PARAS standard (`paras`) only, as `tool = PARAS`**, with PARASECT (`tool = PARASECT`) and the all-substrates model as explicit options of the command (`--paras-model`), not default. Alternative: PARASECT beside PARAS by default (two independent opinions per domain, 38 extra probabilities per domain to store).
2. **Opt-in or default.** **Opt-in everywhere (CLI flag, Snakemake `step2.paras.enabled`, a launcher checkbox), like MASPR, CHAMOIS and Deep-PK**, because it needs `funsuite setup --tools paras` (213 MB, a 764 MB environment) and 1 GB of memory. Alternative: default on once `funsuite setup` has installed it.
3. **Where its top-k goes.** D19 adds a recorded top-k only while the combinations still fit the cap of 8, and the predictors' own calls come first. **PARAS's top-5 is recorded in the call's alternatives and follows D19 like MASPR's**; the headline stays the first drawable call by `predictor_calls` rank, and the rank of PARAS in that order must be stated (after antiSMASH and MASPR by default, because they are what the design already settled) and tested.

## Task card

Files (about the MASPR integration of T37/T190/T233/T194 in size; the list is long because the new predictor is wired in all three paths): `src/funsuite_bgc_np/step2_structure_predictor.py` (a `ParasRunner` beside `MasprRunner`: prepare, join, `predictor_calls` entry, `metadata.paras`, `metadata.tools` string, warnings), `src/funsuite_bgc_np/paras.py` (only what the runner needs; the driver and the pins are T232's), `src/funsuite_bgc_np/cli.py` (`funsuite structure --paras [--paras-model M]`, `--paras-output FILE` for a `funsuite paras` JSON as an external file), `src/funsuite_bgc_np/setup_tools.py` (`required_tools_for_step(2, paras=True)` and the `SetupStep("paras", rule_envs=("raichu.yaml",))` that the Snakemake rule needs; `tests/test_setup.py` pins `rule_envs` equal to the rules' envs), `src/funsuite_bgc_np/server/pipeline_runner.py` and `job_manager.py` (opt-in option, pre-flight with the Step 2 interpreter, a progress card, `job_parameters`), `workflow/rules/step_02_structure_prediction.smk`, `workflow/scripts/run_structure_prediction.py` and `strategies/structure_strategies.py` (`step2.paras`), `workflow/rules/common.smk` (parse-time check of the new keys), `config/config.yaml` and `config/README.md`, `src/funsuite_bgc_np/consolidation/models.py`, `web/src/types/bgc.ts`, `docs/data_dictionary.md` and `web/src/tests/dataIngestion.test.mjs` (the `tool` vocabulary of `PredictorCall`, `metadata.tools`, `metadata.paras`; old reports must load), the web launcher (`HomePage.tsx`, the progress card, `AboutPipelinePage.tsx`) and `web/src/tests/frontendGuidelines.test.mjs` for the new UI (AGENTS.md's frontend rules), `README.md`, `CLAUDE.md`, `docs/step_02_structure_prediction.md` (§4.3b item 10 and §5), `docs/step_02_structure_routing.md` (section 8 table, E28), tests.

Do:
0. Ask the three decisions above; record the answers in this file.
1. Read `docs/step_02_structure_prediction.md` §4.3b; run `funsuite paras` on a read-only copy of the demo to see the output; the contract of `paras.run_paras` / `ParasDriver` is T232's and does not change.
2. `ParasRunner`: one driver process per sample (all route-allowed proteins in one FASTA), joined to Step 2's A domains by `(locus_tag, domain_nr)` with the coordinate check of item 1; a protein whose count differs gets no call and a `step2_warnings` entry; the call is `PredictorCall(tool="PARAS", method=upstream:paras@2.0.2-zenodo-18682178, substrate, confidence, rank)`; `metadata.paras` records the model, file, sha256, versions, `score_kind` and the driver runs; `metadata.tools` lists `PARAS (2.0.2)`.
3. Routing: no change to the gates; test that a domain only PARAS calls passes G5, and that a domain PARAS and MASPR call with different substrates is a disagreement for `assembly_alternatives` (T234) while `Pro` against `proline` is not.
4. Wire the options in the CLI, the rule and the web runner exactly as MASPR/CHAMOIS are wired; the pre-flight verifies `paras` only when asked, and a missing piece fails before any job naming `funsuite setup --tools paras` (the Snakemake `onstart` gate and the web runner use the same `required_tools_for_step`).
5. Data contract (models, TypeScript, dictionary, ingestion test) and the web UI; the running frontend never shows a PARAS value that the report does not carry.
6. Docs and the licence record stay as T232 left them (nothing new is shipped); update the guide, README, CLAUDE.md and `config/README.md`.

Verify:

```bash
python -m pytest -m "not integration" -q && ruff check src workflow tests
uvx snakefmt==2.0.3 --check workflow Snakefile && snakemake -n --configfile .tests/integration/config/config.yaml
npm --prefix web ci && npm --prefix web test && npm --prefix web run build
# real data, read-only copies of the demo samples; the models and the env through the T232 overrides
FUNSUITE_PARAS_DIR=<scratch>/third_party_paras FUNSUITE_PARAS_ENV=<scratch>/envs/funsuite-paras \
  funsuite structure "$COPY/NC_007199.1" --paras --log-dir "$(mktemp -d)"
```

Done when: a `--paras` run puts a `PARAS` entry in `predictor_calls` of the ten demo A domains identical to `funsuite paras` (same substrates and numbers), a run without the flag is byte-identical to the base (Step 2 report, TSVs, RAIChU drawings) on the four read-only copies, the routes are unchanged, the Snakemake gate and the web runner stop before any job when the piece is missing, the web shows the call as recorded, and the standard gates pass.

Commit: `feat(step2): call PARAS/PARASECT as a fourth A-domain predictor, opt-in, recorded in predictor_calls`

## Reporting

The final report carries: the branch and the commit hash; what changed per file group; each `Verify` command and its result with counts; the base-against-branch evidence (a run without the flag identical to the base; a run with it, domain by domain against `funsuite paras`); what stayed unverified and why; the exact commands to run the feature; the commit message as committed; and any open question of `docs/step_02_structure_routing.md` section 11 that the work touched.
