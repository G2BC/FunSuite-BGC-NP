"""Constants and small helpers shared by the generators of the static mock-ups (build_mockups.py, build_dashboards.py).

The colours are the app's own (web/src/utils/colorScales.ts: CLASS_COLORS, ANNOTATION_ROLE_COLORS), each with a darker
tone used as an outline, so a swatch holds 3:1 against the surface by its outline even where its fill alone does not.
"""
import html
from pathlib import Path
from urllib.parse import quote

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "mockups" / "data"
OUT = ROOT / "mockups"

# Fill, then a darker tone used as the outline, so a swatch holds 3:1 against the surface by its outline even where its
# fill alone does not. The fills are the app's (web/src/utils/colorScales.ts: CLASS_COLORS, ANNOTATION_ROLE_COLORS). The app
# keeps a darker tone for each ROLE colour; the class colours have none, so a class takes the tone of the role colour of
# the same hue, and Alkaloid's (#a16207) is new.
CLASS_COLORS = {"PKS": ("#6366f1", "#4338ca"), "NRPS": ("#8b5cf6", "#6d28d9"), "Hybrid PKS-NRPS": ("#ec4899", "#be185d"),
                "Terpene": ("#10b981", "#047857"), "RiPP": ("#06b6d4", "#0e7490"), "Isocyanide": ("#f59e0b", "#b45309"),
                "Saccharide": ("#14b8a6", "#0f766e"), "Alkaloid": ("#eab308", "#a16207"), "Other": ("#64748b", "#334155")}
ROLES = {"scaffold_biosynthesis": ("Scaffold biosynthesis", "#6366f1", "#4338ca"), "tailoring": ("Tailoring", "#06b6d4", "#0e7490"),
         "precursor_biosynthesis": ("Precursor biosynthesis", "#8b5cf6", "#6d28d9"),
         "activation_processing": ("Activation / processing", "#14b8a6", "#0f766e"), "transport": ("Transport", "#f59e0b", "#b45309"),
         "regulation": ("Regulation", "#10b981", "#047857"), "resistance_immunity": ("Resistance / immunity", "#ec4899", "#be185d"),
         "other_enzymatic": ("Other enzymatic", "#3b82f6", "#1d4ed8"),
         "starship_machinery": ("Starship machinery (starfish family)", "#9333ea", "#6b21a8"),
         "te_derived": ("Transposable-element-derived", "#f43f5e", "#be123c"), "housekeeping_likely": ("Housekeeping (likely)", "#84cc16", "#4d7c0f"),
         "unknown_conserved": ("Unknown, conserved", "#94a3b8", "#475569"), "unknown": ("Unknown", "#64748b", "#334155")}
ROLE_BY_LABEL = {label: (key, fill, edge) for key, (label, fill, edge) in ROLES.items()}
# The steps of the catalogue (web/src/utils/steps.ts): slug, number, title. Gene Prediction is opt-in and carries no number here.
STEPS = [("bgc-mining", 1, "BGC Mining"), ("bgc-annotate", 2, "BGC Annotate"), ("chemical-structure", 3, "Chemical Structure"),
         ("chemical-classification", 4, "Chemical Classification"), ("bioactivity-properties", 5, "Bioactivity & Properties")]
GENE_PREDICTION = ("gene-prediction", None, "Gene Prediction")
# Two kinds of input, two sets of views. The kind is what the dataset records: metadata.input_from_step == "gene_prediction"
# is a Starship (the app's readsStepZeroOutput), anything else a genome.
# The views of ONE cluster: the five steps, then what only a cluster has. A Starship's cluster has no Starship Machinery
# view: the machinery belongs to the element and is on the Starship dashboard.
CLUSTER_VIEWS = {"genome": [("starship-machinery", None, "Starship Machinery"), ("synteny", None, "MIBiG & FunBGCs Synteny")],
                 "starship": [("synteny", None, "MIBiG & FunBGCs Synteny")]}
# The views of the WHOLE sample: a dashboard, and the lists a dashboard cannot hold.
WHOLE_VIEWS = {"genome": [("dashboard", None, "Dashboard"), ("clusters", None, "Clusters")],
               "starship": [("dashboard", None, "Dashboard"), ("genes", None, "Genes"), GENE_PREDICTION]}
