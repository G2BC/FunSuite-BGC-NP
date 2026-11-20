# Redesign proposal: one navigation, two kinds of input, a dashboard for each

Status: **revision 7 of the proposal, with the self-resistance panel redrawn as a summary on 18 November** (both dashboards
after your full check, section 6.18; the genome dashboard on the
*Fusarium* run, section 6.17; the Starship dashboard after your first review, section 6.15). Sections 6.13 to 6.18 are the
later revisions; revision 5 also changed sections 9, 10 and 12 and the last line of section 1, and revision 7 added
decisions 15 to 17 and extended decision 14. The rest is the text of revision 2. Nothing in `web/` was changed. Branch `redesign/proposal`,
13 November 2026. You chose option A of revision 1 and added two points: the viewer serves two kinds of input (a whole
genome, a Starship) that need different things, and option A needs a dashboard for each. This revision keeps the navigation
of option A and rebuilds everything above the cluster around those two points. Sections 1 and 10 are enough to decide; the
rest is the evidence.

Everything shown was measured in a real browser: today's app with real results (one genome with 49 clusters; three of the 368
Starships of the Starbase batch), the proposed design on static mock-ups built from the same records.

## 1. Summary

**Your point, measured.** Today the pages about the whole sample are the same eight for every input. At 1440 px
(`before/first-layer-survey-1440.json.gz`):

- **A Starship fills five of the eight with nothing.** On 344 of the 368 Starships of the batch (93.5 %) no detector called a
  cluster. For such a sample Chemical Structure, Chemical Classification, Bioactivity & Properties, the BGC Explorer and the
  GCF Network together hold three table rows, all about one "BGC" that is the whole sequence, and the BGC Mining page opens
  with the tiles `1` consolidated BGC, `0.0%` agreement and `0 of 1 curated`.
- **What a Starship is about sits elsewhere.** Its captain and components, its genes and how they were predicted are spread
  over the Gene Prediction page (3,677 px), the lower part of the BGC Mining page (5,472 px) and a tab of a cluster page.
- **A genome has empty pages too.** GCF Network says "No Gene Cluster Families" (one genome never has families), Gene
  Prediction holds only its heading, and Bioactivity & Properties lists 49 rows that each say "Not asked". What the genome
  did produce is spread over seven pages that are together 20,744 px tall.
- **Nothing is lost by dropping the empty pages.** I read the whole-sequence BGC of all 344 Starships without a detected
  cluster: none has a curated label above S4, a structure, a class, a MIBiG hit or a classification
  (`mockups/data/starship_whole_sequence_scan.json`).

**What I propose**

1. **The kind of input decides the views.** The kind is what the dataset records (BGC Mining read Gene Prediction's
   output: a Starship; otherwise: a genome). No setting, no second app: one navigation, two sets of views.
2. **Every sample opens on a dashboard.** The genome dashboard opens with all clusters of the genome at one scale and
   summarises detection, reference matches, structures and the genes of the clusters. The Starship dashboard opens with a
   map of the whole element and summarises its machinery, its gene prediction, its genes and, when a detector called one, its
   cluster with the compounds.
3. **The step names exist once: as the views of one cluster.** The eight whole-sample pages go. What they showed is
   summarised on the dashboard; the full tables live in `Clusters` (genome) or in `Genes` and `Gene Prediction`
   (Starship). `GCF Network` and `Compounds` are offered only for a sample that has something to show there.
4. **The path of option A stays:** a sample picker, the scope (`Whole genome` or `Whole Starship`), a cluster picker with
   Prev and Next. A Starship without a detected cluster has no cluster level. Samples of one results folder get Prev and
   Next, because a batch is read one sample after another.
5. **Measured on the mock-ups (1280 px):** both bars are 89 px high (149 px today). The genome dashboard is 1,996 px tall,
   the Starship dashboard 1,375 px (1,760 px with a cluster). No page scrolls sideways and no label of a figure meets another, at any width measured from 320 to 1920 px
   (185 measurements). From 1280 px up no bar, panel or table scrolls sideways either; below 1280 px a wide figure or table
   scrolls inside its panel.

**What this proposal does not settle**

- The mock-ups are static pages. The pickers open; typing does not filter and the keys of section 6.8 are specified, not
  built. Every number on a dashboard is tallied from the real records by the script that builds the page.
- The dashboards were reviewed by an independent design panel (section 7). Nobody has used them yet.
- Three views are described and not drawn: `Compounds`, `GCF Network` (no real sample here has content for them) and the
  Starship's `Gene Prediction`, which is today's page under the new bars.
- Whether a Starship that was analysed without Gene Prediction should count as a Starship (decision 4).

**What I need from you:** five answers and seven defaults to confirm, in section 10, and two more points from the review of
the Starship dashboard (decisions 13 and 14).

## 2. The front-end today

| Topic | Fact |
|---|---|
| Stack | React 18.3, Vite 6, TypeScript 5.7 strict, Tailwind 3.4, `lucide-react` icons, `clsx`, `tailwind-merge`. No router, state, chart or table library. |
| Commands | `npm --prefix web ci`; `npm --prefix web run build` (`tsc && vite build`, output `web/dist`); `npm --prefix web run dev` (port 5173, proxies `/api` to 8080); `npm --prefix web test` (97 `node:test` files). `funsuite view --host 127.0.0.1 --port 8080 --no-browser` serves `web/dist` and the API. |
| Styling | Tailwind utilities with tokens in `web/src/index.css` and `web/tailwind.config.js`: Inter and JetBrains Mono, a type scale with a 12.33 px floor, the `dark-*` surfaces, `focus` = cyan-700 / cyan-400. Dark mode by class. Page column `max-w-7xl` in `App.tsx`, `Navbar.tsx`, `Footer.tsx`. |
| Routing | `location.hash`, hand-written in `web/src/App.tsx`. Routes: `#/`, `#/progress`, `#/pipeline`, `#/help`, `#/rules`, one page per step (`#/bgc-mining` ...), `#/bgcs`, `#/bgcs/<id>?tab=<tab>`, `#/visualizer`, `#/gcf-network`. An unknown route shows Home. |
| Where the viewer lives | Shell: `App.tsx`, `components/layout/Navbar.tsx`, `Footer.tsx`. Whole-sample pages: `pages/DashboardPage.tsx` (BGC Mining), `BgcAnnotatePage.tsx`, `DiscoveryPage.tsx` (three chemistry pages), `ExplorerPage.tsx`, `NetworkPage.tsx`, `GenePredictionPage.tsx`. Cluster page: `pages/VisualizerPage.tsx`, the track `components/visualizer/GenomicTrackCanvas.tsx`, tab bodies under `components/{inspector,annotation,structure,classification,bioactivity}/`. |
| How results reach it | `GET /api/samples` lists the samples (id, organism, strain; not the kind of input); `GET /api/results?sample=<id>` returns one merged dataset into `context/BgcDataContext.tsx` (5.7 MB for the genome and 0.5 MB for a Starship, sent uncompressed: `before/served-dataset-sizes.json`); evidence rows, the final output and exports are fetched later. The open sample is `sessionStorage.funsuite_active_sample`. |
| The kind of input | Not a concept of the front-end today. `readsStepZeroOutput` (`utils/genePrediction.ts:192`) tells whether BGC Mining read Gene Prediction's output; eight other files ask it or `hasGenePrediction`, each for one detail (the word "captain", the item of the header strip, the gene tables). |
| Third-party output | None is embedded as HTML: no iframe, no injected markup (a test forbids both). The only foreign output is the structure drawings (RAIChU, PIKAChU), shown as `<img>` from SVG the server embeds. A redesign can size, frame and invert them for dark mode; it cannot restyle their lines or labels. |

I read "the BGC viewer" as the whole results viewer: everything after a sample is opened, with the cluster page at its centre.

## 3. Before: what was captured

53 captures in [`before/`](before/), named `<nn>-<slug>-<width>.png`. Scenes 01 to 11 (the menus) exist at 1280, 1440 and
1920 px; scenes 12 to 16 and 20 to 27 (the pages about the whole sample) at 1440 px. The measurements behind them are in
`before/measurements.json.gz`, `before/width-sweep.json.gz`, the two `before/dom-survey-*.json.gz` files,
`before/tab-stops-cluster-page-1440.json.gz` and `before/first-layer-survey-1440.json.gz`.

### 3.1 The menus

| Scene | Shows | Measured (the same at all three widths) |
|---|---|---|
| 01, 02 | Header strip, genome sample, at rest and scrolled to its end | 9 items, 1,321 px in 1,214 px: `GCF Network` cut at rest; `Home` hidden when scrolled |
| 03, 04 | Header strip, Starship sample | 10 items, 1,479 px in 1,214 px: `BGC Explorer` cut, two items hidden; on a cluster page the strip scrolls itself and hides `Home` |
| 05 | Cluster page as it opens | Tab strip at 1,201 px; nothing of it in the first 800 px |
| 06, 07 | Cluster tabs under the header strip, at rest and scrolled to the end | 7 tabs, 1,852 px in 1,216 px: 4 visible, 1 cut, 2 hidden |
| 08, 09 | Chemical Structure and Synteny tabs of a curated cluster | Three menus stacked: header strip, cluster tabs, `Show` or `Compare with` |
| 10 | Footer | The step names a third time |
| 11 | Whole cluster page | 1,890 px high for a cluster with four tool predictions |

The two step menus, stacked (1440 px; the lower strip is cut in the middle of its fifth label):

![Cluster tabs under the header strip, 1440 px](before/06-cluster-tabs-under-header-strip-1440.png)

Three menus on a curated cluster, and the header strip has scrolled itself so that `Home` is gone (1440 px):

![Three stacked menus on the Chemical Structure tab](before/08-cluster-structure-three-menus-1440.png)

### 3.2 The pages about the whole sample, by kind of input

Each cell is one page of today's header strip at 1440 px: its height, and what its content is. The Starship without a cluster
is `SSB000683.1` (81,686 bp, 58 genes), the one with a cluster `SSB001884.1`.

| Page today | Genome, 49 clusters | Starship, no cluster detected (344 of 368) | Starship, one cluster |
|---|---|---|---|
| Gene Prediction | 900 px: the heading and one note (the step did not run). The strip does not offer the page | 3,677 px: the run, three tables (12, 2 and 7 rows), the files | 3,037 px |
| BGC Mining | 3,440 px: four tiles, three figures, a table of 7 clusters | 5,472 px: the tiles read `1` consolidated BGC, `0.0%`, `0 of 1 curated`; then the track of the sequence and a gene table whose rows each repeat "Whole sequence, no detector called it" | 5,765 px |
| BGC Annotate | 6,935 px: one table, 49 rows | 1,794 px: a table of one row, then the table of the 58 genes | 1,777 px |
| Chemical Structure | 1,239 px: the funnel and the status; no table, no structure | 900 px: 334 characters of text | 1,219 px: three figures |
| Chemical Classification | 2,555 px: 49 rows | 900 px: one row | 900 px: one row |
| Bioactivity & Properties | 2,555 px: `0 of 49 Profiled`; 49 rows that each say "Not asked" | 900 px: one row | 1,148 px: three rows |
| BGC Explorer | 3,120 px: 15 of 49 rows a page | 900 px: one row | 900 px: one row |
| GCF Network | 900 px: "No Gene Cluster Families" | 900 px: the same statement | 900 px: the same statement |

The BGC Mining page of a Starship on which no detector called a cluster. The tiles count the whole sequence as a BGC, and
every row of the gene table repeats the same words:

![BGC Mining page of a Starship with no cluster, 1440 px](before/21-bgc-mining-page-starship-no-cluster-1440.png)

Bioactivity & Properties of the genome: a full page whose 49 rows say that nothing was asked:

![Bioactivity & Properties page of the genome, 1440 px](before/25-bioactivity-properties-page-genome-1440.png)

The batch, from the 368 Starship summaries (`mockups/data/starship_batch.json`): elements of 7,676 to 697,938 bp (median
84,347); 3 to 390 kept genes (median 46); no cluster detected on 344, one on 22, two on 2; one captain on 288 elements, two
on 66, three to six on 11, none on 3.

## 4. Navigation inventory

### 4.1 The hierarchy as it is built

| Level | Today's control | Kept where |
|---|---|---|
| Sample (genome or Starship) | The Completed runs list on the Home page, only | Browser session; not in the address |
| View of the sample | Header strip items: the step pages, BGC Explorer, GCF Network | Address |
| Cluster | A row, card, figure point or button on the pages of the sample, Prev / Next, the track's arrow keys, the strip's `BGC Visualizer` | Address (`#/bgcs/<id>`) |
| View of the cluster | The tab strip in the middle of the cluster page | Component state; in the address only when a link names `?tab=` |
| Sub-view | `Show`, `Compare with`, `Colour by`, `Genes shown`, the open gene | Component state |

### 4.2 Every menu

Generated by [`tools/build_inventory.py`](tools/build_inventory.py): the line numbers are looked up in the source, and the script
stops if a label is no longer there. The items are the labels as rendered (checked against the DOM of every page and of every
tab of three clusters, `before/dom-survey-*.json.gz`). The Gene Prediction item of the header strip is written with code marks around
its number, because a repository test forbids that number in prose under `docs/`; on screen it reads as one plain label.

