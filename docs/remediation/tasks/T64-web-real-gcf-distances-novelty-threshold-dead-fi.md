# T64 · Web: real GCF distances, one novelty definition, dead fields

Phase 4 · effort S · depends on: T07 · spec: C4.4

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

## Review (2026-09-28, `origin/main` `cb5c3ea`)

Partly done.
- **Done.** BiG-SCAPE pairwise distances are in the dataset: `bigscape.py:709-769` parses `distance/jaccard/adjacency/dss/bin`, and the ETL stores them as `metadata.bigscape.edges` with each end mapped to a BGC (`etl.py:50-63,325-327,538-561`; T48, `4632db8`; `data_dictionary.md:46`). `hgt_confidence` and its `MobilomeDeepDive` consumer went in T78 (`113f523`). `etl.py:460` was never a novelty threshold: at `1e68edb` it was the line that discarded the BiG-SCAPE edges.
- **Open.** The graph edges are still synthetic: `GcfNetworkGraph.tsx` chains each GCF's members with constant weights 0.85/0.75 (`:180-182`, `:268-270`). The web never reads `metadata.bigscape`; it is typed only as `metadata?: JsonObject` (`bgc.ts:399`). The cutoff label "≤ 0.30" is hard-coded at `:348,453,536,555,978` (`:453` also calls it "Pfam domain similarity"). The real value is `metadata.bigscape.cutoff`, and BiG-SCAPE's rule is `distance < cutoff` (`bigscape.py:18`).
- **Three novelty definitions, all in the web, none in the backend or config:** `KpiBanner.tsx:44-47` (no hit, or score ≤ 15); `TopHitsTable.tsx:99,115` and `BgcDataGrid.tsx:207` (no hit); `GcfNetworkGraph.tsx:854-875` (`similarity_to_mibig > 0`, guessing between 0–1 and 0–100 scales at `:859-866`).
- **Dead code found:** `GcfNode`, `GcfEdge` and `GcfNetworkData` (`bgc.ts:402-425`) are unused. The `'Singleton'` sentinel checked at `GcfNetworkGraph.tsx:101` and `KpiBanner.tsx:50` is never produced: singletons have `gcf_id: null` (`models.py:253`).

## Task card

**T64 · Web: real GCF distances, one novelty definition, dead fields** — M · spec C4.4 · depends T07, T48
Files: `src/funsuite_bgc_np/consolidation/models.py` (type `metadata.bigscape`: edges, cutoff) → `web/src/types/bgc.ts` → `docs/data_dictionary.md` (all three together), `web/src/tests/dataIngestion.test.mjs`, `web/src/components/network/GcfNetworkGraph.tsx`, `web/src/components/dashboard/KpiBanner.tsx`, `web/src/components/dashboard/TopHitsTable.tsx`, `web/src/components/explorer/BgcDataGrid.tsx`, a new `web/src/utils/novelty.ts` (next to `utils/mibigScore.ts`).
Do:
- Edges from `metadata.bigscape.edges`: collapse per pair of consolidated BGCs (keep the minimum distance), drop ends that are `null` or map to the same BGC. A GCF with no recorded edge shows no invented chain; say so in its empty state.
- The cutoff label reads `metadata.bigscape.cutoff` with BiG-SCAPE's `<` rule and the right name (a distance, not a Pfam similarity); no label when the cutoff is absent.
- One novelty definition in `utils/novelty.ts`, used by all four consumers, stated in the data dictionary. Recommendation: "no KnownClusterBlast hit", which needs no threshold. If a score threshold is wanted, it comes from `config.yaml` through the API; that is the user's decision.
- Delete `GcfNode`/`GcfEdge`/`GcfNetworkData` and the `'Singleton'` checks (use `gcf_id == null`).
Verify: `npm --prefix web test && npm --prefix web run build`; `python -m pytest tests/test_consolidation.py -q`; render the network page in headless Chrome, light and dark, on a real BiG-SCAPE report (T83 used one with 3 GCFs) and on one without BiG-SCAPE; say so if it was not rendered.
Commit: `fix(web): real BiG-SCAPE distances in the GCF network; one novelty definition`

## Specification (from the audit report, Section C4.4)

- **C4.4 Configurability / dead code.** Single source for thresholds (config → CLI defaults, delete adapter fallbacks); `~/.funsuite/<tool>` roots via one helper honouring `FUNSUITE_<TOOL>_DIR`; honour `threads` in `mining_strategies.py`; timeouts on all subprocess calls; ruff cleanup (26 F401, 9 F821 `Any`, 3 F841, 2 B007, 1 B905; add `import Any` in `etl.py`); delete `consolidator.py` facade, `scripts/run_step1_etl.py`, the `nrpys` gitlink, root `rules/`, root `envs/`; fix exact-match `find_parser_for_tool`; web: use real BiG-SCAPE distances in `GcfNetworkGraph`, one novelty threshold, remove the bundled-JSON fallback and server substring sample matching (`app.py:483-517`).

## Reporting

End with: the `Verify` output (honest, including failures), the docs you updated, the Conventional Commits message, and the status update in `docs/remediation/README.md`.
