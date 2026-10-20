# T267 · Annotation: harvest every antiSMASH annotation of the Step 1 run (no tool runs)

**Status:** done (t267-annotation-harvest-antismash, this commit; `antismash_harvest` built, registered and default: every one of the 22 module keys of a real 13-toggle antiSMASH 8.0.4 JSON mapped (coverage 100 %, 0 kept as `antismash_other`), levels per spec §5/P15, `antismash_tfbs` made BGC scope (vocabulary 1.1.0, a contract change); live on a scratch five-step tree of NC_007199.1: 756 gene rows on 133 of 177 genes, 1,070 BGC rows on 6 of 9 BGCs, report valid and merged, re-run byte-identical from the cache; unit tier 4303 passed, ruff 0, snakefmt clean, `snakemake -n` OK, web 994 pass / 0 fail and build OK; not verified: the RiPP, RRE, T2PKS and TTA readers on real output (no fungal run emits any; tested on antiSMASH-shaped synthetic entries), a Snakemake or web job run end to end)

**Feature:** BGC Annotate (Step 2)

BGC Annotate (Step 2), phase 2 · effort M · depends on: T265, T258 · spec: `docs/bgc_annotate.md` (written by T262) §3, §4, §7

**Order.** After T265 and T258 (the 13-toggle run).

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, the spec named above and the files listed under **Files**.

## Decided (the user, 2026-10-19)

- **31 (D2)** per-gene evidence under `results/{sample}/bgc_annotate/` plus a summary block per gene and per BGC in the consolidated report (`models.py` → `bgc.ts` → `docs/data_dictionary.md`).
- **35 (D6)** antiSMASH runs all 13 analysis toggles of 8.0.4 with `--hmmdetection-strictness relaxed` (old profiles stay selectable); CASSIS runs once per anchor gene (antiSMASH `--cassis` for antiSMASH core genes, `cassis.pl` only for other anchors; standalone CASSIS opt-in); SMIPS runs once; one MEME Suite (4.11.2).
- **38** levels E1–E5; approved role list; scope = consolidated-BGC genes, no flanks; default tool list approved; `gene`/`product` kept as identity labels.

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, the spec this card names (only the sections it cites) and the files listed under **Files**. Do **not** read the audit report, its journals, or other task files (except a dependency card this one names, and only the section it cites).
2. Budget: one task = one branch = one commit, in its own git worktree off the branch of the card it depends on; never touch the main checkout, `~/funsuite-demo/` (read-only), `third_party/` or port 8080. A card lists about ten files; if the work grows beyond that, stop, split the remainder into a new card under `docs/remediation/tasks/`, and commit what is done and green.
3. Rules that apply to every card: never reimplement a wrapped tool's algorithm; no downloads or configuration at run time (`funsuite setup` does all of it, `AGENTS.md` Mandatory Rule); a missing binary, package, weight or database is a loud pre-flight failure, never a silent fallback; an upstream value carries `method: upstream:<tool>@<version>`, any value not produced by an upstream tool carries `method: funsuite-heuristic:<name>` (T01) or is `null`; anything marked *unverified* is measured, never guessed (reproduce on the base build first); a data-contract change goes in `consolidation/models.py`, `web/src/types/bgc.ts`, `docs/data_dictionary.md` and `web/src/tests/dataIngestion.test.mjs` together, and results trees and web jobs written before decision 30 need not load (the user, 2026-10-19); a reader that meets one stops with a message saying it predates the five-step layout and must be re-run; a new tool is wired in the CLI, Snakemake (adapter and `ToolAdapterFactory`), the web runner, `setup_tools.py` (a `SetupStep`, a `TOOL_ENVS` entry, `KNOWN_TOOLS`) and the package `ToolRegistry`; every asset path goes through `tool_assets.tool_asset_root` (decision 23); `ruff check src workflow tests` stays at 0 findings; the running frontend never shows mock data.
4. Every task ends with: its `Verify` commands run and their output reported honestly; the docs the card names updated (`AGENTS.md` documentation rule); the Conventional-Commits message printed (commit only when asked); the card's `**Status:**` line set in this file (never edit `docs/remediation/README.md`: it is an index and the decisions, see its "How the board works").

## Why this card exists (state on 2026-10-19, base `f1f9320`)

