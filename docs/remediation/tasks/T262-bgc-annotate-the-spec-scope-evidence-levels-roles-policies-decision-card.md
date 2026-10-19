# T262 · BGC Annotate: the spec — scope, evidence, levels, roles, policies (decision card)

**Status:** done, approved by the user on 2026-10-19 as written (decision 39) (t262-bgc-annotate-the-spec, this commit; `docs/bgc_annotate.md` written with §1–9 and the decided answers; section numbers match every `spec:` citation of T263–T290; ECO ids, MIBiG categories and five upstream licences/releases checked live on 2026-10-19; docs-only, gates green; unverified facts are marked with the card that measures each)

**Feature:** BGC Annotate (Step 2)

BGC Annotate (Step 2), phase 0 · effort M · depends on: T249 approved (names) · spec: this card writes it

**Order.** First card of the feature; every other card of the feature cites its sections. Can be written while the renumbering train runs.

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, the spec named above and the files listed under **Files**.

## Decided (the user, 2026-10-19)

- **30 (D1)** five steps: 1 bgc-mining, 2 bgc-annotate (new), 3 chemical-structure, 4 chemical-classification, 5 bioactivity-properties; numbers only in UI badges, stage order and docs titles; names by function in code and interface; numeric names removed outright; Steps 2 and 3 run in parallel; old results need not load.
- **31 (D2)** per-gene evidence under `results/{sample}/bgc_annotate/` plus a summary block per gene and per BGC in the consolidated report (`models.py` → `bgc.ts` → `docs/data_dictionary.md`).
- **33 (D4)** the latest eggNOG-mapper and eggNOG database (today v3 pre-release with eggNOG 7), pinned with checksums when the card runs.
- **34 (D5)** no functional annotation is read from input files any more; every annotation is computed by the pipeline. Input files give identity and gene models only.
- **36 (D7)** decision 7 holds for annotation: one genome per sample; starfish only `find` + `classify`; element boundaries, cargo, naves and haplotypes are out of scope and never approximated; no delimiting via Starbase/FungAGE; the report models only `nearest_captain`.
- **37 (D8)** the annotation card pack v1.4.1 is superseded by board cards T249–T291; its rules live on only where a card restates them.
- **Answers to this card (2026-10-19).** Evidence levels named `E1`–`E5`. Role list approved as written in step 3. Scope: genes of consolidated BGCs, **no flank genes**. Default tools: the antiSMASH, InterProScan and context ingests, characterized references, eggNOG-mapper, dbCAN, MEROPS, TCDB, localization, TFs, catalytic integrity, P450 and reconciliation; opt-in: T283–T291. `gene` and `product` from input files stay as identity labels (decision 34). Step 2 command `funsuite bgc-annotate` (decision 30).
- **38** levels E1–E5; approved role list; scope = consolidated-BGC genes, no flanks; default tool list approved; `gene`/`product` kept as identity labels.

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, the spec this card names (only the sections it cites) and the files listed under **Files**. Do **not** read the audit report, its journals, or other task files (except a dependency card this one names, and only the section it cites).
2. Budget: one task = one branch = one commit, in its own git worktree off the branch of the card it depends on; never touch the main checkout, `~/funsuite-demo/` (read-only), `third_party/` or port 8080. A card lists about ten files; if the work grows beyond that, stop, split the remainder into a new card under `docs/remediation/tasks/`, and commit what is done and green.
3. Rules that apply to every card: never reimplement a wrapped tool's algorithm; no downloads or configuration at run time (`funsuite setup` does all of it, `AGENTS.md` Mandatory Rule); a missing binary, package, weight or database is a loud pre-flight failure, never a silent fallback; an upstream value carries `method: upstream:<tool>@<version>`, any value not produced by an upstream tool carries `method: funsuite-heuristic:<name>` (T01) or is `null`; anything marked *unverified* is measured, never guessed (reproduce on the base build first); a data-contract change goes in `consolidation/models.py`, `web/src/types/bgc.ts`, `docs/data_dictionary.md` and `web/src/tests/dataIngestion.test.mjs` together, and results trees and web jobs written before decision 30 need not load (the user, 2026-10-19); a reader that meets one stops with a message saying it predates the five-step layout and must be re-run; a new tool is wired in the CLI, Snakemake (adapter and `ToolAdapterFactory`), the web runner, `setup_tools.py` (a `SetupStep`, a `TOOL_ENVS` entry, `KNOWN_TOOLS`) and the package `ToolRegistry`; every asset path goes through `tool_assets.tool_asset_root` (decision 23); `ruff check src workflow tests` stays at 0 findings; the running frontend never shows mock data.
4. Every task ends with: its `Verify` commands run and their output reported honestly; the docs the card names updated (`AGENTS.md` documentation rule); the Conventional-Commits message printed (commit only when asked); the card's `**Status:**` line set in this file (never edit `docs/remediation/README.md`: it is an index and the decisions, see its "How the board works").

