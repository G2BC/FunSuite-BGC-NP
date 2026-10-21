# T293 · Licensed tools from the user's own copies: SignalP 6 (fast) and DeepLoc 2.1 installed by setup; a standalone `funsuite deeploc2`

**Status:** done (t293-licensed-tools-signalp6-and-deeploc2-from-the-users-copies, <this commit>; installed for real on the author's host from the user's two packages into the main checkout's third_party/signalp6 and third_party/deeploc2, named env funsuite-deeploc2 built, FUNSUITE_DEEPLOC2_ENV stored in the root env only, ESM-1b fetched by setup; `funsuite setup --check-only --tools signalp6,deeploc2` ready for both; `funsuite deeploc2` on the package's test.fasta byte-identical to both reference tables with the network denied; 20 Af293 proteins in 55 s, 7.2 GB peak; SignalP 6 fast run once in InterProScan's container interpro/signalp:6.0i with --network none; unit tier, ruff, snakefmt and the dry run green. Not verified: SignalP inside a real InterProScan run (T255), Linux hosts, the licence questions flagged for decision 13)

**Feature:** BGC Annotate (Step 2) and Step 1's InterProScan run

Phase 0 · effort L · depends on: T262 (stacked after the decision-40 board commit) · spec: `docs/bgc_annotate.md` §4, §5, §8, §9 (T262)

**Order.** Runs first in the night queue, before T292 and the renumbering train (the user's "install … after that, continue with the cards"). It installs; it does not run either tool in the pipeline. T255 wires SignalP 6 into InterProScan 6.0.3.0's `licensed.conf`; T275 runs DeepLoc 2.1 in Step 2. Pattern: T232 part (a) (PARAS env, setup, assets and a standalone command first; the pipeline later, T243).

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, the spec sections named above and the files listed under **Files**.

## Decided (the user, 2026-10-19)

- **40** "Please install deeploc2 and signalp6 locally. I'm just running locally. If someone wants to use my pipeline including these tools, needs to download and install locally with their own license." The packages are on this host: `/Users/alexandre/Downloads/signalp6_fast` (SignalP 6.0 fast, licence `signalp-6.0_license.txt`) and `/Users/alexandre/Downloads/deeploc2_package` (DeepLoc 2.1, licence `deeploc-2.1_license.txt`). Both licences are DTU Health Tech academic licences that forbid giving the program to third parties or integrating it into software given to third parties: never commit, vendor, copy into an image or publish them; FunSuite only calls the user's installed copy.
- **39** licensed members run only when installed: a missing one is reported by the pre-flight as "not installed (licensed, optional)", never a failure of a default run, and never replaced by anything else.
- **32, 39** InterProScan 6.0.3.0 runs SignalP 6 as a member (T255, T256); DeepTMHMM2 comes from InterProScan's own image (decision 40), so this card installs nothing for it, but records its licence.

## Protocol

As the board's Protocol and every card of this feature: one fresh session, one branch, one commit, its own worktree off the branch below it in the stack; status in this file only. **Exception decided by the user:** this card runs the real install on this host (`funsuite setup` for the new steps, building the named env `funsuite-deeploc2`, writing the installed copies under the MAIN checkout's `third_party/`, where the user's own runs read them), because the user asked for it. Nothing else of the main checkout is touched.

## Facts checked on 2026-10-19 (orchestrator; re-verify before relying on them)

- **SignalP 6.0 fast package** (1.5 GB): `signalp-6-package/` with `signalp/` (the Python package, `predict.py`, entry point `signalp6=signalp:predict`), `models/distilled_model_signalp6.pt` (1,630,773,569 bytes), `requirements.txt` (`matplotlib>3.3.2`, `numpy>1.19.2`, `torch>1.7.0,<2`, `tqdm>4.46.1`), `README.md` (install, `--mode fast|slow|slow-sequential`, `--organism eukarya|other`, outputs `prediction_results.txt`, `output.gff3`, `region_output.gff3`).
- **How InterProScan 6.0.3.0 runs it** (`modules/signalp/main.nf` at tag 6.0.3.0): container `interpro/signalp:6.0i` (python 3.7, `torch~=1.13.1`, `numpy~=1.21.6`, `matplotlib~=3.5.3`, `tqdm~=4.67.1`), input `signalp_dir` = the extracted directory, then `cp -Lr ${signalp_dir}/signalp-6-package/signalp signalp; python -m signalp.predict … --mode ${mode} --model_dir ${signalp_dir}/signalp-6-package/models`; configured in a Nextflow file `params { appsConfig { signalp_euk { dir = "/full/path"; mode = "fast" } } }` and run with `-c licensed.conf` plus `--run-ml` or `--applications … signalp_euk` (`docs/licensed_applications.md` at 6.0.3.0). So the installed directory must keep that layout: `<dir>/signalp-6-package/signalp/` and `<dir>/signalp-6-package/models/`.
- **DeepLoc 2.1 package** (105 MB): `DeepLoc2/` (`deeploc2.py` with console script `deeploc2 = DeepLoc2.deeploc2:predict`, `model.py`, `data.py`, `utils.py`, `attr_prior.py`), `DeepLoc2/models/models_esm1b/*.ckpt` and `models_prott5/`, `ESM1b_alphabet.pkl`, `ProtT5_alphabet.pkl`, `setup.py` (install_requires `numpy, matplotlib, pandas, scipy, Bio, torch>=1.6, onnxruntime>=1.7.0, fair-esm, transformers, pytorch_lightning, sentencepiece`; a post-install hook calls `esm.pretrained.load_model_and_alphabet("esm1b_t33_650M_UR50S")`, i.e. downloads ESM-1b into torch's hub cache), `README.md` (`deeploc2 -f in.fasta -o out -m Fast|Accurate [-p]`; output table: id, localizations, signals, 10 localization probabilities; membrane types), `test.fasta` and `outputs/` (the user's earlier results, a reference for the test). `T5Tokenizer/T5EncoderModel.from_pretrained("Rostlab/prot_t5_xl_uniref50")` appear in `deeploc2.py` L103 and `model.py` L207: check they are reached only by the Accurate model. Note `Bio` on PyPI is not Biopython: check what it is before pinning it.
- **DeepTMHMM2:** `github.com/fteufel/DeepTMHMM2`, no LICENSE file, README "The downloadable version is free for academic use. Please inquire for commercial licensing.", pyproject classifier "MIT"; InterProScan 6.0.3.0 builds `interpro/deeptmhmm2:0.1.0-ffccb76` from the fork `matthiasblum/DeepTMHMM2` at `ffccb760dbfd…` with the checkpoints inside, and logs "DeepTMHMM2 is free for academic use. Commercial users should contact https://dtu.biolib.com/DeepTMHMM2 for licensing."

## Task card

**T293 · Install SignalP 6 (fast) and DeepLoc 2.1 from the user's licensed packages; a standalone `funsuite deeploc2`** — L

Files: `src/funsuite_bgc_np/tool_assets.py` (two asset roots), `setup_envs.py` (`TOOL_ENVS` entry `deeploc2`), `setup_tools.py` (two `SetupStep`s, `KNOWN_TOOLS`), a new `src/funsuite_bgc_np/licensed_tools.py` or one module per tool (package-path option, copy + manifest, pre-flight checks), a new `deeploc2.py` (+ a batch driver run with the env's interpreter, like `paras_driver.py`, if that is how the upstream package is best called) and the `funsuite deeploc2` command in `cli.py`, `base.py` (`ToolRegistry`), `workflow/envs/deeploc2.yaml` (new), `tests/test_deeploc2.py` / `tests/test_signalp6_assets.py` (unit tier: synthetic packages, no real weights), `README.md`, `CLAUDE.md` (the variables list), `docs/third_party_licenses.md`, `docs/bgc_annotate.md` §4/§8/§9 (DeepLoc 2.1 and DeepTMHMM2 rows). More than ten files is expected for a new tool's install wiring: say so.

Do:
1. Read the two packages' READMEs and licences, the PARAS precedent (`paras.py`, `paras_driver.py`, its `SetupStep`, `TOOL_ENVS` entry and `tool_asset_root` call) and `tool_assets.py`. Copy nothing of the upstream code into `src/`.
2. **Where the user's package comes from.** Setup reads it from an option and a variable (for example `funsuite setup --tools signalp6 --licensed-package signalp6=/path` and `FUNSUITE_SIGNALP6_PACKAGE`, `FUNSUITE_DEEPLOC2_PACKAGE`; choose names that fit the existing setup options and say why). It validates the layout, copies the package into the tool's asset root (`tool_asset_root("signalp6", …)` → `third_party/signalp6/` by default, `FUNSUITE_SIGNALP6_DIR`; `tool_asset_root("deeploc2", …)` → `third_party/deeploc2/`, `FUNSUITE_DEEPLOC2_DIR`; both under `third_party/` by decision 23's rule: tied to the checkout's install), writes a manifest (file list, sizes, sha256 of every file, the licence file's sha256, the source path, the date) and never downloads the package. Re-running setup with the same package is a no-op; a different package replaces the copy. `third_party/` is git-ignored: check it.
3. **SignalP 6:** no env of its own (InterProScan's container runs it). The pre-flight check (`check_tool_health("signalp6")` or the existing mechanism) verifies the layout InterProScan needs, the model file's size against the manifest (no hashing of 1.6 GB at every run; the full sha256 at setup and in `--check-only`), and reports "not installed (licensed, optional: install your own copy with …)" when absent. Expose the installed directory through one helper that T255 will read to write `licensed.conf`.
4. **DeepLoc 2.1:** a dedicated env `funsuite-deeploc2` (`workflow/envs/deeploc2.yaml`, pinned; a native osx-arm64 build if the stack has one, else `CondaEnvSpec.rosetta`; measure), the package copied as in step 2 and called without pip-installing it into the env at setup or run time (a driver that puts the installed copy on `sys.path` and calls upstream's own predict function or CLI, JSON/CSV in and out, one process per run, like `paras_driver.py`), the ESM-1b weights fetched by setup into torch's own hub cache (`TORCH_HOME` / `~/.cache/torch`, CLAUDE.md's rule) and verified offline by the pre-flight, `FUNSUITE_DEEPLOC2_ENV` stored like the other helper envs. Only the Fast model: `-m Accurate` is refused with a message (its ProtT5 weights would download at run time). The run must work with the network denied (use the `sandbox-exec` deny-network recipe of memory `host-tooling-state.md`, T191).
5. **`funsuite deeploc2 --fasta F --output DIR [--threads N]`**: the standalone command (`ensure_tool_ready`, `reporting.run_process` with a `TimeLimit` from `TOOL_DEFAULTS`/`timeouts`, threads from `defaults.available_cpus()`), writing upstream's own result table plus a FunSuite JSON with `method: upstream:deeploc@2.1` and the model name. The pipeline wiring (Step 2, Snakemake, web) is T275's; say so in the docs.
6. **Real install on this host (the user's request):** run the new setup steps from your worktree's code with the user's two package paths, installing into the MAIN checkout's `third_party/signalp6` and `third_party/deeploc2` (set `FUNSUITE_SIGNALP6_DIR` / `FUNSUITE_DEEPLOC2_DIR` to those paths for that run, or symlink `$WT/third_party` to the main checkout's and remove the symlink afterwards) and building the named env `funsuite-deeploc2`. Then: `funsuite setup --check-only` reports both ready; `funsuite deeploc2` on the package's `test.fasta` reproduces the user's earlier results in `outputs/` (compare the localization calls and the probabilities to the printed precision; report any difference); and on 20 real fungal proteins from one genome in `data/genomes/` (report the time and peak memory). For SignalP, run the installed copy once on the same 20 proteins in InterProScan's own way if Docker is running (`interpro/signalp:6.0i`, `python -m signalp.predict --mode fast --organism eukarya`), else in a scratch env with `torch 1.13.1` (python 3.10), and report which you used.
7. Docs: `README.md` (how a user installs their own copies, the licences, that a default run works without them), `CLAUDE.md` (the new variables in the asset-root list), `docs/third_party_licenses.md` (SignalP 6, DeepLoc 2.1: DTU academic, never redistributed; DeepTMHMM2: free for academic use per its README, no LICENSE file, MIT classifier; all three flagged for decision 13's AGPL review), `docs/bgc_annotate.md` §4 (a `subcellular_location` feature type from DeepLoc 2.1, owner T275), §8 (DeepLoc 2.1 run when installed; DeepTMHMM2 in place of DeepTMHMM 1.0), §9 (licences).

Verify:

```bash
python -m pytest -m "not integration" -q && ruff check src workflow tests
uvx snakefmt==2.0.3 --check workflow Snakefile && snakemake -n --configfile .tests/integration/config/config.yaml
funsuite setup --check-only --tools signalp6,deeploc2     # both ready on this host
funsuite deeploc2 --fasta ~/Downloads/deeploc2_package/test.fasta --output <scratch>/deeploc2-test
git status --ignored --short third_party | head                # the installed copies are ignored, never staged
```

Done when: setup installs both from the user's packages (copy + manifest, ESM-1b fetched at setup), the pre-flight reports them ready offline and "not installed (licensed, optional)" when absent, `funsuite deeploc2` reproduces the package's reference output with the network denied, SignalP 6 fast runs from the installed copy, no licensed file is tracked, and the gates are green.

Commit: `feat(setup): install SignalP 6 fast and DeepLoc 2.1 from the user's licensed packages; add funsuite deeploc2`

## Outcome

**Done on 2026-10-19** (branch `t293-licensed-tools-signalp6-and-deeploc2-from-the-users-copies`, off
`docs-board-decision-40-licensed-tools` 277cf88).

What the code does:

- `src/funsuite_bgc_np/licensed_tools.py` (new): the two packages' layouts (required files, version file and family:
  SignalP `6.0*`, DeepLoc `2.1`), the source (`--licensed-package <tool>=<dir>`, else `FUNSUITE_<TOOL>_PACKAGE`; the inner
  `signalp-6-package` / `DeepLoc2` directory is read from its parent; an archive file is refused), the copy (staging directory
  beside the root, every file hashed in and out, `.DS_Store` / `__pycache__` / `._*` left out, the old copy replaced only when
  the new one is complete, a non-empty root without a manifest never deleted), `funsuite_licensed_manifest.json` (source,
  date, version, licence file and its sha256, size and sha256 of every file), the no-op re-install of an identical package,
  and the health record: absent in the default location = `optional`, "not installed (licensed, optional)" with the
  install command; a `FUNSUITE_<TOOL>_DIR` without a copy = a failure naming the variable; a run sizes every file,
  `funsuite setup` (phase 4) and `--check-only` compare every sha256 (`setup_tools.deep_licensed_problems`).
  Option name: `--licensed-package TOOL=DIR` (repeatable) because one option serves every licensed copy, the two of this
  card and Phobius / others later (decision 39), and it names the tool the way `--tools` does.
- `signalp6.py` (new): `signalp6_dir()` and `interproscan_app_config()` (`{"signalp_euk": {"dir": ..., "mode": "fast"}}`)
  for T255's `licensed.conf`; no env (InterProScan's container runs it).
- `deeploc2.py` + `deeploc2_driver.py` (new): the `funsuite-deeploc2` helper env (`workflow/envs/deeploc2.yaml`, licensed:
  created only when a copy is given or installed), the ESM-1b pins and setup-time fetch into torch's hub cache, the
  pre-flight (copy, env packages, torch 2.5.1 / fair-esm 2.0.0 / pytorch-lightning 2.4.0, ESM-1b sizes), the input reader
  (refuses a comma in an identifier, which upstream's unquoted CSV cannot carry, and one identifier for two sequences), the
  driver (one process; checks the ESM-1b files are in the hub cache FunSuite verified before upstream's fair-esm loader could
  download, sets `HF_HUB_OFFLINE` / `TRANSFORMERS_OFFLINE`, refuses Accurate, calls upstream's `DeepLoc2.deeploc2.main` with
  `-f/-o/-m Fast/no -p/-d cpu`, `-I -B` so nothing is written into the copy), and the results (`deeploc2_results.csv` =
  upstream's table unchanged; `deeploc2_predictions.json`, `method: upstream:deeploc@2.1`, the manifest's sha256, versions).
- `setup_tools.py`: `SetupStep.licensed`, steps `signalp6` and `deeploc2` (no rule env), state `OPTIONAL` (= "not installed
  (licensed, optional)") that keeps `SetupReport.ok`, licensed tools without a copy skipped in every phase (env included),
  `licensed_sources` (a name that is not licensed or not in `--tools` is refused; `--check-only` with a package is refused).
  `setup_envs.py`: `CondaEnvSpec.licensed`; `missing_env_variables` names `FUNSUITE_DEEPLOC2_ENV` only once it was stored,
  so a user without the licence never gets a warning about it.
- CLI: `funsuite setup --licensed-package`, `funsuite deeploc2 --fasta F --output DIR [--threads N] [--model Fast]
  [--timeout-min M] [--log-dir D]` (logs in `<output>/logs`); `TOOL_TIMEOUTS_MIN["deeploc2"]` + `timeouts.deeploc2` in
  `config/config.yaml` and `common.smk`'s key list; a standalone `DeepLoc2Adapter` in `ToolAdapterFactory` (no rule runs it:
  T275). `base.py`'s `STEP_TOOL_ORDER` is untouched: its step 2 is still Chemical Structure (the renumbering is T250), and
  DeepLoc 2.1 belongs to BGC Annotate (T275 places it).
- Tests: `tests/test_signalp6_assets.py` (28) and `tests/test_deeploc2.py` (37), synthetic stand-ins only (no file of either
  package, a fake `torch`, `file://` ESM-1b stand-ins, an autouse socket refusal); `tests/conftest.py` hides the copies
  installed in the checkout's `third_party/` from the unit tier (checked by running the setup and new tests with the main
  checkout's `third_party/` patched in: 149 passed); updates to `test_setup.py`, `test_workflow_patterns.py`,
  `test_cpus.py`, `test_log_directory.py`, `test_env_variables.py`. One test asserts no tracked file of the repository is a
  file of either package and that `third_party/signalp6|deeploc2` are git-ignored.
- More than ten files (24): a new tool's install wiring (setup, envs, CLI, defaults, config, Snakemake key list, adapter,
  factory) plus the docs the card names.

**The real install on this host** (the user's request; the worktree's code, the main checkout's `third_party/` through
`FUNSUITE_SIGNALP6_DIR` / `FUNSUITE_DEEPLOC2_DIR`, `setup_all_tools(tools=["signalp6","deeploc2"], licensed_packages=...)`
with `_store_helper_variables` limited to the root env, so no other named env was changed):

- `funsuite-deeploc2` built by `ensure_tool_env` from `workflow/envs/deeploc2.yaml` in 58 s (1.2 GB; spec fingerprint
  `5b42f373...` recorded); every package native on osx-arm64; the spec also solves for linux-64 and osx-64 (dry runs).
  conda-forge's fair-esm 2.0.0 requires torch-scatter, which forces pytorch >= 2.7 on osx-arm64, so fair-esm comes from PyPI.
- SignalP 6 fast: 18 files, 1,630,854,639 bytes, `__version__ = "6.0h"` (setup.py `6.0+h`), copied into
  `third_party/signalp6`; DeepLoc 2.1: 95 files, 110,026,585 bytes (with the package's `build/`, egg-info and the user's
  `outputs/`), into `third_party/deeploc2`. The user's `~/Downloads` packages were only read (a `__pycache__` of 2023 in
  `DeepLoc2/` is the package's own and was not copied).
- ESM-1b downloaded by setup into `~/.cache/torch/hub/checkpoints/` (7,828,576,466 + 3,174 bytes). The pinned sha256 were
  computed on a first download whose md5 matched the server's ETags: the S3 multipart ETag `80558ee2...-934` (8 MiB parts)
  for the model, the plain md5 `e7fe626d...` for the regression head. Whole setup: 717 s, almost all of it the 7.8 GB
  download.
- `FUNSUITE_DEEPLOC2_ENV=/Users/alexandre/miniforge3/envs/funsuite-deeploc2` stored in `funsuite-bgc-np` (checked with
  `conda env config vars list`; not in funsuite-raichu, -paras, -bgc-mac-map). The user's shell needs
  `conda deactivate && conda activate funsuite-bgc-np`.
- `funsuite setup --check-only --tools signalp6,deeploc2` (worktree code, the two `_DIR` variables, the env variable): both
  ready, exit 0, 3.9 s (the sha256 of 9.5 GB in about 3 s); without the copies (the worktree's empty `third_party/`): both
  "not installed (licensed, optional)", "Ready (0/0)", exit 0.
- `funsuite deeploc2 --fasta ~/Downloads/deeploc2_package/test.fasta` under `sandbox-exec -p '(version 1)(allow
  default)(deny network*)'` (control: curl "Could not resolve host"): exit 0, 19.9 s, peak 5.3 GB (process tree); the
  three rows are **byte-identical** to both `outputs/results_20241005-*.csv` of the package (calls 3/3, 42/42
  probabilities equal, maximum difference 0). The run wrote nothing into `third_party/deeploc2` (no file newer than its
  manifest).
- 20 real proteins of A. fumigatus Af293 chromosome 6 (`data/genomes/NC_007199.1`, every 62nd CDS plus AFUA_6G00780, 1,273
  aa; three of them, 1,241 to 1,545 aa, exceed the Fast model's 1,022 residues): exit 0, 55.0 s, peak 7.2 GB RSS, network denied.
  Observation for T275: DeepLoc 2.1 calls "Plastid" with a chloroplast transit peptide for AFUA_6G12670 (an M20
  metallo-hydrolase), a label that cannot apply to a fungus; T275 should treat Plastid and the thylakoid signal as not
  applicable on fungal genomes rather than record them as evidence as they stand.
- SignalP 6 fast, run once "in InterProScan's own way": `interpro/signalp:6.0i` (pulled for this card: it was not in the
  local Docker store; linux/amd64, 1.9 GB, run under emulation) with the installed copy mounted read-only, `--network none`,
  `cp -Lr .../signalp-6-package/signalp` then `python -m signalp.predict --format none --organism eukarya --mode fast
  --torch_num_threads 1 --write_procs 1 --model_dir .../models` (the command of `modules/signalp/main.nf` at 6.0.3.0): 40.6 s,
  container memory about 2.8 GiB; 1 of the 20 proteins with a Sec/SPI signal peptide (AFUA_6G03560, cleavage 15-16, 0.9374),
  which DeepLoc 2.1 also calls extracellular with a signal peptide; a second run gave identical predictions. Note for T255:
  InterProScan labels SignalP matches with the library release `6.0i` (`PARSE_SIGNALP`) while this copy states `6.0h`; the
  manifest records the copy's own version.

Docs: `README.md` (a "Licensed tools from your own copies" section, the setup order, the per-tool, env, asset-root and
readiness tables, the tool table, the commands), `CLAUDE.md` (the helper env, the two asset roots, the env and package
variables, ESM-1b in torch's cache, the unit-tier isolation), `docs/third_party_licenses.md` (section 3.8: SignalP 6,
DeepLoc 2.1, DeepTMHMM2 and ESM-1b, all flagged for decision 13's review; section 4), `NOTICE`, `config/README.md`
(`timeouts.deeploc2`), `docs/bgc_annotate.md` §4.1 (`subcellular_location`, owner T275; `transit_peptide` stays dropped),
§5 rule 1, §8 (licensed tools note; DeepTMHMM2 replaces DeepTMHMM 1.0) and §9 (licences, a DeepLoc 2.1 row).

Verified licence facts (2026-10-19): both DTU licence files are the same academic text, the program name aside (internal
research at one site, no giving the program to third parties or integrating it into software given to third parties, no
modification); `fteufel/DeepTMHMM2` has no LICENSE file (GitHub API `license: null`), README "free for academic use",
pyproject classifier MIT; `facebookresearch/esm` MIT. Decision 13 review (flagged, not settled): an AGPL program that
runs a licensee's local copy of a program whose licence forbids integrating it into software given to third parties.

Not verified: SignalP 6 inside a real InterProScan 6.0.3.0 run (T255 wires `licensed.conf`); the Snakemake and web paths
of DeepLoc 2.1 (T275); any Linux host (the env spec is solved for linux-64 only); DeepLoc 2.1 on thousands of proteins (upstream embeds one
protein per batch and its Fast model reads at most 1,022 residues, so the peak should stay near the 7.2 GB measured, but
only 20 proteins were run).

No follow-up card was needed (reserved ids T294-T296 unused).