The 13-toggle antiSMASH run (T258) writes per-CDS and per-region results that consolidation and Step 3 read only in part: consolidation reads regions, protoclusters and gene kinds; Step 3's T227 harvest (`routing_evidence.py`) reads core-enzyme evidence (rules, domain architecture, aSModule, KS subtype, active-site checks). The rest — smCOG and trees, gene functions (halogenases, MITE, Resfams), full-genome Pfam and TIGRFam hits, Pfam2GO, RRE, RiPP precursors, TFBS, TTA, KnownClusterBlast/ClusterCompare/ClusterBlast, NRPS/PKS and terpene predictions, CASSIS motifs — reaches no report.

## Task card

**T267 · Turn every antiSMASH module output into Step 2 evidence; nothing unmapped is dropped** — M · spec `docs/bgc_annotate.md` (written by T262) §3, §4, §7 —

Files: `src/funsuite_bgc_np/bgc_annotate/antismash_harvest.py` (new; reuses `consolidation/parsers/antismash.py` and `routing_evidence.py` readers — no third antiSMASH parser), `src/funsuite_bgc_np/bgc_annotate/antismash_module_map.yaml` (module and CDS-qualifier keys → feature types; from the pack's `resources/antismash/antismash_module_map.yaml`, checked against a real JSON), `src/funsuite_bgc_np/annotation_vocab.yaml` (feature types), `config/config.yaml` (`tools.bgc_annotate`), `tests/test_annotation_antismash_harvest.py`, a trimmed real JSON fixture (≤ 200 KB), `docs/bgc_annotate.md` (§ harvest).

Do:
0. List the JSON's top-level keys, `records[].modules` names and CDS qualifier names on a real 13-toggle output before mapping (never print the file).
1. Every module key and qualifier maps to a feature type or to `antismash_other` (raw path, snippet ≤ 2 KB, warning); coverage report per run.
2. Levels per spec §5: domain-level calls E3; bacterial-trained predictions (A-domain and AT specificity, KR stereochemistry, T2PKS, RRE, Resfams, smCOG) E4; TFBS and TTA E5 and never a role (spec §6).
3. Scope: locus-member genes by default; genome-wide results for other genes are counted, not ingested.
4. Re-harvest of an unchanged JSON adds nothing.

Verify:

```bash
python -m pytest -m "not integration" -q && ruff check src workflow tests
uvx snakefmt==2.0.3 --check workflow Snakefile && snakemake -n --configfile .tests/integration/config/config.yaml
npm --prefix web test && npm --prefix web run build
python -m pytest tests/test_annotation_antismash_harvest.py -q
```

Done when: every antiSMASH module output of the fixture is mapped or reported as `antismash_other` (coverage 100 %), the levels follow the spec, and the real-data counts per feature type are in the Outcome.

Commit: `feat(annotation): harvest every antiSMASH module output as Step 2 evidence`

## Outcome

Done on 2026-10-20 (branch `t267-annotation-harvest-antismash`, base `t264-bgc-annotate-gold-set-and-fixtures` b9c829f).

**What was built.**
- `src/funsuite_bgc_np/bgc_annotate/antismash_harvest.py` (new): the annotator `antismash_harvest` (registered on import
  of `bgc_annotate`, default per decision 38, `required_tools` none, `reads_bgc_mining_tools` `antismash`). It reads
  `<sample>/antismash/<genome>.json` once in `describe()` (its sha256, the map's and a scope fingerprint make the cache
  key), through the repository's readers where they exist (`consolidation.parsers.antismash`: report files, CASSIS
  predictions, `_kcb_top_hit`, qualifier helpers; `routing_evidence.read_antismash_json_table`: active-site checks and
  NRPS/PKS region predictions) and one reader per module for the rest. Gene rows for the consolidated BGCs' genes (tied
  by locus tag and checked by sequence key), BGC rows for the BGCs the consolidated report links to an antiSMASH region
  (`tool_predictions` `antiSMASH_8` + region id; CASSIS by the BGC holding the anchor).
