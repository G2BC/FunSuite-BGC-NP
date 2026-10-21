# T271 · Annotation: orthology, KEGG, COG, GO and EC with the latest eggNOG-mapper and eggNOG database

**Status:** done (t271-annotation-eggnog-mapper, this commit; eggNOG-mapper 3.0.0-beta6 + eggNOG 7 installed for real (data in the main checkout's third_party/eggnog, env in a scratch prefix) and run for real on NC_007199.1's 177 BGC proteins three times, offline, deterministic; unit tests on a trimmed real fixture; the named env funsuite-eggnog, a live Snakemake job and a live web job of the step not run; new decision card T337 on the search time)

**Feature:** BGC Annotate (Step 2)

BGC Annotate (Step 2), phase 2 · effort L · depends on: T265, T264 · spec: `docs/bgc_annotate.md` (written by T262) §3–5, §8–9

**Order.** After T265 and T264 (fixtures); independent of the other annotator cards.

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, the spec named above and the files listed under **Files**.

## Decided (the user, 2026-10-19)

- **31 (D2)** per-gene evidence under `results/{sample}/bgc_annotate/` plus a summary block per gene and per BGC in the consolidated report (`models.py` → `bgc.ts` → `docs/data_dictionary.md`).
- **33 (D4)** the latest eggNOG-mapper and eggNOG database (today v3 pre-release with eggNOG 7), pinned with checksums when the card runs.
- **38** levels E1–E5; approved role list; scope = consolidated-BGC genes, no flanks; default tool list approved; `gene`/`product` kept as identity labels.

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, the spec this card names (only the sections it cites) and the files listed under **Files**. Do **not** read the audit report, its journals, or other task files (except a dependency card this one names, and only the section it cites).
2. Budget: one task = one branch = one commit, in its own git worktree off the branch of the card it depends on; never touch the main checkout, `~/funsuite-demo/` (read-only), `third_party/` or port 8080. A card lists about ten files; if the work grows beyond that, stop, split the remainder into a new card under `docs/remediation/tasks/`, and commit what is done and green.
3. Rules that apply to every card: never reimplement a wrapped tool's algorithm; no downloads or configuration at run time (`funsuite setup` does all of it, `AGENTS.md` Mandatory Rule); a missing binary, package, weight or database is a loud pre-flight failure, never a silent fallback; an upstream value carries `method: upstream:<tool>@<version>`, any value not produced by an upstream tool carries `method: funsuite-heuristic:<name>` (T01) or is `null`; anything marked *unverified* is measured, never guessed (reproduce on the base build first); a data-contract change goes in `consolidation/models.py`, `web/src/types/bgc.ts`, `docs/data_dictionary.md` and `web/src/tests/dataIngestion.test.mjs` together, and results trees and web jobs written before decision 30 need not load (the user, 2026-10-19); a reader that meets one stops with a message saying it predates the five-step layout and must be re-run; a new tool is wired in the CLI, Snakemake (adapter and `ToolAdapterFactory`), the web runner, `setup_tools.py` (a `SetupStep`, a `TOOL_ENVS` entry, `KNOWN_TOOLS`) and the package `ToolRegistry`; every asset path goes through `tool_assets.tool_asset_root` (decision 23); `ruff check src workflow tests` stays at 0 findings; the running frontend never shows mock data.
4. Every task ends with: its `Verify` commands run and their output reported honestly; the docs the card names updated (`AGENTS.md` documentation rule); the Conventional-Commits message printed (commit only when asked); the card's `**Status:**` line set in this file (never edit `docs/remediation/README.md`: it is an index and the decisions, see its "How the board works").

## Why this card exists (state on 2026-10-19, base `f1f9320`)

Decision 33: the latest eggNOG-mapper and database. On 2026-10-19 that is eggNOG-mapper v3 (pre-release; the public portal shows `v3.0.0-beta6`, eggNOG 7 built 2026-01-14). Upstream's README says v3 "has not been officially released" and points production users to `eggnog-mapper==2.1.15` (eggNOG 5); v3 works only with eggNOG 7; users have reported HTTP 404 from the v7 database downloader (issue #604). v3 transfers only manually curated terms and uses a per-query taxonomic ceiling (`--tax_scope auto`).

## Task card

**T271 · Wrap the latest eggNOG-mapper v3 with eggNOG 7, pinned and verified at setup** — L · spec `docs/bgc_annotate.md` (written by T262) §3–5, §8–9 —

Files: `workflow/envs/eggnog.yaml` (new, pinned tag), `src/funsuite_bgc_np/bgc_annotate/eggnog.py` (new), `setup_envs.py`/`setup_tools.py` (env, `SetupStep("eggnog")` downloading the eggNOG 7 data with v3's own downloader into `third_party/eggnog`, sha256 recorded), `tool_assets.py` (`FUNSUITE_EGGNOG_DIR`), `workflow/scripts/adapters/eggnog.py` + `factory.py`, `src/funsuite_bgc_np/cli.py`, `tests/test_annotation_eggnog.py`, `docs/third_party_licenses.md` (AGPL-3.0), `CLAUDE.md`/`README.md` rows.

**Split.** (a) env, `funsuite setup` assets with pinned sha256, licence record and a standalone `funsuite <tool>` command (the T232 pattern); (b) the Step 2 annotator, adapter, factory entry and web runner (the T243 pattern).

Do:
0. Resolve the newest v3 tag on the day the card runs; pin it and the database build; record both in the Outcome. Every flag from the pinned `USAGE.md`/`--help`; no v2 flag assumed.
1. Measure: database size, setup time, the downloader's behaviour (the reported 404), runtime and memory on the four host samples' locus proteins.
2. Rows: orthologous groups per level (narrowest flagged primary), `kegg_ko`, `cog_category`, `go_term`, `ec_number` (source eggNOG); ignore its CAZy and Pfam columns (T272, T268 own them). Level E3.
3. If the pinned beta fails on the host samples, stop and ASK: keep v3 with a fix, or use 2.1.15 (decision 33 is the user's).

Verify:

```bash
python -m pytest -m "not integration" -q && ruff check src workflow tests
uvx snakefmt==2.0.3 --check workflow Snakefile && snakemake -n --configfile .tests/integration/config/config.yaml
npm --prefix web test && npm --prefix web run build
funsuite eggnog "$COPY/NC_007199.1" --log-dir "$(mktemp -d)"
```

Done when: eggNOG-mapper v3 with eggNOG 7 runs offline from setup-installed data with pinned versions, rows follow the spec, and the measurements are in the Outcome.

Commit: `feat(annotation): wrap the latest eggNOG-mapper v3 with eggNOG 7`

## Outcome

Built on `t270-annotation-characterized-references` (`bbb25e0`), 2026-10-20/21. Decision 33's stop point did **not** fire:
the pinned v3 beta and the eggNOG 7 download both worked on this host.

**Step 0, the release.** The newest tag of `eggnogdb/eggnog-mapper` on 2026-10-20 is `v3.0.0-beta6` (2026-08-13, commit
`b3757a6`, the head of `main`; the GitHub release is not flagged a pre-release, its notes call it a beta "For testing");
newest 2.x: `v2.1.15`. It targets eggNOG `7.0.0` (`__DB_VERSION__`), data release `emapper-3.0` on
`data.cgmlab.org/eggnog-mapper/emapper-3.0/data/`. Not on PyPI (2.1.13) or bioconda (2.1.15): `workflow/envs/eggnog.yaml`
(Python 3.12.15 + DIAMOND 2.1.24, the pair of upstream's own Apptainer image) and `eggnog.post-deploy.sh` (the tag's source
archive, sha256 `dd01913f...`, `--no-deps --no-build-isolation --require-hashes`, no Cython: upstream's documented
byte-identical pure-Python codec). Every flag passed was checked in the installed `emapper.py --help` (an integration test).

**The 404** of issue #604 came from an earlier beta's downloader (`downloads.eggnogdb.org/emapper/emapperdb-7.0.0/`);
beta6's downloader reads `data.cgmlab.org`, which serves every file; its `manifest.json` answers 404, which beta6 handles by
warning "downloads will NOT be checksum-verified", so FunSuite pins every file's size and sha256 itself (from the files of
2026-10-20). **One upstream packaging bug, worked around without touching upstream's code**: the pip-installed
`download_eggnog_data.py` sets its default data directory (`site-packages/data`) before reading `--data_dir` and stops when it
does not exist; `eggnog.post-deploy.sh` creates that empty directory (as upstream's source checkout has it).

**What was built.** `src/funsuite_bgc_np/eggnog.py`: helper env (`FUNSUITE_EGGNOG_ENV`), the setup tool `eggnog` (upstream's
downloader into `FUNSUITE_EGGNOG_DIR`, default `third_party/eggnog`; every file checked; NCBI's COG 2024 `cog-24.def.tab` /
`cog-24.fun.tab` into `ncbi_cog/`, NCBI's md5 + a pinned sha256; `funsuite_eggnog_manifest.json` last), the pre-flight
(env, package 3.0.0b6, DIAMOND 2.1.24, manifest pins, every file's size), the run (`emapper.py -m diamond --itype proteins`,
upstream's defaults written out as `TOOL_DEFAULTS["eggnog_mapper"]`, a `FIXED_SECTIONS` constant, with DIAMOND's own block
size 2 / 4 index chunks so a run does not depend on host memory) and the readers. `src/funsuite_bgc_np/bgc_annotate/eggnog.py`:
the default annotator `eggnog_mapper` (2,000 proteins a chunk, every CPU), rows `orthology_og`, `kegg_ko`, `cog_category`,
`go_term`, `ec_number`, `pathway` (all already in the vocabulary: no contract change), E3, `orthology_transfer`, the seed
alignment as their evidence; CAZy and Pfam left to T272 and T268; the standalone `funsuite eggnog` (sample or `--fasta`),
adapter `eggnog`, `timeouts.eggnog`; wired like T270 (registration, default lists, configs, CLI help, web job record
`metadata.parameters.bgc_annotate.eggnog_mapper`, launcher and About texts).

**Measured findings that changed the design** (spec §18.5): eggNOG-mapper's own order of `eggNOG_OGs` is not broadest to
deepest for multi-family proteins (FsqD, GliG), so the narrowest group is read from eggNOG's own taxonomy
(`eggnog.taxa.db` lineage depth), every group at the deepest level flagged `primary`; and eggNOG 7's `COG_category` is
either `S` (3,056,542 of 3,182,553 groups) or a COG accession (126,011), never another letter, so a COG accession's
categories come from NCBI's COG 2024 definition of that COG. Group names carry an undocumented trailing `!` / `*` (kept as
`mark`) and a second form `<cluster>|<subfamily>@<taxid>`.

**Measured** (details in spec §18.9): download 46.43 GB in 66 min (43 GiB installed), setup's checks 20 s; on NC_007199.1
(177 proteins): 2,220 s at 10 CPUs, 6.1 GB peak (DIAMOND), 2,257 rows on 172 genes (KO 100 genes, COG 167, EC 65, GO 99,
pathway 64; 4 dropped, 1 without seed); three real runs (10, 5 and 5 CPUs; annotator and `funsuite eggnog`) gave identical
eggNOG-mapper data lines, and the fixture's ten proteins searched alone (the integration test, 59 min at 4 CPUs) the same
rows as in the 177-protein chunk; cached re-run 0.9 s, same bytes; the eight default annotators from their caches 7.2 s, the other
seven tables byte-identical to T270's; offline (`sandbox-exec` denying network and writes to the data directory, whose
mtimes did not change). Gliotoxin: all 12 gli genes named and given gli-specific KOs, 10 of 12 a gliotoxin/mycotoxin GO
term; fumiquinazoline fmqA-D K23665-K23668; questionable transfers recorded (GliM "glutathione transferase activity", GliA
EC 6.3.5.3, animal GO terms on AFUA_6G09770, 16 numeric `Preferred_name`).

**Licences**: eggNOG-mapper AGPL-3.0 (its `setup.cfg` and a code string disagree: GPLv3, GPL v2); eggNOG 7 data **state no
licence** anywhere upstream (eggNOG 5 was CC BY-NC 4.0; eggNOG 7 integrates KEGG cross-references): downloaded at setup,
never redistributed, flagged for decision 13's review; NCBI COG and Taxonomy unrestricted; GO CC BY 4.0. KEGG's legal page
(2024-10-01) lets academic users use the website freely and asks licences of service providers and non-academic users; it
says nothing of identifier lists, so whether T279 may commit its primary-metabolism KO list stays T279's (P4).

**Real install, as the prompt allowed** (46 GB < 150 GB; 536 GiB free after): the data and NCBI's tables were installed for
real in the main checkout's `third_party/eggnog/` (a new directory; nothing else touched) with this branch's setup code,
manifest included, so the user only needs `funsuite setup --tools eggnog` to create the named env (the data is found
complete and not downloaded again). The env was built in a scratch prefix only.

**Not verified.** The named env `funsuite-eggnog` built by `funsuite setup` (the same spec and script were built in a scratch
prefix), a live Snakemake job and a live web job of BGC Annotate with `eggnog_mapper` (unit tests of the wiring,
`snakemake -n`), linux-64 and osx-64 solves of the env, and Cython-accelerated eggNOG-mapper (left out by design).

**New card.** T337 (decision: the eggNOG search costs ~37 min per sample at 10 CPUs on the default path; keep upstream's
sensitive iterative search or measure a faster mode on the gold set).

## Reporting

The final report carries: the branch and the commit hash; what changed per file group; each `Verify` command and its result with counts (pre-existing failures named as such); the base-against-branch evidence this card asks for; what stayed unverified and why; the exact copy-pasteable commands to run and test the feature; the commit message as committed; and any open question of the card's spec that the work touched, with what was found.
