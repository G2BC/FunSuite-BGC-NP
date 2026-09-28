# T81 · container-aware `onstart` gate for the containerized rules

Phase 3 · effort M · depends on: T06,T79,T32,T36 · spec: C0.5; split from T79 (the gap was noted in T76 and left open by T80)

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, and the files listed under **Files**. Do not read the audit report or other task files.

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, and the files the card lists. Do **not** read the audit report, its journals, or other task files. If the card says "spec: C1.3", the task file already embeds that paragraph.
2. Budget: one task = one branch = one commit. A card lists at most ~10 files; if the work grows beyond that, stop, split the remainder into a new card in `docs/remediation/tasks/`, and commit what is done and green.
3. Rules that apply to every card: never reimplement a wrapped tool's algorithm; a missing binary/package/weight is a loud preflight failure; any value not produced by upstream carries `method: funsuite-heuristic:<name>` (T01) or is `null`; anything marked *unverified* in the card is verified against the named upstream source (fetch it) before it is coded, never guessed; a wrapper that cannot run on this host is marked unverified in its docstring and README.
4. Every task ends with: its `Verify` commands run and their output reported honestly; docs touched in the card updated; the Conventional-Commits message printed (commit only when asked); the task's checkbox ticked in `docs/remediation/README.md`.
5. Statuses in `docs/remediation/README.md`: `todo` / `in-progress (branch)` / `done (commit)` / `blocked (why)`.

## Standing rules

never reimplement a wrapped tool's core algorithm; a missing binary/package/weight is a loud preflight failure, never a silent fallback; any value not produced by the upstream tool says so in its `method`/provenance field; a wrapper that cannot be exercised on this host is marked **unverified pending an environment where the real tool is present**. Efforts: S < 1 day, M 1–3 days, L 3–7 days, XL > 1 week.

## Problem (found in T79)

`use_container: true` attaches an Apptainer image to `starfish_mining`, `cassis_mining` and `icsbgc_mining` (`CONTAINERIZED_TOOLS` in `workflow/rules/common.smk`). The `onstart` block of `workflow/Snakefile` still calls `preflight_check_tools` with every tool of `tools.step1`, and `check_tool_health` looks at the **host**. On a host without the toolkit, the run therefore aborts before any image runs, although the image carries it:

- starfish: the four chain binaries (`FUNSUITE_STARFISH_ENV` or `PATH`). Since T79, `workflow/containers/starfish.def` exports `FUNSUITE_STARFISH_ENV=/opt/conda/envs/starfish`, so inside the image the rule finds the toolkit, but only once the job has started.
- cassis / icsbgc: `perl` with the `cassis.pl` modules and MEME 4.12.0 (`FUNSUITE_MEME_DIR`), which `workflow/containers/cassis2.def` provides.

The run fails loudly, not silently. It is still a false negative that makes the container route unusable on exactly the hosts it exists for. Skipping the check is not an option: a missing binary must stay an upfront pre-flight failure (Mandatory Rule).

## Task card

**T81 · container-aware `onstart` gate**: M · depends T06,T79,T32,T36

Files: `workflow/Snakefile` (onstart), `workflow/rules/common.smk`, `src/funsuite_bgc_np/setup_tools.py` (a host-part / image-part split of the three tools' health), `workflow/containers/starfish.def`, `workflow/containers/cassis2.def` (only if the probe needs a label or a script), `tests/test_workflow_patterns.py`, `tests/test_tools.py`, `README.md` (§ Containers), `config/README.md`, `docs/step_01_bgc_mining.md`.

Do:

1. **Split each containerized tool's health** into what the host must hold (assets, clones, the `.sif` file itself) and what the image must hold (binaries, perl modules, MEME).
2. **Gate.** When `USE_CONTAINER` is on and `get_container(tool)` returns an image for an active tool, `onstart` verifies the host part as today. It verifies the image part by running the image once, with `apptainer exec` (or `singularity exec`) on the local `.sif`. It never pulls: a `docker://` URI or a missing `.sif` is a pre-flight failure that names `containers.<tool>`. starfish is probed with `funsuite`-free shell tests (`test -x "$FUNSUITE_STARFISH_ENV/bin/<binary>"` for the four binaries). cassis/icsbgc run the perl module list of `check_cassis_perl_modules` and `command -v meme fimo`. Check the probe commands against the images' actual contents; *unverified* until run.
3. **No container engine on the host** with `use_container: true` is a pre-flight failure, never a fallback to the host check.
4. With `use_container: false`, the gate stays exactly as it is.
5. Docs: README § Containers (remove the T81 note), `config/README.md`, `docs/step_01_bgc_mining.md` pre-flight table.

Tests (unit tier, `subprocess.run` mocked, no Apptainer needed):

- With containers on and an image for starfish, a host without the four binaries passes the gate when the mocked probe succeeds, and fails naming the image and the missing binary when it does not.
- A `docker://` entry or a missing `.sif` fails before any probe runs.
- Containers off: the gate calls `check_tool_health` unchanged (T79 behaviour).

Verify:

```bash
python -m pytest tests/test_workflow_patterns.py tests/test_tools.py -q
python -m pytest -m "not integration" -q
ruff check src workflow tests            # compare against the HEAD baseline
snakemake -n --configfile .tests/integration/config/config.yaml
# Live, Linux host with Apptainer only (record as UNVERIFIED until done):
apptainer build containers/starfish.sif workflow/containers/starfish.def
snakemake results/GCF_000002655.1/starfish --use-conda --use-apptainer --cores 8 \
  --configfile config/config.yaml --config use_container=true
```

Done when: with `use_container: true`, the `onstart` gate verifies the containerized tools inside their images, so a host without the toolkits runs them, and a broken or missing image is still a loud pre-flight failure.

Commit: `feat(workflow): verify containerized tools inside their images at onstart`

Note (2026-09-25, T70): `funsuite setup` now also stores `FUNSUITE_CASSIS_ENV` (the perl of `cassis.pl`) next to `FUNSUITE_MEME_DIR`. Rules inherit both from the launching shell. So a containerized `cassis_mining` / `icsbgc_mining` job would use the host environments these name, where the container can see them, instead of the image's own perl and MEME. The container-aware gate should drop both variables from containerized jobs.

