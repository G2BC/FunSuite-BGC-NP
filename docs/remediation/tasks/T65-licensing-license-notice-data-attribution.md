# T65 · Licensing: third-party licence analysis, then MIT if possible

Phase 4 · effort M · depends on: T72 · spec: C4.5 · decided 2026-09-28: MIT if the licence analysis allows it

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, and the files listed under **Files**. Do not read the audit report or other task files.

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, and the files the card lists. Do **not** read the audit report, its journals, or other task files. If the card says "spec: C1.3", the task file already embeds that paragraph.
2. Budget: one task = one branch = one commit. A card lists at most ~10 files; if the work grows beyond that, stop, split the remainder into a new card in `docs/remediation/tasks/`, and commit what is done and green.
3. Rules that apply to every card: never reimplement a wrapped tool's algorithm; a missing binary/package/weight is a loud preflight failure; any value not produced by upstream carries `method: funsuite-heuristic:<name>` (T01) or is `null`; anything marked *unverified* in the card is verified against the named upstream source (fetch it) before it is coded, never guessed; a wrapper that cannot run on this host is marked unverified in its docstring and README.
4. Every task ends with: its `Verify` commands run and their output reported honestly; docs touched in the card updated; the Conventional-Commits message printed (commit only when asked); the task's checkbox ticked in `docs/remediation/README.md`.
5. Statuses in `docs/remediation/README.md`: `todo` / `in-progress (branch)` / `done (commit)` / `blocked (why)`.

Dependencies are minimal by design: Phase 1 cards unblock everything; Phase 2 cards (relabel/delete) need only T01; Phase 3 wrappers need T01–T04 and, where noted, T06/T34.

## Standing rules

never reimplement a wrapped tool's core algorithm; a missing binary/package/weight is a loud preflight failure, never a silent fallback; any value not produced by the upstream tool says so in its `method`/provenance field; a wrapper that cannot be exercised on this host is marked **unverified pending an environment where the real tool is present**. Efforts: S < 1 day, M 1–3 days, L 3–7 days, XL > 1 week.

## Review (2026-09-28, `origin/main` `cb5c3ea`)

Still valid. The toucan models and vocab (`d869d6b`) and `cassis/smips_pfam.hmm` (T18) are gone, and `data/cassis/` and `data/starfish/` have attribution READMEs. There is no `LICENSE`, `NOTICE` or `COPYING`; `pyproject.toml:12` still claims `license = { text = "MIT" }`; the sdist include list (`pyproject.toml:120-129`) has neither file; README has no licence section.

The 12 shipped files under `src/funsuite_bgc_np/data/` and what to do with each:
- **starfish (7 files, AGPL-3.0):** `YRsuperfams.p1-512.hmm`, `YRsuperfamRefs.faa` and five accessory HMMs are byte-identical to `third_party/starfish/db/`, which `funsuite setup` already clones at `37a0544` (AGPL LICENSE present). Point `get_starfish_db_dir` (`starfish.py:250-275`) at the clone and stop shipping them. The five accessory HMMs are unused (`starfish.py:115-117`). `data/starfish/README.md` still says "once its wrapper lands (T30)", and `README.md:311` says setup "bundles" them.
- **`cassis/smips_domains.json` (GPL-3.0 SMIPS table):** no code reads it (only `tests/test_cassis.py:256,281`). Delete it.
- **`maspr/adomain_reference_data.tsv`:** the first 891 rows of MASPR's `adomain_context_training_data.tsv`. The MASPR repository declares **no licence** (no LICENSE at `bf975f7`, GitHub API `license: null`, checked 2026-09-28). `docs/step_02_structure_prediction.md:143` says it was "published with MASPR". T72's recommended option fetches the full table at setup and deletes this file; do T72 first.
- **`pfam_biosynthetic.txt`:** no provenance or licence recorded. When the bundled copy is missing, `bootstrap_icsbgc` downloads it from the unpinned `main` of `gnick18/Fungal_ICSBGCs` with no checksum (`icsbgc.py:298-307`). That is install-time, so not a Mandatory Rule breach, but it is not reproducible: pin a commit and record a sha256.
- `cassis/README.md`, `starfish/README.md`: attribution files; keep (or fold into one `data/README.md`).

## Task card

**T65 · Licensing** — S/M · spec C4.5 · depends T72 (removes the MASPR table)

**Decided by the user on 2026-09-28:** use **MIT** if the analysis shows it is possible, and analyse every third-party licence first. So the card runs in two stages, and stage 2 starts only if stage 1 concludes MIT is possible.

### Stage 1: third-party licence analysis (docs only)

Write `docs/third_party_licenses.md`: one row per component with its version or commit, **how FunSuite uses it**, its licence **as read from the upstream LICENSE file or package metadata** (fetch it; never guess), the source URL, and what that use obliges FunSuite to do. The ways FunSuite can use a component, from most to least binding:
- **shipped** in the repository or the wheel (`git ls-files src/funsuite_bgc_np/data`, `web/`, fixtures under `tests/fixtures/` that are upstream outputs);
- **imported in-process** into FunSuite's own Python code (linking: the case that decides whether a copyleft licence reaches FunSuite);
- **run as a separate program** (subprocess, `conda run`, a server FunSuite talks to over HTTP on localhost);
- **downloaded or installed at setup** for the user (conda envs, clones, databases, weights), not redistributed by FunSuite;
- **called as a remote web service** (terms of use, not a licence).

