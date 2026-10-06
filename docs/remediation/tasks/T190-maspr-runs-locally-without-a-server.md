# T190 · MASPR runs locally in its own environment: no `uvicorn` server, no HTTP port (user request after the demo, 2026-10-06)

Phase 5 · effort M · depends on: — (T37 wrote the server wrapper, T85 / T86 set the driver pattern) · spec: —

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, and the files listed under **Files**. `AGENTS.md` and `CLAUDE.md` ("Wrapping external bioinformatics tools", "Setup & preflight") apply to every line of this card.

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, and the files the card lists. Do **not** read the audit report, its journals, or other task files.
2. Budget: one task = one branch = one commit. A card lists at most ~10 files; if the work grows beyond that, stop, split the remainder into a new card in `docs/remediation/tasks/`, and commit what is done and green.
3. Rules that apply to every card: never reimplement a wrapped tool's algorithm; a missing binary/package/weight is a loud preflight failure, never a silent fallback; any value not produced by upstream carries `method: funsuite-heuristic:<name>` or is `null`; anything marked *unverified* in the card is verified against the named upstream source (read it at the pinned commit) before it is coded, never guessed. Nothing is downloaded at run time (`AGENTS.md` Mandatory Rule).
4. Every task ends with: its `Verify` commands run and their output reported honestly; docs touched in the card updated; the Conventional-Commits message printed (commit only when asked); the task's status set in `docs/remediation/README.md`.

## Why this card exists (state on 2026-10-06, origin/main `5f18d65`)

The user, after the demo: "maspr should be local and not via server", and "both maspr and npclassifier must be encapsulated in the same way as the other third party tools".

Today `src/funsuite_bgc_np/maspr.py` launches the upstream `maspr_server.py` (FastAPI) with `uvicorn maspr_server:app` from the pinned clone `third_party/maspr` (commit `bf975f7`, `MASPR_PINNED_SHA`) in the helper env `funsuite-maspr` (`workflow/envs/maspr.yaml`, `FUNSUITE_MASPR_ENV`), waits for the port (`--maspr-timeout`, `step2.maspr_startup_timeout`, default 900 s while ESM-2 650M loads) and `POST`s every A-domain sequence to `/predict` over loopback HTTP (`MasprRunner` in `step2_structure_predictor.py`, `funsuite maspr`, `funsuite structure --engine maspr`, the web runner, the Snakemake `MasprAdapter`). The server is a moving part with failure modes that have nothing to do with the prediction (a busy port, a startup wait, a process to kill, a firewall prompt).

The other wrapped tools of this kind do not run a server: BGC-MAC / BGC-MAP run as one `python -m funsuite_bgc_np.bgc_mac_map_driver request.json response.json` process per sample in the interpreter of their named env (T85), the FunBGCeX launcher and the CoreFinder driver run with their env's interpreter (T86), CHAMOIS runs its `chamois` binary from its env (T51). MASPR must follow that shape: a process in the `funsuite-maspr` interpreter, JSON in, JSON out, the model loaded once per process.

## Task card

**T190 · Replace the MASPR server by a batch driver that calls upstream's own inference code in `funsuite-maspr`** — M · spec —

Files (expected; stop and split if it grows past ~10): `src/funsuite_bgc_np/maspr.py`, a new driver (`src/funsuite_bgc_np/maspr_driver.py` or a script beside it: see 2), `src/funsuite_bgc_np/step2_structure_predictor.py` (`MasprRunner`), `src/funsuite_bgc_np/cli.py` (`maspr` and `structure` options), `src/funsuite_bgc_np/setup_tools.py` (the `maspr` health check), `workflow/scripts/adapters/maspr.py` and the Step 2 strategy that passes the options, `src/funsuite_bgc_np/server/pipeline_runner.py` (the maspr engine path), `config/config.yaml` + `config/README.md` (`step2.maspr_startup_timeout`), `tests/test_maspr*.py`, and the docs that name the server (`README.md`, `CLAUDE.md`, `docs/step_02_structure_prediction.md`, `docs/third_party_licenses.md` §7.2 and the MASPR rows).