## Why this card exists (state on 2026-10-19, base `f1f9320`)

The user's goal for the new Step 2 is to characterize every BGC and every gene in it. The card pack v1.4.1 (2026-09-28) holds sound science for it — a characterized-reference-only path to the strongest level, catalytic-integrity checks, EC numbers only as supporting evidence, fungal-applicability notes, declared overlaps, a leakage-free benchmark — but its infrastructure (a separate catalog, runner, store, CLI and database manager) does not fit this repository (review of 2026-10-19). Decision 37 keeps the science and drops the infrastructure; this card writes the science into one spec in the repository's own terms, so later cards cite it and read nothing else.

## Task card

**T262 · Write docs/bgc_annotate.md and ask the open questions** — M · spec this card writes it —

Files: `docs/bgc_annotate.md` (new). Inputs to copy from (not to commit): the pack's `contract/02_evidence_schema.md`, `03_vocabulary.md`, `vocab.yaml`, `08_pipeline_steps.md` § Declared overlaps, `cards/I01_reconciliation.md` (policies), `resources/tf/` (README and `tf_domains.tsv`). Read only: `src/funsuite_bgc_np/consolidation/models.py` (`ConsolidatedBGC`, `GeneFeature`, `ToolEvidence`), `docs/data_dictionary.md` §0–3.

Do:
0. Sections to write: **§1 Scope** (genes of every consolidated BGC: the union of all tools' loci, as `ConsolidatedBGC` lists them; no flank genes (decided); one protein = one sequence key `sha256` of the normalized translation, so identical sequences are computed once and reported at every locus tag). **§2 Outputs** (decision 31: `results/{sample}/bgc_annotate/` per-tool evidence tables keyed by locus tag first; summary blocks per gene and per BGC in the consolidated report). **§3 Evidence row** (columns adapted from the pack's evidence schema; `locus_tag` first; `method` per the T01 convention; tool and database versions captured live).
1. **§4 Vocabulary**: feature types per annotator, evidence classes with ECO ids looked up in the ECO ontology (never invented; `null` if unresolved), roles aligned with the MIBiG 4 gene-function categories plus FunSuite extensions (`starship_machinery` = captain only under decision 36, `housekeeping_likely`, `unknown_conserved`, `unknown`).
2. **§5 Evidence levels**: five levels named so they collide with nothing in the repository (consolidation has High/Medium/Low consensus tiers, Step 3 has Tier A/B and routes): `E1`–`E5` (decided, decision 38) with the pack's definitions (E1 characterized reference + integrity competent; E2 specialized classifier + catalytic site verified; E3 family from sequence models or orthology; E4 ML, structural or heuristic only; E5 nothing informative).
3. **§6 Policies** for reconciliation, renumbered P1…Pn in order, from the pack's I01 with three fixes: the primary-metabolism filter uses eggNOG KEGG orthologs (both EC predictors are optional, so the pack's rule never fired by default); a known-ortholog TF match is E3, not E2 (E2 requires a verified catalytic site); antiSMASH TFBS, TTA and bacterial-trained predictor outputs never set a role.
4. **§7 Declared overlaps** (each counted once in reconciliation): antiSMASH `--fullhmmer`/`--clusterhmmer` Pfam and `--tigrfam` vs the InterProScan run; `--pfam2go` vs InterPro2GO and eggNOG GO; antiSMASH MITE vs the reference-homology MITE search; KnownClusterBlast/ClusterCompare vs BiG-SCAPE families and protein-level MIBiG hits; antiSMASH gene kind vs CoreFinder roles (independent votes).
5. **§8 Tool list**, default and opt-in (decision 15), with the card that owns each tool (T267–T278 default; T283–T290 later).
6. **§9 Fungal applicability and licences** per tool.
7. Write the answers above into the spec (§1 scope, §4 roles, §5 level names, §8 tool list); no open question remains.

Verify:

```bash
python -m pytest -m "not integration" -q && ruff check src workflow tests
uvx snakefmt==2.0.3 --check workflow Snakefile && snakemake -n --configfile .tests/integration/config/config.yaml
npm --prefix web test && npm --prefix web run build
```

Done when: the spec exists with sections 1–9, every rule a later card needs is in it, and the decided answers are in it.

Commit: `docs(annotation): specify the functional annotation step: scope, evidence, levels, roles and policies`

## Outcome

Done on 2026-10-19 (branch `t262-bgc-annotate-the-spec`, off `docs-board-five-steps-and-bgc-annotate-cards` `c492334`).