<!-- inventory:start -->
| # | Menu | Items, in order | Component (file: lines) | Level it controls, and where the choice is kept | Overflows? | Rendered again at |
|---|---|---|---|---|---|---|
| 1 | Brand button | FunSuite-BGC-NP (opens Home) | Navbar (`web/src/components/layout/Navbar.tsx`: 159) | Application. Address `#/`. | No. | Header strip item Home (row 3) opens the same page. |
| 2 | Header buttons, right | Executing Steps → (only while a job runs) \| About FunSuite-BGC-NP \| How to Use \| theme toggle (Switch to Dark Mode / Switch to Light Mode) | Navbar (`web/src/components/layout/Navbar.tsx`: 178-233) | Application. Addresses `#/progress`, `#/pipeline`, `#/help`; theme in localStorage. | No. | Below 768 px the two page links move into the header strip as its last two tabs (same file, `infoItems`). |
| 3 | Header strip `Main Pipeline Navigation` | Home \| [`Step 0`: Gene Prediction, only for a dataset that has it] \| Step 1: BGC Mining \| Step 2: BGC Annotate \| Step 3: Chemical Structure \| Step 4: Chemical Classification \| Step 5: Bioactivity & Properties \| BGC Explorer \| BGC Visualizer \| GCF Network. Everything after Home appears only once a sample is loaded. | Navbar (`web/src/components/layout/Navbar.tsx`: 245-267) | Three levels in one bar: application (Home), views of the sample (the steps, BGC Explorer, GCF Network) and the open cluster (BGC Visualizer). Address `#/bgc-mining` and so on; current item marked with `aria-current="page"`. | **At every width.** Content 1,321 px (9 items) or 1,479 px (10 items, with the Gene Prediction item) in a box that is 1,214 px from 1280 px up, because header and page are capped by `max-w-7xl`. Measured the same at 1280, 1366, 1440, 1536, 1680, 1920 and 2560 px. Uncapped it would need a 1,387 px (1,545 px) window. | The five step labels are also the first five cluster tabs (row 26), the footer text (row 4), the options of the About page's stage filter (row 6) and headings on the step pages. `BGC Explorer` is also the breadcrumb and Back button of the cluster page (row 23). |
| 4 | Footer step list (text, not a control) | 5 steps • BGC Mining · BGC Annotate · Chemical Structure · Chemical Classification · Bioactivity & Properties • opt-in: Gene Prediction; link Source code | Footer (`web/src/components/layout/Footer.tsx`: 40-51) | None (text). The link opens the source repository. | No (wraps). | Third appearance of the step names on every page (rows 3 and 26). |
| 5 | Completed runs (Home page): choosing the sample | One button per sample, `Load completed run for sample <name> from <folder>` (369 on this machine: 1 genome, 368 Starships); Open a results folder (path field, Open); Remove the folder <path> from the list | HomePage, RunRow, ResultsFolders (`web/src/components/common/RunRow.tsx`: 18) | Sample. Kept in sessionStorage (`funsuite_active_sample`); **not in the address**, so a copied address opens whatever sample the other browser last had, or none. | No (the list scrolls vertically inside its box). | The only place a sample can be chosen. No other page shows a control for it. |
| 6 | About page: stage filter and search | Select `Filter tools by pipeline stage`: All Stages (69 Tools) \| `Step 0`: Gene Prediction \| Step 1: BGC Mining \| Step 2: BGC Annotate \| Step 3: Chemical Structure \| Step 4: Chemical Classification \| Step 5: Bioactivity & Properties; search field Search tools, methods... | AboutPage (`web/src/pages/AboutPage.tsx`: 1439) | Filter of one table. Component state. | No. | Step labels again (rows 3, 26). |
| 7 | How to Use page: accordion | 1. Start a job from the Home page \| 2. Open results you already have \| 3. Follow a job on the Progress page \| 4. The result pages \| 5. One BGC: the track and seven tabs \| 6. Exports and the final output \| 7. Keyboard and display | HelpPage (`web/src/pages/HelpPage.tsx`: 397) | Section of the page. Component state. | No. | No. |
| 8 | Rules page: contents | Links to each section and rule of the features-and-rules document (`#/rules?section=<slug>`, `#/rules?rule=<ID>`) | RulesDocumentView (`web/src/components/rules/RulesDocumentView.tsx`: 67-73) | Section of the document. In the address. | No. | Rule links (`Rule BA-11` and others) on the cluster tabs point here. |
| 9 | BGC Mining page: class filter | One button per class, `Filter by class <class>: <n> clusters` (Terpene 19, PKS 14, Other 6, NRPS 6, RiPP 2, Hybrid PKS-NRPS 1, Isocyanide 1 in the genome sample) | ClassDistribution (`web/src/components/dashboard/ClassDistribution.tsx`: 155) | Filter, but it also changes page: it sets the shared class filter and opens the BGC Explorer. | No. | The class filter exists three times: here, the Explorer select (row 20), the GCF Network select (row 22). |
| 10 | BGC Mining page: candidate clusters | `View candidate cluster <id>` on each row of High-Priority Candidate Clusters | TopHitsTable (`web/src/components/dashboard/TopHitsTable.tsx`: 130) | Cluster. Opens `#/bgcs/<id>`. | The table scrolls sideways by 72 px (measured at 1440 px; its box is the same 1,214 px from 1280 px up). | Every other control that opens a cluster (rows 12, 13, 14, 18, 19, 22, 24, 25), and the track's arrow keys (row 28). |
| 11 | BGC Mining page: BGC Annotate card | Open BGC Annotate | BgcAnnotateCard (`web/src/components/dashboard/BgcAnnotateCard.tsx`: 41) | View of the sample. Opens `#/bgc-annotate`. | No. | Same destination as the header strip's Step 2: BGC Annotate. |
| 12 | BGC Mining page: genes of the sequence (Gene Prediction datasets) | Search locus tag or BGC id; `Open <id> on its BGC page`; pager `Pages of genes` (Previous page of genes, Next page of genes); Zoom out, Zoom in, Fit the whole sequence | SequenceGenesSection (`web/src/components/dashboard/SequenceGenesSection.tsx`: 171) | Cluster (the row link) and paging of one table. Component state. | No. | Every other control that opens a cluster (rows 10, 13, 14, 18, 19, 22, 24, 25), and the track's arrow keys (row 28). |
| 13 | BGC Annotate page: cluster table | `Open <id> on its BGC Annotate tab` (49 rows in the genome sample) | BgcAnnotateTable (`web/src/components/annotation/BgcAnnotateTable.tsx`: 77) | Cluster and cluster view. Opens `#/bgcs/<id>?tab=annotate`. | The table scrolls sideways by 156 px (measured at 1440 px; its box is the same 1,214 px from 1280 px up). | Every other control that opens a cluster (rows 10, 12, 14, 18, 19, 22, 24, 25), and the track's arrow keys (row 28). |
| 14 | BGC Annotate page: `Genes shown` (Gene Prediction datasets) | All genes (<n>) \| Outside every BGC (<n>); per gene `Evidence of <locus tag>`; `Open <id> on its BGC Annotate tab` | AllGenesSection (`web/src/components/annotation/AllGenesSection.tsx`: 98) | Sub-view of the page. Component state, lost on reload. | No (wraps). | The gene table and its Evidence buttons are the same component as on the cluster's BGC Annotate tab (row 30). It is one of the controls that open a cluster (the others: rows 10, 12, 13, 18, 19, 22, 24, 25; and the track's arrow keys, row 28). |
| 15 | BGC Annotate page: files | Show the <n> GenBank files (disclosure), download links | AnnotationExports (`web/src/components/common/AnnotationExports.tsx`: 57) | Disclosure. Component state. | No. | The same strip is on the cluster's BGC Annotate tab. |
| 16 | Chemical Structure page: route filter | `Filter by <route>: <n> clusters (<p>%)`: Partial, Homology analog, Class only, Needs review, Skipped (and Assembled when a cluster has it) | TractabilityFunnel (`web/src/components/discovery/TractabilityFunnel.tsx`: 263) | Filter of the page's gallery. Component state. | No (wraps). | No. |
| 17 | Three chemistry pages share one component | `#/chemical-structure`, `#/chemical-classification`, `#/bioactivity-properties` (and `#/discovery`) all render DiscoveryPage with another `stageFocus` | DiscoveryPage (`web/src/pages/DiscoveryPage.tsx`: 36) | View of the sample. In the address. | No. | Three header strip items for one page component. |
| 18 | Chemistry pages: open a cluster | `Inspect <id>` (tables, 49 rows), `Inspect cluster <id>`, `Inspect molecule for cluster <id>` (a whole gallery card, built as a `role="button"` element), and each point of the chemical-space scatter (a button-like SVG shape named `BGC <id>: MW <n> Da, QED <n>, ...`) | DiscoveryPage, MoleculeGallery, ClustersWithoutStructure (`web/src/pages/DiscoveryPage.tsx`: 345) | Cluster. Opens `#/bgcs/<id>`. | No. | Every other control that opens a cluster (rows 10, 12, 13, 14, 19, 22, 24, 25), and the track's arrow keys (row 28). |
| 19 | BGC Explorer: table | On each row: the row itself, a focusable control named `Inspect BGC <id>, <class>` (Enter or Space), then `Export <id> JSON` and `Inspect <id>` (three tab stops a row); pager Previous page \| Next page (15 rows a page) | BgcDataGrid (`web/src/components/explorer/BgcDataGrid.tsx`: 92-249) | Cluster. The page of the table is component state. | The table scrolls sideways by up to 247 px at 1280, 1440 and 1920 px alike. It depends on the rows shown: 247, 32, 240 and 0 px on the four table pages of the genome sample. | Every other control that opens a cluster (rows 10, 12, 13, 14, 18, 22, 24, 25), and the track's arrow keys (row 28). |
| 20 | BGC Explorer: filters | Search BGC, gene, product, GCF \| Filter by genomic scaffold (All Scaffolds (38) + 38) \| Filter by biosynthetic class (All Biosynthetic Classes + 7) \| Filter by consensus tier (All Consensus Tiers, multi_evidence (35), single_evidence (14)) \| Filter by curated match label \| Filter by curated match source \| Filter by structure basis \| slider Min MIBiG hit score (named `Minimum MIBiG hit score percentage`) | FacetedFilters (`web/src/components/explorer/FacetedFilters.tsx`: 100-187) | Filters of the cluster table. Shared through BgcDataContext; not in the address, lost on reload. | No (grid). | Class filter also in rows 9 and 22. |
| 21 | Cluster page with no cluster selected | Return to BGC Explorer | VisualizerPage (`web/src/pages/VisualizerPage.tsx`: 107) | Back to the cluster list. | No. | Same destination as rows 3 and 23. |
| 22 | GCF Network page | Search BGC or GCF (with Clear search); select Filter by biosynthetic class; layout switch Orbits \| Grid (named `Orbits: concentric orbit layout`, `Grid matrix layout`); node buttons with a details drawer whose button `Inspect BGC in Visualizer` opens the cluster; Explore BGCs in Table View → (when the sample has no family) | GcfNetworkGraph (`web/src/components/network/GcfNetworkGraph.tsx`: 1139-1418) | Filter and selection inside one figure (component state), and a cluster (the drawer's button opens `#/bgcs/<id>`). | No. | Class filter (rows 9, 20); a fourth way to reach the BGC Explorer. It is one of the controls that open a cluster (the others: rows 10, 12, 13, 14, 18, 19, 24, 25; and the track's arrow keys, row 28). |
| 23 | Cluster page: breadcrumb and Back | Back button (named Back to BGC Explorer); beside it, as plain text and not as controls: BGC Explorer / <cluster id> and Cluster <i> of <n> in <sample id> | VisualizerPage (`web/src/pages/VisualizerPage.tsx`: 202-215) | Cluster (shows it, leaves it). The only place the sample id is printed on this page; it scrolls away with the page. | No (wraps). | The cluster id and class are printed again in the track card's heading; `BGC Explorer` is also a header strip item (row 3), which opens the page the Back button opens. |
| 24 | Cluster page: Prev / Next | Prev BGC \| Next BGC | VisualizerPage (`web/src/pages/VisualizerPage.tsx`: 228-238) | Cluster. Opens `#/bgcs/<id>` with no tab in the address; the open tab is kept in component state. | No. | The track's Left and Right keys do the same (row 28). No control lists the clusters or jumps to one by name. It is one of the controls that open a cluster (the others: rows 10, 12, 13, 14, 18, 19, 22, 25; and the track's arrow keys, row 28). |
| 25 | Header strip item BGC Visualizer | BGC Visualizer | Navbar (`web/src/components/layout/Navbar.tsx`: 86) | Cluster: opens the cluster that is selected in memory (the first one after a sample loads). | In view on the genome sample (9 items); cut or hidden by the strip's overflow in a dataset with the Gene Prediction item (10 items, row 3). | Its destination is the cluster page itself, which has no other entry in the strip. It is one of the controls that open a cluster (the others: rows 10, 12, 13, 14, 18, 19, 22, 24; and the track's arrow keys, row 28). |
| 26 | Cluster tabs `BGC inspection tabs` | Step 1: BGC Mining <count of tool predictions> \| Step 2: BGC Annotate <count of genes> \| Step 3: Chemical Structure <count of A domains, when above 0> \| Step 4: Chemical Classification \| Step 5: Bioactivity & Properties \| Starship Machinery \| MIBiG & FunBGCs Synteny | VisualizerPage (`web/src/pages/VisualizerPage.tsx`: 262-285) | View of the cluster. Component state: clicking a tab does **not** change the address; `?tab=` is read only when a link names it. `role="tab"` buttons without tab panels or arrow keys. | **At every width.** Content 1,810 to 1,852 px in a 1,216 px box (three clusters surveyed): the fifth tab is cut and the last two are off-screen. The strip starts 1,106 to 1,201 px down the page, below the organism panel, the breadcrumb, the track card and the CASSIS card. | Its first five labels are the header strip's step items (row 3), stacked right under them once the page is scrolled to the tabs. |
| 27 | Track card: zoom and export | Zoom in genomic track \| Zoom out genomic track \| Reset zoom on genomic track \| Export (PNG, SVG) | GenomicTrackCanvas (`web/src/components/visualizer/GenomicTrackCanvas.tsx`: 1626-1644) | Figure control. Component state. | No. | Export buttons also sit on the synteny figure and three dashboard figures. |
| 28 | Track card: mini-map and keys | Mini-Map (Click to navigate viewport); Shortcuts: Drag pan \| + / - Zoom \| 0 Reset \| ← / → Prev / next BGC \| On a gene: ← / → move, Enter select | MiniMap, GenomicTrackCanvas (`web/src/components/visualizer/MiniMap.tsx`: 53) | Figure control; the arrow keys also change the cluster. | No. | Second control for Prev / Next (row 24). |
| 29 | Track card: `Colour the genes by` | Role \| BGC Mining tools only | GenomicTrackCanvas (`web/src/components/visualizer/GenomicTrackCanvas.tsx`: 1774) | Figure control. Component state, lost on reload. | No (283 px, wraps). | No. |
| 30 | BGC Annotate tab: genes | Search locus tag, gene name, product; per gene `Evidence of <locus tag>` (opens one drawer under the table); groups of BGC-level rows `<annotator> · <feature type>(<n> rows)` | GeneRoleTable, BgcEvidenceRows (`web/src/components/annotation/GeneRoleTable.tsx`: 184-255) | Sub-view of a tab (which gene is open). Component state; a gene clicked on the track switches the page to this tab. | The gene table scrolls sideways by 84 px. | Same table on the BGC Annotate page of a Gene Prediction dataset (row 14). |
| 31 | CASSIS card | CASSIS boundaries: <n> prediction(s) for <m> anchor gene(s) (disclosure) | CassisBoundariesCard (`web/src/components/inspector/CassisBoundariesCard.tsx`: 74) | Disclosure above the tabs. Component state. | No. | No. |
| 32 | Chemical Structure tab: `Chemistry shown` | Show: Curated compounds (<n>) \| Predicted (superseded) | CuratedChemistryPanel (`web/src/components/structure/CuratedChemistryPanel.tsx`: 168) | Sub-view of a tab. Component state, lost on reload and on changing cluster. Third menu in the stack (rows 3, 26, this). | No (wraps). | No. |
| 33 | Chemical Structure tab: disclosures and dialog | All <n> recorded reasons \| Details of <locus tag> \| <n> Alts \| Fullscreen (modal dialog) \| link to the Synteny tab (`#/bgcs/<id>?tab=synteny`) | CoreRouteTable, CatalyticDomainTable, ChemicalStructureViewer, AnalogHitBlock (`web/src/components/structure/AnalogHitBlock.tsx`: 29) | Disclosures (component state) and one link to another tab (in the address). | No. | No. |
| 34 | Bioactivity & Properties tab | Six disclosures: Absorption (8) \| Distribution (5) \| Metabolism (13) \| Excretion (3) \| Toxicity (35) \| General Properties (9); link to the Chemical Structure tab | DeepPkProfileCard, CompoundPropertiesTable (`web/src/components/bioactivity/DeepPkProfileCard.tsx`: 62) | Disclosures, open by default. Browser state. | No. | No. |
| 35 | Synteny tab: `Reference of the synteny figure` | Compare with: MIBiG (KnownClusterBlast) \| MIBiG entries \| FunBGCs (only the sources the cluster has); a select of entries when a source has several; Export | SyntenySourceSwitch, EntryChooser (`web/src/components/inspector/SyntenySourceParts.tsx`: 32-83) | Sub-view of a tab. Component state, lost on reload and on changing cluster. | No (wraps). | No. |
| 36 | Starship Machinery tab: gene buttons | A gene's locus tag as a button: selects the gene and switches the page to the BGC Annotate tab | StarshipMachineryTab (`web/src/components/inspector/StarshipMachineryTab.tsx`: 73) | Cluster view (moves the person to another tab). Component state. | No. | The track's gene arrows do the same. |
<!-- inventory:end -->

