# Third-party licences and FunSuite's own licence (T65)

Analysis of 2026-09-29 on the tree of branch `t65-licensing` (base `d79db8e`), for board
decision 9: "MIT if possible". The user then decided (2026-09-29, board decision 13) on
**AGPL-3.0-or-later for the whole package**, option A of section 1; T65 stage 2 applies it. It is the
project's reading of the licences, **not legal advice**.
Every licence below was read from the upstream LICENSE/COPYING file at the pinned version, from
the package metadata of the installed environment (`conda-meta/*.json`, `*.dist-info/METADATA`)
or from the upstream's published terms, on the date above; the source is named in each row.

## 1. Conclusion: MIT is blocked; the user chose AGPL-3.0-or-later

> **Decision (user, 2026-09-29, board decision 13): option A, AGPL-3.0-or-later for the whole package.**
> Options B and C below are not taken, so B1-B4 stay where they are. Not yet applied: until T65
> stage 2 lands, `pyproject.toml` still says MIT and there is no `LICENSE` or `NOTICE` file.

Decision 9 allows MIT only when no copyleft file stays shipped and no copyleft code is imported
into FunSuite's own process. Three files FunSuite wrote contain copyleft upstream code, and one
pre-flight imports a copyleft module in-process. Running AGPL/GPL tools as separate programs,
installing them at setup and calling web services do **not** block MIT (the usual reading of the
FSF's aggregate / separate-program guidance); these four items do:

| # | File (tracked, shipped in the sdist; the first two also in the wheel) | What it contains | Upstream licence | Why it blocks |
| --- | --- | --- | --- | --- |
| B1 | `src/funsuite_bgc_np/mibig_blast.py` | antiSMASH 8.0.4's KnownClusterBlast scoring "ported line by line" (its module docstring, which cites the upstream line ranges): `_load_cluster_data`, `parse_subject`, `remove_duplicate_hits`, `parse_all_clusters`, `parse_clusterblast_dict`, `calculate_synteny_score`, `score_clusterblast_output` and `Score.score` of `antismash/modules/clusterblast/core.py` and `data_structures.py`. `calculate_synteny_score` is the upstream function body verbatim. | AGPL-3.0-or-later (`core.py` header "License: GNU Affero General Public License v3 or later"; `LICENSE.txt` at tag `8-0-4`, commit `8ce7163`) | a derivative of AGPL code inside FunSuite's own module, imported in-process by the `mibig_blast` CLI, Step 1 consolidation and the web runner |
| B2 | `src/funsuite_bgc_np/cassis.py`, `classify_smips_anchor` (and `SMIPS_PKS_DOMAINS` / `SMIPS_NRPS_DOMAINS`, which only it uses) | a Perl-to-Python transliteration of the anchor-type decision chain of `smips.pl` lines 544-712 (clone `cfbd7fc`); only the tests call it (it cross-checks the SMIPS fixtures) | GPL-3.0-or-later (`smips.pl` header "either version 3 of the License, or (at your option) any later version"; `COPYING` in the clone) | a derivative of GPL code shipped in FunSuite's package |
| B3 | `workflow/containers/starfish.def` | "Adapted from the upstream recipe" `apptainer/starfish.def` of the starfish clone: the `%post` install commands are upstream's, with the package pinned to 1.1.0 | AGPL-3.0-or-later (`LICENSE` of clone `37a0544`; README: "GNU Affero General Public License version 3.0 or greater") | an adapted copy of an AGPL file shipped in the sdist (a build recipe: whether it is copyrightable at all is doubtful, but its own header says it is adapted) |
| B4 | `src/funsuite_bgc_np/mining.py`, `check_nrpys_import` | `import nrpys` in the running interpreter when FunSuite itself runs inside `funsuite-antismash` (the env installs the funsuite package); from any other interpreter the same probe already runs as a subprocess | nrpys 0.1.1: AGPL-3.0-or-later (conda and PyPI metadata in `funsuite-antismash`) | a copyleft module imported in-process (only to test that it imports) |

**The options put to the user** (decided on 2026-09-29: option A):

- **Option A: AGPL-3.0-or-later for the whole package.** Compatible with B1-B4 as they are
  (GPL-3.0 §13 lets the GPL-3.0-or-later transliteration B2 be combined with AGPL-3.0 code).
  Work: `LICENSE` (AGPL-3.0 text), `NOTICE`, `pyproject.toml` `license = "AGPL-3.0-or-later"` +
  `license-files`, README licence section. Everything else in this document stays as it is.
  (GPL-3.0-or-later alone is not enough: B1 is AGPL.)
- **Option B: MIT, after moving the copyleft parts out of FunSuite's own files.** Work, one card
  per item:
  - B1 (the large one): drop the ported scoring from `mibig_blast.py` and obtain the ranking from
    antiSMASH itself, in a separate process of the `funsuite-antismash` env: a small driver that
    imports `antismash.modules.clusterblast`, kept outside the MIT package under its own
    AGPL-3.0-or-later header (e.g. `workflow/scripts/agpl/` or a separate repository), called with
    JSON in and out, as `bgc_mac_map_driver` is called today. The DIAMOND search stays in
    FunSuite. The `upstream:antismash-kcb-algorithm@8.0.4` method label and the
    `tests/fixtures/mibig/` oracle stay valid, because the numbers would then come from antiSMASH's
    own code. A clean-room rewrite from a written specification is the other route; it is weaker
    here because the port is already in the repository history.
  - B2: delete `classify_smips_anchor`, its domain sets and the three tests that call it
    (`test_fixture_anchor_types_match_the_reference_transliteration`,
    `test_classify_smips_anchor_upstream_branch_order`,
    `test_classify_smips_anchor_reproduces_upstream_quirks`); the anchor types the pipeline uses
    already come from `smips.pl` itself.
  - B3: rewrite `starfish.def` from scratch (e.g. a micromamba base image that installs
    `egluckthaler::starfish=1.1.0`), or keep it as a separately licensed AGPL-3.0 file.
  - B4: always run the nrpys probe as a subprocess (the code path already exists).
  - Then: `LICENSE` (MIT; the copyright holder must be named: `pyproject.toml` only says
    "FunSuite-BGC-NP contributors", git history has one author), `NOTICE` from section 4,
    `pyproject.toml` `license = "MIT"` + `license-files`, README licence section.
- **Option C: MIT for the package with B1-B3 kept as AGPL/GPL files** (file headers, mixed
  `license = "MIT AND AGPL-3.0-or-later AND GPL-3.0-or-later"`). Because B1 is imported by the
  pipeline, any distribution of the working package is then an AGPL-3.0 combined work, so this is
  AGPL in practice; it only makes sense together with Option B for B1.

Until T65 stage 2 applies option A, `pyproject.toml` still declares `license = { text = "MIT" }` (so a
wheel built today says `License: MIT`), and there is no `LICENSE` or `NOTICE` file.

**Done in T65 regardless of the choice** (each removal is safe on its own):

- The starfish `db/` files (7 AGPL-3.0 files: `YRsuperfams.p1-512.hmm`, `YRsuperfamRefs.faa` and
  the unused `duf3723`, `fre`, `myb`, `nlr`, `plp` profiles) and their README are no longer shipped.
  `funsuite setup` already cloned starfish; `bootstrap_starfish` now copies the two assets the chain
  reads from that clone into `~/.funsuite/starfish/db` (or `FUNSUITE_STARFISH_DIR`) and refuses any
  copy whose sha256 differs from clone `37a0544` (`STARFISH_ASSET_SHA256`). A failed clone fails the
  step (it used to be only a warning, because the bundle covered it).
- `cassis/smips_domains.json` (the `%iprs` table of `smips.pl`, GPL-3.0-or-later; nothing read it)
  and its README are deleted.
- `pfam_biosynthetic.txt` (gnick18/Fungal_ICSBGCs, **no licence declared**) is no longer shipped.
  `bootstrap_icsbgc` downloads it at the pinned commit `dd5d13e` with sha256
  `68dc4bcb…d702` (a copy with another checksum is replaced; a download with another checksum is
  deleted and fails setup). Before, a missing bundled copy fell back to the unpinned `main` branch.
- `web/node_modules/` (3,335 files, about 140 npm packages, tracked since `643ee80` and incomplete) is
  untracked and ignored; `npm --prefix web ci` installs it from `web/package-lock.json`, as CI
  already did. None of those packages is copyleft (section 3.7).

`src/funsuite_bgc_np/data/` no longer exists, so the package ships no third-party data file.

## 2. How FunSuite uses a component, and what follows

| Use | What reaches FunSuite's licence |
| --- | --- |
| **shipped** in the repository, the sdist or the wheel | the component's licence applies to that file; a copyleft file is a blocker for MIT (decision 9) |
| **imported in-process** by FunSuite's code, in whichever interpreter FunSuite runs (the root env or a tool env that installs the funsuite package) | linking: a copyleft library makes the combined program copyleft |
| **run as a separate program** (subprocess, `python -m`, a local HTTP server) | aggregate: no effect on FunSuite's licence; the user runs the tool under its own licence |
| **downloaded or installed at setup** for the user (conda envs, clones, databases, weights) | FunSuite does not redistribute it; restrictions pass to the user and are listed in section 4 |
| **remote web service** | terms of use, not a licence |

## 3. Inventory

### 3.1 Code and data in FunSuite's own tracked files

| Item | Licence | Status |
| --- | --- | --- |
| KnownClusterBlast scoring port in `mibig_blast.py` | AGPL-3.0-or-later (antiSMASH 8.0.4) | **blocker B1** |
| `classify_smips_anchor` in `cassis.py` | GPL-3.0-or-later (smips.pl `cfbd7fc`) | **blocker B2** |
| `workflow/containers/starfish.def` | AGPL-3.0-or-later (starfish `37a0544`) | **blocker B3** |
| `workflow/containers/cassis2.def` | wraps the published `gnick18/cassis2` image by digest; copies no upstream file | no issue |
| One loop of `bgc_mac_map.py` (`generate_embedding`'s ESM-2 loop, "mirrored line by line") | EvoCatalysis/BGC_annotation `d611981`: **no licence** (no LICENSE file; GitHub API `license: null`) | not copyleft, so not a decision-9 blocker, but a few lines of all-rights-reserved code; rewrite them or ask the authors (follow-up) |
| Formats, file layouts and command lines described in docstrings, README and parsers (with upstream line references) | facts about the upstream programs, not copies of their code | no issue |
| Starfish tutorial command lines quoted in `README.md` and `starfish.py` | starfish wiki (AGPL repository) | a few command lines; de minimis |
| `src/funsuite_bgc_np/data/starfish/*` (7 files + README) | AGPL-3.0-or-later | **removed in T65** |
| `src/funsuite_bgc_np/data/cassis/smips_domains.json` (+ README) | GPL-3.0-or-later | **removed in T65** |
| `src/funsuite_bgc_np/data/pfam_biosynthetic.txt` (byte-identical to upstream) | no licence (gnick18/Fungal_ICSBGCs; GitHub API `license: null`) | **removed in T65**, downloaded at setup |
| `src/funsuite_bgc_np/data/maspr/adomain_reference_data.tsv` | no licence (MASPR) | removed in T72, downloaded at setup |
| `web/node_modules/` (142 tracked `package.json` roots) | MIT 124, ISC 12, Apache-2.0 4, BSD-3-Clause 1, CC-BY-4.0 1 (`caniuse-lite`, data, dev-only) | **untracked in T65** |

Test fixtures (`tests/fixtures/`, tracked; not in the sdist or wheel). They are outputs of the
tools, not the tools' code; a program's licence does not cover its output unless the output
copies the program. What they carry from third parties:

| Fixture | Third-party content | Licence / terms | Note |
| --- | --- | --- | --- |
| `antismash/` | antiSMASH 8.0.4 region GenBank and trimmed JSON of *A. fumigatus* Af293 (RefSeq `GCF_000002655.1`) | output of AGPL tool; KnownClusterBlast descriptions derived from MIBiG | MIBiG attribution (section 4) |
| `mibig/` | 13 rows of antiSMASH's KnownClusterBlast `clusters.txt` (data version 4.0), antiSMASH's ranking, a DIAMOND tabular output | MIBiG: CC BY 4.0 (Zenodo 10.5281/zenodo.14835872, MIBiG 4.0.1) | attribution required (section 4) |
| `bgc_mac/` | antiSMASH region of *P. destructans* (GenBank `GCA_001641265.1`), BGC-MAC/MAP CSVs | output of unlicensed code; the weights are CC BY 4.0 | numbers only |
| `bigscape/` | BiG-SCAPE 2.0.3 `bigscape.db` and network/clustering files | output of AGPL tool; Pfam hits (Pfam CC0) | no issue |
| `cassis/` | `cassis.pl` outputs and log for Af293 chromosome 6 | output of GPL tool | no issue |
| `smips/` | `smips.pl` tables and an InterProScan-layout table with 31 Pfam, 5 SUPERFAMILY, 4 NCBIfam, 3 PROSITE and 2 SMART match rows | output of GPL tool; match rows name member-database signatures | small analysis results, not the member databases themselves; see the PROSITE/SMART/SUPERFAMILY terms in section 4 |
| `smips/interproscan6/*.tsv`, `*.csv` | a full InterProScan 6 run on Af293 chromosome 6 | same as above, 1248 proteins | **git-ignored and untracked**, so the three unit tests that read them fail on a fresh checkout (known; T65 left that alone); tracking them would ship a full InterProScan output with PROSITE (CC BY-NC-ND 4.0) and SMART matches, so read those terms first |
| `starfish/` | starfish 1.1.0 outputs, `hmmsearch` output against the starfish profiles | output of AGPL tool | no issue |
| `chamois/` | CHAMOIS 0.2.2 predictions: probabilities over 539 ChemOnt classes (ids and names) | output of GPL-3.0-or-later tool; ChemOnt is ClassyFire's taxonomy | see ClassyFire in section 3.5 |
| `deeppk/` | recorded answers of the Deep-PK web service | "This website is free for all users" (Deep-PK home page) | no issue found |

### 3.2 In-process imports, per interpreter

FunSuite's code runs in the root env and in every tool env that installs the funsuite package
(`-e ../..`). Only the imports below are in-process; everything else is a subprocess.

| Interpreter | FunSuite code there | Third-party code imported | Licence (source) |
| --- | --- | --- | --- |
| root `funsuite-bgc-np` (`environment.yml`) | CLI, consolidation, web server, setup, Steps 3-4 clients | biopython 1.81; pyhmmer 0.12.3; pydantic 2.13; numpy; pandas; PyYAML; rdkit 2026.3.6 (ClassyFire, Deep-PK InChIKeys); pikachu-chem 1.1.6 (Step 4 properties); huggingface_hub (CoreFinder setup only); Snakemake 9.27 runs the Snakefile's `onstart` | Biopython License Agreement (`LICENSE.rst` at `biopython-181`); pyhmmer MIT AND BSD-3-Clause AND BSD-2-Clause; pydantic MIT; numpy / pandas / rdkit BSD-3-Clause; PyYAML MIT; pikachu MIT (`LICENSE.txt` since 2022-01, before 1.1.6); huggingface_hub Apache-2.0; Snakemake MIT (all from the env's metadata) |
| `funsuite-raichu` (Step 2, T87) | `step2_structure_predictor`, `ripp` | raichu 1.0.2, pikachu-chem, matplotlib; with `--engine maspr` also MASPR's `substrate_smiles.py` (loaded with `importlib` from `third_party/maspr`) | RAIChU MIT (`LICENSE.txt` since 2022-11, before 1.0.2 of 2024-04); matplotlib PSF-based; **MASPR: no licence** |
| `funsuite-bgc-mac-map` (Steps 2-3, T85) | `bgc_mac_map`, `bgc_mac_map_driver` | EvoCatalysis/BGC_annotation modules (`data_preparation`, `experiment`, `model`); torch 2.13; fair-esm 2.0.0; hydra-core; omegaconf; rdkit; tensorboard; scikit-learn; gradnorm-pytorch | **BGC_annotation: no licence**; torch BSD-3-Clause (plus bundled permissive licences); fair-esm MIT; hydra-core MIT; omegaconf BSD-3-Clause; tensorboard Apache-2.0; gradnorm-pytorch MIT (PyPI) |
| `funsuite-corefinder` | `corefinder_driver` | HUST-NingKang-Lab/BGC-Finder `main.py` (commit `873bd12`), transformers 4.41.2, tokenizers, torch | **BGC-Finder code: no licence**; transformers / tokenizers / safetensors Apache-2.0 |
| `funsuite-funbgcex` | `funbgcex_launcher` | funbgcex 1.0.1 (and TensorFlow 2.21.0 through it) | FunBGCeX MIT (PyPI, `LICENSE` in the repository); TensorFlow Apache-2.0 |
| `funsuite-antismash` | `mining` wrappers (antiSMASH itself is a subprocess) | **nrpys 0.1.1** in `check_nrpys_import` | **AGPL-3.0-or-later (blocker B4)** |
| `funsuite-bigscape`, `funsuite-mibig-blast`, `funsuite-cassis`, `funsuite-icsbgc`, `funsuite-smips`, `funsuite-fbgm`, `funsuite-admet-ai`, `classyfire` / `starfish` rule envs | the wrappers | only the root-env stack above (biopython, pyhmmer, pydantic, ...) | permissive |

The environments also hold weak-copyleft or GPL libraries that FunSuite never imports (e.g.
`tqdm` MPL-2.0 AND MIT, `certifi` MPL-2.0, `gmpy2` LGPL-3.0, `readline` GPL-3.0 linked by the
interpreter for its interactive prompt, `amply` EPL via Snakemake's `pulp`). They are installed by
conda for the user and are not linked into FunSuite's code.

### 3.3 Programs run as separate processes (installed at setup in their own envs)

| Tool (pin) | Licence (source) | How FunSuite runs it |
| --- | --- | --- |
| antiSMASH 8.0.4 | AGPL-3.0-or-later (`LICENSE.txt` at tag `8-0-4`; conda `AGPL-3.0-or-later`) | `antismash` / `download-antismash-databases` binaries |
| DIAMOND (`>=2.1.21`; 2.2.6/2.2.8 installed) | GPL-3.0-or-later (conda; `LICENSE` of bbuchfink/diamond) | `diamond` binary (mibig_blast; FunBGCeX runs its own) |
| BiG-SCAPE 2.0.3 | AGPL-3.0 (`LICENSE` at tag `v2.0.3`; conda `AGPL-3.0-or-later`) | `python -m big_scape` subprocess |
| f-BGM (`bingozhyr/f-BGM` `1d5430b`) + AUGUSTUS 3.5.0 + pygustus 0.8.3 | f-BGM MIT (`LICENSE` in the clone); AUGUSTUS "Artistic License" (conda metadata); pygustus Apache-2.0 (PyPI classifier) | `f-bgm.py` subprocess; setup applies two compatibility edits to the MIT clone |
| FunBGCeX 1.0.1 | MIT | launcher in its env (in-process there, section 3.2) |
| CoreFinder (BGC-Finder `873bd12`) | code **no licence**; weights MIT (section 3.4) | driver in its env (section 3.2) |
| RAIChU 1.0.2 / PIKAChU | MIT | in-process (section 3.2) |
| ADMET-AI 2.0.1 (+ Chemprop 2.3.1) | MIT (PyPI `license_expression`; `LICENSE.txt` of swansonk14/admet_ai); Chemprop MIT (PyPI) | `admet_predict` subprocess |
| CHAMOIS 0.2.2 | GPL-3.0-or-later (PyPI `chamois-tool`; `COPYING` at tag `v0.2.2`) | `chamois predict` subprocess; the AnnData export probe imports only `anndata` in that env |
| `cassis.pl` (lu-p-us/cassis `aacb854`) | GPL-3.0-or-later (script header; `COPYING`) | perl subprocess |
| `smips.pl` (lu-p-us/smips `cfbd7fc`) | GPL-3.0-or-later (script header; `COPYING`) | perl subprocess |
| perl, BioPerl and CPAN modules (List::AllUtils 0.19, Roman 1.24, Sys::CpuAffinity 1.12, Text::Autoformat 1.75) | perl GPL-1.0-or-later OR Artistic-1.0-Perl; BioPerl `perl_5`; List::AllUtils Artistic-2.0; the others `perl_5` (MetaCPAN) | interpreters of the two scripts |
| MEME Suite 4.12.0 | **UC custom licence: educational, research and non-profit use only**; commercial use needs a licence from UC San Diego (`info/LICENSE.txt` of bioconda `meme-4.12.0`, conda `license: Custom`) | `meme` / `fimo` binaries called by `cassis.pl` |
| Nextflow 26.04.3, OpenJDK 17 | Apache-2.0; GPL-2.0-or-later WITH Classpath-exception-2.0 (conda) | InterProScan's runtime |
| InterProScan 6.0.2.2 (`d431542`) | Apache-2.0 (`LICENSE` in the clone; docs `index.md`) | Nextflow pipeline; its member-tool images `interpro/pftools`, `interpro/hmmer`, `interpro/smart`, `interpro/groovy` run in containers |
| starfish 1.1.0 toolkit (`egluckthaler::starfish`) | starfish AGPL-3.0-or-later; metaeuk GPL-3.0 (`LICENCE.md`); mmseqs2 GPLv3; mcl GPL3; circos GPLv2; eggnog-mapper AGPL-3.0-only (conda); prodigal GPL v3; bedtools MIT; HMMER 3.3.2 BSD; mummer4 Artistic-2.0; samtools MIT; minimap2 MIT; mafft BSD-3-Clause; blast public domain; sourmash BSD-3-Clause (conda metadata of `funsuite-starfish-toolkit`) | `starfish`, `metaeuk`, `hmmsearch`, `bedtools` binaries |
| HMMER 3.4 | BSD-3-Clause (`LICENSE` of EddyRivasLab/hmmer; conda `BSD`) | `hmmsearch` / `hmmpress` binaries |
| MASPR runtime (`maspr_server.py`, `aden_predict`, `maspr_model.pt`, `bf975f7`) | **no licence** (no LICENSE at `bf975f7`; GitHub API `license: null`) | local HTTP server in `funsuite-maspr` (no funsuite code in that env) |

### 3.4 Clones, weights and databases fetched at setup (never shipped)

| Asset | Licence / terms (source) |
| --- | --- |
| starfish clone (`37a0544`), incl. the two `db/` assets | AGPL-3.0-or-later |
| CASSIS and SMIPS clones | GPL-3.0-or-later |
| BGC_annotation clone | **no licence** |
| BGC-MAC / BGC-MAP checkpoints (Zenodo 10.5281/zenodo.20688675) | CC BY 4.0 (Zenodo record metadata) |
| ESM-2 650M weights (Zenodo 10.5281/zenodo.7566741; `dl.fbaipublicfiles.com`) and `facebook/esm2_t33_650M_UR50D` (`08e4846`) | MIT (Zenodo record; Hugging Face model card) |
| BGC-Finder clone (`873bd12`) | **no licence** |
| CoreFinder classifier `KangHuggingface/BGC-Finder` (`3fd913a`) | MIT (model card at that revision) |
| f-BGM clone + figshare 10.6084/m9.figshare.29396423.v1 | MIT (clone `LICENSE`; figshare record) |
| MASPR clone, model and `adomain_context_training_data.tsv` (Stachelhaus-NN table, T72) | **no licence** |
| `pfam_biosynthetic.txt` (Fungal_ICSBGCs `dd5d13e`) | **no licence** |
| antiSMASH databases (`download-antismash-databases`: Pfam 35.0, KnownClusterBlast 4.0, ClusterBlast, ClusterCompare, CompaRiPPson, MITE, NRPS/PKS models, Resfams, TIGRFAMs) | Pfam CC0 1.0 (InterPro documentation, "License"); KnownClusterBlast / ClusterCompare are built from MIBiG, CC BY 4.0; the others were not checked individually in T65 |
| `PF05141.hmm` (from that Pfam, or the InterPro API) | CC0 1.0 |
| InterPro 110.0 data for SMIPS (InterPro, Pfam, SUPERFAMILY 1.75, SMART 9.0, PROSITE 2026_01, NCBIfam) | InterPro, Pfam, PRINTS and SFLD CC0 1.0 (InterPro documentation); **PROSITE CC BY-NC-ND 4.0** (prosite.expasy.org licence page); **SMART data "free to academics, but not commercial users"** (SMART "Usage terms and conditions"); **SUPERFAMILY: own licence agreement**, free for academic and corporate users after registration (`data/superfamily/1.75/LICENSE` of the archive); NCBIfam not checked |
| ADMET-AI models | inside the MIT wheel |
| CHAMOIS model and HMMs | inside the GPL-3.0-or-later conda package |

### 3.5 Web services

| Service | Terms (source, 2026-09-29) |
| --- | --- |
| ClassyFire (`classyfire.wishartlab.com`; Fiehn lab mirror) | "freely accessible web server. Use and re-distribution of the data, in whole or in part, for commercial purposes requires explicit permission of the authors and explicit acknowledgment of the source material (ClassyFire) and the original publication" (home page) |
| NPClassifier (`npclassifier.gnps2.org`) | no terms of use found; its code (mwang87/NP-Classifier) is MIT |
| Deep-PK (`biosig.lab.uq.edu.au/deeppk`) | "This website is free for all users"; submitted molecules are kept 7 days (privacy page) |

### 3.6 Python packages declared by `pyproject.toml`

Base: biopython (Biopython License Agreement), numpy, pandas (BSD-3-Clause), PyYAML (MIT),
huggingface-hub (Apache-2.0), tqdm (MPL-2.0 AND MIT), pyhmmer (MIT AND BSD), pygustus
(Apache-2.0), natsort (MIT), pydantic (MIT). `ml`: torch (BSD-3-Clause and bundled permissive
licences), fair-esm (MIT), hydra-core (MIT), omegaconf (BSD-3-Clause), rotary-embedding-torch
(MIT). `bgcmac`: rdkit (BSD-3-Clause), scikit-learn (BSD-3-Clause), tensorboard (Apache-2.0),
pytz (MIT), gradnorm-pytorch (MIT). `corefinder`: transformers, tokenizers, safetensors
(Apache-2.0). `structure`: pikachu-chem (MIT), timeout-decorator (MIT). `web`: bokeh
(BSD-3-Clause), plotly (MIT). `dev`: pytest, ruff, snakefmt (MIT). None is copyleft; tqdm's
MPL-2.0 is file-level and only obliges keeping its own files' notices.

### 3.7 Frontend (`web/package.json`)

Runtime (bundled into `web/dist` by `npm run build`): react, react-dom, scheduler (MIT),
lucide-react (ISC), clsx (MIT), tailwind-merge (MIT). Build tools: vite, @vitejs/plugin-react,
tailwindcss, postcss, autoprefixer (MIT), typescript (Apache-2.0), esbuild / rollup (MIT). Of the
189 packages in `web/package-lock.json`: MIT 172, ISC 11, Apache-2.0 4, BSD-3-Clause 1,
CC-BY-4.0 1 (`caniuse-lite`, browser-support data used by the build only). `web/dist` is
git-ignored and not in the sdist or wheel.

## 4. Obligations that apply whatever licence is chosen (the future `NOTICE`)

- **Attribution, CC BY 4.0:** MIBiG ("MIBiG 4.0: advancing biosynthetic gene cluster curation
  through global collaboration", *Nucleic Acids Res.*, DOI 10.1093/nar/gkae1115; data repository
  Zenodo 10.5281/zenodo.14835872) for `tests/fixtures/mibig/clusters.txt` and the KnownClusterBlast
  descriptions in the antiSMASH fixtures; BGC-MAC / BGC-MAP weights (Zenodo 10.5281/zenodo.20688675)
  wherever their predictions are published.
- **Non-commercial restrictions the user inherits** (FunSuite downloads or calls these, never
  redistributes them): MEME Suite 4.12.0 (used by CASSIS and ICS-BGC), PROSITE and SMART data
  (installed with InterProScan for SMIPS), SUPERFAMILY's licence agreement, and ClassyFire's
  commercial re-distribution clause for its classifications.
- **No licence declared** (all rights reserved by default): MASPR (runtime and the Stachelhaus-NN
  table), EvoCatalysis/BGC_annotation, the BGC-Finder code, Fungal_ICSBGCs' `pfam_biosynthetic.txt`.
  FunSuite ships none of them; `funsuite setup` downloads them for the user from the authors'
  public repositories, and FunSuite imports three of them in-process (section 3.2) and mirrors one
  loop of BGC_annotation in `bgc_mac_map.py`. Asking the authors for a licence would remove the
  doubt.
- **Keep upstream notices** when redistributing any environment or container image built from
  `workflow/envs/` or `workflow/containers/` (AGPL/GPL tools inside: antiSMASH, BiG-SCAPE,
  starfish, DIAMOND, CASSIS/SMIPS, CHAMOIS, metaeuk, ...). FunSuite does not publish such images.

## 5. Re-checking

```bash
# upstream licences named above (GitHub API; "null" means no licence file)
for r in antismash/antismash medema-group/BiG-SCAPE egluckthaler/starfish lu-p-us/cassis lu-p-us/smips \
         zellerlab/CHAMOIS abhinadduri/MASPR EvoCatalysis/BGC_annotation HUST-NingKang-Lab/BGC-Finder \
         gnick18/Fungal_ICSBGCs; do
  printf '%s: ' "$r"; curl -s "https://api.github.com/repos/$r" | python3 -c 'import sys,json; print((json.load(sys.stdin).get("license") or {}).get("spdx_id"))'
done
# nothing third-party under the package
git ls-files src/funsuite_bgc_np/data web/node_modules | wc -l    # 0
```
