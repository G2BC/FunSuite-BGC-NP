# T594 · eggNOG-mapper: a lower DIAMOND sensitivity or a Fungi-only database for another 2 to 6 times (decision card)

**Status:** done (t594-eggnog-fungi-fast-preview, this commit; decided 2026-10-30 and revised the same day: the Fungi-only database at DIAMOND's default sensitivity is the default of every path and the opt-in is the sensitive search on the same database; unit tier (`pytest -m "not integration"`: 9,851 passed in the full run, whose one failure, the registry of guarded `Popen` sites, was fixed and the affected files re-run: 818 passed), `ruff check src workflow tests` 0 findings, `snakefmt --check`, `snakemake -n`, `npm --prefix web test` (2,189 passed, 0 failed) and `npm --prefix web run build` green; verified live on this Mac: the setup tool's own derivation of the Fungi-only database from the installed eggNOG 7 data, and `funsuite bgc-annotate` end to end on the 27 BGC proteins of SSB000029.1 with the new default and with `--eggnog-sensitive`, 4 CPUs; the launcher's box rendered in headless Chrome, light and dark, 1280 and 390 px; unverified: a web job and a Snakemake run end to end, the Start request body from the launcher (the scratch server's Start button is disabled: its tools are not ready), a host with another memory size, a genome that is not in eggNOG)

**Feature:** Step 2 · BGC Annotate · annotator `eggnog_mapper` · speed · touches T593

This was a decision card (it changed no code until the user answered, 2026-10-30): the Finding and the Options are as the decision was asked, `## Decided` records the answer and `## Outcome` what was built.

## Finding

After T593 (1 DIAMOND index chunk, 5,000-protein chunks: 2.6 times less CPU, rows unchanged but one weak seed in 27 proteins) a search costs about 7,000 CPU-s (about 18 minutes on this Mac, 10 CPUs). Two further levers exist; both change rows. Measured on the 27 proteins of SSB000029.1 and on Af293's 1,065 BGC proteins (CPU-s of the whole `emapper.py` run; the reference is T593's setting: 7,316 and 7,025):

| setting | CPU-s (27 / Af293) | what changes |
|---|---|---|
| `--dmnd_sensmode default` (ladder `faster, fast, linclust-40, default`) | 2,607 / 3,235 | 27 proteins: 21 of the 22 hits (the weak 30.9 %-identity seed is lost; the 4-chunk run of T271 did not find it either). Af293: the same 1,061 seeds, 2 with another best hit, 1 protein's orthologous groups differ, no KEGG ortholog, GO term or EC |
| `--dmnd_sensmode mid-sensitive` | 4,141 / 4,255 | the same rows as `default` on both sets |
| `--dmnd_iterate no` (one pass at `sensitive`) | 2,275 / 5,328 | 27 proteins: 22 hits, 4 with another and higher-scoring best hit (the iterated search stops at the first level that aligns a query, so its seed is not always the best); Af293: 9 of 1,061 seeds change, 1-3 of 1,027 proteins differ in orthologous groups, KEGG ortholog, GO, EC, name, COG category or pathway |
| **Fungi-only database** | 1,156 / 1,204 | see below |

