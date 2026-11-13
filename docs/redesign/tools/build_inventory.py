"""Navigation inventory of the current viewer: one row per menu, with the file and lines resolved from the source.

Usage: python3 docs/redesign/tools/build_inventory.py
Each row names a file and one or two literal strings ("markers") copied from its JSX. The script finds them, so the
line numbers in the table are read from the code, and it stops when a marker is not found (the code moved on).
It writes docs/redesign/inventory.md and, when docs/redesign/proposal.md has the two inventory comment markers,
replaces the text between them.
"""
import sys
from pathlib import Path

REDESIGN = Path(__file__).resolve().parents[1]
REPO = REDESIGN.parents[1]
SRC = "web/src/"

STEPS5 = "Step 1: BGC Mining | Step 2: BGC Annotate | Step 3: Chemical Structure | Step 4: Chemical Classification | Step 5: Bioactivity & Properties"
# The rows whose control opens a cluster. A row marked OPEN_CLUSTER names the others; main() writes the list from this set.
OPENS_A_CLUSTER = ("10", "12", "13", "14", "18", "19", "22", "24", "25")
OPEN_CLUSTER = "<the other rows that open a cluster>"

# (id, menu, items in order, component, file, markers, level and where the choice is kept, overflow, rendered again at)
ROWS = [
    # ---- application ----
    ("1", "Brand button", "FunSuite-BGC-NP (opens Home)", "Navbar", "components/layout/Navbar.tsx", ['aria-label="FunSuite-BGC-NP Home"'],
     "Application. Address `#/`.", "No.", "Header strip item Home (row 3) opens the same page."),
    ("2", "Header buttons, right", "Executing Steps → (only while a job runs) | About FunSuite-BGC-NP | How to Use | theme toggle (Switch to Dark Mode / Switch to Light Mode)",
     "Navbar", "components/layout/Navbar.tsx", ["{isJobExecuting && (", "{theme === 'dark' ? ("],
     "Application. Addresses `#/progress`, `#/pipeline`, `#/help`; theme in localStorage.", "No.",
     "Below 768 px the two page links move into the header strip as its last two tabs (same file, `infoItems`)."),
    ("3", "Header strip `Main Pipeline Navigation`",
     f"Home | [`Step 0`: Gene Prediction, only for a dataset that has it] | {STEPS5} | BGC Explorer | BGC Visualizer | GCF Network. Everything after Home appears only once a sample is loaded.",
     "Navbar", "components/layout/Navbar.tsx", ['aria-label="Main Pipeline Navigation"', "{infoItems.map((item) => renderNavButton(item, 'md:hidden'))}"],
     "Three levels in one bar: application (Home), views of the sample (the steps, BGC Explorer, GCF Network) and the open cluster (BGC Visualizer). Address `#/bgc-mining` and so on; current item marked with `aria-current=\"page\"`.",
     "**At every width.** Content 1,321 px (9 items) or 1,479 px (10 items, with the Gene Prediction item) in a box that is 1,214 px from 1280 px up, because header and page are capped by `max-w-7xl`. Measured the same at 1280, 1366, 1440, 1536, 1680, 1920 and 2560 px. Uncapped it would need a 1,387 px (1,545 px) window.",
     "The five step labels are also the first five cluster tabs (row 26), the footer text (row 4), the options of the About page's stage filter (row 6) and headings on the step pages. `BGC Explorer` is also the breadcrumb and Back button of the cluster page (row 23)."),
    ("4", "Footer step list (text, not a control)", "5 steps • BGC Mining · BGC Annotate · Chemical Structure · Chemical Classification · Bioactivity & Properties • opt-in: Gene Prediction; link Source code",
     "Footer", "components/layout/Footer.tsx", ["{ANALYSIS_STEPS.length} steps &bull;", "Source code"], "None (text). The link opens the source repository.", "No (wraps).",
     "Third appearance of the step names on every page (rows 3 and 26)."),
    ("5", "Completed runs (Home page): choosing the sample",
     "One button per sample, `Load completed run for sample <name> from <folder>` (369 on this machine: 1 genome, 368 Starships); Open a results folder (path field, Open); Remove the folder <path> from the list",
     "HomePage, RunRow, ResultsFolders", "components/common/RunRow.tsx", ["`Load completed run for sample ${label}"],
     "Sample. Kept in sessionStorage (`funsuite_active_sample`); **not in the address**, so a copied address opens whatever sample the other browser last had, or none.",
     "No (the list scrolls vertically inside its box).", "The only place a sample can be chosen. No other page shows a control for it."),
    ("6", "About page: stage filter and search", "Select `Filter tools by pipeline stage`: All Stages (69 Tools) | `Step 0`: Gene Prediction | " + STEPS5 + "; search field Search tools, methods...",
     "AboutPage", "pages/AboutPage.tsx", ['aria-label="Filter tools by pipeline stage"'], "Filter of one table. Component state.", "No.", "Step labels again (rows 3, 26)."),
    ("7", "How to Use page: accordion", "1. Start a job from the Home page | 2. Open results you already have | 3. Follow a job on the Progress page | 4. The result pages | 5. One BGC: the track and seven tabs | 6. Exports and the final output | 7. Keyboard and display",
     "HelpPage", "pages/HelpPage.tsx", ["aria-expanded={isOpen}"], "Section of the page. Component state.", "No.", "No."),
    ("8", "Rules page: contents", "Links to each section and rule of the features-and-rules document (`#/rules?section=<slug>`, `#/rules?rule=<ID>`)",
     "RulesDocumentView", "components/rules/RulesDocumentView.tsx", ["<a href={sectionRoute(node.slug)}", "<a href={ruleRoute(node.id)}"], "Section of the document. In the address.", "No.", "Rule links (`Rule BA-11` and others) on the cluster tabs point here."),
    # ---- sample-level pages ----
    ("9", "BGC Mining page: class filter", "One button per class, `Filter by class <class>: <n> clusters` (Terpene 19, PKS 14, Other 6, NRPS 6, RiPP 2, Hybrid PKS-NRPS 1, Isocyanide 1 in the genome sample)",
     "ClassDistribution", "components/dashboard/ClassDistribution.tsx", ["aria-label={`Filter by class ${cls}: ${count} clusters`}"],
     "Filter, but it also changes page: it sets the shared class filter and opens the BGC Explorer.", "No.", "The class filter exists three times: here, the Explorer select (row 20), the GCF Network select (row 22)."),
    ("10", "BGC Mining page: candidate clusters", "`View candidate cluster <id>` on each row of High-Priority Candidate Clusters", "TopHitsTable", "components/dashboard/TopHitsTable.tsx",
     ["aria-label={`View candidate cluster ${bgc.consolidated_id}`}"], "Cluster. Opens `#/bgcs/<id>`.", "The table scrolls sideways by 72 px (measured at 1440 px; its box is the same 1,214 px from 1280 px up).", OPEN_CLUSTER),
    ("11", "BGC Mining page: BGC Annotate card", "Open BGC Annotate", "BgcAnnotateCard", "components/dashboard/BgcAnnotateCard.tsx", ["Open {stepTitle(BGC_ANNOTATE)}"],
     "View of the sample. Opens `#/bgc-annotate`.", "No.", "Same destination as the header strip's Step 2: BGC Annotate."),
    ("12", "BGC Mining page: genes of the sequence (Gene Prediction datasets)", "Search locus tag or BGC id; `Open <id> on its BGC page`; pager `Pages of genes` (Previous page of genes, Next page of genes); Zoom out, Zoom in, Fit the whole sequence",
     "SequenceGenesSection", "components/dashboard/SequenceGenesSection.tsx", ['aria-label="Pages of genes"'], "Cluster (the row link) and paging of one table. Component state.", "No.", OPEN_CLUSTER),
    ("13", "BGC Annotate page: cluster table", "`Open <id> on its BGC Annotate tab` (49 rows in the genome sample)", "BgcAnnotateTable", "components/annotation/BgcAnnotateTable.tsx",
     ["aria-label={`Open ${row.bgcId} on its ${stepTitle(BGC_ANNOTATE)} tab`}"], "Cluster and cluster view. Opens `#/bgcs/<id>?tab=annotate`.", "The table scrolls sideways by 156 px (measured at 1440 px; its box is the same 1,214 px from 1280 px up).", OPEN_CLUSTER),
    ("14", "BGC Annotate page: `Genes shown` (Gene Prediction datasets)", "All genes (<n>) | Outside every BGC (<n>); per gene `Evidence of <locus tag>`; `Open <id> on its BGC Annotate tab`", "AllGenesSection", "components/annotation/AllGenesSection.tsx",
     ['aria-label="Genes shown"'], "Sub-view of the page. Component state, lost on reload.", "No (wraps).", "The gene table and its Evidence buttons are the same component as on the cluster's BGC Annotate tab (row 30)."),
    ("15", "BGC Annotate page: files", "Show the <n> GenBank files (disclosure), download links", "AnnotationExports", "components/common/AnnotationExports.tsx", ["aria-expanded={open}"], "Disclosure. Component state.", "No.", "The same strip is on the cluster's BGC Annotate tab."),
    ("16", "Chemical Structure page: route filter", "`Filter by <route>: <n> clusters (<p>%)`: Partial, Homology analog, Class only, Needs review, Skipped (and Assembled when a cluster has it)", "TractabilityFunnel", "components/discovery/TractabilityFunnel.tsx",
     ["aria-label={`Filter by ${group.word}: ${group.count} ${group.count === 1 ? 'cluster' : 'clusters'} (${pct}%)`}"], "Filter of the page's gallery. Component state.", "No (wraps).", "No."),
    ("17", "Three chemistry pages share one component", "`#/chemical-structure`, `#/chemical-classification`, `#/bioactivity-properties` (and `#/discovery`) all render DiscoveryPage with another `stageFocus`", "DiscoveryPage", "pages/DiscoveryPage.tsx",
     ["stageFocus"], "View of the sample. In the address.", "No.", "Three header strip items for one page component."),
    ("18", "Chemistry pages: open a cluster", "`Inspect <id>` (tables, 49 rows), `Inspect cluster <id>`, `Inspect molecule for cluster <id>` (a whole gallery card, built as a `role=\"button\"` element), and each point of the chemical-space scatter (a button-like SVG shape named `BGC <id>: MW <n> Da, QED <n>, ...`)", "DiscoveryPage, MoleculeGallery, ClustersWithoutStructure", "pages/DiscoveryPage.tsx",
     ["aria-label={`Inspect ${b.consolidated_id}`}"], "Cluster. Opens `#/bgcs/<id>`.", "No.", OPEN_CLUSTER),
    ("19", "BGC Explorer: table", "On each row: the row itself, a focusable control named `Inspect BGC <id>, <class>` (Enter or Space), then `Export <id> JSON` and `Inspect <id>` (three tab stops a row); pager Previous page | Next page (15 rows a page)", "BgcDataGrid", "components/explorer/BgcDataGrid.tsx",
     ["aria-label={`Inspect BGC ${bgc.consolidated_id}, ${bgc.consensus_class}", 'aria-label="Next page"'], "Cluster. The page of the table is component state.",
     "The table scrolls sideways by up to 247 px at 1280, 1440 and 1920 px alike. It depends on the rows shown: 247, 32, 240 and 0 px on the four table pages of the genome sample.", OPEN_CLUSTER),
    ("20", "BGC Explorer: filters", "Search BGC, gene, product, GCF | Filter by genomic scaffold (All Scaffolds (38) + 38) | Filter by biosynthetic class (All Biosynthetic Classes + 7) | Filter by consensus tier (All Consensus Tiers, multi_evidence (35), single_evidence (14)) | Filter by curated match label | Filter by curated match source | Filter by structure basis | slider Min MIBiG hit score (named `Minimum MIBiG hit score percentage`)",
     "FacetedFilters", "components/explorer/FacetedFilters.tsx", ['aria-label="Search BGC, gene, product, GCF"', 'type="range"'],
     "Filters of the cluster table. Shared through BgcDataContext; not in the address, lost on reload.", "No (grid).", "Class filter also in rows 9 and 22."),
    ("21", "Cluster page with no cluster selected", "Return to BGC Explorer", "VisualizerPage", "pages/VisualizerPage.tsx", ["Return to BGC Explorer"], "Back to the cluster list.", "No.", "Same destination as rows 3 and 23."),
    ("22", "GCF Network page", "Search BGC or GCF (with Clear search); select Filter by biosynthetic class; layout switch Orbits | Grid (named `Orbits: concentric orbit layout`, `Grid matrix layout`); node buttons with a details drawer whose button `Inspect BGC in Visualizer` opens the cluster; Explore BGCs in Table View → (when the sample has no family)", "GcfNetworkGraph", "components/network/GcfNetworkGraph.tsx",
     ['aria-label="Search BGC or GCF"', "Inspect BGC in Visualizer"], "Filter and selection inside one figure (component state), and a cluster (the drawer's button opens `#/bgcs/<id>`).", "No.",
     "Class filter (rows 9, 20); a fourth way to reach the BGC Explorer."),
    # ---- the cluster page ----
    ("23", "Cluster page: breadcrumb and Back", "Back button (named Back to BGC Explorer); beside it, as plain text and not as controls: BGC Explorer / <cluster id> and Cluster <i> of <n> in <sample id>", "VisualizerPage", "pages/VisualizerPage.tsx",
     ['aria-label="Back to BGC Explorer"', "Cluster {currentIndex + 1} of {bgcs.length} in {report.sample_id}"],
     "Cluster (shows it, leaves it). The only place the sample id is printed on this page; it scrolls away with the page.", "No (wraps).", "The cluster id and class are printed again in the track card's heading; `BGC Explorer` is also a header strip item (row 3), which opens the page the Back button opens."),
    ("24", "Cluster page: Prev / Next", "Prev BGC | Next BGC", "VisualizerPage", "pages/VisualizerPage.tsx", ['aria-label="Prev BGC: open the previous cluster"', 'aria-label="Next BGC"'],
     "Cluster. Opens `#/bgcs/<id>` with no tab in the address; the open tab is kept in component state.", "No.", "The track's Left and Right keys do the same (row 28). No control lists the clusters or jumps to one by name."),
    ("25", "Header strip item BGC Visualizer", "BGC Visualizer", "Navbar", "components/layout/Navbar.tsx", ["label: 'BGC Visualizer'"],
     "Cluster: opens the cluster that is selected in memory (the first one after a sample loads).", "In view on the genome sample (9 items); cut or hidden by the strip's overflow in a dataset with the Gene Prediction item (10 items, row 3).", "Its destination is the cluster page itself, which has no other entry in the strip."),
    ("26", "Cluster tabs `BGC inspection tabs`", STEPS5.replace("Step 1: BGC Mining", "Step 1: BGC Mining <count of tool predictions>").replace("Step 2: BGC Annotate", "Step 2: BGC Annotate <count of genes>").replace("Step 3: Chemical Structure", "Step 3: Chemical Structure <count of A domains, when above 0>") + " | Starship Machinery | MIBiG & FunBGCs Synteny",
     "VisualizerPage", "pages/VisualizerPage.tsx", ['aria-label="BGC inspection tabs"', "{tab.count !== undefined && ("],
     "View of the cluster. Component state: clicking a tab does **not** change the address; `?tab=` is read only when a link names it. `role=\"tab\"` buttons without tab panels or arrow keys.",
     "**At every width.** Content 1,810 to 1,852 px in a 1,216 px box (three clusters surveyed): the fifth tab is cut and the last two are off-screen. The strip starts 1,106 to 1,201 px down the page, below the organism panel, the breadcrumb, the track card and the CASSIS card.",
     "Its first five labels are the header strip's step items (row 3), stacked right under them once the page is scrolled to the tabs."),
    ("27", "Track card: zoom and export", "Zoom in genomic track | Zoom out genomic track | Reset zoom on genomic track | Export (PNG, SVG)", "GenomicTrackCanvas", "components/visualizer/GenomicTrackCanvas.tsx",
     ['aria-label="Zoom in genomic track"', 'aria-label="Reset zoom on genomic track"'], "Figure control. Component state.", "No.", "Export buttons also sit on the synteny figure and three dashboard figures."),
    ("28", "Track card: mini-map and keys", "Mini-Map (Click to navigate viewport); Shortcuts: Drag pan | + / - Zoom | 0 Reset | ← / → Prev / next BGC | On a gene: ← / → move, Enter select", "MiniMap, GenomicTrackCanvas", "components/visualizer/MiniMap.tsx",
     ["Mini-Map (Click to navigate viewport)"], "Figure control; the arrow keys also change the cluster.", "No.", "Second control for Prev / Next (row 24)."),
    ("29", "Track card: `Colour the genes by`", "Role | BGC Mining tools only", "GenomicTrackCanvas", "components/visualizer/GenomicTrackCanvas.tsx", ['aria-label="Colour the genes by"'],
     "Figure control. Component state, lost on reload.", "No (283 px, wraps).", "No."),
    ("30", "BGC Annotate tab: genes", "Search locus tag, gene name, product; per gene `Evidence of <locus tag>` (opens one drawer under the table); groups of BGC-level rows `<annotator> · <feature type>(<n> rows)`", "GeneRoleTable, BgcEvidenceRows", "components/annotation/GeneRoleTable.tsx",
     ['aria-label="Search locus tag, gene name, product"', "aria-label={`Evidence of ${gene.locus_tag}: ${isOpen ? 'close' : 'open'} what its summary rests on`}"],
     "Sub-view of a tab (which gene is open). Component state; a gene clicked on the track switches the page to this tab.", "The gene table scrolls sideways by 84 px.", "Same table on the BGC Annotate page of a Gene Prediction dataset (row 14)."),
    ("31", "CASSIS card", "CASSIS boundaries: <n> prediction(s) for <m> anchor gene(s) (disclosure)", "CassisBoundariesCard", "components/inspector/CassisBoundariesCard.tsx", ["aria-expanded={open}"], "Disclosure above the tabs. Component state.", "No.", "No."),
    ("32", "Chemical Structure tab: `Chemistry shown`", "Show: Curated compounds (<n>) | Predicted (superseded)", "CuratedChemistryPanel", "components/structure/CuratedChemistryPanel.tsx", ['aria-label="Chemistry shown"'],
     "Sub-view of a tab. Component state, lost on reload and on changing cluster. Third menu in the stack (rows 3, 26, this).", "No (wraps).", "No."),
    ("33", "Chemical Structure tab: disclosures and dialog", "All <n> recorded reasons | Details of <locus tag> | <n> Alts | Fullscreen (modal dialog) | link to the Synteny tab (`#/bgcs/<id>?tab=synteny`)", "CoreRouteTable, CatalyticDomainTable, ChemicalStructureViewer, AnalogHitBlock", "components/structure/AnalogHitBlock.tsx",
     ["{...bgcLinkProps(bgcId, 'synteny')}"], "Disclosures (component state) and one link to another tab (in the address).", "No.", "No."),
    ("34", "Bioactivity & Properties tab", "Six disclosures: Absorption (8) | Distribution (5) | Metabolism (13) | Excretion (3) | Toxicity (35) | General Properties (9); link to the Chemical Structure tab", "DeepPkProfileCard, CompoundPropertiesTable", "components/bioactivity/DeepPkProfileCard.tsx",
     ["<details key={section.category} open"], "Disclosures, open by default. Browser state.", "No.", "No."),
    ("35", "Synteny tab: `Reference of the synteny figure`", "Compare with: MIBiG (KnownClusterBlast) | MIBiG entries | FunBGCs (only the sources the cluster has); a select of entries when a source has several; Export", "SyntenySourceSwitch, EntryChooser", "components/inspector/SyntenySourceParts.tsx",
     ['aria-label="Reference of the synteny figure"', "aria-label={`${label} (${options.length})`}"], "Sub-view of a tab. Component state, lost on reload and on changing cluster.", "No (wraps).", "No."),
    ("36", "Starship Machinery tab: gene buttons", "A gene's locus tag as a button: selects the gene and switches the page to the BGC Annotate tab", "StarshipMachineryTab", "components/inspector/StarshipMachineryTab.tsx", ["onClick={() => onSelectGene(firstGene)}"],
     "Cluster view (moves the person to another tab). Component state.", "No.", "The track's gene arrows do the same."),
]


