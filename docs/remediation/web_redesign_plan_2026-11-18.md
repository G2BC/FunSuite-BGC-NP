# Web redesign: development plan, 2026-11-18

This file plans and orders the development of the web redesign: one navigation, two kinds of input (a whole genome, a Starship) and a
dashboard for each. The design and its evidence are in [`docs/redesign/proposal.md`](../redesign/proposal.md); the approved pages are the
static mock-ups in [`docs/redesign/mockups/`](../redesign/mockups/). This file adds what the proposal did not have: the cards, their
order, and the changes to the back-end that the front-end needs. Its one open question (W1) was answered on 2026-11-18.

The status of each card lives in its task file (`grep -H -m1 '^\*\*Status:\*\*' docs/remediation/tasks/T79*.md docs/remediation/tasks/T80*.md`).
Written on `main` `337be33a`; nothing in `web/` or `src/` is changed by this plan.

## What is decided

| When | The user's words | What it settles |
|---|---|---|
| By 2026-11-13 | Option A of the proposal's first revision, with two points added: the viewer serves two kinds of input, and option A needs a dashboard for each (the proposal's status line records it; not a quotation) | The navigation and the two dashboards |
| 2026-11-13 | "We can begin by the general changes in structure, followed by the starship dashboard"; the genome dashboard waits for the *Fusarium* run | The order of work |
| 2026-11-18 | "I approve almost all changes, except Self resistance panel. I expect a chart/plot with a summary, not a table. Detailed information must stay in each cluster detail." | The pages of revision 7; a dashboard shows a chart with a summary, and a table of records stays in the cluster's own views |
| 2026-11-18 | "mockups approved"; "plan and organize the development of all these changes. including changes in the backend to make the frontend feasible." | The mock-ups `f1` to `f5` with the self-resistance summary; back-end changes are in scope where the front-end needs them |

The self-resistance summary is pull request #545, which was open when this plan was written. The plan describes the pages as that pull
request draws them.

## How the approval is read

The proposal asked for seventeen decisions (its section 10). The approval of the mock-ups answers most of them, because the mock-ups draw
the answer. The table says how each is read; **say if a reading is wrong before its card starts.**

| Proposal decision | Reading | Built by |
|---|---|---|
| 1. A click on a view changes the address | Approved: every mock-up prints its address, and the design does not work without it. It reverses the earlier rule that a tab click leaves the address alone | T795 |
| 2. The header says `About` from 1280 to 1535 px | As the mock-ups draw it; the full name from 1536 px and always for screen readers | T796 |
| 3. The opening figure of the genome dashboard | Settled in section 6.17: no gene map of every cluster above 40 clusters | T804 |
| 4. A Starship analysed without Gene Prediction | Stays a genome, as today. Nothing is built | none |
| 5. The dashboards replace the whole-sample step pages | Approved: the menus of the mock-ups have no step pages for the whole sample | T797, T808 |
| 6 to 12. The seven defaults | As the mock-ups draw them | T796, T797, T798, T801 |
| 13. The weak-model flag on a result written before it | The back-end: the server derives it when it builds the dataset, with the function the pipeline already has | T790 |
| 14. The names of the families | The back-end: BGC Annotate writes them to its report, and the dataset carries them | T791 |
| 15. The filter of the virulence axis | As drawn: only the genes the run grades `supported` are charted | T802, T804 |
| 16. Self resistance while its release gate is closed | Answered on 2026-11-18, option A: the dashboard follows the gate | T793, T804 |
| 17. GO terms | The back-end: the pipeline computes the test and the counts. The reference set is the one the mock-ups use | T792 |

## W1, answered

The approved genome dashboard has a `Self resistance` panel made of counts of candidates across clusters. Rule RS-6 of the pipeline hides
such counts while the release gate of the resistance track is closed. The user answered on 2026-11-18 ("Question W1 - A"): **the dashboard
follows the gate.** The panel is built by T804 and drawn only while the gate is open; on every result that exists today it is absent. The
policy does not change. T793 recorded it in rule RS-6 and in the guide.

