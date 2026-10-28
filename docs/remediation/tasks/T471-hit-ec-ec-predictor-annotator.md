# T471 · HIT-EC v2.0.0 as a default EC-predictor annotator (supersedes T286's ML slot)

**Status:** todo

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