The inventory to cover, taken from the code at `cb5c3ea` (add anything found missing):
- Conda envs (`workflow/envs/*.yaml`, `setup_envs.TOOL_ENVS`): antiSMASH 8.0.4, DIAMOND, BiG-SCAPE 2.0.3, f-BGM + AUGUSTUS, FunBGCeX 1.0.1 (+ TensorFlow, HMMER), CoreFinder (transformers), RAIChU 1.0.2 + PIKAChU, ADMET-AI 2.0.1 (+ Chemprop), the `cassis.pl` and `smips.pl` perl stacks (+ CPAN modules from the post-deploy scripts, Nextflow/OpenJDK), MEME Suite 4.12.0, the MASPR runtime, the starfish toolkit (starfish, MetaEuk, HMMER, bedtools), InterProScan 6 and its member-database images, ClassyFire's env.
- Clones and downloads: `EvoCatalysis/BGC_annotation` + its Zenodo checkpoints (record `20688675`) + ESM-2 weights; `HUST-NingKang-Lab/BGC-Finder` (CoreFinder) + its weights; `bingozhyr/f-BGM` + figshare `29396423` models; `abhinadduri/MASPR` (**no licence declared**, checked 2026-09-28); `egluckthaler/starfish` (AGPL-3.0 LICENSE in the clone at `37a0544`); `lu-p-us/cassis`, `lu-p-us/smips`; `gnick18/Fungal_ICSBGCs` (`pfam_biosynthetic.txt`); `ebi-pf-team/interproscan6` + InterPro 110.0 data; the antiSMASH databases (Pfam, MIBiG, ClusterBlast and the others `download-antismash-databases` fetches).
- Python packages in the root env (`pyproject.toml` `dependencies` and the `ml`, `bgcmac`, `structure`, `web`, `dev` extras): biopython, numpy, pandas, PyYAML, huggingface-hub, tqdm, pyhmmer, pygustus, natsort, pydantic, torch, fair-esm, hydra-core, omegaconf, rotary-embedding-torch, rdkit, scikit-learn, tensorboard, pytz, gradnorm-pytorch, pikachu-chem, timeout-decorator, bokeh, plotly.
- **In-process imports of upstream tool code** (the decisive rows): RAIChU and PIKAChU (Step 2), the `BGC_annotation` modules put on `sys.path` (`bgc_mac_map.py`), `funbgcex` (imported by `funbgcex_launcher` in a child interpreter), CoreFinder's code in `corefinder_driver`, anything `fbgm.py` imports from the f-BGM clone. Check each module's imports rather than assuming.
- Frontend: `web/package.json` dependencies (React, Vite, Tailwind, …) from their package metadata (`npm ls --all --json`, no new dependency), since `web/dist` is built and served.
- Web services: ClassyFire, NPClassifier; Deep-PK once T91 lands.
- Data FunSuite ships today (see the review above): the starfish DB files, `cassis/smips_domains.json`, `pfam_biosynthetic.txt`, `maspr/adomain_reference_data.tsv` (gone after T72), the two data READMEs; and upstream outputs kept as test fixtures.

Conclude with one of:
- **MIT is possible**, when no copyleft file remains shipped after stage 2 and no copyleft code is imported into FunSuite's own process. Running AGPL/GPL tools as separate programs, installing them at setup and calling web services do not by themselves stop FunSuite's own code from being MIT (the usual reading of the FSF's "aggregate" and separate-program guidance). Record it as the project's understanding, not legal advice. Non-licence obligations still go into `NOTICE`: attribution (CC BY 4.0 data), and restrictions users inherit, e.g. MEME Suite's academic, non-commercial licence.
- **MIT is blocked by named components.** Stop after stage 1, list each blocking component with the options (run it out of process, drop it, or a different package licence), and hand the decision back to the user. Do not choose another licence.

### Stage 2: apply (only if stage 1 says MIT is possible)

Files: `LICENSE` (new, MIT), `NOTICE` (new: every third-party component with its licence and the obligations from stage 1), `docs/third_party_licenses.md` (from stage 1), `pyproject.toml` (`:12` licence as an SPDX `license = "MIT"` plus `license-files`; sdist includes `:120-129`), `src/funsuite_bgc_np/data/README.md` (new: source, commit, sha256 and licence of every file still shipped), `src/funsuite_bgc_np/starfish.py` (`get_starfish_db_dir` reads the setup clone, `starfish.py:250-275`), `src/funsuite_bgc_np/icsbgc.py` (pin a commit and a sha256 for the `pfam_biosynthetic.txt` download, `:298-307`), the deleted data files (the seven starfish DB files; `cassis/smips_domains.json`), `tests/test_cassis.py` and the starfish tests that read them, `README.md` (a Licence section; `:311` "bundles").
Do: stop shipping the starfish DB files and the SMIPS table; pin and checksum the `pfam_biosynthetic.txt` download; record the provenance and licence of every file still shipped; add LICENSE and NOTICE.
Verify: `python -m build` includes LICENSE and NOTICE; every file in `git ls-files src/funsuite_bgc_np/data` is listed in the data README; `python -m pytest -m "not integration" -q`; `funsuite setup --check-only` still reports starfish ready (the DB now comes from the clone); `grep -rn "AGPL\|GPL" src/funsuite_bgc_np/data` finds only README text.
Commit: `chore(license): MIT licence, NOTICE and third-party licence analysis; ship no copyleft data`

## Specification (from the audit report, Section C4.5)

- **C4.5 Licensing.** Add `LICENSE` + `NOTICE`; either drop AGPL-3.0 starfish DBs and the GPL-3.0 SMIPS table from the wheel (fetch at setup) or change the package licence; record source, commit and licence for every file under `data/`.

## Reporting

End with: the `Verify` output (honest, including failures), the docs you updated, the Conventional Commits message, and the status update in `docs/remediation/README.md`.
