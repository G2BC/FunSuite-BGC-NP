# T572 · Decision: should a MIBiG cell say "Weak similarity" where BGC Annotate's `known_cluster` is `weak_similarity` and the consolidation has no hit?

**Status:** done (board review of 2026-11-04, decision 77: decision 67 keeps option A; since T600 the MIBiG cell follows the curated S1-S4 label, `utils/knownCluster.ts`)

**Feature:** web · MIBiG cells · split from T524

Web only · effort S · depends on: T524 · related: T480, T503, T523

This file is self-contained. Board protocol as for every card.

## Why this card exists

T524 made the web say BGC Annotate's `mibig_analogue` where it **names** a reference (`status` `chosen`): the BGC is a curated match named by it, with its source and MIBiG
release. A BGC whose analogue is `none_eligible` keeps the status of its top hit and the cell says what BGC Annotate judged only in the wording (the chip's title, the Note on
the Synteny tab, the BGC Annotate tab). On the Af293 trees of T524 (61 BGCs) that leaves the two summaries saying different things for 29 to 30 BGCs:

| the cell says (the consolidation's top hit) | BGC Annotate's `known_cluster` | BGCs on KnownClusterBlast 4.0 / 5.0rc1 |
| :--- | :--- | :--- |
| No reference match (the MIBiG search ran, no hit) | `weak_similarity` (T523: entries judged below the matched-gene floor count as hits judged) | 14 / 13 |
| FunBGCs entry only | `weak_similarity` | 15 / 15 |

"No reference match" is worded "No qualifying match in MIBiG or FunBGCs", which is true (no hit may name the BGC), but BGC Annotate's own status for the same BGC is
`weak_similarity`.

## Options

- **A (recommended: leave it).** The cell keeps the top hit's status and says BGC Annotate's judgement in the title and on the tabs (T524 as built). The two statuses answer
  different questions (the consolidation's rank-1 KnownClusterBlast hit against BGC Annotate's search of the fungal entries as well), and "No qualifying match" stays true.
- **B.** The BGC-level status takes the stronger of the two (`curated_match` > `weak_similarity` > `no_reference_match`), so 14 / 13 BGCs read "Weak similarity" and the
  dashboard's tile counts them, with the sentence "BGC Annotate judged N references and none may name it" as the wording. One line in `bgcKnownCluster`, with its mutants.
- **C.** Show both statuses in the cell (two chips). More words in a table cell that already has up to four lines.

## Acceptance

The cell, the tile and the tabs agree with the option chosen; `knownCluster.test.mjs` / `mibigAnalogue.test.mjs` and `frontendGuidelines.test.mjs` pin it.