Do:
1. **Read upstream first.** Read `maspr_server.py` at `bf975f7` (clone it with `funsuite bootstrap-maspr` semantics into a scratch dir if `third_party/maspr` is not at hand; do not touch the user's checkout of it) and write down in the card's report: what runs at import (ESM-2 650M, `maspr_model.pt`), what the `/predict` handler does line by line, and which function holds the inference. The route's behaviour (the `aden_predict` extraction of A-domains, ESM-2 embeddings of the ten Stachelhaus residues, nearest neighbours in fingerprint space, `{"predictions": [[label, ...], ...]}`) must come out of upstream's code, called, not copied.
2. **The driver.** One process per sample (or per Step 2 batch) started with the interpreter of `FUNSUITE_MASPR_ENV` (strict lookup as today: unset or wrong fails the pre-flight with `tool_envs.unset_variable_note`). It reads a request JSON (the sequences, `k`, the slice windows `MasprRunner` already chooses), loads ESM-2 and `maspr_model.pt` ONCE, answers every request by calling upstream's function(s) in-process (no HTTP, no port, no uvicorn, no thread), and writes a response JSON with upstream's labels and its own messages (for example "No A-domains found in the input sequence.") verbatim. `funsuite-maspr` carries no funsuite package (its numpy 1.24.3 / pandas 1.4.2 / scikit-learn 1.0.2 pins cannot share an env with it), so the driver must run there with the standard library plus upstream's own imports; decide how it gets there (a file shipped in the package and run by path, as `bgc_mac_map_driver` is run by module in its env) and write it down. If importing `maspr_server` cannot avoid starting anything, or the handler's logic cannot be called without copying it, STOP and report what blocks it with the smallest option; never copy or rewrite upstream's extraction, embedding or ranking.
3. **Licence.** MASPR declares no licence (all rights reserved by default; `docs/third_party_licenses.md`). The driver imports it from `third_party/maspr` at run time and vendors nothing; the run mode changes from "a separate local HTTP server" to "a separate driver process in `funsuite-maspr` that imports upstream's module", so update the MASPR rows of `docs/third_party_licenses.md` and the wording of the UNSENT licence-request draft in §7.2 (it says FunSuite starts `maspr_server.py` and calls `POST /predict`). Never send it.
4. **Preflight, verify only.** `check_maspr_health` keeps verifying the clone SHA, `maspr_model.pt`, the platform's `aden_predict` binary, the ESM-2 files in the torch hub cache and the env interpreter, and no longer starts a server; add what the driver needs (its imports resolve in the env's interpreter). Nothing is downloaded or built at run time. The CLI, Snakemake `onstart` gate and web runner all still run it first.
5. **Options.** The server-only settings (`--maspr-timeout` / `step2.maspr_startup_timeout`, the port, `maspr_server.log`) retire: a set one is refused with a message naming what replaced it (the T130 / T131 pattern: refused, never read as an alias; the Snakemake parse-time check of unknown `step2:` keys must name it). Keep `--maspr-env`, `k`, `flank`, `--engine maspr`. A driver time limit, if one is needed, goes through `TOOL_TIMEOUTS_MIN` like the other tools. The log is `results/<sample>/logs/` (T129), named for the driver.
6. **Same answers.** Reproduce on the base first, then show the new path gives the same predictions: run the OLD server path (a `git archive` of `origin/main` in scratch) and the NEW driver on the same A-domains of a real NRPS sample of this host (the demo samples, or `Penicillium` cf. `maximae` GCA_014839625.1 of the T37 notes if it is at hand) and compare the predictions JSON field by field (labels, rank order, SMILES, `confidence = null`, the "not called" messages): they must be identical apart from timing and the removed server fields. Record the number of A-domains, calls and not-called, the wall time and the peak memory of each. Keep the run light: ESM-2 650M on CPU is ~3 GB, one process at a time, `nice`, not while the user runs heavy jobs.
7. **Three paths** (a new option or tool is wired in all three): `funsuite maspr` and `funsuite structure --engine maspr` (CLI), the Snakemake adapter/strategy and `onstart` gate, the web runner's maspr engine (`--engine maspr` has no launcher box today: check, and say so). Update the three paths' tests; the unit tier stays host-independent (patch the driver launch; the real run is `integration`).
8. **Docs** (`AGENTS.md`: never leave them out of step): README, `docs/step_02_structure_prediction.md` (the MASPR section: no server, the driver, the options that went), `docs/third_party_licenses.md`, `config/README.md`, `CLAUDE.md` (the sentence on `maspr_server.py` in the Layout paragraph).

Verify:

```bash
conda activate funsuite-bgc-np
python -m pytest -m "not integration" -q && ruff check src workflow tests && snakefmt --check workflow Snakefile
snakemake -n --configfile .tests/integration/config/config.yaml
funsuite setup --check-only                       # maspr row ready, downloads nothing
# real run, from a scratch dir, on a READ-ONLY copy of a demo sample (check `funsuite maspr --help` for the exact arguments):
cd "$(mktemp -d)" && RESULTS=$(mktemp -d) && cp -R ~/funsuite-demo/results/NC_007199.1 "$RESULTS"/
funsuite maspr "$RESULTS/NC_007199.1/consolidated/fungi_bgc_consolidated.json" --output "$RESULTS/maspr.json"
funsuite structure --engine maspr "$RESULTS/NC_007199.1/consolidated/fungi_bgc_consolidated.json" --output-dir "$RESULTS/structures-maspr"
```

Done when: `grep -rn -E "uvicorn|maspr_server|/predict" src workflow config tests docs README.md CLAUDE.md` finds only history notes and the licence record of what the run mode was, no port is opened (check with `lsof -i` while it runs), the predictions equal the old server path's on real data (counts reported), the pre-flight verifies the driver's needs in the three paths, the tests and linters pass, and the licence rows say how it runs now. Say what was not run (linux-x86-64, CUDA, the web path if not exercised).

Commit: `refactor(maspr): run the upstream predictor as a local batch driver in funsuite-maspr, not through a server`

## Reporting

End with: the `Verify` output (honest, including failures), the A/B table, the docs you updated, the Conventional Commits message, and the status update in `docs/remediation/README.md`. Do not edit `AGENTS.md`. Never send a licence request, issue or e-mail.
