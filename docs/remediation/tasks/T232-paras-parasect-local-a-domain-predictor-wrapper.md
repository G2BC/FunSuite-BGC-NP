# T232 · LATER: a PARAS/PARASECT wrapper, a local A-domain substrate predictor with its own env

**Status:** done (board review of 2026-11-04, decision 77: part (a) is `3efc8ec8`, part (b) is card T243 (PR #207) and T453 made PARAS a default predictor; nothing is left)

**Feature:** Structure routing

Structure routing, later · effort L · depends on: T233 (and the user's go) · spec: `docs/step_02_structure_routing.md` §4.2, §9.2 (E28)

**Order.** The other cards of this feature merge in the order T227, T228, T229, T233, T234, T230, T235, T231, T236; this one is later and starts only on the user's go, after T233 is merged. T226 is done.

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, `docs/step_02_structure_routing.md` and the files listed under **Files**.

## Decided (the user, 2026-10-08)

**D13**: PARAS/PARASECT as a **later, separate card only**: a local A-domain predictor (AGPL-3.0 code, CC BY 4.0 models from Zenodo 18682178), in its own env, with a licence record, the scikit-learn 1.8 against Python 3.9 question tested, and `--model_dir` **pre-filled at setup** so nothing downloads at run time. **Not** DeepSeMS (design E25), **not** PRISM 4 (a web application only, E30).

**Approved on 2026-10-08 (D18):** nothing in the 29 answers changes this card; it stays later and opens only on the user's go. Item 10 (the T228 split) and D17 mean a fourth predictor adds calls to `predictor_calls` without a routing change.

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, `docs/step_02_structure_routing.md` (the design; read the sections this card names) and the files the card lists. Do **not** read the audit report, its journals, or other task files (except a dependency card this one names, and only the section it cites).
2. Budget: one task = one branch = one commit, in its own git worktree off the branch of the card it depends on; never touch the main checkout, `~/funsuite-demo/` (read-only), `third_party/` or port 8080.
3. Rules that apply to every card: no downloads at run time; the running frontend never shows mock data; anything marked *unverified* is measured, never guessed (reproduce on the base build first); a data-contract change goes in `consolidation/models.py`, `web/src/types/bgc.ts`, `docs/data_dictionary.md` and `web/src/tests/dataIngestion.test.mjs` together, and old reports on disk must still load; `ruff check src workflow tests` stays at 0 findings. This card is opened only when the user says so; it is not part of the routing's first phases. A new tool is wired in the CLI, Snakemake (adapter and `ToolAdapterFactory`), the web runner, `setup_tools.py` (a `SetupStep` and a `TOOL_ENVS` entry) and the package `ToolRegistry`, with a row in `CLAUDE.md` and `README.md` for each new variable.
4. Every task ends with: its `Verify` commands run and their output reported honestly; the docs the card names updated (`AGENTS.md` documentation rule); the Conventional-Commits message printed (commit only when asked); the card's `**Status:**` line set in this file (never edit `docs/remediation/README.md`: it is an index and the decisions, see its "How the board works").

## Why this card exists (state on 2026-10-08, after T225)

Step 2 has three A-domain predictors: antiSMASH's consensus, the FunSuite Stachelhaus-NN heuristic and the local MASPR driver (ranking only, `confidence: null`). The reference card names PARAS/PARASECT as the A-domain predictor for fungal NRPS, and the literature check confirms its numbers (design E28): 252 fungal against 2,900 bacterial A domains, then 494 fungal added; fungal accuracy about 74 % (substrate-stratified) and 48 % (taxonomy-stratified); on an independent 130-domain fungal benchmark PARAS about 70 % and PARASECT about 66 % (Terlouw et al., *JACS Au* 2026, DOI 10.1021/jacsau.5c01636). It runs locally. D17 already makes "any predictor's call counts" for G5 and records every predictor per A domain (`predictor_calls`), so a fourth predictor needs no routing change: it adds calls.

Open facts to measure in the card, not assume: whether the pickled models (scikit-learn 1.8.0) load in the Python the README names (3.9) and in the env the repository can build on osx-arm64 and linux-64; which of `hmmer`, `hmmer2` and `muscle` resolve in conda on both; the exact `--model_dir` layout and the sha256 of the Zenodo files; whether PARAS or PARASECT (or both) is wanted.

## Task card

**T232 · Wrap PARAS/PARASECT as a local predictor: env, assets at setup, a driver, a CLI command and a `predictor_calls` entry** — L · spec §4.2, E28 —

Files (a card lists about ten; this one is more and **splits when it is run**: (a) env, setup, assets, licence and the standalone `funsuite paras`; (b) the Step 2 integration as a fourth predictor, the web runner and Snakemake): `workflow/envs/paras.yaml` (new, pinned), `src/funsuite_bgc_np/setup_envs.py` and `setup_tools.py` (a `TOOL_ENVS` entry and a `SetupStep` that downloads the models into `third_party/paras` with a pinned sha256), `src/funsuite_bgc_np/tool_assets.py` and `tool_envs.py` (`FUNSUITE_PARAS_DIR`, `FUNSUITE_PARAS_ENV`, with their rows in `CLAUDE.md` and `README.md`, which a test enforces), `src/funsuite_bgc_np/paras.py` (new: the wrapper and a batch driver run in the env, as `maspr_driver.py`), `src/funsuite_bgc_np/base.py` (`ToolRegistry`), `workflow/scripts/adapters/paras.py` and `workflow/scripts/factory.py`, `src/funsuite_bgc_np/cli.py`, `docs/third_party_licenses.md` and `NOTICE` (AGPL-3.0 code, CC BY 4.0 models: the licence record), `docs/step_02_structure_prediction.md`, tests.

Do:
0. Check the user's go and T233 merged.
1. Read PARAS's own documentation for the exact command sequence and file formats before writing a flag (`pip install paras`, FASTA or GenBank input, `--model_dir`); never reimplement the model.
2. Build the env in a scratch prefix first and record the scikit-learn / Python result; if 1.8 does not load under the env's Python, say so and pick the env's Python from the model's requirement, not the README's.
3. `funsuite setup` downloads and verifies the models into `third_party/paras`; the pre-flight (`check_tool_health`, `ensure_tool_ready`, the `onstart` gate) only verifies; with `--model_dir` pointing at the filled directory nothing downloads at run time (test it with the network denied, as T191 did for NP-Classifier).
4. A batch driver in the env answers every A domain of a sample in one process; each answer enters `predictor_calls` with `tool = PARAS` (and the model's top-k as alternatives) and `method = upstream:paras@<version>`; the confidence is the model's own number or `null`.
5. Wire the CLI, Snakemake and the web runner (it is opt-in, like MASPR, unless the user decides otherwise), and the licence record.

Verify:

```bash
python -m pytest -m "not integration" -q && ruff check src workflow tests
uvx snakefmt==2.0.3 --check workflow Snakefile && snakemake -n --configfile .tests/integration/config/config.yaml
funsuite setup --check-only                       # the new tool reports ready only after funsuite setup --tools paras
funsuite paras "$COPY/NC_007199.1" --log-dir "$(mktemp -d)"   # on the demo's 10 A domains; compare with the MASPR and antiSMASH calls
```

Done when: PARAS/PARASECT calls the demo's A domains from a local env with no network, setup verifies its models by checksum, the licence record is in `docs/third_party_licenses.md` and `NOTICE`, and the standard gates pass.

Commit: `feat(paras): wrap PARAS/PARASECT as a local A-domain predictor with its models fetched at setup`

## Outcome

Part (a) done on 2026-10-16, one commit on `t232-paras-env-setup-assets-and-standalone-command` (base `origin/main` `f12ac72`). The user's go ("continue with the 4 left cards") was given the same day; T233 and the whole routing chain were merged. Part (b) is the new card **T243** (`docs/remediation/tasks/T243-step2-paras-parasect-as-a-fourth-a-domain-predictor.md`), with the three decisions it needs from the user.

**What was built.** `workflow/envs/paras.yaml` + `paras.post-deploy.sh` (conda env `funsuite-paras`, a helper env without the funsuite package, `FUNSUITE_PARAS_ENV`); `src/funsuite_bgc_np/paras.py` (the pins, the asset root `FUNSUITE_PARAS_DIR`, the pre-flight `check_paras_health`, the installer `bootstrap_paras`, the input reader, `ParasDriver`, the payload) and `paras_driver.py` (the file run by path in the env); `setup_envs.TOOL_ENV_SPECS` and `setup_tools.SETUP_STEPS` entries, `KNOWN_TOOLS`, `check_tool_health` / `bootstrap_tool` branches; `funsuite paras` and `funsuite bootstrap-paras` (`timeouts.paras`, `--cpus`, `--log-dir`); the adapter `workflow/scripts/adapters/paras.py` registered in `ToolAdapterFactory`; `"paras"` in `STEP_TOOL_ORDER[2]` (the package's step registry: Step 2 and 3 tools are names there, not `BaseTool` instances); `defaults.TOOL_TIMEOUTS_MIN`, `config/config.yaml` and `common.smk` (`timeouts.paras`); README, CLAUDE.md (two new variable rows), `config/README.md`, `docs/step_02_structure_prediction.md` (new §4.3b and §5.9), `docs/third_party_licenses.md` and `NOTICE` (the licence record). No Snakemake rule, no web runner change and no schema change: Step 2 does not call PARAS yet.

**The four facts the card asked to measure (2026-10-16, darwin/arm64).**
1. *Do the scikit-learn 1.8.0 pickles load in the README's Python 3.9?* **scikit-learn 1.8.0 does not exist for Python 3.9** (the solver: `scikit-learn 1.8.0 would require python_abi =3.11 ... 3.14`). On 3.9 the newest is 1.6.1, which loads all of them with an `InconsistentVersionWarning` and gave exactly the same probabilities on the ten demo signatures (max abs diff 0.0), **but upstream's commands compare the installed version with `model_metadata.txt` and then re-train the model from the data they ship instead of loading the published one**. The environment therefore pins Python 3.12.15 and scikit-learn 1.8.0 and the driver refuses any other version. All four models load under 1.8.0 on 3.12 (peak resident memory of a whole run: 0.94 GB for `paras`, 7.3 GB for `paras-all-substrates`).
2. *Do `hmmer`, `hmmer2` and `muscle` resolve on both platforms?* Yes, natively on osx-arm64, osx-64 and linux-64: hmmer 3.4, hmmer2 2.3.2 (`hmmpfam2`), muscle 3.8.1551 (arm64 builds `_8`, `_9`). No Rosetta. The whole spec solves on the three (built and run on osx-arm64 only).
3. *The `--model_dir` layout and the checksums.* PyPI 2.0.2's commands have **no `--model_dir`**: they take `-t` (the scratch directory, which also receives the model, downloaded there if absent). `--model_dir` exists only on GitHub `main` (tag `release-2026.10.04`, version 2.0.3, not on PyPI at 2026-10-16). Both expect a flat directory: the archives under their Zenodo names and `model_metadata.txt`. `FUNSUITE_PARAS_DIR` (default `third_party/paras`) is that directory. The driver does not use either option: it loads the pinned file itself and calls `parasect.api`. Pinned (Zenodo record 18682178, `model.paras.gz` 43,436,488 B `07afc27a...8198`; `all_substrates_model.paras.gz` 132,389,913 B `068c15b8...d5a`; `model.parasect.gz` 21,338,238 B `afbabdc0...d1a`; `bacterial_model.parasect.gz` 16,468,771 B `eaf26ce7...65d4`; `model_metadata.txt` 143 B `239a33c7...d73d`; the record publishes md5 only, which is checked too; the full values are in `paras.py` and the guide).
4. *PARAS, PARASECT or both?* **Both, as four models of one tool**: `funsuite paras --model paras` (the default, the 37-substrate standard PARAS), `paras-all-substrates` (249 substrates, 7.3 GB peak), `parasect` (38 substrates, interaction probabilities) and `parasect-bacterial`; the model name is in the answer (`model`, `model_file`, `model_sha256`) and `method` is `upstream:paras@2.0.2-zenodo-18682178` or `upstream:parasect@...`. Their numbers are different quantities and the answer says so (`score_kind`).

**Decisions taken in this card.** (1) The code is PyPI `paras` 2.0.2, not GitHub `main` 2.0.3: PyPI is what the README installs, and its wheel and sdist have published sha256, which `paras.post-deploy.sh` checks with `--require-hashes` (a GitHub archive has none that is stable). The cost: 2.0.2 has no `--model_dir` (unneeded) and does not check the exit status of `hmmpfam2` / `hmmscan`, which the driver compensates by insisting that both result files are non-empty before it believes `no adenylation domains found`. Moving to 2.0.3 when PyPI has it is one pin (the card T243 says so). (2) A driver that calls `parasect.api.run_paras` / `run_parasect` instead of wrapping the `paras` / `parasect` commands: the commands would download a missing model and re-train on a version mismatch (neither may happen at run time), write a rounded TSV and key proteins by `protein_id`; the API is what they call, and the A/B below shows the same numbers. (3) Proteins are keyed by `locus_tag` for GenBank input (design rule R6); upstream's GenBank mode keys by `protein_id` (`XP_750850.1` for `AFUA_6G09610`), which stays in the answer. (4) Coordinates: 1-based inclusive, with upstream's own slice (`upstream_start` 0-based) beside them.

**Verified.**
- *Unit tier*: `python -m pytest -m "not integration" -q` 3681 passed, 64 deselected, 462 subtests (the base was ~3599: +76 `tests/test_paras.py`, +6 elsewhere: setup, log directories, CPU options). `tests/test_paras.py` never opens a network connection (an autouse fixture refuses it) and covers the pins and the spec, the pre-flight, the installer, the input, the launcher (against a stand-in driver), the real driver script (against fake `parasect.api`, `joblib`, `sklearn`), the CLI, the wiring and 6 mutants. `ruff check src workflow tests` 0; `uvx snakefmt==2.0.3 --check workflow Snakefile` and `snakemake -n --configfile .tests/integration/config/config.yaml` clean. The web was not touched (not run).
- *Real data, network denied* (`sandbox-exec -p '(version 1)(allow default)(deny network*)'`, control: a socket to zenodo.org raised `gaierror`): the demo sample `NC_007199.1` (136 proteins of its six antiSMASH regions, a read-only copy). **Same answers as upstream's own commands**: `paras ... -n 5` and `parasect ...` (2.0.2, same environment, model files linked into its `-t` directory) against `funsuite paras --top-n 5` on the same FASTA: the same 10 domains and the same five substrates with exactly equal numbers, 10 of 10, for each of the four models. Time and memory (whole run, model load included): `paras` 13.7 s / 0.94 GB, `parasect` 10.5 s / 0.48 GB, `parasect-bacterial` 10.5 s / 0.42 GB, `paras-all-substrates` 12.8 s / 7.29 GB, `--profile-alignment` 17.1 s.
- *Setup machinery for real*: `setup_envs.ensure_tool_env(TOOL_ENVS["paras"])` into a scratch `CONDA_ENVS_PATH` (764 MB, about 2 minutes; the post-deploy script ran, `pip check` passed) and `bootstrap_paras` into a scratch directory (61 s for 213 MB, a rerun 0.1 s; the independent download reproduced the pinned sha256). `funsuite setup --check-only --tools paras`: **not ready** with overrides pointing at empty directories (naming each missing file and `funsuite setup --tools paras`), **ready** after the scratch setup; a model directory whose `model_metadata.txt` was altered (scikit-learn 1.6.1 recorded) stopped `funsuite paras` in the pre-flight (`does not match the pinned sha256`) before any process started.
- *Comparison with the other predictors* on the demo's ten A domains: see the table in the guide §4.3b item 9 (antiSMASH / Stachelhaus-NN from the stored report, MASPR run live with `funsuite maspr`, PARAS, PARAS all-substrates, PARASECT). PARAS agrees with antiSMASH on 7 of the 8 domains antiSMASH calls (the eighth, `4clBza`, is a chlorobenzoate the standard model does not have; the all-substrates model says 2-chlorobenzoic acid). Its three weakest calls (0.10 to 0.14) are the domains no other predictor settles (two are the Stachelhaus-NN fallbacks; MASPR made no call on one and was not asked about the other).
- *Other inputs*: a protein FASTA (a header with a description and a trailing `*` included), a GenBank file, a sample's `antismash` directory or report path; the ten domains cut out of their proteins read the same in nine of ten (the 263-residue partial domain differs); a protein with no A domain exits 0 with an empty list and upstream's note.

**Not verified.** linux-x86-64 and osx-64 builds (solved only); the real `funsuite setup --tools paras` against the named environments (the user's; the root env needs `conda deactivate && conda activate funsuite-bgc-np` afterwards); a genome with many NRPS (the demo has 10 A domains; the run is one process, time dominated by loading the model and by `hmmpfam2` / `hmmscan`); a web job (the web does not call it).

**Things noticed, not done.** (1) PyPI 2.0.2 and GitHub 2.0.3 differ (A-OX domains, hit-group coordinates, hmmer exit-status checks); see T243. (2) Upstream's output file prints the 0-based start of the A domain; FunSuite's answer converts it. (3) The licence of the training data (`parasect.db`, CC BY 4.0 per the repository README) is not among the licence files of the 2.0.2 wheel (`LICENSE.txt`, AGPL-3.0, only); recorded in `docs/third_party_licenses.md`, no one was contacted. (4) The user's `funsuite view` and other cards' servers were running during the checks; nothing of theirs was touched.


## Reporting

The final report carries: the branch and the commit hash; what changed per file group; each `Verify` command and its result with counts (pre-existing failures named as such); the base-against-branch evidence this card asks for; what stayed unverified and why; the exact copy-pasteable commands to run and test the feature; the commit message as committed; and any open question of `docs/step_02_structure_routing.md` section 11 that the work touched, with what was found.

## Board review (2026-11-04)

Closed as done. Not carded, from the review: `--paras-output` was never built; no real PARAS run on the Linux host is recorded.