Not reached by the datasets, so listed from the code only: the `Alts` toggles of the A-domain table and the Fullscreen dialog
(row 33), the GCF network with families (row 22: its layout switch and the drawer's button), the running-job item (row 2).

### 4.3 Menus that exist more than once

| What repeats | Where | Nested? |
|---|---|---|
| The five step labels | Header strip (pages of the sample), cluster tabs (views of the cluster), footer text, About page filter, page headings | **Yes**: on a cluster page the two menus are on screen together, the same words opening different things |
| Opening a cluster | Twelve ways: `Inspect <id>` (Explorer button, two chemistry tables), the Explorer's whole row `Inspect BGC <id>, <class>`, `View candidate cluster <id>`, `Open <id> on its BGC Annotate tab`, `Open <id> on its BGC page`, `Inspect cluster <id>`, `Inspect molecule for cluster <id>` (a whole gallery card), a point of the chemical-space scatter, `Inspect BGC in Visualizer` (GCF drawer), `BGC Visualizer`, Prev / Next, the track's arrow keys | Eleven wordings and a key pair for one action. Each is a button, a clickable row, card or shape; none is a link. The only links to a cluster address are two links between tabs of the same cluster |
| Going to the cluster list | Strip item `BGC Explorer`, Back button, `Return to BGC Explorer`, `Explore BGCs in Table View →`; the breadcrumb prints `BGC Explorer` once more, as plain text | The Back button sits one line under the strip item |
| Class filter | Dashboard buttons, Explorer select, GCF Network select | The dashboard's buttons also change page |
| Prev / Next cluster | Two buttons, and the Left and Right keys of the track | Same page |
| Cluster id and class | Breadcrumb, track card heading, tab bodies | Same page |
| One table of the clusters, drawn four times with other columns | BGC Explorer, BGC Annotate page, Chemical Classification page, Bioactivity & Properties page (49 rows each for the genome) | Four pages of the header strip |
| The genes of a Starship | The gene table of the BGC Mining page and the gene table of the BGC Annotate page (58 rows each for `SSB000683.1`, with other columns) | Two pages of the header strip |

## 5. Alternatives

Revision 1 compared three ways to fix the menus. **You chose A.** B and C stay here for the record; neither changes what
section 6 says about the two kinds of input, and the dashboards would be the same pages in all three.

| | A: one context bar, one view menu (chosen) | B: the same model, view menu in a side rail | C: keep two menus, rename the lower one |
|---|---|---|---|
| Menus that remain | One | One | Two, with different words |
| Width left for data at 1280 px, inside the side padding | 1,232 px | 984 px | 1,216 px |
| Sticky height | 89 px | 0 px | about 198 px |
| Needs a `More` rule | Yes | No | Yes |
| Risk | Medium to high: two central files rewritten | High: every page's layout | Medium |

The runner-up, option B, at 1440 px:

![Option B, side rail](mockups/screenshots/b1-side-rail-cluster-bgc-mining-1440.png)

## 6. The design: option A with two kinds of input

Static mock-ups are in [`mockups/`](mockups/): plain HTML and one CSS file, no script. [`tools/build_mockups.py`](tools/build_mockups.py)
and [`tools/build_dashboards.py`](tools/build_dashboards.py) build them from snapshots of the real records (`mockups/data/`):
real ids, classes, coordinates, genes, roles, tool predictions, curated compounds, Starship components, the 369 real sample
names, and the fields and words of the app's own tables, read from the DOM of the running app
(`tools/scrape_explorer.js`, `tools/scrape_tables.js`). Every word for a class, role, level, label, route or state is the
app's own; every count is a tally of those records. The pickers, the `Files` menu and the `More` menu are `<details>`
elements, so they open in a browser. [`tools/capture_all_mockups.py`](tools/capture_all_mockups.py) builds, measures and
photographs the pages; the 95 screenshots and the 185 measurements are in [`mockups/screenshots/`](mockups/screenshots/).

| Page | Shows | Captured at |
|---|---|---|
| `d1` | **The genome dashboard** | 1280, 1440, 1920; 1024 and 390 |
| `d7` | The genome dashboard with the compact opening figure (the alternative of decision 3) | 1280, 1920 |
| `d2` | **The Starship dashboard**, no cluster detected (the case of 344 of 368) | 1280, 1440, 1920; 1024 and 390 |
| `d3` | The Starship dashboard, one cluster that matches a curated reference | 1280, 1440, 1920; 1024 and 390 |
| `d4` | The Starship dashboard of the longest element of the batch (697,938 bp, 365 genes, 12 components) | 1280, 1920 |
| `d5`, `d6` | Both dashboards in the dark theme | 1440 |
| `a7` | Whole Starship, view `Genes`: every gene in one table | 1280, 1920 |
| `a3` | Whole genome, view `Clusters`: the fields of the app's cluster table in a denser layout, with the column switch | 1280, 1440, 1920; 1024 and 390 |
| `a1`, `a6` | A cluster of the genome, view BGC Mining; the same in the dark theme | 1280, 1440, 1920; `a1` also 1024 and 390 |
| `a4` | A cluster of a Starship, view Chemical Structure with the sub-view switch | 1280, 1440, 1920 |
| `a2`, `a5` | The cluster picker open (49 clusters); the sample picker open (369 samples) | 1280, 1440, 1920 |
| `a8` | A narrow window: the `More` menu open | 1100, 1024 |
| `a9`, `a10` | **Stress test with derived data, marked on the page**: a 69-character sample id, cluster ids of 45 to 48 characters, 392 clusters, a job running | 1280, 1440 |
| `a11` | A page of the application (About), reached from a cluster | 1280 |
| `b1` | The runner-up of revision 1, option B | 1280, 1440, 1920 |

### 6.1 Two kinds of input

| | Genome | Starship |
|---|---|---|
| What decides it | The dataset: BGC Mining read the input file itself | The dataset: BGC Mining read Gene Prediction's output (`metadata.input_from_step`, the test the app already uses for the word "captain") |
| What the sample is | Many scaffolds, tens of clusters; the clusters are the subject | One sequence, usually without a cluster; the element is the subject: its captain and components, its genes |
| A sample opens on | The genome dashboard | The Starship dashboard |
| Views of the whole sample | `Dashboard`, `Clusters`; `Compounds` and `GCF Network` only for a sample that has them | `Dashboard`, `Genes`, `Gene Prediction` |
| Cluster level | Always: the cluster picker, Prev and Next | Only when a detector called a cluster (24 of 368). The whole-sequence BGC is not a detection and is never offered as a cluster |
| Views of one cluster | The five steps, `Starship Machinery`, `MIBiG & FunBGCs Synteny` | The five steps, `MIBiG & FunBGCs Synteny`. The machinery belongs to the element and is on the dashboard |
| Words | Candidate captain | Captain (the rule the app already follows) |

One front-end module answers "which kind is this sample", and every view asks it. No view asks the dataset itself, and no
setting lets a person override it. The list of samples does not say the kind (the server's list holds id, organism and
strain), so every sample is opened on `…/all/dashboard`, which both kinds have.

A view exists only for a sample that has something to show there, and the rule is read from the dataset, never from the
kind alone:

| View | Offered when |
|---|---|
| `Compounds` (genome) | Some cluster holds a predicted structure or a curated compound. The genome here has none, so its menu shows two items |
| `GCF Network` (genome) | The report holds gene cluster families. One genome never does: it reports MIBiG reference families, which are a line of the dashboard and a column of `Clusters` |
| `Gene Prediction` | The dataset holds a Gene Prediction summary (every Starship) |
| The cluster picker of a Starship | A detector called a cluster |
| The cluster views | The seven (six) are always listed, so the menu does not change between clusters. A view with nothing recorded for this cluster says so in one line, as today |

### 6.2 One control per level

| Level | Control | In the address |
|---|---|---|
| Sample | Sample picker: a button that opens a filterable list of links. For a sample of a results folder with several samples, Prev and Next beside it | `#/s/<sample>/…` |
| Scope | `Whole genome` or `Whole Starship`: from a cluster a link back to the dashboard, in the whole sample the current level of the path (plain text) | `…/all/…` |
| Cluster | The cluster picker, a button that opens a filterable list of links; Prev and Next, links | `…/<cluster id>/…` |
| View | The view menu, links | `…/dashboard`, `…/clusters`, `…/genes`, `…/bgc-mining`, `…/synteny` … |
| Sub-view | One switch style inside the page, links | `?columns=annotation`, `?show=predicted`, `?ref=funbgcs`, `?genes=outside`, `?gene=<locus tag>` |

Every choice is a link, so Ctrl or Cmd click opens it in a second browser tab. That is how two clusters, or two Starships,
are compared side by side.

Rules that keep it predictable:

| Action | Result |
|---|---|
| Open a sample (picker, Home, Prev, Next) | Its dashboard. A cluster and a cluster view are never carried over to another sample |
| Choose a cluster (picker, Prev, Next) | From a cluster: the same view of the other cluster. From the whole sample: its BGC Mining view |
| Follow a cluster link on a dashboard or in a table | The view that link names: BGC Mining from the opening figure, `MIBiG & FunBGCs Synteny` from the table of references, `Starship Machinery` from the table of candidate captains, Chemical Structure from a compound |
| `Whole genome` or `Whole Starship`, from a cluster | The dashboard |
| Choose a view | That view in the current scope |
| A view, a cluster or a sample | A new entry in the browser history, so Back returns to the previous place |
| A sub-view switch, a filter, a table page, the gene shown | Only the query changes, the entry in the browser history is replaced and the page does not move |
| What a change of cluster keeps | The view. `show`, `ref` and `gene` name things of one cluster and are dropped |
| Prev at the first, Next at the last (cluster or sample) | The control stays in its place and in the keyboard order, drawn dashed, named `No previous cluster`. No wrap-around |
| A sample with one cluster | No Prev and Next for clusters. The picker remains |
| A Starship with no detected cluster | The path ends at `Whole Starship`. No picker that would open an empty list |
| An unknown cluster, or a view this scope, kind or sample does not have | The dashboard opens and one line at the top says what the address asked for. Never a silent change of page |
| Where the window lands | A view chosen from the menu or a link of a dashboard or table: the top. Another cluster by the picker, Prev or Next: where it was, so the same part of two clusters can be compared. A sub-view switch: where it was. These are the landing rules the app has today |

The page title follows the location: `<cluster id, Whole genome or Whole Starship> · <view> · <sample id> · FunSuite-BGC-NP`.
Every page has one top heading: the organism and strain on a genome dashboard, the element's id on a Starship dashboard, the
cluster id in a cluster view, the view's name elsewhere.

### 6.3 The genome dashboard

At 1280 px the page is 1,996 px tall (1,914 px at 1440 px, 1,873 px at 1920 px).

![The genome dashboard at 1280 px](mockups/screenshots/d1-genome-dashboard-1280.png)

It opens with the thing itself: **every cluster of the genome as a small gene map at one scale**, a row for each class. The
row's own words carry the class and its count. A gene's colour is its role; a scaffold-biosynthesis gene is also taller and
a gene of unknown role is an outline, so the role does not rest on colour. Under each map are the cluster's short id, a mark
for its tier (filled: two or more detector types; ring: one) and its curated label where it has one of S1 to S3. Each map
is a link to its cluster, so the figure is also the index of the genome. Above the maps, three thin bars answer the first
three questions with their numbers as text: how solid (consensus tier), how known (curated reference match), how much
chemistry (structure of record).

| Section | Answers | From (step) | Drawn when |
|---|---|---|---|
| Heading | Which sample, when; the `Files` menu with the final output | The dataset; the final output's manifest | Always |
| Alert line | Which step ended degraded or failed, and which tools lack a result (here: Chemical Structure, two tools). It opens today's status panel with the recorded reasons | The step status | Only for a degraded or failed step. A completed step says nothing |
| Opening figure | What the clusters are, class by class; the three headline bars | BGC Mining, BGC Annotate, Chemical Structure | At least one cluster. With none, today's notice for a sample without BGCs |
| Detection | Which detectors agree (the eight combinations, ranked), how many clusters each called, detector types behind the tier, clusters at a contig edge, split parts, empty cores | BGC Mining | A detector called a cluster |
| Candidate captains | The starfish calls, each with the nearest cluster on its contig, the distance, the side and the orientation | BGC Mining | starfish found one |
| Reference matches | Clusters by curated label; the reference family fact of BiG-SCAPE; the clusters with a label of S1 to S3 or a chosen analogue, each with its reference and one-to-one similarity | BGC Annotate | BGC Annotate recorded a label, or BiG-SCAPE compared references |
| Structures | Clusters by structure route; structures of record by basis; clusters with an antiSMASH core structure or a named similar cluster | Chemical Structure | A route is recorded |
| Genes of the clusters | The 514 genes by role and by evidence level; the virulence axis | BGC Annotate | BGC Annotate holds summaries |

Each section is headed by a plain title and names the step it summarises with the step's number badge, so the pipeline
stays visible without a second menu. Where a figure rests on a rule the heading links the rule by its id (`Rule BM-9`), as
the app does; no rule is explained on the page. Each section ends with one link to the full table (`All clusters with
their tier`, `… with their reference`, `… with their chemistry`, `… with their annotation`).

What the dashboard never does, by the project's own rules: it claims no novelty (a cluster is "No reference match", and
only where the search ran); it prints no zero for a question nobody asked (a count is drawn from what the run recorded,
and a tool that did not run has no line); it explains no rule; it lists only tools that failed.

**The alternative opening figure (decision 3).** One mark for each cluster in a row for each class, so a row's length is
its count; the tier is the mark's shape; the three headline bars stand beside the rows. The figure is 324 px tall instead
of 760 px, and the first section starts 557 px from the top instead of 994 px, so the sections reach the first screen.
It shows no gene content.

![The genome dashboard with the compact opening figure, 1280 px](mockups/screenshots/d7-genome-dashboard-compact-1280.png)

### 6.4 The Starship dashboard

At 1280 px the page is 1,375 px tall for the Starship without a cluster and 1,760 px for the one with a cluster.

![The Starship dashboard, no cluster detected, 1280 px](mockups/screenshots/d2-starship-dashboard-no-cluster-1280.png)

It opens with **the whole element on one ruler**: every gene in its place as an arrow in its role's colour (with the same
second cues as on the genome dashboard), the captain and each Starship component flagged above its gene with its family
and a mark for its state (intact, disrupted, truncated, remnant), a detected cluster as a labelled bracket under its genes.
The heading carries what Starbase says about the element: family, navis, haplotype, host organism and strain. An element
longer than 250 kb is drawn in rows at one scale; the longest of the batch takes three (page `d4`).

| Section | Answers | From | Drawn when |
|---|---|---|---|
| Heading | Which element, of which family; the `Files` menu | The dataset; the final output's Starship summary | Always; a Starbase field only when recorded |
| Opening figure | What is on the element and where | Gene Prediction, BGC Annotate, BGC Mining | Always. "No cluster detected" is printed only when BGC Mining recorded that no detector called one |
| Cluster | Class, span, detectors, curated label and reference, structure route, distance to the captain; the compounds of the structure of record with their classes and properties | BGC Mining, BGC Annotate, the chemistry steps | A detector called a cluster. Also for a whole-sequence BGC that holds a label of S1 to S3 or a structure (none of the 344 does) |
| Machinery | Is this a complete element: starfish's six gene families as a checklist, each captain on its own line, the other families with their loci counted by state, the families without a locus | Gene Prediction | Components are recorded |
| Element record | What Starbase records beyond the heading: the StarshipID, direct repeats, terminal inverted repeats, host assembly, curation status, evidence, source dataset, release | The final output's Starship summary | A field only when recorded |
| Gene prediction | How the genes were made and how far to trust them: what each predictor proposed and what was kept of it, the genes an intact protein alignment supports, the genes from a host model, the rejected candidates, the share of kept genes that carry a flag | Gene Prediction | The dataset holds the summary |
| Genes | What the element carries: the genes by role and by evidence level, how many have a product name, the most frequent product names with their genes | BGC Annotate | BGC Annotate holds summaries |

Gene Prediction, which you called essential for a Starship, is two of the three columns under the figure (Machinery and
Gene prediction) and a view of its own. For a genome it is not offered at all.

The Starship with a cluster: the bracket on the map, and the section `Cluster` with the three curated compounds:

