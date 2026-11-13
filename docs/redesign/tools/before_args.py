"""Print the JSON arguments of capture_before.js for one viewport.

Usage: python3 before_args.py <width> <height> <output dir> [all|core]
"""
import json
import sys

width, height, out_dir = int(sys.argv[1]), int(sys.argv[2]), sys.argv[3]
which = sys.argv[4] if len(sys.argv) > 4 else "all"

G = "Redulis_v2.2.1_nuclear_v6_final"
S = "ab5f1d891200/SSB001884.1"
G_BGC = "#/bgcs/BGC_003_Redu_c0002"
S_BGC = "#/bgcs/BGC_001_SSB001884.1"

core = [
    dict(id="01", slug="header-strip-genome", sample=G, route="#/bgc-mining", shot="header",
         what="Header strip with a genome sample open (9 items), on the BGC Mining page."),
    dict(id="02", slug="header-strip-genome-scrolled-to-end", sample=G, route="#/bgc-mining", stripEnd=True, shot="header",
         what="The same strip scrolled to its end: the first items leave the view."),
    dict(id="03", slug="header-strip-starship", sample=S, route="#/gene-prediction", shot="header",
         what="Header strip with a Starship sample open (10 items: the Gene Prediction item is added)."),
    dict(id="04", slug="header-strip-starship-on-cluster-page", sample=S, route=S_BGC, shot="header",
         what="The strip as the app leaves it on a cluster page: it scrolls itself to show BGC Visualizer."),
    dict(id="05", slug="cluster-page-top", sample=G, route=G_BGC, shot="top",
         what="Cluster page as it opens: the cluster's own tabs are below the fold."),
    dict(id="06", slug="cluster-tabs-under-header-strip", sample=G, route=G_BGC, tab=1, tabsStart=True, shot="tabs",
         what="Cluster tabs under the header strip: the five step labels form two menus, and the tab strip overflows."),
    dict(id="07", slug="cluster-tabs-scrolled-to-end", sample=G, route=G_BGC, tab=7, tabsEnd=True, shot="tabs",
         what="The cluster tab strip scrolled to its end (last tab open): the first tabs leave the view."),
    dict(id="08", slug="cluster-structure-three-menus", sample=S, route=S_BGC, tab=3, shot="tabs",
         what="Chemical Structure tab of a curated cluster: header strip, cluster tabs and the 'Show' switch stacked."),
    dict(id="09", slug="cluster-synteny-compare-with", sample=S, route=S_BGC, tab=7, shot="tabs",
         what="Synteny tab: the 'Compare with' switch under the two strips."),
    dict(id="10", slug="footer-step-list", sample=G, route=G_BGC, shot="footer",
         what="Footer: the list of steps once more, as text."),
    dict(id="11", slug="cluster-page-full", sample=G, route=G_BGC, tab=1, tabsStart=True, shot="full",
         what="The whole cluster page, top to bottom."),
]
context = [
    dict(id="12", slug="home-completed-runs", sample=G, route="#/", shot="top",
         what="Home page: the list of completed runs is where a sample is chosen."),
    dict(id="13", slug="bgc-mining-page", sample=G, route="#/bgc-mining", shot="top",
         what="BGC Mining page (the sample's overview)."),
    dict(id="14", slug="bgc-annotate-page", sample=G, route="#/bgc-annotate", shot="top",
         what="BGC Annotate page: one row per cluster, each opening the cluster page."),
    dict(id="15", slug="chemical-structure-page", sample=G, route="#/chemical-structure", shot="top",
         what="Chemical Structure page with its route filter buttons."),
    dict(id="16", slug="bgc-explorer", sample=G, route="#/bgcs", shot="top",
         what="BGC Explorer: six filter selects and the cluster table."),
]
scenes = core + (context if which == "all" else [])
print(json.dumps({"base": "http://127.0.0.1:8791", "width": width, "height": height, "outDir": out_dir, "scenes": scenes}))