def locate(path, markers):
    lines = path.read_text(encoding="utf-8").split("\n")
    found = []
    for marker in markers:
        hits = [i + 1 for i, line in enumerate(lines) if marker in line]
        if not hits:
            sys.exit(f"marker not found in {path}: {marker!r} (the code changed: update the row)")
        found.append(hits[0] if marker is markers[0] else hits[-1])
    return f"{found[0]}" if len(found) == 1 or found[0] == found[-1] else f"{min(found)}-{max(found)}"


def cell(text):
    return str(text).replace("|", "\\|").replace("\n", " ")


def main():
    out = ["| # | Menu | Items, in order | Component (file: lines) | Level it controls, and where the choice is kept | Overflows? | Rendered again at |",
           "|---|---|---|---|---|---|---|"]
    assert all(any(row[0] == n for row in ROWS) for n in OPENS_A_CLUSTER)
    for number, name, items, component, file, markers, level, overflow, again in ROWS:
        where = locate(REPO / SRC / file, markers)
        if number in OPENS_A_CLUSTER:
            others = ", ".join(n for n in OPENS_A_CLUSTER if n != number)
            if again == OPEN_CLUSTER:
                again = f"Every other control that opens a cluster (rows {others}), and the track's arrow keys (row 28)."
            else:
                again = f"{again} It is one of the controls that open a cluster (the others: rows {others}; and the track's arrow keys, row 28)."
        out.append(f"| {number} | {cell(name)} | {cell(items)} | {cell(component)} (`{SRC}{file}`: {where}) | {cell(level)} | {cell(overflow)} | {cell(again)} |")
    table = "\n".join(out) + "\n"
    (REDESIGN / "inventory.md").write_text("# Navigation inventory of the current viewer\n\nGenerated by `tools/build_inventory.py`; the line numbers are read from the source.\n\n" + table, encoding="utf-8")
    proposal = REDESIGN / "proposal.md"
    start, end = "<!-- inventory:start -->", "<!-- inventory:end -->"
    if proposal.exists():
        text = proposal.read_text(encoding="utf-8")
        if start in text and end in text:
            head, rest = text.split(start, 1)
            _, tail = rest.split(end, 1)
            proposal.write_text(head + start + "\n" + table + end + tail, encoding="utf-8")
            print("proposal.md: inventory table replaced")
    print(f"{len(ROWS)} rows, all markers found; wrote inventory.md")


if __name__ == "__main__":
    main()
