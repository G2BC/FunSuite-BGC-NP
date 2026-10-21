# T258 · antiSMASH: all 13 analysis toggles, relaxed strictness, CASSIS with the shared MEME

**Status:** done (t258-antismash-13-toggles-relaxed-cassis-shared-meme, this commit; profile `full` (13 toggles, `--hmmdetection-strictness relaxed`, `--executable-paths` MEME 4.11.2) is the default of the CLI, Snakemake and the web, the older profiles stay; flags checked against the locked `antismash --help-showall`; real antiSMASH 8.0.4 run of both profiles on NC_007199.1 then Steps 1, 3-5 on each: 6/6 regions, 9/9 BGCs, none lost, 3 regions widened by CASSIS, routes/classes/structures/bioactivity unchanged (accepted in advance, decision 39); unit 4197 passed, web 993 passed; unverified: the other host samples, a Snakemake and a web run of the 13 toggles, Linux, the named funsuite-meme (still 4.12.0 here) after `funsuite setup --tools antismash`)

**Feature:** Step 1: one run per tool

Step 1: one run per tool, phase 2 · effort L · depends on: T257 · spec: `docs/bgc_mining.md` (was `docs/step_01_bgc_mining.md`) and decisions 32, 34, 35

**Order.** After T257; T259 and T260 follow. Region borders change here, so Steps 3–5 baselines are re-taken in this card.

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, the spec named above and the files listed under **Files**.

## Decided (the user, 2026-10-19)

- **35 (D6)** antiSMASH runs all 13 analysis toggles of 8.0.4 with `--hmmdetection-strictness relaxed` (old profiles stay selectable); CASSIS runs once per anchor gene (antiSMASH `--cassis` for antiSMASH core genes, `cassis.pl` only for other anchors; standalone CASSIS opt-in); SMIPS runs once; one MEME Suite (4.11.2).
- **Answer of 2026-10-19 (decision 39).** Step 4 below is answered in advance: differences that come from the 13 toggles, CASSIS widening a region or the shared MEME 4.11.2 are accepted; list them in the Outcome and stop only if a region or a BGC is lost.

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, the spec this card names (only the sections it cites) and the files listed under **Files**. Do **not** read the audit report, its journals, or other task files (except a dependency card this one names, and only the section it cites).
2. Budget: one task = one branch = one commit, in its own git worktree off the branch of the card it depends on; never touch the main checkout, `~/funsuite-demo/` (read-only), `third_party/` or port 8080. A card lists about ten files; if the work grows beyond that, stop, split the remainder into a new card under `docs/remediation/tasks/`, and commit what is done and green.
3. Rules that apply to every card: never reimplement a wrapped tool's algorithm; no downloads or configuration at run time (`funsuite setup` does all of it, `AGENTS.md` Mandatory Rule); a missing binary, package, weight or database is a loud pre-flight failure, never a silent fallback; an upstream value carries `method: upstream:<tool>@<version>`, any value not produced by an upstream tool carries `method: funsuite-heuristic:<name>` (T01) or is `null`; anything marked *unverified* is measured, never guessed (reproduce on the base build first); a data-contract change goes in `consolidation/models.py`, `web/src/types/bgc.ts`, `docs/data_dictionary.md` and `web/src/tests/dataIngestion.test.mjs` together, and results trees and web jobs written before decision 30 need not load (the user, 2026-10-19); a reader that meets one stops with a message saying it predates the five-step layout and must be re-run; a new tool is wired in the CLI, Snakemake (adapter and `ToolAdapterFactory`), the web runner, `setup_tools.py` (a `SetupStep`, a `TOOL_ENVS` entry, `KNOWN_TOOLS`) and the package `ToolRegistry`; every asset path goes through `tool_assets.tool_asset_root` (decision 23); `ruff check src workflow tests` stays at 0 findings; the running frontend never shows mock data.
4. Every task ends with: its `Verify` commands run and their output reported honestly; the docs the card names updated (`AGENTS.md` documentation rule); the Conventional-Commits message printed (commit only when asked); the card's `**Status:**` line set in this file (never edit `docs/remediation/README.md`: it is an index and the decisions, see its "How the board works").

