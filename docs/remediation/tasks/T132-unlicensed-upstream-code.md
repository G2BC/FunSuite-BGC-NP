# T132 · Unlicensed upstream code is imported or mirrored in-process (BGC-MAP's embedding loop, MASPR, BGC-Finder, Fungal_ICSBGCs) (found in T65)

Phase 4 · effort S-M (was S) · depends on: T65 (licence analysis and `NOTICE`), T85; coordinate with T112 (both edit `bgc_mac_map.py`: whichever runs second rebases) · spec: —

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, and the files listed under **Files**. Do not read the audit report or other task files.

**Status: decided (decision 24, 2026-09-30): option A.** The user answered "Accept all recommendations", so this card runs option A only (call upstream's `generate_embedding` once per sample, draft the licence requests for the maintainer to send). The decision is recorded in `docs/remediation/README.md` (Decisions list, number 24); the unchosen options' work items were removed from this card.

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, and the files the card lists. Do **not** read the audit report, its journals, or other task files. If the card says "spec: C1.3", the task file already embeds that paragraph.
2. Budget: one task = one branch = one commit. A card lists at most ~10 files; if the work grows beyond that, stop, split the remainder into a new card in `docs/remediation/tasks/`, and commit what is done and green.
3. Rules that apply to every card: never reimplement a wrapped tool's algorithm; a missing binary/package/weight is a loud preflight failure; any value not produced by upstream carries `method: funsuite-heuristic:<name>` (T01) or is `null`; anything marked *unverified* in the card is verified against the named upstream source (fetch it) before it is coded, never guessed; a wrapper that cannot run on this host is marked unverified in its docstring and README.
4. Every task ends with: its `Verify` commands run and their output reported honestly; docs touched in the card updated; the Conventional-Commits message printed (commit only when asked); the task's checkbox ticked in `docs/remediation/README.md`.
5. Statuses in `docs/remediation/README.md`: `todo` / `in-progress (branch)` / `done (commit)` / `blocked (why)`.

## Standing rules

never reimplement a wrapped tool's core algorithm; a missing binary/package/weight is a loud preflight failure, never a silent fallback; any value not produced by the upstream tool says so in its `method`/provenance field; a wrapper that cannot be exercised on this host is marked **unverified pending an environment where the real tool is present**. Efforts: S < 1 day, M 1–3 days, L 3–7 days, XL > 1 week.

## Why this card exists (state on 2026-09-29, tip `322d859`)

T65's analysis (`docs/third_party_licenses.md`, §3.1 row `:101`, §3.2 rows `:135-137`, §3.4 `:176-183`, §4 `:230-234`) found third-party code with no declared licence (a repository without a licence file grants no right to copy, modify or redistribute; this is the project's reading, not legal advice). What FunSuite does with each, read on 2026-09-29:

- **BGC-MAC/BGC-MAP (`EvoCatalysis/BGC_annotation`).** `bgc_mac_map.py:29-31`: "The only loop written here is the ESM-2 embedding loop of `generate_embedding`, mirrored line by line so that the 650M model stays resident instead of being reloaded from disk for every cluster" (the loop `:988-1026`, docstring `:991-996`, upstream repository named `:127`). Everything else runs upstream's own code unchanged as a subprocess (`experiment/predict_new.py`) or imports its modules inside the driver (`data_preparation.*`, `experiment.*`). The mirrored loop is FunSuite code derived line by line from an unlicensed source.
- **CoreFinder (BGC-Finder).** `corefinder_driver.py:218` `import main as upstream` inside the CoreFinder env (T42, T86): unlicensed code imported in-process.
- **MASPR.** `maspr.py:532` `load_upstream_substrate_smiles` reads MASPR's data files from the clone (T37); the Stachelhaus-NN table is downloaded at setup from the pinned MASPR commit by checksum (T72, decision 8) because the repository declares no licence.
- **Fungal_ICSBGCs (gnick18).** `icsbgc.py:111-117` downloads `pfam_biosynthetic.txt` at setup from a pinned commit of a repository with no licence; the file is not shipped (T65).
- No `LICENSE` or `NOTICE` exists yet on this branch; T65 (AGPL-3.0-or-later, decision 13) adds them and lists these components in `NOTICE` "including the components that declare no licence, with the follow-up of asking their authors".

## Decision (user, 2026-09-30)

**Option A: replace the one mirrored loop by a call into upstream's function, and ask the four authors for a licence** (decision 24; the card's recommendation, taken as written). The loop exists only to keep the model resident. Upstream's `generate_embedding` takes a data frame of many BGCs, so calling it **once per sample** with every BGC's enzyme list in one frame loads the model once per driver process (which is what the driver already is), with upstream's code executed as is and no FunSuite copy of it (whether the function's signature and memory behaviour allow this is read from the pinned commit before the change; T112's memory findings apply). A licence request (issue or e-mail text) to the maintainers of `EvoCatalysis/BGC_annotation`, MASPR, BGC-Finder and `gnick18/Fungal_ICSBGCs` is drafted by the run, **not sent by it: the maintainer sends them**. Accepted cost: S-M (one function, tests with a small BGC set that upstream's and FunSuite's embeddings agree), no tool dropped, the remaining in-process imports stay until a licence arrives.

