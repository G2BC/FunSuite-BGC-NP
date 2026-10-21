# T272 · Annotation: CAZymes with run_dbcan

**Status:** done (t272-annotation-cazymes-run-dbcan, this commit; run_dbcan 5.2.9 with its pinned database release `db_v5-2-9_5-5-2026` wrapped: setup tool `dbcan` (upstream's own `run_dbcan database --aws_s3 --no-cgc`, every file size- and sha256-pinned), default annotator `dbcan` (a CAZy family when two of the three methods agree, dbCAN-sub subfamilies with substrates, E3, `sm_overlap` on AA1/AA3/AA7), `funsuite cazy`, adapter `cazy`, web job record; measured live and offline on NC_007199.1 (25 rows on 12 of 177 genes, 35 s at 10 CPUs, 4.1 GB, identical at 10 and 4 CPUs, cached re-run identical); databases installed for real in the main checkout's `third_party/dbcan`; licences recorded (the dbCAN databases and CAZy state none: decision card T338); CUPP's new offline standalone left to decision card T339; not verified: the named env `funsuite-dbcan` built by `funsuite setup`, a live Snakemake or web job of BGC Annotate with `dbcan`)

**Feature:** BGC Annotate (Step 2)

BGC Annotate (Step 2), phase 2 · effort M · depends on: T265, T264 · spec: `docs/bgc_annotate.md` (written by T262) §3–5, §8–9

**Order.** After T265 and T264 (fixtures); independent of the other annotator cards.

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, the spec named above and the files listed under **Files**.

## Decided (the user, 2026-10-19)

- **31 (D2)** per-gene evidence under `results/{sample}/bgc_annotate/` plus a summary block per gene and per BGC in the consolidated report (`models.py` → `bgc.ts` → `docs/data_dictionary.md`).
- **38** levels E1–E5; approved role list; scope = consolidated-BGC genes, no flanks; default tool list approved; `gene`/`product` kept as identity labels.

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, the spec this card names (only the sections it cites) and the files listed under **Files**. Do **not** read the audit report, its journals, or other task files (except a dependency card this one names, and only the section it cites).
2. Budget: one task = one branch = one commit, in its own git worktree off the branch of the card it depends on; never touch the main checkout, `~/funsuite-demo/` (read-only), `third_party/` or port 8080. A card lists about ten files; if the work grows beyond that, stop, split the remainder into a new card under `docs/remediation/tasks/`, and commit what is done and green.
3. Rules that apply to every card: never reimplement a wrapped tool's algorithm; no downloads or configuration at run time (`funsuite setup` does all of it, `AGENTS.md` Mandatory Rule); a missing binary, package, weight or database is a loud pre-flight failure, never a silent fallback; an upstream value carries `method: upstream:<tool>@<version>`, any value not produced by an upstream tool carries `method: funsuite-heuristic:<name>` (T01) or is `null`; anything marked *unverified* is measured, never guessed (reproduce on the base build first); a data-contract change goes in `consolidation/models.py`, `web/src/types/bgc.ts`, `docs/data_dictionary.md` and `web/src/tests/dataIngestion.test.mjs` together, and results trees and web jobs written before decision 30 need not load (the user, 2026-10-19); a reader that meets one stops with a message saying it predates the five-step layout and must be re-run; a new tool is wired in the CLI, Snakemake (adapter and `ToolAdapterFactory`), the web runner, `setup_tools.py` (a `SetupStep`, a `TOOL_ENVS` entry, `KNOWN_TOOLS`) and the package `ToolRegistry`; every asset path goes through `tool_assets.tool_asset_root` (decision 23); `ruff check src workflow tests` stays at 0 findings; the running frontend never shows mock data.
4. Every task ends with: its `Verify` commands run and their output reported honestly; the docs the card names updated (`AGENTS.md` documentation rule); the Conventional-Commits message printed (commit only when asked); the card's `**Status:**` line set in this file (never edit `docs/remediation/README.md`: it is an index and the decisions, see its "How the board works").

## Why this card exists (state on 2026-10-19, base `f1f9320`)

Glycosyltransferases, auxiliary-activity oxidoreductases and esterases in BGCs need family and subfamily resolution. Decision 34 removes the CAZy notes read from input files; this card computes them.

## Task card

**T272 · Wrap run_dbcan for family and subfamily CAZyme calls** — M · spec `docs/bgc_annotate.md` (written by T262) §3–5, §8–9 —

Files: `workflow/envs/dbcan.yaml`, `src/funsuite_bgc_np/bgc_annotate/cazy.py`, `setup_tools.py` (env, database via run_dbcan's own database command, release recorded), `tool_assets.py`, adapter + `factory.py`, `cli.py`, `tests/test_annotation_cazy.py`, `docs/third_party_licenses.md`, `CLAUDE.md`/`README.md` rows.

**Split.** (a) env, `funsuite setup` assets with pinned sha256, licence record and a standalone `funsuite <tool>` command (the T232 pattern); (b) the Step 2 annotator, adapter, factory entry and web runner (the T243 pattern).

Do:
0. Latest run_dbcan from `bcb-unl/run_dbcan` (verify the subcommand and flags with `--help` on the pinned version); protein mode; no SignalP/topology options (T275 owns topology); no CGC (genome context, out of scope).
1. `cazy_family` when at least two of its methods agree (config); `cazy_subfamily` from dbCAN-sub with substrate; flag `sm_overlap` for AA1, AA3, AA7. Level E3. CUPP only if an offline licensed standalone exists; otherwise record the decision.

Verify:

```bash
python -m pytest -m "not integration" -q && ruff check src workflow tests
uvx snakefmt==2.0.3 --check workflow Snakefile && snakemake -n --configfile .tests/integration/config/config.yaml
npm --prefix web test && npm --prefix web run build
funsuite cazy "$COPY/NC_007199.1" --log-dir "$(mktemp -d)"
```

Done when: run_dbcan runs offline from setup-installed data, family calls follow the agreement rule, and the licence is recorded.

Commit: `feat(annotation): wrap run_dbcan for CAZyme families and subfamilies`

## Outcome

Built on `t271-annotation-eggnog-mapper` (`4cfe91a`), 2026-10-21.

**Step 0, the release.** The newest release of `bcb-unl/run_dbcan` on 2026-10-21 is `v5.2.9` (2026-05-27, commit `614c93f`;
PyPI and bioconda `dbcan` 5.2.9; the default branch moved on 2026-07-28 without a release). Every subcommand and flag used
was read in the tag's sources (`dbcan/main.py`, `dbcan/parameter.py`) and checked against the installed `run_dbcan
--help` (an integration test). Its `databases_constants.py` pins the S3 release `db_v5-2-9_5-5-2026`; `run_dbcan database
--aws_s3 --no-cgc` fetches the four CAZyme files of it (the HTTP default is the moving `db_current`). The dbCAN site released
HMMdb V15 on 2026-08-06; no run_dbcan release pins it, so it is not used.

**What was built.** `src/funsuite_bgc_np/dbcan.py`: helper env `funsuite-dbcan` (`workflow/envs/dbcan.yaml`: bioconda's
noarch `dbcan` 5.2.9 with the exact versions its `pyproject.toml` pins, pyhmmer 0.11.0, DIAMOND 2.2.6, the newest release
with osx-arm64, osx-64 and linux-64 builds: 2.2.8 has no osx-64 build and wrote byte-identical tables; `FUNSUITE_DBCAN_ENV`),
the setup tool `dbcan` (upstream's own download into `FUNSUITE_DBCAN_DIR`, default `third_party/dbcan`, every file checked
against a pinned size and sha256, the manifest last), the pre-flight (env, `dbcan` 5.2.9, pyhmmer 0.11.0, DIAMOND 2.2.6, the
manifest's pins, every file's size), the run (`run_dbcan CAZyme_annotation --mode protein` with its three methods,
upstream's thresholds written out as `TOOL_DEFAULTS["dbcan"]`, a `FIXED_SECTIONS` constant, `--no-run_signalp
--no-run_deeptmhmm`, no CAZyme gene clusters) and the readers of its four tables (headers checked).
`src/funsuite_bgc_np/bgc_annotate/cazy.py`: the default annotator `dbcan` (2,000 proteins a chunk, every CPU): one
`cazy_family` row per CAZy family at least `min_methods_agree` (2) of the three methods name (dbCAN's own two-tool
recommendation, applied per family, the family being run_dbcan's own reading of a name, the part before the first `_`),
its position from the best dbCAN HMM domain; one `cazy_subfamily` row per dbCAN-sub domain of such a family with its
substrates, EC numbers and composition; E3, `sequence_model_match`, `upstream:run_dbcan@5.2.9`; `sm_overlap` on AA1/AA3/AA7
(P8). Both feature types were already in the vocabulary: no contract change. The standalone `funsuite cazy` (sample or
`--fasta`, `--cpus`, `timeouts.cazy`, `--log-dir`), adapter `cazy` in `ToolAdapterFactory`, the default lists (both
configs, `common.smk`, the Snakefile comment, the CLI help), the web job record
`metadata.parameters.bgc_annotate.dbcan`, the launcher and About texts.

**Measured** (spec §19.8): download 7.44 GB in 654 s, setup's sha256 checks 5 s; on NC_007199.1 (177 BGC proteins, one
chunk) 54 s at 10 CPUs cold, 35 s warm, 38 s at 4 CPUs, 4.1 GB (DIAMOND); rows: HMM hits on 11 genes, dbCAN-sub 15 hits on
14 genes, DIAMOND 48 genes; 25 rows on 12 genes (12 `cazy_family`, 13 `cazy_subfamily`): 9 families by all three methods, 2
by HMM + dbCAN-sub (AA7), 1 by dbCAN-sub + DIAMOND (CBM50); 43 DIAMOND-only and 2 dbCAN-sub-only family names left out.
Finding: DIAMOND's single top hit, at E-values < 1e-102 because the alignments are long, labels the NRPSs FmqA (GH45, CBM1)
and GliP (GT1) and the NR-PKS Pyr2 (GH75) from multidomain database entries at 27-34 % identity: the agreement rule keeps
them out. Both AA7 genes (`sm_overlap`) are SM oxidoreductases (FmqD; a pyripyropene FAD oxidoreductase). Families: AA7 2,
AA9, CBM50, GH3, GH16, GH18, GH55, GH75, GH93, GH128, GT32. Determinism: 10 vs 4 CPUs, `funsuite cazy` and DIAMOND 2.2.8 vs
2.2.6 gave byte-identical run_dbcan tables and the same evidence table; the fixture's 13 proteins alone gave the same
tables (DIAMOND's rows in another order); cached re-run 0.7 s, same bytes; the nine default annotators from their caches
7.5 s, the other ten evidence tables byte-identical to T271's. Offline: the runs ran under `sandbox-exec` denying network and
writes to the database directory; the database files kept their mtimes.

**eggNOG-mapper's CAZy column** (left by T271): not read into rows (dbCAN is the CAZy source; spec §7 gains the declared
overlap). Measured: 7 (gene, family) pairs on 5 genes, 5 shared with `dbcan`; eggNOG alone: CBM1 on the AA9 LPMO, CBM14 on
the GH18 chitinase; `dbcan` alone: 7.

**Licences.** run_dbcan GPL-3.0. The dbCAN databases and CAZy state **no licence** (the dbCAN site: "All rights reserved.";
the dbCAN3 paper: "All the data are free available online"; CAZy: a copyright line and a citation request). Nothing forbids
the use (upstream's own `database` command downloads them for it); nothing grants redistribution: downloaded at setup only,
never redistributed, the fixture holds only run_dbcan's per-protein output, flagged for decision 13's review; decision card
**T338** asks the user to confirm (recommendation A: keep).

**CUPP.** An offline licensed standalone now exists (Zenodo records 23248690 and 23248714, CC BY 4.0, 2026-10-08): not
wired (a contract change and a change of decision 38's default list); decision card **T339** (recommendation A: an opt-in
annotator).

**Real install, as the prompt allowed** (7.4 GB < 30 GB; 530 GiB free after): the four files and the manifest are in the
main checkout's `third_party/dbcan/` (a new directory; nothing else touched), written by this branch's setup code, so the
user only needs `funsuite setup --tools dbcan` to create the named env (the databases are found complete and not
downloaded again). The env was built in scratch prefixes only (the committed spec rebuilt in 20 s; linux-64 and osx-64
dry-run solves pass).

**Not verified.** The named env `funsuite-dbcan` built by `funsuite setup`; a live Snakemake job and a live web job of BGC
Annotate with `dbcan` (unit tests of the wiring, `snakemake -n`, a render of the two changed pages); linux-64 and osx-64
runs (solves only).

## Reporting

The final report carries: the branch and the commit hash; what changed per file group; each `Verify` command and its result with counts (pre-existing failures named as such); the base-against-branch evidence this card asks for; what stayed unverified and why; the exact copy-pasteable commands to run and test the feature; the commit message as committed; and any open question of the card's spec that the work touched, with what was found.
