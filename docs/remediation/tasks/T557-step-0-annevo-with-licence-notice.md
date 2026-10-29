# T557 · ANNEVO v2.3.2 as a default member, installed with its licence notice and an opt-out

**Status:** todo (T543 decided 2026-10-29: ANNEVO runs in the default, installed with its licence notice)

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

*Written by the session that runs this card.*
