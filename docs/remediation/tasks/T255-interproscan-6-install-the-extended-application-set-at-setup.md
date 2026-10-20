# T255 · InterProScan 6: install the extended application set at setup

**Status:** done (t255-interproscan-6-0-3-0-extended-set-at-setup, <this commit>; InterProScan 6.0.3.0 installed for real on the author's host into the main checkout's third_party/interproscan-6.0.3.0 by the branch's `bootstrap_interproscan` (20 free members + SignalP-Euk from the user's copy, 15 archives md5/sha256, 14 images at pinned digests, 68 min), `funsuite setup --check-only --tools interproscan,smips` ready offline, every installed member run offline on 50 proteins of NC_007199.1 with container networking off (exit 0, 513 matches, SignalP 6 and DeepTMHMM2 included), SMIPS re-measured on 6.0.3.0 with identical rows and tables; unverified: Podman/Apptainer/Singularity, Phobius (no copy, card T306), a genome-wide run (T256), the licences of seven data sets and five images)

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

**What was done** (branch `t255-interproscan-6-0-3-0-extended-set-at-setup`).

- `src/funsuite_bgc_np/interproscan.py` (new): InterProScan moved out of `cassis.py` and pinned to **6.0.3.0** (tag commit
  `f3dd58b0`) on InterPro 110.0. The member table (`MEMBERS`, `LICENSED_MEMBERS`, `NOT_OFFERED`), the data archives
  (md5 + size pinned for all 15), the image digests (all 15 images of the members, pinned from Docker Hub), the installer
  (`bootstrap_interproscan`: staging extraction, sha256 recorded, digest-checked pulls, `licensed.conf` from T293's
  `signalp6.interproscan_app_config()`, a format-2 `funsuite_install.json` with sizes and times), the pre-flight
  (`check_interproscan`, `check_interproscan_health`, `licensed_config_problems`) and the command builder (`-c`,
  `--goterms`, `--pathways`, `--formats`, `--outprefix`, `--cpus`/`--max-workers`).
- `setup_tools.py`: `SetupStep("interproscan", after=("signalp6",), helpers=("smips",))`, `smips` now `requires` it,
  `KNOWN_TOOLS`, `check_tool_health("interproscan")`, `bootstrap_tool("interproscan")`; setup and `--check-only` print a
  ready tool's notes (the licensed members not installed). `cassis.py` keeps SMIPS (`SMIPS_APPLICATIONS`, its five members)
  and imports InterProScan from the new module; `cli.py` and the SMIPS adapter docstring follow.
- Tests: `tests/test_interproscan.py` (the moved T80/T144 tests rewritten for the full set, plus the member set, pinned
  archives and digests, licensed configuration, health notes, full-set command, setup wiring; 57 tests) with
  `tests/interproscan_testkit.py`; `test_cassis.py`, `test_tools.py`, `test_setup.py` adjusted.
