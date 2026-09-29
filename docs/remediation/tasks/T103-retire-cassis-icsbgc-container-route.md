# T103 · Retire the container route for `cassis` and `icsbgc`

Phase 3 · effort S · depends on: T81 · spec: C0.5; found in T81; decided 2026-09-29 (board decision 18): retire the route

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, and the files listed under **Files**. Do not read the audit report or other task files.

## Decision (user, 2026-09-29)

**Drop the container route for `cassis` and `icsbgc`** (board decision 18): they run from their conda envs (`funsuite-cassis`, `funsuite-icsbgc`, `funsuite-meme`) on Linux and macOS. The card used to ask "rebuild the image, or retire the route", with the recommendation to retire; the user chose retiring. T103 is now the removal. **Kept:** the starfish container route (`containers.starfish`, `workflow/containers/starfish.def`, `use_container`) and the T81 gate for it, so `use_container: true` with `--use-apptainer` still runs `starfish_mining` in its image and verifies it first.

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, and the files the card lists. Do **not** read the audit report, its journals, or other task files.
2. Budget: one task = one branch = one commit. A card lists at most ~10 files; if the work grows beyond that, stop, split the remainder into a new card in `docs/remediation/tasks/`, and commit what is done and green.
3. Rules that apply to every card: never reimplement a wrapped tool's algorithm; a missing binary/package/weight is a loud preflight failure; any value not produced by upstream carries `method: funsuite-heuristic:<name>` (T01) or is `null`; anything marked *unverified* in the card is verified against the named upstream source (fetch it) before it is coded, never guessed; a wrapper that cannot run on this host is marked unverified in its docstring and README.
4. Every task ends with: its `Verify` commands run and their output reported honestly; docs touched in the card updated; the Conventional-Commits message printed (commit only when asked); the task's checkbox ticked in `docs/remediation/README.md`.
5. Statuses in `docs/remediation/README.md`: `todo` / `in-progress (branch)` / `done (commit)` / `blocked (why)`.

## Standing rules

never reimplement a wrapped tool's core algorithm; a missing binary/package/weight is a loud preflight failure, never a silent fallback; any value not produced by the upstream tool says so in its `method`/provenance field; a wrapper that cannot be exercised on this host is marked **unverified pending an environment where the real tool is present**. Efforts: S < 1 day, M 1–3 days, L 3–7 days, XL > 1 week.

## Why the route goes (found in T81)

`use_container: true` runs `cassis_mining` and `icsbgc_mining` in `containers/cassis2.sif`, built from `workflow/containers/cassis2.def`, which bootstraps the published `gnick18/cassis2` image (digest `sha256:bd7e95e1…898c`). T81 inspected that image with `docker run --platform linux/amd64` on 2026-09-29:

- Debian 10; `/usr/bin/perl` 5.28.1 **without any** of the eleven non-core modules `cassis.pl` imports (`CASSIS_PERL_MODULES` in `src/funsuite_bgc_np/cassis.py`: `Bio::SeqIO`, `File::Copy::Recursive`, `File::Which`, `IPC::System::Simple`, `List::AllUtils`, `Parallel::ForkManager`, `Roman`, `Sys::CpuAffinity`, `Text::Autoformat`, `Text::CSV`, `XML::LibXML`);
- MEME Suite **4.11.2** from Debian (`meme-suite 4.11.2~buster-3`, `/usr/bin/meme`, `/usr/bin/fimo`), not the 4.12.0 FunSuite pins;
- `/home/CASSIS/cassis`, the 2017 standalone CASSIS executable, and its README. FunSuite runs the `cassis.pl` of its own clone (T32), not this binary;
- **no conda**, so `snakemake --use-conda --use-apptainer` cannot create the rule's environment (`workflow/envs/cassis.yaml` / `icsbgc.yaml`, which also carry the funsuite package the rule script runs) inside it.

Since T81 the `onstart` gate probes the image's perl and refuses the run naming the eleven modules, so the route fails loudly; it cannot work as defined, and rebuilding it would duplicate `cassis.yaml` + `cassis.post-deploy.sh` + `meme.yaml` inside an image nobody asked for. The conda route already works on Linux and macOS.

## Task card

**T103 · Retire the CASSIS/icsbgc container route** — S · spec C0.5 · depends T81 · runs after T65 (T65 writes the `cassis2.def` lines of `NOTICE` and the licence analysis that this card removes)

