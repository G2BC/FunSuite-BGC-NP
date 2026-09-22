# T67 · Web: Step 4 consumers render empty states for not_computed values

Phase 2 · effort S · depends on: T11 · spec: C1.9 (split from T11)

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

**T67 · Web: Step 4 consumers render empty states for not_computed values** — S · spec C1.9 (split from T11) · depends T11
Files: `web/src/components/bioactivity/BioactivityRadar.tsx:29-33`, `web/src/components/bioactivity/LipinskiAuditCard.tsx:12-13`, `web/src/components/discovery/GenomeBioactivityRadar.tsx:27-31`, `web/src/components/discovery/MoleculeGallery.tsx:64-77`, `web/src/components/discovery/TractabilityFunnel.tsx:24-35`, `web/src/components/discovery/ChemicalSpaceScatter.tsx:36-59`, `web/src/components/explorer/BgcDataGrid.tsx:143-162`, `web/src/pages/DiscoveryPage.tsx:113-124,321-384`, `web/src/pages/VisualizerPage.tsx:129`, `web/src/tests/frontendGuidelines.test.mjs`.
Do: since T11 the backend leaves the five `*_score` fields, `qed`, `logp`, `tpsa`, `hbd`, `hba`, `rotatable_bonds` and `lipinski_violations` `null` and `predicted_targets` `[]`, with `metadata.provenance.<field>` / `metadata.provenance.bioactivity_scores` = `not_computed`. Every `?? 0` fallback that turns a null score into a zero radar, a 0.00 QED ring or "0 Violations" is a synthetic placeholder (Frontend Data Integrity rule). Replace them: when the scores are `not_computed` (or all null) the per-BGC radar, the gallery mini-radars, the genome radar, the tractability funnel's "bioactive" stage and the data-grid activity column render an accessible dual-theme empty state ("Not computed: no bioactivity predictor is wired"); `LipinskiAuditCard` renders an empty state instead of a 0 % QED ring and a pass/fail audit; the `DiscoveryPage` Lipinski badge must not render " Violations" for `null`; the `VisualizerPage` tab highlight must not treat a null QED as 0. Extend `frontendGuidelines.test.mjs` with a scan that forbids `_score ?? 0`, `qed ?? 0` and `lipinski_violations ?? 0` in `web/src`.
Verify: `npm --prefix web test`; `npm --prefix web run build`; `grep -rn "_score ?? 0\|qed ?? 0\|lipinski_violations ?? 0" web/src` → empty; build and run the app on a real result, open `#/step4` and a BGC's Bioactivity tab and confirm the empty states.
Done when: no Step 4 panel shows a number that the JSON holds as `null`.
Commit: `fix(web): render empty states for not_computed Step 4 values instead of zero fallbacks`

## Specification (split from T11, audit Section C1.9)

T11 removed the fabricated logP/TPSA/QED/Lipinski formulas, the `MonomerFallback` / `ClassFallback` guesses and the per-class constant bioactivity scores from `step4_bioactivity_properties.py`; the Step 4 JSON now carries only the PIKAChU molecular weight (`upstream:pikachu-chem@<version>`) and declares everything else `not_computed`. The contract keys were kept (all nullable) so older outputs load and `tsc` passes, but the frontend consumers listed above still coerce `null` to `0` and draw radars, gauges and badges from those zeros. That is the remaining fake-data surface for Step 4 and is the whole scope of this card; the copy/marketing strings that still name ADMET-AI, Deep-PK and Riedling et al. (`AboutPipelinePage.tsx`, `HomePage.tsx`, `HelpPage.tsx`, `DiscoveryPage.tsx`, `VisualizerPage.tsx` labels) belong to T21/T53.

## Reporting

End with: the `Verify` output (honest, including failures), the docs you updated, the Conventional Commits message, and the status update in `docs/remediation/README.md`.
