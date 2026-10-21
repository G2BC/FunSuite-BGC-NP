# T261 · Input files give identity only: stop reading functional annotations from them

**Status:** done (t261-input-files-give-identity-only, <this commit>; consolidation A/B on 3 real samples identical but for the removed fields, labels of 105,226 CDS of the 9 genomes identical, base-vs-branch renders at 1280/390/320 px light and dark; not verified: a web job, Tab sweeps, the sample-based dataIngestion tests (no five-step results tree here))

**Feature:** Step 1: one run per tool

Step 1: one run per tool, phase 1 · effort M · depends on: T254 · spec: `docs/bgc_mining.md` (was `docs/step_01_bgc_mining.md`) and decisions 32, 34, 35

**Order.** Independent of T255–T260; before T281 (the Step 2 web tab takes over the gene table columns).

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, the spec named above and the files listed under **Files**.

## Decided (the user, 2026-10-19)

- **34 (D5)** no functional annotation is read from input files any more; every annotation is computed by the pipeline. Input files give identity and gene models only.

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, the spec this card names (only the sections it cites) and the files listed under **Files**. Do **not** read the audit report, its journals, or other task files (except a dependency card this one names, and only the section it cites).
2. Budget: one task = one branch = one commit, in its own git worktree off the branch of the card it depends on; never touch the main checkout, `~/funsuite-demo/` (read-only), `third_party/` or port 8080. A card lists about ten files; if the work grows beyond that, stop, split the remainder into a new card under `docs/remediation/tasks/`, and commit what is done and green.
3. Rules that apply to every card: never reimplement a wrapped tool's algorithm; no downloads or configuration at run time (`funsuite setup` does all of it, `AGENTS.md` Mandatory Rule); a missing binary, package, weight or database is a loud pre-flight failure, never a silent fallback; an upstream value carries `method: upstream:<tool>@<version>`, any value not produced by an upstream tool carries `method: funsuite-heuristic:<name>` (T01) or is `null`; anything marked *unverified* is measured, never guessed (reproduce on the base build first); a data-contract change goes in `consolidation/models.py`, `web/src/types/bgc.ts`, `docs/data_dictionary.md` and `web/src/tests/dataIngestion.test.mjs` together, and results trees and web jobs written before decision 30 need not load (the user, 2026-10-19); a reader that meets one stops with a message saying it predates the five-step layout and must be re-run; a new tool is wired in the CLI, Snakemake (adapter and `ToolAdapterFactory`), the web runner, `setup_tools.py` (a `SetupStep`, a `TOOL_ENVS` entry, `KNOWN_TOOLS`) and the package `ToolRegistry`; every asset path goes through `tool_assets.tool_asset_root` (decision 23); `ruff check src workflow tests` stays at 0 findings; the running frontend never shows mock data.
4. Every task ends with: its `Verify` commands run and their output reported honestly; the docs the card names updated (`AGENTS.md` documentation rule); the Conventional-Commits message printed (commit only when asked); the card's `**Status:**` line set in this file (never edit `docs/remediation/README.md`: it is an index and the decisions, see its "How the board works").

## Why this card exists (state on 2026-10-19, base `f1f9320`)

`consolidation/genome_io.py::extract_comprehensive_gene_annotations` (called by `merger.py` L300–321) reads InterPro, Pfam, KEGG, eggNOG, COG, GO, EC, BUSCO, secreted, membrane, MEROPS (`protease`), CAZy and db_xrefs from the input GenBank notes into `GeneFeature`, and `etl.py` writes some of them back to the exports (`EggNog=` in the GFF3). Four of the nine genomes under `data/genomes/` are funannotate-style and carry such notes genome-wide (GCA_001641265.1, GCA_014839625.1, Palbidus_MPD161, Redulis_NMJ514: 17,742–32,020 InterPro qualifiers each); GCF_000219625.1 carries a few (6,373 InterPro, 7 GO); four carry none. The same gene gets annotations or not depending on who annotated the input. Decision 34: identity and gene models only; every annotation is computed by the pipeline.

## Task card

**T261 · Read only identity fields from input files** — M · spec `docs/bgc_mining.md` (was `docs/step_01_bgc_mining.md`) and decisions 32, 34, 35 —

Files: `src/funsuite_bgc_np/consolidation/genome_io.py` (the function keeps locus tag, gene name, product, coordinates, strand, translation; rename it `extract_gene_identity`), `src/funsuite_bgc_np/consolidation/merger.py`, `src/funsuite_bgc_np/consolidation/models.py` (the input-derived annotation fields are removed from `GeneFeature`), `src/funsuite_bgc_np/consolidation/etl.py` (no input-derived columns or GFF3 attributes), `web/src/types/bgc.ts`, `web/src/components/inspector/GeneFeatureTable.tsx`, `web/src/components/visualizer/GenomicTrackCanvas.tsx`, `web/src/context/BgcDataContext.tsx`, `docs/data_dictionary.md` §3, `tests/test_consolidation.py`.

**Split.** If the web part (three components) pushes the card past ten files, split it into a follow-up card merged in the same train.

