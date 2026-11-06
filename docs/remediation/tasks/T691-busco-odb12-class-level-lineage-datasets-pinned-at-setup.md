# T691 · BUSCO odb12 class-level lineage datasets pinned at setup as the conserved-single-copy reference

**Status:** done (branch t691-busco-lineages-setup-asset, tip of the branch; the setup asset, the pins, the pre-flight and the lineage selection are built and checked live on all five real datasets, 61 unit tests green; the annotator that reads them is T692; HMMER is pyhmmer, so `workflow/envs/self_resistance.yaml` is not made; nothing is wired into `required_tools_for_step` yet, which is T692's)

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

Built 2026-11-04 on `vr-pack-base`. The asset half of the duplicated-core-gene criterion; the search itself and the annotator are T692.

**What was verified upstream before anything was coded** (BUSCO data server, 2026-11-04):

- `https://busco-data.ezlab.org/v6/data/file_versions.tsv` (the `/v5/data/` path serves the same 106,586 bytes, md5 `dadbe48e909083f816eab8efb874bc34`; BUSCO's site names `/v6/data/lineages/` for manual downloads) has five columns (name, dated version, md5, domain, category) and 1,190 lineage rows. The five datasets are all `odb12.2`, version **2026-05-13**, md5 `4448c3ca...` (Eurotiomycetes), `6d0888ea...` (Sordariomycetes), `4a4eb2de...` (Dothideomycetes), `49532d0a...` (Leotiomycetes), `523ea0ca...` (Ascomycota). `odb12` and `odb12.2` of one lineage are different rows (odb12: 2026-05-22).
- The archive is `lineages/<name>.<version>.tar.gz` and the server's md5 is the md5 of that archive (all five matched after download). Sizes: Eurotiomycetes 647,809,739; Sordariomycetes 945,811,754; Dothideomycetes 569,992,172; Leotiomycetes 402,561,200; Ascomycota 1,669,088,161 (4.2 GB; 8.8 GB unpacked, 35,753 files).
- Each archive unpacks to `<name>/` with `dataset.cfg`, `hmms/<id>at<taxid>.hmm` (HMMER3/f written by HMMER 3.4; the `NAME` is the numeric part of the id), `prfl/*.prfl`, `scores_cutoff` (marker, bit-score cutoff), `lengths_cutoff` (marker, length, sigma), `links_to_ODB12.2.txt` (marker, OrthoDB description, URL), `refseq_db.faa.gz`, `ancestral`, `ancestral_variants`, `info/`. **The marker counts of the card are reproduced from the datasets themselves**, not only from the list: 3,424 / 3,876 / 4,064 / 3,933 / 2,557, equal to `dataset.cfg` `number_of_BUSCOs` and to the number of profiles, `prfl` files and `scores_cutoff`, `lengths_cutoff` and links lines. NCBI taxids 147545 / 147550 / 147541 / 147548 / 4890 equal `ncbi_taxid` and the `at<taxid>` suffix, and are the taxa of the pinned NCBI Taxonomy (checked against the installed taxdump).
- **Licence: CC BY-ND 4.0**, from three sources read on the day: the data server's own `LICENSE`, busco.ezlab.org and the AWS Open Data registry (which adds that any use for analyses in a publication or product must cite the paper). The ND term forbids distributing a modified copy, so the datasets are installed byte for byte, never edited or shipped, and the tests use synthetic datasets. OrthoDB's own help page states no data licence (not found, said so in `docs/third_party_licenses.md`). Flagged for decision 13's review.
- The data server serves **0.3 to 0.8 MB/s per connection** (the same host reaches 30 MB/s elsewhere); five parallel connections add up, so a single-stream setup of 4.2 GB takes one to three hours. This is the one cost to decide on (below).

**Decision: pyhmmer, not a new environment.** The datasets' profiles are HMMER 3.4 files. pyhmmer (>= 0.12, `environment.yml`; HMMER 3.4 since 0.10) is HMMER's own C code, is already in the root environment where the `bgc_annotate` rule runs, and `catalytic_integrity`, `icsbgc` and Step 0's Pfam scan already run it in process. A `hmmsearch` binary in `workflow/envs/self_resistance.yaml` would add an environment, a `FUNSUITE_*_ENV` variable, a subprocess and output parsing for the same numbers. The per-marker cutoffs are BUSCO's `scores_cutoff` / `lengths_cutoff` files, not cutoffs embedded in the HMMs, so the caller applies them either way (`read_scores_cutoff`, `read_lengths_cutoff`). `test_hmmer_is_pyhmmer_in_the_root_environment_and_no_new_environment_exists` records it.

**What changed.**

- `src/funsuite_bgc_np/busco_lineages.py` (new): the pins loader, the resumable download (`.part`, `Range`), the safe unpack (regular files and directories under `<name>/` only), the builder's assertions, the manifest, `check_busco_lineages_health` (sizes and the tree on a run), `deep_problems` (every sha256, hooked into `DEEP_SHA256_CHECKS` so `funsuite setup` and `--check-only` run it), `bootstrap_busco_lineages`, the readers for T692 (`lineage_dir`, `marker_ids`, `hmm_path`, `read_scores_cutoff`, `read_lengths_cutoff`, `read_marker_descriptions`, `read_dataset_cfg`) and **`select_lineage` / `select_lineage_for_taxid`**.
- `src/funsuite_bgc_np/resources/busco/lineages.yaml` (new): the five pins (dated version, md5, size, sha256, markers, taxid, and the unpacked tree's file count, bytes, listing digest and content digest) and where each was read.
- `src/funsuite_bgc_np/setup_tools.py`: `SetupStep("busco_lineages")` (no env, no helper, no `requires`), `KNOWN_TOOLS`, the health branch, the bootstrap branch, `DEEP_SHA256_CHECKS`. `tool_assets.py` docstring. Asset root `FUNSUITE_BUSCO_LINEAGES_DIR` (default `third_party/busco_lineages`) through `tool_asset_root`.
- Docs: `README.md` (tools table, setup bullet, asset-root row, pre-flight row), `CLAUDE.md` (asset-root entry), `NOTICE`, `docs/third_party_licenses.md`.
- Tests: `tests/test_setup_busco_lineages.py` (61 unit tests, 3.5 s in all, and one `integration` test against the installed NCBI taxonomy), `tests/busco_lineages_testkit.py` (synthetic datasets with real pyhmmer-built profiles), and a row in `ASSET_ROOTS` of `tests/test_tools.py`.

**Selection.** The sample's NCBI lineage is walked from the taxon upwards; the first ancestor with an installed dataset decides, so a finer dataset added later is only a new pin row. `LineageChoice.status` is `class_level` or one of three fallbacks, each to `ascomycota_odb12.2` with the sentence in `reason` and never an error: `fallback_class_has_no_set` (in Ascomycota, no class set: Saccharomycetes, Pezizomycetes ...), `fallback_outside_ascomycota` (`in_ascomycota` false), `fallback_lineage_not_resolved` (no taxid, deleted or unknown). `LineageChoice.record()` is what a report would record.

**Verified live (scratch only, `$SCRATCH/t691/`, never the main checkout).** (a) Real HTTP: a 239 MB partial of Leotiomycetes resumed with a `Range` request, finished and was installed by `build_installation` in 211 s (163 MB at about 0.8 MB/s, then 6 s to unpack and verify). (b) All five real archives, through the real `bootstrap_busco_lineages` and a local mirror standing in for the server: 38 s to unpack, assert and verify the five (17,000 profiles opened with pyhmmer), run-time pre-flight 0.8 s, deep sha256 12 s for 8.8 GB, a second bootstrap kept everything. (c) `funsuite setup --check-only --tools busco_lineages` on that installation: `ready`, exit 0. A flipped bit in one profile: `--check-only` exit 1 naming the dataset; a truncated `scores_cutoff`: the run-time pre-flight fails naming the counts and the command; the repair re-downloaded and re-unpacked only the two damaged datasets. (d) Selection against the installed taxdump of 2026-10-01: Af293, *A. fumigatus*, *T. rubrum* -> Eurotiomycetes; *F. graminearum*, *M. oryzae*, *N. crassa* -> Sordariomycetes; *Z. tritici* -> Dothideomycetes; *B. cinerea* -> Leotiomycetes; *S. cerevisiae*, *C. albicans* -> Ascomycota (no class set); *C. neoformans* -> Ascomycota (outside); unknown taxid and no taxid -> Ascomycota (unresolved).

**Not verified / left.** The real server end to end in one run (the five downloads were made with a parallel `curl` to compute the pins; only Leotiomycetes went through the setup code over HTTP). A Linux or Intel Mac run of the installer (it is pure Python and the pyhmmer wheel exists for both; not run). Nothing requires `busco_lineages` yet: `required_tools_for_step` and the annotator's `required_tools` are T692's, so a user who has not run `funsuite setup --tools busco_lineages` is not blocked before T692 exists. A plain `funsuite setup` now installs the 4.2 GB.

**Follow-ups noticed.** (1) Download speed: a segmented download over four connections (a `Range` per segment, each resumable, then concatenated and checked by the same md5/sha256) would cut the 1 to 3 hours to about 30 minutes at the speeds measured; not built, not asked. (2) A lean install (`hmms/`, `scores_cutoff`, `lengths_cutoff`, `dataset.cfg`, the links file: 68 % of the bytes) would save 2.7 GB, but the dataset is then no longer BUSCO's own layout; the choice was whole datasets, byte for byte. (3) The deep check names the dataset that differs, not the file (the pins carry one content digest per dataset, not per file).
