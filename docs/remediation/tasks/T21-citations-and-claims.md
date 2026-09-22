# T21 · Citations and claims

Phase 2 · effort M · depends on: — · spec: C4.2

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

**T21 · Citations and claims** — M · spec C4.2
Files: `web/src/pages/AboutPipelinePage.tsx:31-233`, `web/src/pages/HelpPage.tsx:143-149`, `web/src/pages/DiscoveryPage.tsx:200,215-218`, `README.md:140-142,433,641,656,683,702,730,752-773,760`, `docs/step_02_structure_prediction.md:138-144`, `docs/step_04_bioactivity_and_properties.md:40-46`, `docs/data_dictionary.md:103-111,233-239,268-274`, `config/README.md:30-36`.
Do: replace DOIs with the verified set (TOUCAN 10.1093/nargab/lqaa098; CASSIS/SMIPS 10.1093/bioinformatics/btv713; starfish 10.1093/nar/gkae327; ICSBGC 10.1093/nar/gkad573; FunBGCeX 10.1038/s41467-024-48771-7; ADMET-AI 10.1093/bioinformatics/btae416; BiG-SCAPE 10.1038/s41589-019-0400-9; antiSMASH 8 10.1093/nar/gkaf334; RAIChU 10.1186/s13321-024-00898-x; NPClassifier 10.1021/acs.jnatprod.1c00399; ClassyFire 10.1186/s13321-016-0174-y; BGC-MAC/MAP 10.1021/acs.jcim.5c02082; MASPR 10.1101/2025.01.13.632878; CoreFinder 10.1101/2025.04.29.651206; f-BGM 10.1101/2025.07.08.662937 [landing page unverified]); fix author strings; make README and About agree; mark each tool card `wrapped` / `heuristic` / `not integrated`; delete "F1 > 0.93" and "zero background downloads" claims.
Verify: for each DOI `curl -s https://api.crossref.org/works/<doi> | jq .message.title`; `npm --prefix web run build`.
Done when: every citation resolves to the named tool's paper.
Commit: `docs: correct tool citations and integration claims across README, docs and UI`

## Specification (from the audit report, Section C4.2)

- **C4.2 Claims.** Replace all 14 wrong DOIs on `AboutPipelinePage.tsx` with the verified ones (B2) or drop the citation column; make README and About agree; delete "F1 > 0.93"; mark every tool card in `job_manager.py` with real vs heuristic; fix `HelpPage`, `DiscoveryPage` headers; update `docs/*.md` and `config/README.md` per the relabels above.

## Reporting

End with: the `Verify` output (honest, including failures), the docs you updated, the Conventional Commits message, and the status update in `docs/remediation/README.md`.
