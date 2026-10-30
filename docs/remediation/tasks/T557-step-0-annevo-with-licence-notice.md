# T557 · ANNEVO v2.3.2 as a default member, installed with its licence notice and an opt-out

**Status:** done (branch `t557-step0-annevo`, stacked on `t556-step0-helixer` 6eeaacfa, this commit; verified: 76 unit tests (pins vs spec, the licence notice printed before any download, the installer, the opt-out in setup and in the registries, the pre-flight, the runner against a stand-in, the commands and the workflow side) and 6 integration tests of the real ANNEVO v2.3.2 on osx-arm64 plus the regression golden (60 kb fragment of Af293 chromosome 1: 16 genes in 21 s, 0.9 GB; rerun and 1 vs 4 CPUs byte-identical; genes unchanged next to another record; a run directory over 100 characters; gene-free and 800 bp inputs; no IP traffic under `sandbox-exec`); the real `funsuite bootstrap-annevo` against GitHub; ruff, the full unit tier, snakefmt, `snakemake -n`; merged with origin/main d52a7628 after T555-T557 (policy 1.5.0; unit tier 9254 passed, web 2078 passed and built; `funsuite gene-prediction --strategy annevo` re-run for real on the merged tree: 16 genes kept, 0 rejected, outputs written); not verified: Linux (solved only), a native Intel Mac (the osx-64 environment ran under Rosetta 2 on this host), a GPU, a sequence over 1 Mb)

**Feature:** Step 0 · Gene Prediction · lane Predictors

Setup + Python · effort M · depends on: T543 (D3), T548 (pattern), T551

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, the spec sections it names and the files under
**Files**. Board protocol as for every card: one task = one branch = one commit in its own worktree; never touch the main checkout,
`~/funsuite-demo/`, `third_party/` or port 8080; no download or configuration at run time (`funsuite setup` does all of it); a missing
binary, package, weight or database is a loud pre-flight failure, never a silent fallback; an upstream value carries
`method: upstream:<tool>@<version>`, a FunSuite rule `method: funsuite-heuristic:<name>`; every number lives in
`TOOL_DEFAULTS["gene_prediction"]`, and a change bumps the Step 0 policy version; reports written before the card load unchanged; a card
lists about ten files, and if the work grows beyond that, split it; set this file's `**Status:**` line. Anything this card marks
*unverified* is checked against the named upstream source at the pinned release before it is coded, never guessed.

## Why this card exists

ANNEVO is tied with Tiberius on structure (gene F1 0.413 vs 0.421; Tiberius − ANNEVO = +0.009 [-0.004, +0.021]). Its licence
grants use only "to academic institutions and non-profit organizations" for non-commercial research. The user put it in the
default (2026-10-29), so it follows the KOfam pattern (decision 61): a default install, the notice first, an opt-out.

## Evidence

- Tag v2.3.2, commit `37bdd9aa62ddf24fa55941fb827061f7ed49ce53`. The code self-reports "ANNEVO (v2.3.1)" in its GFF header
  (`src/gene_decoding.py`).
- Model `saved_model/ANNEVO_Fungi.pt` in the repository at the tag, sha256
  `bb0fa9fe9d9dfda3d7c1b8e96560a24bdf1072282bfd14e520c0f1c9c3c80262`.
- `ANNEVO.yml` is a linux-64 CUDA 12.1 spec. The working macOS env was Python 3.10, conda `pytorch=2.1.0` (CPU), and the
  README's pins `bcbio-gff=0.7.1 h5py=3.14 torchmetrics=0.8.2 pandas=2.3.3 numpy=1.26.4 tqdm=4.67.1 numba=0.65.1 biopython bx-python`.
- ANNEVO uppercases its input. Its raw GFF3 puts comment lines before `##gff-version 3` (invalid), so it needs a normalised
  copy.
- The run was `python ANNEVO/annotation.py -g <in.fa> -m ANNEVO_Fungi.pt -l Fungi -o out.gff3 -t <threads> --num_workers <n>`.
- Benchmark v1 ran ANNEVO under a sandbox shim (ProcessPool → ThreadPool), which changed no algorithm. Native runs were never
  timed.
