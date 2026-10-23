# T447 · Consolidation: annotators are not detectors in the tool count and the tier

**Status:** done (branch `t447-annotators-are-not-detectors`, this commit; pytest 5678 passed, ruff 0)

**Feature:** BGC Mining

## Why this card exists

- Audit C10 (`audit_2026-10-23/scientific_assessment_report.md` §8; `development_plan_2026-10-27.md` §1 row 2): on the Af293 run the consolidated TSV's `tool_count` was the JSON's `tool_count` + 1 in 53 of 53 rows.
- CoreFinder is a post-hoc gene annotator; its evidence is appended to `tool_predictions` after the merge, and the TSV, GFF3 and GenBank counted the distinct `tool_name`s of that list.
- Rule: annotators (CoreFinder, BiG-SCAPE, the MIBiG search) are never counted in `tool_count`, in a tool list that means "tools that predicted this BGC" or in the consensus tier; they stay visible as annotations.

## Outcome

- `consolidation/models.py` names the annotator set once (`ANNOTATOR_TOOL_KEYS`, compared by `tool_key`, so `BiG-SCAPE` is `bigscape`) with `is_annotator_tool`, `detector_tool_names` and `annotator_tool_names`.
- `merger.py` counts detectors only (`metadata.tool_count`, `metadata.tools`, tier), so even an annotator record that carries a span adds nothing.
- `etl.py` (TSV `tool_count` / `tools`, GFF3 `tools`) and `genome_io.py` (GenBank `/tool_count`, `/tools`, note) use the same helper: all exports equal the JSON. The TSV header is unchanged (positional readers).
- Annotators stay visible: GFF3 `annotators=` and GenBank `/annotators`, only when present; the JSON keeps the evidence in `tool_predictions`.
- Test `tests/test_annotators_are_not_detectors.py`: antiSMASH + f-BGM + a CoreFinder annotation gives 2 / Medium in JSON, TSV, GFF3 and GenBank. Two older tests that counted CoreFinder as a tool (`test_merge_agreement_tiers`, `test_lossless_tool_evidence_retention`) now assert the rule.
- Not changed (found): the web counts `tool_predictions` names itself, so CoreFinder still counts there (`KpiBanner` `uniqueTools >= 3`, `GenomicTrackCanvas` "(N Tools)", `ToolOverlapMatrix`, the track rows); a follow-up web card should filter the annotators with the same set. BGC Annotate reads `tool_predictions` by tool name and never counts them. The JSON's stored count and tier were already detector-only, so no stored report changes.