- **Written:** `docs/bgc_annotate.md`, sections 1–9 as this card lists them: §1 Scope (the genes of `ConsolidatedBGC.genes`, no flanks, one genome, identity only from inputs with `gene`/`product` as identity labels, the sequence key and its normalization), §2 Outputs (`results/{sample}/bgc_annotate/` layout, the two summary blocks, the four contract places, old reports refused, one-way flow, determinism), §3 Evidence row (gene and BGC tables, columns, rules, live version capture), §4 Vocabulary (feature types with their owner cards, evidence classes with ECO ids, the approved roles with MIBiG categories, integrity, flags), §5 Levels E1–E5, §6 Policies P1–P16, §7 Declared overlaps, §8 Tool list (default and opt-in with owner cards), §9 Fungal applicability and licences.
- **README:** one bullet in *Documentation & Specifications* points at the spec and says it is not implemented yet.
- **Citations checked:** every `spec:` line of T263–T290 cites §1–§9 by the meaning this file gives them (T263 §2–5, T264 §1/§4/§5, T265 §1–3/§8, T266 §8, T267–T269 §3/§4/§7, T270–T278 §3–5/§8–9, T279 §4–7, T280 §2, T281 §2/§5, T282 §5/§6, T283–T290 §8–9); the in-body references (T267 levels and P15, T270 the E1 path and §7, T276 known-ortholog E3 in §6, T278 reactions only from references, T279 `annotation_policies.yaml`) match. T291 cites `docs/bgc_mining.md`, not this file. No mismatch.
- **Checked live on 2026-10-19:** ECO ids in EBI OLS4 (ECO release 2026-07-10; eight "used in automatic assertion" terms, none obsolete); the MIBiG gene-function categories in `mibig-secmet/schema` commit `1af03a0`, `schemas/mibig/gene/function.json` (ten names, including `Maturation` and `Precursor`, which the pack did not list: mapped in §4.3 as FunSuite's choice and left to T264's gold-label review); the declared licences and newest releases of antiSMASH (AGPL-3.0, 8-0-4), InterProScan 6 (Apache-2.0; 6.0.3.0 released 2026-10-15, installed 6.0.2.2), eggNOG-mapper (AGPL-3.0, `v3.0.0-beta6` 2026-08-13), run_dbcan (GPL-3.0, v5.2.9) and DIAMOND (GPL-3.0, v2.2.8) from the GitHub API; Swiss-Prot's CC BY 4.0 from the UniProt FTP `LICENSE`; the PTS1/PTS2 and Shelest 2017 references in Europe PMC (PMIDs 2654139, 1680677, 28523015); the tcdb.org home page puts its website text (not stated for the data) under CC BY-SA 3.0.
- **Marked unverified, with the card that measures each:** which antiSMASH modules emit anything for a fungal genome (T267); which miners record per-gene core calls (T269); NCBIfam/TIGRFAM accession equality (T268); licences of MIBiG/MITE/FunBGCs (T270; MIBiG's site and GitHub repositories declare none that could be read), eggNOG 7 data (T271), the CAZy-derived databases (T272), MEROPS (T273), TCDB data (T274), the Shelest 2017 list (T276); whether the PTS1/PTS2 patterns are letter for letter the papers' (T275); the KEGG terms for committing a KO list (T279); the exact MIBiG 4.0 schema commit (T263); the EnzymARC preprint (not quoted, T277).
- **Choices the spec makes inside the decisions (open to the user):** the sequence-key normalization (whitespace, upper-case, one terminal `*`; an internal stop or empty translation gets no key, level E5, flag `no_usable_translation`); the `evidence_id` hash (sha256, 20 hex digits, no run id or timestamp so re-runs are byte-identical); a separate BGC-evidence table per annotator; the BGC edge definition used by P4/P13; the role mapping of MIBiG `Maturation` → `activation_processing`, `Precursor` → `scaffold_biosynthesis`, `Other` → `other_enzymatic` only for an enzymatic activity; feature types dropped from the pack (element calls, BGC-MAC scores, cblaster homology, CUPP, DTU localization, A-domain specificity); localization rows hinted E3 (PTS rules E4) that never set a role or raise a gene's level; an ingest annotator copies no Step 1 file into `raw/`. No new card was created.
- **Verify (docs-only):** `pytest -m "not integration" -q` 3840 passed, 64 deselected, 462 subtests passed; `ruff check src workflow tests` 0 findings; `snakefmt --check` 7 files unchanged; `snakemake -n` passes; `npm --prefix web test` 982 tests, 964 pass, 0 fail, 18 skipped; `npm --prefix web run build` built.

## Reporting

The final report carries: the branch and the commit hash; what changed per file group; each `Verify` command and its result with counts (pre-existing failures named as such); the base-against-branch evidence this card asks for; what stayed unverified and why; the exact copy-pasteable commands to run and test the feature; the commit message as committed; and any open question of the card's spec that the work touched, with what was found.
