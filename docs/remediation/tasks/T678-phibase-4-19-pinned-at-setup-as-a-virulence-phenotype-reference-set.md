# T678 · PHI-base 4.19 pinned at setup as a virulence-phenotype reference set

**Status:** done (branch `t678-phibase-setup-asset`, its tip commit; the setup asset only: built twice from scratch against the real upstream (32 s each, byte-identical), 37 unit tests and 1 integration test with the real DIAMOND pass; the standalone `funsuite phibase` command and the annotator stay T679's; 3,133 of 24,122 records have no protein and are listed, 702 of them readable through NCBI Protein: T700)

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

No decision of the user was needed. The orchestrator's prompt scoped the card to the setup asset (`funsuite setup --tools phibase`, `FUNSUITE_PHIBASE_DIR`, the pre-flight, the manifest, the
licence); the standalone search command and the annotator are T679.

## Outcome

**Built** (`src/funsuite_bgc_np/phibase_db.py`; the card named `phibase.py`, but the sibling assets are `*_db.py`): `funsuite setup --tools phibase` pins three files of `PHI-base/data` by size and
sha256 at the commit `d1170ed3e2ba59237fc797a3dd506c72b85809a8` of the tag `PHIbase_release_v4.19` (the release CSV, PHI-base's protein FASTA and the CC BY 4.0 `LICENSE`, 46 MB), reads the sequences
the FASTA lacks from UniProt at setup only, groups the pathogens and hosts with the pinned NCBI Taxonomy and builds `phibase`, `phibase_plant` and `phibase_animal` (FASTA, DIAMOND database, plus
`phibase.refs.tsv`, `phibase.skipped.tsv` and `manifest.json`) in `third_party/phibase` (`FUNSUITE_PHIBASE_DIR`, 82 MB, `docs/phibase.md`). `SetupStep("phibase", requires=("taxdump",), helpers=("mibig_blast",))`,
`KNOWN_TOOLS`, `check_tool_health("phibase")` (sizes on a run; `DEEP_SHA256_CHECKS` adds every sha256 in setup and `--check-only`; the DIAMOND version of T487), the licence rows in `NOTICE` and
`docs/third_party_licenses.md`, the rows in `README.md`, `CLAUDE.md` and `tests/test_tools.py`' asset-root table, the CHANGELOG and `scripts/linux_host/check_host.sh` (it now reads `rest.uniprot.org`).
`required_tools_for_step` lists nothing for it: no annotator reads it until T679 (a test pins this).

**Decisions taken in the build, and why**

* *Sequences.* The CSV carries no sequences (its `AA sequence` column is empty). PHI-base's own `phi-base_current.fas` of the same tree (5,947,871 bytes) holds 9,664 of the 10,940 UniProt accessions the CSV
  names and is identical to UniProt's current sequence in 240 of a random 300 (none differs; 60 are entries UniProt has since deleted or merged), so it is the first source and pinned like the CSV.
  UniProt is the second source, for the other 1,276 (620 active entries, 652 deleted ones through UniParc, 4 merged ones), at setup only, 100 accessions a request, every raw answer kept in `cache/uniprot/`.
  The card said "decide UniProt vs NCBI from what the CSV actually holds": the CSV's `ProteinID` is a UniProt accession for 20,989 of 24,122 records, `no data found` for 3,119 and a typing error for 14; the 702
  records with a GenBank or EMBL protein id are T700.
* *Counts.* The card's figures reproduce exactly from a lossy reading of the file and not from the file (`docs/phibase.md` §5): 24,123 is the rows below the header, the first of which is PHI-base's row of
  column labels (24,122 records); 10,968 counts the label's "Protein ID" and `no data found`; Pezizomycotina 8,523 / 4,447 / 126 drops the 22 records whose taxid ends in a no-break space and the 130 whose taxid NCBI
  merged into another. `PINNED_COUNTS` holds the true values (24,122; 10,940 UniProt accessions; 347 named species; Pezizomycotina 8,643 interactions, 4,487 proteins, 130 species names) and the build fails with
  `CountMismatch` if the files do not reproduce them. UniProt's answers are recorded, not pinned. The mammalian-host figures of the review do reproduce: 258 Pezizomycotina proteins, 182 of them with `reduced virulence` or
  `loss of pathogenicity`.
* *Partitions.* By the protein's interactions: `phibase_plant` (6,123 proteins) has an interaction on a Viridiplantae host, `phibase_animal` (4,817) on a Metazoa host, 79 proteins are `host_dual` (in both), 79 others
  (an amoeba or a fungus as the host, no host tested) are in the whole set only. Each interaction carries `host_kingdom`, `host_class` (`Mammalia` ...), `pathogen_group`, `phenotype`, `evidence`, `pubmed_id` and `doi`
  in `phibase.refs.tsv`, so T679 filters a protein's interactions by its track.
* *No environment of its own, no `workflow/envs/phibase.yaml`, no `TOOL_ENVS` entry* (the board import says so): DIAMOND comes from `funsuite-mibig-blast`. No `resources/phibase/` directory either: the pins and the
  pinned counts are code constants, as in `merops_db.py`. No `funsuite phibase` command and nothing in `cli.py` (T679).

**Verified**

* Live, against the real upstream, into `$SCRATCH/t678/`: three builds. Two from scratch (the first resumed after UniParc search returned HTTP 503 for about 15 minutes; the second a clean `bootstrap_tool("phibase")`, 32.6 s,
  21 UniProt requests): all 10,940 accessions resolved, 20,989 of 24,122 records indexed, `phibase.faa`, `phibase_plant.faa`, `phibase_animal.faa`, `phibase.refs.tsv`, `phibase.skipped.tsv` **and `phibase.dmnd` byte-identical
  between the two**; an offline rebuild from the cache (no connection allowed) in 1.0 s, byte-identical again. `funsuite setup --check-only --tools phibase` reports it ready; the real DIAMOND 2.2.8 finds each
  protein in the partitions that hold it and not in the others; a second `bootstrap_tool` takes 0.03 s.
* `ruff check src workflow tests`: 0. `tests/test_setup_phibase.py`: 37 unit tests (0.3 s) and one integration test with the real DIAMOND; the unit tier of the whole suite in a clean worktree (`python -m pytest tests -m "not integration"`, 11 min): **11,385 passed, 2 failed**, both Ctrl-C tests of `tests/test_starbase_batch.py` (`test_ctrl_c_with_two_starships_running_cancels_both...`, `test_ctrl_c_still_works_when_a_library_replaced_pythons_handler...`), which pass alone (43 of 43) on this branch and on the base `vr-pack-base`: they fail when the machine is busy (the memory of T656 notes the same on `origin/main`); the files touched since that run (`phibase_db.py`, `setup_tools.py`, the new tests) were rerun with `test_setup.py`, `test_pipeline_steps.py`, `test_host_environment.py` and `test_starbase_batch.py`: 171 passed.
* Not touched, so not run: Snakemake (`snakemake -n`, `snakefmt`), the web (`npm test`, `npm run build`): no workflow file and no `web/` file changed.

**Unverified or left**

* The setup was not run through `funsuite setup --tools phibase` itself (the instructions forbid it): `bootstrap_tool("phibase")` and `funsuite setup --check-only --tools phibase` were. The Linux host (EBC) was not touched;
  it needs `rest.uniprot.org` (added to `check_host.sh`) and `raw.githubusercontent.com` (already listed).
* UniParc's search endpoint was intermittently down on 2026-11-04 (HTTP 503 `Backend fetch failed`; its `stream` endpoint answers HTTP 200 with an error text). The client retries for about two minutes, validates every
  answer against `X-Total-Results` and fails loudly otherwise; the setup is resumable. A later setup may read other UniProt sequences for the 620 active entries (UniProt release 2026_04 now): the manifest and the cache record the release.
* New card **T700**: the 702 records with a GenBank or EMBL protein id (382 identifiers) through NCBI Protein (38 of 40 checked sequences identical).