# Drawn only for a genome that has them: compounds (a predicted structure or a curated compound) and gene cluster families.
OPTIONAL_GENOME_VIEWS = [("compounds", None, "Compounds"), ("gcf-network", None, "GCF Network")]
SCOPE_WORDS = {"genome": "Whole genome", "starship": "Whole Starship"}
VIEW_TITLES = {slug: title for slug, _, title in STEPS + CLUSTER_VIEWS["genome"] + WHOLE_VIEWS["genome"] + WHOLE_VIEWS["starship"] + OPTIONAL_GENOME_VIEWS}
TOOL_NAMES = {"antiSMASH_8": "antiSMASH"}
BAR_PAD = 24             # side padding of both bars, px (mockup.css)
VIEW_GAP = 2             # gap between two items of the view menu, px (mockup.css)
SCROLLBAR_ALLOWANCE = 17  # a media query counts a classic scrollbar as page width; the app measures the bar itself instead
ID_TAIL = 9              # characters of an id that are never cut (the end tells two ids apart)
DIVIDER = 13             # the divider of the view menu with its margins, px (mockup.css)
CURRENT_TRUE = ' aria-current="true"'
CURRENT_PAGE = ' aria-current="page"'

CHEVRON = '<svg class="chev" width="12" height="12" viewBox="0 0 12 12" aria-hidden="true"><path d="M2 4l4 4 4-4" fill="none" stroke="currentColor" stroke-width="1.6"/></svg>'
LEFT = '<svg width="12" height="12" viewBox="0 0 12 12" aria-hidden="true"><path d="M7.5 2.5L4 6l3.5 3.5" fill="none" stroke="currentColor" stroke-width="1.6"/></svg>'
RIGHT = '<svg width="12" height="12" viewBox="0 0 12 12" aria-hidden="true"><path d="M4.5 2.5L8 6 4.5 9.5" fill="none" stroke="currentColor" stroke-width="1.6"/></svg>'
BACK = '<svg width="12" height="12" viewBox="0 0 12 12" aria-hidden="true"><path d="M10 6H2.5M5.5 2.5L2 6l3.5 3.5" fill="none" stroke="currentColor" stroke-width="1.6"/></svg>'
MOON = '<svg width="14" height="14" viewBox="0 0 14 14" aria-hidden="true"><path d="M11.5 8.5A5 5 0 0 1 5.5 2.5a5 5 0 1 0 6 6z" fill="none" stroke="currentColor" stroke-width="1.4"/></svg>'
PULSE = '<svg width="14" height="14" viewBox="0 0 14 14" aria-hidden="true"><path d="M1 7h2.5l1.5-4 3 8 1.5-4H13" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linejoin="round"/></svg>'
FILE = '<svg width="13" height="13" viewBox="0 0 13 13" aria-hidden="true"><path d="M3 1.5h4.5L10 4v7.5H3z M7.5 1.5V4H10" fill="none" stroke="currentColor" stroke-width="1.2"/></svg>'
BRAND = ('<svg width="22" height="22" viewBox="0 0 22 22" aria-hidden="true"><path d="M1 5h7l3 3-3 3H1z" fill="#0e7490"/>'
         '<path d="M21 11h-7l-3 3 3 3h7z" fill="#6366f1"/><path d="M13 5h5l2 3-2 3h-5z" fill="#94a3b8"/></svg>')


def esc(value):
    return html.escape(str(value), quote=True)


def bp(n):
    return f"{n:,}"


def kb(start, end):
    return f"{(end - start + 1) / 1000:.1f} kb"


def address(sample_key, scope, view, query=""):
    """`#/s/<sample>/<cluster or all>/<view>?<query>`: every segment is percent-encoded on its own (a folder sample's `/` too)."""
    return f"#/s/{quote(sample_key, safe='')}/{quote(scope, safe='')}/{view}" + (f"?{query}" if query else "")


def swatch(colours, shape=""):
    fill, edge = colours
    if "sw-open" in shape:   # an outline only (a second cue beside the hue), in the theme's control colour
        fill, edge = "transparent", "var(--control)"
    return f'<i class="sw{shape}" style="background:{fill};border-color:{edge}"></i>'


def class_label(name):
    return f'<span class="cls">{swatch(CLASS_COLORS.get(name, CLASS_COLORS["Other"]))}{esc(name)}</span>'


def organism_words(sample):
    """Organism and strain as recorded; nothing when the record has none (never a placeholder)."""
    organism = (sample.get("organism") or "").strip()
    strain = (sample.get("strain") or "").strip()
    if organism in ("", "."):
        return esc(strain)
    return f"<em>{esc(organism)}</em>" + (f" {esc(strain)}" if strain else "")


def id_value(text, mono=True):
    """An id on one line. Its last characters are a part that never shrinks, so a long id is cut in the middle."""
    text = str(text)
    cls = "val mono" if mono else "val"
    if not mono or len(text) <= ID_TAIL + 6:   # words (not an id) are never split
        return f'<span class="{cls}"><span class="head">{esc(text)}</span></span>'
    return f'<span class="{cls}"><span class="head">{esc(text[:-ID_TAIL])}</span><span class="tail">{esc(text[-ID_TAIL:])}</span></span>'
