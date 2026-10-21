# T316 · InterProScan genome-wide run: the deep-learning members by default? (decision card)

**Status:** done 2026-10-20 (decision 41 built: InterProScan and SMIPS run on the consolidated BGCs' proteins inside BGC Annotate's `interproscan_ingest`; measured on Af293 chromosome 6, 177 BGC proteins in 82 min; new decision card T332)

**Feature:** Step 1: one run per tool

Step 1: one run per tool · effort S once decided (M for option C) · depends on: T256 (stacked below) · decisions 32, 38, 39, 40

**Order.** Before T275 (localization ingests SignalP 6 and DeepTMHMM2 from the run) and before the default pipeline is run on whole genomes.

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, `docs/bgc_mining.md` section 2.1.2 and the files listed under **Files**.

## Decided (the user, 2026-10-20, decision 41)

- "InterProScan must be run only on BGC proteins (from all BGC mining tools)." Neither option A, B nor C of this card: no genome-wide run at all. One run, every installed member (deep-learning ones included), GO terms and pathways, over the proteins of the consolidated BGCs (BGC Annotate's scope).
- Where: inside BGC Annotate (Step 2), as its first annotator, through the runner's per-key cache and chunks, so only new proteins are scanned on a re-run and Chemical Structure (which runs beside Step 2) is not delayed. Amends decision 32.
- SMIPS reads that BGC-protein run: it leaves BGC Mining's tool list and its anchor calls on BGC genes become BGC Annotate evidence (`miner_core_call`); it adds no SMIPS-only BGC to consolidation any more. Standalone CASSIS can no longer take SMIPS anchors in Step 1: `cassis.anchors_from_smips` goes back to `false` (T260 had set it true), standalone CASSIS stays opt-in with explicit anchors.

## Task card (decided)

Rewrite what T256 built so that the run is BGC Annotate's: the `interproscan` tool and rule leave BGC Mining (CLI `funsuite bgc-mining`, Snakemake `bgc_mining.smk`, web job's first card, launcher defaults); `run_interproscan` takes the BGC proteins from the runner's scope (sequence keys), with the same member set, Nextflow config (`--network none`, executor memory), record and pre-flight (container engine); `interproscan_ingest` (T268) and `localization` (T275) read the Step 2 run instead of BGC Mining's (their row output must stay byte-identical on the same proteins); SMIPS runs on the BGC-protein run inside Step 2 (it reads only its five members' rows, as now) and its rows stay `miner_core_call`; `cassis.anchors_from_smips` default false and the parse-time checks follow; `funsuite interproscan` stays as a standalone command on a given proteome. Docs: decision 41 in `docs/bgc_mining.md` §2.1.2 (what moved and why), `docs/bgc_annotate.md` (§8, §12, §14), data dictionary §0d / §1.C, README, `config/README.md`, CLAUDE.md. Effort L; split into a reserved card if needed.

Verify: unit tier, `snakemake -n` (the `interproscan` job is gone from BGC Mining; BGC Annotate takes no InterProScan input), a real `funsuite bgc-annotate` on the T269 tree measuring the run's time on its 177 BGC proteins with every member (T256 took ~8 h for 1,248 proteins genome-wide), SMIPS's anchors on BGC genes against T256's genome-wide SMIPS anchors that fall in BGCs, and the web launcher render.

## Why this card exists

Decision 32 (as amended by 39 and 40) puts every member of InterProScan 6.0.3.0 the install holds in the one genome-wide run
of BGC Mining, the deep-learning ones included: DeepTMHMM2 and TMbed (free) and SignalP 6 `fast` (the user's licensed copy).
T256 implemented it as decided (`funsuite interproscan`, the `interproscan` rule, the first tool of a web job) and measured
it on Af293 chromosome 6 (NC_007199.1, 1,248 proteins, 629,053 residues) on the author's host (macOS/arm64, Docker Desktop
VM of 8.3 GB and 10 CPUs, member images linux/amd64 under emulation, `--cpus 4`):

| Member | Task time | Peak memory of one task |
| --- | ---: | ---: |
| TMbed | 181 min | 7.7 GB |
| DeepTMHMM2 | 132 min | 7.4 GB |
| SignalP 6 fast | 18 min | 3.2 GB |
| CATH (FunFam 67 min, Gene3D 28 min) | 96 min | 0.1 GB |
| PANTHER | 20 min | 0.4 GB |
| the 15 other members, input and output steps | 40 min together | up to 1.5 GB |
| **Total** (exit status 0, 133 tasks) | **488 min, wall about 8.0 h** | |

(`docs/bgc_mining.md` section 2.1.2 has the whole table; outputs: TSV 55 MB, JSON 384 MB.)

The deep-learning members are 331 min, 68 %, of the task time. The local executor runs one 8 GB task at a time on that VM
(`executor.memory` = the engine's memory, floored at 8 GB), so the run is about the sum of its tasks. Extrapolated by
residues to the nine genomes of `data/genomes/` (the run's cost follows the sequence length):

| Genome | Proteins | Every member | Without the deep-learning members |
| --- | ---: | ---: | ---: |
| NC_007199.1 (measured) | 1,248 | 8 h | 3 h |
| NC_007194.1 | 1,642 | 11 h | 3 h |
| GCA_014839625.1 | 8,173 | 54 h | 18 h |
| GCA_001641265.1 | 9,405 | 53 h | 17 h |
| GCF_000002655.1 (Af293) | 9,823 | 62 h | 20 h |
| GCF_000219625.1 | 10,941 | 61 h | 20 h |
| Redulis_NMJ514 | 13,078 | 71 h | 23 h |
| GCF_000585535.1 | 13,421 | 80 h | 26 h |
| Palbidus_MPD161 | 13,836 | 80 h | 26 h |
| **The nine** | | **480 h (20 days)** | **156 h (6.5 days)** |

So the default pipeline on a typical fungal genome (8,000-14,000 proteins) spends two to three and a half days on this host in InterProScan
alone, almost all of it in the deep-learning members, before antiSMASH and the rest of BGC Mining start (the run comes
first, decision 32). T256 kept the decided default and added `--skip-deep-learning` (`funsuite interproscan`,
`funsuite bgc-mining --interproscan-skip-deep-learning`, `interproscan.skip_deep_learning: true`); the web launcher has no
switch (decision 21), so a web job always runs them.

What uses the deep-learning members: only BGC Annotate's localization card (T275: signal peptide and topology as E3 hints,
never a role) and only for the genes of consolidated BGCs (decision 38: the scope is the BGC genes, no flanks), a few
hundred proteins per genome. SMIPS reads none of them (its five members are HMM-based). Running them genome-wide spends
almost all the time on proteins no step reads.

## Options

- **A. Keep decision 32 as is.** Every member genome-wide by default; `--skip-deep-learning` stays the documented way out.
  A default run costs two to three and a half days per genome here (less on a Linux host with native amd64 and more cores; a GPU is not
  used: FunSuite never passes `--use-gpu`).
- **B. Deep-learning members opt-in.** The default genome-wide run leaves DeepTMHMM2, TMbed and SignalP 6 out (the record
  says so); `--with-deep-learning` / `interproscan.deep_learning: true` / a launcher box (like PARAS and CHAMOIS, off by
  default) adds them. T275 then has no signal-peptide or topology evidence unless asked.
- **C. Deep-learning members on the BGC proteins only (recommended).** The genome-wide run keeps the HMM-based members
  (SMIPS, BGC Annotate's domains, GO terms and pathways need them genome-wide or on BGC genes), and a second, small
  InterProScan run of DeepTMHMM2, TMbed and SignalP 6 covers the proteins of the consolidated BGCs (BGC Annotate's scope:
  hundreds of proteins, minutes). It needs decision 32 amended ("Step 2 never runs InterProScan" would no longer hold) or
  the second run placed at the end of BGC Mining, after consolidation (still Step 1, still "InterProScan run in Step 1").
  T275 keeps its evidence for every gene it annotates.

Recommendation: **C**, run at the end of BGC Mining on the consolidated BGCs' proteins (one more Nextflow run, same install,
same record format), with B as the fallback if a second run is not wanted. Either way the deep-learning members stop
dominating every default run.

## Task card (once decided)

Files: `src/funsuite_bgc_np/interproscan.py` (`run_applications`, the run's scope), `src/funsuite_bgc_np/cli.py`,
`config/config.yaml` + `config/README.md` (`interproscan:`), `workflow/rules/bgc_mining.smk` (option C: a rule after
`bgc_consolidation`), `src/funsuite_bgc_np/server/pipeline_runner.py` and `web/src/pages/HomePage.tsx` (option B: the box),
`tests/test_interproscan.py`, `docs/bgc_mining.md` section 2.1.2, `docs/data_dictionary.md` section 0d.

Verify: the unit tier, the integration dry run, and one run of the decided default on NC_007199.1 with the time recorded.

## Outcome

Done on branch `t316-interproscan-on-bgc-proteins-in-bgc-annotate` (off `t276-annotation-transcription-factors` 51f2155).

**What changed.**

- **InterProScan runs in BGC Annotate, on the BGC proteins only.** `interproscan_ingest` (`bgc_annotate/interproscan_ingest.py`)
  now runs InterProScan 6.0.3.0 with every installed member (deep-learning ones included; SignalP 6 when the user's copy is
  installed), GO terms and pathways, on each runner chunk of the scope's proteins (one FASTA record per locus tag of each
  sequence key), through `interproscan.run_interproscan_on_proteins` (the one run function, which `funsuite interproscan` also
  uses: same command, `--network none` Nextflow config, executor memory, record), then SMIPS on that chunk's run
  (`cassis.run_smips_on_interproscan_run`: the rows of its five members, `smips.pl`, no InterProScan started). Its rows are
  made from the chunk's JSON as before; SMIPS's anchor calls stay `miner_core_call` rows. Its cache key holds the install
  (release, commit, member data, image digests, licensed members), the members, the SMIPS commit and `INGEST_VERSION` 2;
  `required_tools` are `interproscan` (container engine included) and `smips`.
- **The handover (minimal design).** `Annotator.provides_run` / `reads_runs` and three `AnnotatorContext` fields (`step_dir`,
  `runs`, `chunk_dirs`). `interproscan_ingest` provides `interproscan`: its `finish` assembles the run of the scope in
  `bgc_annotate/interproscan/` from the chunks' raw directories (`assemble_run`: InterProScan's own result objects of the
  scope's keys, the chunks' TSV rows and proteins, a record in `funsuite interproscan`'s layout plus `scope`, `chunks`,
  `tasks_by_chunk`). `localization` and `transcription_factors` declare `reads_runs = ("interproscan",)` and read
  `AnnotatorContext.runs["interproscan"]` (`readable_run`: the same checks as before). The runner runs makers first (the
  vocabulary's order), removes the run directory before the maker starts and whenever it is not made in this step run, hands
  it over only when the maker finished, and reruns a maker's cached chunk whose raw directory is gone. `resolve_annotators`
  and `common.smk` refuse a reader without its maker.
- **BGC Mining loses InterProScan and SMIPS.** `base.STEP_TOOL_ORDER`, the registry (`InterProScanTool`, `SMIPSTool` gone),
  `funsuite bgc-mining --tools`, `mining.discover_bgcs`, the consolidation (no `SMIPSParser` in `ConsolidationEngine`, so no
  SMIPS-only BGC), the web job (no InterProScan/SMIPS cards, the TSV upload route gone, a request listing them refused with 400)
  and Snakemake (rules `interproscan` and `smips_mining` gone, `tools.bgc_mining` with either and the `interproscan:` /
  `smips:` sections refused at parse time). `cassis.anchors_from_smips` is `false` and `true` is refused; standalone CASSIS
  takes explicit anchors; `funsuite bgc-mining --cassis-anchors-from-smips` is gone (`funsuite cassis --anchors-from-smips`
  stays for a standalone `funsuite smips` run). T260's skip of antiSMASH-seeded anchors is unchanged. `funsuite interproscan`
  and `funsuite smips` stay standalone commands (their adapters stay, no rule uses them).
- **Pre-flight.** `required_tools_for_step("bgc_annotate")` lists `interproscan` and `smips` (CLI, the `onstart` gate, the web
  pre-flight); `GET /api/tools/availability` has `bgc_annotate` (`ready`, `errors`), and the launcher shows a BGC Annotate
  status section (no box: every job runs it) that blocks the start when the server cannot run it. The `bgc_annotate` rule
  declares no InterProScan input; its scheduling `time_min` is 1440.
- **Docs.** `docs/bgc_mining.md` §2.1.2 (what moved and why), `docs/bgc_annotate.md` §2, §8, §12 (items 1, 2, 4-8, the
  measurement in 12.8), §14, §15 (the `interproscan_run` family-count table now counts the BGC genes only; the question stays
  with T331), data dictionary §0d / §1.C / §8, README, `config/README.md`, `config/config.yaml`, CLAUDE.md,
  `docs/pipeline_five_steps.md`, `docs/data_management_plan.md`, `docs/third_party_licenses.md`, the three fixture READMEs.
- **Tests.** The InterProScan, localization and TF annotator tests run the real annotators, run function, SMIPS run, runner
  and assembly with `tests/annotation_interproscan_testkit.py` standing in for the Nextflow and `smips.pl` processes only
  (answering from the trimmed real runs); runner tests for the handover; workflow, server, CLI, setup and web tests for the
  removal. A pre-existing race in `test_bgc_annotate_runs_at_the_same_time_as_chemical_structure_and_reaches_the_dataset`
  (it read the running stages after the barrier; it failed 5 of 6 times on the base under load) now reads them in the
  barrier's action.

**Measured** (author's host, Docker Desktop amd64 emulation; T276's tree of `NC_007199.1`, 9 BGCs, 177 proteins, 92,348
residues; details in `docs/bgc_annotate.md` §12.8):

- InterProScan on the 177 BGC proteins, every member: one chunk, exit 0, **4,943 s (82 min)**, 61 tasks adding up to 83 min
  (TMbed 24, CATH 19, DeepTMHMM2 16, PANTHER 6 min; deep-learning members 52 %); largest task peak 7.75 GB (TMbed). T256's
  genome-wide run: about 8 h for 1,248 proteins.
- Whole `funsuite bgc-annotate`, five annotators, nothing cached: **5,292 s (88 min)**, exit 0 (DeepLoc 2.1 5.6 min).
- Cached re-run: **7.4 s, 0 InterProScan tasks, no `smips.pl`**, every evidence table, derived table and file of
  `bgc_annotate/interproscan/` byte-identical.
- Rows against T276's: `antismash_harvest`, `context_ingest`, `localization` (SignalP 6, DeepTMHMM2, PTS, DeepLoc 2.1) and
  `transcription_factors` byte-identical; `interproscan_ingest` identical but for PIRSF/PIRSR E-values (about 7.05 times
  smaller, the ratio of proteins searched), 11 new PIRSR locations, 8 PIRSR match-level qualifiers and CATH-Gene3D on 2
  proteins (6 rows to 8), which T332 asks the user about.
- SMIPS: the same 10 anchor genes as T256's genome-wide SMIPS (all 10 lay in BGCs), same type, arrangement and domains; the
  consolidation without SMIPS gives the same 9 BGCs and 177 genes.
- Web launcher (headless Chrome, port 8316, 1280 / 390 / 320 px, light and dark): no InterProScan or SMIPS card, the BGC
  Annotate section says ready (or why not, blocking the start), no sideways scroll, no console error; a start sends
  `tools: antismash,funbgcex` (no InterProScan or SMIPS).

**Not done / follow-ups.** T332 (decision: PIRSF/PIRSR E-values scale with the proteins one run is given). T331 keeps the
question of a genome-wide family count. A real Snakemake run was not made (dry run only: the DAG has no `interproscan` or
`smips_mining` job).