## Why this card exists (state on 2026-10-19, base `f1f9320`)

`mining.py` builds the antiSMASH command from profile `comprehensive` (default): `--clusterhmmer` *or* `--fullhmmer`, `--asf`, `--cb-knownclusters`, `--cb-subclusters`, `--cb-general`, `--pfam2go`, `--smcog-trees`, `--tigrfam`, `--cc-mibig` (L482–585). antiSMASH 8.0.4 has 13 analysis toggles (source: `cc-mibig`, `cb-general`, `cb-knownclusters`, `cb-subclusters`, `asf`, `cassis`, `pfam2go`, `smcog-trees`, `tfbs`, `clusterhmmer`, `fullhmmer`, `rre`, `tigrfam`); the missing ones are `--cassis`, `--rre`, `--tfbs` (and having both HMMer modes). Strictness is not passed (antiSMASH's default is `relaxed`). `funsuite setup --check-only` and the pre-flight never run `antismash --check-prereqs` (CLAUDE.md, it can rebuild derived files). antiSMASH accepts `--executable-paths` (`antismash/config/args.py` L608).

## Task card

**T258 · Run antiSMASH with all 13 toggles and explicit relaxed strictness; take MEME from the shared env** — L · spec `docs/bgc_mining.md` (was `docs/step_01_bgc_mining.md`) and decisions 32, 34, 35 —

Files: `src/funsuite_bgc_np/mining.py` (new profile `full`, the default: all 13 toggles, `--hmmdetection-strictness relaxed`, `--executable-paths meme=<FUNSUITE_MEME_DIR>/meme,fimo=<…>/fimo`), `src/funsuite_bgc_np/defaults.py` (`TOOL_DEFAULTS["antismash"]["annotation_profile"] = "full"`), `src/funsuite_bgc_np/cli.py`, `config/config.yaml`, `workflow/scripts/adapters/antismash.py`, `setup_tools.py` (`antismash --check-prereqs` with the full option set once at setup, as `mining.setup_antismash` already does), `tests/test_mining.py`, `docs/bgc_mining.md`, `docs/data_dictionary.md` (`metadata.parameters`).

Do:
0. Check T257 merged.
1. Verify every flag against the locked `antismash --help-showall`; check that `--clusterhmmer` and `--fullhmmer` are accepted together (if not, keep `--fullhmmer` and record why).
2. `--profile comprehensive|standard|minimal` stay selectable; `full` is the default for the CLI, Snakemake and the web (decision 21: the web runs the documented default and records it).
3. Regression on the four host samples, base (`comprehensive`) against branch (`full`): regions and borders per record, protoclusters, CASSIS subregions, per-CDS results of the modules both runs have, runtime and peak memory, disk. Then Steps 3–5 on both: count of BGCs, structure routes, classes, bioactivity rows; list every change with its cause (CASSIS-widened borders, relaxed vs previous strictness if any).
4. ASK the user to accept the differences before merging; record the answer here.

Verify:

```bash
python -m pytest -m "not integration" -q && ruff check src workflow tests
uvx snakefmt==2.0.3 --check workflow Snakefile && snakemake -n --configfile .tests/integration/config/config.yaml
npm --prefix web test && npm --prefix web run build
funsuite antismash "$COPY/NC_007199.1" --log-dir "$(mktemp -d)"   # the run log shows the 13 toggles and --hmmdetection-strictness relaxed
```

Done when: antiSMASH runs with all 13 toggles, relaxed strictness and the shared MEME on all three execution paths, the regression report is in the Outcome and the user accepted its differences.

Commit: `feat(antismash): run all 13 analysis toggles with relaxed strictness and the shared MEME`

## Outcome

**Step 0.** T257 (`f6bf775`) is the commit below this branch (decision 39).

**Step 1, the flags.** Every option was checked against `antismash --help-showall` of the locked 8.0.4 in
`funsuite-antismash`: the 13 toggles `--cb-general --cb-subclusters --cb-knownclusters --cc-mibig --asf
--clusterhmmer --fullhmmer --tigrfam --pfam2go --rre --smcog-trees --tfbs --cassis`, `--hmmdetection-strictness
{strict,relaxed,loose}` (default relaxed) and `--executable-paths EXECUTABLE=PATH,...`. `--executable-paths` merges
into antiSMASH's default table (`AlternateExecutablesAction`, `get_executable_paths` in
`antismash/config/executables.py`: absolute paths must exist, `,` and `=` are separators); CASSIS's version check reads
`options.executables.meme|fimo`, and its `run_meme` / `run_fimo` start bare `meme` / `fimo`, which
`subprocessing.base.execute` swaps for the table's path (workers are forked, so they keep the config).
`--clusterhmmer` and `--fullhmmer` together: no check against the pair in the source, and the real run completed with
both (`cluster_hmmer` and `full_hmmer` in the JSON). `antismash --check-prereqs` with the full option set and MEME
4.11.2 answers "All prerequisites satisfied" on the user's database tree, run under `sandbox-exec` with writes to
`third_party/` denied (no toggle needs a database that is not there); with the named 4.12.0 env: "Incompatible MEME
version, expected 4.11.2 but found 4.12.0".

