# T678 · PHI-base 4.19 pinned at setup as a virulence-phenotype reference set

**Status:** todo (imported 2026-11-04 from the Claude Science pack as pack id T668, decision 79)

**Feature:** BGC Annotate (Step 2) · virulence submodule · setup asset (`funsuite setup --tools phibase`)

The asset half of the highest-value addition in the E-track. It follows the `refhits` pattern (T270): a pinned
download at `funsuite setup`, a DIAMOND database built locally, a licence record, and a standalone
`funsuite phibase` command. The annotator that searches it is T679.

## Why this card exists

PHI-base is the only large, manually curated, experimentally grounded, openly licensed resource that covers both
plant- and animal-pathogenic fungi, and it is the **only defensible machinery on the human/animal track**
(`effector_review.md` §5.1, §5.7). It is also an ideal pinnable asset: one static CSV at an immutable git tag.

## Evidence

Read from the upstream repository `PHI-base/data` on 2026-11-04:

- Tag `PHIbase_release_v4.19`, published **2026-03-05**; release notes record 168 additional curated articles,
  353 pathogen genes and 614 interactions over 4.18.
- Release file `releases/phi-base_v4-19_2026-02-27.csv`, **40,398,816 bytes**.
- Repository licence field **CC-BY-4.0** — compatible with FunSuite's rule 4 (no copyleft or unlicensed data
  vendored) and with the project's existing CC BY 4.0 references (MIBiG, Swiss-Prot).
- Content measured from that file, with the 341 distinct pathogen species taxids resolved to NCBI lineages:
  24,123 interaction records, 10,968 distinct protein identifiers, 348 distinct pathogen species; Bacteria
  12,083 interactions; **Pezizomycotina 8,523 interactions over 4,447 proteins in 126 species**; other Fungi
  2,512; Oomycetes 432.
- The PHI-base 5 export in the same repository (`ensembl/phibase5_interactions_export.csv`, 661,435 bytes) holds
  **2,396** interaction rows over 27 columns — two orders of magnitude smaller than PHI-base 4 today. **Pin 4.19
  now; follow 5.x** (T-later).
- Citations: Urban et al. 2024, *Nucleic Acids Research*, doi:10.1093/nar/gkae1084; earlier descriptions
  doi:10.1093/nar/gkz904 (2019) and doi:10.1093/nar/gkab1037 (2021).

## Task

1. A `SetupStep` `phibase` in `setup_tools.py` with a `TOOL_ENVS` entry and a `KNOWN_TOOLS` registration, the
   asset pinned by **size and sha256** (compute the sha256 of the 4.19 CSV at implementation time and record it;
   the size above is measured). Nothing is fetched at run time (AGENTS.md Mandatory Rule).
2. The build makes, from the CSV, (a) a protein FASTA of the referenced pathogen proteins, fetched by the
   accessions the CSV carries, and (b) a metadata table keyed by protein: PHI-base id, pathogen species and
   taxid, **host species and host kingdom**, the phenotype term, the experimental evidence statement and the
   PubMed id. A row with no retrievable protein sequence is recorded as skipped with the reason, counted, and
   never silently dropped.
3. **Two host-track partitions are built, not one** (`effector_review.md` §11.4): `phibase_plant` and
   `phibase_animal`, by the host kingdom of each interaction, plus the full set. A protein with interactions on
   both host kingdoms appears in both partitions, flagged `host_dual`. Rationale: a blended set would silently
   give plant-track coverage to human-track queries.
4. A DIAMOND database per partition, built with the **same DIAMOND version the search will run** (the T487
   pre-flight rule), and a `manifest.json` entry recording the release tag, the file sha256, the DIAMOND
   version, the per-partition record counts and the licence.
5. A standalone `funsuite phibase` command (the T232 pattern) and the licence recorded in
   `docs/third_party_licenses.md` and `NOTICE`.
6. The build **asserts the counts above** and fails loudly if the parsed file does not reproduce them, so a
   silent upstream format change cannot pass.

## Files

`src/funsuite_bgc_np/setup_tools.py`, `src/funsuite_bgc_np/phibase.py`,
`src/funsuite_bgc_np/resources/phibase/` (the build script and the pinned manifest),
`src/funsuite_bgc_np/tool_assets.py`, `src/funsuite_bgc_np/cli.py`, `workflow/envs/phibase.yaml`,
`docs/third_party_licenses.md`, `NOTICE`, `tests/test_setup_phibase.py`.

## Acceptance

`funsuite setup --tools phibase` installs from the pinned asset and `funsuite setup --check-only` reports it
ready; the manifest records tag `PHIbase_release_v4.19`, the sha256 and the three partition counts; a corrupted
asset is a loud pre-flight failure. Unit tests use a 20-row cut-down CSV and run well under a second
(AGENTS.md Fast & Cheap Tests Rule).

Verify: `python -m pytest -m "not integration" -q`; `ruff check src workflow tests`; `npm --prefix web test`; `npm --prefix web run build` (web cards only).

## Board import (2026-11-04)

Imported by the board on 2026-11-04 (decision 79). The pack's provisional ids moved by ten, because T667 and T668 were already board cards: pack T668 is board **T678**, and every pack id in this file is the board's. The pack's README, the two reviews and the measured tables are in [`../claude_science_pack_2026-11-04/`](../claude_science_pack_2026-11-04/README.md); `effector_review.md` and `resistance_review.md` are the reviews the card cites.

Follow `refhits`, `merops` and `tcdb`: no environment of its own, DIAMOND from `funsuite-mibig-blast` (the pack's `workflow/envs/phibase.yaml` and `TOOL_ENVS` entry are not needed unless the build needs a tool those lack). The asset root is a new `FUNSUITE_PHIBASE_DIR` through `tool_assets.py`, with its rows in `README.md` and `CLAUDE.md` (tests enforce both).

The protein sequences are fetched at setup only. Keep every raw answer in the asset root's `cache/` the way `curated_bgc` keeps PubChem's, so a rebuild is offline and byte for byte the same, and record the fetch in the manifest.

## Decided

(empty until the user decides)

## Outcome

(empty until the card is run)
