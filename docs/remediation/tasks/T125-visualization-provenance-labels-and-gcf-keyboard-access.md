# T125 · Visualisations: anchor-only spans drawn as cluster spans, an HMM score labelled "Confidence Score", and GCF network nodes a keyboard cannot reach (found in T71, T64)

Phase 4 · effort M · depends on: T71, T64; after T101 (web files), T122 (web tests) · spec: —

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

- **(29a) Anchor-only spans look like cluster spans.** T71 added `utils/boundaryProvenance.ts` (`delimited` / `not_computed` / `tool_span`, read only from `metadata.boundary_method`) and used it in one place, `ToolConsensusMatrix.tsx:6,52`. `GenomicTrackCanvas.tsx:160-205` (`ToolEvidenceTrack`) draws every tool prediction as a bar from `p.start` to `p.end` labelled `raw_class (score)`, without the provenance: an icsBGC locus recorded `boundary_method: not_computed` (the anchor gene alone) or a SMIPS anchor gene is drawn like a cluster whose borders a tool computed. `BgcDataGrid.tsx:76` shows a length from the consolidated span (`max_end - max_start + 1`) and its consensus badge (`ConsensusBadge.tsx:17`) counts every tool name, anchor-only ones included; whether the span and the tier of a BGC that only anchor-only tools support are labelled anywhere in the grid must be checked in the component.
- **(29b) One heading for unrelated scores.** `ToolConsensusMatrix.tsx:37,106-107`: the column "Confidence Score" prints `p.score.toFixed(3)` for whichever tool recorded one, and "Rule-based" for the others (`:109`). The producers record different things: f-BGM's mean confidence (0-1), the icsBGC anchor's hit score (`icsbgc.py:1170` `cluster.anchor.score`, an HMM score, not a probability; to verify against pyhmmer's `Hit.score`), CASSIS none (its MEME E-value is deliberately not stored as a score, `parsers/cassis.py:50`), SMIPS none (`parsers/smips.py:337`). Reading 0.92 (a confidence) next to 187.4 (an HMM score) under "Confidence Score" is not true, and "Rule-based" is a claim about tools that simply recorded no score.
- **(30) GCF network nodes are not keyboard-operable.** `components/network/GcfNetworkGraph.tsx:762-767`: each node is a `<g>` with `onClick`, `onMouseEnter`, `onMouseLeave` and `className="cursor-pointer"`, and nothing else: no `tabIndex`, `role`, `aria-label`, `onKeyDown`, `onFocus`/`onBlur`, no focus indicator, so a keyboard-only user cannot select a node or open its details (`setSelectedNode`, `:763`), and a screen reader hears nothing. The nodes are circles of radius 8 (`:757`, a 16 px target, below the 24 × 24 px minimum `AGENTS.md` requires; 12 px radius when selected). The family circles (`:705`) have hover only. No test covers keyboard access of SVG elements (`frontendGuidelines.test.mjs` scans buttons and controls, not `<g onClick>`).

## Task card

**T125 · Truthful evidence labels and keyboard access in the visualisations** — M · spec — · depends T71, T64 (after T101, T122)

Files: `web/src/components/visualizer/GenomicTrackCanvas.tsx`, `web/src/components/explorer/BgcDataGrid.tsx`, `web/src/components/common/ConsensusBadge.tsx`, `web/src/components/inspector/ToolConsensusMatrix.tsx`, `web/src/utils/boundaryProvenance.ts`, `web/src/components/network/GcfNetworkGraph.tsx`, `web/src/tests/frontendGuidelines.test.mjs`, `web/src/tests/dataIngestion.test.mjs`, `docs/data_dictionary.md` (only if a score description is added there). Backend files are not touched.

Do:
1. **(29a)** `ToolEvidenceTrack` reads `boundaryProvenance(p)`: a `not_computed` span is drawn as what it is (a marker at the anchor gene with a distinct style and a text alternative "anchor gene only: no cluster boundary computed"), a `delimited` span shows its method, a `tool_span` its tool. The track's legend and the tooltip say the same. The grid and badge say when a BGC's span or tier rests only on anchor-only evidence (read the component first; if `ConsensusBadge` counts anchor-only tools as agreeing tools, show it, and put the question of whether they *should* count in the commit message, not in the code). Pure helpers stay in `utils/` and are unit-tested in `node:test`.
2. **(29b)** The matrix column is headed "Tool score" and each value is labelled by what the producer recorded, from one per-tool table in `utils/` with the meaning taken from the parser docstrings (f-BGM: mean confidence, 0-1; icsBGC: anchor hit score, unbounded; others: none recorded); a null shows "none recorded", never "Rule-based". Values of different tools are not sorted or coloured on one scale. Check the icsBGC score's nature against `icsbgc.py` and pyhmmer before writing its label.
3. **(30)** Every GCF node is a keyboard-operable control: `role="button"`, `tabIndex={0}` (roving tabindex is acceptable for large graphs, with arrow keys moving between neighbours), `aria-label` with the BGC id, class and GCF, Enter/Space selects, Escape closes the detail panel and returns focus to the node, `onFocus`/`onBlur` mirror the hover styling, and a visible focus ring in the SVG (both themes, 3:1). Give each node a transparent hit circle of at least 24 px diameter (the drawn circle stays 16 px). The family circles get the same treatment or are decorative with `aria-hidden` and a list alternative. The graph offers a non-pointer way to reach the same detail (the existing search field and a list of nodes are acceptable if they reach every node).
4. Tests: static scans that every `<g onClick>` / `<circle onClick>` in the components carries `role`, `tabIndex` and `onKeyDown`; the label table; the provenance branch of the track. Extend `frontendGuidelines.test.mjs` per `AGENTS.md`.

Rendering check (the frontend tests are static source scans, nothing is rendered; `AGENTS.md` requires a real check): serve a scratch copy of a completed sample and drive headless Chrome over CDP from Node 24 (the project's usual recipe: `funsuite view <results copy> --host 127.0.0.1 --port 8080 --no-browser --upload-dir <scratch> --log-dir <scratch>` from a scratch working directory, the sample chosen through `sessionStorage['funsuite_active_sample']`; a backgrounded `funsuite view` ignores SIGINT, stop it with `kill`). Take the measurements and screenshots in light **and** dark (`localStorage['fungibgc_theme']`). If the frontend was only built and tested, say so in the report.

Also drive the keyboard through CDP (`Input.dispatchKeyEvent`: Tab to the first node, Enter opens the panel, Escape closes it), and screenshot a node in focus in both themes.

Verify:

```bash
npm --prefix web test && npm --prefix web run build
# a sample with icsBGC anchor-only loci for the rendering and keyboard check (a sample with BiG-SCAPE families, e.g. results/GCA_014839625.1, serves the network)
S="$(mktemp -d)" && funsuite mine data/genomes/NC_007194.1 --tools icsbgc --icsbgc-skip-cassis --output-dir "$S/results" --log-dir "$S/logs"
```

Done when: an anchor-only span is never drawn or worded as a cluster span, no score is labelled "Confidence" that is not one, every GCF node can be focused, described and activated from the keyboard with a visible focus ring and a 24 px target, and the rendering and keyboard checks were made in light and dark.

Commit: `fix(web): label anchor-only evidence and tool scores truthfully; make GCF network nodes keyboard-operable`

## Reporting

End with: the `Verify` output (honest, including failures), the docs you updated, the Conventional Commits message, and the status update in `docs/remediation/README.md`.