**What changed.**
- `mining.py`: `ANTISMASH_ANALYSIS_TOGGLES`, `ANTISMASH_PROFILES` (`full`, `comprehensive`, `standard`, `minimal`),
  `ANTISMASH_HMMDETECTION_STRICTNESS`; `antismash_profile` (unknown profile = `ValueError`), `antismash_profile_flags`
  (one place that turns a profile and the switches into options; the switches subtract from `full` too, `--fullhmmer`
  is a no-op there; every profile ends with `--hmmdetection-strictness relaxed`), `antismash_runs_cassis`,
  `antismash_meme_binaries` / `antismash_meme_problems` (T257's `find_meme_binaries`, `meme_suite_versions`,
  `meme_suite_version_problems`, plus a refusal of a path holding `,` or `=`), `antismash_executable_paths`,
  `antismash_check_prereqs_options` (setup's `--check-prereqs` runs `--taxon fungi` + the default run's options + the
  MEME paths; a MEME FunSuite refuses is left out of the call, with `--cassis`, so it never triggers the database
  downloader). `run_antismash` builds its command from them before antiSMASH starts; `prepare_antismash(...,
  annotation_profile)` and `AntiSMASHTool.check_dependencies` verify MEME for a CASSIS profile and log its versions.
- **A bug found by the first live run:** antiSMASH's CASSIS calls `os.setpgid(0, 0)` in `parallel_execute`, which a
  session leader may not do; every FunSuite command starts with `start_new_session=True`, so the first `full` run died
  with `PermissionError: [Errno 1] Operation not permitted` when CASSIS started MEME. `reporting.process_group_options`
  + `new_session=False` on `run_process` / `run_command` start antiSMASH as the leader of its own process group inside
  the session (`process_group=0`; `preexec_fn=os.setpgrp` before Python 3.11); a time limit or a stop still kills the
  whole group (tests with a real subprocess for both paths). Every other tool keeps its own session.