Not chosen: **B** (ask the authors only: the mirrored loop stays unlicensed derived code in an AGPL repository until someone answers, which may never happen) and **C** (run every unlicensed upstream only as a subprocess and drop what cannot be: L, needs an alternative to the CoreFinder driver's strict-loading hooks, and resolves only the in-process derivative argument, not the licence question for running the code).

Effort: **S becomes S-M**, the card's own cost line for option A (the header said S).

## Finding from T112 (2026-09-30): batching and memory

T112 landed first (branch `t112-bgc-mac-map-long-protein-memory`), so the mirrored loop in `embed_sequences` now builds its batches with `bgc_mac_map.plan_esm_batches` (upstream's consecutive batches of 32 when each fits `FUNSUITE_BGC_MAC_MAP_ESM_MB`, default 8000 MB; else proteins sorted by length and packed) and `embed_in_plan` puts the vectors back in the enzyme-list order. Two facts decide how this card replaces it:

- `generate_embedding(df, ckpt)` fixes `batch_size=32`, has no batching hook and reloads the model on each call. Given a whole sample in one frame, `Esm_BGC` flattens every BGC's proteins into one list, so its batches of 32 **span BGC boundaries** and are padded to the longest protein among them: one 3839-aa protein in the sample pads 31 others to 3841 tokens, an estimated 100+ GB of attention on GCA_014839625.1 (measured law: `esm_batch_bytes`, `docs/step_03_chemical_classification.md` §2.6). The "once per sample" call would therefore bring back the memory failure T112 removed, unless the BGCs are grouped so that every upstream batch of a group fits the limit (plan the groups with `esm_batch_bytes` on the flattened lengths, one `generate_embedding` call per group; each call reloads the 2.6 GB model, a few seconds), or a bounded loop is kept.
- The equivalence oracle is measured: the layer-33 first-token vectors are bitwise equal whenever the padded length is the same, and otherwise within 1.9e-6 absolute (3.7e-7 relative L2) for any batching, at the float-rounding size that 4 against 10 threads already produces; four-decimal scores were identical in all 12 regions compared.

## Task card

**T132 · Unlicensed upstream code: call `generate_embedding`, draft the licence requests** — S-M · spec — · depends T65, T85

Files: `src/funsuite_bgc_np/bgc_mac_map.py` (the mirrored loop `:988-1026` and its callers in the runner), `src/funsuite_bgc_np/bgc_mac_map_driver.py`, `tests/test_bgc_mac_map.py`, `NOTICE`, `docs/third_party_licenses.md`, `docs/step_03_chemical_classification.md` (the paragraph that says the loop is mirrored), and the drafted licence-request texts as a section of `docs/third_party_licenses.md` (not sent).

Do:
1. Read `data_preparation/esm2_emb_cal.py::generate_embedding` at the pinned upstream commit (the clone under `third_party/bgc_annotation`, or the path `FUNSUITE_BGC_MAC_MAP_DIR` names): what it takes, when it loads the model, what it returns and how it batches.
2. Replace `embed_sequences` by one call per sample (all BGCs' enzyme lists in one frame) into upstream's function, keeping the results keyed by BGC as the runner uses them; the disk cache `<bgc_number>_esm.pt` behaviour stays; batching is upstream's (this removes T112's option (b)/(c) choice: coordinate with that card, its numerical-equivalence finding is the test oracle).
3. Prove equivalence: on a real sample, the first-token representations from the new path and from the mirrored loop (checked out from the previous commit) agree to the tolerance you measured, and the BGC-MAC probabilities and BGC-MAP scores agree.
4. Delete the loop, its docstring claims and the module-docstring paragraph; the docs say upstream's function is called, not mirrored.
5. Draft the four licence-request texts (repository, what FunSuite does with the code, the licence being asked for, contact route) as a section of `docs/third_party_licenses.md`, and say in `NOTICE` that the requests are drafted and not yet sent, with the date drafted; the maintainer sends them and records the date each was sent. Do not send anything.

Verify:

```bash
conda activate funsuite-bgc-np
python -m pytest tests/test_bgc_mac_map.py -q
python -m pytest -m "not integration" -q
ruff check src workflow tests
S="$(mktemp -d)" && cp -R results/GCA_014839625.1 "$S/"
funsuite classify "$S/GCA_014839625.1" --log-dir "$S/logs"        # BGC-MAC/MAP through the driver; compare with the previous commit's output (jq -S)
git grep -n "mirrored line by line\|generate_embedding" -- src docs ':!docs/remediation'
```

Done when: no FunSuite code copies an unlicensed upstream function, the scores match the previous path within the stated tolerance, the remaining unlicensed dependencies are listed in `NOTICE` with their licence requests drafted for the maintainer to send, and nothing was sent on the user's behalf.

Commit: `refactor(bgc-mac-map): call upstream's generate_embedding instead of mirroring it; record the pending licence requests`

## Reporting

End with: the `Verify` output (honest, including failures), the docs you updated, the Conventional Commits message, and the status update in `docs/remediation/README.md`.