## Four milestones

| Milestone | Cards | What the app can do when it is in `main` |
|---|---|---|
| **M1 Structure** | T794 to T799 | One address for the sample, the scope and the view; the context bar with the two pickers; one view menu; the cluster page with its one-row strip. Every page of today still exists and is reached from the new menu |
| **M2 Starship dashboard** | T790, T791, T792, T810; T800 to T803 | A Starship opens on its dashboard, with its `Genes` view. The dataset carries the gene-model support, the family names and the GO terms |
| **M3 Genome dashboard** | T793; T804 to T807 | A genome opens on its dashboard, with the views `Clusters` and `Compounds` |
| **M4 Close** | T808, T809 | The old whole-sample pages are gone; the docs and the two help pages describe the new app. This is the release |

Each milestone leaves `main` working and releasable. M1 changes how a person moves and nothing of what a page shows.

## Two lanes

A lane is a chain: one card for each agent, each card based on the branch of the card before it. The two lanes touch different code and
run at the same time. A milestone is integrated on one branch, checked with `scripts/local_ci.py` (GitHub Actions has no minutes in
November 2026) and opened as one pull request.

```
Lane P (Python)   T790 ── T791 ── T792 ── T810 ── T811        T793 (done: W1 = A)
                    │       │       │            │
                    │       └───────┼────────┐   │
                    └───────────────┤        │   │
Lane W (web)      T794 ─ T795 ─ T796 ─ T797 ─ T798 ─ T799 ─ T800 ─ T801 ─ T802 ─ T803 ─ T804 ─ T805 ─ T806 ─ T807 ─ T808 ─ T809
                  └────────────── M1 ───────────────────┘   └────────── M2 ──────────┘   └────────── M3 ──────────┘   └─ M4 ─┘
```

- **Lane P goes one card at a time** because its three cards all extend the data contract in the same four files
  (`consolidation/models.py`, `web/src/types/bgc.ts`, `docs/data_dictionary.md`, `web/src/tests/dataIngestion.test.mjs`).
- **Lane W goes one card at a time** because every web card extends `web/src/tests/frontendGuidelines.test.mjs`.
- **Where the lanes meet:** T801 needs T790 (gene-model support) and T792 (GO terms); T802 needs T791 (family names) and T810 (the CAZy families of a gene); T804 needs T793.
  Lane P is short, so it is finished long before lane W reaches T801.
- **Two cards can start today**, with no answer needed: **T794** (web) and **T790** (Python).

## The cards

Effort uses the board's scale: S under a day, M one to three days, L three to seven days.