![The Starship dashboard, one cluster with curated compounds, 1280 px](mockups/screenshots/d3-starship-dashboard-one-cluster-1280.png)

The view `Genes`: every gene of the element in one table, in place of the two gene tables of today's BGC Mining and BGC
Annotate pages. The cells are the words those two tables print today; the `Cluster and detectors` column exists only when a
detector called a cluster, so no row repeats "Whole sequence, no detector called it":

![Whole Starship, view Genes, 1280 px](mockups/screenshots/a7-starship-genes-1280.png)

The longest element of the batch and the dark theme:

![The Starship dashboard of the longest element, 1280 px](mockups/screenshots/d4-starship-dashboard-largest-1280.png)
![The genome dashboard, dark theme, 1440 px](mockups/screenshots/d5-genome-dashboard-dark-1440.png)

### 6.5 Where today's panels go

Nothing that holds data is dropped. A panel goes to the dashboard as a summary, to a view as the full table, or disappears
because it only said that there was nothing.

| Today's page and panel | Genome | Starship |
|---|---|---|
| Every page: organism strip with the BGC and scaffold counts | Dashboard heading; the sample picker's caption; the counts are the opening figure's head | Dashboard heading (the Starbase fields beside it); the element's length and counts are the map's head |
| Every page: step status and the list of failed tools | The alert line of the dashboard, which opens the status panel | The same |
| BGC Mining: tile Consolidated BGCs | "49 clusters" over the opening figure | "n clusters detected" or "No cluster detected" over the map. The whole sequence is never counted as a cluster |
| BGC Mining: tile Multi-Tool Agreement | Headline bar Consensus tier; section Detection | The detectors of a detected cluster, in the section Cluster |
| BGC Mining: tile Captain / Candidate captain; chart of captains by family | Section Candidate captains | The map's flags; section Machinery |
| BGC Mining: tile Curated Matches & GCFs | Headline bar Curated reference match; section Reference matches | The curated label and reference, in the section Cluster |
| BGC Mining: class distribution (its buttons filter the Explorer) | The rows of the opening figure; the class filter stays in `Clusters` | The class of a detected cluster, as a word |
| BGC Mining: detector overlap matrix | Section Detection: the combinations, ranked | The detectors of a detected cluster |
| BGC Mining: table of candidate clusters | The opening figure (every cluster, ordered by tier, then length) and the table of references | Section Cluster |
| BGC Mining: the sequence, its track and its gene table | Not drawn for a genome | The map; the view `Genes` |
| BGC Mining: BGC Annotate card | Section Genes of the clusters | Section Genes |
| BGC Mining: Final output card | The `Files` menu of the heading | The same |
| BGC Annotate: counts of genes by role and level | Section Genes of the clusters | Section Genes |
| BGC Annotate: host context and virulence counts | The virulence rows of Genes of the clusters. The host context is printed only when one was declared | The same, in Genes |
| BGC Annotate: resistance candidates | A row of the same section once the release gate is open; not drawn while it is closed, as today | The same |
| BGC Annotate: table of the clusters (49 rows, 6,049 px) | `Clusters`, columns Annotation | Not drawn: it has one row. Its numbers are the section Genes |
| BGC Annotate: all genes; genes outside every BGC; the evidence of a gene | The cluster's BGC Annotate view, as today | The view `Genes` (`?genes=outside`, `?gene=<locus tag>`) |
| BGC Annotate: the annotated TSV, GFF3 and GenBank | A strip of `Clusters`, columns Annotation | A strip of `Genes` |
| Chemical Structure: funnel and route strip | Headline bar Structure of record; section Structures; the route is a filter of `Clusters`, columns Chemistry | The route of a detected cluster, as a word |
| Chemical Structure: gallery, curated compound cards, chemical-space scatter, radar | The view `Compounds`, when the sample has a structure | The compound rows of the section Cluster; the cluster's own views |
| Chemical Structure: clusters without a structure | `Clusters`, columns Chemistry | Not drawn |
| Chemical Classification: table of the clusters | `Clusters`, columns Chemistry | The classes of each compound, in the section Cluster |
| Bioactivity & Properties: table of the clusters | `Clusters`, columns Chemistry; a column only where some cluster has a value | Mass, LogP and QED of each compound, in the section Cluster |
| BGC Explorer: filters, table, pager | `Clusters`, columns Overview | Not offered: none, one or two clusters are on the dashboard and in the picker |
| GCF Network: the network, its drawer and list | The view `GCF Network`, only when the report holds families | Never: BiG-SCAPE does not run on this input |
| GCF Network: "No Gene Cluster Families" | Gone. The reference-family fact is a line of Reference matches | Gone |
| Gene Prediction: the page | Not offered: the step did not run | The view `Gene Prediction`, unchanged |
| Gene Prediction: run summary, tools, rejected models, host models | Not drawn | Section Gene prediction (the summary); the view (the tables) |
| Gene Prediction: Starship components | Not drawn | The map's flags; section Machinery; the view (each locus with its profiles and coverage) |
| Cluster tab Starship Machinery: the element record | Not drawn (a genome has none) | Dashboard heading and section Element record |
| Cluster tab Starship Machinery: captains, components, captain-family genes | Stays a view of the cluster | The dashboard; the view `Gene Prediction` |

The view `Clusters` at 1280 px: one table in place of four, with the switch `Columns` (Overview, Annotation, Chemistry) in
the address. The mock-up draws the Overview set: the fields and words of today's Explorer in a denser layout, 49 rows on one
page, no sideways scroll (today: 15 rows a page, up to 247 px of sideways scroll):

![Whole genome, view Clusters, 1280 px](mockups/screenshots/a3-all-clusters-1280.png)

### 6.6 The address

- Shape: `#/s/<sample>/<cluster or all>/<view>?<query>`. The word `all` is reserved; the pipeline names clusters `BGC_…`, so no
  cluster is called `all`.
- Every segment is percent-encoded on its own when written (`encodeURIComponent`). When read, the route is split at `/` and
  `?` first and each part is decoded once. One module writes and reads addresses; today `App.tsx` keeps the raw hash while the
  browser returns the encoded one. Its tests take names with a space, `?`, `#`, `%`, `&` and `/` in them: the server allows all
  but the last in a sample name, and a folder sample's key contains a `/`.
- **Limit: samples of an opened results folder.** Their key is `<folder id>/<name>`, and the folder id is made by the server
  from the folder's path on its disk. Such an address opens only on a server that opened the same folder under the same path.
  Addresses of the server's own results are portable. A stable name for a folder would need a change in the server.
- Old addresses are redirected. For that, the browser tab remembers the last results address it showed, in place of today's
  session entry, which holds the sample alone. If the tab has none, the page says that the address names no sample and
  offers the list.

| Old address | Opens for a genome | Opens for a Starship |
|---|---|---|
| `#/`, `#/home`, `#/upload`, `#/progress`, `#/pipeline`, `#/help`, `#/rules…` | Unchanged: these pages have no sample | Unchanged |
| `#/bgc-mining`, `#/dashboard`, `#/s/<sample>` alone | `…/all/dashboard` | `…/all/dashboard` |
| `#/bgcs` | `…/all/clusters` | `…/all/dashboard` |
| `#/bgc-annotate` | `…/all/clusters?columns=annotation` | `…/all/genes` |
| `#/chemical-classification`, `#/bioactivity-properties` | `…/all/clusters?columns=chemistry` | `…/all/dashboard` |
| `#/chemical-structure`, `#/discovery`, `#/molecules` | `…/all/compounds` when the sample has the view, else `…/all/clusters?columns=chemistry` | `…/all/dashboard` |
| `#/gene-prediction` | `…/all/dashboard`, with the line that says the sample has no such view | `…/all/gene-prediction` |
| `#/gcf-network` | `…/all/gcf-network` when the sample has the view, else the dashboard with that line | The dashboard with that line |
| `#/bgcs/<id>` | `…/<id>/bgc-mining` | `…/<id>/bgc-mining`; the dashboard when `<id>` is the whole-sequence BGC |
| `#/bgcs/<id>?tab=<tab>` | `…/<id>/<view>`: `consensus` is `bgc-mining`, `annotate` and `genes` are `bgc-annotate`, `structure` is `chemical-structure`, `classification` is `chemical-classification`, `bioactivity` is `bioactivity-properties`, `mobilome` is `starship-machinery`, `synteny` is `synteny` | The same, except `mobilome`, which opens the dashboard |
| `#/visualizer` | The cluster last opened in this browser tab, else the dashboard | The same |

### 6.7 What happens when it does not fit

Nothing in either bar scrolls. Each bar has its own rule, and both read widths that the app measures, not the data.

**The view menu.** Its labels are fixed, so it needs the same width for every cluster. The longest menu is a genome
cluster's seven items. When the bar is narrower, items leave from the end into `More`, in the same order for everyone; the
current view never leaves the bar.

| At a 1280 px window | Menu ends at | Bar's inner edge | To spare |
|---|---|---|---|
| A genome's cluster (seven items), web fonts loaded | 1,187 px | 1,256 px | 69 px |
| The same with a 17 px classic scrollbar | 1,187 px | 1,239 px | 52 px |
| The same with the web fonts refused (system fonts) | 1,195 px | 1,239 px | 44 px |
| A Starship's cluster (six items) | 1,041 px | 1,256 px | 215 px |
| Whole Starship (three items) | 293 px | 1,256 px | 963 px |
| Whole genome (two items) | 184 px | 1,256 px | 1,072 px |

Below 1280 px a genome's cluster shows 6 items and `More` at 1152 px, 5 at 1100 and 1024 px, 4 at 768 px, 2 at 390 px, 1 at
320 px. The menus of the whole sample fit without `More` down to 390 px. In the app the menu measures its own width (the
project already has a hook for it); the static pages use the measured item widths in width rules.

**The context bar.** What gives way, in this order: the label of the running job (shown from 1440 px; its icon and name stay),
the wordmark (hidden below 1280 px, or earlier when the pickers would be squeezed; the logo stays), the pickers' captions, then
ids longer than 32 characters (24 below 1280 px), cut in the middle with their last 9 characters kept. Below 1100 px the bar
wraps into rows.

| Case, 1280 px | Sample id | Cluster id | Result |
|---|---|---|---|
| Genome, 31 and 18 characters | whole | whole | Fits, also with the 17 px scrollbar |
| Starship, 11 and 19 characters | whole | whole | Fits, with Prev and Next for the sample |
| Stress test (derived): 69 and 47 characters, a job running | cut in the middle | cut in the middle | Fits; wordmark and job label hidden |

**The dashboards.** The opening figure of the genome is laid out by the browser: the maps wrap, so a wider window makes it
shorter (760, 695 and 673 px at 1280, 1440 and 1920 px). The Starship's map is placed in percentages and its flags are laid
out for the narrowest desktop map, so a wider window only adds room; a flag hangs right of its stem, left of it near the
right edge, and climbs a lane only when both sides are taken. The capture run fails if two flags meet, if a flag leaves the
map, if anything is wider than its box, or if a bar or mark of a figure is drawn with no size.

How the figures scale with the data (estimates, not drawn): the genome's figure holds 11 lines of maps for 49 clusters at
1280 px and grows by about 42 px for each further line, so a genome with 150 clusters of the same mix would give a figure of
roughly 1,300 to 1,700 px. The compact figure grows by one row of about 31 px for each further class. The Starship's map
grows by one row for each 250 kb.

### 6.8 Keyboard, focus, contrast, colour

- **Links everywhere.** Views, clusters, samples, Prev, Next, the sub-view switches and every cluster, gene or compound named
  on a dashboard are `<a href>`; the current one carries `aria-current`.
- **A picker** is a button (`aria-expanded`, `aria-controls`) that opens a panel: a labelled filter field, a line that states
  the number of matches and announces it (`role="status"`), and the list of links. Typing filters. Down and Up move through
  the links, Home and End jump, Enter follows, Escape closes and returns the focus to the button. The panel also closes when
  the focus leaves it. This key handling is hand-written, as the project has no component library; it is the one new piece
  of keyboard code. In the mock-ups a picker is a `<details>` element: `aria-controls` and the keys are the specification.
- **The view menu** is a `<nav>` named by its scope (`Views of BGC_003_Redu_c0002`, `Views of the whole genome`). A step's link
  shows its number and title and is named in full for screen readers (`Step 3: Chemical Structure`). `More` is a button
  (`aria-expanded`) that opens a short list of the same links.
- **A change of place is announced.** After every change of address the title changes and one visually hidden status line
  reads the new place. The focus stays on a control of the bars, so Prev or Next can be pressed again; after a link inside
  the page it moves to the top heading.
- **The figures.** Each cluster map and each mark is one link with a full name (`BGC_017_Redu_c0044, PKS, 68.2 kb, 22 genes,
  multi_evidence, curated label S3 Related, partial`). The Starship's map is a picture with a name for each row; its flags
  and its bracket are links; every gene arrow carries its locus tag, product and role as its title. Every figure has its
  numbers as text or as a table beside it: the ranked lists are tables whose bars only add the comparison.
- **Focus** is a 2 px outline in the accent colour with a 2 px gap, on every control: 5.36:1 on the light surface, 10.62:1 on
  the dark one. Controls are at least 24 px high; the marks of the compact figure are 24 px boxes.
- **Contrast**, computed from the mock-up's colours: text 17.85:1, secondary text 7.58:1 (7.24:1 on the page background),
  accent 5.36:1, control borders 4.76:1 in the light theme; 17.52:1, 7.48:1, 10.62:1 and 7.48:1 in the dark theme.
- **Never colour alone.** The current view is marked by weight and a 2 px bar. A class is always a text label beside its
  swatch, and on the genome dashboard it is the row's heading. A tier is a shape and a state of a Starship component is a
  shape beside its word. A role has its hue, a darker outline, and a text legend; scaffold biosynthesis is also taller and
  an unknown role an outline. The bars of the ranked lists that are not about roles are one neutral tone.
- **The class colours need a second look** (section 8, item 6). Five of the nine class colours of the app are under 3:1 on
  white on their own, so every swatch has a darker outline. The palette validator of the data-visualisation method also
  finds PKS and NRPS nearly identical for a reader with protanopia, and Alkaloid and Isocyanide close for every reader. The
  mock-ups keep the app's colours and never let a class rest on them.

### 6.9 Pages without a sample, and a running job

Home, About, How to Use, the rules page and Progress have no sample in their address. They show the first bar only (49 px) and
no view menu: the brand, the links of the application with the current one marked, and, when results were open in this
browser tab, one link back to them. They show no pickers: Home has the list of samples on the page itself. The running job
keeps its item in the bar, a link to Progress with its present name `Executing Steps`.

![A page of the application](mockups/screenshots/a11-application-page-1280.png)

### 6.10 Below 1280 px

The brief is about laptops and desktops, and the project's own rule is that every page fits 390 and 320 px without sideways
scrolling. The mock-ups follow these rules and were measured at 1152, 1100, 1024, 768, 390 and 320 px: no page, bar or open
panel leaves the window. The bars are sticky only in a window at least 1100 px wide and more than 500 px high, and scroll away
otherwise. Below 1100 px the sections of a dashboard stand in one column, the Starship's map keeps a width of 1,000 px inside
its own labelled scroller, and tables scroll inside theirs. This is a fallback that works, not a designed phone layout.

![The Starship dashboard at 390 px](mockups/screenshots/d2-starship-dashboard-no-cluster-390.png)

### 6.11 Identity

