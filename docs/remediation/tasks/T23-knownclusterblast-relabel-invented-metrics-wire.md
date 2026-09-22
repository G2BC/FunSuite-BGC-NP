# T23 · KnownClusterBlast: relabel invented metrics; wire CLI args

Phase 2 · effort S · depends on: T01 · spec: C3.2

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

**T23 · KnownClusterBlast: relabel invented metrics; wire CLI args** — S · spec C3.2 · depends T01
Files: `src/funsuite_bgc_np/mibig_blast.py:116,441-456,450`, `src/funsuite_bgc_np/cli.py:1055-1071,1602-1626`, `docs/data_dictionary.md:103-111`, `docs/step_01_bgc_mining.md:136-148`, `README.md:104,222,302`, `tests/test_mibig_blast.py:187`.
Do: rename `similarity`/`jaccard_similarity`/`ranking_score` → `funsuite_synteny_score` etc. with `method: funsuite-heuristic:mibig-synteny`; rename col5 `core_proteins` → `tags`; pass `--evalue/--cpus/--mibig-dir` through the CLI dispatch.
Verify: `pytest tests/test_mibig_blast.py -q`; `funsuite mibig-blast --help`.
Done when: nothing calls the local score "KnownClusterBlast similarity".
Commit: `fix(mibig): relabel home-made similarity metrics; honour CLI E-value and threads`

## Specification (from the audit report, Section C3.2)

- **C3.2 MIBiG KnownClusterBlast — effort L.** Keep DIAMOND. Replace `score_knownclusterblast_hits` (:441-456) with antiSMASH's algorithm: parse `clusters.txt` as `accession, description, cluster_label, type, tags(col5), proteins(col6)`; filter `perc_ident > 45` and `perc_coverage > 40`; `score = hits + core_bonus(3 iff core_gene_hits) + core_gene_hits + synteny_score`; `similarity = int(100*|reference_hits|/|tags|)`; require >1 hit except single-protein references; sort by `(score, blast_score)`; core genes from the query-side core list. Subject-id layout: `ACCESSION|cN|start-end|strand|locus_tag|annotation|name` with optional `linearised…` field shifting indices (`core.py:291-303`). Add `envs/mibig_blast.yaml` (diamond) + `conda:`; resolve the DB from antiSMASH `--database-dir` not `sys.prefix` (:77); wire `--evalue/--cpus/--mibig-dir` in `cli.py:1602-1626`; rename col5 to `tags`, delete `core_proteins` (:116,450) and the jaccard/ranking metrics; fix `data_dictionary.md:103-111`, `docs/step_01:136-148`, `README:104/222/302`; retarget `test_mibig_blast.py:29-30,131,138,187`. Cite antiSMASH 8.0: Blin et al. 2025, NAR, DOI 10.1093/nar/gkaf334.

## Reporting

End with: the `Verify` output (honest, including failures), the docs you updated, the Conventional Commits message, and the status update in `docs/remediation/README.md`.
