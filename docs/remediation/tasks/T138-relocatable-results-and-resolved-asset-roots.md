# T138 · A results directory is not relocatable: f-BGM's absolute symlinks break a copy and the ZIP download, and a symlinked `third_party/` breaks InterProScan inside its containers (found in the end-to-end runs)

Phase 4 · effort S · depends on: T116, T123 (`server/app.py`); run before T131 (`tool_assets.py`) · spec: —

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, and the files listed under **Files**. Do not read the audit report or other task files.

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, and the files the card lists. Do **not** read the audit report, its journals, or other task files.
2. Budget: one task = one branch = one commit. A card lists at most ~10 files; if the work grows beyond that, stop, split the remainder into a new card in `docs/remediation/tasks/`, and commit what is done and green.
3. Rules that apply to every card: never reimplement a wrapped tool's algorithm; a missing binary/package/weight is a loud preflight failure; any value not produced by upstream carries `method: funsuite-heuristic:<name>` (T01) or is `null`; anything marked *unverified* in the card is verified against the named upstream source before it is coded, never guessed.
4. Every task ends with: its `Verify` commands run and their output reported honestly; docs touched in the card updated; the Conventional-Commits message printed (commit only when asked); the task's status set in `docs/remediation/README.md`.

## Why this card exists (state on 2026-09-30, origin/main `878cf84`)

Building the demo, the first end-to-end session had to re-link f-BGM's outputs by hand after copying a results tree. Two more things of the same family ("a path that only works where it was made") turned up in the third session. All checked today.

**(a) f-BGM writes absolute symlinks.** `fbgm._link_latest_result` (`fbgm.py:606-621`) points `putative_BGC.csv` and `putative_BGC_detail` at the sample root with `top.symlink_to(source)` (`:618`), and `source` is absolute (`sample_output` comes from `resolve_tool_output_dir`). On a real tree: `fbgm/putative_BGC.csv -> /private/tmp/.../e2e/demo/results/NC_007199.1/fbgm/prediction_result/1790761151/putative_BGC.csv`. The f-BGM manifest already records `run_dir` relative (`fbgm.py:797`).

**(b) What that breaks.** A copied or moved tree has dangling links: what a person or a script opens at `fbgm/putative_BGC.csv` is gone (the consolidation does not read the links: `parsers/fbgm.py` takes the newest `prediction_result/<stamp>/putative_BGC.csv` itself, so it is unaffected). `GET /api/results/download` (`server/app.py:1066-1070`) walks the sample with `os.walk` and calls `zf.write(...)` per file: a dangling link is listed in `files`, and `zf.write` raises `FileNotFoundError` (reproduced in a scratch directory), so the download of a relocated sample is an error. A valid link to a directory (`putative_BGC_detail`) is listed in `dirs`, which `os.walk` does not enter, so it is missing from the ZIP without a word.

**(c) Other absolute paths in the reports.** A scan of a real default-tools tree (`NC_007199.1`, Steps 1-4) and of the non-default tools (`results-full`, CASSIS, SMIPS, starfish) finds absolute paths in these string fields:
- Pointers to files inside the tree: `structures/step2_predictions.json` (`predictions[].raichu_product_svg`, `raichu_pathway_svg`, `specificity_tsv_path`, `metadata.source_file`, `metadata.antismash_dir`, `metadata.specificity_tsv`, `metadata.raichu_svg_dir`); the same SVG fields inside every `bgcs[].structure_prediction` of `consolidated/fungi_bgc_consolidated.json`; `classification/step3_classification.json` (`classification_tsv_path`, `metadata.source_file`); `bioactivity/step4_bioactivity.json` (`bioactivity_tsv_path`, `metadata.source_file`, `metadata.admet_ai.input_csv`, `.output_csv`); `metadata.bigscape.output_dir`; `<sample>_mibig_blast.json` (`reused_from`); `corefinder/<sample>_corefinder_summary.json` (`regions.*.source_genbank`).
- Provenance that is meant to be absolute because it records what ran: `command[]` of the f-BGM/FunBGCeX/CASSIS/SMIPS manifests, `tool_version.*_script` and `interproscan_install`, starfish `toolkit.bin` and `tool_version.executables.*`, `search.database_dir`, CoreFinder `model_dir`, the Stachelhaus-NN table path.

Nothing that *displays* depends on the pointers: `enrich_consolidated_json` runs on every `GET /api/results` (`server/app.py:1022-1024`); it takes an SVG's text from the recorded path only when that file exists and otherwise finds it by BGC id in `<sample>/<STEP2_SVG_DIR>` (`server/pipeline_runner.py:270-316`), and the web app reads no other path field (`web/src/types/bgc.ts:225,227` only declare the SVG paths). The demo copy of session 1 loaded with the scratch results hidden. What does compare absolute strings are the reuse checks, and they fail safe by recomputing: CoreFinder's `run.model_dir` (`corefinder.py:142,714`; about 14 min for 6 regions) and BiG-SCAPE's cache key `pfam_path` (`bigscape.py:759-770`; seconds).

