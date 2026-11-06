# T687 · Web: the virulence panel, the host-context banner, and the wording of an absence

**Status:** done (t687-web-virulence-panel, the branch's single commit on vr-pack-wave7; the Virulence column, the drawer's term and rows, the effector chip (plant track only), the Starship position of a gene and of a cluster, the host context as a value with its tooltip, the About page's tools and two-track card, under the user's decision 80 (decision 73 stands); web tests 2,774 passed and 0 failed (75 new), build green, headless-Chrome render at 1280 and 390 px, light and dark, over T686's real served datasets: no sideways scroll, lowest text contrast 6.99:1; not verified: a keyboard-only reading of the tooltip, a real run with `virulence_families` or a classifier, `supported` and the effector chip on live data (the release gate is closed and T682 is not built), see Outcome)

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
   | `candidate` | Virulence candidate |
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

A record with `association: candidate` renders "Virulence candidate" and no effector chip; a
record from a run with `host_context: unknown` shows the banner naming the skipped tools; a
`tested_negative` record renders as evidence against; `npm --prefix web test` and `npm --prefix web run build`
pass; the running frontend never shows mock data.

Verify: `python -m pytest -m "not integration" -q`; `ruff check src workflow tests`; `npm --prefix web test`; `npm --prefix web run build` (web cards only).

## Board import (2026-11-04)

Imported by the board on 2026-11-04 (decision 79). The pack's provisional ids moved by ten, because T667 and T668 were already board cards: pack T677 is board **T687**, and every pack id in this file is the board's. The pack's README, the two reviews and the measured tables are in [`../claude_science_pack_2026-11-04/`](../claude_science_pack_2026-11-04/README.md); `effector_review.md` and `resistance_review.md` are the reviews the card cites.

**Open before this card runs: board decision 73 (T629, T630, "Focus on data").** Since 2026-11-01 a page shows data first: a tool that FAILED keeps one short line, and "not requested", "not computed" or method sentences are not on the page (a tooltip or the About / How to Use page keeps what is worth keeping). The pack was written without that decision, and item 3's banner naming the tools that did not run, the drawer's "Not requested — host context is <x>" and item 4's standing two-track statement are that kind of sentence. Ask the user which applies here: decision 73 as it stands (the data on the page, the explanation in a tooltip and on the About page) or an exception for this panel.

## Decided

The user, 2026-11-05: **drop "(prediction only)"**: a `candidate` reads "Virulence candidate" (in the live data every candidate was a curated PHI-base hit the release gate withheld, not a prediction; the evidence kinds and the level beside it say what it rests on).

Decision 80 (the user, 2026-11-05): **decision 73 stands for this panel.** The page shows the virulence data and the declared host context as a value; why a gated tool did not run ("host context is <x>") goes in a tooltip and on the About page, never as a page sentence; a tool that failed keeps its one short line. Items 3 and 4 of the Task are read that way.

## Outcome

**Built.** `web/src/utils/annotationRecord.ts` is the one reader of the three new records (`geneVirulence`, `starshipCargoView` on `BgcSummaryView.starshipCargo`, `virulenceRun`, `virulenceRowsOf`, `geneColumns().virulenceColumn`); `components/annotation/VirulenceAxis.tsx` draws them: the gene table's **Virulence** column (only when some gene has a claim; a gene with no claim has an empty cell), the drawer's Virulence term and a rows table (tool, version, database release, level, polarity, reference; a tested negative is a row marked "Evidence against" with its species and PubMed id), the plant track's **Effector candidate** chip (`effector_candidate` true and host track `plant` or `both`), a gene's Starship position as a chip beside a claim and a line in the drawer, the summary card's "Lies within Starship element <id> (<family>), wholly within." (or "partly overlapping, <n> %"), and on the BGC Annotate page the declared host context as a value ("Host context: Both plant and animal hosts", the launcher's words) with the counts ("Virulence: 10 candidate genes"). Under the user's decision 80 the tools that were not requested (each with the report's own reason, verbatim, after "Not requested — "), the closed release gate's note and the two-track statement are the host-context chip's `title` and an `sr-only` description, and the About page; no banner, no standing paragraph. The About page gains PHI-base 4.19 and TargetP 2.0 (`wrapped`), the virulence families and the axis (`heuristic`), EffectorP 3.0 and FunVFPred (`not integrated`: the vocabulary declares both `built: false`) with DOIs, and a fourth card, "Virulence: Two Host Tracks"; `README.md`, `docs/bgc_annotate.md` §32.13 and `CLAUDE.md` follow.

**Verified.** `npm --prefix web ci && npm test`: 2,792 tests, 2,774 passed, 0 failed (the 18 others are skipped, as on the base's 2,717 / 2,699), `npm run build` green; 75 new tests: 15 checks and 45 mutants of the helper in `annotationRecord.test.mjs` (the five words are parsed from this card's table), `virulenceRender.test.mjs` (12 SSR tests over `virulence.records.json`, cut from T686's two live runs), the T687 block of `frontendGuidelines.test.mjs` (3 tests, 26 mutants) and the T281 scan's new fields. Two existing loaders of the helper's mutants learned the new import (`hostContext.ts`) and three existing pins moved with the new column (six cells, the Virulence header, the About sentence). Headless Chrome 156 against `funsuite view` on port 8687 (the code of this worktree, copies of the two live trees and a derived third), light and dark, 1280 and 390 px (`mobile: true`): the step page, three BGC tabs, three open drawers and the About page; no sideways scroll, no inflated width, 328 measured text contrasts at 6.99:1 or better, every text at 12.33 px or more; the page's visible text (sr-only text and titles aside) holds no "Not requested", "undeclared", release-gate or two-track sentence. Ruff 0. Unit tier: see the report.

**Not verified.** (1) Keyboard-only access to the tooltip: it is a `title` with the same words in an `sr-only` description (the precedent of the level badge), so a sighted keyboard user does not see it (the chip is not a tab stop); a disclosure would be a sentence on demand and was left out under decision 80. (2) `supported`, the effector chip, an undeclared host and a tested-negative association are DERIVED in the tests and in the render (no live run has them: the release gate is closed, T682 is not built, and the live runs declared `both`); the derivations edit the one field the case is about and say so. (3) The tooltip lists a tool only when the report records a reason: a tool of the axis that is not in the run (`effector_predict`, `funvfpred`) has none, so under an undeclared host the tooltip will name them only once T682 and T683 record `not_requested` with the gate's reason.

**Findings for the PI.** (a) "Virulence candidate (prediction only)" is the card's wording for every `candidate`; on the live runs every candidate is a curated PHI-base hit at E4 (or an E2-E3 hit the release gate withheld), so "prediction only" under-states them; the cell shows the kinds ("Curated reference") and the level beside the chip, and the wording table is one constant if the PI wants "Virulence candidate" alone. (b) The evidence drawer still prints, from earlier cards, "Not run on this cluster: ..." and the not-requested states of annotators in its Localization and Annotators blocks (decision 73 asks for none of that); left as it is, outside this card's panel. (c) The producer's block `summary` (the sentence that carries the conjunction with the Starship position) also names the release gate's measurements for a withheld `supported`; it is shown in the drawer as written, and the cell never shows it.