- The training list is not public (GitHub issue #30).

## Task

1. **Default setup installs ANNEVO.**
   - Before downloading, print the licence's grant and commercial-use sentences.
   - Clone at the pinned commit into `third_party/annevo/` and check the model's sha256.
   - `funsuite setup --skip annevo` is the opt-out for users outside the grant. It is recorded, so `combined` runs
     without ANNEVO and the report says `opted_out` (T547).
2. Environment `workflow/envs/annevo.yaml`, runner, `funsuite annevo`, adapter, and GFF3 normalisation (raw kept).
3. Record both the tag (v2.3.2) and the self-reported version in the report.
4. Tests:
   - `combined` lists ANNEVO;
   - after `--skip annevo`, `combined` runs and reports `opted_out`;
   - the single-predictor strategy `annevo` refuses to run when ANNEVO is not installed.
5. Add `NOTICE`, `docs/third_party_licenses.md` and README entries (non-commercial, academic/non-profit grant).

## Files

`workflow/envs/annevo.yaml` · `src/funsuite_bgc_np/setup_envs.py` · `src/funsuite_bgc_np/setup_tools.py` · `src/funsuite_bgc_np/gene_prediction/annevo.py` ·
`src/funsuite_bgc_np/cli.py` · `workflow/scripts/adapters/annevo.py` · `NOTICE` · `docs/third_party_licenses.md` · `README.md` · `tests/test_annevo_runner.py`

## Verify

```bash
funsuite setup --tools annevo
python -m pytest tests/test_annevo_runner.py -q
```

## Acceptance

- The notice is printed before any download (test of setup's output).
- Two native runs on T554's fixtures are identical and equal T554's golden outputs.

Commit: `feat(gene-prediction): ANNEVO in the default, with its licence notice and opt-out (T557)`

## Outcome

Stacked on T556: the runner follows the shape T549 set; nothing of T551's gate is needed.

- **Licence and opt-out** (`gene_prediction/annevo.py`, `setup_tools.OPT_OUT_TOOLS`, `resolve_opt_outs`, `funsuite setup --skip`): `bootstrap_annevo` prints the licence's grant, its limit and its definition of a commercial use,
  quoted from the LICENSE of the tag, **before it downloads anything** (a test records what had been printed when the first download started). `funsuite setup --skip annevo` installs nothing, records the choice in
  `<FUNSUITE_ANNEVO_DIR>/funsuite_annevo_opted_out.json` and succeeds (state `opted_out` in the setup report and the audit); a plain setup keeps it, `--tools annevo` opts back in; `--skip` cannot be combined with
  `--check-only` or `--tools annevo` and refuses a tool with no opt-out. While the record exists `strategy_tools("combined")` and `required_tools_for_step` leave ANNEVO out (the combination and its `opted_out` report line are T559's),
  and `funsuite annevo` and the strategy `annevo` fail with the opt-out message naming the licence.
- **Deviation from the card: files, not a clone.** The card says "clone at the pinned commit". ANNEVO is not a package, and a clone is 333 MB with five lineages' models and needs `git`; setup fetches the 13 files a Fungi run needs
  (11 code files, the LICENSE, `saved_model/ANNEVO_Fungi.pt`) from `raw.githubusercontent.com/xjtu-omics/ANNEVO/<commit>/<path>`, each pinned by size and sha256 (58.7 MB), compared with the tag's archive on 2026-10-30.
  The sha256 of the model is the card's (`bb0fa9fe...0262`).
- **Environment** (`workflow/envs/annevo.yaml`, `CondaEnvSpec("annevo", ..., "funsuite-annevo")`, `FUNSUITE_ANNEVO_ENV`, no post-deploy script): python 3.10.22, conda-forge pytorch 2.1.0 `cpu_generic_py310*`, numpy 1.26.4, h5py 3.14.0,
  pandas 2.3.3, tqdm 4.67.1, numba 0.65.1, biopython 1.88, bcbio-gff 0.7.1, torchmetrics 0.8.2, bx-python 0.15.1 and **pydeprecate 0.3.2** (torchmetrics 0.8.2 declares it and its conda package does not require it: a
  first environment built without it failed `pip check`; rebuilt from the final spec, 78 packages, `pip check` clean). **Platforms measured:** osx-arm64 native (built and run); osx-64 under Rosetta 2 (`CONDA_SUBDIR=osx-64`,
  built and run: 95.9 s against 21.2 s, **GFF3 and candidates table byte-identical**); linux-64 solved only (`--dry-run`).
- **Findings in the first real runs.** (1) `torch_shm_manager` failed with `no response from torch_shm_manager` when TMPDIR was the run directory: its Unix socket path is `$TMPDIR/torch-shm-dir-XXXXXX/manager.sock` and macOS
  allows 104 bytes; the runner sets a short TMPDIR (`short_temp_directory`) and ANNEVO's own intermediate file goes to `raw/annevo/tmp` (tested with the real tool from a run directory over 100 characters).
  (2) `--num_workers 0` is a ValueError (`persistent_workers`): at least one. (3) The GFF3 has no `##gff-version` line (the card's finding): the normalised copy adds it, the raw file is kept. (4) The code writes `ANNEVO (v2.3.1)`
  for the tag v2.3.2: both are recorded (`version` and `parameters.self_reported_version`) and a header that names yet another version fails the run. (5) The OS sandbox for the no-network test must deny IP and leave Unix
  sockets (`(deny network*)` stops `torch_shm_manager`); the test first proves the profile blocks a TCP connect.
- **Runner** (`run_annevo`; `funsuite annevo`; the adapter; the strategy `annevo`; `combined` lists ANNEVO as its fifth member): ANNEVO's defaults stated in `TOOL_DEFAULTS["gene_prediction"]["annevo"]` (policy version 1.3.0),
  `upstream:annevo@2.3.2` with the commit, the model and its sha256; one candidate per transcript with the gene line's score, no protein file; no gene is an answer.
- **Determinism (decision 17), real ANNEVO on the 60 kb fragment:** a rerun, 1 CPU and 4 CPUs give a byte-identical raw GFF3, normalised copy and candidates table. **Contig independence:** the fragment alone against the same
  record next to a second one (the reverse complement of its first 30 kb): the gene, mRNA and CDS lines of the fragment are identical.
- **Real-data check:** 16 transcripts in 16 genes in 21 s at 4 CPUs (14 s the network, 3 s the decoding) and 0.9 GB peak (geneML 22 genes, Vipsania 18, Tiberius 14, Helixer 27 on the same fragment).
- **Acceptance.** "Two native runs on T554's fixtures equal T554's golden": T554's fixtures do not exist yet; the golden is the 60 kb fragment's (`tests/fixtures/gene_prediction/real/annevo_af293_chr1_frag60k.cds_structures.txt`),
  and `tests/test_gene_prediction_regression.py` compares a fresh run with it.
- **Licence files:** `NOTICE`, `docs/third_party_licenses.md` (sections 3.3 and 3.4), the README (environments, setup, assets, pre-flight and Step 0 sections), `CLAUDE.md`, `docs/gene_prediction.md` §4.6 and the data dictionary.
  ANNEVO is flagged for decision 13's public-release review: the LICENSE forbids commercial use, and a build or image that bundled it would carry its terms.
- **User command:** `funsuite setup --tools annevo` (prints the licence first), then `conda deactivate && conda activate funsuite-bgc-np`; `funsuite setup --skip annevo` for a user outside the grant;
  `funsuite annevo --assembly path/to/starship.gbk --output-dir results/starship_annevo --cpus 4`.
- **Merge with main (T551, T552, T562-T564).** The stack was merged with origin/main d52a7628. The three predictors plug into T551's gate through the generic `_gene_prediction_command` (`funsuite gene-prediction --strategy vipsania|helixer|annevo` gates and writes `<sample>.gbk/.gff3/.faa`, `rejected_models.tsv` and `gene_prediction.json`, tested for each with its stand-in); `GENE_PREDICTION_STRATEGIES` in `common.smk` is the factory's sorted list (annevo, geneml, helixer, tiberius, vipsania); `combined` lists the five predictors, then `metaeuk` and `gene_evidence` (ANNEVO left out after an opt-out); the Step 0 policy version is 1.5.0 (main's 1.4.0 and one bump for T555-T557; T578 also heads for 1.5.0, the orchestrator renumbers whichever merges second) and the tests read it as "at least". The spec sections of this stack are §4.6 (Vipsania), §4.7 (Helixer) and §4.8 (ANNEVO): main's §4.4 and §4.5 are the evidence sets and MetaEuk.
