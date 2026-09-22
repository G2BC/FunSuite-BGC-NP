# T30 · starfish wrapper

Phase 3 · effort L · depends on: T02,T04,T06,T17 · spec: C1.1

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

## Task card

**T30 · starfish wrapper** — L · spec C1.1 · depends T02,T04,T06,T17
Files: `src/funsuite_bgc_np/starfish.py`, `workflow/scripts/adapters/starfish.py`, `workflow/envs/starfish.yaml`, `workflow/containers/starfish.def`, `src/funsuite_bgc_np/setup_tools.py`, `tests/test_starfish.py`.
Do: implement the subcommand chain `annotate → consolidate → sketch → insert → flank → summarize` via subprocess (container or linux env), `check=True`, stderr to the rule log, manifests built per upstream README; single-genome runs raise an explicit FunSuite precondition error; preflight requires `starfish` + `cnef`; tests mock `subprocess.run` and assert each documented command line. Before coding, fetch the upstream wiki Manual to confirm per-command flags (unverified).
Verify: `pytest tests/test_starfish.py -q`; `funsuite setup --check-only` reports starfish not ready on macOS; live run on Linux — record as unverified until done.
Done when: every starfish result traces to a real subcommand execution.
Commit: `feat(starfish): wrap the real starfish CLI chain via subprocess`

## Specification (from the audit report, Section C1.1)

**C1.1 starfish — effort L.** Install via the upstream Apptainer recipe (`third_party/starfish/apptainer/starfish.def:22-24`: `conda install -c egluckthaler starfish`) or a linux-only env; do **not** add `starfish` to `workflow/envs/starfish.yaml` (linux-64 only, python 3.8 vs `requires-python>=3.10`; bioconda `starfish` is an unrelated spacetx tool). `cnef` ships in the package (`meta.yaml:12-13`), no source build. Wrapper: `StarfishTool`/`StarfishAdapter` become thin shells running `starfish annotate → consolidate → sketch → insert → flank → summarize` with `check=True`, building the assembly/GFF manifests each command expects; single-genome runs raise an explicit FunSuite-side precondition error (upstream `insert` exits 0 with zero boundaries). Parse `<prefix>.elements.fna/.feat/.bed` (`main/summarize:221,225,236`), `<prefix>.insert.bed/.stats` (`main/insert:300-301`), `<prefix>.flank.bed/.flank.singleDR.stats` (`main/flank:191,196`), annotate's `.hmmout`, `.hmmout.ids`, `.filt.fas/.gff`, `.filt_intersect.*`. Delete `predict_starships` (:910), `detect_flanking_repeats` (:789), `classify_biosynthetic_cargo` (:857), `BIOSYNTHETIC_KEYWORDS` (:67-93), `export_starship_clusters` (:1039), the `Starship*` dataclasses (:153-247) and the tests pinning them (`test_starfish.py:110,135,286-289,409-418,448-501`); rewrite `parsers/starfish.py:19-25,73-74` to real filenames. Cite Gluck-Thaler & Vogan 2024, NAR 52(10):5496-5513, DOI 10.1093/nar/gkae327 (Crossref-verified), AGPL-3.0. **Unverified:** exact `.elements.feat` column layout (pin against a real run before writing the parser); flag parity between clone 37a05449 and the published 1.1.0 artefact; whether the Apptainer image builds today.

## Reporting

End with: the `Verify` output (honest, including failures), the docs you updated, the Conventional Commits message, and the status update in `docs/remediation/README.md`.
