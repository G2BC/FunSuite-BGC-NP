# T471 · HIT-EC v2.0.0 as a default EC-predictor annotator (supersedes T286's ML slot)

**Status:** done (branch `t471-hit-ec-annotator`, the commit `feat(bgc-annotate): HIT-EC v2.0.0 EC-predictor annotator (T471)`; verified: the checkpoint, driver, standalone command, annotator, cache and rows run for real on a CPU, Af293's 1,065 BGC proteins scored in 885 s at 4 threads with a peak of 2.25 GB, the reconciliation A/B on the real Af293 rows changes no role or level, `tests/test_hitec.py` 48 unit tests and the real-checkpoint integration test pass, the full unit tier and the web tests pass; not verified: `funsuite setup --tools hitec` itself and the named env (the protocol forbids `funsuite setup`; the bootstrap function and the same spec built as a scratch prefix were run), a live web job, the launcher in a browser (backend only, card T497 does the box))

**Feature:** BGC Annotate · new annotator `ec_predictor_hitec` · annotation pack 2026-10-28, lane EC, position 3

Python · effort L · depends on: T265 (runner) · prerequisite of T474 · spec §5 rule 3, §8–9 (new section) · comparison rows A19, A10

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, the spec sections it names and the files under
**Files**. Board protocol as for every card: one task = one branch = one commit in its own worktree; never touch the main checkout,
`~/funsuite-demo/`, `third_party/` or port 8080; no download or configuration at run time (`funsuite setup` does all of it); a missing
binary, package, weight or database is a loud pre-flight failure, never a silent fallback; an upstream value carries
`method: upstream:<tool>@<version>`, a FunSuite rule `method: funsuite-heuristic:<name>`; every number lives in
`TOOL_DEFAULTS["bgc_annotate"]` or `annotation_policies.yaml`, and a change bumps the policy version; reports written before the
card load unchanged; a card lists about ten files, and if the work grows beyond that, split it; set this file's `**Status:**` line.

## Decided (the user, 2026-10-28; board decision 58)

- **U2** EC consensus is essential in BGC annotation. More EC sources are useful, and an EC predictor joins the consensus, as in the *R. edulis* annotation.
- HIT-EC (Dumontet et al. 2026, *Nat. Commun.* 17:1146, doi:10.1038/s41467-026-68727-3) is the ML voter. It abstains below its threshold, runs on CPU and needs no embeddings or structures. On its own external set it reports micro-F1 0.932 against CLEAN 0.889. Independent benchmarks (EC-Bench, Davoudi et al. 2026, doi:10.1093/bioadv/vbag004; EnzymARC, Sartori et al. 2026 preprint, doi:10.64898/2026.08.21.746242) are why it only ever votes in a consensus.
- **Default-on** (`--no-hitec`, `bgc_annotate.hitec.enabled: false`), because the consensus needs a third independent method family.
- Licence: code MIT (the `LICENSE` of tag v2.0.0, "Copyright (c) 2025 DataX Lab@University of Nevada, Las Vegas"; the paper's code-availability statement says MIT). The weights are the `model.ckpt` asset of the GitHub release v2.0.0. Downloaded at setup, never vendored.
- T286 becomes "superseded in part by T471": CLEAN (Yu et al. 2023, doi:10.1126/science.adf2465) and DeepECtransformer stay later cards, as further members of the ML family of P17.

## Why this card exists

- Today the only EC source is eggNOG orthology, so no consensus is possible.
- The *R. edulis* annotation used HIT-EC v2.0.0 as the independent third vote (Methods Report v2 §12, Table S-F3).
  - It ran on this Mac on CPU (env pins python 3.9, torch 1.13.1, pytorch-lightning 1.9.0).
  - It scored 11,078 proteins as 12,097 windows in 3,012 s on 3 threads (0.249 s per window, from `hitec_run.log`).
  - A Step 2 run of about 1,000 BGC proteins therefore costs minutes.
- Sensitivity measured in *R. edulis*: raising the threshold from 0.4 to 0.5, 0.7 and 0.9 gave 865, 858, 831 and 790 proteins with a consensus complete EC.

## Evidence (comparison table `FunSuite_Step2_vs_Redulis_comparison_rows.tsv`, Claude Science, 2026-10-28)

Measured on the existing Af293 Step 2 output (`results/GCF_000002655.1/bgc_annotate`, 23 Oct 2026; policies 1.5.1, sha256 equal
to HEAD `6121227e`) and on the *R. edulis* NMJ514 Methods Report v2. Re-check every line number before editing.

- **A19 · Planned EC predictors (T286) vs HIT-EC practice.** FunSuite today: T286 (not built) plans DeepECtransformer and CLEAN predictions as opt-in ml_prediction ec_number rows. These are capped at E4 (P3) and never inform the level (ec_number is in never_informs_level).
  Measured: §12 [Paper B] numbers above.
  Code: docs/bgc_annotate.md:795; src/funsuite_bgc_np/annotation_vocab.yaml:305-310; src/funsuite_bgc_np/resources/annotation_policies.yaml:34-45; docs/bgc_annotate.md:528

## Task

1. **Environment `funsuite-hitec`** (`workflow/envs/hitec.yaml`): the authors' `requirements.txt` (python 3.9, torch 1.13.1, pytorch-lightning 1.9.0, numpy 1.23.5, scikit-learn 1.2.2), from conda-forge/PyPI, measured working on osx-arm64.
   - First test whether the released checkpoint loads and reproduces the reference predictions under a current torch, and record the result.
   - Python 3.9 is past end-of-life. Record it as a justified exception to the latest-release rule if the authors' pins are needed.
2. **Setup tool `hitec`.**
   - Code archive of tag v2.0.0 (commit `c4779b6cbd…`; write the full sha after reading it) pinned by size and sha256.
   - `model.ckpt` pinned at **445,155,959 bytes**, sha256 **`f9e84975d7e06dbd2fd96e218ddad37fdab51c4ff2ee6d10b65b58b8fcbc9da8`**.
   - The pre-flight checks both.
3. **Driver.**
   - Import upstream's model module unchanged and load the checkpoint's `state_dict`; no reimplementation of the architecture. CPU, threads from `available_cpus()`.
   - Proteins longer than 1,023 aa (HIT-EC's training maximum) are scored on 1,023-aa windows, stride 512, the last window anchored at the C-terminus, keeping the per-class maximum probability. Label this `funsuite-heuristic:hitec-windowing`, with qualifiers `windowed` and `n_windows`.
   - Threshold: the released code's rule. A full EC when the level-4 sigmoid is > `TOOL_DEFAULTS["bgc_annotate"]["hitec_min_probability"]` (0.4); otherwise a partial EC from the deepest passing level.
4. **Rows.**
   - New vocabulary feature type `ec_prediction`, with `feature_id` `EC:<ec>` and qualifiers: per-level probabilities, `depth`, `windowed`, `model: HIT-EC 2.0.0`, the threshold, and the T489 EC status.
   - `method: upstream:hit-ec@2.0.0`; the windowing heuristic is recorded separately.
   - Level hint E4. Listed in `never_informs_level`: an EC never raises a level (§5 rule 3), and the row votes only through P17 (T474).
5. **Wiring.**
   - Cache by sequence key and chunk through the runner.
   - The three paths: CLI, Snakemake adapter and web runner.
   - `setup_tools` (`KNOWN_TOOLS`, `TOOL_ENVS`), `ToolRegistry`, the README integration-status row and the data dictionary.
6. **Leakage statement.** HIT-EC was trained on UniProt, PDB and KEGG sequences, so its accuracy on Af293 is in-sample. T441's hold-out modes filter reference databases, not model training data; state this as for f-BGM.
7. **Tests.**
   - Unit tier with a mocked model: 3 short proteins plus one 2,500-aa protein for windowing.
   - Integration: 5 Swiss-Prot Fungi proteins with experimental ECs.

## Files

`src/funsuite_bgc_np/hitec.py` · `src/funsuite_bgc_np/hitec_driver.py` · `src/funsuite_bgc_np/bgc_annotate/hitec.py` ·
`workflow/envs/hitec.yaml` · `workflow/scripts/adapters/hitec.py` · `src/funsuite_bgc_np/setup_tools.py` ·
`src/funsuite_bgc_np/annotation_vocab.yaml` · `src/funsuite_bgc_np/defaults.py` · `tests/test_hitec.py` · `docs/bgc_annotate.md` (new
section, §8 table, §9 row) · `docs/third_party_licenses.md`, `NOTICE`, `README.md` · `docs/remediation/tasks/T286-…md` (status line only)

## Verify

```bash
funsuite setup --tools hitec && funsuite setup --check-only --tools hitec
python -m pytest tests/test_hitec.py -q
funsuite bgc-annotate --annotators ec_predictor_hitec <Af293 run dir>   # report runtime, peak RSS, rows, windowed proteins
```

## Acceptance

- The Af293 BGC proteins (1,065 distinct sequences) are scored. The Outcome reports runtime, peak RSS, the number of proteins with a full or partial EC, and the windowed count.
- No level or role changes on Af293: `ec_prediction` informs nothing until T474.

Commit: `feat(bgc-annotate): HIT-EC v2.0.0 EC-predictor annotator (T471)`

## Outcome

Built on 2026-10-28 on branch `t471-hit-ec-annotator` (base `origin/docs-board-annotation-pack-2026-10-28`). The spec is `docs/bgc_annotate.md` §26
(§4.1 row `ec_prediction`, §8 default row, §9 licence row); the data dictionary, README, CLAUDE.md, `NOTICE` and
`docs/third_party_licenses.md` follow. T286 is marked superseded in part (status line only).

**Upstream facts read first** (GitHub API and the files, 2026-10-28). Tag `v2.0.0` = `c4779b6cbd88b90c92f1c4aeaafeee5c16d95645`; the one
release asset `model.ckpt` is 445,155,959 bytes, sha256 `f9e84975...9da8` (the card's numbers, equal to the API's `digest`); the tag archive is
4,788,982 bytes, sha256 `80251e9f...0c8c` (equal in two downloads). Code is MIT (the `LICENSE` and the README; no licence field in the API); the weights state
no licence of their own. `requirements.txt` lists python 3.9.16, torch 1.13.1, pytorch-lightning 1.9.0, numpy 1.23.5, scikit-learn 1.2.2, tqdm
4.65.0 and **not** `keras-preprocessing`, which `utils/tokenizer.pickle` (a pickled Keras character tokenizer) needs. The **threshold is only in
`Demo.ipynb`** (`thresh=0.4`, `probs_l4 > thresh`, level 4 only), the model has 1,024 positions (a longer protein cannot be scored: the card's windowing),
`utils/label_encoder.pkl` holds the 4,255 level-4 classes (pickled with scikit-learn 1.5.1) and **no table for levels 1 to 3**. So the partial EC and the
names of levels 1 to 3 are FunSuite's (`funsuite-heuristic:hitec-partial-ec`; sorted distinct prefixes, which give exactly 7, 72 and 268 and which were checked:
top-1 equal to the true prefix at levels 1 to 3 in 145, 130 and 131 of 150 proteins, against 17, 0, 0 reversed and 7, 25, 0 shuffled).

**Does a current torch load the checkpoint?** Yes. Python 3.12.16 + torch 2.14.1 + pytorch-lightning 2.6.6 (+ numpy 2.5.4, scikit-learn 1.9.1) loads
it (with `weights_only=False`) and answers every one of the 4,602 class probabilities of 150 proteins of the authors' external set within 3.9e-6 of the
authors' own stack (python 3.9.16, PyPI torch 1.13.1 wheel, pytorch-lightning 1.9.0, built here: conda-forge's osx-arm64 torch 1.13.1 has no
`torch.distributed` and pytorch-lightning 1.9.0 cannot import), with 0 of 690,300 threshold decisions different and the same level-4 top-1 for 150 of 150.
So `workflow/envs/hitec.yaml` pins the current stack and **no exception to the latest-release rule is taken**. One cost, measured: conda-forge's osx-arm64
torch uses OpenBLAS, 0.74 s per 1,023-residue window on 3 threads against 0.17 s with the old Accelerate wheel; `libblas=*=*accelerate` gives 0.17 s again
with the same probabilities. One spec file for three platforms was kept (linux-64 and osx-64 resolve to MKL builds; solved, not built); card T497 decides
a macOS file.

**What changed.** New: `src/funsuite_bgc_np/hitec.py` (pins, pre-flight, `bootstrap_hitec`, `HitecDriver`), `hitec_driver.py` (upstream's
`model.model.Model` imported unchanged; windows of 1,023 residues every 512, the last at the C-terminus, per-class maximum; the 0.4 rule), `bgc_annotate/hitec.py`
(annotator `ec_predictor_hitec`, rows, summary, `funsuite hitec`), `workflow/envs/hitec.yaml`, `workflow/scripts/adapters/hitec.py`, `tests/test_hitec.py`, the
fixture `tests/fixtures/annotation/hitec/`. Edited: `setup_tools.py` (`SetupStep`, `KNOWN_TOOLS`, health, bootstrap), `setup_envs.py`, `cli.py`
(`funsuite hitec`, `bootstrap-hitec`, `--no-hitec`), `defaults.py` (`bgc_annotate.hitec_min_probability` 0.4, `hitec` section, `timeouts.hitec`),
`annotation_vocab.yaml` 1.7.0 (annotator, feature type `ec_prediction`), `annotation_policies.yaml` 1.7.0 (`ec_prediction` in `never_informs_level`), `common.smk`,
`factory.py`, `config/`, `server/pipeline_runner.py` and `app.py` (the `hitec` JSON boolean, the job record, `launcher_tool_availability()["hitec"]`), and the
tests that count annotators, commands, envs and keys. Web: `annotationRecord.ts` lists the annotator, two text lines name it, tests follow (no component
added). **Not done, in T497:** the launcher box and readiness notice, the macOS spec. **Not done, by dependency:** the EC consensus that reads these rows
(T474) and the ENZYME status qualifier of T489 (the rows record the number the model gave and nothing else).

**Measured on Af293** (`funsuite bgc-annotate --annotators ec_predictor_hitec` on a copy of `results/GCF_000002655.1`, 4 threads, a Mac running other jobs, the
OpenBLAS environment built from `hitec.yaml`; RSS of the process tree polled every 2 s): the 1,065 distinct BGC proteins in **885 s** (5 chunks, 1,242 windows),
**peak 2.25 GB**; 78 proteins **windowed**; **196 proteins with a complete EC** (211 rows, 133 distinct numbers), **681 with a partial EC only**, 188 abstained
(950 rows on 877 of 1,066 genes; by depth 353, 132, 254, 211). The standalone `funsuite hitec` on the five Swiss-Prot fungal proteins: 4 of 5 exact (a
2,233-residue enzyme in 4 windows), the glucose oxidase only a partial `1.1.-.-`.
**No role or level change:** the real 112,075 rows of the 13 annotators of 2026-10-23 reconciled with and without these rows under policy 1.7.0: of 1,066 genes none
changed role, level, class, integrity, flags or conflicts (E1 72, E2 9, E3 948, E5 37 both ways); only each gene summary's "13 annotators" became 14, and `tools_run`.

**Observations for T474 and T441.** (1) 681 proteins get a partial EC only, 353 of the rows at level 1 (`EC:2.-.-.-`): the model's four levels are not consistent
(the glucose oxidase has level 2 `1.1` at 0.94 while level 1 `1` is 0.14), so a vote should probably count complete ECs, or partial ones from a depth T441
calibrates. (2) 37 genes get `EC:2.3.2.27`, RING-type E3 ligases: nothing a BGC consensus would use. (3) The model is in-sample on UniProt (spec §26.7).

**Verify.** Run: the bootstrap function into `$SCRATCH/T471/hitec` (not `funsuite setup`, forbidden by the protocol) and `check_tool_health("hitec")` -> ready;
`python -m pytest tests/test_hitec.py -q` 48 passed; `FUNSUITE_HITEC_ENV=... FUNSUITE_HITEC_DIR=... python -m pytest -m integration tests/test_hitec.py` 1 passed
(16 s, 1.27 GB); `python -m pytest -m "not integration" -q`: 6337 passed, 1 failed (`tests/test_server.py::TestOpeningASampleWritesNothing::
test_concurrent_opens_all_serve_the_same_dataset_and_write_nothing`, a threaded-server test that passes alone: load of the Mac); `ruff check src workflow tests`
0 findings; `snakefmt --check workflow Snakefile` clean (after formatting `common.smk`); `snakemake -n --configfile .tests/integration/config/config.yaml` plans 14 jobs;
`npm --prefix web test` 1859 tests, 1841 pass, 0 fail, 18 skipped; `npm --prefix web run build` ok.
