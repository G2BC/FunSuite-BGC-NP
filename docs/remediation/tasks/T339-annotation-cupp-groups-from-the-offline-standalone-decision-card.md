# T339 · Annotation: CUPP groups from the offline CUPP standalone (decision card)

**Status:** todo (decided 2026-10-21, decision 42: option A, CUPP as an opt-in annotator)

**Feature:** BGC Annotate (Step 2)

BGC Annotate (Step 2) · effort M · depends on: T272 (stacked below) · helps: T279

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md` and `docs/bgc_annotate.md` §4.1 (the dropped
terms paragraph), §8 and §19 item 9.

## Decided (the user, 2026-10-21, decision 42)

- Option A: add CUPP as an opt-in annotator (`cupp`, off by default on the three paths, decision 15's pattern): a helper env,
  `funsuite setup --tools cupp` downloading the pinned Zenodo archive(s) with their md5 and a pinned sha256, a `cupp_group`
  feature type (E3, `sequence_model_match`) through the contract's four places, the standalone command, the adapter, the web
  record and a measured comparison with `dbcan` on NC_007199.1. One card, effort M, as the Task says; decision 38's default list
  is unchanged (B is not taken).

## Why this card exists

T272's card said: "CUPP only if an offline licensed standalone exists; otherwise record the decision." When the
annotation pack was written none did, so the spec dropped `cupp_group` ("no offline licensed CUPP; T272 may add it as a
contract change"). T272 found one (2026-10-21):

| Item | Value |
| --- | --- |
| what | the CUPP programs (Barrett and Lange, Biotechnol. Biofuels 2019, doi:10.1186/s13068-019-1436-5; CUPP online platform 2.0, Nucleic Acids Res. 2023, doi:10.1093/nar/gkad385), DTU |
| where | Zenodo record 23248690, "CUPP (Python v1.0.14)", `CUPP_v1.0.14.tar.gz` (140,768,686 bytes, md5 `eced8ed0bc00b9fdc440b10dbb4d0409`), and record 23248714, "CUPP 2023 release", `CUPP_2023.tar.gz` (373,084,597 bytes, md5 `91ab072e9eebac0db6b69dbc67b98d64`), both published 2026-10-08; `cupp.info`'s Downloads page points to them |
| licence | **CC BY 4.0** (both Zenodo records' metadata); the archive's `readme.txt` asks to cite Barrett and Lange 2019 |
| contents of 1.0.14 (listed, not run) | `CUPPprediction.py` and `CUPPclustering.py` (Python; psutil, scipy, numpy, matplotlib), a 1.16 GB CUPP library (`CUPP/CUPPlibrary/8x2_90_v1.0.14_CUPPlibrary.json`), example genomes and a GH30 example; the prediction script runs offline on a FASTA (`python CUPPprediction.py -query <faa>`) |

It is not wired by T272, because:

- a `cupp_group` feature type is a contract change (spec §3.3 rule 3: §4.1, `annotation_vocab.yaml`, `models.py`,
  `web/src/types/bgc.ts`, `docs/data_dictionary.md` §8 and `dataIngestion.test.mjs` together);
- decision 38's default tool list names dbCAN, not CUPP: CUPP would be a new opt-in (decision 15's pattern) or a change
  of the default list, which is the user's;
- CUPP's library version, its output format, its scores and how its groups relate to dbCAN's families and dbCAN-sub
  subfamilies need their own measurement on the host samples (and the 2023 release's relation to 1.0.14 is not yet read).

## Options

- **A (recommended):** add CUPP as an **opt-in** annotator (`cupp`, off by default on the three paths, decision 15's
  pattern): a helper env, `funsuite setup --tools cupp` downloading the pinned Zenodo archive(s) with their md5 and a
  pinned sha256, a `cupp_group` feature type (E3, `sequence_model_match`) through the contract's four places, the
  standalone command, adapter, web record and a measured comparison with `dbcan` on NC_007199.1.
- **B:** add it to the default list (decision 38 amended), same work as A.
- **C:** leave CUPP out; dbCAN's dbCAN-sub (eCAMI) subfamilies already give a subfamily and substrate level.

## Task

Record the answer in a `## Decided` section here; for A or B, build it (one card, effort M).