**Fungi-only database.** Upstream has no tool for it on eggNOG 7: eggNOG-mapper 3.0.0-beta6's `create_dbs.py` is the v2 script (it downloads eggNOG 5's `e5.proteomes.faa`, 9 GB, and `e5.taxid_info.tsv`, whose protein ids are not the integer ids of eggNOG 7's database), and eggNOG 7's data release ships no proteome FASTA or taxid table. A scratch build (not upstream's tool): `diamond getseq` of the installed `eggnog_proteins.dmnd`, kept for the proteins whose taxid `eggnog.db`'s `protein_names` table puts under Fungi (taxid 4751 in `eggnog.taxa.db`), then `diamond makedb`; ids unchanged, so `emapper.py --dmnd_db` annotates as before. Build 116 s + 63 s (load 20), 7,004,677 proteins (11.8 %), 3.15 G letters (14.6 %), **3.3 GB against 23.2 GB**; search 5.8-6.3 times less CPU, 339-385 s wall at a load of 20-33 (the 78 s annotation phase is unchanged and becomes a fifth of the run). Results against the whole database: Af293 (a fungus well covered by eggNOG): the same 1,061 seeds, 14 of them another fungal protein at the same identity, 1 protein's orthologous groups differ, no KEGG ortholog, GO term or EC lost. SSB000029.1: the same 22 seeds, 2 changed; **one protein whose best seed in the whole database is a bacterium (56.2 % identity) takes a fungal seed at 52.1 % and loses its 9 KEGG orthologs and 24 GO terms**, so 1 of 22 proteins loses function transferred from a non-fungal ortholog (the bacterial-like enzymes of BGCs are the proteins at stake; the E-values are those of the smaller database, lower, so a hit near the 0.001 cut-off can appear). The derived file would be a new setup step (`funsuite setup --tools eggnog`, pinned by the sha256 of the FASTA the installed database yields), a new `--dmnd_db`, and a change of the cache key.

## Options

- **A (T593 as built):** keep `sensitive` + `--iterate` on the whole database. Most sensitive; about 18 minutes per search.
- **B:** `--dmnd_sensmode default`: 2.2-2.7 times less. Loses the weakest seeds (1 of 22 here); Af293 is a best case, the unknown genomes (T441's held-out set) are where weak hits live, so measure it there first.
- **C:** `--dmnd_iterate no`: better-scoring seeds, but 4 of 22 seeds change; the saving is 3.1 times on 27 proteins and only 1.3 on Af293.
- **D:** a Fungi-only database: about 6 times less and the least memory; loses transfers from non-fungal orthologs (the case above) and needs the derived file at setup. Combined with B the search would take about a minute.
- **E:** B or D only for a fast "preview" run, the full database for the reported rows (two cache keys).

## Recommendation

A for the reported rows; D (or B) as an opt-in fast mode only after T441's held-out genomes show how many proteins lose a non-fungal seed. The user decides.

## Decided

The user's answer of 2026-10-30, **revised the same day** (the first answer, "Option E --dmnd_sensmode default + Fungi DB", an opt-in fast preview beside the whole-database search as the reported one, is replaced; no preview mode was ever built):

> "It's not a preview mode. should be the default mode --dmnd_sensmode default"
> "Fungi DB + default sens"
> "opt-in sensitive mode. DB must be only Fungi"

- **The default of every path** (CLI, Snakemake, web job): eggNOG-mapper searches the **Fungi-only DIAMOND database** at **`--dmnd_sensmode default`**. Its rows are the reported rows, not a preview.
- **An opt-in sensitive mode** keeps T593's search settings (`--dmnd_sensmode sensitive` with `--iterate`) **on the Fungi-only database too**: "DB must be only Fungi". **No code path searches the whole `eggnog_proteins.dmnd`** any more; it stays installed because the Fungi-only database is derived from it at setup and `emapper.py`'s annotation phase still reads `eggnog.db`.
- The opt-in is wired in the three paths, off by default: `funsuite bgc-annotate --eggnog-sensitive` (and `funsuite eggnog --sensitive`), `bgc_annotate.eggnog_mapper.sensitive` in the Snakemake config (`CONFIG_SECTION_KEYS`), and the web job's `eggnog_sensitive` JSON boolean with a launcher box (T405/T408 rules).
- The database scope and the sensitivity are in the cache key (so a tree searched on the whole database is searched once more) and are recorded in the run record, the annotator's summary (`search`), the web job's `metadata.parameters.bgc_annotate.eggnog_mapper` and on every row's qualifiers (`search_database` `fungi`, `dmnd_sensmode`).
- The cost is stated truthfully in the docs, the CLI help, the run log and the summary: function transferred from non-fungal orthologs is not found (measured here: 1 of 22 proteins of SSB000029.1 lost 9 KEGG orthologs and 24 GO terms; Af293 lost none), and an E-value is that of the smaller database.
- The pre-flight of `eggnog_mapper` and `funsuite eggnog` requires the derived database (missing: it fails naming `funsuite setup --tools eggnog`).

## Task (after the answer)

Record `## Decided`; build the chosen option in `TOOL_DEFAULTS["eggnog_mapper"]` (and, for D, a setup step), keep the options in the cache key, update `docs/bgc_annotate.md` §18 item 10. **Built: see Outcome.**

## Outcome

**What was built** (branch `t594-eggnog-fungi-fast-preview`).

- `src/funsuite_bgc_np/eggnog_fungi.py` (new): the Fungi-only database. The Fungi are the 1,748 taxa of `eggnog.taxa.db` whose lineage holds taxid 4751 and the 7,004,677 proteins `eggnog.db`'s `protein_names` gives them (11.8 % of 59,389,145); `diamond getseq` of the installed `eggnog_proteins.dmnd` keeps them in DIAMOND's order with their integer ids as titles, hashing and counting as it writes; `diamond makedb` of the helper env makes `eggnog_proteins.fungi.dmnd` (3,340,030,774 bytes). Every number is pinned (taxa, proteins, letters, the sha256 of the FASTA and of the file, builder version) and a difference installs nothing. `method` `funsuite-heuristic:eggnog-fungi-subset`. **It is part of `funsuite setup --tools eggnog`, not a tool of its own**: it is the only protein database the annotator searches, so one pre-flight name serves every caller (annotator, `funsuite eggnog`, web availability, Snakemake gate) and the data cannot be "ready" with the annotator unable to run; an installation made before T594 gets only this step (about 3 minutes, nothing downloaded, the 46 GB neither fetched nor checked again).
- `eggnog.py`: `asset_problems` / `manifest_problems` also check the manifest's `fungi_database` block and the file (a missing one fails naming `funsuite setup --tools eggnog`); `bootstrap_eggnog` derives it; `options(sensitive)`, `search_mode`, `emapper_command` (always `--dmnd_db <root>/eggnog_proteins.fungi.dmnd`), `run_emapper(settings=)`, `fungi_database_record`.
- `defaults.py`: `TOOL_DEFAULTS["eggnog_mapper"]` now `dmnd_sensmode` `default`, `database_scope` `fungi`, `database_taxid` 4751; `TOOL_DEFAULTS["eggnog_mapper_sensitive"]` = `{"dmnd_sensmode": "sensitive"}` (both `FIXED_SECTIONS`).
- `bgc_annotate/eggnog.py`, `annotator.py`, `runner.py`: `AnnotatorContext.options` / `run_bgc_annotate(annotator_options=)` carry the opt-in to the annotator; `describe` puts the options and the database's record (the FASTA's sha256) in the cache key; rows version 5 (every row carries `search_database`, `search_database_method`, `dmnd_sensmode`, `dmnd_iterate`); the summary's `search` block and the log say the search and its cost (`eggnog_fungi.SCOPE_NOTE`); `run_eggnog(sensitive=)` for the standalone command.
- Wiring: `funsuite bgc-annotate --eggnog-sensitive` (an error without `eggnog_mapper` in the run) and `funsuite eggnog --sensitive`; Snakemake `bgc_annotate.eggnog_mapper.sensitive` (`CONFIG_SECTION_KEYS`, `config/config.yaml`, parse-time refusal without the annotator, rule param, `run_bgc_annotate.py`, `EnsembleAnnotationStrategy`); web `eggnog_sensitive` (app.py JSON boolean refusal, `launch_pipeline_async`, `run_pipeline_worker`, `bgc_annotate_command`, `job_parameters`: `sensitive`, `options`, `database`), `api.ts`, and a launcher section (`HomePage.tsx`: `eggnog-sensitive-opt-in`, `w-4 h-4 shrink-0`, `min-h-6 py-0.5`, reset by Defaults and a replaced genome, sent only when ticked).
- Tests: `tests/test_eggnog_fungi.py` (new; the derivation on a tiny eggNOG with a stand-in `diamond`, every pin, an integration test against the installed data), `tests/test_annotation_eggnog.py` (options, arguments, `--dmnd_db`, qualifiers, cache keys, setup and pre-flight, the opt-in in every path), `tests/test_config_step_keys.py`, `tests/test_pipeline_runner.py`, `web/src/tests/frontendGuidelines.test.mjs` (the box, 19 mutants, the launcher-checkbox list).
- Docs: `docs/bgc_annotate.md` §18 (intro, items 3, 4, 5, 6, 7, 9, 10), `docs/data_dictionary.md` (§1.C parameters, §8 qualifiers and summary), `README.md`, `config/README.md`, `config/config.yaml`, `CLAUDE.md`, `NOTICE`, `docs/third_party_licenses.md`.

**Verified on this host** (Apple M5, 10 CPUs, 32 GB, other jobs running at load 10-14; the card's `ssb27` is the 27 BGC proteins of SSB000029.1):

| step | result |
|---|---|
| setup tool's derivation, 3 CPUs, scratch root with links to the installed 46 GB | 149 s; 7,004,677 proteins, 3,152,019,864 letters, FASTA sha256 `393b974f...` and file sha256 `d0626d32...` equal the pins and equal the T593 scratch build (3.3 GB, same bytes with 3 and 10 threads) |
| `funsuite bgc-annotate --annotators eggnog_mapper --cpus 4` on the 27 proteins, **default** (Fungi-only database, `--dmnd_sensmode default`) | 127 s wall, 370 CPU-s, DIAMOND 4.4 GB; 146 rows on 21 of 27 genes; cache key `b2934546...` |
| the same with `--eggnog-sensitive` (`--dmnd_sensmode sensitive`, still `--dmnd_db ...fungi.dmnd`) | 331 s wall, 1,069 CPU-s; 148 rows on 22 genes; cache key `187748e8...` (**distinct**) |

The default is 2.9 times less CPU than the sensitive search on the same database (T593's whole-database `sensitive` search was 7,316 CPU-s for these proteins: the new default is about 20 times less). The sensitive search finds one more gene (`SSB000029.1_g00200`: one `orthology_og` and one `cog_category` row), the weak seed T593 found only at the last step of the `sensitive` ladder; the default loses no other row (0 rows only in the default, 2 only in the sensitive). Every row of each run carries `search_database` `fungi`, `search_database_method` `funsuite-heuristic:eggnog-fungi-subset` and its own `dmnd_sensmode`; each run record names `--dmnd_db`, the databases list holds the Fungi-only record with the FASTA's sha256 and the summary's `search` says the mode and the cost. As the user asked in his last message, the new default was NOT compared with T593's whole-database search on `ssb27.faa` / `af293_1065.faa`: the rows lost against the whole database are T594's own measurements above (Af293 none, SSB000029.1 one protein: 9 KEGG orthologs and 24 GO terms).

Launcher render (headless Chrome 156, `funsuite view` of this branch, a staged FASTA): the new section sits between the CAZyme and Chemical Structure options, the checkbox is 16 x 16 px, its label row 24 px high at 1280 px, the status text is 12.33 px, the focus ring is the cyan pair (2 px, `focus-visible`), there is no sideways scroll at 390 px, and the screenshots are in light and dark. The Start button was disabled on that scratch server (its tools were not ready), so the request body was not read from the browser; `frontendGuidelines.test.mjs`, `tests/test_server.py`-style checks in `test_annotation_eggnog.py` and `job_parameters` pin it.

**Not done, noticed.** (1) The exports (`exports/*.tsv`, `.gff3`, GenBank) carry no search marker: the evidence rows, the report and the job's parameters do; a marker in the flat files would change every export's bytes. (2) `docs/bgc_annotate.md` §18 item 9's Af293 measurements are of the whole database at `sensitive` and say so. (3) The T441 held-out genomes are where the cost (function from non-fungal orthologs) would show; nothing here measured them.

## Verify

```
conda activate funsuite-bgc-np
python -m pytest tests/test_eggnog_fungi.py tests/test_annotation_eggnog.py -m "not integration" -q
ruff check src workflow tests
npm --prefix web test
# once, after pulling this change (an installation made before it only derives the Fungi-only database, about 3 minutes, no download):
funsuite setup --tools eggnog
# the new default, then the opt-in sensitive search (both on the Fungi-only database):
funsuite bgc-annotate results/SSB000029.1 --annotators eggnog_mapper --cpus 4
funsuite bgc-annotate results/SSB000029.1 --annotators eggnog_mapper --cpus 4 --eggnog-sensitive
# standalone, on a protein FASTA:
funsuite eggnog --fasta proteins.faa --output out/eggnog --cpus 4 [--sensitive]
```
