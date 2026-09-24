# T34 · InterProScan installer and pre-flight completion

Phase 3 · effort M · depends on: T02,T06 · spec: C2.3 · re-scoped 2026-09-24 after T35 (which ran first); container route split to T76

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, and the files listed under **Files**. Do not read the audit report or other task files.

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, and the files the card lists. Do **not** read the audit report, its journals, or other task files. If the card says "spec: C1.3", the task file already embeds that paragraph.
2. Budget: one task = one branch = one commit. A card lists at most ~10 files; if the work grows beyond that, stop, split the remainder into a new card in `docs/remediation/tasks/`, and commit what is done and green.
3. Rules that apply to every card: never reimplement a wrapped tool's algorithm; a missing binary/package/weight is a loud preflight failure; any value not produced by upstream carries `method: funsuite-heuristic:<name>` (T01) or is `null`; anything marked *unverified* in the card is verified against the named upstream source (fetch it) before it is coded, never guessed; a wrapper that cannot run on this host is marked unverified in its docstring and README.
4. Every task ends with: its `Verify` commands run and their output reported honestly; docs touched in the card updated; the Conventional-Commits message printed (commit only when asked); the task's checkbox ticked in `docs/remediation/README.md`.
5. Statuses in `docs/remediation/README.md`: `todo` / `in-progress (branch)` / `done (commit)` / `blocked (why)`.

Dependencies are minimal by design: Phase 1 cards unblock everything; Phase 2 cards (relabel/delete) need only T01; Phase 3 wrappers need T01–T04 and, where noted, T06/T34.

## Standing rules

never reimplement a wrapped tool's core algorithm; a missing binary/package/weight is a loud preflight failure, never a silent fallback; any value not produced by the upstream tool says so in its `method`/provenance field; a wrapper that cannot be exercised on this host is marked **unverified pending an environment where the real tool is present**. Efforts: S < 1 day, M 1–3 days, L 3–7 days, XL > 1 week.

## Background (state after T02, T06 and T35; reviewed 2026-09-24)

T35 depends on this card but ran first, and it delivered part of C2.3. T06 delivered the image definition. **Do not redo either:**

- **Config key.** `smips.interproscan` (path to `interproscan.sh` or its directory), plus `smips.interproscan_tsv`, `smips.applications` and `smips.precalc_lookup`, all in `config/config.yaml`. The `interproscan.executable` key this card originally asked for is **dropped**. It would duplicate `smips.interproscan`, and `CLAUDE.md` forbids new lookup paths.
- **Lookup.** `find_interproscan()` and `interproscan_dir()` in `src/funsuite_bgc_np/cassis.py` resolve an explicit path first, then `FUNSUITE_INTERPROSCAN_DIR`, then `PATH`. The CLI flags `funsuite smips --interproscan` and `funsuite mine --smips-interproscan` are exported into `FUNSUITE_INTERPROSCAN_DIR` by `cli.py::_apply_interproscan`.
- **Base pre-flight.** `check_tool_health("smips")` (`setup_tools.py`, branch `elif name == "smips"`) requires `interproscan.sh` to resolve. `prepare_smips` / `verify_smips_dependencies` (`cassis.py`) accept a supplied TSV instead. `funsuite mine` skips the InterProScan gate when `--smips-interproscan-tsv` is given (`cli.py`, `if t == "smips" and smips_interproscan_tsv`).
- **Version pin.** `interpro/interproscan:5.78-109.0` comes from T06 (`workflow/containers/interproscan.def`), and the 5.78 member-database spellings of `INTERPROSCAN_APPLICATIONS` come from T35. Upstream states that "InterProScan 5.78-109.0 is the final release of InterProScan 5" (HowToDownload, read 2026-09-24), so the installer pins the same release.
- **Container.** `workflow/containers/interproscan.def` already exists (T06) and is not new work here. Making that image actually run `smips_mining` is split to **T76** (see "Out of scope").

What is still missing (this card):

1. **No installer.** `funsuite setup` never installs InterProScan: `bootstrap_tool("smips")` only clones `smips.pl` (`bootstrap_cassis`). README § "Environments and InterProScan" tells users to install it by hand ("tracked in T34"), which breaks the AGENTS.md mandatory rule.
2. **`funsuite setup --check-only` never shows smips.** `setup_all_tools` lists `cassis` but not `smips`. Checked 2026-09-24: the audit prints no smips or InterProScan block, so the original Verify line could not pass.
3. **The gate only checks that `interproscan.sh` exists.** It does not check Java ≥ 11, the data directory or the version. An install without its data, or a host without Java, passes pre-flight and then fails mid-run.
4. **The Snakemake `onstart` gate ignores the `smips:` config.** `workflow/Snakefile` exports `step2.maspr_env` into `FUNSUITE_MASPR_ENV` before the gate, but it never exports `smips.interproscan`. It also has no `smips.interproscan_tsv` exception, although the CLI has one and `icsbgc.skip_cassis` has the Snakefile equivalent. A Snakemake run configured with either key therefore fails at `onstart`, even though the rule itself (the adapter passes both keys to `funsuite smips`) would succeed. This was found by reading the code: `snakemake -n` skips `onstart`, so a dry run cannot show it.

