# T339 · Annotation: CUPP groups from the offline CUPP standalone (decision card)

**Status:** done (t339-cupp-as-an-opt-in-annotator, this commit; CUPP 2023 release (CUPP 4.0.0, library 2023.1) installed by the real setup code into a scratch asset root and run live on NC_007199.1's 177 BGC proteins, standalone and inside `funsuite bgc-annotate --cupp` (sandboxed, no network): 11 rows on 11 genes, no role or level change; default run A/B against origin/main: evidence, tables and exports byte-identical, `bgc_annotate.json` differs by the vocabulary version and the `cupp` `not_requested` tool run; the Linux binary answers 4.0.0 and matches the macOS one on the reduced library in a linux/amd64 container; unit tier 5246 passed, web 1075 passed, Snakemake dry runs pass; not verified: the full library on Linux (the container has 8 GB), the Snakemake `onstart` gate in a real run, the launcher box (card T394), the class-map question (card T395))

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

## Outcome

Built (decision 42, option A) as an **opt-in** annotator, `cupp`, on the CUPP **2023 release**:

- **Which CUPP.** Both Zenodo records of 2026-10-08 are CC BY 4.0. Read and run here: 23248690 is the Python 1.0.14
  (`CUPPprediction.py`, a 1.16 GB JSON library whose newest families are GT105/PL28; 26 s and 9.1 GB on its example, and a
  SciPy 2.0 deprecation in its code); 23248714 is the authors' Rust rewrite `cupp` (prebuilt x86_64 macOS/Linux/Windows)
  with the library and meta files of release 2023.1 and a documented command line and table. The 2023 release is installed:
  newer library, the authors' current program, a table that states its versions. Its readme calls it 2.0.0, the binaries
  answer `CUPP 4.0.0`, which is what is recorded (`upstream:cupp@4.0.0`). Because it is a self-contained binary there is
  **no `workflow/envs/cupp.yaml` and no `TOOL_ENVS` entry** (the prompt asked for a pinned env spec, written when the
  Python release was assumed): the archive, the binaries and the library are pinned instead (size, Zenodo's md5, sha256).
  On Apple silicon it runs under Rosetta 2; linux-aarch64 has no build (the pre-flight says so).
- **Code.** `src/funsuite_bgc_np/cupp.py` (pins, setup `bootstrap_cupp`, pre-flight `check_cupp_health`, the run and the
  table reader), `src/funsuite_bgc_np/bgc_annotate/cupp_groups.py` (the annotator, its summary with a gene-by-gene
  comparison with `dbcan` through `reads_rows`, and `funsuite cupp`), `annotator.opt_in_annotator_names` / `with_opt_in`
  (the first opt-in annotator: vocabulary `default: false`), `runner.OPT_IN_NOT_REQUESTED_REASON`; `TOOL_DEFAULTS["cupp"]`
  (a fixed section) and `TOOL_TIMEOUTS_MIN["cupp"]`; `SetupStep("cupp")` and `KNOWN_TOOLS`; CLI `funsuite bgc-annotate
  --cupp` and `funsuite cupp`; Snakemake `bgc_annotate.cupp.enabled` (`common.smk`), adapter `CuppAdapter` in
  `ToolAdapterFactory`; the server's JSON boolean `cupp` and `metadata.parameters.bgc_annotate.cupp`.
- **Contract.** Vocabulary 1.4.0: annotator `cupp` (T339, `default: false`) and feature type `cupp_group` (gene,
  `sequence_model_match`, rows hinted **E3**: a family from a specialized classifier's sequence models without a verified
  site, §5, like dbCAN's; not E2, which needs a T277 rule that no CAZy family has; not E4, which is for ML, structure and
  heuristics). No `models.py` / `bgc.ts` field changes (feature types and annotators are vocabulary data, not typed
  fields); `docs/data_dictionary.md` §1.C, §8 (raw files, `AnnotationToolRun.reason`, the summary, §8.J) and the web's
  annotator list (`annotationRecord.ts`, whose mirror test reads the vocabulary) follow; `dataIngestion.test.mjs` already
  checks every vocabulary term against the dictionary.
- **Measured** (spec §24.6): setup 81 s; on NC_007199.1, 11 rows on 11 of 177 genes, 7 annotations marked `!` (no row);
  against dbCAN 10 genes the same, GT31 on AFUA_6G00520 CUPP-only, CBM50 (AFUA_6G09790) and AA7 (AFUA_6G14050)
  dbCAN-only; no role, level, class, integrity or evidence-id change; 23-41 s and 9.7-11.0 GB per run. Default run against
  origin/main 9815f9a6: every evidence table, table and export byte-identical; `bgc_annotate.json` differs by
  `vocabulary_version` 1.4.0, the vocabulary suffix of `reconciliation_version` and one `cupp` `not_requested` tool run
  (§8's "a report states not requested"), so it cannot be byte-identical by design.
- **Follow-ups.** T394 (todo): the launcher's CUPP box and its availability (the web role card T371 was changing the web
  at the same time). T395 (decision card): should `cupp_group` feed the class map's CAZy classes and P8 (recommendation A;
  expected effect on NC_007199.1: AFUA_6G00520 becomes a tailoring glycosyltransferase).
