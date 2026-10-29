# T562 · Protein evidence sets: OrthoDB v13.0 Pezizomycotina partition, the light set (MIBiG Ascomycota filter), MetaEuk target database

**Status:** todo (waits for T561 N4)

**Feature:** Step 0 · Gene Prediction · lane Evidence

Setup + data · effort L · depends on: T545 (decided), T561 (N4, N5), T548 (setup pattern)

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, the spec sections it names and the files under
**Files**. Board protocol as for every card: one task = one branch = one commit in its own worktree; never touch the main checkout,
`~/funsuite-demo/`, `third_party/` or port 8080; no download or configuration at run time (`funsuite setup` does all of it); a missing
binary, package, weight or database is a loud pre-flight failure, never a silent fallback; an upstream value carries
`method: upstream:<tool>@<version>`, a FunSuite rule `method: funsuite-heuristic:<name>`; every number lives in
`TOOL_DEFAULTS["gene_prediction"]`, and a change bumps the Step 0 policy version; reports written before the card load unchanged; a card
lists about ten files, and if the work grows beyond that, split it; set this file's `**Status:**` line. Anything this card marks
*unverified* is checked against the named upstream source at the pinned release before it is coded, never guessed.

## Why this card exists

The user decided on 2026-10-29 that Step 0's protein evidence includes an OrthoDB Pezizomycotina subset of the latest
release. OrthoDB v13.0 is current on 2026-10-29. MetaEuk and miniprot read the same sets, so setup builds them once.

## Evidence

**Official files**, from `https://data.orthodb.org/v13/download/odb_data_dump/` (md5 from Claude Science's download,
2026-10-25):

| File | Bytes | md5 |
| --- | --- | --- |
| `odb13v0_aa_fasta.gz` | 39,201,798,719 | `845271a4638ac3ca784c568af19a8e21` |
| `odb13v0_levels.tab.gz` | 15,904 | `ac4b09d17eb004448fcb143795f94b85` |
| `odb13v0_level2species.tab.gz` | 245,246 | `252399ef8a288daf9a7714bc0342b2f6` |
| `odb13v0_species.tab.gz` | 827,322 | `3ff52b9ca398d5749c248c617be353a6` |
| `README.txt` | 3,519 | `ef566ab09cd88d0bb6ba33ec87ab5318` |

**The selection.**

- A record is kept when the second whitespace-separated header field (the OrthoDB organism id) is in the organism list.
  Header and sequence lines are copied verbatim, the rule of `tomasbruna/orthodb-clades` `selectClade.py` (commit
  `3163c23`).
- The organism list comes from current NCBI lineage, because 147538 is not an OrthoDB v13 level.

**The result:**

- 1,425 organisms; 16,547,483 of 164,066,413 records; 7,815,867,604 residues;
- 8,269,117,541 bytes, md5 `b5c7a3ed8ab185401e76dc6c11089494`;
- non-standard residue codes in 40,929 records (X), 238 (B), 156 (J) and 85 (Z).

**Light set:** refhits Swiss-Prot Fungi 2026_03 (38,451 entries) and the MIBiG 5.0rc1 fungal build (T491). The user's rule
of 2026-10-25 filters MIBiG gene-prediction evidence to Ascomycota.

**Licences:** OrthoDB data CC-BY-4.0; UniProtKB CC-BY-4.0; MIBiG as recorded by T491.

## Task

1. **Organism list.** Commit `src/funsuite_bgc_np/data/gene_prediction/odb13_pezizomycotina_organisms.txt` (1,425 ids). It is
   delivered in this pack as `gene_prediction_pack_2026-10-29/data/odb13_pezizomycotina_organisms.txt` (sha256
   `f0d1faf5f41b6b29186016818e16bbb918eb1707a7dd9428637bd68c0266800f`), with the lineage table T566 needs, and a README. The README says how the list was made and that FunSuite
   does not re-select from the NCBI taxonomy (T561 N4 A).
2. **`bootstrap_orthodb_pezizomycotina`** in `setup_tools.py`, a default tool:
   - download the five files and check every md5;
   - stream the selection (no full decompression on disk) and verify the record count, organism count and output md5;
   - keep `third_party/orthodb/v13.0/Pezizomycotina_odb13.fa`, and remove the 39.2 GB download after a verified build
     unless `--keep-source` is given;
   - `--from-file PATH` registers an existing partition after an md5 check, with no download;
   - check free disk space before the download, and fail loudly when it is short.
3. **Light-set export** from the refhits builds through `refhits_db`'s own helpers.
   - Check that the MIBiG build carries each entry's taxonomy. If it does not, stop and ask; never infer it.
   - Filter MIBiG to Ascomycota (taxid 4890). Swiss-Prot Fungi stays whole.
4. **MetaEuk target database.**
   - `createdb` over the light set + partition. Read MetaEuk 7's documentation for the right subcommands and whether a
     precomputed index helps a small query; this card does not fix them.
   - Record the bytes and the build time.
5. **Residues:** check, at the pinned versions, how MetaEuk and miniprot treat B, J, Z and X. If either fails on them,
   record the rule applied and its count; never drop records silently.
6. **Provenance in the report** (T547): release (v13.0), file md5s, organism-list sha256, record counts, the light-set
   release and filter, and the MetaEuk database build. Add `NOTICE` and `docs/third_party_licenses.md` entries, with the
   OrthoDB attribution (Tegenfeldt et al. 2025, online 2024; doi:10.1093/nar/gkae987).

## Files

`src/funsuite_bgc_np/setup_tools.py` · `src/funsuite_bgc_np/data/gene_prediction/odb13_pezizomycotina_organisms.txt` (+ README) ·
`src/funsuite_bgc_np/gene_prediction/evidence_sets.py` · `src/funsuite_bgc_np/defaults.py` · `NOTICE` · `docs/third_party_licenses.md` ·
`docs/gene_prediction.md` §4 · `tests/test_evidence_sets.py`

## Verify

```bash
funsuite setup --tools orthodb-pezizomycotina --from-file /path/to/Pezizomycotina_odb13.fa
python -m pytest tests/test_evidence_sets.py -q
```

## Acceptance

- A build from the official files reproduces md5 `b5c7a3ed8ab185401e76dc6c11089494` (16,547,483 records, 1,425 organisms).
- `--from-file` refuses a file with any other md5.
- The MIBiG Ascomycota filter is tested on a 3-entry fixture.

Commit: `feat(gene-prediction): OrthoDB v13.0 Pezizomycotina partition and Step 0 evidence sets (T562)`

## Outcome

*Written by the session that runs this card.*