Files: `workflow/containers/cassis2.def` (delete), `workflow/rules/common.smk` (`CONTAINERIZED_TOOLS`, `_container_image_problems`, the header comment), `workflow/rules/step_01_bgc_mining.smk` (the `container:` of `icsbgc_mining` and `cassis_mining`), `src/funsuite_bgc_np/setup_tools.py` (`CONTAINER_DEFINITIONS`, the cassis/icsbgc branch of the image probe), `src/funsuite_bgc_np/icsbgc.py` (the docstring note on the `gnick18/cassis2` image), `config/config.yaml`, `.tests/integration/config/config.yaml`, `tests/test_workflow_patterns.py`, `tests/test_tools.py`, `README.md` (§ Containers), `config/README.md`, `docs/step_01_bgc_mining.md`, `docs/third_party_licenses.md` and `NOTICE` (their `cassis2.def` lines).

Do:
1. Remove the two tools from every place above, using `git grep -n -i -e cassis2 -e "containers\.cassis" -e "containers\.icsbgc" -e CONTAINERIZED_TOOLS -e CONTAINER_DEFINITIONS` to find each. In particular: `containers.cassis` and `containers.icsbgc` and their comments in both config files (the header block that lists `containers/cassis2.sif`); `CONTAINERIZED_TOOLS = ("starfish",)`; the `meme_bin_dir` refusal that only exists for an image's MEME; `CONTAINER_DEFINITIONS` keeps only `starfish`; the image probe's perl-module and `meme`/`fimo` branch (and the `icsbgc` `skip_cassis` remark that only served it) goes, while `CASSIS_PERL_MODULES` and the conda-env health check of `funsuite-cassis` stay (the conda route uses them); `cassis2.def` and every `containers/cassis2.sif` mention go.
2. **No silent fallback.** A config that still sets `containers.cassis` or `containers.icsbgc` fails when the workflow is parsed, with a message that names the removal ("CASSIS and icsbgc run from their conda envs; delete the entry") instead of ignoring it, so nobody believes a job runs in an image it does not. With `use_container: true` and no such entry, `cassis_mining` and `icsbgc_mining` run on their conda envs, as they do with `use_container: false`.
3. Keep the starfish route and its T81 gate as they are: the host part, the image part (`starfish`, `metaeuk`, `hmmsearch`, `bedtools` in the image's `$FUNSUITE_STARFISH_ENV`), the `--use-apptainer` requirement message, `gate_container_images` for `("starfish",)`. Update the docs to say that `use_container` concerns starfish only, that CASSIS/icsbgc always use their conda envs, and that the starfish image is still unverified on a native Linux host (as before).
4. Tests: `test_container_definitions_exist_for_the_configured_images` and `test_container_definitions_match_the_package` become starfish-only, the image-probe tests that build a `cassis2.sif` stand-in go (or are rewritten for starfish), and one new test pins the parse-time error of item 2.

Not part of this card, so nobody expects it here: the **host-side** check of `cassis.meme_bin_dir` / `icsbgc.meme_bin_dir` in the `onstart` gate (the gate never applies those keys, so a working config can fail it and a wrong one is never verified; problem 20 of the 2026-09-29 review) is T118; `FUNSUITE_CASSIS_DIR`, a variable naming a directory nothing reads, and the missing overrides of the CASSIS/SMIPS clones (problem 21) are part of the asset-base decision, T131. This card removes only the image-side refusal in `common.smk`.

Verify:

```bash
conda activate funsuite-bgc-np
python -m pytest tests/test_workflow_patterns.py tests/test_tools.py -q
python -m pytest -m "not integration" -q
ruff check src workflow tests
snakefmt --check workflow Snakefile
snakemake -n --configfile .tests/integration/config/config.yaml
# use_container with only the starfish image: the dry run parses, cassis/icsbgc stay on their conda envs
snakemake -n --configfile .tests/integration/config/config.yaml --config use_container=true
# a stale entry fails at parse time, naming the removal
snakemake -n --configfile .tests/integration/config/config.yaml --config use_container=true 'containers={cassis: containers/cassis2.sif}'
git grep -n -i -e cassis2 -e "containers\.cassis" -e "containers\.icsbgc" -- . ':!docs/remediation'   # nothing left except the parse-time error text and its test
```

Done when: `use_container: true` runs only `starfish_mining` in an image that passes the T81 gate, `cassis_mining` and `icsbgc_mining` have no container option and a stale `containers.cassis` / `containers.icsbgc` entry is refused by name, and no doc, config or test still offers a CASSIS image.

Commit: `refactor(workflow): retire the CASSIS and icsbgc container route`

## Reporting

End with: the `Verify` output (honest, including failures), the docs you updated, the Conventional Commits message, and the status update in `docs/remediation/README.md`.
