# T595 · Step 0: an input with a name and no taxon id is placed by an exact scientific-name lookup in the pinned NCBI Taxonomy

**Status:** done (t595-step0-exact-taxon-name-lookup, this commit; unit tier 9,757 passed, ruff 0, web tests and build, snakefmt and `snakemake -n` clean; real run of SSB000002.1 (combined, host models, offline) and the real golden test of SSB000002.1 (`combined`) passed; unverified: an ambiguous name against the real taxonomy (tested with a stand-in finder), the other two Starships' goldens re-run (the column of GOLDEN.tsv is the policy version only, their files are unchanged)).

**Feature:** Step 0 · Gene Prediction · lane Host models

Python · effort S · depends on: T566 (closeness order), T458 (`taxonomy.py`, `FUNSUITE_TAXDUMP_DIR`)

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, the spec section it names and the files under
**Files**. Board protocol as for every card: one task = one branch = one commit in its own worktree; never touch the main checkout,
`~/funsuite-demo/`, `third_party/` or port 8080; no download or configuration at run time (`funsuite setup` does all of it); a missing
binary, package, weight or database is a loud pre-flight failure, never a silent fallback; an upstream value carries
`method: upstream:<tool>@<version>`, a FunSuite rule `method: funsuite-heuristic:<name>`; every number lives in
`TOOL_DEFAULTS["gene_prediction"]`, and a change bumps the Step 0 policy version; reports written before the card load unchanged.

## Why this card exists

T566's closeness order (`same_species` > `same_genus` > `same_family` > `other`) needs the input's taxon. Starbase's SSB000002.1
records none (`Taxonomy-TaxID :: not written`, lineage `.`) although it records the organism, *Penicillium flavigenum*, so its order
was `unknown`: every organism equal, although the partition holds that very species' proteome (OrthoDB organism 254877_0, identity 1.0
to its own proteins). T566 left this as a follow-up that needed a decision.

**Decided (the user, 2026-10-30, as recommended):** when a Step 0 input records no NCBI taxon id, look its scientific name up
**exactly** in the pinned NCBI Taxonomy (`taxonomy.py`, `FUNSUITE_TAXDUMP_DIR`, `names.dmp`'s name classes). No fuzzy or partial match.
An unknown or ambiguous name (several taxids) stays `unknown`, and the record says how the taxon was found.

## Task

1. `related_species.taxonomy_scientific_name(name)`: `Taxonomy.find(name, classes=("scientific name",))`; the match is exact on the
   case-folded, single-spaced name. No synonym, no strain, no genus-only fallback.
2. `resolve_input_taxon(..., organism_name=)`: a recorded id always wins and the name is never looked up; with no id, one taxid is the
   taxon, none or several keep the order `unknown` with the reason; no name either is `none`.
3. `RelatedSpeciesRecord.taxon_source`: `record_taxid`, `name_lookup` or `none` (a report written before holds `the input record` and
   loads); new `taxon_name` (the name looked up) and `taxon_note` (why the order is `unknown`). Contract in `models.py`, `bgc.ts`,
   `docs/data_dictionary.md` §14.AB and `dataIngestion.test.mjs`.
4. The strategy passes the input's organism name (`read_hints(...).organism`: the GenBank `source` organism, as the guard reads it).
5. Policy 1.15.0.

## Files

`src/funsuite_bgc_np/gene_prediction/related_species.py` · `src/funsuite_bgc_np/gene_prediction/strategies.py` ·
`src/funsuite_bgc_np/consolidation/models.py` · `src/funsuite_bgc_np/defaults.py` · `web/src/types/bgc.ts` ·
`docs/data_dictionary.md` · `docs/gene_prediction.md` §5a · `tests/test_related_species_projection.py`

## Verify

```bash
python -m pytest tests/test_related_species_projection.py -q
FUNSUITE_TAXDUMP_DIR=third_party/taxdump python -m pytest tests/test_related_species_projection.py -m integration -k installed_taxonomy -q
```

## Acceptance

- SSB000002.1 ranks *P. flavigenum* first (integration test and the real run below).
- A name that is no taxon's scientific name, or is the scientific name of several taxa, leaves the order `unknown` and says why (tests).
- A recorded taxid is never overridden by the name (test).

Commit: `feat(gene-prediction): exact scientific-name lookup for an input with no taxon id (T595)`

## Outcome

**Built** (policy 1.15.0; spec `docs/gene_prediction.md` §5a *As built (T566)*, data dictionary §14.AB):

- `related_species.taxonomy_scientific_name`: `Taxonomy.find(name, classes=("scientific name",))`, exact on the case-folded, single-spaced name. `resolve_input_taxon(..., organism_name=, name_finder=)`: a recorded taxid always wins and the name is never looked up; with no taxid one match is the taxon, no match or several (a homonym) is `unknown` with the reason, no name is `none`.
- `RelatedSpeciesRecord.taxon_source` is now `record_taxid`, `name_lookup` or `none` (a report written before holds `the input record` and loads); new `taxon_name` and `taxon_note`. The strategy passes `read_hints(...).organism` (the GenBank organism the guard reads).
- Contract in `models.py`, `bgc.ts`, the dictionary and `dataIngestion.test.mjs`; the web golden reports regenerated; `GOLDEN.tsv` carries policy 1.15.0.

**Measured** (real, 2026-10-30, `funsuite gene-prediction --strategy combined --cpus 4 --use-host-models --offline`, the recorded NCBI responses of T564, 920 s, peak 8.1 GiB; compared with T566's run of the same command): SSB000002.1 (`Taxonomy-TaxID :: not written`, organism *Penicillium flavigenum*) is now taxon **254877** by `name_lookup`: closeness `ranked` (the partition holds 1 same species, 93 same genus, 116 same family, 1,215 other; T566: `unknown`, 1,425 equal). Of the 11 complete intact projected models, **5 come from *P. flavigenum*'s own proteome (`same_species`, identity 1.0000 and 0.9530 among them) and 6 from the genus** (T566: all 11 `unknown`); all 11 lie over kept genes (protein evidence only), so 0 are adopted: **the gene set is the same 10 genes and the GFF3 is byte for byte T566's**. The real golden test of SSB000002.1 (`combined`, the real command, 885 s) passed. Exact names on the real taxonomy: `Penicillium flavigenum` 254877, `penicillium  flavigenum` 254877 (case and spacing), `Penicillium flavigen` nothing (no partial match), `Penicillium roqueforti` 5082.

**Not done / follow-ups:** the sample sheet's `taxon` column still does not reach the guard (T566 follow-up 2); no ambiguous name was met in the real taxonomy (the case is tested with a stand-in finder).
