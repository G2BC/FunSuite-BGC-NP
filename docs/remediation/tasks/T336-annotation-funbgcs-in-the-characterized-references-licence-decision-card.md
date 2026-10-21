# T336 · Annotation: FunBGCs in the characterized references under its repositories' MIT licence (decision card)

**Status:** done (decided 2026-10-21, decision 42: option A, keep as built; nothing to change)

**Feature:** BGC Annotate (Step 2)

BGC Annotate (Step 2) · effort S · depends on: T270 (stacked below) · helps: T279, T282

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md` and `docs/bgc_annotate.md` §9 (the FunBGCs row)
and §17 item 1.

## Decided (the user, 2026-10-21, decision 42)

- Option A: keep FunBGCs in the characterized references under its repositories' MIT licence, cited as Tang and Matsuda 2024,
  as T270 built it. `TOOL_DEFAULTS["bgc_annotate"]["reconcile_ignored_reference_databases"]` stays `[]`; option B (and its setup
  change) is not taken.

## Why this card exists

Board decision 39 left T270's FunBGCs licence to the user ("Not answered in advance: ... T270 the FunBGCs licence"), and
the orchestrator's instruction for T270 was: include FunBGCs only if an explicit licence permits downloading and using
it. T270 read every place the data is published (2026-10-20):

| Where | What it says |
| --- | --- |
| `ydmatsd/funbgcex` (FunBGCeX, whose `funbgcex/data/proteins.csv` is the FunBGCs protein table FunBGCeX itself searches) | `LICENSE`: MIT, "Copyright (c) 2025 Yudai Matsuda"; GitHub API `spdx_id` MIT; the PyPI package `funbgcex` 1.0.1, which ships the table, is MIT too |
| `ydmatsd/funbgcex-data` ("Data Sources for FunBGCeX": the curated FBGC GenBank files and FPROT directories) | `LICENSE`: MIT, "Copyright (c) 2023 Yudai Matsuda"; GitHub API `spdx_id` MIT |
| Zenodo 10.5281/zenodo.8126803 (the deposit the paper's data-availability statement names) | licence `other-open` (no named licence) |
| the FunBGCs site, http://staffweb1.cityu.edu.hk/ymatsuda/funbgcs/ (About, Downloads) | no licence or terms; "If you find FunBGCs useful, please cite: Tang, J., Matsuda, Y. Nat. Commun. 15, 4312 (2024)" |
| the paper (Nat. Commun. 15:4312, PMC11109268) | the article is CC BY 4.0; its data-availability statement points to the Zenodo deposit and the site |

So an explicit licence, MIT, from the curator covers the exact file FunSuite downloads, and T270 included FunBGCs
(`funbgcex/data/proteins.csv` at commit `654b43f`, sha256 pinned; the MIT notice kept in `NOTICE` and with the test
fixture's five rows). Two things the user may weigh: MIT is a software licence applied to a curated data table, and the
site and the Zenodo deposit name no licence of their own. MIT is compatible with the package's AGPL-3.0-or-later
(decision 13), and FunSuite redistributes only the fixture's five rows.

What FunBGCs adds, measured by T270 on Af293 chromosome 6 (177 BGC proteins): 1,148 of 4,185 `ref_hit` rows, on 74
genes; no FunBGCs hit is ever an E1 candidate, because FunBGCs records no per-protein evidence (`experimental` false).

## Options

- **A (recommended, implemented by T270):** keep FunBGCs under the repositories' MIT licence, cited as Tang and Matsuda
  2024.
- **B:** take it out until the authors state a data licence (or answer a request, as decision 24 did for unlicensed
  code): drop `FUNBGCS` from `refhits_db.SOURCES`, bump `BUILDER_VERSION`, and update the fixture, the tests, spec §9 and
  §17, `README.md`, `NOTICE` and `docs/third_party_licenses.md`; `funsuite setup --tools refhits` then rebuilds without it.

## Task

Record the answer in a `## Decided` section here; for B, make the change above.
