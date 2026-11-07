# T756: The official features-and-rules document

**Status:** done (t756-official-features-and-rules; `docs/features_and_rules.md` written, `tests/test_features_and_rules.py` keeps its constants equal to the code; the disagreements between the code and the older docs are listed in the Outcome; nothing was run live: the document is prose and tables, verified against the code and the test)

The user's request of 2026-11-07: "Create a new official document with detailed features and 'business rules'. Don't mention card/task numbers in these documents and pages."

## What was built

- `docs/features_and_rules.md`: what FunSuite-BGC-NP is and never claims, the inputs and the three ways to run it, the pipeline at a glance, one section per step (features and numbered rules with their numbers, who can change them and where they are recorded), the cross-cutting rules, the outputs and the web app (including "Open a results folder"), and a glossary. About 150 rules with ids `N-`, `GP-`, `BM-`, `BA-`, `VX-`, `RS-`, `CS-`, `CJ-`, `CC-`, `BP-`, `X-`, `WB-`.
- `tests/test_features_and_rules.py`: every constant the document writes as `` `section.key = value` `` (`TOOL_DEFAULTS`), `timeouts.<tool> = value` (`TOOL_TIMEOUTS_MIN`) or `policies:<policy>.<path> = value` (`annotation_policies.yaml`) equals the code; the release pins and counts it states; unique rule ids that every reference resolves to; no task, card or board-decision number; no repeated heading; the contents' anchors; a pre-release always named as one.
- `CLAUDE.md`, Layout bullet for `docs/`: one sentence pointing to the document and saying a change of behaviour updates it.

## Outcome

Disagreements found while writing (the code was followed; the other documents were not changed):

1. `CLAUDE.md` says the virulence release gate has no third measurement, so `supported` can be set only under host `plant`; `annotation_policies.yaml` 1.44.0 records measurement 3 (FunVFPred, 2026-11-07) and the gate is open under every host (`docs/bgc_annotate.md` §5 rule 7 already says so).
2. `CLAUDE.md` says "the annotator still unbuilt is `funvfpred`"; it is built, registered and a default annotator (21 default annotators, `cupp` opt-in).
3. `resources/virulence/virulence_families.yaml` holds 24 families; `CLAUDE.md`, `README.md` and the table of `docs/bgc_annotate.md` §8 say 23.
4. `CLAUDE.md` says ENZYME is pinned to the release of 02-Sep-2026 with the re-pin undecided; `enzyme_db.RELEASE` is 2026-11-04 (04-Nov-2026), as `README.md` says.
5. `docs/bgc_annotate.md` §31 names the curated-match `rule_version` as 3 in the own-strain paragraph and 4 in the supercluster paragraph; the code's is 4.
6. `pyproject.toml` has version 0.2.0 while the tag `v0.2.1` exists (`README.md` calls v0.2.1 "v0.2.0 with one fix"); not checked against the release notes.

The web's About page (`AboutPipelinePage.tsx`: 9 hits, several in user-visible `statusNote` strings, e.g. "the upstream cassis.pl (T32) runs once per anchor") and How to Use page (`HelpPage.tsx`: "What a page says about a tool (T630)") still print task numbers, and the other pages carry them in comments (`grep -E '\bT[0-9]{3}\b' web/src/pages`); this document does not, and the user's request names "pages" as well. Not changed here (the web app was out of scope); a follow-up card should remove them from the user-visible strings and extend `frontendGuidelines.test.mjs` to fail one.