Upstream facts, read 2026-09-24 (cite them in code comments):

- Install sequence (<https://interproscan-docs.readthedocs.io/en/v5/HowToDownload.html>):
  ```
  wget https://ftp.ebi.ac.uk/pub/software/unix/iprscan/5/5.78-109.0/interproscan-5.78-109.0-64-bit.tar.gz
  wget https://ftp.ebi.ac.uk/pub/software/unix/iprscan/5/5.78-109.0/interproscan-5.78-109.0-64-bit.tar.gz.md5
  md5sum -c interproscan-5.78-109.0-64-bit.tar.gz.md5
  tar -pxvzf interproscan-5.78-109.0-*-bit.tar.gz
  python3 setup.py -f interproscan.properties
  ```
- Requirements (<https://interproscan-docs.readthedocs.io/en/v5/InstallationRequirements.html>): 64-bit Linux only ("There are no versions planned for Windows or Apple (MAC OS X) operating systems"), Java JDK/JRE 11, Perl 5, Python 3.8 (for 5.70-102.0 onwards), and at least 2 cores and 4 GB RAM.
- Sizes (HTTP `Content-Length`, 2026-09-24):
  - Full tarball `interproscan-5.78-109.0-64-bit.tar.gz`: 7,037,746,512 B (≈ 7.0 GB, data included), md5 `3bb9a0794e9d69a0418a5298cdb04445`.
  - Data-only `alt/interproscan-data-5.78-109.0.tar.gz` (the container route): 6,895,108,324 B, md5 `2921294d3278193041f3e5b3da161af8`.
  - Code-only `alt/interproscan-core-5.78-109.0.tar.gz`: 142,628,250 B.
- **Still unverified:** the size on disk after extraction and indexing, and the runtime per proteome.
- **Never download the local Match Lookup Service** (">1TB" uncompressed). The wrapper already passes `-dp` unless `smips.precalc_lookup` is set.

## Task card

**T34 · InterProScan installer and pre-flight completion** — M · spec C2.3 · depends T02,T06 (T35 already done; container route → T76)

Files (10):

- `src/funsuite_bgc_np/cassis.py`, InterProScan section: version, URL and md5 constants; `bootstrap_interproscan`; a managed default in `interproscan_dir()`; data, Java and version checks in `verify_smips_dependencies`.
- `src/funsuite_bgc_np/setup_tools.py`: `bootstrap_tool("smips")`, `check_tool_health("smips")`, `smips` in `setup_all_tools` with env deferral, `_BINARY_INSTALL_HINTS`.
- `workflow/Snakefile`: `onstart` exports `smips.interproscan` and honours `smips.interproscan_tsv`.
- `workflow/envs/smips.yaml`: Java 11 for `interproscan.sh`, if verified.
- `config/config.yaml` and `config/README.md`: comments on the `smips:` keys only; no new key.
- `tests/test_tools.py`, `tests/test_cassis.py`.
- `docs/step_01_bgc_mining.md`, `README.md`.

Do:

1. **Installer.** Add `bootstrap_interproscan`, called by `bootstrap_tool("smips")` after `bootstrap_cassis`.
   - On linux-64 only: download the pinned full tarball and verify it against the md5 pinned in code, not only against the downloaded `.md5`.
   - Extract it into `third_party/` with `tar -pxzf`. It unpacks to `third_party/interproscan-5.78-109.0/`; build the path with `third_party_dir()`.
   - Run `python3 setup.py -f interproscan.properties` in that directory, then delete the tarball.
   - Say before starting that about 7.0 GB will be downloaded.
   - Make it idempotent: skip an existing, complete install.
   - That directory becomes the default of the existing `interproscan_dir()` helper. `FUNSUITE_INTERPROSCAN_DIR` still overrides it, and no new env var is added.
   - On any other platform, download nothing and print the routes that remain: a Linux/HPC host, the T76 container, or `smips.interproscan_tsv`.
2. **`funsuite setup` and `--check-only` list `smips`.**
   - Its perl lives in `funsuite-smips` (`workflow/envs/smips.yaml`), not in the root env. When only the env-provided parts are missing (perl, modules, the `perl -c` check), defer to `conda run -n funsuite-smips funsuite setup --check-only`, the way `setup_all_tools` already defers `DEDICATED_ENV_TOOLS` and `HELPER_ENV_TOOLS`. Do not add another abort.
   - On linux-64, InterProScan still missing after the installer ran is a hard failure.
   - On a non-Linux host, report "InterProScan is linux-64 only; not installable here" and leave `smips` at `ready=False`.
3. **Complete the gate.** `check_tool_health("smips")` and `verify_smips_dependencies` also require:
   - `java` ≥ 11 on `PATH`, recorded as `binaries["java"]`;
   - the data directory that belongs to the resolved `interproscan.sh`;
   - installed version 5.78-109.0.

   Read the data layout (which subdirectories back `smips.applications`) and where the version is recorded from `interproscan.properties` and the tarball itself. The 143 MB `alt/interproscan-core-5.78-109.0.tar.gz`, unpacked in the scratchpad, is enough to read both. Do not guess paths. None of this is required when a TSV is supplied.
4. **Snakemake.** In `onstart`:
   - export `smips.interproscan` into `FUNSUITE_INTERPROSCAN_DIR`, exactly as `step2.maspr_env` is exported into `FUNSUITE_MASPR_ENV`;
   - when `smips.interproscan_tsv` is set, drop `smips` from the step-1 gate and call `prepare_smips(interproscan_tsv=...)`, exactly as the `icsbgc.skip_cassis` branch does for icsbgc.
5. **Java.** If `interproscan.sh` has no Java inside the smips env, add `openjdk`, pinned to the major version upstream requires, to `workflow/envs/smips.yaml`. Re-solve the env for linux-64 and record the solved versions in the file header, as T35 did.
6. **Docs.**
   - Replace README § "Environments and InterProScan" (manual install, "tracked in T34") with the installer, the download size, the platform limit and `FUNSUITE_INTERPROSCAN_DIR`.
   - Update the pre-flight tables in `README.md` and `docs/step_01_bgc_mining.md`.
   - Update `config/README.md` for the `smips:` keys.

Verify:

- `python -m pytest tests/test_tools.py tests/test_cassis.py -q` and `python -m pytest -m "not integration" -q`. Unit tests mock the download, the platform and `java -version`; no test downloads anything.
- `funsuite setup --check-only` prints a `[Tool: smips]` block naming `interproscan.sh`, `java` and the data directory. On this macOS host it reports not ready, "linux-64 only".
- `snakemake -n --configfile .tests/integration/config/config.yaml` stays green.
- `ruff check src workflow tests`; `snakefmt --check workflow Snakefile` (use `uvx snakefmt` if the env lacks it).
- The live install and an InterProScan run are **unverified on this host** (macOS/arm64). Run `funsuite setup` on linux-64 when one is available, and record the size on disk and the runtime in the README.

Done when:

- on linux-64, `funsuite setup` leaves an InterProScan that `funsuite smips` uses with no manual step;
- on every host, `funsuite setup --check-only` reports InterProScan's status for smips;
- a Snakemake run honours `smips.interproscan` and `smips.interproscan_tsv` at `onstart`;
- SMIPS has a real annotator to consume.

Commit: `feat(setup): install InterProScan and complete its pre-flight`

Out of scope (split to **T76**):

- making the `smips_mining` image usable under `--use-conda --use-apptainer`. T06's `interproscan.def` wraps the bare EBI image, which is not known to carry conda, and `smips.pl` needs the perl < 5.24 of `smips.yaml`;
- bind-mounting this card's data directory into that image;
- a container-aware `onstart` gate.

The original Verify line `snakemake -n --use-apptainer` moves to T76. On this host it aborts with "The apptainer or singularity command has to be available in order to use apptainer/singularity integration" (checked 2026-09-24).

## Specification (from the audit report, Section C2.3)

- **C2.3 InterProScan — effort M (blocks C1.4).** bioconda `interproscan` 5.59_91.0 is linux-64 only: container or remote executor on this host; config key naming the executable (`smips.pl` resolves `which('interproscan')` or `-p`); preflight check. **Unverified:** member-DB download size/runtime.

Already delivered by other cards:

- the config key (T35, as `smips.interproscan`);
- the executable lookup and the base pre-flight (T35);
- the container definition (T06, at 5.78-109.0 rather than bioconda 5.59_91.0).

The download sizes are now known (see Background); the runtime is still unverified.

## Reporting

End with: the `Verify` output (honest, including failures), the docs you updated, the Conventional Commits message, and the status update in `docs/remediation/README.md`.