| Card | What | Effort | Needs |
|---|---|---|---|
| **Lane P, the back-end** | | | |
| [T790](tasks/T790-gene-prediction-support-in-the-dataset.md) | The dataset carries, for each kept gene, the tools that proposed it, its two support counts, its curation and its flags; the evidence-model counts of MetaEuk and miniprot; the weak flag derived for a report written before it. The server builds the dataset in memory at every request, so every kept result gets this at once | S to M | nothing |
| [T791](tasks/T791-family-names-in-the-dataset.md) | BGC Annotate writes the name of every family a summary cites (regulator, TCDB, PANTHER, MEROPS, CAZy class), and a glycosyltransferase records its CAZy family | M | nothing |
| [T792](tasks/T792-go-term-summary-and-over-representation.md) | BGC Annotate counts the genes by GO slim term and tests which terms are over-represented: by cluster class on a genome, in the cluster against the rest of the element on a Starship | M to L | nothing |
| [T810](tasks/T810-cazymes-record-catalytic-family-and-cbm-modules.md) | A CAZyme records its catalytic family as its family and every CAZy family it carries, CBM modules included (the user's decision of 2026-11-18) | S | T791, after T792 |
| [T811](tasks/T811-exports-carry-every-cazy-family-of-a-gene.md) | The exports (gene tables, GFF3, GenBank, the final output) carry every CAZy family of a gene, CBM modules included | S | T810 |
| [T793](tasks/T793-resistance-summary-and-the-release-gate.md) | The dashboard's self-resistance summary follows the release gate (W1 = A) | S | done |
| **Lane W, structure (M1)** | | | |
| [T794](tasks/T794-navigation-controls-become-links.md) | Every control that goes to another place is a link. Nothing looks different | M | nothing |
| [T795](tasks/T795-one-address-for-sample-scope-and-view.md) | One address, `#/s/<sample>/<cluster or all>/<view>`; the sample read from it; one module that says the kind of input; every old address redirected | L | T794 |
| [T796](tasks/T796-the-context-bar.md) | The context bar: sample picker, scope, cluster picker, Prev and Next, the running job | L | T795 |
| [T797](tasks/T797-one-view-menu-by-scope-and-kind.md) | One view menu by scope and kind, with the `More` rule; the header strip and the tab strip go; no page is retired yet | M to L | T796 |
| [T798](tasks/T798-the-cluster-page-body.md) | The cluster page: its heading once, a one-row gene strip with `Show the full track`, the CASSIS card in the BGC Mining view | M | T797 |
| [T799](tasks/T799-sub-views-in-the-address.md) | Sub-views, filters and table pages in the address; one switch component | M | T798 |
| **Lane W, the Starship dashboard (M2)** | | | |
| [T800](tasks/T800-dashboard-foundation.md) | The dashboard's frame, its chart parts, its compound marks and its tallies, with their tests; no page yet | M to L | T795 |
| [T801](tasks/T801-starship-dashboard-first-sections.md) | The Starship dashboard: head, element map, Gene Prediction, Gene Annotation, BGC Prediction | L | T797, T800, T790, T792 |
| [T802](tasks/T802-starship-dashboard-cluster-sections.md) | The Starship dashboard: BGC Annotation, Chemical Structures, Chemical Classification, Bioactivities | L | T801, T791 |
| [T803](tasks/T803-the-starship-genes-view.md) | The Starship's `Genes` view, one table from two | M | T797 |
| **Lane W, the genome dashboard (M3)** | | | |
| [T804](tasks/T804-genome-dashboard-first-sections.md) | The genome dashboard: head, Gene Annotation, BGC Prediction, BGC Annotation | L | T802, T791, T792, T793 |
| [T805](tasks/T805-genome-dashboard-chemistry-sections.md) | The genome dashboard: the three chemistry sections for many compounds | M to L | T804 |
| [T806](tasks/T806-the-clusters-view.md) | The `Clusters` view, one table from four, with three sets of columns | L | T797 |
| [T807](tasks/T807-the-compounds-view.md) | The `Compounds` view of a genome | M | T806 |
| **Lane W, close (M4)** | | | |
| [T808](tasks/T808-retire-the-whole-sample-step-pages.md) | The whole-sample step pages and the components only they used are retired; the old addresses point at the new views | M to L | T801 to T807 |
| [T809](tasks/T809-docs-for-the-new-navigation-and-dashboards.md) | `docs/web_app.md`, the `WB-` rules, the How to Use and About pages, `CLAUDE.md`, the changelog | M | T808 |

Taking the middle of each range, lane P adds up to about 8 days on that scale and lane W to about 56. These are sizes for comparing
cards, not dates: no card has been started, and the scale says nothing about how fast an agent builds one.

## What "done" means for a card

1. **The mock-up is the oracle.** A dashboard card is done when its page shows the titles, the order and the numbers of the approved
   mock-up on the same records. Each card's **Done when** quotes those numbers.
2. **The worked example is in the repository.** `docs/redesign/tools/build_sections.py` computes every tally and draws every chart of
   the two dashboards from the same records; a card names the function to read. It is a reference, not code to import: the app is
   TypeScript and keeps its rule of one reader for each recorded fact.
3. **Tests use real records, cut down.** The snapshots in `docs/redesign/mockups/data/` are real answers of the server. A test takes the
   few records it needs from them and says where they come from. No mock data reaches the running app.
4. **The gates of every card:** the unit tier and `ruff` for Python; `npm --prefix web test` and `npm --prefix web run build` for the web;
   `python scripts/local_ci.py --ref <branch>` before a pull request.
5. **A page is checked in a browser**, built and running, at 1280, 1440 and 1920 px and at 390 and 320 px, in both themes, on a genome
   and on a Starship with and without a cluster. The mock-up tools found two faults only at 768 and 1100 px, so a dashboard card also
   checks those two widths. A card that did not run its page in a browser says so.
6. **Docs in the same pull request**: the guide, the data dictionary, the rules document and `CLAUDE.md`, as the project's rules require.

## Rules of the app that change

These are recorded rules of today's app, most with a test that pins them. A card that changes one rewrites the rule in
`docs/features_and_rules.md` and `CLAUDE.md` and replaces its test; none is dropped quietly.

| Today's rule | Becomes | Card |
|---|---|---|
| A click on a tab leaves the address alone; Prev and Next keep the tab | A click on a view changes the address; Prev and Next keep the view | T795 |
| The header strip lists the step pages and scrolls sideways; its step tabs are compact | No strip: a view menu that never scrolls, with a `More` menu | T797 |
| The cluster page has seven tabs in a fixed order and opens on BGC Mining | The same views, as items of the view menu, each with an address | T797 |
| The BGC Explorer and three step pages each list the clusters | One view `Clusters` with three sets of columns | T806 |
| A sample opens on the BGC Mining page | A sample opens on its dashboard | T801, T804 |
| The web shows no count of resistance candidates while the gate is closed | Unchanged: the dashboard's summary is gated too (W1 = A) | T793, T804 |

What does not change: a failed tool is one line and nothing is said of a tool that was not asked; null is never zero; no page claims
novelty; a page cites a rule by its id and never explains it; one helper reads each recorded fact; no text under 12.33 px; a class or a
role is never told by colour alone; a structure drawing is shown as an image; the landing rules of `utils/openBgc.ts`; the figures export
at their reference frame; the footer's `Source code` link. The web still computes no statistic: the dashboards count records, and the GO
test comes from the pipeline.

## The results on disk

- **After T791 and T792**, a results tree gets its family names and its GO terms when BGC Annotate is run on it again. The run is served
  from the cache of each annotator, so it costs a reading of the kept files, not a search. Each card's Outcome gives the exact command.
  T790 needs nothing: the server derives the gene-model support when it builds the dataset.
- **No Starship result on disk records the virulence axis or the self-resistance track.** The batch of 368 was run before those annotators
  existed. The two panels of the Starship dashboard are built and tested on the parts they share with the genome page; to see them on a
  Starship, one Starship has to be run with the current version and a declared host context.
- **A result with none of the new blocks** draws its dashboard without those panels. Every dashboard card tests this.

## Risks

| Risk | What limits it |
|---|---|
| T795 changes how every page loads its sample | Every old address is in a tested redirect table; the pages themselves do not change in M1 |
| T797 and T808 remove the largest number of pinned tests | The old pages stay until T808; T808 checks the table of section 6.5 row by row before a file goes, and reports where each test went |
| The two lanes edit the same contract files | Lane P is one chain and is merged before lane W reaches T801 |
| A dashboard card grows past one card | The foundation (T800) is separate, and each dashboard is two cards by section; a card that still grows is split, as the board's protocol says |
| The `Compounds` view has no approved mock-up | T807 shows its layout before T808 retires the pages it replaces |
| The numbers of the GO test are provisional | They are one entry of `TOOL_DEFAULTS`, stated in the rule, and the record carries them as applied |

## Not in this plan

- An enrichment of the clusters against the whole genome: BGC Annotate annotates only the genes of the clusters of a genome.
- A table across the samples of a folder (the 368 Starships side by side): the server's list holds only id, organism and strain.
- Another rule for the virulence filter than the recorded grade: that is a rule of the pipeline.
- The items of section 8 of the proposal that no stage carries: a new palette for the classes, type sizes by role.
- A Starship analysed without Gene Prediction: it stays a genome.
