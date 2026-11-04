# T691 · BUSCO odb12 class-level lineage datasets pinned at setup as the conserved-single-copy reference

**Status:** todo (imported 2026-11-04 from the Claude Science pack as pack id T681, decision 79)

**Feature:** BGC Annotate (Step 2) · resistance submodule · setup asset (`funsuite setup --tools busco_lineages`)

The asset half of the duplicated-core-gene criterion (T692). It replaces FunARTS's phylum-level set with a
class-level one, which is the single change that most improves the criterion's resolution.

## Why this card exists

The duplication criterion needs a definition of "essential". In fungi the pinnable options are limited, and the
best of them is better than what FunARTS ships.

## Evidence

Read from the BUSCO data server's current lineage list, dated **26 May 2026** (`resistance_review.md` §5.6):

| Lineage dataset | Markers |
|---|---|
| `fungi_odb12.2` | 1,019 |
| `ascomycota_odb12.2` | 2,557 |
| `eurotiomycetes_odb12.2` | 3,424 |
| `sordariomycetes_odb12.2` | 3,876 |
| `leotiomycetes_odb12.2` | 3,933 |
| `dothideomycetes_odb12.2` | 4,064 |
| `ascomycota_odb10` (what **FunARTS** ships) | 1,706 |

- The BUSCO data server publishes a **`file_versions.tsv` manifest giving a dated version and an MD5 for every
  lineage dataset**, so each set is pinnable exactly as the project's rule 2 requires.
- Moving from FunARTS's phylum-level 1,706 markers to a class-level odb12.2 set roughly **doubles to triples**
  the conserved single-copy genes available as candidate targets in Pezizomycotina. Four of FunARTS's own
  thirteen positive controls were missed, and the coarse core set is the review's explanation.
- The upstream ortholog resource is **OrthoDB v12** (Tegenfeldt et al. 2024, *NAR*, doi:10.1093/nar/gkae987).
- **BUSCO markers are a proxy for essentiality, not essentiality**, and the card must say so. Experimentally
  determined fungal essential-gene sets exist — the *A. fumigatus* conditional-promoter study (Hu et al. 2007,
  *PLoS Pathogens*, doi:10.1371/journal.ppat.0030024), the *C. albicans* GRACE collection (Roemer et al. 2003,
  doi:10.1046/j.1365-2958.2003.03697.x), the *S. cerevisiae* deletion collection (Giaever et al. 2002,
  *Nature*, doi:10.1038/nature00935), aggregated by DEG (Luo et al. 2020, doi:10.1093/nar/gkaa917) and exposed
  by FungiDB/VEuPathDB (doi:10.3390/jof4010039; doi:10.1093/nar/gkab929) — but **none is distributed as a
  pinned, redistributable, licence-verified flat file**, so none may be vendored under the project's rule 4.
  Experimental essentiality is therefore a manual annotation on T693's curated panel, not a bulk asset.

## Task

1. A `SetupStep` `busco_lineages` installing the lineage datasets for the classes in FunSuite's declared scope
   — Eurotiomycetes, Sordariomycetes, Dothideomycetes, Leotiomycetes — plus `ascomycota_odb12.2` as the
   fallback, each pinned by the **dated version and MD5 from `file_versions.tsv`** and additionally by size and
   a locally computed sha256. Nothing is fetched at run time.
2. A lineage-selection function mapping the sample's taxonomy (the pinned NCBI taxdump) to the most specific
   installed dataset, falling back to `ascomycota_odb12.2` and recording which was used and why. A sample whose
   class has no installed set is **not** an error: it uses the fallback and the run says so.
3. HMMER 3.4 pinned in the annotator's env (osx-arm64 build available; no Rosetta).
4. The licence of the BUSCO datasets recorded in `docs/third_party_licenses.md` and `NOTICE`, verified from the
   upstream source at implementation time.
5. The manifest records, per dataset, the lineage name, the dated version, the MD5, the marker count and the
   date read — and the marker counts above are asserted by the build, so a silent upstream change fails loudly.

## Files

`src/funsuite_bgc_np/setup_tools.py`, `src/funsuite_bgc_np/busco_lineages.py`,
`src/funsuite_bgc_np/resources/busco/` (manifest and selection table), `src/funsuite_bgc_np/tool_assets.py`,
`workflow/envs/self_resistance.yaml`, `docs/third_party_licenses.md`, `NOTICE`,
`tests/test_setup_busco_lineages.py`.

## Acceptance

`funsuite setup --tools busco_lineages` installs the five datasets from pinned assets and `--check-only`
reports them ready; the manifest reproduces the marker counts above; a Eurotiomycetes sample selects
`eurotiomycetes_odb12.2` and an unlisted class falls back to `ascomycota_odb12.2` with the reason recorded; a
corrupted dataset is a loud pre-flight failure.

Verify: `python -m pytest -m "not integration" -q`; `ruff check src workflow tests`; `npm --prefix web test`; `npm --prefix web run build` (web cards only).

## Board import (2026-11-04)

Imported by the board on 2026-11-04 (decision 79). The pack's provisional ids moved by ten, because T667 and T668 were already board cards: pack T681 is board **T691**, and every pack id in this file is the board's. The pack's README, the two reviews and the measured tables are in [`../claude_science_pack_2026-11-04/`](../claude_science_pack_2026-11-04/README.md); `effector_review.md` and `resistance_review.md` are the reviews the card cites.

pyhmmer (HMMER 3.4's own bindings, already in the root environment and run in process by `catalytic_integrity` and `icsbgc`) is an alternative to a new environment with the `hmmsearch` binary; choose one, say why, and keep the per-model score cutoffs of the lineage dataset either way. Read the BUSCO datasets' licence from the BUSCO / OrthoDB source before anything is pinned.

## Decided

(empty until the user decides)

## Outcome

(empty until the card is run)
