# T461 · Web: tool counts exclude the annotators

**Status:** done (branch `t461-web-tool-counts-exclude-annotators`, this commit; web 1716 pass / 0 fail, build ok; stacked on T447)

**Feature:** BGC Mining (web)

## Why this card exists

- T447 (PR #334) made the consolidation count only the tools that detect a BGC: CoreFinder, BiG-SCAPE and the MIBiG search are annotators (`ANNOTATOR_TOOL_KEYS` in `consolidation/models.py`) and never enter `tool_count`, `tools` or the tier.
- The web still counted the distinct `tool_name`s of `tool_predictions` itself, so CoreFinder inflated the Dashboard's Multi-Tool Agreement (`uniqueTools >= 3`), the "N tools gave predictions" line, the tool-overlap matrix and the BGC page's "(N Tools)" label.

## Outcome

- `web/src/utils/detectorTools.ts` holds the annotator set once on the web side (`ANNOTATOR_TOOL_KEYS`, `toolKey`, `isAnnotatorTool`) with `detectorToolNames(bgc)` (display names without the annotators) and `evidenceToolNames(bgc)` (every tool with evidence, for rows).
- `KpiBanner` (agreement index and the tools named), `ToolOverlapMatrix` (per-tool counts and combinations; CoreFinder left its tool list) and the "(N Tools)" consensus label of `GenomicTrackCanvas` use `detectorToolNames`.
- Annotators stay visible: Track 3 keeps one row per tool with evidence (`evidenceToolNames`), the consensus matrix and the evidence rows are unchanged, and `toolsWithoutCallHere` reads `evidenceToolNames`. Only counts and the detector lists changed, no styling.
- `detectorTools.test.mjs` reads `models.py` and fails if its `ANNOTATOR_TOOL_KEYS` differs from the web copy, and covers the helper (antiSMASH + f-BGM + CoreFinder gives 2 detectors and 3 rows).
- `frontendGuidelines.test.mjs` (T461): a scan fails any `new Set(...)` of `tool_predictions` tool names outside the helper and a counter that stops calling it, with five mutants and a commented-out copy kept clean.
- Display names are counted (`antismash_8` and `antiSMASH` are one tool), as Track 3 always did; the Python count is by raw name, the two agree on every report in the repository.
- Not verified in a browser (counts and labels only; tests and `tsc` build).
