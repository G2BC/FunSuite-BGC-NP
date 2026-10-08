# T232 · LATER: a PARAS/PARASECT wrapper, a local A-domain substrate predictor with its own env

**Status:** todo (later: only after the user's go)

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

(empty until the card is done)

## Reporting

The final report carries: the branch and the commit hash; what changed per file group; each `Verify` command and its result with counts (pre-existing failures named as such); the base-against-branch evidence this card asks for; what stayed unverified and why; the exact copy-pasteable commands to run and test the feature; the commit message as committed; and any open question of `docs/step_02_structure_routing.md` section 11 that the work touched, with what was found.