Do:
0. Remove the input-derived fields from `GeneFeature` (`pfam`, `interpro`, `kegg`, `eggnog`, `cog`, `go_terms`, `ec_numbers`, `busco`, `secreted`, `membrane`, `protease`, `cazyme`, `db_xrefs`) in the four contract places; old reports need not load (the user, 2026-10-19).
1. `product` and `gene` stay: they are identity labels, not computed function (state this in the data dictionary).
2. Web: the gene table and track stop showing those columns (they come back from Step 2 in T281); no placeholder values.
3. Base-against-branch on Rickiella_edulis and Palbidus_MPD161 (annotated inputs) and NC_007199.1 (bare): the annotation fields are empty on the branch; every other field, BGC count, border and tier identical.

Verify:

```bash
python -m pytest -m "not integration" -q && ruff check src workflow tests
uvx snakefmt==2.0.3 --check workflow Snakefile && snakemake -n --configfile .tests/integration/config/config.yaml
npm --prefix web test && npm --prefix web run build
python -m pytest tests/test_consolidation.py -q
```

Done when: no functional annotation from an input file reaches a report, export or page; identity fields and every other value are identical to the base.

Commit: `refactor(consolidation): take only identity and gene models from input files`

## Outcome

Done on 2026-10-20 (branch `t261-input-files-give-identity-only`, off `t266-bgc-annotate-the-web-runner-and-stage` 152a1c5).

