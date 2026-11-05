# T687 · Web: the virulence panel, the host-context banner, and the wording of an absence

**Status:** todo (imported 2026-11-04 from the Claude Science pack as pack id T677, decision 79)

**Feature:** Web · BGC Annotate step page and the gene table

Shows the virulence axis without letting the page say more than the evidence does. The page's job here is as
much to explain what was *not* run, and why, as to show what was found.

## Why this card exists

The submodule's main failure mode is a confident-looking label with no basis. Most of the guard rails are in
the policies, but the last one is the words on the page: an absence caused by an undeclared host context must
read as an explainable absence, not as a negative finding.

## Task

1. A **Virulence** cell in the BGC Annotate gene table and a matching section of the evidence drawer, reading
   only `utils/annotationRecord.ts` (the single reader of record fields, as the project requires). The cell
   shows the `association` with its level and the evidence kinds; the drawer lists the rows behind it with
   their tool, version and database release.
2. **Wording table**, fixed in `annotationRecord.ts` and checked against this card by
   `annotationRecord.test.mjs`:

   | Value | The page's words |
   |---|---|
   | `supported` | Virulence-associated (curated or family evidence) |
   | `candidate` | Virulence candidate (prediction only) |
   | `tested_negative` | Tested, no virulence phenotype |
   | `none` | No virulence evidence |
   | `null` | Not assessed |

   `effector_candidate` renders as a separate chip **Effector candidate**, drawn only on the plant track.
3. **A host-context banner** at the top of the step page: the declared `host_context`, and when it is
   `unknown`, the sentence that the plant- and animal-track tools were not run and why, naming them. When a
   gated tool was skipped, the drawer says `Not requested — host context is <x>`, never "no hit".
4. **The two-track statement.** On the animal track the page states, once, that no validated host-matched
   effector predictor exists for human/animal-pathogenic fungi and that the evidence shown is curated-reference
   and family evidence. This is the honest framing the review asks for and it belongs in the product, not only
   in the docs.
5. A `tested_negative` reference is shown as **evidence against**, with its species and PubMed id, never
   omitted.
6. Starship cargo position (T685) renders as a context chip with the element id and family, with the
   conjunctive sentence from T685 item 4 and none of the forbidden phrasings. **At BGC level** the page states
   that the cluster lies within Starship element `<id>` (`<family>`), with the containment word (`wholly
   within` / `partly overlapping, <n> %`), and says nothing about how it got there.
7. The About page's tool table gains the new tools with their integration status (`wrapped` / `heuristic` /
   `not integrated`) and DOIs, kept in sync with `README.md` as the project requires.

## Files

`web/src/utils/annotationRecord.ts`, `web/src/pages/BgcAnnotatePage.tsx`,
`web/src/components/` (the gene table and evidence drawer), `web/src/pages/AboutPipelinePage.tsx`,
`web/src/tests/annotationRecord.test.mjs`, `web/src/tests/virulence.records.json`, `README.md`.

## Acceptance

A record with `association: candidate` renders "Virulence candidate (prediction only)" and no effector chip; a
record from a run with `host_context: unknown` shows the banner naming the skipped tools; a
`tested_negative` record renders as evidence against; `npm --prefix web test` and `npm --prefix web run build`
pass; the running frontend never shows mock data.

Verify: `python -m pytest -m "not integration" -q`; `ruff check src workflow tests`; `npm --prefix web test`; `npm --prefix web run build` (web cards only).

## Board import (2026-11-04)

Imported by the board on 2026-11-04 (decision 79). The pack's provisional ids moved by ten, because T667 and T668 were already board cards: pack T677 is board **T687**, and every pack id in this file is the board's. The pack's README, the two reviews and the measured tables are in [`../claude_science_pack_2026-11-04/`](../claude_science_pack_2026-11-04/README.md); `effector_review.md` and `resistance_review.md` are the reviews the card cites.

**Open before this card runs: board decision 73 (T629, T630, "Focus on data").** Since 2026-11-01 a page shows data first: a tool that FAILED keeps one short line, and "not requested", "not computed" or method sentences are not on the page (a tooltip or the About / How to Use page keeps what is worth keeping). The pack was written without that decision, and item 3's banner naming the tools that did not run, the drawer's "Not requested — host context is <x>" and item 4's standing two-track statement are that kind of sentence. Ask the user which applies here: decision 73 as it stands (the data on the page, the explanation in a tooltip and on the About page) or an exception for this panel.

## Decided

Decision 80 (the user, 2026-11-05): **decision 73 stands for this panel.** The page shows the virulence data and the declared host context as a value; why a gated tool did not run ("host context is <x>") goes in a tooltip and on the About page, never as a page sentence; a tool that failed keeps its one short line. Items 3 and 4 of the Task are read that way.

## Outcome

(empty until the card is run)