One restrained look, inside the present stack: Inter for text and JetBrains Mono only for identifiers, coordinates and
sequences; slate surfaces; cyan-700 (cyan-400 in the dark theme) as the one colour for "you are here" and for things that can
be clicked; hues only where they encode data (class, role). Each dashboard gives its strength to one figure of its subject,
the only framed surface of the page; the sections under it stand on the page with a rule and a title, numbers first, a thin
bar where a comparison helps. No row of big-number tiles, no icon in a heading, no gradient, no shadow, sentence case. The
largest type on a page is the one figure of the opening (31.33 px, the top of the project's scale).

### 6.12 What is still drawn twice, on purpose

- **The list of samples**: in the picker, to switch, and on Home, to manage (open or remove a results folder, see why a run
  cannot be opened). One component in two places.
- **A cluster's id**: in the picker, which is the control, and in the page heading, which is what a screen reader lands on.
- **Links to a cluster**: the picker lists the clusters; the opening figure of the genome dashboard and the tables keep
  theirs. A figure or a table is data with a link in it, not a second menu.
- **A Starship's components**: flagged on the map, where they are, and counted in Machinery, by family and state.
- **The step names**: the views of a cluster, and small tags on the dashboard's sections that say which step a section
  summarises. The tags are text, not controls.

### 6.13 The chart-first dashboards (revision 3)

You asked for a more visual approach: charts and plots, fewer tables and less text. Pages `e1` to `e5` draw the same real
records that way, following the three dashboard skills you installed. The Starship example is `SSB002279.1`, as you asked.

| Skill | What it gave the pages |
|---|---|
| kpi-dashboard-design | A row of six or seven headline figures, each with its context: a share as a ring, or the element's place among the 368 Starships of its folder (range, middle half, median, this element). Summary first, detail below, every figure linked to its rule |
| grafana-dashboards | Rows of panels on a 12-column grid, from headline figures to charts to detail; each panel has a title, the unit of its numbers and the step it comes from; one colour meaning across panels |
| firecrawl-dashboard-reporting | Its quality bar, applied to our own pages: every chart carries its actual numbers as text (bar ends, legends, cells, accessible names), so a figure can be read back exactly. Its Firecrawl browser was not used: the pages are local files, read with the project's Playwright |

| Chart | Genome (`e1`) | Starship (`e2`) |
|---|---|---|
| Donut | Clusters by class; genes by evidence level | Genes by role; genes by evidence level |
| UpSet plot | Which detectors agree on how many clusters | |
| Scatter | Every cluster by length and number of genes; class as colour, tier as fill; each point a link | |
| Stacked bars | Tier by class; structure route by class | |
| Heat map | Genes by class and role | Machinery: gene family by state, one mark for each locus |
| Grouped bars | | Gene models each predictor proposed, and genes kept |
| Histogram | | Gene length |
| Bars | Curated label | Flagged gene models; where product names come from; predicted localization |
| Kept from revision 2 | The cluster maps; the tables of references and candidate captains | The map of the element; the cluster with its compounds; the element record |

![The genome dashboard, chart-first, 1440 px](mockups/screenshots/e1-genome-dashboard-charts-1440.png)
![The Starship dashboard of SSB002279.1, chart-first, 1440 px](mockups/screenshots/e2-starship-dashboard-charts-1440.png)

Also drawn: `e3` (a Starship without a cluster), `e4` (the genome, dark theme), `e5` (the longest element). All are hand-written
HTML and SVG: the project has no chart library, and none is proposed. Two things to know: these pages do use a row of
headline tiles, which the project's data-first rule and my revision 2 avoided, because you asked for it; and the scatter's
points are 11 px, smaller than the 24 px target size, so the cluster picker and the cluster maps remain the full-size way
to open a cluster.

### 6.14 The dashboards in seven sections (revision 4)

You asked for more colour, tighter use of space, and one section for each stage of the analysis, with a plot for everything
the results hold. Pages `f1` to `f5` are that version; they replace 6.3, 6.4 and 6.13 as my recommendation for the two
dashboards. The Starship example is `SSB002279.1`.

Each section has its own colour (its heading band, its number, and the bars that are not about a category) and prints its
headline figures on its heading line, so there is no separate row of tiles. A row of numbered chips under the page heading
jumps to a section.

| Section | Genome (`f1`) | Starship (`f2`) |
|---|---|---|
| 1 Gene Prediction | Not drawn: the step did not run | Models proposed and genes kept by predictor; what became of the candidate models and why the gate rejected some; the machinery by family and state; flagged and curated genes; gene length; strand; the element's place among the 368 of its folder |
| 2 Gene Annotation | Annotation tracks (the 514 genes side by side, a row for role, level, localization, membrane helices, secretion, EC number, naming, flags, virulence); role; evidence level by role; protein class; localization; membrane helices; secretion and EC classes; naming source; catalytic integrity; review flags; evidence rows per gene; virulence axis; coverage of each annotator | The same charts; the tracks follow the genes' places on the element |
| 3 BGC Prediction | Class; detector agreement (UpSet); size of every cluster; tier by class; every cluster as a column (class, detectors, share of genes in the core); candidate captains; the cluster maps | What each detector called, as spans on the element, with the core extent |
| 4 BGC Annotation | Role composition of every cluster; curated label; identity against coverage of each cluster's curated record; tailoring enzymes; roles by class; closest references; regulator and transporter families; share of unknown genes | Identity, matched genes and gene-order agreement with each curated reference; roles of the cluster against the rest of the element; tailoring enzymes and regulator families |
| 5 Chemical Structures | Structure route; core enzymes; active-site checks; domain architecture of the cores; A-domain substrates by predictor; antiSMASH's core structures, drawn | The compounds of the structure of record, drawn; the closest characterized clusters |
| 6 Chemical Classification | Rule-based class; consensus class against rule-based class; CHAMOIS classes of every cluster | NP-Classifier and ClassyFire hierarchies; substituents; alternative parents; CHAMOIS probabilities |
| 7 Bioactivities, Pharmacokinetics and ADMET | One line: no cluster has a structure, so nothing was asked | Each compound against the approved drugs (radar); physicochemical properties with the rule-of-five limits; toxicity calls; 41 ADMET-AI endpoints as percentiles; every Deep-PK call; every Deep-PK measured value |

![The Starship dashboard of SSB002279.1 in sections, 1440 px](mockups/screenshots/f2-starship-dashboard-sections-1440.png)
![The genome dashboard in sections, 1440 px](mockups/screenshots/f1-genome-dashboard-sections-1440.png)

Also drawn: `f3` (a Starship without a cluster: sections 1 to 3 only), `f4` and `f5` (dark theme).

What to know about these pages:

- **Every structure drawing is the pipeline's own** (PIKAChU), read from the dataset and shown as an image. Nothing is drawn
  by the mock-up.
- **A chart exists only when its records do.** The membrane-helix track and chart are absent for `SSB002279.1`, whose records
  hold no membrane topology; the genome's last section is one line. No zero stands for a question nobody asked.
- **The genome of revision 4 could not show sections 5 to 7 at their best**: none of its clusters has a structure. The genome
  page is now built on the *Fusarium avenaceum* run, which has structures (section 6.17).
- **The pages are long** (6,812 px for the Starship and 12,603 px for the genome at 1440 px), which is the cost of plotting
  everything. The section chips are the way through them.
- **Colour.** Categories keep the app's colours (roles, classes) or get a fixed one here (localization, EC class, evidence
  level, domain type, compound); each is also named in a legend, a label or a cell's title. The palettes were not run through
  a colour-vision validator; that belongs to item 6 of section 8.
- **Small targets.** The scatter points, the columns of the per-cluster charts and the cells of the heat maps are smaller
  than 24 px; each is also reachable through the cluster picker or a table.
- **Section chips.** In the static pages they are in-page anchors. The app routes by the address fragment, so there they
  must scroll without changing it.

The table above describes revision 4. Section 6.15 lists what your review changed on the Starship page, and section 6.17
describes the genome page on the *Fusarium* run; the screenshots show the pages as they are now.

### 6.15 The Starship dashboard after your review (revision 5)

**What you decided.** The direction stands. The genome dashboard waits for the *Fusarium* run, and its mock-up will be
redone on that run; pages `f1` and `f5` are on hold and only inherit the changes that the two kinds share. The work starts
with the general changes in structure and continues with the Starship dashboard (section 9).

**What changed on the Starship page (`f2`, `f3`, `f4`).**

| Your request | The page now |
|---|---|
| Gene Prediction, first plot: include MetaEuk and miniprot | Every tool of the strategy that proposes or supports gene models, and answered, has its bars: the five predictors, the consensus, the related-species projection, the host-genome models, and, behind a dashed rule, the two protein-evidence tools. MetaEuk shows its predictions; miniprot shows its candidate models and the kept genes that an intact alignment supports. The model bars of the two evidence tools are hatched, because none of their models is ever a gene. A tool that failed has no bar: on `SSB002279.1` the host-genome models failed, and the step line of the page says so; `f3` shows their bars |
| Gene Prediction, fourth plot: how strongly the kept gene models are supported | A new figure, described below, in place of the flag and curation bars |
| Nothing of the batch on the dashboard | The two strips that placed the element among the Starships of its folder are gone. The page reads the records of the selected Starship only. Strand moved into the gene-length chart |
| Gene Annotation: remove the annotation tracks, the secretion and EC chart, the evidence-rows chart | Removed. The review flags and the annotator coverage now share the last row. The genome page inherits the three removals |
| BGC Annotation: tailoring enzymes and regulator families as two charts; a family shows its id and its description | Two charts. A regulator family is its InterPro or Pfam id, in the colour of its database, with its description on the same row. Its bar counts the regulators that record the family as theirs, in the cluster and elsewhere on the element. Tailoring enzymes are counted by enzyme class |
| Deep-PK calls: the category names overlap | A category whose name is wider than its columns gets a blank column as wide as the name needs. Every category name is whole and none touches the next. The ADMET-AI table has the same fix |

![The Starship dashboard after the review, 1440 px](mockups/screenshots/f2-starship-dashboard-sections-1440.png)

**The new figure: how the kept gene models are supported.** I read the rule in `src/funsuite_bgc_np/weak_gene_model.py`
and its inputs in the Gene Prediction report. For every kept gene the report records the predictors that proposed this very
gene structure (`sources`, `support.predictors_agreeing`), the intact miniprot alignments that support it
(`support.protein_alignments_intact`), and what a host-genome model or another curation did with it (`curation`,
`host_source`). The flag `weak_gene_model` is one reading of those values: no intact alignment, exactly one predictor, and no
host-genome model behind the gene. A count that the report does not record makes the gene "not assessed", never weak.

The figure shows those values, and the flag, for every kept gene at once:

- **Three figures on top**: weak, not weak, not assessed.
- **One column for each gene, the weakest at the left.** From top to bottom: the flag; how many predictors agree, as a bar;
  one row for each predictor, filled where it proposed the model; the intact protein alignments, in three shades; the
  host-genome model, when the run used one; the curation; and one row for each other flag that some gene carries (the only
  predictor with a model at its locus, possibly truncated at a lesion, a lesion in an intron).
- **Beside it, the same genes counted on the two axes of the rule**: predictors agreeing against intact protein alignments.
  The weak genes are the red cell. This small grid stays readable for an element with hundreds of genes, where the columns
  become thin.

For `SSB002279.1` it reads 8 weak, 36 not weak and 2 not assessed of 46 kept genes; for `SSB000683.1` (`f3`), 12, 42 and 4
of 58. In the app a column would open its gene.

**This result was written before the flag.** Its report holds the counts and not the flag, and the dataset the viewer loads
holds no flag for its genes. The mock-up shows the flag as the package's own function derives it from the report's counts
(`flags_of_gene`, the function the consolidation calls); `tools/snapshot_support_data.py` calls that function and copies its
answer. The two genes that are not assessed are models that a family-domain choice put in place: this older report records
no alignment count for them.

**Where each change reads its data.** Nothing needs a change to the pipeline or to the server, with two caveats that
are decisions 13 and 14 of section 10.

- *Per-gene support, and the counts of MetaEuk and miniprot.* The Gene Prediction report, which the server already offers
  as a file (`GET /api/results/gene-prediction-files?sample=…&file=report`). The dataset's summary holds a sentence for each
  of the two tools and, for miniprot, the count of supported genes; the numbers of predictions and candidate models are in
  the report's run records (`predictors[].parameters`). The dashboard would make one more request. The file is about 270 kB
  at the median of the batch and 1.6 MB for its largest element. The web has no reader of this file today (it lists and
  downloads it), and the three figures and the grid are tallies of its per-gene records, where today's Gene Prediction page
  prints only counts that the producer made. The figure therefore needs one new reader and one tested helper that counts,
  as the other tallies of the dashboards do (stage 3).
- *The flag.* For a run made today: the report's own flags, and `gene_prediction_flags` of each gene in the dataset. For a
  result written before the flag: nowhere the browser can read it (decision 13).
- *The description of a regulator family.* The cluster's summary lists ids only (`tf_families`), and each regulator records
  one family id (`subclass`), although a regulator can match several families. The description is in the evidence rows,
  but the server serves a gene's row only when the gene's summary cites it: for this cluster that covers 2 of the 4
  families. The package's list of transcription-factor families (`resources/tf/tf_domains.tsv`, 208 rows) holds every
  description, and the annotator takes its label from it. For the six served family rows of the mock-ups' samples, the
  row's label equals the list's (decision 14).

**Three things the page says because the records are what they are.**

- A family of the cluster that no regulator records as its own has no bar, and says "a further family of one of the
  regulators". Here it is PF11951: the regulator that matches it records IPR001138.
- IPR007087 is marked "deleted from InterPro". The pipeline's family list keeps that accession, and the list itself
  records that InterPro has deleted it (the list was checked against InterPro 110.0).
- The tailoring chart shows no InterPro family. The InterPro entries of a tailoring gene reach the browser only where the
  gene's summary cites the row, which here is one gene of two; a partial list would read as "no family".

### 6.16 What the reviewers of revision 5 found

Seven independent reviewers checked the Starship page in two rounds (section 12 says what each read). Their findings that
held, and what became of each:

| Finding | Now |
|---|---|
| The candidates chart added kept genes to candidate records and printed the sum as one total. A kept gene joins the candidates of several tools, so the three numbers are not parts of one whole. Its third part was called "without support"; the records say these candidates passed the gate and lost their locus to another model | Three separate bars, no total, in the app's words |
| The tool chart left out the projection and the host-genome models, so its bars could not account for the kept genes of `SSB000683.1` (10 are host models). The consensus selects models; the chart called that "proposed" | Both tools have their bars; the legend says what the first bar is for the consensus and the host |
| "55 % of the element in genes" counted the bases of overlapping genes twice | One count for each base: 54 % |
| Two different numbers were both called "supported" (genes with an intact alignment; genes that are not weak) | "with an intact protein alignment" and "not weak" |
| The red cell of the grid showed 13 for `SSB000683.1`, which has 12 weak genes: the thirteenth has a host-genome model behind it | The cell reads "12 + 1" |
| The legend of the support figure gave one colour to two meanings | A legend line for each row, so a colour is read with its row. The curation colours avoid the teal of the alignment shades, the red of the weak mark and the ambers of the flag rows |
| A regulator family with no bar looked like a broken row; an accession that InterPro has deleted was shown as a current id; the InterPro line under the tailoring classes was incomplete | The three points at the end of section 6.15 |
| Endpoint names were cut in the Deep-PK table (two columns read the same); four labels were repeated in the ADMET-AI table | The header is as tall as the longest name; an ADMET-AI label is the tool's key without the name of its data set |
| At 1280 px the Deep-PK table left its panel | Below 1440 px the endpoint tables take smaller cells; both fit at 1280 px |
| Dark page: the core extent bar was invisible and the strongest evidence level was the dimmest | The bar takes the text colour; the level scale turns round on a dark page |
| 390 px: the axis labels of the detector spans ran together; row names of the support figure were cut. At every width an endpoint name of the measured values was cut | Every second tick is left out; the names wrap |
| Tooltips showed internal ids and wrong plurals; two code paths would fail for a Starship with no kept gene or with a missing predictor count | Corrected |
| Statements of sections 1, 6.15, 6.16, 9 and 12 were inexact, and two wordings on the page were wrong (a rescued model was always said to fill a gap; an accession was said to be deleted in the release the list was checked against) | Rewritten |