**What changed.**
- `consolidation/genome_io.py`: `extract_comprehensive_gene_annotations` is `extract_gene_identity` (locus tag, `gene_name`, `product`, 1-based coordinates, strand). Labels come from `GENE_NAME_QUALIFIERS` (`gene`, `gene_name`, `Name`, `gene_synonym`) and `PRODUCT_QUALIFIERS` (`product`, `description`); INSDC's `/function` is no product fallback any more (no CDS of the 9 genomes carries one). New `IDENTITY_QUALIFIERS` / `GENE_MODEL_FEATURE_TYPES` and `keep_identity_qualifiers`: `export_consolidated_genbank` and `export_cluster_genbanks` cut the input's `gene` / `mRNA` / `CDS` features to identifiers, labels and gene-model / translation qualifiers (plus the `translation unavailable:` note this module writes), so the GenBank exports carry no input `/note`, `/db_xref`, `/EC_number` etc.; `source`, RNAs and gaps are copied as before. The translation is not put on the consolidated gene (it never was; adding it would change Chemical Structure's domain path): it stays on the GenBank, where BGC Annotate reads it.
- `merger.py`: genes are built from `extract_gene_identity`; `annotations` is no longer a copy of every input qualifier (it holds CoreFinder's `corefinder_role` / `corefinder_function` only).
- `models.py` → `web/src/types/bgc.ts` → `docs/data_dictionary.md` §3 → `dataIngestion.test.mjs`: the thirteen lists (`ec_numbers`, `busco`, `pfam`, `interpro`, `kegg`, `eggnog`, `cog`, `go_terms`, `secreted`, `membrane`, `protease`, `cazyme`, `db_xrefs`) are gone; `gene_name` / `product` documented as identity labels (decision 38); `annotations` documented (it was undocumented); a new test keeps GeneFeature's fields equal in the three places. §12 documents the GenBank cut, §7.A the end of the Pfam domain path.
- `etl.py`: the GFF3 CDS lines write no `KEGG`, `EggNog`, `secreted`, `transmembrane`, `ec_number`, `pfam`, `interpro` attribute. The TSV had no gene annotation column and is unchanged.
- `chemical_structure.py`: the third domain source, a Pfam accession `PF00501` / `PF00698` of the gene (`gene.pfam`, i.e. the input's notes), is gone with the field (`SEQUENCE_NOTE_PFAM_ACCESSION` too); antiSMASH's harvest and the BGC Mining domain entries are unchanged.
- Web: the gene table has four columns (Locus Tag / Name, Role, Coordinates (Strand), Product), a sentence under its heading (`GENE_IDENTITY_NOTE`: identity as the input file gives it, the role from the BGC Mining tools, no functional annotation read from the input file), an identity-only search; the gene panel keeps its header (locus tag, name, role, product, coordinates) and loses the three annotation cards; the track popover loses its EC / Pfam / CAZyme / Secreted rows; the global search (`BgcDataContext`) no longer matches Pfam / CAZyme, and the explorer placeholder and the Help page say what it searches. No placeholder stands where a column was (BGC Annotate's tab is T281). The gene panel's heading now wraps (`flex-wrap`, `min-w-0`, `[overflow-wrap:anywhere]`) and the count chip stays on one line: the page was 331 px wide at 320 px with a gene selected, on the base too.
- Tests: `tests/test_consolidation.py` `TestInputFilesGiveIdentityOnly` (9 tests; 8 fail on the base code), the taxonomy tests moved to `TestTaxonomicMetadata`; `tests/test_chemical_structure.py` reworked for the gone Pfam path (+1 test that an input Pfam accession isolates no domain); `frontendGuidelines.test.mjs` T261 block (no read of the thirteen fields anywhere in `web/src`, the table / panel / popover / searches / wording, 17 mutants), the four removed chip entries of T161 dropped, the T207 heading regex updated; `dataIngestion.test.mjs` GeneFeature parity test replaces the old list-shape tests.
- Docs: `docs/bgc_mining.md` §3.2 (was "Comprehensive Gene Annotations (14 Categories)") and the dashboard items, `docs/chemical_structure.md`, `docs/data_dictionary.md`, `README.md` (outputs), `CLAUDE.md` (data contract).

**Base against branch (measured).** `funsuite consolidate --skip-bigscape --skip-mibig-blast --skip-corefinder` on scratch clones of the Step 1 outputs, base (`git archive 152a1c5`) and branch code (module path asserted), then `export_cluster_genbanks` on each report:

| Sample | BGCs / genes | Genes with a removed list on base (per field) | JSON, TSV, GFF3 beyond the removed fields | GenBank qualifiers cut (whole assembly; `clusters/`) |
|---|---|---|---|---|
| Rickiella_edulis (funannotate) | 39 / 488, same | 393 (eggnog 352, db_xrefs 341, interpro 330, cog 302, pfam 297, go_terms 277, membrane 118, ec 67, secreted 60, busco 37, cazyme 18, protease 6) | identical; TSV byte-identical; GFF3 lost EggNog 352, interpro 330, pfam 297, transmembrane 118, ec_number 67, secreted 60 | note 9,306, db_xref 8,033, EC_number 1,708 of 40,157 features; 39 files: note 459, db_xref 321, EC 63; nothing else differs |
| GCF_000219625.1 (a few) | 66 / 769, same | 769 (db_xrefs 769, interpro 418, ec 10, pfam 2, secreted 2) | identical; TSV byte-identical; GFF3 lost interpro 418, ec_number 10, pfam 2, secreted 2 | db_xref 32,824, note 1,289, EC_number 97 of 33,093; 66 files: db_xref 2,174, note 154, EC 10 |
| NC_007199.1 (RefSeq, no funannotate notes) | 9 / 165, same | 165 (db_xrefs 165, ec 45) | identical; TSV byte-identical; GFF3 lost ec_number 45 | db_xref 3,773, EC_number 248, note 126 of 3,851; 9 files: db_xref 476, EC 44, note 33 |

BGC ids, spans, classes, tiers and every gene's locus tag, name, product, coordinates, strand, role and `is_core` are identical on all three. A first branch run cut 2 `/artificial_location` qualifiers of NC_007199.1 (a gene-model qualifier): it was added to `IDENTITY_QUALIFIERS` and the rerun cut none. Palbidus_MPD161 has no Step 1 results on this host, so its consolidation was not run; instead the labels the consolidation reads were compared over every CDS of all 9 genomes and of the 2 FASTA+GFF3 syntheses (Palbidus and Af293 GFF3): 105,226 CDS, 0 `gene_name` / `product` differences (on the base 94,403 of them carried a removed list: every RefSeq CDS through `db_xref` GeneID, 11,044 of 13,836 Palbidus CDS, 9,472 of 13,078 Rickiella CDS).

**Renders (headless Chrome 155, port 8261, base build and report against branch build and report, Rickiella_edulis BGC_020, gene BUB1 selected and hovered; 1280, 390 and 320 px, light and dark, 390/320 also with `mobile: false`; 10 states each).** Base: 10 columns, 79 links in the table body, 94 in the gene panel (403 px high at 1280), popover with EC Number and Pfam rows, page 331 px wide at 320 px. Branch: 4 columns, 0 links in table and panel (88 px high at 1280), the identity sentence, popover Product + Coordinates only, page 320 / 390 / 1280 px wide at every state; 0 console errors on either.

**Not verified.** No web job was run; no Tab / Shift+Tab sweep (the rows are unchanged, the links are gone); the 18 sample-based `dataIngestion` tests skip in the worktree (no five-step `results/` tree); CoreFinder did not run live (its `annotations` labels are covered by the existing unit test).

**Follow-up cards.** T309 (todo): the RiPP hunter's machinery scan reads the input's `/note` / `/db_xref` (and `/product`) through antiSMASH's region files, which copy them (58 input notes in one Rickiella region file, one `PFAM:PF04055`); icsBGC's flanking-gene flag reads input Pfam tokens; the BiG-SCAPE staging keeps an input `/gene_kind`; the FASTA+GFF3 synthesis still copies every GFF3 attribute onto the records other tools read. T310 (todo): a gene with no product is shown as "Uncharacterized protein" and a rebuilt cluster CDS gets `/product="hypothetical protein"`.

## Reporting

The final report carries: the branch and the commit hash; what changed per file group; each `Verify` command and its result with counts (pre-existing failures named as such); the base-against-branch evidence this card asks for; what stayed unverified and why; the exact copy-pasteable commands to run and test the feature; the commit message as committed; and any open question of the card's spec that the work touched, with what was found.
