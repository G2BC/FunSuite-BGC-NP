# T356 · MASPR's protein lookup reads a gene translation that nothing fills (`_extract_gene_translation`)

**Status:** done (t356-maspr-reads-the-harvested-protein-only, this commit; the claim verified first (no producer of `GeneFeature.annotations` writes `translation`, 0 of 2,248 genes of five real consolidated reports carry one); `_extract_gene_translation` and `MasprRunner._gene_protein` removed, MASPR and PARAS read the harvested parent CDS only; the MASPR and PARAS tests feed the protein through the antiSMASH harvest; 5048 unit tests pass, ruff 0; live A/B `funsuite chemical-structure --engine maspr` on a copy of the demo NC_007199.1 with the real `funsuite-maspr` driver: the same 6 protein queries (9 A domains expected) in one driver process and the same report, 5 MASPR calls and 1 upstream refusal, every output file identical but for `created_at` and the tree path; not run: `funsuite maspr` standalone and `--paras` live (same helper, unit-tested); follow-up card T366)

**Feature:** Chemical Structure (cleanup noticed by T309)

Chemical Structure / MASPR · effort S · depends on: T261 · spec: decision 34 (`GeneFeature.annotations` holds CoreFinder's labels only since T261)

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md` and the files listed under **Files**.

## Why this card exists (noted by T309, 2026-10-21, base `origin/main` 5769ba7)

`StachelhausNnRunner._extract_gene_translation` (`src/funsuite_bgc_np/chemical_structure.py`) reads
`GeneFeature.annotations["translation"]`, and `MasprRunner._gene_protein` asks it first for a gene's protein before
the parent CDS translation of the antiSMASH harvest (`harvested_proteins`). No producer has ever written a
`translation` key into `GeneFeature.annotations` (since T261 the field holds CoreFinder's labels only), so in a real run
the first branch is always empty and MASPR's protein window always comes from the harvest. Only the unit tests fill the
key by hand (`tests/test_chemical_structure.py`, the MASPR tests that build `GeneFeature(annotations={"translation":
...})`), so they exercise a path the pipeline never takes. T309 did not touch this area (its card asked to remove or
rewire it only if the area was touched).

## Task card

Files: `src/funsuite_bgc_np/chemical_structure.py` (`_extract_gene_translation`, `MasprRunner._gene_protein`),
`tests/test_chemical_structure.py` (the MASPR tests that set `annotations["translation"]`), `docs/chemical_structure.md`
§4.3 if it mentions the consolidated translation.

Do:
1. Remove `_extract_gene_translation`; `_gene_protein` returns the harvested parent CDS translation (or `None`).
2. Rewrite the MASPR tests to give the protein through the antiSMASH harvest (`antismash_data` entries with `protein`),
   as a real run does; keep every assertion about windows and retries.
3. A/B on the demo NC_007199.1 with `--engine maspr` is optional (MASPR needs `funsuite-maspr`): the calls must be
   identical, since the removed branch never fired.

Verify:

```bash
python -m pytest -m "not integration" -q tests/test_chemical_structure.py && ruff check src workflow tests
```

Done when: no code reads `GeneFeature.annotations["translation"]` and the MASPR tests feed proteins the way the
pipeline does.

## Outcome

**The claim, verified before anything was removed (2026-10-21, base `origin/t355-ripp-hunter-says-why-it-did-not-run`
cb194fa).** `GeneFeature.annotations` has one writer in `src/` and `workflow/`: `consolidation/etl.py`, which writes
`corefinder_role` and `corefinder_function`; the merger builds every `GeneFeature` without `annotations`, the parsers' own
`RawBGC.gene_annotations` (antiSMASH and CoreFinder: `is_core`, `is_tailoring`, `function`) go into `ToolEvidence.metadata`
only, and neither the server merge nor any Snakemake script writes the field. Every other reader of a `"translation"` key in
`src/` and `workflow/` reads a GenBank qualifier, except `mibig_blast.collect_bgc_cds_proteins`'s last source, which reads
`RawBGC.gene_annotations[...]["translation"]` that no parser fills either (a different field and module: card T366). On
the real reports of this host (the demo `~/funsuite-demo/results{,-full}/NC_007199.1`, and `GCF_000219625.1`,
`GCF_000585535.1`, `Rickiella_edulis` of the main checkout) 0 of 2,248 consolidated genes carry a `translation` in
`annotations`.

**What changed.**

- `src/funsuite_bgc_np/chemical_structure.py`: `StachelhausNnRunner._extract_gene_translation` and
  `MasprRunner._gene_protein` are gone (the first had one caller, the second). `MasprRunner._gene_groups` takes the
  protein straight from `harvested_proteins` (which already strips and drops an empty one) and no longer takes the BGC;
  `locus_proteins` (PARAS, T243: "the proteins MASPR is sent") does the same and lost its `bgc` argument (its two callers
  updated); the `GeneFeature` import went with them. The docstrings say the harvest is the one source.
- `tests/test_chemical_structure.py`: `mock_nrps_bgc` carries no translation any more; `NRPS_GENE_PROTEINS`,
  `protein_harvest` (a harvest entry per catalytic domain the extractor isolates from the BGCs, same id, span and strand,
  each with `protein`) and `with_protein_harvest` (patches `AntiSmashHarvester.harvest_domains` for `process_sample` and
  `funsuite maspr`) feed every MASPR test the protein the way a run does; every assertion about windows, retries, the
  plan, the one driver process and the route is unchanged. `test_without_any_protein_the_bare_antismash_feature_is_sent`
  now gives the gene a hand-filled `annotations["translation"]` and checks it is not read (the bare feature is sent) and
  that both helpers are gone. The T167 MASPR test (`test_maspr_is_not_asked_about_a_wrong_window_of_the_protein`) puts the
  protein on its harvest entry; the other T167 tests keep their hand-built genes' `annotations["translation"]`, which only
  illustrates the removed slice and is read by nothing.
- `tests/test_chemical_structure_paras.py`: `nrps_bgc()` has no translation; `GA_HARVEST` (gene GA's two A domains with
  `protein`) is given to `predict_bgc` and to `process_sample` (patched harvest). Without it
  `test_the_paras_warning_reaches_the_record_and_the_report_once` still passed, but on a "no protein" warning instead of the
  count mismatch it is about; it now tests the mismatch again.
- `docs/chemical_structure.md` §4.3 (which sequence is sent) and the PARAS section, `docs/data_dictionary.md`
  (`ADomainFeature.sequence` and `metadata`): the protein is the harvested parent CDS translation only. The dictionary also
  said that harvested A-domain records "carry `protein`"; no record does (the harvest keeps it, by design), so the sentence
  now says so.

**Verified.** `python -m pytest -m "not integration" -q` (root env, `PYTHONPATH` = the worktree): 5048 passed, 80
deselected, 0 failures; `tests/test_chemical_structure.py` + `tests/test_chemical_structure_paras.py`: 252 passed;
`ruff check src workflow tests`: 0. Live A/B, run alone (nothing heavy running): `funsuite chemical-structure <copy>
--engine maspr --skip-bgc-map` on two copies of the demo `NC_007199.1` (consolidated report, antiSMASH JSON and GenBanks,
FunBGCeX), base code (`git archive` of cb194fa) against the branch, `FUNSUITE_MASPR_ENV=~/miniforge3/envs/funsuite-maspr`,
the real driver and model (12.8 to 14.9 s, 5.7 GB peak): `MasprDriver.ask` was called once on each side with the same 6
protein queries (9 A domains expected, 9 follow-up windows), and every output (`chemical_structure.json`,
`stachelhaus_nn_predictions.tsv`, `structure_routes.tsv`, `fungi_bgc_consolidated_with_structures.json`, the 5 hint SVGs)
is byte-identical except `chemical_structure.json`'s `created_at` and the paths of the two trees: 5 MASPR calls (Pro, Ala,
Trp, Trp, Ala) and 1 upstream refusal (`No A-domains found in the input sequence.` on AFUA_6G08560).

**Not verified.** `funsuite maspr` (standalone) and `--paras` were not run live; both go through the same helpers
(`_gene_groups`, `locus_proteins`) and are covered by the unit tests above.

**Follow-up.** T366: the MIBiG search's last protein source reads `RawBGC.gene_annotations[...]["translation"]`, which no
parser fills.
