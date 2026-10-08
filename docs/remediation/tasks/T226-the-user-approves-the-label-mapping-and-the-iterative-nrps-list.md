# T226 · Approval gate: the user approves the label mapping and the iterative-NRPS list before any structure-routing code

**Status:** todo (waiting for the user's approval of the mapping and the G3 list)

**Feature:** Structure routing

Structure routing, approval gate · effort S · depends on: `docs-structure-routing-design` and `docs-structure-routing-mapping` merged · spec: `docs/step_02_structure_routing.md` §4.4, §5.1 (G3), §11

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, `docs/step_02_structure_routing.md` and the files listed under **Files**.

## Decided (the user, 2026-10-08)

- **D8.** The label table is completed (all 97 active antiSMASH rules, the 32 FunBGCeX labels, f-BGM's 7 families) and **the user approves the mapping before any code**. A test requires every rule to be *classified*; it replaces the reference card's "fail the build on any rule missing".
- **D9.** G3 is a curated list of MIBiG accessions of iterative fungal NRPS (enniatin, beauvericin, bassianolide, ferricrocin-type, ...), every accession verified from the literature and **shown to the user for approval**, matched against the cluster's MIBiG top hit; no match passes the gate with `iterative_risk = 'unknown'`.

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, `docs/step_02_structure_routing.md` (the design; read the sections this card names) and the files the card lists. Do **not** read the audit report, its journals, or other task files (except a dependency card this one names, and only the section it cites).
2. Budget: one task = one branch = one commit, in its own git worktree off the branch of the card it depends on; never touch the main checkout, `~/funsuite-demo/` (read-only), `third_party/` or port 8080.
3. Rules that apply to every card: no downloads at run time; the running frontend never shows mock data; anything marked *unverified* is measured, never guessed (reproduce on the base build first); a data-contract change goes in `consolidation/models.py`, `web/src/types/bgc.ts`, `docs/data_dictionary.md` and `web/src/tests/dataIngestion.test.mjs` together, and old reports on disk must still load; `ruff check src workflow tests` stays at 0 findings. This card changes no code.
4. Every task ends with: its `Verify` commands run and their output reported honestly; the docs the card names updated (`AGENTS.md` documentation rule); the Conventional-Commits message printed (commit only when asked); the card's `**Status:**` line set in this file (never edit `docs/remediation/README.md`: it is an index and the decisions, see its "How the board works").

## Why this card exists (state on 2026-10-08, after T225)

The design (`docs/step_02_structure_routing.md`) fixes what the user decided and leaves two inputs to the user's approval, because every route of the feature is only as good as the table that classifies a label and the list that recognises an iterative NRPS:

- **The mapping** (`docs/step_02_structure_routing_mapping.md`, written on the branch `docs-structure-routing-mapping`): one row per antiSMASH 8.0.4 rule (103, of which 97 are active by default), per FunBGCeX label (32) and per f-BGM family (7). Without it a core with a label the reference card does not name is `REVIEW`: on the 116 BGCs of the author's host that is 33 BGCs whose route is **provisional**, 24 of them `REVIEW` in the strict reading (impact appendix, section 7), among the causes `PT (UbiA)` (7 BGCs), `PPPS` with `terpene-precursor` (5), `betalactone` (4), `PKS-like` (2) and `NRP-metallophore` (2).
- **The G3 list**: the impact appendix shows that three of the five multi-module NRPS loci are siderophore-like by their FunBGCs hit (FBGC00372, FBGC00374: "triacetylfusarinine C/hydroxyferricrocin") and that G3 as decided cannot see them (question Q6).

Ten open questions (design section 11, Q1 to Q10) are not settled by the 17 decisions; each has a proposal that the impact appendix already used.

## Task card

**T226 · The user approves the label mapping and the G3 accession list (docs/step_02_structure_routing_mapping.md) before phase 1 code** — S · spec §4.4, §5.1, §11 —

Files: `docs/step_02_structure_routing_mapping.md` (the approved tables and the approved list), `docs/step_02_structure_routing.md` (section 11: an answer for each question; sections 4.3 and 5.1 only if an answer changes them), this card file.

Do:
1. Start the worktree from `docs-structure-routing-design` (the design, the cards, the impact appendix) with `docs-structure-routing-mapping` (the mapping and the G3 list) merged in, or from `origin/main` once both are merged. Both branches are documentation only.
2. The user reads the mapping's numbered "Questions for you", the G3 list (each accession with its citation and its verified-or-proposed mark; GliP must not be on it, design E35) and design section 11 (Q1 to Q10), and answers. Do not decide for the user: a question left unanswered stays open and is written as open.
3. Record the answers: in the mapping file, the approved class of every row (changed rows edited, removed accessions removed, each remaining accession marked approved); in design section 11, an `Answer` column with the user's words and the date. If an answer changes a decision's reading (for example Q3: SMIPS anchors count), edit the sections it touches and the impact appendix's note on it, and say so in the Outcome.
4. Write the card's `## Outcome`: what was approved, what changed, which questions stay open, and which code cards the answers change (for example Q2 changes T228's grouping rule).
5. The code cards keep their `**Status:** todo (blocked until T226 is approved)` until their own agent starts; their step 0 checks that this card is `done`.

Verify:

```bash
grep -H -m1 '^\*\*Status:\*\*' docs/remediation/tasks/T226*.md        # done, with the date of the approval
grep -c '^| AS-' docs/step_02_structure_routing_mapping.md           # 103 antiSMASH rules (adjust the prefixes to the file's own row ids)
grep -c '^| FB-' docs/step_02_structure_routing_mapping.md           # 32 FunBGCeX labels
grep -c '^| FG-' docs/step_02_structure_routing_mapping.md           # 7 f-BGM families
git diff --stat origin/main | tail -1                                # documentation only
python -m pytest -m "not integration" -q                             # some tests scan the guide and the dictionary
npm --prefix web ci && npm --prefix web test
```

Done when: the user has answered the mapping's questions and the G3 list, every row of the mapping has an approved class (or is listed as open), design section 11 carries an answer or an explicit "open" for Q1 to Q10, and the Outcome names what T227 and T228 must read.

Commit: `docs(structure-routing): record the user's approval of the label mapping and the iterative-NRPS list`

## Outcome

(empty until the user answers)

## Reporting

The final report carries: the branch and the commit hash; what changed per file group; each `Verify` command and its result with counts (pre-existing failures named as such); the base-against-branch evidence this card asks for; what stayed unverified and why; the exact copy-pasteable commands to run and test the feature; the commit message as committed; and any open question of `docs/step_02_structure_routing.md` section 11 that the work touched, with what was found.