- `defaults.py` (`annotation_profile: "full"`), `config/config.yaml`, `cli.py` (choices from `ANTISMASH_PROFILES`, the
  profile passed to `ensure_tool_ready` and `prepare_antismash` in `antismash` and `bgc-mining`, help texts),
  `setup_tools.py` (`check_tool_health(..., annotation_profile=)`, `ensure_tool_ready(..., annotation_profile=)`,
  `preflight_check_tools(..., antismash_annotation_profile=)`; the MEME check records `binaries` and `versions`, so
  `--check-only` prints `✓ antismash: ready (meme 4.11.2, fimo 4.11.2)`; `SetupStep("antismash", helpers=("antismash",
  "meme"))`), `workflow/Snakefile` (the gate passes `antismash.annotation_profile`), `server/pipeline_runner.py`
  (`metadata.parameters.bgc_mining.antismash` gains `analysis_toggles` and `hmmdetection_strictness`, read from
  `antismash_profile_flags`). The adapter needed no change (it passes the profile only when set).
- Tests (`test_mining`, `test_tools`, `test_setup`, `test_reporting`, `test_pipeline_runner`,
  `test_workflow_patterns`): the profile oracle written out from `--help-showall`, the older profiles unchanged, the
  switches, the command with `--executable-paths`, no MEME for the older profiles, refusals (no MEME, MEME 4.12.0, an
  unknown profile, a path with `,`/`=`), the health check per profile, the gate and `preflight_check_tools` passing the
  profile, setup's `--check-prereqs` options (MEME usable or not), the process group, the web record.
- Docs: `docs/bgc_mining.md` (new section "antiSMASH: the `full` profile" with the measurements below; CLI reference),
  `docs/data_dictionary.md` §1.C, `README.md` (profiles, readiness row, env table), `config/README.md`, `CLAUDE.md`,
  `docs/third_party_licenses.md`.