Found and left:

- **At 390 px the tool chart scrolls inside its panel**, and its last tools are out of sight until it is scrolled. At
  1024 px the element map and the endpoint tables scroll inside their panels in the same way. This is the behaviour of
  every wide figure of these mock-ups below 1280 px.
- **Panels of one row take the height of the tallest**, so a short chart can leave empty space under it, and the Element
  record uses half the width.
- **An observation about the pipeline's records, outside this brief.** In both reports, five candidate records are listed
  as a source of a kept gene and also among the candidates that were not kept. They belong to genes that a family-domain
  choice put in place. Both reports were written under an older policy (1.18.0); I did not check a report of today's.

### 6.17 The genome dashboard on the *Fusarium* run (revision 6)

You asked for the genome mock-up to wait for this run. Pages `f1` and `f5` (dark) now show `GCA_012959155.1`, *Fusarium
avenaceum* KA13: 81 clusters on 22 scaffolds, 1,685 cluster genes, and 12 structures of record, of which 6 are curated
compounds of an orthologous cluster (S2) and 6 are predicted core scaffolds. The older pages (`a`, `d`, `e`) keep the
*Rickiella edulis* genome.

![The genome dashboard on the Fusarium run, 1440 px](mockups/screenshots/f1-genome-dashboard-sections-1440.png)

| Section | What the page plots |
|---|---|
| 2 Gene Annotation | Role; evidence level by role; protein class; localization; membrane helices; source of the product name; catalytic integrity; review flags; virulence axis; coverage of each annotator. No annotation tracks, secretion and EC chart or evidence-rows chart, as on the Starship page |
| 3 BGC Prediction | Class; detector agreement; size of every cluster; evidence tier by class; every cluster as a column (class, detectors, share of genes in the core); candidate captains |
| 4 BGC Annotation | Role composition of every cluster; curated label; identity against coverage of each curated record; tailoring enzymes by class; roles by class; the curated matches with their references; regulator families and transporter families, each as its id with its description; share of unknown genes |
| 5 Chemical Structures | The 12 structures of record, drawn; structure route; core enzymes; active-site checks; domain architecture of the longest assembly lines; A-domain substrates; BGC-MAP score of each predicted scaffold; the closest characterized clusters; antiSMASH's core structures |
| 6 Chemical Classification | NP-Classifier and ClassyFire hierarchies of the structures; substituents; alternative parents; rule-based class; consensus class against rule-based class; CHAMOIS classes of every cluster |
| 7 Bioactivities, Pharmacokinetics and ADMET | Physicochemical properties of the 11 profiled structures against the limits of the rule of five; their percentiles among approved drugs; 41 ADMET-AI endpoints; every Deep-PK call; toxicity calls; every Deep-PK measured value |

**What a genome with structures and many clusters needed.**

- **Two kinds of structure of record.** A curated compound keeps its name. A predicted structure has no name: it is the core
  scaffold of its cluster and is labelled so (`BGC_007a scaffold`). The two kinds differ by the shape and the colour of their
  mark, in the gallery and in every chart of sections 5 to 7. A curated compound is drawn by PIKAChU, a predicted scaffold by
  RAIChU; both drawings are the pipeline's own.
- **Charts that hold many compounds.** With 11 structures a radar and shared strips are unreadable, so each compound is a
  row: a matrix of properties with the limit of the rule of five, a table of percentiles, and the same endpoint tables as on
  the Starship page. The Starship page keeps its radar, because it has three compounds.
- **No gene map of every cluster.** With 81 clusters the maps would be taller than the rest of the page. The column chart
  of section 3 shows each cluster, and the view `Clusters` lists them. A genome with 40 clusters or fewer keeps the maps.
  This settles decision 3 of section 10 for the sectioned design.
- **Long lists are cut, and say so.** The unit line of a panel names what is shown of how many: the 7 curated matches of 31
  clusters with a reference, the 12 longest assembly lines of 54 core enzymes with two or more domains, the 10 most shared
  of 25 core structures of antiSMASH, the 8 most frequent families. Everything else is in the cluster views.
- **Families with their descriptions.** All 17 regulator families of the clusters have a description; one accession is
  marked as deleted from InterPro. Of the 8 transporter families shown, 7 have a name: a TCDB family is named only where the
  server serves a row of one of its transporters, because the package holds no list of TCDB family names.

**Things the page shows because the results are what they are.**

- **Deep-PK answers with extreme values for the large predicted scaffolds**, for example a boiling point of 1.4e14. The page
  shows every value as the service gave it. A strip whose values span more than a thousand times its middle value is drawn
  on a logarithmic scale and is marked `log`.
- **Two steps are degraded**, and the page says so at its top in one line each: PARAS answered for 18 of 19 clusters, and
  ClassyFire for 3 of the 5 predicted structures it was asked about.
- **The named similar clusters are shown by source.** KnownClusterBlast's similarity and FunBGCeX's score are two numbers
  that cannot be compared, so the panel lists the 4 highest of each.

**Checked.** The page passes the same measurements as the others (no sideways scroll, nothing wider than its box, no empty
mark, from 320 to 1920 px). I recomputed its 29 headline figures from the result file on disk with a separate script; all
match. No independent reviewer read this page.

### 6.18 The dashboards after your full check (revision 7)

You went through both dashboards panel by panel, and then asked for a chart of GO terms on both. Pages `f1` to `f5` now
follow your lists. This section says what changed, where each new panel takes its numbers, and what I decided where a list
was silent. The tables of sections 6.15 and 6.17 describe the pages as they were before this check.

![The genome dashboard after the full check, 1440 px](mockups/screenshots/f1-genome-dashboard-sections-1440.png)

![The Starship dashboard after the full check, 1440 px](mockups/screenshots/f2-starship-dashboard-sections-1440.png)

**The Starship dashboard (`f2`, `f4` dark, `f3` without a cluster)**

| Section | Now |
|---|---|
| 1 Gene Prediction | The heading reads `2 of 3 Starship machinery components intact`. The legend says `evidence models`. The panel `Machinery` is `Starship machinery`. `What became of the candidates` and `Gene length and strand` are removed; the support figure takes the full width |
| 2 Gene Annotation | Role; evidence level by role; protein class; localization; source of the product name; review flags; GO terms (new); annotator coverage |
| 3 BGC Prediction | Unchanged |
| 4 BGC Annotation | In your order: roles of the cluster against the rest of the element; core enzymes; catalytic checks; domain architecture of the cores; precursor and tailoring enzymes; CAZymes; P450; MEROPS; regulator families; transporter families; curated reference match; virulence axis; self resistance |
| 5 Chemical Structures | The panels of the genome page: structures of record; structure route; A-domain substrates; BGC-MAP score; the named similar clusters by source; antiSMASH's core structures |
| 6, 7 | Unchanged, but for the Deep-PK chart below |

**The genome dashboard (`f1`, `f5` dark)**

| Section | Now |
|---|---|
| 2 Gene Annotation | The heading counts 110 transporters in place of the membrane proteins, and 78 regulation genes. In your order: role; evidence level by role; source of the product name; review flags; localization; transmembrane and secreted proteins (redrawn); GO term enrichment (new); annotator coverage |
| 3 BGC Prediction | The heading in your order: 81 clusters, 68 with two or more detector types, 5 at a contig edge, 4.47 Mb in clusters, 1 with a captain within 1,000 bp. The six charts are unchanged |
| 4 BGC Annotation | The heading counts 96 scaffold biosynthesis genes before the 278 tailoring enzymes. In your order: role composition of every cluster; curated label; how close to a curated cluster; protein class; gene roles by class; core enzymes; catalytic checks of the cores; catalytic integrity; precursor and tailoring enzymes; CAZymes; P450; MEROPS; regulator families; transporter families; virulence axis; self resistance. `Tailoring enzymes`, `Closest curated references` and `Genes of unknown role` are removed |
| 5 Chemical Structures | Unchanged, without the two panels that moved to section 4 |
| 6 Chemical Classification | Unchanged |
| 7 Bioactivities, Pharmacokinetics and ADMET | `Deep-PK: the measured values` is redrawn; `Toxicity calls` takes the full width above it |

A panel is drawn only when the sample has records for it. On the Starship example this leaves out the catalytic checks (its
one core enzyme was not checked), the domain architecture (one domain), MEROPS, the transporter families, the virulence axis
and self resistance; the last two are explained below.

**The new panels, and the field each one reads.** All but the GO chart read the dataset the web already loads.

| Panel | What it shows on the *Fusarium* genome | Read from |
|---|---|---|
| Precursor and tailoring enzymes | The 279 genes of the two roles by enzyme class; the class of the one precursor enzyme is always a row | `role` and `protein_class` of a gene |
| CAZymes | The 52 genes of the three CAZy classes of the class map, by CAZy class (GH, GT, AA, CBM, CE, PL), each with its families | `protein_class` and `subclass`; the family of a glycosyltransferase is in its dbCAN evidence row |
| P450 | The 48 cytochromes P450 by PANTHER family (7 families), each with its number of subfamilies | `subclass`; the family's name is in the P450 evidence row |
| MEROPS | The 31 peptidases by catalytic type (5 types), each with its MEROPS families (19) | `subclass`; the type is the first letter of the family, as MEROPS defines it |
| Transporter families (new on the Starship) | As on the genome page | `tc_families` of a cluster |
| Transmembrane and secreted proteins | One table of the genes by secretion class (rows) and number of membrane helices (columns), with the totals: 148 classically secreted, of which 144 have no helix; 36 with a retained signal peptide, of which 11 carry a GPI anchor by the proxy | `tm_count`, `secretion_class` and `gpi_proxy` of a gene |
| Virulence axis | Below | The `virulence` block of a gene |
| Self resistance | Below | The `self_resistance` block of a gene |
| GO terms | Below | The evidence tables on disk: the server does not serve them |

The names of the PANTHER families and the families of the glycosyltransferases come from evidence rows, which the server
gives one cluster at a time. A dashboard of 81 clusters would ask 81 times. This is the question of decision 14 again, and
decision 14 now covers these names too.

**The virulence axis, filtered.** You asked that the plots show only the most reliable predictions. The run records four
grades for a gene: `supported`, `candidate`, `tested_negative` and none. On this genome 867 genes carry a claim: 855
candidates at level E4 and 12 supported genes at level E3. Of the 855 candidates, 379 rest on the classifier alone. The panel
therefore charts the supported genes only: the 12 by virulence family (six subtilisin-like peptidases S08, two CFEM and two
CVNH proteins, one fungalysin M36, one hydrophobin), split by whether the gene is classically secreted (8 are). Above them,
three bars show how the filter narrows: 867 with a claim, 448 of them with a curated reference or a virulence family, 12
supported. The 855 candidates and the 88 genes tested with no virulence phenotype are counted in one line and not charted.
`supported` is the pipeline's own top grade, set only from evidence with a measured level (rule VX-5), so the filter reads a
recorded field and needs no change to the pipeline. A stricter or different filter (for example, requiring secretion, or
more than one independent source) would be a new rule of the pipeline; that is decision 15.

**Self resistance.** A summary, not a list: after the first version, which was a table of the candidate genes, you asked
for a chart, with the detail left to each cluster. The run records 24 genes in 17 of the 81 clusters as candidates. The panel
gives four figures (the candidate genes, the clusters that hold one, the 8 candidates inside a core extent, the number in a
documented target family, which is none) and three charts:

- the clusters with a candidate, by class: 5 of the 24 NRPS clusters, 5 of the 22 terpene clusters, 4 of the 14 PKS clusters,
  2 of the 7 hybrid PKS-NRPS clusters and 1 of the 3 alkaloid clusters; no isocyanide, RiPP or other cluster holds one;
- the candidate genes by role: 12 of unknown role, 6 transporters, 2 regulators, 2 scaffold biosynthesis genes, 1 other
  enzyme and 1 tailoring enzyme;
- the candidate genes by the copies of their marker outside every cluster: 14 have one further copy, 5 have two and 5 have
  three or more.

No gene is named on the dashboard. Its marker, its copies and its place in the cluster are in the views of its cluster,
where the app already shows them.

One thing conflicts with a decision you took on 5 November: the pipeline keeps the cluster-level resistance block behind a
release gate, and that gate is closed (rule RS-6). Today the web shows a candidate on its gene and hides every count of
candidates while the gate is closed. This panel is such a count. I drew it because you asked for it; whether the dashboard
may show it while the gate is closed is decision 16.

**GO terms.** The terms are those of eggNOG-mapper and InterProScan together, after the pipeline's own checks: only ids that
are current in the pinned release, without the rows its over-propagation rules tagged, each term with its ancestors. On the
*Fusarium* genome 963 of the 1,685 cluster genes carry a term.

- *Genome: enrichment by cluster class.* For each class, the chart tests which terms are over-represented among the genes of
  its clusters against the genes of all clusters (Fisher's exact test, Benjamini and Hochberg within a class and an aspect,
  adjusted p below 0.05). It shows the four most significant terms of each class, one for each line of descent, as a circle
  whose size is the number of genes and whose shade is the adjusted p-value. NRPS clusters give 18 significant terms, PKS 23,
  terpene 14, isocyanide 4, alkaloid 1 and the class Other 11; hybrid PKS-NRPS and RiPP clusters give none and have no
  column. The reference set is the cluster genes, not the genome, because BGC Annotate annotates only the genes of the
  clusters of a genome. An enrichment of the clusters against the whole genome needs GO terms for every gene, which the
  pipeline does not produce for a genome.
- *Starship: counts by GO slim term.* On `SSB002279.1` 19 of the 46 genes carry a term, 11 of them in the cluster. I ran the
  same test for the cluster against the rest of the element: none of the 35 terms tested is over-represented, and with so few
  genes none could be. The panel therefore shows the genes by term of the yeast GO slim, in the cluster and outside it, and
  its unit line states the result of the test. A real enrichment for a Starship needs a larger reference set, such as the
  host genome or the other Starships, and you ruled out the batch for this page.
- *What the application needs.* The dataset holds no GO term, and the evidence endpoint serves a row only when a gene's
  summary cites it (18 of the 11,109 GO rows of this genome). The chart therefore needs either an endpoint that serves the
  GO terms of the genes, with the test done in the browser, or the test done by the pipeline and written to the report. Both
  are back-end work, outside this brief. I recommend the pipeline: the web computes no statistic today. This is decision 17.

**Deep-PK: the measured values.** Every compound now has its own mark. With more than six compounds the colour says the kind
(curated compound, predicted core scaffold) and the shape says which compound of that kind; the same mark names the compound
in the gallery of section 5 and in every table of section 7. Each of the 24 endpoints is a strip with one mark for each of the
11 compounds. Marks that would cover each other take a lane each. The chart was flat before because Deep-PK answers with
extreme values for some large predicted scaffolds (a boiling point of 1.4e14): one such value set the scale of its strip.
Now a value more than ten median absolute deviations from the median is drawn past a dashed break at its end of the strip,
with its number in the title of its mark, and the strip is scaled to the other values. This replaces the logarithmic strips
of section 6.17 where there are five compounds or more.

**What I decided where your lists were silent.** Say if you want any of these otherwise.

- `How the kept gene models are supported` is in neither list for the Starship. I kept it: you asked for it in the last
  review.
- `Catalytic integrity` is not in the Starship lists. The genome list moves it to BGC Annotation, so I moved it there on the
  Starship too, beside the catalytic checks.
- `Domain architecture of the cores` is in BGC Annotation in your Starship list and stays in Chemical Structures in your
  genome list. I followed each list. One place for both pages would be simpler.
- A Starship with no detected cluster has no BGC Annotation section. Its gene-family panels and its catalytic integrity are
  then drawn in Gene Annotation, so that nothing recorded is lost. `SSB000683.1` (`f3`) holds no such record, so its page
  shows none of them.