- Docs: `docs/bgc_mining.md` section 2.1.1 (members, measurements, verification), README (setup, asset table, pre-flight
  table, SMIPS section), `CLAUDE.md` rows, `config/config.yaml` comments, `docs/third_party_licenses.md` section 3.4.1
  (every member's data and image licence; the licensed ones and every unchecked or non-commercial term flagged for decision
  13) and `NOTICE`; follow-up card **T306** (Phobius from the user's copy, then the licensed members required).

**The member set of 6.0.3.0** (read from `docs/analyses.md`, `docs/licensed_applications.md`, `conf/applications.config`,
`lib/uk/ac/ebi/interpro/InterProScan.groovy` and `modules/*/main.nf` at the tag). Every name the card expected exists:
AntiFam, CDD, COILS, FunFam (`CATH-FunFam`), Gene3D (`CATH-Gene3D`), HAMAP, MobiDB-lite, NCBIFAM, PANTHER, Pfam, PIRSF,
PIRSR, PRINTS, PROSITE-patterns, PROSITE-profiles, SFLD, SMART, SUPERFAMILY. The release also offers two free deep-learning
members, **DeepTMHMM2** (decision 40) and **TMbed**, which run only when `--applications` names them; both are in the
default set (20 members). Licensed (`LICENSED_SOFTWARE`): SignalP-Euk (wired: runs from T293's copy), Phobius (wired in
the table and its image digest, but no installer: card T306), and three FunSuite does not run: SignalP-Prok (prokaryotic),
DeepTMHMM 1.0 (decision 40), InterPro-N (absent from the analyses table, image not published). GO terms and pathways come
from the InterPro archive. `--applications` cannot be combined with `--run-ml`; FunSuite always names the members.

**Measured on this host** (Docker Desktop 29.7.2, macOS/arm64, EBI FTP about 2.3 MB/s; per-archive and per-image tables in
`docs/bgc_mining.md` 2.1.1 and in the install's `funsuite_install.json`):

- Data: 15 archives, **6.42 GB** compressed, **35.6 GB** unpacked (88,019 files), 2,830 s of download and 36 s of
  extraction. CATH (Gene3D 4.9 GB + FunFam 14 GB from a 2.73 GB archive) and PANTHER (4.87 GB, 78,416 files) dominate, as
  the card expected.
- Images: 14, **15.5 GB** to pull, **44.6 GB** in Docker; DeepTMHMM2 (6.05 GB, 579 s) and TMbed (6.03 GB, 555 s) are 33 GB
  of it on disk. Five were already present (four from the 6.0.2.2 install, `interpro/signalp:6.0i`).
- Whole setup: **4,075 s** (68 min) from nothing; `funsuite setup --check-only --tools interproscan,smips` 4.1 s, both ready,
  Phobius listed as "not installed (licensed, optional until T306)". The total stayed far under the card's limits (250 GB;
  636 GiB free afterwards).

**Verified offline**: every installed member (21, SignalP-Euk through `licensed.conf`) on the first 50 proteins of
NC_007199.1 with `--goterms --pathways --no-matches-api`, `NXF_OFFLINE=true` and a verification-only Nextflow config
giving every container `--network none`: no `DOWNLOAD` task, 25 container tasks exit 0, 2,923 s, 513 matches on 48
proteins from 18 members (AntiFam, HAMAP and SFLD ran, no match), 77 rows with GO terms, 108 with pathways, SignalP 6: 8,
DeepTMHMM2: 162, TMbed: 76.

**SMIPS re-measured on 6.0.3.0** (decision 39): `funsuite smips data/genomes/NC_007199.1 --cpus 8` on the new install, 666 s
of InterProScan. Same 4076 rows per member (Pfam 1718, SUPERFAMILY 1185, SMART 661, PROSITE patterns 341, NCBIFAM 171) in
the same order (column 11, the run date, aside), byte-identical `smips.pl` tables, `annotation.tsv` and anchors list. The
tracked manifest `tests/fixtures/smips/interproscan6/NC_007199.1_smips_runs.json` is this run's; the untracked files of
the 6.0.2.2 run in the main checkout stay valid (the three fixture integration tests pass with them; the `smips.pl`
reproduction one skips in a worktree without the clone).

**Deviations from the card's older text, by decision.** Step 3 ("a missing licensed member is a pre-flight failure; state
in README that a default run needs these licences") is superseded by decision 39: they are optional and reported until
T306. Nextflow still comes from `funsuite-smips` (`FUNSUITE_SMIPS_ENV`): no env was created or changed (protocol);
whether InterProScan gets its own env is T256's call. The pre-flight checks the recorded set, every data directory and
every image digest at each run; archive hashes are checked at download (md5 against the pin and the published `.md5`)
and recorded (sha256), not re-hashed at run time (35.6 GB). `third_party/interproscan-6.0.2.2/` is no longer read and was
left untouched (it can be removed).

**For T256** (not done here): the genome-wide run needs the deep-learning members' memory (`mem_high`, 8 GB each: on a
Docker Desktop VM of 8.3 GB the verification gave the local executor `executor.memory = '8 GB'`, so two never ran
together; TMbed peaked at 5.8 GB), and their CPU time under amd64 emulation is large: about 12 s per protein for TMbed and
8 s for DeepTMHMM2 at `--cpus 2` here, so a whole fungal proteome (about 10,000 proteins) needs hours to a day on this
host; measure it before choosing the defaults. A `docker.runOptions = '--network none'` config enforces "nothing downloads
at run time" for Docker and worked for every member.

**Unverified:** the Podman, Apptainer and Singularity routes (none installed; Apptainer pulls by digest into the files
Nextflow looks up by tag); Phobius (no copy here; T306); a genome-wide run (T256); the licences of the AntiFam, CDD, HAMAP,
NCBIfam, PANTHER, PIRSF and PIRSR data and of the CDD, COILS, PRINTS, SFLD and SMART images (not found in the archives,
the InterPro documentation or the sources read; listed for decision 13's review).

## Reporting

The final report carries: the branch and the commit hash; what changed per file group; each `Verify` command and its result with counts (pre-existing failures named as such); the base-against-branch evidence this card asks for; what stayed unverified and why; the exact copy-pasteable commands to run and test the feature; the commit message as committed; and any open question of the card's spec that the work touched, with what was found.
