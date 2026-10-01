@AGENTS.md

# Claude Code notes

`AGENTS.md` (imported above) is the single source of truth for project rules. Its rules override
any skill: where a skill (e.g. `ponytail`, `ui-ux-master`) conflicts with `AGENTS.md`, follow `AGENTS.md`.

## Run the app

```bash
conda activate funsuite-bgc-np
funsuite setup --check-only        # audit tools, models and databases; downloads nothing
npm --prefix web ci                # web/node_modules is not tracked (T65): install it from package-lock.json
npm --prefix web run build         # the server serves web/dist, which is git-ignored: build first
funsuite view --host 127.0.0.1 --port 8080 --no-browser   # aliases: serve, server
npm --prefix web run dev           # optional hot reload on :5173, proxies /api to :8080
```

## Architecture (read before changing behaviour)

The `funsuite` CLI (`src/funsuite_bgc_np/cli.py`, argparse) is the shared contract. Three execution paths sit on it:

1. **CLI** → package modules directly.
2. **Snakemake** → `workflow/scripts/adapters/*` → shells out to `funsuite <tool>`. Adapters never import the package.
3. **Web** → stdlib `ThreadingHTTPServer` in `server/app.py` (no FastAPI/Flask) → `server/pipeline_runner.py` runs the steps in-process in a thread, with state in `server/job_manager.py`. It does NOT run Snakemake. It takes no threshold (decision 21, T126): a job runs the documented defaults and records them as `metadata.parameters` of the consolidated report (`job_parameters`; fields in `docs/data_dictionary.md` §1.C), built from `TOOL_DEFAULTS` and the constants the steps read, never retyped.

A new tool or option must be wired in all three, plus `setup_tools.py`, the package `ToolRegistry` (`base.py`) and the workflow `ToolAdapterFactory` (`workflow/scripts/factory.py`). These two registries are separate.

## Layout

