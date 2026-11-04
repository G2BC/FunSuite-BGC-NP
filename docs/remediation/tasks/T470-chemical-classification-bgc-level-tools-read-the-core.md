# T470 · Chemical Classification: BGC-MAC and CHAMOIS read the core extent; Steps 4 and 5 record the scope they carry

**Status:** todo (split off from T443 part b, 2026-10-28; needs part (c)'s split, or a decision on a core with several runs)

**Feature:** Chemical Classification, Bioactivity & Properties (BGC Mining output they read)

Python and web · effort M · depends on T443 part (b) (`ConsolidatedBGC.core`, `--gene-scope`, `docs/bgc_mining.md` §4.2.2) · board decision 56 ("Steps 3-5 consume the core, with a config switch back to the envelope") · parallel work: T455 (decision 55, BGC-MAC retired from the web and opt-in on the CLI) edits the same files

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