- The GO chart is in Gene Annotation on both pages.
- A chart of checks is drawn only when something was checked: the catalytic checks when a core was checked, the catalytic
  integrity when a residue check read a gene.

**What the Starship pages cannot show yet.** None of the 368 Starships of the batch records the virulence axis or the
self-resistance track: the batch was run before those annotators existed. The two panels are built and appear as soon as a
result records them. If you run one Starship with the current version and a declared host context, I can rebuild `f2` on it.

**Checked.** The pages pass the same measurements as before, from 320 to 1920 px. The numbers quoted in this section are
recomputed from the evidence files by `tools/check_proposal_numbers.py`; the counts of the new panels were also compared with
a direct reading of the result file on disk. No independent reviewer read this revision.

When I redrew the self-resistance panel I also measured the three sectioned pages at widths between the photographed
ones, and found two faults that the pages already had: at 768 px the two columns of the Deep-PK strips were wider than their
panel, and at 1100 px the bars of `Evidence tier by class` had 6 px of room. Both are fixed, and the standard run now
measures these pages at 1100, 768 and 600 px as well.

## 7. What the reviews found

**The two review methods of revision 1** were run over the navigation components; their full results are in
`review/review-findings.json.gz`. Web Interface Guidelines (Vercel): 22 findings. Impeccable's critique and audit, applied by
hand from its instruction files: 21 findings, 23/40 on its ten heuristics and 14/20 on its audit; its static detector, run on
the navigation files, reported one item (the gradient wordmark, `Navbar.tsx:166`). The findings that matter, and the stage of
the plan that takes each up:

| Finding | Evidence | Plan stage |
|---|---|---|
| Opening a cluster or a view of the sample is always a button: no second browser tab, no copyable address. The helpers for real links exist (`bgcLinkProps`, `pageLinkProps`) and are used in four files only | `Navbar.tsx:131-145`, `VisualizerPage.tsx:197-243`, `BgcDataGrid.tsx:88-100` | 1 |
| Clicking a tab leaves the address stale; a link to the address already shown then does nothing | `VisualizerPage.tsx:74-77, 275` | 2 |
| The address names neither sample, filters, table page nor sub-view | `BgcDataContext.tsx:110, 224`; `FacetedFilters.tsx` | 2, 8 |
| The Explorer keeps its page number when a filter shortens the list: it then says no cluster matches | `BgcDataGrid.tsx:28-32, 76-81` | 4 |
| A reload first shows "nothing loaded"; a failed restore is silent; the load error has no retry | `BgcDataContext.tsx:243-251`; `App.tsx:72-99` | 2 |
| No page has its own title, and the results pages have no top heading; a route change announces nothing | `web/index.html:18`; survey: `h1` only on Home, Progress, About, How to Use and the rules page | 2 |
| The tab strip claims `role="tablist"` without tab panels, arrow keys or one tab stop | `VisualizerPage.tsx:260-293` | 5 |
| 25 keyboard stops and the whole track card come before the cluster's tabs | `before/tab-stops-cluster-page-1440.json.gz` | 5, 7 |
| Prev / Next walk all clusters and no control jumps to a cluster by name; no table can be sorted | `VisualizerPage.tsx:113-126` | 6 (picker), section 8 |
| Switching sample means scrolling a 369-row list with no filter; nothing that stays in view names the open sample | `HomePage.tsx:746`, `RunRow.tsx`, `VisualizerPage.tsx:215` | 6 |
| Four either-or switches are built as pressed toggle buttons in three looks, and a fifth (Orbits / Grid) without a pressed state | `CuratedChemistryPanel.tsx:168`, `SyntenySourceParts.tsx:32`, `AllGenesSection.tsx:98`, `GenomicTrackCanvas.tsx:1774`, `GcfNetworkGraph.tsx:1165-1178` | 8 |
| An unknown route or cluster id falls back to another page without saying so | `App.tsx:146`, `VisualizerPage.tsx:60` | 2 |

**The design panel of revision 2.** Before I drew the dashboards I wrote one concept and had three more written
independently from the same facts; two independent judges then ranked the four against the brief and your two points. **My
concept came last with both** (18 and 16 points; the winner 30 and 31). Their criticism was right in these points, and the
mock-ups were reworked for each:

| Criticism of my first concept | What changed |
|---|---|
| Role was carried by colour alone in both opening figures | A second cue for the two roles that matter most, a text legend, a name on every mark |
| A cluster's mark showed only an id | The tier as a shape and the curated label as a tag, on every cluster |
| The opening figure of the genome pushed every summary below the first screen | The three headline bars moved into its head; a compact figure exists as the alternative (decision 3) |
| Gene Prediction came last on the Starship page, though it is essential there | It is two of the three columns under the map |
| An "Element record" that repeated the heading | Only the fields the heading does not show |
| A near-empty Clusters section for the 93.5 % without a cluster | The section is drawn only for a detected cluster |
| Negatives printed without knowing that the question was asked | Each negative is tied to the record that the deciding step ran |
| The scope's name vanished for a Starship without a cluster | `Whole Starship` is always in the path |
| Too few of today's panels had a named destination | The table of section 6.5 |

Where I did not follow the panel: it preferred compact, quantitative opening figures to the cluster maps. I kept the maps
as the recommendation, because they are the one figure that shows the clusters themselves, and drew the compact figure as
page `d7`, so the choice is yours.

## 8. The wider redesign, by priority

The counts are from the two wider audits in `review/review-findings.json.gz` and from the measurements named.

1. **Give the first screen to data.** Today 149 px of header, a 98 px organism card and a 750 px track card come before the
   first table row or tab. In the mock-ups the bars are 89 px and a dashboard's figure starts 168 to 214 px from the top.
2. **Let the page use the screen.** The 1,216 px column is 63 % of a 1920 px screen while tables still scroll sideways in it
   (the Explorer by up to 247 px, BGC Annotate by 156 px). Raise the cap to about 1,600 px on data pages; keep prose pages
   narrow. The 1920 px mock-ups assume that cap.
3. **Make tables dense and steady.** The Explorer's rows are 72 to 200 px tall, 143 px on average, because role and level chips
   stack one per line. In the mock-up the same fields give rows of 51 to 144 px, 76 px on average at 1280 px and 56 px at
   1920 px, with no sideways scroll. Further: a table head that stays in view, sortable columns, one shared style for the 30
   tables, 50 rows a page instead of 15.
4. **One loading, empty and error pattern.** Five files copy the loading screen and four of the five copies can never show,
   because `App.tsx` answers first; errors have no retry. One small state component with `role="status"` or `role="alert"`
   and a "Try again".
5. **One way to show "selected".** The header tab is a filled cyan pill, the cluster tab a top border, the switches rings and
   tints. One tab look and one switch look.
6. **Colour by job, and a class palette that can be told apart.** Cyan is brand, focus, selection, link, emphasis and a gene
   role at once (about 1,200 uses); emerald means regulation, Terpene, a tier and an evidence level. Keep cyan for
   interaction. Re-step the class colours with a validator until every pair is distinct for the common colour-vision
   deficiencies; today PKS and NRPS are not.
7. **The gene map of a cluster.** Its canvas is capped at 980 px inside a 1,172 px box; 21 of 22 genes carry no label; Track 2
   is drawn to say there is no captain; clicking a gene switches tab and shows the result below the screen. Use the full
   width, show the mini-map only when zoomed, show the selected gene in a line under the track.
8. **Across a batch.** A table of the 368 Starships (family, length, genes, captains, components by state, cluster) would
   answer questions no single sample can. The server's list holds only id, organism and strain, so this needs either a
   request per sample or a change in the server, which is outside this brief.
9. **Type with roles.** 12.33 px for meta and table heads, 13.33 px for table text and controls, 15.33 px for section titles,
   21.33 px for a dashboard's heading; sentence case instead of 71 uppercase, letter-spaced headings; mono only for identifiers.
10. **Less decoration, fewer special cases.** 24 gradients, about 160 shadows and seven looks for the main button of a page
    compete with the data. One primary button, borders instead of shadows, a short list of radii and paddings, and the fonts
    served from the app itself instead of a font CDN, so that text widths do not depend on the network.
11. **Small things seen on the way.** The taxon id prints `NCBI:taxon:746128` for the Starships, whose record already
    carries the prefix. The Explorer's pager keeps its page number when a filter shortens the list.

## 9. Implementation plan

Small stages, each a pull request that leaves the app working and the test suite green. The dashboards are built beside
today's pages first and take their place only when the lists they link to exist; the two stacked menus remain through
stages 1 to 4 and become one in stage 5.

**The order you set on 2026-11-13: the general changes in structure first, then the Starship dashboard; the genome
dashboard waits for the *Fusarium* run.** The stages of the table keep their numbers and are taken in this order:

1. **Structure.** Stage 1 (links), stage 2 (the address and the kind of input), stage 6 (the context bar with the two
   pickers) and the view menu of stage 5, without retiring any page: a genome's menu keeps today's whole-sample pages as its
   views until its dashboard exists. Stages 7 and 8 (the cluster page's body, the sub-views in the address) follow.
2. **The Starship dashboard.** The Starship half of stage 3, as drawn on page `f2` (sections 6.15 and 6.18), with the Starship's
   `Genes` list of stage 4. The view `Gene Prediction` stays for a Starship, as section 6.5 says. The support figure adds
   one reader, of the Gene Prediction report, so for it the sentence of stage 3 that every number comes from a reader that
   exists does not hold.
3. **The genome dashboard.** The genome half of stage 3, as drawn on page `f1` (sections 6.17 and 6.18), then the `Clusters`
   list of stage 4 and the retirements of stage 5. It waited for the *Fusarium* run; the mock-up now exists.

Three panels of section 6.18 are not front-end work as they stand and wait for their decisions: the GO chart (decision 17),
the self-resistance panel while its gate is closed (decision 16), and the names of the PANTHER and CAZy families
(decision 14). Every other panel of both dashboards reads the dataset the web already loads.

This order replaces the sentence above about the two stacked menus: they become one in the first group, before the
dashboards, and a dashboard is then reached as the first item of the view menu. Stage 2 needs decision 1 of section 10,
and the view menu needs decisions 2 and 5; I will not start a stage before the decisions it rests on are answered.

| Stage | What | Files | Tests to rewrite or add | Risk |
|---|---|---|---|---|
| 1 | Navigation controls become links, built by the existing helpers. Where a whole row, card or figure point is the target today, the id becomes the link and the row keeps its pointer click | `utils/openBgc.ts`, `Navbar.tsx`, `VisualizerPage.tsx` (Back, Prev, Next), `BgcDataGrid.tsx`, `BgcAnnotateTable.tsx`, `TopHitsTable.tsx`, `MoleculeGallery.tsx`, `ClustersWithoutStructure.tsx`, `CuratedClusterCard.tsx`, `CuratedPropertyRows.tsx`, `ChemicalSpaceScatter.tsx`, `SequenceGenesSection.tsx`, `GeneRoleTable.tsx`, `GcfNetworkGraph.tsx`, and the five pages that hand them the opening function | `openBgc.test.mjs`; the button and link scans of `frontendGuidelines.test.mjs`; the tests that pin the Explorer row's Enter and Space | Low to medium. Looks the same |
| 2 | The address and the kind of input: one route module for `#/s/<sample>/<cluster or all>/<view>?<query>` with the encoding rule, the redirect of every old address by kind and the "no sample" page; the sample read from the address; one module that answers the kind of a sample; page titles, top headings, the line that announces a change of place; reload and error states | new `utils/viewRoute.ts`, new `utils/sampleKind.ts` (the one reader of the kind; `utils/genePrediction.ts` and `utils/captainOrientation.ts` ask it), `App.tsx`, `BgcDataContext.tsx`, `utils/bgcRoute.ts` (kept to read old addresses), `utils/openBgc.ts`, `utils/steps.ts`, `utils/sampleKey.ts`, `pages/HomePage.tsx`, `pages/ProgressPage.tsx`, `RunRow.tsx`, `web/index.html` | new route tests (the names listed in section 6.6; each old address for both kinds); `bgcRoute.test.mjs`, `openBgc.test.mjs`, `steps.test.mjs`; the block that pins the session-storage contract; `resultsFolders` tests; a scan that no other file reads the kind | Medium to high. Touches loading; reverses the earlier rule that a tab click leaves the address alone |
| 3 | The two dashboards as new pages at `…/all/dashboard`, reached from a first item of today's strip while the old pages remain. Every number comes from a reader that exists (`tierFacet`, `bgcKnownCluster`, `routeGroups`, `annotationOverview`, `virulenceRun`, `resistanceGate`, `starshipMachineryView`, `starshipComponentsOfDataset`, `genePredictionSummary`, `useStarshipElement`, the step status) | new `pages/GenomeDashboardPage.tsx`, `pages/StarshipDashboardPage.tsx`, `components/dashboard/ClusterAtlas.tsx`, `ElementMap.tsx` (grown from `SequenceTrack.tsx` and `utils/sequenceTrack.ts`, which already draw the sequence with its captain and components), `DashboardSections.tsx`, `FilesMenu.tsx` (from the Final output card), `utils/dashboardTallies.ts` and `utils/flagLayout.ts` (pure) | tests of the tallies and of the flag layout as pure functions over real records (the snapshots of `mockups/data/` and the counts the mock-ups print can serve as fixtures and oracles); render tests of both pages over the real datasets of `resultStates.test.mjs`; the scans for typography, contrast, links and "no empty component" | Medium. New pages; nothing is removed |
| 4 | The lists the dashboards link to: `Clusters` with its three column sets (one table from `BgcDataGrid`, `BgcAnnotateTable` and the two chemistry tables; the pager fix), the Starship's `Genes` (one table from the two gene tables), `Compounds` (the gallery, scatter and radar of `DiscoveryPage.tsx`) | `ExplorerPage.tsx`, `BgcDataGrid.tsx`, `FacetedFilters.tsx`, `BgcAnnotateTable.tsx`, `DiscoveryPage.tsx`, `ClustersWithoutStructure.tsx`, `SequenceGenesSection.tsx`, `AllGenesSection.tsx`, `GeneRoleTable.tsx`, `utils/sequenceGenes.ts` | the Explorer, BGC Annotate and chemistry blocks of `frontendGuidelines.test.mjs`, `resultStates.test.mjs`, `annotateStates.test.mjs`, `sequenceGenes*.test.mjs`, `outsideGenes.test.mjs` | Medium to high. Four tables become one |
| 5 | One view menu by scope and kind with the `More` rule, in place of the header strip and the cluster's tab strip; the redirects switch to the new views; `DashboardPage.tsx`, `BgcAnnotatePage.tsx`, the whole-sample half of `DiscoveryPage.tsx` and the empty states of `NetworkPage.tsx` and `GenePredictionPage.tsx` retire with the components only they used (`KpiBanner.tsx`, `ClassDistribution.tsx`, `ToolOverlapMatrix.tsx`, `TopHitsTable.tsx`, `MobilomeRadar.tsx`, `BgcAnnotateCard.tsx`, `TractabilityFunnel.tsx`) | new `ViewMenu.tsx`, `Navbar.tsx`, `VisualizerPage.tsx`, `App.tsx`, `utils/steps.ts`, `utils/focusScroll.ts`, the retired files | the strip and tab blocks of `frontendGuidelines.test.mjs`; `bgcRoute.test.mjs`; `focusScroll.test.mjs`; `homePage.test.mjs`, `miningStates.test.mjs`, `resultStates.test.mjs` (the retired pages); new tests of the `More` rule as a pure function | High. The central change; the largest removal of pinned tests |
| 6 | Context bar: sample picker with Prev and Next for a folder, the scope, the cluster picker with Prev and Next, the running-job item; breadcrumb, Back, organism card and the footer's step list go | `Navbar.tsx` (rewritten), new `SamplePicker.tsx`, `ClusterPicker.tsx`, `Footer.tsx`, `OrganismPanel.tsx` and the places that draw it, `utils/resultsFolders.ts`, `index.css` | header blocks of `frontendGuidelines.test.mjs` (two-row layout, sticky height); `starfishScope.test.mjs`, `aboutHelpPages.test.mjs`; new picker tests (the key handling as pure functions) | Medium. The picker's key handling is hand-written |
| 7 | Cluster page body: heading once; the one-row gene strip with `Show the full track`; CASSIS card into the BGC Mining view; no `Starship Machinery` view for a Starship's cluster | `VisualizerPage.tsx`, a wrapper around `GenomicTrackCanvas.tsx`, `CassisBoundariesCard.tsx`, `utils/bgcRoute.ts` | the block that pins track, CASSIS card and tabs order; `starshipMachinery*.test.mjs` | Medium |
| 8 | Sub-views in the address (`show`, `ref`, `genes`, `gene`, `columns`), the cluster table's filters and page in the address, one switch component | new `SegmentedControl.tsx`, `CuratedChemistryPanel.tsx`, `SyntenySourceParts.tsx`, `AllGenesSection.tsx`, `GenomicTrackCanvas.tsx`, `GcfNetworkGraph.tsx`, `FacetedFilters.tsx`, `BgcDataGrid.tsx`, `BgcDataContext.tsx` | the switch blocks of `frontendGuidelines.test.mjs`; new tests for the query helpers | Low to medium |
| 9 | Wider column on data pages; table style and density (section 8, items 2 and 3) | `App.tsx`, `index.css`, the table components | layout comparisons at 1280, 1440, 1920; table scans | Medium; separate from navigation |
| with each | Documentation: `docs/web_app.md`, the web rules in `docs/features_and_rules.md`, the How to Use and About pages, `CLAUDE.md`, `.claude/rules/frontend.md` | as named | `aboutHelpPages.test.mjs`, `rulesDocument.test.mjs`, the docs tests | Low |

Size, roughly: revision 1 estimated 1,300 to 1,900 changed or new lines in `web/src` for the navigation. The dashboards and
the merged lists add about 1,500 to 2,200 new lines and retire about 1,600 (the seven components of stage 5, `DashboardPage.tsx`
and `BgcAnnotatePage.tsx` are 1,586 lines today). The tests move by a similar amount: the pages and components that change
or retire in stages 3 to 5 are named across the test folder, `BgcAnnotatePage` in nine files and `BgcDataGrid` in six.

Constraints the rewritten files carry today, to keep:

- the measured `--header-height` variable that the page's scroll padding reads (`Navbar.tsx:29`, `index.css:102`), and the
  rule that the header is not sticky in a window under 500 px high (`Navbar.tsx:150`);
- the `Source code` link in the footer, which the licence requires to keep working;
- the running-job item and the status request behind it (`Navbar.tsx:35`);
- the landing rules of `utils/openBgc.ts`, restated for the new address shape in section 6.2;
- the rule that one helper reads each recorded fact: a dashboard adds views of those helpers and no second reader. Where the
  final output already holds a count (`genome_summary.tsv`: tiers, curated matches, structures of record), a test compares
  the dashboard's tally with it;
- the recorded rule that the header names the About page in full, which decision 2 asks about;
- your rules for the Home page and the About page stay as they are; the dashboards are new pages and follow the data-first
  rule (a failed tool is one line, nothing is said of a tool that was not asked).

Check every stage at 1280, 1440 and 1920 px, and at 390 and 320 px as the project rules require.

## 10. Decisions for you

**Answered:** option A. The dashboards in sections are the direction (revision 4, then the reviews of sections 6.15 and
6.18). The genome dashboard was rebuilt on the *Fusarium* run (section 6.17). The work starts with the general changes in
structure and continues with the Starship dashboard (section 9). Decision 3 below, about the genome's opening figure, is
settled for the sectioned design in section 6.17. On 18 November you approved the changes of section 6.18 but for the
self-resistance panel, which you asked to be a chart with a summary and no table; it is redrawn so (section 6.18). I read
that approval as the pages as drawn. It does not answer what decisions 14, 16 and 17 ask about the application: where the
family names come from, whether the self-resistance summary waits for its gate, and who computes the GO test.

**Five answers**

1. **May a click on a view change the address?** Every option needs it. It reverses an earlier decision recorded in
   `utils/bgcRoute.ts` (a tab click leaves the address alone).
2. **Labels of the header.** At 1280 to 1535 px the mock-ups show `About`, as the app already does between 768 and 1023 px; from
   1536 px, and always for screen readers, it is `About FunSuite-BGC-NP`. This touches your rule that the header names the
   page in full. The alternative is the full name at every width, which takes 124 px from the pickers at 1280 px.
3. **The opening figure of the genome dashboard.** The cluster maps (`d1`: every cluster with its genes, 760 px tall at
   1280 px, the sections below the first screen) or the compact rows (`d7`: one mark for each cluster, 324 px, the sections on
   the first screen). I recommend the maps, and the compact rows above about 80 clusters, where the maps would pass 1,000 px.
4. **A Starship that was analysed without Gene Prediction.** The dataset then does not say that it is a Starship, and the
   viewer shows it as a genome, as today. I recommend leaving it so. Telling the kind any other way needs the launcher or
   the pipeline to record it, which is outside this brief.
5. **Do the dashboards replace the whole-sample pages of the five steps, or come beside them?** I recommend replace
   (section 6.5). Beside them, the header would keep two step menus and the empty pages of section 3.2.

**Seven defaults I chose; say if you want otherwise**

6. **A Starship without a detected cluster has no cluster level.** Its whole-sequence BGC has no page of its own: the genes
   are the view `Genes`, the machinery is the dashboard. On all 344 such Starships of the batch that BGC holds no label
   above S4, no structure and no class.
7. **A Starship's cluster has no `Starship Machinery` view.** The machinery belongs to the element. A genome's cluster keeps
   the view.
8. **Prev and Next for the samples of one results folder**, in the folder's order, opening the neighbour's dashboard.
9. **Virulence counts on a dashboard, the host context only when declared.** The counts are shown for every run that has
   them (150 candidates and 31 tested negatives among the genome's 514 cluster genes); "not declared" is not printed.
10. **The Element record lists five Starbase fields the app does not show today** (host assembly, curation status, evidence,
    source dataset, release), read from the same file as the three it does show.
11. **Step names in the view menu** are a number badge and the title (`[3] Chemical Structure`), named in full for screen
    readers. `BGC Explorer` becomes the view `Clusters`; the strip items `Home` and `BGC Visualizer` disappear.
12. **Page width, track, wordmark.** The cap rises from 1,280 px to about 1,600 px on data pages. The track of a cluster is
    a one-row gene strip by default, with `Show the full track`. The wordmark is plain (Impeccable's detector flags the
    gradient; the project's tests accept it). *Reversed on 2026-11-20 at the user's request ("the original logo ... is
    better than the new one"): the header carries the original logo again, the cyan-indigo-purple tile with the turning
    DNA helix (still under `prefers-reduced-motion`) and the gradient wordmark, ending at cyan-700 in light mode.*

**Two more, from the review of the Starship dashboard (section 6.15)**

13. **The weak-model flag on a result written before it.** Such a result records the counts and not the flag, and the web
    derives nothing. Front-end only, the figure then keeps its rows of counts, curation and other flags, ordered by the
    number of predictors, and the grid without its red cell; the three figures on top and the flag row are not drawn, and
    nothing is said of the flag, as in the gene panel today. The alternative is that the server derives the flag when it
    serves the dataset, with the function the pipeline already has; that is a change to the back-end, outside this brief.
    I recommend the first. The flag reaches an older result when its consolidation is next run with today's code, which
    derives it from the same counts (`consolidation/etl.py:1249`).
14. **The descriptions of the regulator families.** I recommend a copy of the package's family list in the web (208 ids and
    names, with the status InterPro gives each, kept equal to the package file by a test, as the web's other word lists
    are). The alternative is that the server serves the family rows of a cluster's regulators, a change to the back-end;
    it would also tell which regulator matches each family, which the dataset does not. Since revision 7 the same question
    covers two more names, which no list in the package holds: the PANTHER family of a P450 and the CAZy family of a
    glycosyltransferase. Both are in evidence rows the server gives one cluster at a time. Front-end only, a genome
    dashboard asks once for each cluster (81 requests on the *Fusarium* genome), or shows the PANTHER id without a name and
    the glycosyltransferases without their families. I recommend that the server sends these names with the dataset.

**Three more, from the full check of both dashboards (section 6.18)**

15. **The filter of the virulence axis.** The panel charts only the genes the run grades `supported` and counts the others
    in one line. This reads a recorded field. If you want another rule for "most reliable" (secretion required, several
    independent sources, a score), it is a rule of the pipeline and a card of its own; the panel would then read the new
    field. I recommend the recorded grade. This replaces default 9 for the sectioned dashboards: the counts of candidates
    and of tested negatives stay, as one line under the chart.
16. **Self resistance while its release gate is closed.** The pipeline's rule RS-6 hides every cluster-level count of
    candidates until you approve the error rate of its first measurement, which you declined on 5 November. The summary
    you asked for is made of such counts. Either the dashboard follows the gate and the panel appears when it opens (the
    rule as it stands), or the panel is shown now and rule RS-6 changes to say so. I recommend following the gate; the
    mock-up draws the panel so that you can judge it. Your approval of 18 November covered the drawing, as a chart; it did
    not say which of the two.
17. **GO terms need the back-end.** The dataset holds no GO term, so no GO chart can be built front-end only. I recommend
    that the pipeline computes the test and writes the result to its report (the terms, the counts, the adjusted p-values),
    and that the web draws it; the web computes no statistic today. Two things in it are yours to set: the reference set
    (the cluster genes, as drawn, or every gene of the genome, which needs BGC Annotate to annotate the whole genome), and
    what a single Starship is compared with (section 6.18).

## 11. Where the tools disagreed, and what I followed

| Advice | Project rule or brief | Followed |
|---|---|---|
| frontend-design: choose distinctive typefaces, take aesthetic risk | Inter and JetBrains Mono stay; a restrained identity for scientific software | The project and the brief. Its advice to open with the subject's most characteristic thing instead of a row of big-number tiles, and against all-caps labels and decoration, shaped the dashboards |
| The data-visualisation method (dataviz): a headline figure of 48 px or more | The project's type scale ends at 31.33 px | The project: the one large figure of a dashboard is 31.33 px |
| dataviz: ranked bars in one hue; text never wears a series colour | The app colours roles and classes by fixed hues | Both: bars that rank counts are one neutral tone; only the bars of roles keep the role's hue, beside a swatch and a label in text colour |
| dataviz: validate every categorical palette; its validator fails the app's class colours | The class colours are the project's | The project's colours stay in the mock-ups, never as the only cue; a new palette is item 6 of section 8 |
| Impeccable: run its `context` step, save reports under `.impeccable/`, start sub-agents, inject an overlay through a local server | Write only under `docs/redesign/` | The brief. Its method was applied by hand; only its static detector was run (one finding, nothing written to the repo) |
| Impeccable's detector: gradient text is an anti-pattern | The wordmark is the project's present identity and passes its contrast tests | Left as decision 12 |
| Web Interface Guidelines: the address must reflect tabs, filters and pages; no sideways scrollers | Two earlier decisions accepted a scrolling strip and a tab click that leaves the address alone | The brief, which asks for the opposite; decision 1 |
| Web Interface Guidelines: guard every animation for reduced motion | Existing animations are not retrofitted unless asked | Not in this proposal; the mock-ups have no animation |

## 12. Limits, and how to repeat this

- The mock-ups are static pictures of a proposal, not built with the app's components, and nobody has used them yet. The
  pickers and menus open, but typing does not filter and the arrow keys do nothing, because the pages have no script.
- The dashboards show two genomes and four Starships. The sectioned genome dashboard is drawn on a genome with structures
  (section 6.17); the views `Compounds` and `GCF Network` are still not drawn. A genome with many more clusters than 81 is
  estimated (section 6.7), not drawn.
- The tallies on the mock-ups are made by `tools/build_dashboards.py` and `tools/build_sections.py` from the snapshots. In
  the app they would come from the helpers named in stage 3; the proposal does not prove that every helper returns the same
  number.
- The scan of the 344 whole-sequence BGCs reads the fields listed in `tools/scan_whole_sequence_bgcs.py`; a field it does not
  read could still hold something.
- Reviews. Revision 1 was checked by two independent reviews and a third pass, revision 2 by the design panel of section 7.
  Revisions 3 and 4 (the chart pages) had no independent review. Revision 5, the Starship page of section 6.15, was checked
  in two rounds. First five independent reviewers: your requests one by one, the numbers of the Gene Prediction section
  against the two reports, the family and endpoint charts against the records, the claims of section 6.15 against the
  code, and the layout from the screenshots. Then two more, on what I had changed: the numbers of the changed panels and
  the rewritten text. Their findings are in `review/revision5-review-findings.json.gz`. What held is corrected on the page
  and in the text; what I left is in section 6.16. The corrections made after the second round were checked by me only.
  Revision 6, the genome page of section 6.17, was checked by me only: the measurements, and its 29 headline figures
  recomputed from the result file. Revision 7 (section 6.18) was also checked by me only: the measurements, the numbers
  the text quotes, and the counts of the new panels against a direct reading of the result file.
- The GO chart is the one panel that does not come from the server's answers: `tools/snapshot_go_data.py` reads the
  evidence tables of the results tree and computes the test. Its choices (the reference set, the correction, at least
  three genes for a term on a genome and two on a Starship, the yeast GO slim) are mine and are stated in the script.
- The break in a Deep-PK strip (ten median absolute deviations) is a rule of the drawing, chosen by me; every value stays
  in the title of its mark.
- `tools/check_proposal_numbers.py` recomputes the numbers this text quotes from the evidence files and fails when one is
  missing; it covers the numbers listed in the script, not every sentence.
- Widths were measured in headless Chrome on macOS at device pixel ratio 1. The classic scrollbar was simulated by a window
  17 px narrower; the fallback fonts are this Mac's system fonts. On Windows or Linux the numbers will differ by a few
  pixels; the `More` rule does not depend on them.
- The stress pages `a9` and `a10` use derived ids and repeated rows and say so on the page. Every other page shows real records.
- The line estimates in section 9 are rough.
- To repeat, with a server on port 8791 (`funsuite view --host 127.0.0.1 --port 8791 --no-browser`) that has the genome in its
  results and the Starship batch opened as a results folder:
  - today's menus: `node tools/pw.mjs run tools/capture_before.js "$(python3 tools/before_args.py 1440 900 <out dir> all)"`;
  - today's whole-sample pages: `node tools/pw.mjs run tools/capture_first_layer.js "$(python3 tools/first_layer_args.py 1440 900 <out dir>)"`;
  - the data of the mock-ups: `python3 tools/snapshot_mockup_data.py`, `python3 tools/snapshot_dashboard_data.py`,
    `python3 tools/snapshot_viz_data.py`, `python3 tools/scan_whole_sequence_bgcs.py`, the two scrapers
    (`tools/scrape_explorer.js`, `tools/scrape_tables.js`) through `tools/pw.mjs`, and, in the project's environment because
    they call the package's own functions (the weak-model rule, the reader of the pinned Gene Ontology),
    `conda run -n funsuite-bgc-np python tools/snapshot_support_data.py` and
    `conda run -n funsuite-bgc-np python tools/snapshot_go_data.py`;
  - the mock-ups, their screenshots and measurements, with no server: `python3 tools/capture_all_mockups.py`;
  - the inventory: `python3 tools/build_inventory.py`.
  `pw.mjs` drives the project's Playwright MCP server from the command line.
