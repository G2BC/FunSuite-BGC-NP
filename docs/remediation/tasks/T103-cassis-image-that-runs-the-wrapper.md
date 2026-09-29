# T103 · a CASSIS image that can run the wrapped `cassis.pl` (or retire the CASSIS container route)

Phase 3 · effort M · depends on: T81 · spec: C0.5; found in T81

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, and the files listed under **Files**. Do not read the audit report or other task files.

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, and the files the card lists. Do **not** read the audit report, its journals, or other task files.
2. Budget: one task = one branch = one commit. A card lists at most ~10 files; if the work grows beyond that, stop, split the remainder into a new card in `docs/remediation/tasks/`, and commit what is done and green.
3. Rules that apply to every card: never reimplement a wrapped tool's algorithm; a missing binary/package/weight is a loud preflight failure; any value not produced by upstream carries `method: funsuite-heuristic:<name>` (T01) or is `null`; anything marked *unverified* in the card is verified against the named upstream source (fetch it) before it is coded, never guessed; a wrapper that cannot run on this host is marked unverified in its docstring and README.
4. Every task ends with: its `Verify` commands run and their output reported honestly; docs touched in the card updated; the Conventional-Commits message printed (commit only when asked); the task's checkbox ticked in `docs/remediation/README.md`.
5. Statuses in `docs/remediation/README.md`: `todo` / `in-progress (branch)` / `done (commit)` / `blocked (why)`.

## Standing rules

never reimplement a wrapped tool's core algorithm; a missing binary/package/weight is a loud preflight failure, never a silent fallback; any value not produced by the upstream tool says so in its `method`/provenance field; a wrapper that cannot be exercised on this host is marked **unverified pending an environment where the real tool is present**. Efforts: S < 1 day, M 1–3 days, L 3–7 days, XL > 1 week.

## Problem (found in T81)

`use_container: true` runs `cassis_mining` and `icsbgc_mining` in `containers/cassis2.sif`, built from `workflow/containers/cassis2.def`, which bootstraps the published `gnick18/cassis2` image (digest `sha256:bd7e95e1…898c`). T81 inspected that image with `docker run --platform linux/amd64` on 2026-09-29:

- Debian 10; `/usr/bin/perl` 5.28.1 **without any** of the eleven non-core modules `cassis.pl` imports (`CASSIS_PERL_MODULES` in `src/funsuite_bgc_np/cassis.py`: `Bio::SeqIO`, `File::Copy::Recursive`, `File::Which`, `IPC::System::Simple`, `List::AllUtils`, `Parallel::ForkManager`, `Roman`, `Sys::CpuAffinity`, `Text::Autoformat`, `Text::CSV`, `XML::LibXML`);
- MEME Suite **4.11.2** from Debian (`meme-suite 4.11.2~buster-3`, `/usr/bin/meme`, `/usr/bin/fimo`), not the 4.12.0 FunSuite pins;
- `/home/CASSIS/cassis`, the 2017 standalone CASSIS executable, and its README. FunSuite runs the `cassis.pl` of its own clone (T32), not this binary;
- **no conda**, so `snakemake --use-conda --use-apptainer` cannot create the rule's environment (`workflow/envs/cassis.yaml` / `icsbgc.yaml`, which also carry the funsuite package the rule script runs) inside it.

Since T81 the `onstart` gate probes the image's perl and refuses the run naming the eleven modules, so the route fails loudly, not silently. It cannot work as defined. The route is optional: CASSIS and icsbgc run from the conda envs `funsuite setup` builds (`funsuite-cassis`, `funsuite-icsbgc`, `funsuite-meme`) on Linux and macOS.

## Decision needed from the user (before any code)

(a) **Rebuild** `cassis2.def` (or a new `cassis.def`) so the image carries what the wrapper needs, or (b) **retire** the container route for `cassis` and `icsbgc` (drop their `container:` directives, `containers:` entries, `CONTAINER_DEFINITIONS` rows and `cassis2.def`), keeping it for starfish only. Recommendation: (b), because the conda route already works on both platforms and (a) duplicates `cassis.yaml` + `cassis.post-deploy.sh` + `meme.yaml` inside an image nobody has asked for; choose (a) only if an HPC site needs the image.

## Task card

Files: `workflow/containers/cassis2.def`, `workflow/rules/common.smk` (`CONTAINERIZED_TOOLS`), `workflow/rules/step_01_bgc_mining.smk` (`container:` of the two rules), `src/funsuite_bgc_np/setup_tools.py` (`CONTAINER_DEFINITIONS`), `config/config.yaml`, `.tests/integration/config/config.yaml`, `tests/test_workflow_patterns.py`, `README.md` (§ Containers), `config/README.md`, `docs/step_01_bgc_mining.md`.

Do, for (a):

1. A definition with conda (the pattern of `workflow/containers/starfish.def`), which creates the perl stack of `workflow/envs/cassis.yaml` and runs `cassis.post-deploy.sh` for the four CPAN-only modules at build time, and MEME 4.12.0 from `workflow/envs/meme.yaml`. Its `%environment` sets `FUNSUITE_CASSIS_ENV` and `FUNSUITE_MEME_DIR` to those envs (T81 showed `%environment` overrides a host variable; `unset` does not).
2. Build it on a Linux host with Apptainer and run the T81 gate against it, then a real `cassis_mining` job (`--use-conda --use-apptainer`).

Do, for (b): remove the two tools from every place listed under Files, keep the starfish route and the T81 gate, and update the docs.

Verify:

```bash
python -m pytest tests/test_workflow_patterns.py tests/test_tools.py -q
python -m pytest -m "not integration" -q
ruff check src workflow tests
snakefmt --check workflow Snakefile
snakemake -n --configfile .tests/integration/config/config.yaml
# (a) only, Linux host with Apptainer (record as UNVERIFIED until done):
apptainer build containers/cassis2.sif workflow/containers/cassis2.def
snakemake results/GCF_000002655.1/icsbgc --use-conda --use-apptainer --cores 8 \
  --configfile config/config.yaml --config use_container=true
```

Done when: `use_container: true` either runs `cassis_mining` / `icsbgc_mining` in an image that passes the T81 gate and completes a real job, or no longer offers a container for them.

Commit: `feat(workflow): ship a CASSIS image that runs cassis.pl` (a) or `refactor(workflow): retire the CASSIS container route` (b)
