# T19 · ICSBGC: delete syntenic heuristic

Phase 2 · effort M · depends on: T01,T02 · spec: C1.5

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

**T19 · ICSBGC: delete syntenic heuristic** — M · spec C1.5 · depends T01,T02
Files: `src/funsuite_bgc_np/icsbgc.py:3,107-132,594-733,840,898-914`, `tests/test_icsbgc.py:224-258,261-297,406`, `README.md:682-689`, `config/config.yaml`.
Do: keep the PF05141 anchor scan (`method: upstream:pyhmmer-PF05141`); delete `predict_syntenic_boundary` and the MEME/FIMO branch; anchors are emitted as single-gene loci with `boundary_method: not_computed` until T36; fix citation to Nickles et al. 2023 DOI 10.1093/nar/gkad573; replace keyword list with Pfam-hit flags from `pfam_biosynthetic.txt`.
Verify: `pytest tests/test_icsbgc.py -q`.
Done when: no cluster boundary is invented.
Commit: `fix(icsbgc): remove invented boundary heuristic; keep only the PF05141 anchor scan`

## Specification (from the audit report, Section C1.5)

**C1.5 Fungal_ICSBGCs — effort L (shares the CASSIS wrapper).** Keep the pyhmmer PF05141 anchor scan (faithful) plus upstream's protein→gene mapping. Replace boundary calling with real CASSIS, once per anchor, using upstream's exact flag line (`ReproducipleScripts.md`: `--meme 1.0e+005 --fimo 0.00006 --frequency 14 --gap-length 2 --prediction`), via `container: docker.io/gnick18/cassis2` or the vendored `cassis.pl`; never bioconda `cassis`. Parse `<anchor>_all_predictions.csv` `first gene`/`last gene`. Delete `predict_syntenic_boundary` (:697-733) and `tests/test_icsbgc.py:224-258,261-297`; fix the zero-FIMO-hit path (:676-691); replace the keyword list (:898-914) with Pfam-hit flagging; correct the citation at `icsbgc.py:3,840`, `README.md:683` to Nickles et al. 2023, NAR 51(14):7220-7235, DOI 10.1093/nar/gkad573. Upstream Step 4 (BiG-SCAPE with `--anchorfile anchor_domainsNEW.txt`) is missing entirely. **Unverified:** arm64 availability of the `cassis2` image; ICSCreator script behaviour; `anchor_domainsNEW.txt` contents.

## Reporting

End with: the `Verify` output (honest, including failures), the docs you updated, the Conventional Commits message, and the status update in `docs/remediation/README.md`.