**(d) A symlinked `third_party/`.** `tool_assets.asset_dir_override` resolves symlinks (`tool_assets.py:48-52`), but `default_asset_root` (`:55-63`) returns `third_party_dir() / relative` and `third_party_dir()` (`:32-34`) resolves only `__file__`, not the `third_party` entry itself. With `third_party` a symlink (a git worktree, or a bigger disk), `interproscan_dir()` is a symlinked path that reaches Nextflow as `<dir>/pipeline/main.nf` (`cassis.py:2571`), and InterProScan fails inside its containers with exit 127, `ps_scan.pl: command not found` (Nextflow puts `<pipeline>/bin` on the PATH by the symlink path, which the container does not mount). Seen in the web end-to-end session with a worktree symlink; `FUNSUITE_INTERPROSCAN_DIR=<real path>` works because the override is resolved. **Not reproduced today**: a run needs Docker and about 11 min; the code path (default root not resolved, override resolved) was read.

## Task card

**T138 · Make a results tree copyable and resolve the default asset roots** — S · spec —

Files: `src/funsuite_bgc_np/fbgm.py`, `src/funsuite_bgc_np/server/app.py`, `src/funsuite_bgc_np/tool_assets.py`, `tests/test_fbgm.py`, `tests/test_server.py`, `tests/test_tools.py`, `README.md` (*Results Directory Hierarchy & Idempotent Reuse*), `docs/data_management_plan.md`, `docs/data_dictionary.md` (a note on which path fields are pointers and which are provenance).

Do:
1. `_link_latest_result` creates relative links (`os.path.relpath(source, top.parent)`, `target_is_directory` for the detail directory) and keeps its copy fallback. The test (`tests/test_fbgm.py:264-265` only pins `.resolve()`) also asserts the link target is relative and still resolves after the tree is moved.
2. `_handle_download` no longer fails on a dangling link and no longer drops a directory link silently: archive the target of a link that resolves (walk with `followlinks=True`, mind loops), and for a dangling one skip it and add its name to a `MISSING.txt` inside the ZIP. Tests with a dangling link and a directory link through the existing pattern (`tests/test_server.py:359-399`).
3. `default_asset_root` (or `tool_asset_root`) returns a resolved path, so the default behaves like `FUNSUITE_<TOOL>_DIR`; a test with a symlinked base (patch `tool_assets.third_party_dir`, per CLAUDE.md; `tests/test_tools.py`). Do not change any override behaviour.
4. Documentation: a result tree can be copied and served from another location; which report fields are pointers and which are provenance (lists above); that CoreFinder and BiG-SCAPE recompute after a relocation and why (their record compares the model directory and the Pfam path); how to repair a tree written before this card (`ln -sfn prediction_result/<stamp>/putative_BGC.csv putative_BGC.csv`, same for `putative_BGC_detail`, from `results/<sample>/fbgm/`). **Do not change the data contract**: relativising the pointer fields would touch `models.py`, `web/src/types/bgc.ts`, the dictionary and every reader for no display benefit.

Verify:

```bash
conda activate funsuite-bgc-np
python -m pytest tests/test_fbgm.py tests/test_server.py tests/test_tools.py -q -m "not integration"
python -m pytest -m "not integration" -q
ruff check src workflow tests
# the link, by hand, on a synthetic tree (a real f-BGM run is heavy): relative target, still readable after the move
python - <<'EOF'
import os, pathlib, tempfile
from funsuite_bgc_np.fbgm import _link_latest_result
d = pathlib.Path(tempfile.mkdtemp()); s = d / "a" / "fbgm"; run = s / "prediction_result" / "1790000000"
(run / "putative_BGC_detail").mkdir(parents=True); (run / "putative_BGC.csv").write_text("x\n")
_link_latest_result(s, run)
print(os.readlink(s / "putative_BGC.csv"))                       # relative after the fix, absolute before it
(d / "a").rename(d / "b"); print((d / "b" / "fbgm" / "putative_BGC.csv").read_text())
EOF
# the ZIP download with a dangling link (a scratch results directory; never the real results/)
R=$(mktemp -d); mkdir -p "$R/s/fbgm"; echo ok > "$R/s/fbgm/ok.txt"; ln -s /nonexistent/putative_BGC.csv "$R/s/fbgm/putative_BGC.csv"
funsuite view "$R" --upload-dir "$(mktemp -d)" --host 127.0.0.1 --port 8138 --no-browser & sleep 3
curl -s -o "$R/dl.zip" -w '%{http_code}\n' 'http://127.0.0.1:8138/api/results/download?sample=s'   # 200 (500 before the fix)
unzip -l "$R/dl.zip"                                              # ok.txt and MISSING.txt
kill %1
```

Done when: a fresh f-BGM run leaves relative links, a copied tree keeps working (the links, the ZIP download, the web view), the ZIP has the directory link's content and reports a dangling link instead of failing, a symlinked `third_party/` gives the same asset root as its real path, and the docs say which report fields are pointers and which are provenance.

Commit: `fix: relative f-BGM result links, a ZIP download that survives dangling links, and resolved default asset roots`

## Reporting

End with: the `Verify` output (honest, including failures), the docs you updated, the Conventional Commits message, and the status update in `docs/remediation/README.md`.