**Step 3, regression (decision 39: differences from the 13 toggles, CASSIS widening and MEME 4.11.2 accepted; stop
only on a lost region or BGC). One sample tonight, as asked:** Af293 chromosome 6 (`NC_007199.1`), antiSMASH 8.0.4 of
`funsuite-antismash`, the user's database tree, `--cpus 4`, base code (`f6bf775`, `comprehensive`) against this
branch (`full`, MEME 4.11.2 from T257's scratch build `T257/env-meme-4112-osx64`), then `funsuite consolidate`
(MIBiG DIAMOND + BiG-SCAPE, no CoreFinder), `chemical-structure` (in `funsuite-raichu`), `chemical-classification
--skip-classyfire` and `bioactivity-properties` (in `funsuite-admet-ai`) on each tree, both trees with the same f-BGM,
FunBGCeX and icsbgc outputs (the 2026-09-30 demo's), `FUNSUITE_BGC_MAC_MAP_ESM_MB=4000` in both. The host was shared
with T255/T256's InterProScan runs; the base downstream ran (nice'd) during the first 11 minutes of the `full` run.

- antiSMASH regions: **6 and 6**, same products, protoclusters (category, product, extents, cores) and candidate
  clusters. CASSIS widens three to the left: region 1 (terpene, anchor `AFUA_6G00460`) 102,859-133,698 →
  75,194-133,698 (+16 CDS); region 3 (NRPS-like, `AFUA_6G08560`) 1,993,279-2,056,507 → 1,971,541-2,056,507 (+7 CDS);
  region 4 (NRPS + terpene, gliotoxin locus, `AFUA_6G09610`) 2,309,538-2,410,042 → 2,273,973-2,410,042 (+5 CDS).
  Regions 2, 5, 6 keep their borders (their CASSIS predictions lie inside).
- Per CDS (region GenBanks): no CDS lost; every base CDS keeps `gene_kind`, `sec_met_domain`, `NRPS_PKS`; 6 core
  genes (`AFUA_6G03480`, `AFUA_6G08560`, `AFUA_6G09610`, `AFUA_6G09660`, `AFUA_6G12050`, `AFUA_6G12080`) list the
  same `gene_functions` entries in another order (same set, checked). New features: `subregion` (11 CASSIS predictions
  in the JSON, 10 shown per area after antiSMASH's containment filter), `promoter` (19-29 per region),
  `misc_feature` (TFBS finder: 17-66 per region, notes such as "TFBS match to CatR, H2O2-responsive repressor":
  antiSMASH's TFBS finder carries bacterial regulator PWMs, so on a fungus these hits are of doubtful meaning; for
  T267, which harvests them), and twice the `PFAM_domain` features (`--fullhmmer` beside `--clusterhmmer`). New JSON
  modules: `antismash.detection.cassis`, `detection.full_hmmer`, `modules.rrefinder` (no RiPP region here, nothing
  scanned), `modules.tfbs_finder`. Strictness: same detection (the explicit `relaxed` is antiSMASH's default).
- Cost: `comprehensive` 172 s, 5.27 GB peak (process tree, sampled every 2 s), 53 MB; `full` 4,365 s (73 min),
  5.83 GB peak, 77 MB. antiSMASH's own timings: CASSIS 3,989 s for 10 anchor genes (~6.6 min each, 4 CPUs, MEME under
  Rosetta 2), `full_hmmer` 204 s, the rest as before (ClusterBlast 69-75 s, `cluster_hmmer` 30-32 s).
- Consolidation: **9 and 9 BGCs**, same ids, consensus classes, tiers and GCFs (`FAM_00001`, `FAM_00002`), same
  MIBiG top hits, same tool runs (antiSMASH 6, f-BGM 3, FunBGCeX 10, icsbgc 0). `BGC_001` (13 → 28 genes),
  `BGC_006` (21 → 27) and `BGC_007` (32 → 37) take the widened antiSMASH start.
- Chemical Structure: same routes for all 9 (1 `A_ASSEMBLE`, 3 `A_PARTIAL`, 4 `B_CLASS`, 1 `REVIEW`), same status,
  SMILES (BGC_008's cyclic tetrapeptide), monomers, A-domain and core counts, route reasons, hints, analog hits,
  BGC-MAP score and alternatives.
- Chemical Classification: same BGC-MAC call, rule-based, MIBiG and NP-Classifier classes for all 9; only BGC-MAC's
  probabilities of the three widened BGCs change (BGC_001 Terpene 0.318 → 0.114, Polyketide 0.042 → 0.127, call
  `Other` both; BGC_006 Other 0.652 → 0.773; BGC_007 NRP 0.940 → 0.925); the unwidened BGCs' probabilities are
  identical, so BGC-MAC is deterministic here and the change comes from the wider gene sets. ClassyFire not run
  (`--skip-classyfire` in both: an external service).
- Bioactivity & Properties: the same 9 rows and values (1 scored structure, BGC_008).
- Downstream cost, base / branch: consolidate 14 / 16 s, Chemical Structure 154 / 156 s (9.6 / 6.7 GB), Chemical
  Classification 495 / 602 s (8.8 / 7.1 GB; more proteins), Bioactivity 8 / 6 s.

**Step 4, the user's acceptance.** Answered in advance (decision 39): no region and no BGC was lost, so the
differences above (three regions widened by CASSIS and what follows from it, the new annotation features and modules,
the cost) are accepted. Not measured tonight: the other host samples (the whole Af293 genome, the demo's
NC_007198.1, the main checkout's real samples) — a later measurement; on a whole genome with ~70 core genes CASSIS alone would be
of the order of hours at 4 CPUs (`timeouts.antismash` is 48 h; the rule's `time_min: 240` is a scheduler hint only).

**For T259 (the JSON shape of antiSMASH's CASSIS subregions, observed in 8.0.4):**
- `records[i].modules["antismash.detection.cassis"]` = `{"record_id", "subregions": [...], "promoters": [...],
  "max_percentage": 14.0, "max_gap_length": 2}` (`CassisResults.to_json`). Each subregion is antiSMASH's
  `feature_to_json` of a `SubRegion`: `{"location": "[<75193:>124652](+)", "type": "subregion", "qualifiers": {...}}`;
  the location is Biopython-style, **0-based start, end exclusive**, `<` / `>` partial markers, strand always `+`.
  Qualifiers (each a one-element list): `aStool` `["cassis"]`, `label` (the anchor locus tag), `gene_left`,
  `gene_right`, `genes` (count), `promoters`, `abundance`, `abundance_left`, `abundance_right`, `motif_left`,
  `motif_right` (`"+07_-10"`), `motif_score`, `motif_score_left`, `motif_score_right` (strings, `"2.0e+03"`),
  `promoter_left`, `promoter_right` (`"AFUA_6G08420+AFUA_6G08430"` for a bidirectional one), `contig_edge`
  (`"False"`), `note` ("best prediction (most abundant) for anchor gene AFUA_6G08560"), `subregion_number`.
  The module keeps every prediction (11 here: `AFUA_6G03480` has two, 748,326-753,617 and 748,326-761,190).
- `records[i].areas[j].subregions` = `[{"start": 2273972, "end": 2361541, "label": "AFUA_6G09610", "tool":
  "cassis"}, ...]`, 0-based start, after `filter_subregions` (contained predictions dropped: 10 here).
- `promoters` entries: `{"gene", "start", "end", "seq", "type"}` (`CombinedPromoter` for bidirectional ones); 955 on
  this chromosome. Region GenBanks carry the same as `subregion` features (`/aStool="cassis"`, ...) and `promoter`
  features.

**For T260 (antiSMASH's CASSIS against `cassis.pl` on the same anchors, NC_007199.1):** `AFUA_6G09610` →
`AFUA_6G09420`-`AFUA_6G09670` and `AFUA_6G12050` → `AFUA_6G12000`-`AFUA_6G12150` in both; `AFUA_6G03480` gives the
1-gene and the `…_to_AFUA_6G03510` predictions in both, but `cassis.pl` reports `AFUA_6G03470_to_AFUA_6G03510` where
antiSMASH has `AFUA_6G03480`-`AFUA_6G03510`; `AFUA_6G09660` → `AFUA_6G09560`-`AFUA_6G09710` in antiSMASH against
`AFUA_6G09630_to_AFUA_6G09785` from `cassis.pl` (T257's run). The two implementations do not always agree.

**Deployment.** The named `funsuite-meme` on this host is still 4.12.0 (protocol: not rebuilt). After the merge,
`funsuite setup --tools antismash` (or `--tools cassis`) rebuilds it at 4.11.2 (T257); until then the default
profile's pre-flight refuses antiSMASH ("is MEME 4.12.0, but CASSIS runs with MEME 4.11.2 exactly", measured with
`funsuite setup --check-only --tools antismash`), and `--annotation-profile comprehensive` runs as before.

**Verify.** `ruff check src workflow tests`: all checks passed. `python -m pytest -m "not integration" -q`: 4197
passed, 64 deselected (base had no known failure). `uvx snakefmt==2.0.3 --check workflow Snakefile`: 8 files
unchanged. `snakemake -n --configfile .tests/integration/config/config.yaml`: dry run passes. `npm --prefix web test`:
1011 tests, 993 passed, 18 skipped, 0 failed; `npm --prefix web run build`: built. `funsuite antismash` (the card's
run): the run log shows the 13 toggles, `--hmmdetection-strictness relaxed` and `--executable-paths`
(`Profile: full (13 of 13 analysis toggles, --hmmdetection-strictness relaxed)`). Not run: a Snakemake run and a web
job with the 13 toggles (same `funsuite antismash` command and the same `run_antismash`), a native Linux host.

## Reporting

The final report carries: the branch and the commit hash; what changed per file group; each `Verify` command and its result with counts (pre-existing failures named as such); the base-against-branch evidence this card asks for; what stayed unverified and why; the exact copy-pasteable commands to run and test the feature; the commit message as committed; and any open question of the card's spec that the work touched, with what was found.
