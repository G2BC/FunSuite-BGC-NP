# T213 · Web: the Step 2 tab of a Tier A cluster still states constants where its record holds the value (found in T203)

**Status:** done (t213-t220-t221-t211-t466-t467-t436-t222-web-follow-ups, this commit; `npm --prefix web test` and `run build` green, `npm --prefix web test` and `run build` green; the header is covered by the SSR render tests (`resultStates.test.mjs`), not rendered in Chrome: the Af293 tree at hand has no cluster with an A-domain record; items 1 and 2 were T430's)

**Feature:** Structure viewer and Step 2 tab

Phase 4 · effort S · depends on: T203 · spec: `docs/step_02_structure_prediction.md` §2.3

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, and the files listed under **Files**. `AGENTS.md` (frontend accessibility, dual-theme, typography and testing rules) applies to every line of this card.

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, and the files the card lists. Do **not** read the audit report, its journals, or other task files.
2. Budget: one task = one branch = one commit.
3. Rules that apply to every card: the running frontend never shows mock data; anything marked *unverified* is measured, never guessed (reproduce on the base build first).
4. Every task ends with: its `Verify` commands run and their output reported honestly; docs touched in the card updated; the Conventional-Commits message printed (commit only when asked); the card's `**Status:**` line set in this file (never edit `docs/remediation/README.md`: it is an index and the decisions, see its "How the board works").

## Why this card exists (state on 2026-10-07, after T203)

T203 made the cells of the BGC page's Step 2 tab (subtitle, Monomers, Cyclization, BGC-MAP Match, Synthesis Engine, the BGC-MAP card, the ribbon's and the table's empty texts) say what the record holds, or why it holds nothing for a bypassed cluster (`utils/step2Record.ts`, `utils/bypassReason.ts` `isBypassed`). The rule behind it (T125: a page words a value only from what its producer recorded) still fails in four statements of the same tab that T203 did not touch, all on a Tier A record. Each was read off the demo `NC_007199.1` report (`structures/step2_predictions.json`) and the components, not guessed:

| where | what it says | what the record holds |
|---|---|---|
| `RippPrecursorViewer.tsx` (~line 107, and the chips at ~lines 50 and 54) | "No motif supported a leader/core boundary for this cluster.", "Family not determined", "Cleavage hypothesis: not determined": the hunter searched and found nothing | the demo's BGC_002 (Tier A, `Eligible - RiPP Precursor Assembly`) has `raichu_details: {}` and `metadata.ripp_hunter_method: "not_computed"`: the hunter did not run (the record does not say why: `predict_bgc` skips it with no region GenBank, with `skip_ripp` / `skip_raichu` or with an engine that carries no RAIChU). T203's Synthesis Engine cell already says "the RiPP hunter did not run" beside this card, which then says it found no motif |
| `AssemblyRibbon.tsx` (~lines 80-83 and 189-191) | the chain always starts with a "Loading: Initiation" cap and ends with a "Release: TE / Cyclization" cap | `raichu_details.termination_domain_present` is `false` for BGC_006, 007, 008 and 009 of the demo (the data dictionary: "no TE/TD is ever injected"): no release domain is in those chains, so the cap states a release nobody recorded. The "Initiation" cap is a constant of the same kind |
| `CatalyticDomainTable.tsx` (~lines 55 and 62) | the header "Catalytic Specificity & Domain Harvest (antiSMASH & Stachelhaus-NN)" and the line "ESM-2 transformer specificities & 10-residue Stachelhaus codes" | each row carries its own `tool` and `method`: the demo's rows are `antiSMASH_NRPSPredictor`, `antiSMASH_PKSPredictor` and `Stachelhaus-NN`; ESM-2 is the MASPR engine's (`--engine maspr`, opt-in), which the demo did not run, so the line names a predictor that made no call |

## Task card

**T213 · Word the RiPP viewer's "not found", the ribbon's end caps and the domain table's header from the record** — S · spec `docs/step_02_structure_prediction.md` §2.3 —

Files: `web/src/components/structure/RippPrecursorViewer.tsx`, `web/src/components/structure/AssemblyRibbon.tsx`, `web/src/components/structure/CatalyticDomainTable.tsx`, `web/src/utils/step2Record.ts` (the words), `web/src/pages/VisualizerPage.tsx` (what the ribbon and the viewer are handed), `docs/step_02_structure_prediction.md` §2.3, `web/src/tests/step2Record.test.mjs`, `web/src/tests/frontendGuidelines.test.mjs`.

Do:
1. RiPP viewer: when `metadata.ripp_hunter_method` is `not_computed` (and `raichu_details.source_mode` is not `none`, which has its own text), the hunter did not run: say that ("The RiPP precursor search did not run for this cluster") in place of "No motif supported a leader/core boundary", and let the two chips say "Not run" instead of "Family not determined" / "not determined". When the hunter ran and found no candidate, the existing words stay (that is a finding).
2. Ribbon: the "Release" cap reads `raichu_details.termination_domain_present` (`true`: "Release: TE / TD domain present"; `false`: "Release: no TE / TD domain recorded"; absent: "Release: not recorded"), never "TE / Cyclization" as a constant; the "Initiation" cap is either left out or worded from what the first module records. The ribbon is handed `terminationDomainPresent` from the page (a required prop, like `bypassed`).
3. Domain table: the header and the line under it name the tools of the rows (`new Set(domains.map((d) => d.tool))`, as recorded), never a fixed pair and never ESM-2 unless a row's tool is MASPR.
4. Tests as T203's: the pure words in `step2Record.ts` with an oracle table and mutants, a source scan that the constants are gone from the three components, and the guide's §2.3 quoting the new words.

Verify:

```bash
npm --prefix web ci && npm --prefix web test && npm --prefix web run build
funsuite view "$RESULTS" --upload-dir "$(mktemp -d)" --host 127.0.0.1 --port 8213 --no-browser   # RESULTS = a copy of the demo results; open #/bgcs/BGC_002_NC_007199.1 (hunter not run), BGC_006 (no release domain) and BGC_009 (two predictors)
```

Done when: no statement on a Tier A cluster's Step 2 tab names a search, a release domain or a predictor its record does not hold, the frontend tests and build pass and the render check (1280, 390 and 320 px, light and dark) was done.

Commit: `fix(web): the Step 2 tab of a Tier A cluster words the RiPP search, the release cap and the domain table's predictors from the record`

## Board review (2026-11-04)

Items 1 and 2 were done by T430 (`50dae055`): the RiPP card draws only with a candidate, the ribbon has no constant release text. Left: `CatalyticDomainTable.tsx` still prints '(antiSMASH & Stachelhaus-NN)' and the ESM-2 sentence in its header. Under decision 73 the likely fix is to delete those sentences rather than word them from the record; ask the user. Stale: `utils/step2Record.ts` and `docs/step_02_structure_prediction.md` (a stub) are not where the code is.

## Decided (the user, 2026-11-07, board decision 84)

"Delete." The domain table's header '(antiSMASH & Stachelhaus-NN)' and the line 'ESM-2 transformer specificities & 10-residue Stachelhaus codes' are removed, not worded from the record (decision 73, focus on data): the table's own Engine column names the tool of each row.

## Outcome

`CatalyticDomainTable.tsx` now titles itself "Catalytic Specificity & Domain Harvest" with the domain count badge and prints nothing about a predictor pair or ESM-2. Items 1 and 2 of the card were done by T430 (`50dae055`). The stale references of the board review are corrected here: the words live in `utils/chemicalStructureRecord.ts` and the guide is `docs/chemical_structure.md` §2.3 (the `docs/step_02_*.md` path is a stub). `frontendGuidelines.test.mjs` `tabFindings` fails both removed strings (`dead`) and has two mutants that bring them back.
