# T76 · Container route for `smips_mining`: a usable InterProScan image, data bind-mount, container-aware pre-flight (split from T34)

> **Superseded by T80 (2026-09-24).** SMIPS moved to InterProScan 6, a Nextflow pipeline that starts every member tool in its own container. There is no single InterProScan image to run the rule in any more, so `smips_mining` runs on its conda env (`workflow/envs/smips.yaml`, with Nextflow) and drives the host's container engine. `workflow/containers/interproscan.def` and the `containers.smips` entries were removed. The one part of this card that still applies to other tools is step 4, the container-aware `onstart` gate for `starfish`, `cassis` and `icsbgc`. The text below is kept as the record of the InterProScan 5 plan.

Phase 3 · effort M · depends on: T34, T06 · spec: C2.3 / C0.5

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, and the files listed under **Files**. Do not read the audit report or other task files.

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, and the files the card lists. Do **not** read the audit report, its journals, or other task files.
2. Budget: one task = one branch = one commit. A card lists at most ~10 files; if the work grows beyond that, stop, split the remainder into a new card in `docs/remediation/tasks/`, and commit what is done and green.
3. Rules that apply to every card: never reimplement a wrapped tool's algorithm; a missing binary/package/weight is a loud preflight failure; any value not produced by upstream carries `method: funsuite-heuristic:<name>` (T01) or is `null`; anything marked *unverified* in the card is verified against the named upstream source (fetch it) before it is coded, never guessed; a wrapper that cannot run on this host is marked unverified in its docstring and README.
4. Every task ends with: its `Verify` commands run and their output reported honestly; docs touched in the card updated; the Conventional-Commits message printed (commit only when asked); the task's checkbox ticked in `docs/remediation/README.md`.
5. Statuses in `docs/remediation/README.md`: `todo` / `in-progress (branch)` / `done (commit)` / `blocked (why)`.

## Standing rules

never reimplement a wrapped tool's core algorithm; a missing binary/package/weight is a loud preflight failure, never a silent fallback; any value not produced by the upstream tool says so in its `method`/provenance field; a wrapper that cannot be exercised on this host is marked **unverified pending an environment where the real tool is present**. Efforts: S < 1 day, M 1–3 days.

## Background (reviewed 2026-09-24)

The container route was split out of T34 because the two tasks divide cleanly. T34 (installer and pre-flight) can be finished on the macOS host. This card needs Apptainer, or at least a linux/amd64 image runtime.

What T06 wired, as it stands:

- `smips_mining` (`workflow/rules/step_01_bgc_mining.smk`) carries both `conda: "../envs/smips.yaml"` and `container: get_container("smips")`.
- `containers.smips` is `containers/interproscan.sif`, built from `workflow/containers/interproscan.def`. That file is the bare `interpro/interproscan:5.78-109.0` with `/opt/interproscan/interproscan.sh` inside.
- The rule's job runs `run_mining_tool.py`, whose adapter shells out to `funsuite smips`.

Why the image cannot run the rule as wired:

- **The bare image cannot run the job.** It has no `funsuite` package. Any perl it has is certainly not perl < 5.24, and `smips.pl` does not compile on perl ≥ 5.24 because it uses `keys $hashref`; that is why `workflow/envs/smips.yaml` pins perl 5.22.
- **`--use-conda` does not rescue it.** The rule could work with `--use-conda --use-apptainer`, but only if the image carries conda. README § "Containers for the linux-only tools" says exactly that: "that requires conda in the image, which `starfish.def` provides". `interproscan.def` does not add conda, and its own header lists "whether it carries conda" as unverified.
- **The data is not in the image.** It has to be bind-mounted at `/opt/interproscan/data` (upstream HowToUseViaContainer). T34's installer extracts the full 5.78-109.0 tarball into `third_party/interproscan-5.78-109.0/`. Its `data/` can be bound, which avoids a second 6.9 GB download of `alt/interproscan-data-5.78-109.0.tar.gz`. Unverified: whether the full tarball's `data/`, indexed by `setup.py`, is interchangeable with the data-only tarball.
- **Paths differ between host and container.** T34 has the `onstart` gate read `smips.interproscan` as a host path. Inside the image, InterProScan is `/opt/interproscan/interproscan.sh`, which is probably not on `PATH`; the adapter forwards `smips.interproscan` as `--interproscan`. One config value cannot serve both.
- **The `onstart` gate runs on the host.** Under `use_container: true` it still requires perl, the modules and `interproscan.sh` on the host, so a host that has only the image is refused. This is T06-wide: `starfish` (T30), `cassis` and `icsbgc` have the same gap.

## Task card

**T76 · InterProScan container route** — M · spec C2.3/C0.5 · depends T34, T06

Files (8):

- `workflow/containers/interproscan.def`
- `workflow/Snakefile` (`onstart`)
- `workflow/rules/common.smk` (container helpers)
- `config/config.yaml` and `config/README.md`
- `tests/test_workflow_patterns.py` (the T06 container tests)
- `README.md` § "Containers for the linux-only tools"
- `docs/step_01_bgc_mining.md`

Do:

1. **Inspect the image.** Find out whether `java`, `perl` (and its version), `python3`, and `conda`/`mamba` are present, and where. Docker Desktop is installed on this host, but its daemon was off on 2026-09-24. Once it is started: `docker run --rm --platform linux/amd64 interpro/interproscan:5.78-109.0 sh -c 'command -v java perl python3 conda mamba; perl -v | head -2; java -version'`. On a Linux host, use `apptainer exec` on the built `.sif`. Record the answers in the def header and drop the matching "UNVERIFIED" lines.
2. **If the image has no conda:**
   - Add a Miniforge layer to `interproscan.def`, pinned to a release URL and its sha256 rather than "latest" (`starfish.def` fetches latest and says so), so that `--use-conda --use-apptainer` can build `smips.yaml` inside the image.
   - Check that the env's perl 5.22 coming first on `PATH` does not break InterProScan's own perl steps (ProSitePatterns runs a perl script), and check `interproscan.sh` against the env's Java.
3. **Paths and data.** Settle how the job finds InterProScan inside the image. The recommended way: when the smips container is active, the rule passes the image path `/opt/interproscan` rather than the host `smips.interproscan`. Document the exact bind for the T34 data directory (`--apptainer-args "-B <repo>/third_party/interproscan-5.78-109.0/data:/opt/interproscan/data"`), and confirm that `results/` and the temp dir `-T` are visible inside the container.
4. **Container-aware gate.** Under `use_container: true`, a step-1 tool with a non-empty `containers.<tool>` entry is gated in `onstart` by what the host can check: the local image file exists and, for smips, the data directory to bind exists. Its binaries are then verified inside the job by `funsuite <tool>` → `ensure_tool_ready` (loud). Apply this to every `CONTAINERIZED_TOOLS` entry, and say in the README that it covers starfish (T30), cassis and icsbgc too.

Verify:

- `python -m pytest tests/test_workflow_patterns.py -q`
- `snakefmt --check workflow Snakefile`
- `snakemake -n --use-apptainer --configfile .tests/integration/config/config.yaml --config use_container=true` on a Linux host with Apptainer. On this host it aborts with "The apptainer or singularity command has to be available in order to use apptainer/singularity integration" (checked 2026-09-24); report that output as it is.
- A live `smips_mining` job in the image, on a Linux/HPC host.

Done when: a Linux host with Apptainer runs `smips_mining` from the image with the T34 data. Failing that, the card, the def header and the README record exactly what is still unverified, and the task is marked `blocked (needs Linux + Apptainer)`.

Commit: `feat(workflow): make the InterProScan image usable for smips_mining`
