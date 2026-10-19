# T243 · Step 2 calls PARAS / PARASECT as a fourth A-domain predictor (`predictor_calls`), opt-in, in the CLI, Snakemake and the web runner

**Status:** done (t243-step2-paras-as-a-fourth-a-domain-predictor, one commit on origin/main `247d910`; the user's three answers of 2026-10-19 recorded under Decided. Unit tier 3780 passed (base 3681; 95 new in `tests/test_step2_paras.py` with 6 mutants killed, the rest in the runner, server, setup and paras tests), the Step 2 subset with RAIChU on the path 1376 passed, ruff 0, snakefmt and `snakemake -n` clean (also with `step2.paras` on, an unknown model and a misspelt key refused at parse time), web 899 pass + 18 skipped (base 895 + 18), build. REAL, network denied, env and models built by the real setup code into scratch: without `--paras` the Step 2 outputs of the four samples (116 BGCs) are byte for byte the base's (18 of 18 files, BGC-MAP included); with it the 17 PARAS calls in the records and the join on every A domain (10/10 demo, 12/12 Rickiella, 19/19 GCF) equal `funsuite paras`; routes 116/116 unchanged; only demo BGC_008 gains 3 alternatives from PARAS's top 5 (headline unchanged); the Snakemake `onstart` gate and a real web job stop before any job naming `funsuite setup --tools paras`; a real Snakemake job with `step2.paras.enabled` wrote the same report as the CLI; the launcher box and the core Details rendered in headless Chrome at 1280/390/320 px, light and dark. Not run: PARASECT / all-substrates inside Step 2, a complete web job, linux; `--paras-output` not built (see Outcome))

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

## Decided (the user, 2026-10-19: "follow recommendations")

1. **Only the PARAS standard model (`paras`) enters `predictor_calls` by default, as `tool = PARAS`.** PARASECT (`tool = PARASECT`) and the all-substrates model are explicit choices of a model option (`--paras-model`), never the default.
2. **Opt-in everywhere, like MASPR, CHAMOIS and Deep-PK:** a flag on `funsuite structure` (`funsuite mine` passes no Step 2 option, so it has none), `step2.paras.enabled` (default `false`) with its model key in the Snakemake config, and an unchecked launcher checkbox in the web runner. The all-substrates model (7.3 GB peak) is **not** offered in the web launcher.
3. **PARAS's top-5 goes into the call's alternatives and follows D19 exactly like MASPR's** (added one rank at a time, only while the combinations fit the cap of 8). Its rank in the `predictor_calls` order is **after antiSMASH and MASPR**; the guide states it and a test pins it, the first-drawable headline included: PARAS's call is used only when no earlier predictor's call is drawable.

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

## Outcome

Done on 2026-10-19, one commit on `t243-step2-paras-as-a-fourth-a-domain-predictor` (base `origin/main` `247d910`). The guide is
`docs/step_02_structure_prediction.md` §4.3b item 10 (and §4.11, §5.10); the record is in `docs/data_dictionary.md` (§7.A metadata,
§7.D `metadata.paras`, §7.F stage `paras`, §7.O `PredictorCall.score_kind` / `alternatives`, new §7.O2 `PredictorAlternative`, §1.C
`step2.paras`).

**What was built.** `ParasRunner` (`step2_structure_predictor.py`): one `ParasDriver` process per sample (T232's driver, unchanged)
asked by `process_sample` up front about the whole proteins of `RoutingResult.maspr_loci` (the proteins MASPR is sent, through the
new `locus_proteins`), joined to Step 2's A domains by `(locus_tag, domain_nr)`, Step 2's domains numbered by where their own
`sequence` lies in the protein and every pair checked to overlap (1-based inclusive residues); a protein that does not join gets no
call, `metadata.paras_note` on each of its domains and one `paras` warning per BGC. The call goes **last** in `predictor_calls`
(`tool` PARAS / PARASECT, `method` `upstream:paras@2.0.2-zenodo-18682178`, PARAS's own word and number, `score_kind`, its ranks 2-5 as
`alternatives`), and is the headline only of a domain no other predictor called. `assembly_alternatives.DomainCalls.top_k` adds the
calls' own alternatives after the headline tool's top-k (D19 unchanged otherwise). `PredictorCall` gains two optional fields that a
wrap serializer leaves out when unset (so every other call, and a report written before, serialises byte for byte as before) and the
new `PredictorAlternative`. Wiring: `funsuite structure --paras [--paras-model M]` (`--paras-model` alone is refused);
`required_tools_for_step(2, paras=...)`; `step2_paras_from_config` for the `onstart` gate, `paras_cli_options` in the three structure
strategies (`step2.paras.enabled` / `model`, `--config` strings read like `deeppk.enabled`), `common.smk` refuses a misspelt key or
an unknown model, `run_structure_prediction.py --paras`; `SetupStep("paras", rule_envs=("raichu.yaml",))`; the web runner
(`paras` launch boolean, pre-flight with the Step 2 interpreter before Step 1 and again with the Step 2 tools, `--paras --paras-model
paras` only, the opt-in `paras` card filled from `metadata.paras`, `job_parameters.step2.paras`, availability for the launcher); the
launcher's unticked "Add PARAS substrate calls" box with its readiness and launch blocker; the core Details print a call's
`score_kind` and alternatives as recorded (`structureRoute.ts` stays the one reader); About, Help and the progress completion text
name it.

**Measured (2026-10-19, darwin/arm64, read-only copies of the four samples, network denied under `sandbox-exec` for every PARAS run;
`funsuite-paras` built by the real `setup_envs.ensure_tool_env` under a scratch `CONDA_ENVS_PATH`, the five model files by the real
`bootstrap_paras` into a scratch `FUNSUITE_PARAS_DIR`, 213 MB).**
- Without `--paras`, branch against base (`git archive origin/main`), same output paths: `step2_predictions.json` (but `created_at`),
  `stachelhaus_nn_predictions.tsv`, `structure_routes.tsv`, `fungi_bgc_consolidated_with_structures.json` and the RAIChU SVGs (the
  pathway SVG byte-identical, the product SVG but matplotlib's date and clip ids) are identical for NC_007199.1, NC_007198.1,
  Rickiella_edulis and GCF_000585535.1: 18 of 18 files, BGC-MAP run.
- With `--paras`: the A domains of the demo (antiSMASH / Stachelhaus-NN / MASPR (T232's live run) / PARAS):

  | A domain | antiSMASH | Stachelhaus-NN | MASPR | PARAS (vote fraction) | In a Step 2 record? |
  | :-- | :-- | :-- | :-- | :-- | :-- |
  | AFUA_6G03480 .1 | Pro | Phe | Pro | proline 0.138 | BGC_003 (Partial), rank 3 |
  | AFUA_6G08560 .1 | (X) | Ile | no call | anthranilic acid 0.109 | BGC_006 (Partial), rank 2 |
  | AFUA_6G09610 .1 | Trp | not recorded | Trp | tryptophan 0.732 | no: mixed locus BGC_007 (read for gate G5 only) |
  | AFUA_6G09660 .1 | Phe | not recorded | Phe | phenylalanine 0.916 | no: BGC_007 |
  | AFUA_6G09660 .2 | Ser | not recorded | Ser | serine 0.894 | no: BGC_007 |
  | AFUA_6G12050 .1 | Ala | Ala | Ala | alanine 0.782 | BGC_008 (Assembled), rank 3 |
  | AFUA_6G12080 .1 | 4clBza | Ala | Trp | anthranilic acid 0.915 | BGC_008, rank 3 |
  | AFUA_6G12080 .2 | Trp | Trp | Trp | tryptophan 0.875 | BGC_008, rank 3 |
  | AFUA_6G12080 .3 | Ala | Ala | Ala | alanine 0.817 | BGC_008, rank 3 |
  | AFUA_6G13920 .1 | (X) | Ile | not asked | leucine 0.099 | no: BGC_009 is Class only, no protein is sent |

  The 6 recorded PARAS calls of the demo, 5 of Rickiella and 6 of GCF_000585535.1 (17) carry exactly the substrate, the number and
  the top 5 that `funsuite paras` gives on the same sample; `ParasRunner` with the real driver over **every** A domain Step 2
  isolates (whatever the route) matched `funsuite paras` 10 of 10 (demo), 12 of 12 (Rickiella) and 19 of 19 (GCF); the 4 left are
  Step 1 Pfam domains with no protein sequence (no call, a `paras` warning). Routes: `structure_routes.tsv` and every record's route
  fields identical with and without the flag, 116 of 116 (1 / 20 / 18 / 27 / 10 / 40). The only other change is demo BGC_008, the
  one Assembled record: headline unchanged (whole cyclic tetrapeptide, BGC-MAP 0.3018); PARAS's `anthranilic acid` folds into the
  `4clBza` option (both drawn as RAIChU's sentinel) and its top 5 adds `valine` 0.013, `isoleucine` 0.009 and `serine` 0.008
  (`alanine` 0.012 folds into the headline's option): 5 combinations, 4 alternatives (3 whole, the `4clBza` fragment).
- Cost: `funsuite structure --paras` 13.8 s and 14.3 s (Rickiella, GCF) against 2.2 s; 174 s against 159 s on the demo, whose run
  is BGC-MAP's (peak 9.8 to 12.7 GB over the three runs); `funsuite paras` standalone 12.4 to 21.0 s, 0.94 GB.
- Snakemake: with `step2.paras.enabled: true` and `FUNSUITE_PARAS_ENV` / `FUNSUITE_PARAS_DIR` pointing at nothing, a real
  `snakemake --cores 4` stopped in `onstart` before any job (`Tool 'paras' failed pre-flight verification with <the Step 2
  interpreter>`, every missing file and the env named, `funsuite setup --tools paras`); with them set, the `step2_structure_prediction`
  job ran `funsuite structure ... --paras --paras-model paras` and wrote a report equal to the CLI's (`created_at` and paths aside)
  and the same two TSVs. The worktree's code ran through a `funsuite` wrapper and a raichu-env wrapper (no `--use-conda`).
- Web: a real job (`POST /api/pipeline/start`, `paras: true`, PARAS missing) passed its Step 1 pre-flight and failed at the PARAS
  pre-flight with the Step 2 interpreter before any tool ran (no results directory). Headless Chrome (CDP), launcher box on a server
  where PARAS is ready and one where it is not, light and dark at 1280 / 390 / 320 px (12 states): unticked by default, 16 px box,
  label 13.33 px, status 12.33 px, text contrast 6.01:1 or more (light) and 10.4:1 or more (dark), keyboard ring 5.12:1 / 10.88:1,
  Space ticks it, no page overflow, the "PARAS: this server cannot run it" blocker and the disabled launch only where it is not ready.
  Step 2 tab core Details of BGC_008, BGC_003 and BGC_006 (18 states): the PARAS line as recorded (`PARAS: anthranilic acid
  (confidence 0.915, as the predictor gave it; score kind vote_fraction)`, then its four next substrates), 13.33 px, 7.24:1 or more,
  no overflow.

**Not done / not verified.** (1) `--paras-output FILE` (named in the card's file list, not in its Do list): not built. A `funsuite
paras` JSON carries no protein sequence, so the join's coordinate check could not tell the file's proteins from Step 2's; a later
card can add it with the protein sequences (or their sha256) in the file. (2) PARASECT and the all-substrates model inside Step 2
were not run live (the same driver T232 ran them through; the labels are unit-tested). (3) A complete web job with PARAS (Steps 1-4)
and the Progress page's PARAS card were not rendered (the card's wording is unit-tested from the report). (4) linux-64 / osx-64. (5)
The `dataIngestion` real-data checks fail 2 tests on these demo reports with and without PARAS alike (starfish captains, FunBGCs ids:
the demo's Step 1 data predates T192/T134); not PARAS's.

**Noticed, not done.** PARAS's top 5 enters the alternatives whatever its number (D19 has no threshold): on BGC_008 three
alternatives come from vote fractions of 0.008 to 0.013. A threshold on PARAS's number would be a user decision (the card's item 4
already says not to make one). The CHAMOIS and Deep-PK launcher checkboxes shrink to 13 px wide beside their long labels at 390 and
320 px (the PARAS box carries `shrink-0`); not changed here.