- Backend (Python package, CLI, API server): `src/funsuite_bgc_np/` (`cli.py`, `setup_tools.py`, `server/`, `consolidation/`)
- Pipeline: `workflow/` (`Snakefile`, `rules/`, `envs/`, `scripts/adapters/`, `scripts/strategies/`, `scripts/factory.py`), `config/`, root `Snakefile` (shim that includes `workflow/Snakefile`)
- Frontend: `web/`
- Tests: `tests/` (pytest; tiers in `tests/conftest.py`, real upstream fixtures indexed in `tests/fixtures/README.md`), `.tests/integration/` (Snakemake), `web/src/tests/` (node:test); CI in `.github/workflows/ci.yml`
- Environment specs: root `environment.yml` is the only root-level spec (dev, CLI, web server; the `bgc_consolidation` and `step4` rules reference it by name) and carries **no third-party tool**: every one is installed in a dedicated env. `workflow/envs/*.yaml` is one env per rule; antiSMASH (`antismash.yaml`), DIAMOND (`mibig_blast.yaml`), BiG-SCAPE (`bigscape.yaml`), f-BGM (`fbgm.yaml`), the two perl stacks of `cassis.pl` (`cassis.yaml`, perl >= 5.30) and `smips.pl` (`smips.yaml`, perl < 5.24 + Nextflow/openjdk), FunBGCeX (`funbgcex.yaml`), CoreFinder (`corefinder.yaml`), ADMET-AI (`admet_ai.yaml`) and BGC-MAC/BGC-MAP (`bgc_mac_map.yaml`) are also `funsuite setup`'s named envs `funsuite-<tool>`, which the wrappers reach from any env through `FUNSUITE_ANTISMASH_ENV` / `FUNSUITE_MIBIG_BLAST_ENV` / `FUNSUITE_BIGSCAPE_ENV` / `FUNSUITE_FBGM_ENV` / `FUNSUITE_CASSIS_ENV` / `FUNSUITE_SMIPS_ENV` / `FUNSUITE_FUNBGCEX_ENV` / `FUNSUITE_COREFINDER_ENV` / `FUNSUITE_ADMET_AI_ENV` / `FUNSUITE_BGC_MAC_MAP_ENV` (`src/funsuite_bgc_np/tool_envs.py`; the SMIPS env also sets `JAVA_HOME` for Nextflow; the FunBGCeX launcher and the CoreFinder driver run with their env's interpreter, T86; so does the BGC-MAC/BGC-MAP batch driver `python -m funsuite_bgc_np.bgc_mac_map_driver`, one process per sample, from Steps 2 and 3 and `funsuite bgc-mac` / `bgc-map`, T85). RAIChU (`raichu.yaml`, named env `funsuite-raichu`) is imported in-process by Step 2, so Step 2 runs inside that env: the web runner launches `funsuite structure` with its interpreter through `FUNSUITE_RAICHU_ENV` and pre-flights the Step 2 tools with the same interpreter (T87). Neither the root env nor `raichu.yaml` carries torch or the `ml` / `bgcmac` extras (T85); the root env declares conda-forge `rdkit` itself for ClassyFire (decision 11). There are also four helper envs without the funsuite package: `meme.yaml` (MEME Suite 4.12.0 for `cassis.pl`, reached through `FUNSUITE_MEME_DIR`), `maspr.yaml` (the upstream `maspr_server.py` runtime pinned from its `requirements.txt`, reached through `FUNSUITE_MASPR_ENV`; T37), `starfish_toolkit.yaml` (the linux-64 `egluckthaler::starfish` 1.1.0 package, reached through `FUNSUITE_STARFISH_ENV`; T79; on macOS `starfish_toolkit_macos.yaml` replays that package's recipe on the same commit) and `chamois.yaml` (bioconda `chamois=0.2.2`, model and Pfam HMMs inside the package, reached through `FUNSUITE_CHAMOIS_ENV`; T51). On Apple silicon the envs whose pinned packages lack a working osx-arm64 build (`CondaEnvSpec.rosetta`: meme, smips, antismash, starfish toolkit) are built for osx-64 and run under Rosetta 2, their Snakemake copies too (`CONDA_SUBDIR`). RAIChU, FunBGCeX, CoreFinder, ADMET-AI and BGC-MAC/BGC-MAP live only in `workflow/envs/raichu.yaml`, `funbgcex.yaml`, `corefinder.yaml`, `admet_ai.yaml` and `bgc_mac_map.yaml`; the four CPAN-only Perl modules of `cassis.pl` come from `cassis.post-deploy.sh` at env creation; nothing pip-installs at setup or run time. The stale root `rules/` and `envs/` copies were deleted (T05): never recreate them.
- Runtime, git-ignored: `results/`, `uploads/`, `logs/`, `data/genomes/`, `third_party/` (upstream tool clones).

## Setup & preflight

- Stored variables reach a process only through a fresh activation (fix-e2e-web): `conda env config vars set` takes effect on `conda activate`, and `conda activate <env already active>` changes nothing (conda 26.7), so after `funsuite setup` the shell needs `conda deactivate && conda activate funsuite-bgc-np` (or a new terminal) before `funsuite view` / `snakemake`. `setup_envs.env_variables_warning` (fed by `tool_envs.conda_stored_variables`, which reads the env's `conda-meta/state` for diagnosis only) is printed at the end of `funsuite setup [--check-only]` (`ACTION NEEDED`), in the `funsuite view` banner and by `GET /api/health` (`env_warning`, shown by the launcher); every "is not set" pre-flight message appends `tool_envs.unset_variable_note(variable)`. Never write "activate the environment again".
- Install/download/configure: `setup_all_tools` in `src/funsuite_bgc_np/setup_tools.py` (`funsuite setup [--tools a,b] [--skip-snakemake-envs]`) follows the dependency graph `SETUP_STEPS` (`requires` blocks on failure, `after` only orders) in four phases: the named tool envs of `setup_envs.TOOL_ENVS` (conda env create + post-deploy, helper variables stored with `conda env config vars`), each tool's `bootstrap_tool` in plan order, Snakemake's rule envs pre-built with `--conda-create-envs-only`, and `check_tool_health` inside the env each tool runs in. It exits 1 when a tool is not ready. A named env is reused unless its recorded spec fingerprint (`<prefix>/share/funsuite/env-spec.sha256`: sha256 of the parsed yaml + the post-deploy without comments) or its platform no longer matches, then it is rebuilt. `funsuite bootstrap-<tool>` runs one tool's assets. A new tool needs a `SetupStep` (plus a `TOOL_ENVS` entry if it runs in its own env).
- Verify only: `check_tool_health`, `ensure_tool_ready` (used per CLI command), `preflight_check_tools` (called with `auto_download=False` from the `onstart:` block of `workflow/Snakefile`).
- The gate verifies what the run will do, read from one helper per question (T118): `required_tools_for_step` (Steps 2-4), `required_tools_for_consolidation` (the MIBiG search, BiG-SCAPE and, when asked, CoreFinder that consolidation makes: `funsuite consolidate`, `mine`, the web runner and the `onstart` gate all call it, and a skipped search is not verified) and `step3_options_from_config` (the `--skip-npclassifier` / `--skip-classyfire` / `--chamois` flags the Step 3 rule passes; a test keeps it equal to the strategy). `bigscape_runtime_problem` also refuses a SQLAlchemy outside `>=2.0.2,<2.1`. `common.smk` refuses at parse time a `tools.step1` with `corefinder` but no `antismash` (CoreFinder reads antiSMASH's region GenBank files), and `onstart` exports `cassis.meme_bin_dir` / `icsbgc.meme_bin_dir` as `FUNSUITE_MEME_DIR` for the gate.
- The antiSMASH databases live outside every env, in `third_party/antismash/databases` (override `FUNSUITE_ANTISMASH_DIR`): setup downloads with `--database-dir` (and skips that download when `antismash --check-prereqs` and upstream's `antismash.js` lookup call the databases complete, T137: `mining.setup_antismash`; `funsuite setup --tools antismash` forces it, `--check-only` and the pre-flight never run `--check-prereqs`, which can rebuild derived files), every run passes `--databases`, and `mibig_blast`, `bigscape` and `icsbgc` read it through `mining.antismash_database_dir()`; never `import antismash` to find them.
- Asset roots go through one helper, `tool_assets.tool_asset_root(tool, default, relative)` (T89). It returns `FUNSUITE_<TOOL>_DIR` when set. That value is strict: a wrong directory fails the pre-flight with `asset_root_hint(tool)` naming the variable, and the default is never used in its place. Unset, it returns the tool's default under `third_party/` of the checkout (`tool_assets.third_party_dir()`, independent of the cwd) or `~/.funsuite/`. Both are **resolved paths** like the override (T138): a `third_party/` that is a link (a git worktree's, or one pointing at a bigger disk) gives the real directory, which is what InterProScan's Nextflow pipeline, its containers and the recorded provenance paths (CoreFinder's `model_dir`, BiG-SCAPE's Pfam path) need. The variables and their defaults:
  - `FUNSUITE_ANTISMASH_DIR`: `third_party/antismash/databases`.
  - `FUNSUITE_BGC_MAC_MAP_DIR` (new in T89): `third_party/bgc_annotation` if it exists, else `~/.funsuite/bgc_annotation`.
  - `FUNSUITE_CASSIS_DIR`: `~/.funsuite/cassis`, created but never read. The clones `third_party/cassis` and `third_party/smips` have no override.
  - `FUNSUITE_COREFINDER_DIR` and `FUNSUITE_FBGM_DIR`: `third_party/<tool>`.
  - `FUNSUITE_ICSBGC_DIR`: `~/.funsuite/icsbgc`.
  - `FUNSUITE_INTERPROSCAN_DIR`: `third_party/interproscan-6.0.2.2`.
  - `FUNSUITE_MASPR_DIR` and `FUNSUITE_STACHELHAUS_NN_DIR`: `third_party/<tool>`.
  - `FUNSUITE_STARFISH_DIR`: `~/.funsuite/starfish`. This is the profile-HMM directory (its `db/`, else itself), filled by setup from the `third_party/starfish` clone; the package ships no copy (T65).

  Tests relocate the defaults by patching `funsuite_bgc_np.tool_assets.third_party_dir` / `home_assets_dir`. Other lookups are not asset roots:
  - `FUNSUITE_MEME_DIR`: the `bin/` holding `meme`/`fimo` for CASSIS.
  - `FUNSUITE_MASPR_ENV`: prefix or `bin/` of the `funsuite-maspr` helper env whose interpreter runs `maspr_server.py`.
  - `FUNSUITE_STARFISH_ENV`: prefix or `bin/` of the `funsuite-starfish-toolkit` helper env. `starfish`, `metaeuk`, `hmmsearch` and `bedtools` must all be there, and its `bin/` leads the chain's `PATH`.
  - `FUNSUITE_CHAMOIS_ENV`: prefix or `bin/` of the `funsuite-chamois` helper env. Step 3 (only when CHAMOIS is asked for: `funsuite classify --chamois`, `step3.chamois.enabled: true`, the web launcher's box; opt-in, T101) and `funsuite chamois` run its `chamois` binary and read the AnnData output with its interpreter (T51).
  - `FUNSUITE_PFAM_PATH` / `PFAM_PATH` (and `funsuite bigscape --pfam-path`, exported as `FUNSUITE_PFAM_PATH`) and `FUNSUITE_BIGSCAPE_MIBIG`: BiG-SCAPE's Pfam-A.hmm and optional `--reference-dir`. Strict like the asset roots (T99): a named path is used alone and a wrong one fails the `bigscape` pre-flight naming it; the defaults (`bigscape.default_pfam_candidates` / `default_mibig_ref_candidates`) are searched only when nothing is named.
  - `FUNSUITE_MIBIG_DIR` (T73).
  - `FUNSUITE_BGC_MAC_MAP_ESM_MB` (T112): the MB of working memory one ESM-2 batch may use on the CPU in the BGC-MAC/BGC-MAP driver (default 8000; a number, not a path: `bgc_mac_map.esm_working_set_limit`, validated by the `bgc_mac_map` pre-flight). Upstream's batches are kept where they fit, else the region's proteins are sorted by length and packed (`esm_batching` in the results); a protein that does not fit alone leaves that region `not_computed` with the reason.
  - `AUGUSTUS_CONFIG_PATH`.
  - the REST caches (`--cache-dir`).

  Read all of these through the existing helpers and do not add new lookup paths.

## Verification commands

Python tooling (pytest, ruff, snakemake, snakefmt) lives in the `funsuite-bgc-np` conda env, not in `base`. Either `conda activate funsuite-bgc-np` first or prefix commands with `conda run -n funsuite-bgc-np`.

```bash
python -m pytest -m "not integration" -q   # unit + heuristic tiers, what CI runs
python -m pytest tests -q                  # everything; integration tests skip, naming what is missing
ruff check src workflow tests
snakefmt --check workflow Snakefile
snakemake -n --configfile .tests/integration/config/config.yaml
npm --prefix web test
npm --prefix web run build
```

CI (`.github/workflows/ci.yml`) runs these on every pull request and push to `main`, in an environment built from `environment.yml`. Ruff blocks on the selection pinned in `pyproject.toml` (`[tool.ruff]` `target-version = "py310"`, `[tool.ruff.lint] select = ["E9", "F", "B", "PLE"]`, T63), which plain `ruff check src workflow tests` applies and which must stay at 0 findings; ruff's built-in default rules (`ruff check --isolated`, ~120 findings, mostly blind excepts) are reported as advisory only. A `zip()` takes an explicit `strict=` (B905): `True` where the lengths must match, `False` only where truncation is intended. There is no pre-commit and no snakefmt config; `ruff==0.16.7` and `snakefmt==2.0.3` are pinned in the `dev` extra. Packages installed locally outside `environment.yml` can make a local run pass where CI fails.

Test tiers (`tests/conftest.py`; marks registered in `pyproject.toml` under `--strict-markers`): `unit` is the default and runs on a fresh checkout in the root env, with no `funsuite setup` assets, clones, per-tool envs, network, `results/` or `data/`, and without the host's variables: the autouse `_no_host_tool_envs` removes every `FUNSUITE_*` variable and the unprefixed asset/tool/cache names of `UNPREFIXED_HOST_VARIABLES` (`tests/conftest.py`) before each non-integration test, so an exported `FUNSUITE_PFAM_PATH`, `PFAM_PATH`, `FUNSUITE_MIBIG_DIR` or a `FUNSUITE_<TOOL>_DIR` cannot change a unit result. A new package variable with the `FUNSUITE_` prefix needs nothing; an unprefixed one that names a location goes in that tuple (`tests/test_host_environment.py` scans `src/` and `workflow/` and fails until it is there or declared not a location). `heuristic` pins a `funsuite-heuristic:*` value. `integration` needs any of those and may skip. A skip outside `integration` fails the run, so a test that depends on the host is marked `@pytest.mark.integration`.

The frontend tests are static source scans (nothing is rendered), so a UI behaviour change is only verified by building and running the app. If that was not done, say so.

## Wrapping external bioinformatics tools

This pipeline integrates specialized tools (starfish, antiSMASH, RAIChU, CoreFinder, etc.)
that are NOT pure-Python libraries — many are Perl/C++/R toolkits with their own conda
environments or containers.

When asked to "encapsulate" or "integrate" one of these tools:
- NEVER reimplement the tool's core algorithm in Python.
- ALWAYS wrap the real CLI via subprocess calls to the actual installed binary,
  or the tool's official container (conda env / Apptainer / Docker).
- If the tool isn't installed in this environment, write the installation step
  and the subprocess wrapper — do not substitute your own logic and present it
  as equivalent.
- Cite the tool's actual documentation/manual for exact command sequences and
  file formats; do not guess at CLI flags or I/O formats.

### Known deviations (legacy — not templates)

Some existing modules predate this rule. `starfish.py` and `cassis.py` (CASSIS + SMIPS) had their in-house engines deleted and are disabled until the upstream CLIs are wrapped (T17/T18; wrappers T30/T32/T35). `icsbgc.py` keeps only the faithful PF05141 anchor scan and emits single-gene loci with `boundary_method: not_computed` until real CASSIS delimits them (T19; wrapper T36).

- Do not extend these reimplementations or copy them for new tools.
- Never add a silent fallback: a missing binary is a preflight failure (`AGENTS.md` Mandatory Rule).
- Any result not produced by the upstream tool must say so in its `method` / evidence field.
- Replacing them with real CLI wrappers is separate work: propose it, do not start it unasked.

## Data contract & coordinates

- The schema lives in three hand-synced places with no automated check: `src/funsuite_bgc_np/consolidation/models.py` (Pydantic v2, source of truth) → `web/src/types/bgc.ts` → `docs/data_dictionary.md`. Change all three together and update `web/src/tests/dataIngestion.test.mjs`.
- A predicted SMILES with a wildcard atom (`[*]`, RAIChU's mark of an unassigned module) is a fragment, not a compound (T113, decision 19): Step 2 flags it (`structure_completeness`, `funsuite-heuristic:wildcard-atom`) and keeps it visible, and **no scorer or service runs on it** (BGC-MAP, NPClassifier, ClassyFire, PIKAChU's mass, ADMET-AI, Deep-PK); each record's `metadata.withheld[<consumer>]` holds the reason and the value is `null`, never `0`. The rule lives in `src/funsuite_bgc_np/structure_completeness.py` (atoms are counted on a parsed structure, never by searching for `*`; Step 2 counts with PIKAChU because `funsuite-raichu` has no RDKit, every other consumer with RDKit). A new consumer of `predicted_structure_smiles` must go through it (`completeness_from_record` in an orchestrator, `split_wildcard` / `refuse_wildcard` in a client), and a record without the flag (an older report) is checked against its SMILES, never assumed whole.
- Outputs under `results/{sample}/`: `consolidated/fungi_bgc_consolidated.json` (+ `.tsv`, `.gff3`, `.gbk`), `structures/step2_predictions.json`, `classification/step3_classification.json`, `bioactivity/step4_bioactivity.json`.
- A results tree is relocatable (T138): f-BGM's two root entries are relative links, and the path strings inside the reports are pointers (absolute, never displayed) or provenance (absolute by design), listed in `docs/data_dictionary.md` §0b. A link from one file of the tree to another is written relative (the one absolute link known is CoreFinder's `corefinder/.staged_inputs/<stem>.gbk` to its input genome, made only for a `.gbff`/`.genbank` input and not a result); the ZIP download (`zip_results_tree`) follows links and names a link to nothing in `MISSING.txt`.
- Coordinates are **1-based inclusive**, strand `1` / `-1`, in models, JSON, TSV, GFF3 and the frontend. Convert to BioPython 0-based half-open only inside `consolidation/genome_io.py` (`FeatureLocation(start - 1, end)`). Overlap length is `min(ends) - max(starts) + 1` (`consolidation/ontology.py`).

## Frontend stack

- React 18, Vite 6, TypeScript `strict`, Tailwind **v3** (`@tailwind` directives, `darkMode: 'class'`). No ESLint/Prettier; `tsc` in `npm run build` is the type gate.
- No router library: hash routing is hand-rolled in `web/src/App.tsx`. No state library: `BgcDataContext` (dataset, selection, shared filters) and `ThemeContext` (localStorage key `fungibgc_theme`).
- No chart or graph library: every visualization is hand-written SVG, including `components/network/GcfNetworkGraph.tsx` and `components/visualizer/GenomicTrackCanvas.tsx` (SVG despite the name). Tables paginate client-side; nothing is virtualized.
- An SVG shape with an `onClick` is `role="button"` with `tabIndex`, `onKeyDown` and an `aria-label` (one tab stop per figure, arrows between its shapes; `utils/graphNavigation.ts`), and draws its focus ring with `components/common/SvgFocusRing.tsx` inside a `group svg-own-focus-ring` `<g>` (`ring-2` does not draw on SVG; T125). A shape that is decorative because a real button does the same is `aria-hidden="true"`. `frontendGuidelines.test.mjs` scans for both.
- A span or a score is worded by what its producer recorded (T125): an evidence row with `metadata.boundary_method = not_computed` is an anchor gene, never a cluster (`utils/boundaryProvenance.ts`: `ANCHOR_ONLY_TEXT`, `evidenceBasis`), and `ToolEvidence.score` is captioned per tool from `utils/toolScores.ts`, never under a shared heading such as "Confidence".
- API calls go through `web/src/services/api.ts` (same-origin `fetch`). There is no error boundary and no shared loading component; empty states are inlined per page, except `components/common/NoBgcNotice.tsx`, the one notice every results page shows for a loaded dataset with no BGC (T140; "No Consolidated Dataset Loaded" stays for no dataset).
- Do not add a dependency for something this stack already does. Propose it first.
- Pages must fit 390 and 320 px with no sideways page scroll (T124). `index.css` positions every `overflow-*-auto|scroll` container (components layer), because an `absolute` descendant such as `sr-only` text in a table cell is clipped by a scroller only when the scroller is its containing block; never write `static` on a scroller, never hide overflow on `body`/`html`, and wrap rows of chips or legends with `flex-wrap`. Measure with CDP `Emulation.setDeviceMetricsOverride` (`mobile: true` and `false`): `documentElement.scrollWidth` must not exceed `clientWidth`, and with `mobile: true` `innerWidth` must stay the device width (it inflates to the widest content).

## Gotchas

- `.gitignore` ignores `*.tsv`, `*.csv`, `*.gff*`, `*.fasta`, `*.fa`, `*.bed`, `*.log` and more everywhere. New fixtures or sample sheets of those types need `git add -f` (`config/samples.example.tsv` is tracked that way; `config/samples.tsv` is the user's own list, never tracked: the workflow refuses a broken one and says which samples it runs, T145); check with `git status --ignored`. An untracked fixture passes locally and fails CI. The one exception is the five untracked files of `tests/fixtures/smips/interproscan6/` (PROSITE/SMART terms, T121): never `git add -f` them; the tests that read them are `integration` and skip without them (README there).
- Genomes, GenBank files and result JSONs are large. Never `cat` them into context; use `head`, `jq`, `grep -c`. Never commit them.
- Licensing (T65, `docs/third_party_licenses.md`): the package ships no third-party data (`src/funsuite_bgc_np/data/` is gone) and `web/node_modules/` is not tracked. Never vendor an upstream file, or port upstream code into `src/`, without checking its licence: copyleft or unlicensed material is downloaded by `funsuite setup` (pinned, sha256-checked) instead. The package licence is AGPL-3.0-or-later (board decision 13; `LICENSE`, `NOTICE`, `pyproject.toml`). Code taken from an upstream program keeps that program's notice in the file's header (`mibig_blast.py`, `classify_smips_anchor` in `cassis.py`, `workflow/containers/starfish.def`); an upstream file that declares no licence is listed in `NOTICE` and never vendored. `funsuite view` offers its own source (AGPL-3.0 section 13: `--source-url`, `GET /api/health` and the footer link); keep all three working when you change the server or the footer.
- The server is unauthenticated. It binds `127.0.0.1` by default; `--host 0.0.0.0` exposes it and the banner warns. Every new endpoint keeps the upload allow-list (`is_allowed_step1_file`), `upload_file_name` + `resolve()` for stored files, `plain_name` for any sample name from a request, the body caps (`MAX_UPLOAD_BYTES`, `MAX_JSON_BODY_BYTES`, `MAX_UPLOAD_PARTS`), and the `_refuse_foreign_request` Host/Origin guard in `server/app.py`. A multipart upload goes through `server/multipart.py` (stdlib, streamed to `<upload dir>/.incoming-<pid>-*`, never held in memory, 60 s read timeout, T123): check a file in the `check_file` callback (it runs on the file's first byte, before anything is kept) and answer only after the `_incoming_files()` block has exited, so a refusal is raised as `UploadRefused`, not sent inside it. The extensions a Step 1 upload accepts are the table `STEP1_EXTENSION_GROUPS`; `HomePage.tsx` keeps the same table (`frontendGuidelines.test.mjs` compares them). A JSON `POST` goes through `_read_json_object` (requires `application/json`). Never send CORS headers.
- Reproducibility: pin versions in `workflow/envs/*.yaml`, give every stochastic step a fixed seed, and record the tool name and version in outputs. BiG-SCAPE 2.0.3 has no seed option, so `bigscape.run_bigscape` fixes `PYTHONHASHSEED=0` (its distances and edges then repeat at any `--cores`, T111) and runs it through a `python -c` launcher that seeds numpy's global generator (`BIGSCAPE_NUMPY_SEED`, 0) before upstream's own `big_scape.__main__` (T135, decision 26: its Affinity Propagation has no `random_state`); both seeds are FunSuite's reproducibility choice, in the cache key and the manifest. Never patch or reimplement BiG-SCAPE; `workflow/envs/bigscape.yaml` pins numpy, scikit-learn, scipy and pyhmmer. Still compare families as partitions of GenBank names and never by byte equality (`docs/step_01_bgc_mining.md`).

## Skills and scoped rules

- Project skills: `.claude/skills/frontend-mock-data-policy`, `.claude/skills/snakemake-workflow-best-practices`
- Path-scoped checklists: `.claude/rules/frontend.md` (`web/**`), `.claude/rules/backend.md` (Python/Snakemake), `.claude/rules/delivery.md` (always)
