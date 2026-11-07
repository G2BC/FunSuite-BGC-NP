# T470 · Chemical Classification: BGC-MAC and CHAMOIS read the core extent; Steps 4 and 5 record the scope they carry

**Status:** done (t330-t217-t470-t748-backend-follow-ups, commit `T470` of this branch; option B built: the scope is carried (`structure_gene_scope`, item 3) and nothing else; items 1, 2, 4 and the real-run part of 5 are NOT built by the user's decision: no `--gene-scope` option, no core GenBank slice; verified with unit tests over synthetic Chemical Structure reports, old reports load, the web contract tests and build pass; not run on a real Af293 tree)

**Feature:** Chemical Classification, Bioactivity & Properties (BGC Mining output they read)

Python and web · effort M · depends on T443 part (b) (`ConsolidatedBGC.core`, `--gene-scope`, `docs/bgc_mining.md` §4.2.2) · board decision 56 ("Steps 3-5 consume the core, with a config switch back to the envelope") · parallel work: T455 (decision 55, BGC-MAC retired from the web and opt-in on the CLI) edits the same files

## Decided (the user, 2026-11-07, board decision 84)

- "B": only carry the scope. No `--gene-scope` option for Chemical Classification and no core GenBank slice: CHAMOIS and BGC-MAC keep reading the envelope's slice, and the guides say so plainly (`docs/chemical_classification.md` §2.4e, `docs/bioactivity_properties.md` §2.3). Chemical Classification and Bioactivity & Properties copy the Chemical Structure record's `metadata.gene_scope` into their own records, the way T230's `carried_route` carries the route (`null` for a Chemical Structure report written before T443 part b, never inferred).

## Outcome

- **Built (item 3 only):** `StructureGeneScope` (`consolidation/models.py`: `requested`, `used`, `genes`, `core_rule_version`, `core_status`, `reason`), `tool_scope.RouteCarry.gene_scope` and `carried_route` (reads `metadata.gene_scope` of a Chemical Structure record, or `structure_gene_scope` of a Chemical Classification record; a value that is not a `StructureGeneScope` is `None`), the field `structure_gene_scope` on `ChemicalClassification` and `BioactivityProperties` (null by default: an older report loads), and, following T230, the TSV's last column in both files (the word `used`: `core` / `envelope` / `N/A`; the reason and counts stay in the record). Bioactivity & Properties gets it through the Chemical Classification record when that is the report it reads, as the route and `structure_scope` are. The curated compounds' records and the two benchmarks do not carry it (their structures are not made from the BGC's genes, or are the same scaffold the BGC record already describes).
- **Not built, by the user's decision:** the core GenBank slice (`consolidated/clusters/<id>.core.gbk`), `ChemicalClassifier._find_bgc_genbank` choosing it, `funsuite chemical-classification --gene-scope`, `chemical_classification.gene_scope` in `CONFIG_SECTION_KEYS`, the web job's recording of a scope for these steps, the empty-core-never-classified-on-the-envelope rule and the Af293 real run. BGC-MAC and CHAMOIS (both opt-in, both skipped for a BGC antiSMASH did not predict) keep reading the region GenBank of the envelope; `structure_gene_scope` describes the SMILES (ClassyFire, NP-Classifier) and never the genes those two read. A test pins that the `chemical-classification` parser rejects `--gene-scope`.
- **Contract:** `models.py` -> `web/src/types/bgc.ts` (`StructureGeneScope`; no component reads it) -> `docs/data_dictionary.md` §9 and §10 (record rows and the two TSV tables, 29 and 22 columns now) -> `web/src/tests/dataIngestion.test.mjs` (a block of the three places; a mutant that drops the field from `bgc.ts` fails it).
- Docs: `docs/chemical_classification.md` §2.4e (what Chemical Classification does about the scope, in plain words) and the TSV paragraph, `docs/bioactivity_properties.md` §2.3 and the TSV paragraph, `README.md`, `CLAUDE.md`.
- Tests: `tests/test_chemical_classification.py` `TestGeneScopeInChemicalClassification`, `tests/test_bioactivity_properties.py` `TestGeneScopeInBioactivityProperties`, the TSV column lists of both files.

## Why this card exists

T443 part (b) makes the core extent the default input of **Chemical Structure** (`funsuite chemical-structure --gene-scope`, Snakemake `chemical_structure.gene_scope`, the web job's default). It stopped there on purpose, so that part (b) stays a coherent, green piece:

- **Chemical Classification's BGC-level tools read a region GenBank, not the gene list.** BGC-MAC (`bgc_mac_map.py`) and CHAMOIS (`chamois.py`) take `consolidated/clusters/<id>.gbk` (the slice the consolidation cuts over the envelope's span, T108, `ChemicalClassifier._find_bgc_genbank`) or an antiSMASH region file. Reading the core means cutting a GenBank to the core's extent, and a core with several runs (`BGC_050` on Af293, `BGC_002`) has no single span: both tools read `records[0]` of one file. Part (c) splits such a component, after which a core is one run (or a run per BGC); until then the slice would have to include the genes between two runs.
- **ClassyFire, NP-Classifier and Bioactivity & Properties read the SMILES** of Chemical Structure, which is made from the core by default, so they already follow its scope; but their reports do not say which scope the SMILES was made under (the Chemical Structure record's `metadata.gene_scope` is not carried).
- The **consensus class** (`consensus_class`, the rule-based class `funsuite_rule_based_class` and the MIBiG hit class) is the envelope's.

## Task

1. After T443 part (c): cut a GenBank slice to the core extent of each BGC (`consolidated/clusters/<id>.core.gbk`, or one record per run), written by the consolidation next to the envelope's slice with the same `cluster_slice_mismatch` check, and make `ChemicalClassifier._find_bgc_genbank` pick it for `--gene-scope core`. Keep BGC-MAC and CHAMOIS on the envelope's slice for `--gene-scope envelope` and for a report with no core. Decide first, with the PI, what a core of several runs means for these two tools (the slice over the hull, one record per run, or the longest run): it is a modelling choice, not a code detail.
2. `funsuite chemical-classification --gene-scope {core,envelope}` (default `core`; `chemical_classification.gene_scope` in `CONFIG_SECTION_KEYS`, checked at parse time; the web job runs the default and `metadata.parameters.chemical_classification.gene_scope` records it), recorded per record in `metadata.gene_scope` as Chemical Structure does (`{requested, used, genes, core_rule_version, core_status, reason}`) and summarised in the report's metadata.
3. Steps 4 and 5 **carry** the scope of the structure they classify and score (the T230 `carried_route` pattern: copied from the Chemical Structure record, `null` for a report written before T443 b, never inferred), so a classification of a core-made SMILES says it was.
4. Bioactivity & Properties needs no option (it reads no gene), only the carried scope.
5. Docs: `docs/chemical_classification.md` §2.4e and `docs/bioactivity_properties.md` §2.3 (written by part (b) as "what is not done"), the data dictionary §9 and §10, `config/README.md`. Tests: a synthetic BGC whose core differs from its envelope (CHAMOIS and BGC-MAC asked about the core slice, with the tools replaced by recorders), the Snakemake key, the CLI default, the carried scope over old and new reports; a real run on Af293 with the tools that run on this host (`--chamois`).

## Acceptance criteria

- An envelope run is byte-identical to the base but for `metadata.gene_scope`; an old report (no core) is read whole and says so.
- A BGC with an empty core says why in each Step 4 record, never classified on the envelope silently.
- The numbers a reader sees equal the report's (`metadata.gene_scope` counts, checked on Af293 and Rickiella).

## Board review (2026-11-04)

Unblocked: T443 (c) is done. Both readers are opt-in (CHAMOIS; BGC-MAC, retired from the web by decision 55) and both skip a BGC antiSMASH did not predict (T631, T634). The cheap, honest piece is item 3 (carry Chemical Structure's `metadata.gene_scope` into the records, like `carried_route`); ask the user before building core slices for two opt-in tools.
