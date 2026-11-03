# T664 · eggNOG's Fungi-only database is pinned by its content, not by one platform's bytes

**Status:** done (t664-eggnog-fungi-db-portable; `diamond dbinfo` parser checked on the Mac's real 3.3 GB database: 7,004,677 sequences, 3,152,019,864 letters, format 3, build 178; the eggNOG test files pass, 85; the new "other bytes" test fails on the old code; a real Linux build is the user's EBC rerun of `funsuite setup --tools eggnog`)

**Feature:** setup on Linux (the EBC workstation, the Linux pack of 2026-11-02: T656, T658, T659)

## Problem

On the EBC workstation (Ubuntu 22.04, linux-64) `funsuite setup --tools eggnog` downloaded and verified the 46 GB of eggNOG 7 data,
extracted the pinned Fungi-only FASTA (7,004,677 proteins, 3.15 G letters, FASTA sha256 `393b974f160d...` as pinned) and then failed:

```
diamond makedb made a database of 3340030774 bytes, sha256 5c703c64987d6ae8cbbc3ed883441ea572d8088749c810a573fae98847da4648,
not the pinned 3340030774, d0626d322761f217b58bfe7ec758ca0f736f5a03715be21dece83c6d0d0626a9
```

The same DIAMOND 2.1.24 (bioconda) writes another file of the same size from the same FASTA on linux-64 than on macOS arm64, where the pin
was measured (T594: the same bytes with 3 and with 10 threads, on one machine). A pin on the file's bytes can only pass on the platform it was
measured on.

## Change

- `eggnog_fungi.build_database`: after `diamond makedb`, the database is checked by what `diamond dbinfo` reads in it (`database_info`:
  sequences and letters, which must be the pinned `FUNGI_PROTEINS` and `FUNGI_LETTERS`) and by its size (`DMND_SIZE`, the same on both
  platforms), after the pinned FASTA (sha256, counts) as before. The manifest block records the file's sha256 as this host built it, with
  `sha256_basis` (`SHA256_BASIS`) saying so, and `dbinfo`.
- `pins()` no longer holds `sha256`; `DMND_SHA256` stays as the record of the macOS arm64 build. An installation made before (the Mac's)
  keeps its block: `block_problems` compares only the keys of `pins()`, so nothing is rebuilt and no search cache key moves.
- Tests (`tests/test_eggnog_fungi.py`): the stand-in DIAMOND answers `dbinfo` in DIAMOND's layout; a database whose `dbinfo` counts differ
  installs nothing; another build's bytes install the same content and record their own hash (fails on the old code); the pins.
- Docs: `docs/bgc_annotate.md` §18, CLAUDE.md, CHANGELOG. The same incident's TCDB failure is documented in `docs/linux_host.md` §4.1
  (copy the Mac's installation) and card T665.

## Commands

On the EBC host, after updating the checkout to the merged code:

```bash
source scripts/linux_host/funsuite-host.sh /mnt/sda/vogan_lab/alexander
conda activate funsuite-bgc-np
funsuite setup --tools eggnog --log-dir /mnt/sda/vogan_lab/alexander/logs
```