- `src/funsuite_bgc_np/bgc_annotate/antismash_module_map.yaml` (new, package data): every antiSMASH 8.0.4 module (23,
  the sideloader included), the genefunctions tools, the `gene_kind` sources, the CDS qualifiers (harvested /
  projection / identity / input: antiSMASH keeps the input's other qualifiers as they were, `CDSFeature.from_biopython`
  leftovers, so they are the input's and never read, decision 34), the feature types, record and top-level keys; each
  harvested part with its feature type and level hint. Checked against both real JSONs and the antiSMASH 8.0.4 source of
  every module's `to_json` (`funsuite-antismash` env, read-only).
- Runner/interface (`annotator.py`, `runner.py`): `AnnotatorContext` carries the scope (`proteins`, `bgcs`);
  `AnnotatorDescription` gained `notes` (into `bgc_annotate_warnings`) and `summary` (into
  `metadata.annotator_summaries.<annotator>`), both made on every run, from the cache too; `Annotator.reads_bgc_mining_tools`
  and `annotators_for_bgc_mining()`.
- Contract (one change, in the four places): `antismash_tfbs` is BGC scope (vocabulary 1.0.0 -> 1.1.0; spec §4.1, data
  dictionary §8.J, `annotation_vocab.yaml`; `bgc.ts` and `dataIngestion.test.mjs` read names only and needed no edit).
  A TFBS hit lies between genes; every one of antiSMASH 8.0.4's 50 TFBS PWMs (`modules/tfbs_finder/data/PWMs.json`) is a
  bacterial regulator's, so each hit is an E5 BGC row in genome coordinates with the regulator's species and
  `policy` "P15: a bacterial regulator's PWM; never a role or a level". That is how T258's CatR/LexA/RutR observation is
  handled.
- Wiring: `config/config.yaml` and the integration config list `antismash_harvest`; `common.smk`
  (`BGC_ANNOTATE_ANNOTATORS`, `BGC_ANNOTATE_DEFAULT_ANNOTATORS`, `BGC_ANNOTATE_READS_BGC_MINING`,
  `_bgc_annotate_annotators()`, `get_bgc_annotate_bgc_mining_inputs`) refuses `antismash_harvest` without `antismash` in
  `tools.bgc_mining` at parse time and, without the key, runs the defaults whose BGC Mining input the config makes; the
  `bgc_annotate` rule declares `results/{sample}/antismash` as an input; the Snakefile's `BGC_ANNOTATE_TOOLS` reads that
  function. Web: `job_parameters` records `annotators_for_bgc_mining(<job's BGC Mining tools>)`, the pre-flight and the
  `funsuite bgc-annotate` call use it (`--annotators=` always passed; `[]` for a job without antiSMASH), and the card names
  a failed annotator and its reason. CLI help texts updated. No `SetupStep`/`TOOL_ENVS`/`KNOWN_TOOLS`/`ToolRegistry`
  entry: the annotator runs no tool and needs nothing installed (it is not a `BaseTool`; T265's design registers
  annotators in `ANNOTATORS`).
- Tests: `tests/test_annotation_antismash_harvest.py` (27: map vs antiSMASH 8.0.4 modules and the vocabulary, levels,
  broken maps, the real fixture's rows per feature type pinned, contract, out-of-scope counting, region linkage, merge,
  re-harvest, `antismash_other` for an unknown module and an unknown genefunctions tool, synthetic RiPP/RRE/T2PKS/TTA
  entries, no antiSMASH, translation mismatch, scope change, Snakemake/web wiring); `tests/fixtures/annotation/antismash_harvest/`
  (183 KB trimmed real JSON, `trim_antismash_json.py` reproduces it byte for byte, README). Updated
  `test_annotation_runner.py` (the `registry` fixture now starts empty: those tests are about the runner),
  `test_pipeline_runner.py`, `test_config_step_keys.py`, `test_workflow_patterns.py` (stand-in for
  `_bgc_annotate_annotators` in the Snakefile-exec helpers, kept equal to `common.smk` by a test).
- Docs: spec §11 (new, the harvest), §4.1 (TFBS), §9 (which modules emit on a fungus: measured), data dictionary §1.C
  and §8 (`annotator_summaries`, vocabulary 1.1.0, TFBS scope), README, `config/README.md`,
  `docs/pipeline_five_steps.md`, `CLAUDE.md`, `tests/fixtures/README.md`.

**Step 0, the real JSON (13 toggles, NC_007199.1, T258's run; NC_007198.1, T260's run).** Top-level keys `input_file,
records, schema, taxon, timings, version`; record keys `annotations, areas, dbxrefs, description, features, gc_content,
id, letter_annotations, modules, name, seq`; 22 modules (every antiSMASH 8.0.4 module but `detection.sideloader`);
CDS qualifiers `codon_start, db_xref, locus_tag, product, protein_id, transl_table, translation, EC_number,
old_locus_tag, gene, artificial_location` (input/identity) and `gene_kind, gene_functions, sec_met_domain, NRPS_PKS`
(antiSMASH). On both chromosomes the RiPP modules, `rrefinder`, `t2pks`, `tta` (GC 0.49 < 0.65: antiSMASH skips the
scan) and the halogenase, MITE and extras gene functions emit nothing. Protein positions are 0-based start, exclusive
end (checked: 1,743 hmmer hits and 1,863 domain features equal the translation slice). The `aSDomain` features, not the
module's `cds_results`, carry the `domain_id` the predictions are keyed by (6 Condensation domains differ by name only).

**Live measure (scratch five-step tree of NC_007199.1, `$SCRATCH/T267/tree`).** antiSMASH, f-BGM, FunBGCeX and
icsbgc outputs copied from T258's regression tree; `funsuite consolidate --cpus 2` with this branch's code (16 s, 1.5 GB;
9 BGCs); `funsuite bgc-annotate` with the default list (`antismash_harvest`): 0.84 s, 264 MB, status `annotated`,
177 proteins searched, 133 with a row, no warning. Coverage 22 module keys, 22 harvested, 0 `antismash_other`. Rows
per feature type (gene rows / genes; BGC rows / BGCs): `antismash_pfam` 213 / 129, `antismash_go` 192 / 84,
`antismash_nrps_pks_domain` 164 / 17 (131 E3 domains, motifs, modules; 33 E4 predictions), `antismash_gene_kind`
55 / 55 (27 E3, 28 E4), `antismash_domain` 48 / 28, `antismash_smcog` 48 / 48, `antismash_tigrfam` 16 / 13,
`miner_core_call` 10 / 10, `antismash_active_site` 6 / 3, `antismash_terpene_domain` 3 / 3, `antismash_gene_function`
1 / 1; BGC rows `mibig_similarity` 542 / 6 (24 KnownClusterBlast, 518 ClusterCompare), `antismash_clusterblast`
300 / 6, `antismash_tfbs` 209 / 6 (E5), `cassis_motif` 11 / 6, `antismash_bgc_prediction` 8 / 5. Genes covered:
133 of 177 (checked: none of the 44 others has a `--fullhmmer` Pfam hit or an antiSMASH gene function); BGCs with BGC rows: 6 of 9
(the three FunBGCeX-only BGCs hold no antiSMASH region). Out of scope, counted and not ingested: 1,321 `--fullhmmer`
hits and 2 active-site checks on genes of no consolidated BGC. Tables 325 KB (genes) and 700 KB (BGCs). The report
validates as `BgcAnnotateReport` and `merge_step_reports` merges it with no warning or failure; a second run reads the
cache (0 chunks run, 2 reused) and writes byte-identical tables. The default annotator list becomes
`["antismash_harvest"]` (CLI, `config.yaml`, `default_annotator_names()`); a web job records it in
`metadata.parameters.bgc_annotate.annotators` when antiSMASH is among its BGC Mining tools, `[]` otherwise.

**Verify.** `python -m pytest -m "not integration" -q`: 4303 passed, 0 failed;
`python -m pytest tests/test_annotation_antismash_harvest.py -q`: 27 passed; `ruff check src workflow tests`: 0;
`uvx snakefmt==2.0.3 --check workflow Snakefile`: clean (one docstring reflowed); `snakemake -n --configfile
.tests/integration/config/config.yaml`: plans `bgc_annotate` with the antiSMASH input; with `bgc_mining` lacking
antiSMASH and `bgc_annotate: [antismash_harvest]` the parse stops with the message; `npm --prefix web test`: 994 pass,
0 fail, 18 skipped (no local results tree, as on the base); `npm --prefix web run build`: OK.

**Not verified.** The readers of the RiPP modules, RRE, T2PKS and TTA on real output (no fungal run here emits any;
tested on entries shaped like antiSMASH 8.0.4's `to_json`); a full Snakemake run and a web job end to end (the rule and
the web command were checked by `snakemake -n`, unit tests and the CLI run, not by a running job; another agent's
InterProScan job held the host); NC_007198.1 was surveyed (modules and counts) but not harvested through a consolidated
tree. Not decided here: whether reconciliation (T279) wants per-protein facts of a duplicated sequence split by locus
(today the union is reported at every tag, each row naming the antiSMASH CDS it came from, `antismash_cds`).

## Reporting

The final report carries: the branch and the commit hash; what changed per file group; each `Verify` command and its result with counts (pre-existing failures named as such); the base-against-branch evidence this card asks for; what stayed unverified and why; the exact copy-pasteable commands to run and test the feature; the commit message as committed; and any open question of the card's spec that the work touched, with what was found.
