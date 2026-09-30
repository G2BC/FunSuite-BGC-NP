# T112 · BGC-MAC/MAP memory on large regions: whole proteins padded to the longest one per batch of 32 (found in T85, T102)

Phase 4 · effort M · depends on: T85, T102; after T100 (its memory measurement and the declared `step3.mem_mb`) · spec: —

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, and the files listed under **Files**. Do not read the audit report or other task files.

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, and the files the card lists. Do **not** read the audit report, its journals, or other task files. If the card says "spec: C1.3", the task file already embeds that paragraph.
2. Budget: one task = one branch = one commit. A card lists at most ~10 files; if the work grows beyond that, stop, split the remainder into a new card in `docs/remediation/tasks/`, and commit what is done and green.
3. Rules that apply to every card: never reimplement a wrapped tool's algorithm; a missing binary/package/weight is a loud preflight failure; any value not produced by upstream carries `method: funsuite-heuristic:<name>` (T01) or is `null`; anything marked *unverified* in the card is verified against the named upstream source (fetch it) before it is coded, never guessed; a wrapper that cannot run on this host is marked unverified in its docstring and README.
4. Every task ends with: its `Verify` commands run and their output reported honestly; docs touched in the card updated; the Conventional-Commits message printed (commit only when asked); the task's checkbox ticked in `docs/remediation/README.md`.
5. Statuses in `docs/remediation/README.md`: `todo` / `in-progress (branch)` / `done (commit)` / `blocked (why)`.

## Standing rules

never reimplement a wrapped tool's core algorithm; a missing binary/package/weight is a loud preflight failure, never a silent fallback; any value not produced by the upstream tool says so in its `method`/provenance field; a wrapper that cannot be exercised on this host is marked **unverified pending an environment where the real tool is present**. Efforts: S < 1 day, M 1–3 days, L 3–7 days, XL > 1 week.

## Why this card exists (state on 2026-09-29, tip `322d859`)

- The embedding loop mirrors upstream's `generate_embedding` (`bgc_mac_map.py:991-1026`): `DataLoader(..., collate_fn=alphabet.get_batch_converter(), batch_size=32, shuffle=False)` (`ESM_BATCH_SIZE = 32`, `:863`), so the proteins of one BGC, in the order `bgc.get_enzyme_list()` gives them, go through ESM-2 650M in batches of up to 32 that the batch converter pads to the longest protein of the batch. Truncation to 1022 tokens is applied on CUDA only (`ESM_MAX_TOKENS`, `:864`; `toks[:, : self.ESM_MAX_TOKENS]` under `if self.device.type == "cuda"`, `:1015-1017`), as upstream does, so on CPU/MPS a long protein is embedded whole and the same BGC can score differently on a CUDA host.
- A protein without domains contributes its whole translation (module docstring, `:23`), so one long CDS (T102 met a region with a 3839-aa CDS) sets the padded length of its whole batch. Attention memory grows with batch × heads × length²; **an estimate to verify, not a measurement**: with ESM-2 650M's 20 heads and float32 scores, one layer's attention matrix for 32 proteins padded to 3841 tokens is about 32 × 20 × 3841² × 4 B ≈ 38 GB before any other tensor; the runner must confirm the head count and that the installed fair-esm materialises the matrix.
- Measured before (session notes): Step 3 peaked at 15–38 GB on a 32 GB Mac (T100's background), one run took about 16 GB for 5 BGCs; a full web Step 1-4 run was impractical until the driver moved to its own env (T85). `config/config.yaml` declares `mem_mb: 4000` for `step3`, which bounds nothing (T100 sets it from a measurement).
- T132 (call upstream's `generate_embedding` instead of mirroring it) is decided (decision 24). If it runs first, upstream's batching is what runs and options (b) and (c) below no longer exist: this card then only measures, documents and sets `mem_mb`.
- Constraint: upstream behaviour must not change silently. Sorting proteins by length before batching, or a smaller batch, changes only the padding a protein sees; whether the first-token representation is unchanged by padding length is a numerical fact to check on real BGCs, not an assumption.

## Task card

**T112 · Bound BGC-MAC/MAP's memory on regions with long proteins, without changing what upstream computes** — M · spec — · depends T85, T102 (after T100)

Files: `src/funsuite_bgc_np/bgc_mac_map.py`, `src/funsuite_bgc_np/bgc_mac_map_driver.py`, `config/config.yaml` (`step3.mem_mb`, the value T100 set), `config/README.md`, `docs/step_03_chemical_classification.md`, `tests/test_bgc_mac_map.py`.

Do:
1. **Measure** (in `funsuite-bgc-mac-map`, one BGC per run, `/usr/bin/time -l` on macOS or `-v` on Linux): peak resident memory against the BGC's longest protein and its protein count, on real BGCs of a sample with long proteins (the T102 sample's 3839-aa region) and on ordinary ones; also the time. Print the token-length distribution per BGC. Record the table in the commit message and in the Step 3 doc.
2. **Compare batching strategies on the same BGCs**: (a) upstream order (today), (b) proteins sorted by length before batching, (c) batch size reduced when the longest protein is long. For each, the maximum absolute and relative difference of the layer-33 first-token vectors against (a) and the effect on the final BGC-MAC probabilities and BGC-MAP scores. Read `data_preparation/esm2_emb_cal.py` of the pinned upstream commit again before touching the loop.
3. **Decide by the numbers.** If (b) or (c) leaves the vectors equal within float tolerance (say the tolerance you measured, stated), adopt it, record `esm_batching: "<strategy>"` in the Step 3 metadata/provenance so the deviation from `generate_embedding` is visible, and pin the equivalence in a test on a small synthetic batch. If not equal, keep upstream's batching and only document the memory law and set the declared `step3.mem_mb` from the measurement, so `--resources mem_mb=<RAM>` bounds parallel jobs.
4. **Document the hardware dependence** that already exists upstream (1022-token truncation on CUDA only): the same BGC can score differently on CUDA and on CPU/MPS; say it where the scores are described. Do not change it.
5. A protein longer than what the host can embed must fail loudly with the protein's name and length and the memory needed, not swap the machine to death (a length guard whose limit comes from the measurement, recorded as a `not_computed` reason for that BGC if the run continues).

Verify:

```bash
conda activate funsuite-bgc-np
python -m pytest tests/test_bgc_mac_map.py -q
python -m pytest -m "not integration" -q
ruff check src workflow tests
S="$(mktemp -d)" && cp -R results/GCA_014839625.1 "$S/"
/usr/bin/time -l funsuite classify "$S/GCA_014839625.1" --log-dir "$S/logs"       # peak RSS before/after the change, same sample
```

Done when: peak memory per BGC is measured and documented against its longest protein, the declared `mem_mb` of Step 3 matches the measured peak, any batching change is proven numerically equivalent (or not made) and recorded in the output, and the CUDA/CPU truncation difference is documented.

Commit: `perf(bgc-mac-map): bound ESM-2 memory on long proteins; document the measured peak` (or `docs(...)` if upstream batching is kept)

## Reporting

End with: the `Verify` output (honest, including failures), the docs you updated, the Conventional Commits message, and the status update in `docs/remediation/README.md`.
