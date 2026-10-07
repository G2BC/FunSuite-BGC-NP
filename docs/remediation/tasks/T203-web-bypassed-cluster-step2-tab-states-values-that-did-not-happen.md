# T203 · Web: the Step 2 tab of a bypassed cluster still states values Step 2 never produced (found in T188)

Phase 4 · effort S · depends on: T188 · spec: `docs/step_02_structure_prediction.md` §2.3

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, and the files listed under **Files**. `AGENTS.md` (frontend accessibility, dual-theme, typography and testing rules) applies to every line of this card.

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, and the files the card lists. Do **not** read the audit report, its journals, or other task files.
2. Budget: one task = one branch = one commit.
3. Rules that apply to every card: the running frontend never shows mock data; anything marked *unverified* is measured, never guessed (reproduce on the base build first).
4. Every task ends with: its `Verify` commands run and their output reported honestly; docs touched in the card updated; the Conventional-Commits message printed (commit only when asked); the task's status set in `docs/remediation/README.md`.

## Why this card exists (state on 2026-10-07, after T188)

T188 made the BGC page's Step 2 tab say why a Bypassed cluster has no structure (`BypassedNotice`, from the class and `metadata.reason` Step 2 recorded). It left the other statements of that tab alone, and several of them are wrong for a bypassed cluster, whose record is `tractability_tier: "Bypassed"`, empty `a_domains` and monomers, no SMILES, no SVG, `raichu_details: {}` and `metadata: {"reason": ...}` (nothing ran: the gate returns before any engine, `step2_structure_predictor.py` `predict_bgc`). Seen on the demo `NC_007199.1` (BGC_001, 004 and 005 are Bypassed), next to the new note:

| where | what it says for a bypassed cluster | what the record holds |
|---|---|---|
| `ChemicalStructureViewer.tsx` (header, ~line 116) | "Stereochemically resolved structure synthesized by RAIChU ensemble" | no structure; RAIChU never ran |
| `ChemicalStructureViewer.tsx` (metadata grid, "Cyclization", ~line 258) | "Linear" (the fallback `raichuDetails.cyclisation_type || (cyclicSmiles.length > 0 ? 'Enzymatic Cyclic' : 'Linear')`) | no value: RAIChU never ran |
| `ChemicalStructureViewer.tsx` (grid, "Synthesis Engine", ~line 278) | the constant "RAIChU + Stachelhaus-NN" | no engine ran; for a Tier A record the truth is `metadata.engine` / `metadata.tools_executed` (`["Stachelhaus-NN","RAIChU"]` in the demo), which the cell does not read either |
| `AssemblyRibbon.tsx` (~line 45) | "No collinear assembly monomers predicted for this cluster." | Step 2 did not look for any |
| `CatalyticDomainTable.tsx` (~line 35) | "No catalytic adenylation (A) or acyltransferase (AT) domains detected in this cluster." | "detected" is false: Step 2 did not harvest domains for a bypassed cluster (`a_domains: []` by construction), as opposed to a Tier A cluster whose harvest found none |
| `BgcMapScorecard.tsx` | "Not Evaluated", `N/A SCORE`, and a description of what the score validates | true but silent about the cause (BGC-MAP scores a RAIChU SMILES; a bypassed cluster has none) |

Also unchanged and cosmetic: at 320 px the header's status badge (`rounded-full`, "Bypassed - Non-tractable assembly line") wraps to five lines inside an oval that reads as a circle beside the title (the same on the T187 build); let it be `rounded-xl` or give it `max-w-full` and a shorter text from the record's `tractability_tier`.

Also in T188's neighbourhood and unchanged: the Tier A RiPP cluster BGC_002 shows "Cyclization: Linear" beside a RiPP viewer whose own text says "no macrocyclisation is inferred" (consistent, but the cell's value is the fallback, not a record value).

## Task card

**T203 · Make every statement of the Step 2 tab true of a bypassed cluster, and read the engine from the record** — S · spec `docs/step_02_structure_prediction.md` §2.3 —

Files: `web/src/components/structure/ChemicalStructureViewer.tsx`, `web/src/components/structure/AssemblyRibbon.tsx`, `web/src/components/structure/CatalyticDomainTable.tsx`, `web/src/components/structure/BgcMapScorecard.tsx`, `web/src/pages/VisualizerPage.tsx` (the tier is passed down), `web/src/tests/frontendGuidelines.test.mjs`.

Do:
1. For a Bypassed prediction (`bypassNote(prediction) !== null`, T188's helper: one definition of "bypassed"): the header's subtitle and the "Cyclization" and "Synthesis Engine" cells say what is true ("Not run: bypassed" or the like, in words that name the cause, never a value), the ribbon and the domain table say Step 2 did not look for domains for a bypassed cluster (see the note), and the scorecard says BGC-MAP had no structure to score.
2. For a Tier A prediction the "Synthesis Engine" cell reads `metadata.tools_executed` / `metadata.engine` of the record and says "not recorded" when an older report has neither; "Cyclization" shows `raichu_details.cyclisation_type` and, when the record has none, "not recorded", not "Linear" (the RiPP product is linear by the RiPP hunter's own statement: say that from `raichu_details.source_mode === 'fungal_ripp_hunter'`, not from a fallback).
3. Tests: the new words only on the bypassed branch, the cells read the record, the constants "RAIChU + Stachelhaus-NN" and the `'Linear'` fallback are gone, with mutants as T188's.

Verify:

```bash
npm --prefix web ci && npm --prefix web test && npm --prefix web run build
funsuite view "$RESULTS" --upload-dir "$(mktemp -d)" --host 127.0.0.1 --port 8200 --no-browser   # RESULTS = a copy of the demo results; open #/bgcs/BGC_001_NC_007199.1 (bypassed) and BGC_003 (Tier A)
```

Done when: no statement on a bypassed cluster's Step 2 tab claims an engine, a cyclisation or a domain search that did not happen, a Tier A cluster's cells show what its record holds, the frontend tests and build pass and the render check (1280, 390 and 320 px, light and dark) was done.

Commit: `fix(web): the Step 2 tab of a bypassed cluster no longer states an engine, a cyclisation or a domain search that did not happen`
