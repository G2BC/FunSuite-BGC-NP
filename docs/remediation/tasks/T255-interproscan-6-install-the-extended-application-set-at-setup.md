# T255 · InterProScan 6: install the extended application set at setup

**Status:** todo

**Feature:** Step 1: one run per tool

Step 1: one run per tool, phase 1 · effort L · depends on: T254 (merged renumbering); the user's container engine · spec: `docs/bgc_mining.md` (was `docs/step_01_bgc_mining.md`) and decisions 32, 34, 35

**Order.** First card of the feature; T256 needs it. Independent of T257–T261.

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, the spec named above and the files listed under **Files**.

## Decided (the user, 2026-10-19)

- **32 (D3)** InterProScan 6 runs **once** per genome, genome-wide, at the start of Step 1, with every member the release offers (FunFam, PANTHER and the licensed SignalP 6, DeepTMHMM and Phobius included); SMIPS reads it and Step 2 ingests it; a container engine and the licences become required.
- **Answer to this card (2026-10-19): include all** InterProScan 6 member databases the pinned release offers, FunFam and PANTHER included, and the licensed members (SignalP 6 eukaryotic, DeepTMHMM, Phobius) in the default set.
- **Answers of 2026-10-19 (decision 39).** (1) The pin is **InterProScan 6.0.3.0** (released 2026-10-15), not 6.0.2.2: read every "6.0.2.2" below as the pinned release and re-measure SMIPS's fixtures on it. (2) The default set is every **free** member; SignalP 6 (eukaryotic, mode `fast`), DeepTMHMM and Phobius are wired to run when the user's own archive is installed (never downloaded, never committed) and their absence is reported by the pre-flight as "not installed, licensed, optional until <follow-up card>", not a failure. Write that follow-up card (make them required once the user has the archives; DeepTMHMM is obtained by email to licensing@biolib.com) with the next free id. Docker Desktop is the container engine.
- **Answer of 2026-10-19, later in the evening (decision 40).** SignalP 6 `fast` is installed by T293 from the user's own copy (asset root and pre-flight are T293's): this card writes the `signalp_euk` entry of InterProScan's `licensed.conf` from T293's installed directory, only when it is installed. DeepTMHMM2 (InterProScan 6.0.3.0's own image `interpro/deeptmhmm2:0.1.0-ffccb76`, free for academic use) is part of the default set, pulled at setup like the other members' images; DeepTMHMM 1.0 is not used; Phobius stays run-when-installed.

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, the spec this card names (only the sections it cites) and the files listed under **Files**. Do **not** read the audit report, its journals, or other task files (except a dependency card this one names, and only the section it cites).
2. Budget: one task = one branch = one commit, in its own git worktree off the branch of the card it depends on; never touch the main checkout, `~/funsuite-demo/` (read-only), `third_party/` or port 8080. A card lists about ten files; if the work grows beyond that, stop, split the remainder into a new card under `docs/remediation/tasks/`, and commit what is done and green.
3. Rules that apply to every card: never reimplement a wrapped tool's algorithm; no downloads or configuration at run time (`funsuite setup` does all of it, `AGENTS.md` Mandatory Rule); a missing binary, package, weight or database is a loud pre-flight failure, never a silent fallback; an upstream value carries `method: upstream:<tool>@<version>`, any value not produced by an upstream tool carries `method: funsuite-heuristic:<name>` (T01) or is `null`; anything marked *unverified* is measured, never guessed (reproduce on the base build first); a data-contract change goes in `consolidation/models.py`, `web/src/types/bgc.ts`, `docs/data_dictionary.md` and `web/src/tests/dataIngestion.test.mjs` together, and results trees and web jobs written before decision 30 need not load (the user, 2026-10-19); a reader that meets one stops with a message saying it predates the five-step layout and must be re-run; a new tool is wired in the CLI, Snakemake (adapter and `ToolAdapterFactory`), the web runner, `setup_tools.py` (a `SetupStep`, a `TOOL_ENVS` entry, `KNOWN_TOOLS`) and the package `ToolRegistry`; every asset path goes through `tool_assets.tool_asset_root` (decision 23); `ruff check src workflow tests` stays at 0 findings; the running frontend never shows mock data.
4. Every task ends with: its `Verify` commands run and their output reported honestly; the docs the card names updated (`AGENTS.md` documentation rule); the Conventional-Commits message printed (commit only when asked); the card's `**Status:**` line set in this file (never edit `docs/remediation/README.md`: it is an index and the decisions, see its "How the board works").

## Why this card exists (state on 2026-10-19, base `f1f9320`)

`funsuite setup --tools smips` installs InterProScan 6.0.2.2 into `third_party/interproscan-6.0.2.2` with **only SMIPS's five member databases**: PROSITE-patterns, SUPERFAMILY 1.75, Pfam 38.2, SMART 9.0, NCBIfam 20.0, on InterPro 110.0, run through Docker images (`funsuite_install.json`). The pre-flight refuses any other application, because InterProScan 6 would download its data at run time (`config/config.yaml`, `smips.applications`). Decision 32 makes one genome-wide run with the extended set the source for SMIPS and for every Step 2 domain-based annotator (domains, InterPro integration, PANTHER for P450 clades, GO and pathways, sequence features).

## Task card

**T255 · Install and verify the extended InterProScan application set at setup** — L · spec `docs/bgc_mining.md` (was `docs/step_01_bgc_mining.md`) and decisions 32, 34, 35 —

Files: The InterProScan installer `funsuite setup` runs today (find it from `SETUP_STEPS["smips"]` in `src/funsuite_bgc_np/setup_tools.py`; move it into a new `src/funsuite_bgc_np/interproscan.py` with its own `SetupStep("interproscan")`, on which `smips` then depends), `src/funsuite_bgc_np/tool_assets.py` (unchanged root `FUNSUITE_INTERPROSCAN_DIR`), `setup_tools.py` (`KNOWN_TOOLS`, `check_tool_health`), `docs/third_party_licenses.md`, `NOTICE`, `CLAUDE.md` and `README.md` rows, `tests/test_interproscan.py` (new), `tests/test_setup.py`.

Do:
0. Check the renumbering train merged.
1. Read the InterProScan 6.0.2.2 documentation and `--help` for the exact application names, the data archives per member for InterPro 110.0, the GO/pathway options and how the licensed members are installed. Never guess a flag.
2. Default set = **every member the pinned release offers** (decision 32 as amended): today expected AntiFam, CDD, COILS, FunFam, Gene3D, HAMAP, MobiDB-lite, NCBIFAM, PANTHER, Pfam, PIRSF, PIRSR, PRINTS, PROSITE-patterns, PROSITE-profiles, SFLD, SMART, SUPERFAMILY, plus the licensed SignalP 6 (eukaryotic), DeepTMHMM and Phobius, and GO terms and pathways. Confirm every name against the pinned version; record any member the release lacks.
3. Licensed members: their licences forbid redistribution, so `funsuite setup` installs them from the packages the user downloaded under their own licence (a path in config or `FUNSUITE_INTERPROSCAN_LICENSED_DIR` through `tool_asset_root`), checksums them and never commits them. They are part of the default set, so a missing one is a pre-flight failure naming the package and its download page (AGENTS.md Mandatory Rule); state in `README.md` that a default run needs these licences.
4. Measure, per member: archive size, unpacked size, container image size, setup time; record the totals in the Outcome (FunFam and PANTHER are expected to dominate).
5. Setup writes the installed set into `funsuite_install.json` (applications, archives with sha256, images with digests); the pre-flight verifies exactly that set.
6. Licence records for every member in `docs/third_party_licenses.md` and `NOTICE`; flag the licensed members for the AGPL-3.0 public-release review (decision 13).

Verify:

```bash
python -m pytest -m "not integration" -q && ruff check src workflow tests
uvx snakefmt==2.0.3 --check workflow Snakefile && snakemake -n --configfile .tests/integration/config/config.yaml
npm --prefix web test && npm --prefix web run build
funsuite setup --check-only --tools interproscan   # ready only after funsuite setup --tools interproscan
```

Done when: setup installs and checksums every member including the licensed ones, the pre-flight verifies it offline, sizes and times are recorded in the Outcome, and the licences are recorded.

Commit: `feat(interproscan): install and verify the extended InterProScan 6 application set at setup`

## Outcome

(empty until the card is run)

## Reporting

The final report carries: the branch and the commit hash; what changed per file group; each `Verify` command and its result with counts (pre-existing failures named as such); the base-against-branch evidence this card asks for; what stayed unverified and why; the exact copy-pasteable commands to run and test the feature; the commit message as committed; and any open question of the card's spec that the work touched, with what was found.
