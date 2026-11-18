"""The sectioned, chart-first dashboards (pages f1 to f5): seven sections in the order the owner gave, each with its own
colour, each built from everything the real records hold for it.

  1 Gene Prediction (a Starship only)   2 Gene Annotation   3 BGC Prediction   4 BGC Annotation
  5 Chemical Structures                 6 Chemical Classification              7 Bioactivities, Pharmacokinetics and ADMET

Data: mockups/data/dash_<tag>.json (snapshot_dashboard_data.py), viz_<tag>.json (snapshot_viz_data.py), support_<tag>.json and
families_<tag>.json (snapshot_support_data.py), all copied from the server's own answers; and go_<tag>.json (snapshot_go_data.py),
the one file read from the evidence tables of the results tree, because the server serves no GO rows. Every count is a tally of those records; every drawing of a structure is the one the pipeline
made (PIKAChU), shown as an image. A chart is drawn only when its records exist; a section with nothing says so in one line.
Charts are HTML and inline SVG written by hand: the project has no chart library.
"""
import math
import re
from pathlib import Path
from urllib.parse import quote

import build_dashboards as d
import build_visual as v
from mock_common import CLASS_COLORS, ROLES, address, bp, class_label, esc

SECTIONS = {   # key: number, title, colour (each a 700-level tone: white text on it holds 4.5:1)
    "gp": (1, "Gene Prediction", "#7c3aed"), "ga": (2, "Gene Annotation", "#0e7490"), "bp": (3, "BGC Prediction", "#4338ca"),
    "ba": (4, "BGC Annotation", "#047857"), "cs": (5, "Chemical Structures", "#b45309"), "cc": (6, "Chemical Classification", "#be185d"),
    "bio": (7, "Bioactivities, Pharmacokinetics and ADMET", "#1d4ed8"),
}
LEVELS = {"E1": "var(--lv1)", "E2": "var(--lv2)", "E3": "var(--lv3)", "E4": "var(--lv4)", "E5": "var(--lv5)"}   # the stylesheet turns the scale round on a dark page
PLACES = {"Cytoplasm": "#64748b", "Nucleus": "#6366f1", "Extracellular": "#f59e0b", "Endoplasmic reticulum": "#10b981", "Cell membrane": "#ec4899",
          "Mitochondrion": "#ef4444", "Lysosome/Vacuole": "#8b5cf6", "Golgi apparatus": "#14b8a6", "Peroxisome": "#84cc16", "Plastid": "#a3a3a3"}
INTEGRITY = {"competent": ("Competent", "#047857"), "truncated_model": ("Truncated model", "#f59e0b"), "degraded": ("Degraded", "#dc2626"),
             "not_applicable": ("Not applicable", "#cbd5e1"), "not_assessed": ("Not assessed", "#e2e8f0")}
LABEL_TONES = {"S1": "#047857", "S2": "#34d399", "S3": "#f59e0b", "S4": "#94a3b8"}
ROUTES = {"A_ASSEMBLE": "#b45309", "A_PARTIAL": "#f59e0b", "B_HOMOLOGY": "#6366f1", "B_CLASS": "#94a3b8", "REVIEW": "#ec4899", "SKIP": "#cbd5e1"}
TOOL_TONES = {"antiSMASH": "#4338ca", "FunBGCeX": "#0e7490", "f-BGM": "#b45309", "ICSBGC": "#be185d", "CASSIS": "#047857"}
COMPOUND_TONES = ["#0e7490", "#c2410c", "#7c3aed", "#047857", "#be185d", "#1d4ed8"]
DOMAIN_TONES = {"KS": "#4338ca", "AT": "#0e7490", "DH": "#f59e0b", "ER": "#84cc16", "KR": "#ec4899", "ACP": "#64748b", "PCP": "#64748b", "PP": "#64748b", "cMT": "#8b5cf6",
                "C": "#ef4444", "A": "#10b981", "TE": "#0f172a", "TD": "#0f172a", "E": "#a855f7", "SAT": "#14b8a6", "PT": "#d97706", "R": "#0f172a"}
NAMING = {"input_annotation": "Input annotation", "N0_starship_component": "Starship component", "N0b_characterized_gene": "Characterized gene", "N1_enzyme_name": "Enzyme name (EC)",
          "N1b_syntenic_curated_name": "Syntenic curated name", "N2_core_architecture_name": "Core architecture", "N3_reference_name": "Reference name",
          "N4_family_name": "Family name", "N5_ko_definition": "KEGG ortholog", "N6_interpro_name": "InterPro entry", "none": "No name (hypothetical protein)"}
FLAG_WORDS = {"membership_support_weak": "Weak support for cluster membership", "housekeeping_candidate": "Housekeeping candidate", "e1_without_integrity_check": "E1 without an integrity check",
              "core_disagreement": "Detectors disagree on the core", "core_ml_only": "Core call from a learned model only", "possible_fused_gene_model": "Possibly a fused gene model",
              "dbd_motif_noncanonical": "Non-canonical DNA-binding motif", "transport_role_withheld": "Transport role withheld", "tm_unchecked": "Membrane topology unchecked"}
ADMET_GROUPS = [   # ADMET-AI's endpoints in the five letters of the acronym; the names are the tool's own keys
    ("Absorption", ["Caco2_Wang", "HIA_Hou", "PAMPA_NCATS", "Pgp_Broccatelli", "Bioavailability_Ma", "Lipophilicity_AstraZeneca", "Solubility_AqSolDB", "HydrationFreeEnergy_FreeSolv"]),
    ("Distribution", ["BBB_Martins", "PPBR_AZ", "VDss_Lombardo"]),
    ("Metabolism", ["CYP1A2_Veith", "CYP2C19_Veith", "CYP2C9_Veith", "CYP2D6_Veith", "CYP3A4_Veith", "CYP2C9_Substrate_CarbonMangels", "CYP2D6_Substrate_CarbonMangels", "CYP3A4_Substrate_CarbonMangels"]),
    ("Excretion", ["Half_Life_Obach", "Clearance_Hepatocyte_AZ", "Clearance_Microsome_AZ"]),
    ("Toxicity", ["AMES", "hERG", "DILI", "ClinTox", "Carcinogens_Lagunin", "LD50_Zhu", "Skin_Reaction", "NR-AR", "NR-AR-LBD", "NR-AhR", "NR-Aromatase", "NR-ER", "NR-ER-LBD",
                  "NR-PPAR-gamma", "SR-ARE", "SR-ATAD5", "SR-HSE", "SR-MMP", "SR-p53"]),
]
DEEPPK_ORDER = ["Absorption", "Distribution", "Metabolism", "Excretion", "Toxicity", "General Properties"]
CALLS = {"Safe": ("safe", "Safe"), "Toxic": ("toxic", "Toxic")}
CURATION = {   # the curation of a kept gene: short forms of the app's CURATION_WORDS (web/src/utils/genePrediction.ts), each with a colour
    "supported_rescue": ("Adopted by the rescue: the locus was empty, or the model ranked above the consensus", "#2563eb"), "single_source": ("Single-predictor model in an empty locus", "#9ca3af"),
    "homology_projected": ("Projected from a related species", "#65a30d"), "family_domain_choice": ("Chosen for its family domain", "#9333ea"),
    "host_recovered": ("Host model adopted", "#0ea5e9"), "host_corrected": ("Host model replaced the prediction", "#4338ca"),
    "host_confirmed": ("Host model agrees", "#c026d3"), "host_model_conflict": ("Host model outweighed by the prediction", "#475569"),
}
SOURCE_WORDS = {"host_models": "a host-genome model", "homology_projected": "a related-species projection"}   # the sources of a kept gene that are no predictor
ADMET_AUTHORS = {"Wang", "Hou", "NCATS", "Broccatelli", "Ma", "AstraZeneca", "AqSolDB", "FreeSolv", "Martins", "AZ", "Lombardo", "Veith", "CarbonMangels", "Obach", "Lagunin", "Zhu"}
MODEL_FLAGS = [   # the other flags of a kept gene (GENE_FLAG_WORDS of the app, shortened), each a row of the support figure when a gene carries it
    ("single_source", "Only predictor with a model here", "#f59e0b"), ("possible_truncation_at_lesion", "Possibly truncated at a lesion", "#ea580c"),
    ("lesion_in_intron", "Lesion in one of its introns", "#ca8a04"), ("boundary_partial", "Cut by the end of the sequence", "#64748b"),
    ("ambiguous_residues", "Codon with an ambiguity code", "#64748b"),
]
HOST_SUPPORT = {"host_confirmed", "host_recovered", "host_corrected"}   # weak_gene_model.HOST_SUPPORTED_CURATIONS
ALIGNMENT_STEPS = [(1, "a1", "1 to 9"), (10, "a2", "10 to 99"), (100, "a3", "100 or more")]   # css class of the shade (the stylesheet turns the scale round on a dark page)
WEAK_TONE = "#e11d48"
KIND_TONES = {"curated": "#0e7490", "predicted": "#b45309"}   # a curated compound; a predicted core scaffold
KIND_WORDS = {"curated": "Curated compound", "predicted": "Predicted core scaffold"}
MANY = 6   # up to six compounds each has its own colour and shape; above, the colour says the kind and the shape which compound of that kind
SHAPES = 8   # the shapes q0 to q7 of the stylesheet: with more compounds of one kind the shapes would repeat, so that kind keeps one mark
SECRETION = {"classical": "Classical secretion", "sp_retained": "Signal peptide retained", "targetp_only": "TargetP signal peptide only", "deeploc_extracellular_only": "DeepLoc Extracellular only",
             "topology_not_assessed": "Topology not assessed", "gpi_not_assessed": "GPI anchor not assessed", "not_secreted": "Not secreted"}   # the app's SECRETION_CLASS_WORDS
HELICES = [("0", 0, 0), ("1", 1, 1), ("2–6", 2, 6), ("7–11", 7, 11), ("12+", 12, 10 ** 6)]   # short heads: five columns and a total fit a third of the page at 1280 px
CAZY = {"GH": "Glycoside hydrolases", "GT": "Glycosyltransferases", "PL": "Polysaccharide lyases", "CE": "Carbohydrate esterases", "AA": "Auxiliary activities", "CBM": "Carbohydrate-binding modules"}
CAZY_CLASSES = {"carbohydrate_active_enzyme", "cazy_auxiliary_activity", "glycosyltransferase"}   # the three CAZy classes of the class map
SLIMS = {"goslim_yeast": "the yeast GO slim (SGD)", "goslim_generic": "the generic GO slim"}
GO_SPACES = {"biological_process": ("BP", "Biological process"), "molecular_function": ("MF", "Molecular function"), "cellular_component": ("CC", "Cellular component")}
P_STEPS = [(1e-5, "g4", "below 0.00001"), (1e-3, "g3", "below 0.001"), (1e-2, "g2", "below 0.01"), (1.0, "g1", "below 0.05")]   # the shade of an adjusted p-value


def scaffold_name(cluster_id):
    """A predicted structure has no name: it is the core scaffold of its cluster."""
    return f"{d.short_id(cluster_id)} scaffold"


def compound_marks(kinds):
    """The mark of each compound, as a function of an extra style and a title: its own colour and shape. With more than MANY compounds the
    colour says the kind (curated, predicted) and the shape which compound of that kind."""
    nth = [sum(1 for x in kinds[:k] if x == kind) for k, kind in enumerate(kinds)]
    crowded = {kind for kind in set(kinds) if kinds.count(kind) > SHAPES}

    def mark(k, style="", title=""):
        hover = f' title="{esc(title)}"' if title else ""
        if len(kinds) > MANY:
            shape = ("m0" if kinds[k] == "curated" else "m2") if kinds[k] in crowded else f"q{nth[k]}"
            return f'<i class="mk {shape}"{hover} style="{style}--c:{KIND_TONES[kinds[k]]}"></i>'
        return f'<i class="mk m{k % 3}"{hover} style="{style}--c:{COMPOUND_TONES[k % len(COMPOUND_TONES)]}"></i>'
    return mark


def compound_legend(names, kinds, mark):
    """Where the rows name the compounds: what the colour says. For a few compounds, each with its mark."""
    if len(kinds) > MANY:
        return '<p class="chart-keys">' + "".join(f'<span><i class="key" style="background:{KIND_TONES[k]}"></i>{KIND_WORDS[k]} {sum(1 for x in kinds if x == k)}</span>'
                                                   for k in KIND_TONES if k in kinds) + '<span>the shape of a mark says which</span></p>'
    return '<p class="chart-keys">' + "".join(f'<span>{mark(k)}{esc(nm)}</span>' for k, nm in enumerate(names)) + '</p>'


def symbol_legend(names, shown, mark):
    """Every compound with its own mark, for a chart whose marks carry no name."""
    return '<p class="chart-keys symbols">' + "".join(f'<span>{mark(k)}{esc(names[k])}</span>' for k in shown) + '</p>'
DB_TONES = {"IPR": "#0e7490", "PF": "#7c3aed"}   # the database of a family id: InterPro, Pfam


def class_labels():
    """The label of each protein class: the app's CLASS_LABELS (web/src/utils/annotationRecord.ts), a mirror of the class map's labels."""
    source = (Path(__file__).resolve().parents[3] / "web" / "src" / "utils" / "annotationRecord.ts").read_text(encoding="utf-8")
    block = source[source.index("export const CLASS_LABELS"):]
    block = block[: block.index("\n};")]
    return dict(re.findall(r"^\s+(\w+): '([^']*)',", block, flags=re.M))
POSITIVE = {"Inhibitor", "Substrate", "Absorbed", "Bioavailable", "Penetrable"}


def panel(title, body, span=4, unit="", rule_id=None, cls=""):
    if not body:
        return ""
    slug = "p-" + "".join(ch if ch.isalnum() else "-" for ch in title.lower())
    link = d.rule(rule_id) if rule_id else ""
    sub = f'<span class="p-unit">{unit}</span>' if unit else ""
    return (f'<section class="vpanel s{span} {cls}" aria-labelledby="{slug}"><header><h3 id="{slug}">{esc(title)}</h3>{link}{sub}</header>'
            f'<div class="p-body">{body}</div></section>')


def sect(key, stats, panels, lead="", empty=""):
    """One of the seven sections: its number and colour, its headline figures on the heading line, its panels."""
    number, title, colour = SECTIONS[key]
    figures = "".join(f'<span class="s-stat"><b>{value}</b> {esc(label)}</span>' for value, label in stats if value not in (None, ""))
    body = f'<div class="vgrid">{"".join(panels)}</div>' if any(panels) else ""
    note = f'<p class="s-empty">{empty}</p>' if empty and not body and not lead else ""
    return (f'<section class="sect" id="s-{key}" style="--sec:{colour}" aria-labelledby="h-{key}"><header class="sect-head"><span class="s-n" aria-hidden="true">{number}</span>'
            f'<h2 id="h-{key}">{esc(title)}</h2><div class="s-stats">{figures}</div></header>{lead}{body}{note}</section>')


def sect_nav(keys):
    links = "".join(f'<a href="#s-{k}" style="--sec:{SECTIONS[k][2]}"><span class="s-n" aria-hidden="true">{SECTIONS[k][0]}</span>{esc(SECTIONS[k][1])}</a>' for k in keys)
    return f'<nav class="sect-nav" aria-label="Sections of this dashboard">{links}</nav>'


def img(svg, alt, cls="mol"):
    return f'<img class="{cls}" src="data:image/svg+xml;charset=utf-8,{quote(svg)}" alt="{esc(alt)}" draggable="false">'


def keys_line(items):
    """A legend: [(label html, colour or css class)]"""
    return '<p class="chart-keys">' + "".join(f'<span><i class="key" style="background:{colour}"></i>{label}</span>' for label, colour in items) + '</p>'


def bars(caption, rows):
    """[(label html, count, colour)]"""
    return v.hbars(caption, rows) if rows else ""


def counted(values, names=None, tones=None, limit=None):
    rows = [(esc((names or {}).get(k, str(k))), n, (tones or {}).get(k)) for k, n in d.tally(values).items() if k not in (None, "")]
    return rows[:limit] if limit else rows


# ---------------------------------------------------------------- charts that are new here

def rings(name, parts):
    """Concentric arcs, the largest outside: a compact picture of a ranking, read from the numbered legend beside it."""
    parts = parts[:8]
    top = max((n for _, n, _ in parts), default=0) or 1
    arcs = []
    for i, (_, n, colour) in enumerate(parts):
        r = 62 - i * 7.5
        c = 2 * math.pi * r
        arcs.append(f'<circle cx="70" cy="70" r="{r}" fill="none" stroke="var(--tone-5)" stroke-width="5"/>'
                    f'<circle cx="70" cy="70" r="{r}" fill="none" stroke="{colour}" stroke-width="5" stroke-linecap="round" stroke-dasharray="{n / top * c * 0.75:.1f} {c:.1f}" transform="rotate(-90 70 70)"/>')
    words = ", ".join(f"{label} {n}" for label, n, _ in parts)
    total = sum(n for _, n, _ in parts)
    rows = "".join(f'<li><i class="key" style="background:{colour}"></i><span>{esc(label)}</span><b>{n}</b><span class="pct">{n / total:.0%}</span></li>' for label, n, colour in parts)
    return (f'<div class="donut-wrap"><div class="donut" role="img" aria-label="{esc(name)}: {esc(words)}"><svg width="140" height="140" viewBox="0 0 140 140" aria-hidden="true">{"".join(arcs)}</svg>'
            f'</div><ul class="keys">{rows}</ul></div>')


def columns(name, cols, tones, words, band=None):
    """Stacked columns on one scale, one for each item. cols: [(title, {key: count}, href, band colour)]"""
    top = max((sum(parts.values()) for _, parts, _, _ in cols), default=0) or 1
    out = []
    for title, parts, href, colour in cols:
        segs = "".join(f'<i style="height:{parts[k] / top * 100:.2f}%;background:{tones[k]}"></i>' for k in tones if parts.get(k))
        said = f'{title}: ' + ", ".join(f"{words[k]} {parts[k]}" for k in tones if parts.get(k))
        foot = f'<b style="background:{colour}"></b>' if colour else ""
        out.append(f'<a class="colbar" href="{esc(href)}" title="{esc(said)}" aria-label="{esc(said)}"><span>{segs}</span>{foot}</a>')
    present = [k for k in tones if any(parts.get(k) for _, parts, _, _ in cols)]
    return (f'<div class="cols" role="group" aria-label="{esc(name)}">{"".join(out)}</div>'
            + keys_line([(esc(words[k]), tones[k]) for k in present]) + (keys_line(band) if band else ""))


def xy(points, x_max, y_max, x_ticks, y_ticks, x_title, y_title, keys, fmt=lambda t: f"{t:g}"):
    """A scatter. points: [(x, y, fill, edge, open?, href or None, words)]"""
    marks = []
    for x, y, fill, edge, hollow, href, words in points:
        style = f'left:{x / x_max * 100:.2f}%;bottom:{y / y_max * 100:.2f}%;--c:{fill};--e:{edge}'
        cls = f'pt{" open" if hollow else ""}'
        marks.append(f'<a class="{cls}" href="{esc(href)}" style="{style}" aria-label="{esc(words)}" title="{esc(words)}"></a>' if href
                     else f'<span class="{cls}" style="{style}" title="{esc(words)}"></span>')
    xt = "".join(f'<span style="left:{t / x_max * 100:.1f}%">{fmt(t)}</span>' for t in x_ticks)
    yt = "".join(f'<span style="bottom:{t / y_max * 100:.1f}%">{fmt(t)}</span>' for t in y_ticks)
    return (f'<div class="scatter"><div class="y-ticks" aria-hidden="true">{yt}</div><div class="plot">{"".join(marks)}</div><div class="x-ticks" aria-hidden="true">{xt}</div>'
            f'<span class="y-title">{y_title}</span><span class="x-title">{x_title}</span></div>' + keys)


def radar(compounds, axes):
    """Each compound as a polygon over shared axes of 0 to 100 (its percentile among DrugBank's approved drugs)."""
    cx, cy, r = 180, 112, 78
    n = len(axes)

    def at(i, value):
        angle = -math.pi / 2 + 2 * math.pi * i / n
        return cx + math.cos(angle) * r * value / 100, cy + math.sin(angle) * r * value / 100
    grid = "".join('<polygon points="' + " ".join(f"{at(i, level)[0]:.1f},{at(i, level)[1]:.1f}" for i in range(n)) + '" fill="none" stroke="var(--line)" stroke-width="1"/>' for level in (25, 50, 75, 100))
    spokes = "".join(f'<line x1="{cx}" y1="{cy}" x2="{at(i, 100)[0]:.1f}" y2="{at(i, 100)[1]:.1f}" stroke="var(--line)"/>' for i in range(n))
    labels = ""
    for i, (label, _) in enumerate(axes):
        x, y = at(i, 122)
        anchor = "middle" if abs(x - cx) < 12 else ("start" if x > cx else "end")
        labels += f'<text x="{x:.1f}" y="{y + 4:.1f}" text-anchor="{anchor}" class="rl">{esc(label)}</text>'
    shapes, said = "", []
    for k, (name, values) in enumerate(compounds):
        tone = COMPOUND_TONES[k % len(COMPOUND_TONES)]
        pts = " ".join(f"{at(i, values[i])[0]:.1f},{at(i, values[i])[1]:.1f}" for i in range(n))
        shapes += f'<polygon points="{pts}" fill="{tone}" fill-opacity="0.12" stroke="{tone}" stroke-width="2" stroke-linejoin="round"/>'
        shapes += "".join(f'<circle cx="{at(i, values[i])[0]:.1f}" cy="{at(i, values[i])[1]:.1f}" r="3" fill="{tone}"/>' for i in range(n))
        said.append(f'{name}: ' + ", ".join(f"{axes[i][0]} {values[i]:.0f}" for i in range(n)))
    return (f'<svg class="radar" width="360" height="224" viewBox="0 0 360 224" role="img" aria-label="Percentile among approved drugs. {esc("; ".join(said))}">{grid}{spokes}{shapes}{labels}'
            f'<text x="{cx + 3}" y="{cy - r - 2}" class="rl small">100</text></svg>')


def bullets(compounds, rows):
    """One strip for each property: a mark for each compound, and the limit of the rule of five where the rule has one.

    rows: [(label, key, low, high, limit or None, format)]
    """
    out = []
    for label, key, low, high, limit, fmt in rows:
        marks = ""
        for k, (_, values) in enumerate(compounds):
            value = values.get(key)
            if value is None:
                continue
            x = min(100.0, max(0.0, (value - low) / (high - low) * 100))
            marks += f'<i class="mk m{k % 3}" style="left:{x:.1f}%;--c:{COMPOUND_TONES[k % len(COMPOUND_TONES)]}"></i>'
        line = f'<i class="limit" style="left:{(limit - low) / (high - low) * 100:.1f}%"><b>{limit:g}</b></i>' if limit is not None else ""
        numbers = " ".join(f'<span style="color:var(--text)">{fmt(values[key])}</span>' if values.get(key) is not None else "" for _, values in compounds)
        said = ", ".join(f"{name} {fmt(values[key])}" for name, values in compounds if values.get(key) is not None)
        out.append(f'<div class="bl-row" role="img" aria-label="{esc(label)}: {esc(said)}"><span class="bl-lab">{esc(label)}</span><span class="bl-track">{line}{marks}</span><span class="bl-num mono">{numbers}</span></div>')
    return f'<div class="bullets">{"".join(out)}</div>'


def property_matrix(caption, compounds, rows, mark):
    """One row for each compound, one strip for each property, with the limit of the rule of five where the rule has one.

    compounds: [(name, {key: value})]   rows: [(label, key, low, high, limit or None, format)]; a strip grows to hold the largest value.
    """
    head, scale = "", {}
    for label, key, low, high, limit, _ in rows:
        values = [v_[key] for _, v_ in compounds if v_.get(key) is not None]
        scale[key] = (low, max([high] + [x * 1.04 for x in values]))
        head += f'<th scope="col">{esc(label)}' + (f'<span class="pm-limit">limit {limit:g}</span>' if limit is not None else "") + '</th>'
    body = ""
    for k, (name, values) in enumerate(compounds):
        tds = ""
        for _, key, _, _, limit, fmt in rows:
            low, high = scale[key]
            value = values.get(key)
            if value is None:
                tds += '<td></td>'
                continue
            x = min(100.0, max(0.0, (value - low) / (high - low) * 100))
            line = f'<i class="limit" style="left:{(limit - low) / (high - low) * 100:.1f}%"></i>' if limit is not None else ""
            over = " over" if limit is not None and value > limit else ""
            tds += f'<td><span class="pm-track">{line}<i class="pm-bar{over}" style="width:{x:.1f}%"></i></span><span class="pm-v mono">{fmt(value)}</span></td>'
        body += f'<tr><th scope="row" title="{esc(name)}">{mark(k)}{esc(name)}</th>{tds}</tr>'
    return d.scroller(caption, f'<table class="pm"><caption class="sr-only">{esc(caption)}</caption><thead><tr><td></td>{head}</tr></thead><tbody>{body}</tbody></table>')


def icicle(name, paths, tone):
    """A hierarchy as columns, one for each level; a block is as tall as the number of compounds under it."""
    depth = max(len(p) for p in paths)
    cols = []
    for level in range(depth):
        prefixes = sorted({tuple(p[: level + 1]) for p in paths if len(p) > level and p[level]}, key=lambda t: [str(x) for x in t])
        blocks = ""
        for prefix in prefixes:
            n = sum(1 for p in paths if tuple(p[: level + 1]) == prefix)
            blocks += f'<div style="flex:{n} 0 0;--mix:{100 - level * 20}%" title="{esc(" › ".join(prefix))}: {n}"><span>{esc(prefix[-1])}</span><b>{n}</b></div>'
        cols.append(f'<div class="ic-col">{blocks}</div>')
    said = "; ".join(" › ".join(str(x) for x in p if x) for p in sorted({tuple(p) for p in paths}, key=str))
    busiest = max(len({tuple(p[: level + 1]) for p in paths if len(p) > level and p[level]}) for level in range(depth))
    return f'<div class="icicle" style="--tone:{tone};height:{max(112, busiest * 42)}px" role="img" aria-label="{esc(name)}: {esc(said)}">{"".join(cols)}</div>'


def fingerprint(caption, groups, compounds, cell, table_class="", mark=None):
    """Endpoints as columns grouped by category, one row for each compound. cell(compound index, endpoint) -> (css class, style, text, title)

    A category with few endpoints is narrower than its own name (Distribution over two columns): it gets one blank column as wide as the
    name needs, so every name is whole and none touches the next.
    """
    groups = [(group, names) for group, names in groups if names]
    step = 21 if "narrow" in table_class else 25   # a cell and the 1 px between cells
    pad = {group: max(0, round(len(group) * 7 + 12) - (len(names) * step + 4)) for group, names in groups}
    head1 = "".join(f'<th scope="colgroup" colspan="{len(names) + (1 if pad[group] else 0)}" class="fg"><span>{esc(group)}</span></th>' for group, names in groups)
    tall = min(250, max(len(label) for _, names in groups for label, _ in names) * 7 + 10)   # the names stand upright: the header is as tall as the longest
    head2 = "".join("".join(f'<th scope="col"{" class=first" if i == 0 else ""} title="{esc(label)}"><span>{esc(label)}</span></th>' for i, (label, _) in enumerate(names))
                    + (f'<td class="pad" style="width:{pad[group]}px"></td>' if pad[group] else "") for group, names in groups)
    body = ""
    for k, name in enumerate(compounds):
        tds = ""
        for group, names in groups:
            for i, (_, endpoint) in enumerate(names):
                cls, style, text, title = cell(k, endpoint)
                tds += f'<td class="{cls}{" first" if i == 0 else ""}" style="{style}" title="{esc(title)}">{text}</td>'
            tds += '<td class="pad"></td>' if pad[group] else ""
        dot = mark(k) if mark else f'<i class="mk m{k % 3}" style="--c:{COMPOUND_TONES[k % len(COMPOUND_TONES)]}"></i>'
        body += f'<tr><th scope="row" title="{esc(name)}">{dot}{esc(name)}</th>{tds}</tr>'
    return (f'<div class="scroll-x" role="region" aria-label="{esc(caption)}" tabindex="0"><table class="fp {table_class}" style="--head:{tall}px"><caption class="sr-only">{esc(caption)}</caption>'
            f'<thead><tr><td></td>{head1}</tr><tr><td></td>{head2}</tr></thead><tbody>{body}</tbody></table></div>')


def domain_strip(cores):
    """The domain architecture of each core enzyme that has one, as the tools recorded it, left to right."""
    rows = []
    for cluster_id, core in cores:
        names = [dom["name"].replace("PKS_", "").replace("AMP-binding", "A").replace("Condensation", "C").replace("Thioesterase", "TE").replace("PP-binding", "PP")
                 .replace("Epimerization", "E").replace("ACP_PCP", "ACP") for dom in core["domains"]]
        chips = "".join(f'<i style="--c:{DOMAIN_TONES.get(n.split("_")[0], "#94a3b8")}" title="{esc(dom["name"])}{(" (" + dom["subtype"] + ")") if dom.get("subtype") else ""}">{esc(n[:5])}</i>'
                        for n, dom in zip(names, core["domains"], strict=True))
        rows.append(f'<div class="dom-row"><span class="mono">{esc(d.short_id(cluster_id))}</span><span class="dom-class mono">{esc(core.get("canonical_class") or "")}</span>'
                    f'<span class="dom-chips" role="img" aria-label="{esc(" - ".join(names))}">{chips}</span></div>')
    return f'<div class="doms">{"".join(rows)}</div>' if rows else ""


def short_number(x):
    """A measured value in at most six characters."""
    if abs(x) >= 1e6:   # Deep-PK answers with values of any size for a structure far from its training set
        mantissa, exponent = f"{x:.1e}".split("e")
        return f"{mantissa}e{int(exponent)}"
    if abs(x) >= 1000:
        return f"{x:.0f}"
    return f"{x:.1f}" if abs(x) >= 100 else f"{x:.2f}".rstrip("0").rstrip(".")


def spans(name, rows, low, high):
    """Spans on one axis of the sequence. rows: [(label, start, end, colour, note)]"""
    step = d.tick_step(high - low)
    ticks, position = "", math.ceil(low / step) * step
    while position <= high:
        ticks += f'<span class="tick" style="left:{(position - low) / (high - low) * 100:.2f}%">{position / 1000:g} kb</span>'
        position += step
    body = "".join(f'<div class="sp-row"><span class="sp-lab">{label}</span><span class="sp-track"><i style="left:{(s - low) / (high - low) * 100:.2f}%;width:{max(0.6, (e - s) / (high - low) * 100):.2f}%;background:{colour}" '
                   f'title="{bp(s)} to {bp(e)}"></i></span><span class="sp-note mono">{note}</span></div>' for label, s, e, colour, note in rows)
    said = "; ".join(f"{label}: {bp(s)} to {bp(e)}" for label, s, e, _, _ in rows)
    return f'<div class="spans-chart" role="img" aria-label="{esc(name)}. {esc(said)}"><div class="sp-row"><span></span><div class="ruler" aria-hidden="true">{ticks}</div><span></span></div>{body}</div>'


def tool_bars(tools, evidence, total):
    """Gene models each tool of the strategy proposed and the kept genes that resulted from it, in the order the genes are made: the
    predictors, the consensus, the related-species projection, the host-genome models; then, after a rule, the two protein-evidence tools.

    tools: the summary's tools (genes_called, genes_kept, genes_supported: the app's table prints the same numbers). evidence: the counts
    MetaEuk and miniprot write in their run records of the Gene Prediction report (predictions, candidates); their models are never genes.
    A tool that failed or was not asked has no bar: the page's step line names a failure.
    """
    short = {"projection": "Projection", "host_curation": "Host models"}
    groups = []   # (label, full label, [(value, css class, title)], first of the evidence tools)
    for role in ("predictor", "consensus", "projection", "host_curation"):
        for p in tools:
            if p["role"] != role or p.get("state") != "answered" or p.get("genes_called") is None or not isinstance(p.get("genes_kept"), int):
                continue
            name = p["label"]
            first = {"predictor": f'{name}: {p["genes_called"]} gene models proposed', "consensus": f'{name}: {p["genes_called"]} models selected from the predictors\' transcripts',
                     "projection": f'{name}: {p["genes_called"]} projected models adopted', "host_curation": f'{name}: {p["genes_called"]} host models lifted onto the sequence'}[role]
            bars_ = [(p["genes_called"], "all", first), (p["genes_kept"], "kept", f'{name}: {p["genes_kept"]} kept genes resulted from it')]
            if isinstance(p.get("genes_supported"), int):
                bars_.append((p["genes_supported"], "sup", f'{name}: a host model agrees with {p["genes_supported"]} more kept genes'))
            groups.append((short.get(role, name), name, bars_, False))
    first = True
    for p in tools:
        if p["role"] != "protein_evidence" or p.get("state") != "answered":
            continue
        counts, bars_ = evidence.get(p["tool"]) or {}, []
        if p["tool"] == "metaeuk" and counts.get("predictions") is not None:
            bars_.append((counts["predictions"], "ev", f'MetaEuk: {counts["predictions"]:,} predictions from {counts.get("calls") or 0:,} calls; it selects the proteins miniprot aligns, and none of its models is a gene'))
        if p["tool"] == "miniprot":
            if counts.get("candidates") is not None:
                by_class = counts.get("alignments_by_class") or {}
                bars_.append((counts["candidates"], "ev", f'miniprot: {counts["candidates"]:,} candidate models from {counts.get("alignments") or 0:,} alignments, {by_class.get("intact", 0):,} of them intact; none of its models is a gene'))
            if isinstance(p.get("genes_supported"), int):
                bars_.append((p["genes_supported"], "sup", f'miniprot: an intact alignment supports {p["genes_supported"]} of the {total} kept genes'))
        if bars_:
            groups.append((p["label"], p["label"], bars_, first))
            first = False
    if not groups:
        return ""
    top = max(value for _, _, bars_, _ in groups for value, _, _ in bars_) or 1
    cols = "".join(f'<div class="vg{" ev-first" if sep else ""}" title="{esc(full)}"><div class="vb">' + "".join(f'<i class="{cls}" style="height:{value / top * 100:.1f}%;min-width:{len(bp(value))}ch" title="{esc(title)}"><b>{bp(value)}</b></i>'
                                                                                                             for value, cls, title in bars_) + f'</div><span>{esc(label)}</span></div>' for label, full, bars_, sep in groups)
    classes = {cls for _, _, bars_, _ in groups for _, cls, _ in bars_}
    legend = [("proposed (the consensus: selected; the host: lifted)", "all"), ("kept genes that resulted", "kept"), ("kept genes its evidence supports", "sup"), ("evidence models", "ev")]
    keys = "".join(f'<span><i class="key {cls}"></i>{esc(words)}</span>' for words, cls in legend if cls in classes)
    said = "; ".join(title for _, _, bars_, _ in groups for _, _, title in bars_)
    return d.scroller("Gene models by tool", f'<div class="vbars tools" style="--n:{len(groups)}" role="img" aria-label="{esc(said)}">{cols}</div><p class="chart-keys">{keys}</p>')


def alignment_tone(count):
    return next((tone for low, tone, _ in reversed(ALIGNMENT_STEPS) if count >= low), None)


def support_figure(support):
    """How each kept gene model is supported: the predictors that proposed it, the intact protein alignments, the host-genome model, its
    curation and its flags, one column for each gene, the weakest at the left; and the same genes counted on the two axes of the rule.

    Every value is the Gene Prediction report's; ``weak`` is the package's own reading of them (weak_gene_model.py): True, False or None
    (a count the report does not record: not assessed, never weak).
    """
    genes = (support or {}).get("genes") or []
    if not genes:
        return ""
    predictors = support.get("predictors") or []
    n = len(genes)
    order = sorted(genes, key=lambda g: (0 if g["weak"] else 1, g["predictors_agreeing"] if g["predictors_agreeing"] is not None else 99,
                                         -1 if g["protein_alignments_intact"] is None else g["protein_alignments_intact"], g["start"]))
    label_of = {p["tool"]: p["label"] for p in predictors}
    top = max([len(predictors)] + [g["predictors_agreeing"] or 0 for g in genes]) or 1

    def said(g):
        proposers = [label_of[t] for t in g["sources"] if t in label_of]
        others = [SOURCE_WORDS.get(t, t.replace("_", " ")) for t in g["sources"] if t not in label_of]
        made = ("proposed by " + ", ".join(proposers) if proposers else "proposed by no predictor") + ("; from " + " and ".join(others) if others else "")
        intact = g["protein_alignments_intact"]
        verdict = "weak gene model" if g["weak"] else ("not assessed: the report records no count" if g["weak"] is None else "not weak")
        return (f'{g["locus_tag"]}, {bp(g["start"])} to {bp(g["end"])}: {made}; ' + ("alignment count not recorded" if intact is None else f'{intact:,} intact protein alignment{"" if intact == 1 else "s"}')
                + (f'; {CURATION[g["curation"]][0].lower()}' if g.get("curation") in CURATION else "") + f"; {verdict}")

    def row(name, cells, cls="", title=""):
        hover = f' title="{esc(title)}"' if title else ""
        return f'<span class="sm-name"{hover}>{name}</span><div class="sm-row {cls}">{"".join(cells)}</div>'
    rows = [row(f'Gene model {d.rule("GP-18")}', [f'<i class="{"weak" if g["weak"] else "na" if g["weak"] is None else "ok"}" title="{esc(said(g))}"></i>' for g in order], "verdict")]
    rows.append(row("Predictors agreeing", ['<i class="na"></i>' if g["predictors_agreeing"] is None else
                                            f'<i style="height:{g["predictors_agreeing"] / top * 100:.0f}%" class="{"" if g["predictors_agreeing"] else "zero"}" title="{esc(said(g))}"></i>' for g in order], "steps",
                    "How many predictors proposed this very gene structure"))
    for p in predictors:
        rows.append(row(esc(p["label"]), [f'<i class="{"on" if p["tool"] in g["sources"] else ""}"></i>' for g in order], "dots"))
    rows.append('<span class="sm-gap"></span>')
    cells = []
    for g in order:
        intact = g["protein_alignments_intact"]
        tone = alignment_tone(intact) if intact else None
        cells.append('<i class="na"></i>' if intact is None else (f'<i class="on {tone}"></i>' if tone else '<i></i>'))
    rows.append(row("Intact protein alignments", cells, "", "Intact miniprot alignments that support the gene"))
    if support.get("host_models_status") == "used":
        rows.append(row("Host-genome model", [f'<i class="on" style="--c:{CURATION[g["curation"]][1]}"></i>' if g.get("curation") in HOST_SUPPORT or g.get("curation") == "host_model_conflict"
                                              or (g.get("curation") == "family_domain_choice" and g.get("host_source")) else '<i></i>' for g in order]))
    kinds = [k for k in CURATION if any(g.get("curation") == k for g in genes)]
    if kinds:
        rows.append(row("Curation", [f'<i class="on" style="--c:{CURATION[g["curation"]][1]}"></i>' if g.get("curation") in CURATION else '<i></i>' for g in order]))
    rows.append('<span class="sm-gap"></span>')
    for flag, words, tone in MODEL_FLAGS:
        if any(flag in g["flags"] for g in genes):
            rows.append(row(esc(words), [f'<i class="on" style="--c:{tone}"></i>' if flag in g["flags"] else '<i></i>' for g in order]))
    weak, unassessed = sum(1 for g in genes if g["weak"]), sum(1 for g in genes if g["weak"] is None)
    figures = (f'<p class="sm-stats"><span class="weak" title="One predictor proposed the model, and no intact protein alignment and no host-genome model supports it"><b>{weak}</b> weak</span>'
               f'<span class="ok" title="An intact protein alignment, two or more predictors or a host-genome model; or a model no predictor proposed"><b>{n - weak - unassessed}</b> not weak</span>'
               + (f'<span class="na" title="The report records no alignment count for the gene: not assessed, never weak"><b>{unassessed}</b> not assessed</span>' if unassessed else "") + '</p>')
    shades = "".join(f'<span><i class="key {tone}"></i>{words}</span>' for _, tone, words in ALIGNMENT_STEPS if any(alignment_tone(g["protein_alignments_intact"] or 0) == tone for g in genes))
    missing = any(g["protein_alignments_intact"] is None or g["predictors_agreeing"] is None for g in genes)
    legend = ('<p class="chart-keys"><b>Gene model</b><span><i class="key sm-weak"></i>weak</span>' + ('<span><i class="key sm-na"></i>not assessed</span>' if unassessed else "") + '</p>'
              '<p class="chart-keys"><b>Intact protein alignments</b>' + shades + ('<span><i class="key sm-na"></i>count not recorded</span>' if missing else "") + '</p>'
              + ('<p class="chart-keys"><b>Curation</b>' + "".join(f'<span><i class="key" style="background:{CURATION[k][1]}"></i>{esc(CURATION[k][0])}</span>' for k in kinds) + '</p>' if kinds else ""))
    matrix = (f'<div class="support" role="img" aria-label="{n} kept genes, the weakest at the left, one column for each gene: {weak} weak, {n - weak - unassessed} not weak'
              + (f", {unassessed} not assessed" if unassessed else "") + f'">{"".join(rows)}</div>')
    # the same genes on the two axes of the rule: predictors that agree, intact protein alignments
    columns_ = [("None", lambda g: g["protein_alignments_intact"] == 0), ("1 or more", lambda g: (g["protein_alignments_intact"] or 0) > 0)]
    if any(g["protein_alignments_intact"] is None for g in genes):
        columns_.append(("Not recorded", lambda g: g["protein_alignments_intact"] is None))
    levels_ = list(range(top, -1, -1)) + ([None] if any(g["predictors_agreeing"] is None for g in genes) else [])   # None: the report records no count
    biggest = max(sum(1 for g in genes if g["predictors_agreeing"] == k and test(g)) for k in levels_ for _, test in columns_) or 1
    body = ""
    for k in levels_:
        tds = ""
        for words, test in columns_:
            here = [g for g in genes if g["predictors_agreeing"] == k and test(g)]
            flagged = sum(1 for g in here if g["weak"])
            cls = "weak" if flagged else ("hot" if len(here) / biggest > 0.55 else "")
            agreeing = "predictor count not recorded" if k is None else f'{k} predictor{"" if k == 1 else "s"} agreeing'
            title = f'{agreeing}, intact protein alignments {words.lower()}: {len(here)} gene{"" if len(here) == 1 else "s"}' + (f", {flagged} of them weak" if flagged else "")
            rest = len(here) - flagged   # a gene of the weak cell that a host-genome model backs is not weak
            shown = (f'{flagged}<span class="rest" title="not weak: a host-genome model backs the gene"> + {rest}</span>' if flagged and rest else (len(here) or ""))
            tds += f'<td class="{cls}" style="--h:{len(here) / biggest * 100:.0f}%" title="{esc(title)}">{shown}</td>'
        body += f'<tr><th scope="row">{"n/r" if k is None else k}</th>{tds}</tr>'
    grid = ('<div class="smap"><table class="heat smap-t"><caption>Kept genes by predictors agreeing (rows) and by intact protein alignments (columns)</caption>'
            f'<thead><tr><td></td>{"".join(f"<th scope=col>{esc(words)}</th>" for words, _ in columns_)}</tr></thead><tbody>{body}</tbody></table></div>')
    return f'{figures}<div class="support-wrap">{matrix}{grid}</div>{legend}'


def family_chart(name, rows, tones, words, legend=True):
    """Families or classes as rows: the id in the colour of its database, the description, and the genes as a stacked bar.

    rows: [(id or None, description html, {key: count}, note html)]: the first key of ``tones`` is the cluster, the others the rest of the
    element; the number at the end is the cluster's, with "of N" when the element holds more. The note stands in place of a bar that
    would be empty.
    """
    top = max((sum(parts.values()) for _, _, parts, _ in rows), default=0) or 1
    here = next(iter(tones))
    out = []
    for family, description, parts, note in rows:
        prefix = re.match(r"[A-Z]+", family).group(0) if family and re.match(r"[A-Z]+", family) else ""
        chip = f'<span class="fam-id mono" style="--c:{DB_TONES.get(prefix, "#475569")}">{esc(family)}</span>' if family else ""
        segs = "".join(f'<i style="width:{parts[k] / top * 100:.2f}%;background:{tones[k]}" title="{esc(words[k])}: {parts[k]}"></i>' for k in tones if parts.get(k))
        total = sum(parts.values())
        if total:
            said = ", ".join(f"{words[k]} {parts[k]}" for k in tones if parts.get(k))
            count = f'<b>{parts.get(here, 0)}</b>' + (f'<span class="of">of {total}</span>' if total > parts.get(here, 0) else "")
            bar = f'<span class="st-bar" role="img" aria-label="{esc(said)}">{segs}</span><span class="fam-n">{count}</span>'
        else:
            bar = f'<span class="fam-note">{note}</span>'
        out.append(f'<div class="fam-row"><span class="fam-lab{"" if family else " plain"}">{chip}<span class="fam-name">{description}</span></span>{bar}</div>')
    present = [k for k in tones if any(parts.get(k) for _, _, parts, _ in rows)]
    keys = "".join(f'<span><i class="key" style="background:{tones[k]}"></i>{esc(words[k])} {sum(parts.get(k, 0) for _, _, parts, _ in rows)}</span>' for k in present)
    return f'<div class="fam" aria-label="{esc(name)}">{"".join(out)}</div>' + (f'<p class="chart-keys">{keys}</p>' if keys and legend else "")


# ---------------------------------------------------------------- panels in rows, and the charts of the gene families

def flow(items):
    """Panels in rows of twelve columns, in the order given. items: [(title, body, unit, rule id, span)]; an item with no body is left out.

    A row that does not fill is stretched over the twelve columns; one small panel left alone shares the row before it.
    """
    items = [item for item in items if item and item[1]]
    rows, row = [], []
    for item in items:
        if row and sum(x[4] for x in row) + item[4] > 12:
            rows.append(row)
            row = []
        row.append(item)
    if row:
        rows.append(row)
    for i in range(1, len(rows)):   # three small panels and then one alone: two rows of two
        if len(rows[i]) == 1 and rows[i][0][4] <= 4 and len(rows[i - 1]) == 3 and all(x[4] == 4 for x in rows[i - 1]):
            rows[i - 1], rows[i] = rows[i - 1][:2], [rows[i - 1][2], rows[i][0]]
    out = []
    for row in rows:
        spans = [x[4] for x in row]
        for i in range(12 - sum(spans)):
            spans[i % len(spans)] += 1
        out += [panel(title, body, span, unit, rule_id) for (title, body, unit, rule_id, _), span in zip(row, spans, strict=True)]
    return out


def count(n, word, plural=None):
    return f"{bp(n)} {word if n == 1 else plural or word + 's'}"


def figures(items):
    """A line of figures above a chart: [(number, words)]"""
    return '<p class="p-figs">' + "".join(f'<span><b>{value}</b> {esc(words)}</span>' for value, words in items if value is not None) + '</p>'


def cross_table(caption, rows, cols, value, corner):
    """Counts by two readings of the same genes, with the total of each row and column; a cell is shaded by its share of its row.

    rows, cols: [(key, label html)]
    """
    head = "".join(f'<th scope="col">{label}</th>' for _, label in cols) + '<th scope="col" class="tot">All</th>'
    body = []
    for row_key, row_label in rows:
        total = sum(value(row_key, col_key) for col_key, _ in cols)
        cells = "".join(f'<td class="{"hot" if total and value(row_key, col_key) / total > 0.42 else ""}" style="--h:{min(100, value(row_key, col_key) / (total or 1) * 150):.0f}%">{bp(value(row_key, col_key)) if value(row_key, col_key) else ""}</td>'
                        for col_key, _ in cols)
        body.append(f'<tr><th scope="row">{row_label}</th>{cells}<td class="tot">{bp(total)}</td></tr>')
    foot = ("".join(f'<td class="tot">{bp(sum(value(row_key, col_key) for row_key, _ in rows))}</td>' for col_key, _ in cols)
            + f'<td class="tot">{bp(sum(value(row_key, col_key) for row_key, _ in rows for col_key, _ in cols))}</td>')
    return (f'<div class="scroll-x" role="region" aria-label="{esc(caption)}" tabindex="0"><table class="cross"><caption class="sr-only">{esc(caption)}</caption>'
            f'<thead><tr><th scope="col" class="corner">{corner}</th>{head}</tr></thead><tbody>{"".join(body)}</tbody><tfoot><tr><th scope="row">All</th>{foot}</tr></tfoot></table></div>')


def topology_item(genes):
    """Membrane helices against the secretion class: one table in place of two lists, because the two readings explain each other."""
    read = [g for g in genes if g.get("secretion")]
    if not read:
        return None
    cols = [(i, label) for i, (label, low, high) in enumerate(HELICES) if any(g.get("tm_count") is not None and low <= g["tm_count"] <= high for g in read)]
    if any(g.get("tm_count") is None for g in read):
        cols.append((None, "Not assessed"))
    rows = [(k, esc(words)) for k, words in SECRETION.items() if any(g["secretion"] == k for g in read)]
    if len(rows) < 2 and len(cols) < 2:
        return None

    def column(g):
        return None if g.get("tm_count") is None else next(i for i, (_, low, high) in enumerate(HELICES) if low <= g["tm_count"] <= high)
    cell = {}
    for g in read:
        cell[(g["secretion"], column(g))] = cell.get((g["secretion"], column(g)), 0) + 1
    anchored = sum(1 for g in read if g.get("gpi_proxy") == "positive")
    body = (cross_table("Genes by secretion class and by the number of transmembrane helices", rows, cols, lambda r, c: cell.get((r, c), 0), "Secretion class <span>membrane helices</span>")
            + (figures([(anchored, "with a GPI anchor by the proxy")]) if anchored else ""))
    return ("Transmembrane and secreted proteins", body, "genes; a column is the number of membrane helices, a row the secretion class; shading is the share of the row", "BA-25", 4)


def protein_class_item(genes, span=4):
    classes = d.tally(g["protein_class"] for g in genes if g.get("protein_class"))
    if not classes:
        return None
    labels_ = class_labels()
    class_role = {c: d.tally(g["role"] for g in genes if g.get("protein_class") == c) for c in classes}
    rows = [(esc(labels_.get(c, c.replace("_", " "))), k, ROLES.get(next(iter(class_role[c])), (None, None))[1]) for c, k in list(classes.items())[:12]]
    return ("Protein class", bars("Genes by protein class; the bar takes the colour of the role the class gives", rows), f"the {len(rows)} most frequent of {len(classes)}; colour is the role", None, span)


def integrity_item(genes):
    parts = [(INTEGRITY[k][0], c, INTEGRITY[k][1], INTEGRITY[k][0]) for k, c in d.tally(g["integrity"] for g in genes if g.get("integrity") in INTEGRITY).items()]
    assessed = any(g.get("integrity") in ("competent", "degraded", "truncated_model") for g in genes)   # a chart only when a residue check read some gene
    return ("Catalytic integrity", v.donut("Genes by catalytic integrity", parts, sum(c for _, c, _, _ in parts), "genes"), "genes", "BA-9", 4) if parts and assessed else None


def grouped(genes, key, inside=None):
    """{group: {part: genes}}, the largest group first. With ``inside`` (the genes of a Starship's cluster) the parts are the cluster and the rest."""
    out = {}
    for g in genes:
        parts = out.setdefault(key(g), {})
        part = "genes" if inside is None else "cluster" if g["locus_tag"] in inside else "rest"
        parts[part] = parts.get(part, 0) + 1
    return dict(sorted(out.items(), key=lambda item: (item[0] is None, -sum(item[1].values()), str(item[0]))))


def split_tones(tone, inside):
    """The colours and the words of a bar: one part for a genome, the cluster and the rest of the element for a Starship."""
    if inside is None:
        return {"genes": tone}, {"genes": "Genes"}
    return {"cluster": tone, "rest": "#cbd5e1"}, {"cluster": "In the cluster", "rest": "Elsewhere on the element"}


def members(tally, limit=7):
    """The families of a group, the most frequent first, as a line under its name."""
    shown = list(tally.items())[:limit]
    more = f' · and {len(tally) - limit} more' if len(tally) > limit else ""
    return '<span class="fam-sub mono">' + " · ".join(f'{esc(k)}{f" ×{n}" if n > 1 else ""}' for k, n in shown) + f'{esc(more)}</span>'


def enzyme_items(genes, families, inside=None):
    """The four charts of the gene families a cluster's chemistry rests on, each from the gene summaries: precursor and tailoring enzymes,
    CAZymes, P450s, peptidases. inside: the locus tags of a Starship's cluster, or None for a genome (every annotated gene is a cluster gene)."""
    families = families or {}
    labels_ = class_labels()
    word = lambda k: (lambda w: w[0].upper() + w[1:])(labels_.get(k, k.replace("_", " ")))  # noqa: E731
    items = []
    # precursor and tailoring enzymes, by enzyme class
    makers = [g for g in genes if g.get("role") in ("tailoring", "precursor_biosynthesis")]
    if makers:
        by_class = grouped(makers, lambda g: g.get("protein_class"))
        first = [k for k in by_class if any(g["role"] == "precursor_biosynthesis" and g.get("protein_class") == k for g in makers)]   # a class with a precursor enzyme is always a row
        shown = first + [k for k in by_class if k not in first][:10 - len(first)]
        if inside is None:
            tones = {r: ROLES[r][1] for r in ("precursor_biosynthesis", "tailoring")}
            rows = [(esc(word(k)) if k else "No protein class", d.tally(g["role"] for g in makers if g.get("protein_class") == k)) for k in shown]
            body = v.stacked("Precursor and tailoring enzymes by enzyme class", rows, tones, {r: ROLES[r][0] for r in tones})
        else:
            tones, words = split_tones(ROLES["tailoring"][1], inside)
            split = grouped(makers, lambda g: (g.get("protein_class"), g.get("role")), inside)
            rows = [(None, (esc(word(k)) if k else "No protein class") + (' <span class="fam-old">precursor biosynthesis</span>' if role == "precursor_biosynthesis" else ""), parts, "") for (k, role), parts in split.items()]
            body = family_chart("Precursor and tailoring enzymes by enzyme class", rows, tones, words)
        items.append(("Precursor and tailoring enzymes", body, f"{count(len(makers), 'gene')} of the two roles, by enzyme class" + (f"; {len(shown)} of {len(by_class)} classes: those with a precursor enzyme, then the most frequent" if len(by_class) > len(shown) else ""), "BA-11", 4))
    # CAZymes: the three CAZy classes of the class map, by CAZy class, with the families dbCAN recorded
    served = families.get("cazy_families") or {}

    def cazy_family(g):
        named = [f for f in [g.get("subclass") or ""] + list(served.get(g["locus_tag"], [])) if re.match(r"(GH|GT|PL|CE|AA|CBM)\d", f)]
        return named[0] if named else {"glycosyltransferase": "GT", "cazy_auxiliary_activity": "AA"}.get(g["protein_class"])
    cazymes = [g for g in genes if g.get("protein_class") in CAZY_CLASSES]
    if cazymes:
        tones, words = split_tones("#0d9488", inside)
        prefix = lambda g: re.match(r"[A-Z]+", cazy_family(g)).group(0) if cazy_family(g) else None  # noqa: E731
        rows = []
        for k, parts in grouped(cazymes, prefix, inside).items():
            named = d.tally(cazy_family(g) for g in cazymes if prefix(g) == k and cazy_family(g) != k)
            bare = sum(1 for g in cazymes if prefix(g) == k and cazy_family(g) == k)
            line = (members(named) if named else "") + (f'<span class="fam-sub">{"; " if named else ""}{bare} with no family in the gene summary</span>' if bare else "")
            rows.append((k, esc(CAZY.get(k, "CAZy class not recorded")) + line, parts, ""))
        items.append(("CAZymes", family_chart("Carbohydrate-active enzymes by CAZy class", rows, tones, words, legend=inside is not None),
                      f"{count(len(cazymes), 'gene')} of a CAZy class, by class; under each, its families (dbCAN)", "BA-22", 4))
    # P450s, by PANTHER family
    p450 = [g for g in genes if g.get("protein_class") == "cytochrome_p450"]
    if p450:
        tones, words = split_tones(ROLES["tailoring"][1], inside)
        names = families.get("panther_names") or {}
        family_of = lambda g: (g.get("subclass") or "").split(":")[0] or None  # noqa: E731
        rows = []
        for k, parts in list(grouped(p450, family_of, inside).items())[:8]:
            subs = len({g["subclass"] for g in p450 if family_of(g) == k and ":" in (g.get("subclass") or "")})
            line = f'<span class="fam-sub">{count(subs, "subfamily", "subfamilies")}</span>' if subs else ""
            rows.append((k, (esc((names.get(k) or {}).get("name") or "") if k else "No PANTHER family recorded") + line, parts, ""))
        release = next((x.get("release") for x in names.values() if x.get("release")), None)
        items.append(("P450", family_chart("Cytochromes P450 by PANTHER family", rows, tones, words, legend=inside is not None),
                      f"{count(len(p450), 'cytochrome P450', 'cytochromes P450')} by PANTHER family" + (f" (PANTHER {esc(release)})" if release else "") + ": a grouping, not a CYP name", "BA-27", 4))
    # peptidases, by MEROPS catalytic type
    peptidases = [g for g in genes if g.get("protein_class") == "peptidase"]
    if peptidases:
        tones, words = split_tones(ROLES["other_enzymatic"][1], inside)
        recorded = families.get("merops_families") or {}
        kind_of = lambda g: (g.get("subclass") or "")[:1] or None  # noqa: E731
        rows = []
        for k, parts in grouped(peptidases, kind_of, inside).items():
            named = d.tally(g["subclass"] for g in peptidases if kind_of(g) == k and g.get("subclass"))
            said = next((recorded[f].get("catalytic_type") for f in named if (recorded.get(f) or {}).get("catalytic_type")), None)
            rows.append((k, (esc(f"{said.capitalize()} peptidases") if said else esc(f"Catalytic type {k}") if k else "No MEROPS family recorded") + (members(named) if named else ""), parts, ""))
        release = next((x.get("release") for x in recorded.values() if x.get("release")), None)
        items.append(("MEROPS", family_chart("Peptidases by MEROPS catalytic type", rows, tones, words, legend=inside is not None),
                      f"{count(len(peptidases), 'peptidase')} by catalytic type; under each, its MEROPS families" + (f" (release {esc(release)})" if release else ""), "BA-28", 4))
    return items


def virulence_item(genes, viz):
    """The virulence axis, filtered: only the genes the run itself grades ``supported`` are charted; the weaker claims are counted, not drawn."""
    read = [g for g in genes if g.get("virulence_block")]
    claimed = [g for g in read if g["virulence"] in ("supported", "candidate")]
    supported = [g for g in read if g["virulence"] == "supported"]
    if not claimed:
        return None
    backed = [g for g in claimed if {"curated_reference", "family"} & set(g.get("virulence_kinds") or [])]
    negative = sum(1 for g in read if g["virulence"] == "tested_negative")
    funnel = bars("Genes by the strength of their virulence evidence", [("With a virulence claim", len(claimed), "#fb7185"), ("With a curated reference or a virulence family", len(backed), "#e11d48"),
                                                                      ("Supported", len(supported), "#9f1239")])
    body = funnel
    if supported:
        level = ", ".join(d.tally(g["virulence_block"].get("association_level") for g in supported if g["virulence_block"].get("association_level")))
        by_family = {}
        for g in supported:
            parts = by_family.setdefault(g["virulence_block"].get("predicted_virulence_role") or "Family not recorded", {})
            part = "classical" if g.get("secretion") == "classical" else "other"
            parts[part] = parts.get(part, 0) + 1
        rows = [(esc(k), parts) for k, parts in sorted(by_family.items(), key=lambda item: -sum(item[1].values()))]
        body += (f'<h4 class="sub-h">The {len(supported)} supported genes{f" (level {esc(level)})" if level else ""}, by virulence family</h4>'
                 + v.stacked("Supported virulence genes by family", rows, {"classical": "#9f1239", "other": "#fda4af"}, {"classical": "Classically secreted", "other": "Not classically secreted"}))
    left_out = [(bp(len(claimed) - len(supported)), "candidates not charted")] + ([(bp(negative), "tested, no virulence phenotype")] if negative else [])
    body += figures(left_out)
    host = ((viz.get("reconciliation") or {}).get("virulence") or {}).get("host_context")
    return ("Virulence axis", body, "genes" + (f"; host context {esc(host)}" if host else "") + "; only the supported genes are charted by family", "VX-5", 4)


def whole_bar(name, parts):
    """One whole split into parts: a single bar and, under it, each part with its number. parts: [(label, count, colour)]"""
    parts = [part for part in parts if part[1]]
    segs = "".join(f'<i style="flex:{n} 0 0;background:{colour}" title="{esc(label)}: {n}"></i>' for label, n, colour in parts)
    said = ", ".join(f"{label} {n}" for label, n, _ in parts)
    return f'<div class="whole-bar" role="img" aria-label="{esc(name)}: {esc(said)}">{segs}</div>' + keys_line([(f'{esc(label)} {n}', colour) for label, n, colour in parts])


def resistance_item(genes, clusters, viz):
    """Self resistance as a summary: how many clusters hold a candidate, by class, and what the candidate genes are. A candidate is a gene
    of a cluster with a further copy of the same conserved single-copy marker outside every cluster. The genes themselves, with their
    marker, copies and place, are in the views of each cluster: a dashboard lists none of them."""
    candidates = [g for g in genes if (g.get("self_resistance") or {}).get("candidate")]
    if not candidates:
        return None
    holders = {g["cluster"] for g in candidates}
    run = (viz.get("reconciliation") or {}).get("resistance") or {}
    matched = (run.get("candidates_by_target_panel_status") or {}).get("matched")
    body = figures([(len(candidates), "candidate genes"), (f"{len(holders)} of {len(clusters)}", "clusters"),
                    (sum(1 for g in candidates if g["self_resistance"].get("in_core_extent")), "inside a core extent"), (matched, "in a documented target family")])
    if len(clusters) > 1:
        rows = []
        for name, members_ in d.classes_in_order(clusters):
            held = sum(1 for c in members_ if c["id"] in holders)
            rows.append((None, class_label(name), {"with": held, "without": len(members_) - held}, ""))
        body += ('<h4 class="sub-h">Clusters with a candidate, by class</h4><div class="fam-wide">'
                 + family_chart("Clusters with a self-resistance candidate, by class", rows, {"with": "var(--sec)", "without": "#cbd5e1"}, {"with": "With a candidate", "without": "Without"}) + '</div>')
    roles = d.tally(g["role"] for g in candidates if g.get("role"))
    body += (f'<h4 class="sub-h">The {count(len(candidates), "candidate gene")}, by role</h4>'
             + whole_bar("Candidate genes by role", [(ROLES[r][0], n, ROLES[r][1]) for r, n in roles.items() if r in ROLES]))
    outside = [g["self_resistance"].get("copies_outside_bgc") for g in candidates if g["self_resistance"].get("copies_outside_bgc") is not None]
    if outside:
        steps = [("One", sum(1 for x in outside if x == 1), "#065f46"), ("Two", sum(1 for x in outside if x == 2), "#10b981"), ("Three or more", sum(1 for x in outside if x >= 3), "#a7f3d0")]
        body += '<h4 class="sub-h">By the copies of their marker outside every cluster</h4>' + whole_bar("Candidate genes by the copies of their marker outside every cluster", steps)
    return ("Self resistance", body, "clusters and genes; a candidate is a gene of a cluster with a further copy of the same conserved single-copy marker outside every cluster", "RS-2", 4)


def core_items(clusters, extra, kind):
    """The core enzymes of the clusters: their classes, their active-site checks, and the domain architecture of the longest."""
    cores = [(c["id"], core) for c in clusters for core in extra[c["id"]]["structure"]["cores"]]
    core_classes = d.tally(core.get("canonical_class") or "not mapped" for _, core in cores)
    integrity = d.tally(core.get("integrity") for _, core in cores if core.get("integrity"))
    tones = {"passed": "#047857", "failed": "#dc2626", "not_assessed": "#cbd5e1"}
    with_domains = [(cid, core) for cid, core in cores if len(core.get("domains") or []) > 1]
    every = len(with_domains)
    with_domains = sorted(with_domains, key=lambda item: -len(item[1]["domains"]))[:12]   # the longest assembly lines; the unit line says of how many
    return {
        "classes": ("Core enzymes", bars("Core enzymes by class", [(f'<span class="mono">{esc(k)}</span>' if k != "not mapped" else "Not mapped", n, None) for k, n in core_classes.items()]),
                    "core enzymes, by the class the routing gives them", None, 5 if kind == "genome" else 4) if core_classes else None,
        "checks": ("Catalytic checks of the cores", v.donut("Core enzymes by the active-site check", [(esc(k.replace("_", " ").capitalize()), n, tones.get(k, "#94a3b8"), k) for k, n in integrity.items()],
                                                           sum(integrity.values()), "cores"), "core enzymes (antiSMASH's active-site finder)", None, 4) if set(integrity) - {"not_assessed"} else None,
        "domains": ("Domain architecture of the cores", domain_strip(with_domains),
                    (f"the {len(with_domains)} core enzymes with the most domains, of {every} with two or more" if every > len(with_domains) else f"the {len(with_domains)} core enzymes with two or more domains")
                    + ", in order, as the tools recorded them", None, 12 if kind == "genome" else 8) if with_domains else None,
        "count": len(cores),
    }


def go_dot(row, top):
    size = 8 + 16 * math.sqrt(row["group_genes"] / top)
    step = next(cls for limit, cls, _ in P_STEPS if row["p_adjusted"] < limit)
    fold = (row["group_genes"] / row["group_size"]) / (row["set_genes"] / row["set_size"])
    said = (f'{row["group_genes"]} of {row["group_size"]} genes of the class, {row["set_genes"]} of {row["set_size"]} of all clusters; {fold:.1f} times the share; '
            f'adjusted p {row["p_adjusted"]:.2g}')
    return f'<td title="{esc(said)}"><i class="go-dot {step}" style="--s:{size:.0f}px"></i><span>{row["group_genes"]}</span></td>'


def go_item(go, clusters):
    """GO terms. A genome: the terms over-represented among the genes of the clusters of one class, against the genes of all clusters.
    A Starship: the genes by term of a GO slim, in the cluster and outside it (one element holds too few genes for a test to find anything)."""
    if not go or not go.get("annotated_genes"):
        return None
    carried = f'{bp(go["annotated_genes"])} of {bp(go["genes"])} genes carry a term (eggNOG-mapper, InterProScan)'
    if go["kind"] == "genome":
        tests = sorted((t for t in go["tests"] if t["significant"]), key=lambda t: -sum(1 for c in clusters if c["class"] == t["group"]))
        if not tests:
            return None
        chosen = []
        for t in tests:
            chosen += [r for r in [r for r in t["terms"] if r["lead"]][:4] if r["id"] not in {c["id"] for c in chosen}]
        by_group = {t["group"]: {r["id"]: r for r in t["terms"]} for t in tests}
        top = max(by_group[t["group"]][r["id"]]["group_genes"] for t in tests for r in chosen if r["id"] in by_group[t["group"]])
        head = "".join(f'<th scope="col" title="{t["annotated"]} genes with a term in {sum(1 for c in clusters if c["class"] == t["group"])} clusters"><i class="key" style="background:{CLASS_COLORS.get(t["group"], CLASS_COLORS["Other"])[0]}"></i>'
                       f'{esc(t["group"])}<span class="go-n">{t["annotated"]} genes</span></th>' for t in tests)
        body = ""
        for r in chosen:
            short, long = GO_SPACES[r["namespace"]]
            cells = "".join(go_dot(by_group[t["group"]][r["id"]], top) if r["id"] in by_group[t["group"]] else "<td></td>" for t in tests)
            body += (f'<tr><th scope="row"><span class="fam-id mono" style="--c:#475569">{esc(r["id"])}</span><span class="go-name">{esc(r["name"])}</span>'
                     f'<abbr class="go-ns" title="{long}">{short}</abbr></th>{cells}</tr>')
        table = d.scroller("GO terms over-represented in the clusters of each class", '<table class="go"><caption class="sr-only">GO terms over-represented among the genes of the clusters of each class: '
                           f'the number of genes of the class that carry the term, and the adjusted p-value in the title of the cell</caption><thead><tr><th scope="col">GO term</th>{head}</tr></thead><tbody>{body}</tbody></table>')
        keys = ('<p class="chart-keys"><span>Adjusted p</span>' + "".join(f'<span><i class="go-dot {cls}" style="--s:12px"></i>{words}</span>' for _, cls, words in reversed(P_STEPS))
                + '<span>the circle grows with the number of genes, which is printed beside it</span></p>')
        unit = (f"terms over-represented among the genes of the clusters of a class, against the genes of all clusters; {carried}; Fisher's exact test, adjusted p below {go['method']['alpha']} "
                f"(Benjamini and Hochberg); the four most significant of each class, one for each line of descent")
        return ("GO term enrichment by cluster class", table + keys, unit, "BA-23", 12)
    terms = go["slim"]["terms"]
    split = any(t["cluster"] for t in terms)
    tones, words = ({"cluster": "#0e7490", "rest": "#cbd5e1"}, {"cluster": "In the cluster", "rest": "Elsewhere on the element"}) if split else ({"rest": "#0e7490"}, {"rest": "Genes"})
    blocks = ""
    for space, (_, long) in GO_SPACES.items():
        rows = [(t["id"], esc(t["name"]), {k: t[k] for k in tones}, "") for t in terms if t["namespace"] == space][:6]
        every = sum(1 for t in terms if t["namespace"] == space)
        if rows:
            blocks += f'<div><h4 class="sub-h">{long}{f": the {len(rows)} most frequent of {every}" if every > len(rows) else ""}</h4>{family_chart(f"Genes by GO slim term, {long.lower()}", rows, tones, words, legend=False)}</div>'
    if not blocks:
        return None
    test = next(iter(go["tests"]), None)
    tested = (f"; against the rest of the element, {test['significant'] or 'none'} of the {test['terms_tested']} terms tested is over-represented in the cluster (Fisher's exact test, adjusted p below {go['method']['alpha']})"
              if test and test["terms_tested"] else "")
    keys = keys_line([(esc(words[k]), tones[k]) for k in tones]) if split else ""
    return ("GO terms", f'<div class="go-slim">{blocks}</div>{keys}', f"genes by term of {SLIMS.get(go['slim']['subset'], go['slim']['subset'])}; {carried}{tested}", "BA-23", 12)


def quantile(values, q):
    """Of sorted values, by linear interpolation."""
    at = (len(values) - 1) * q
    low = int(at)
    return values[low] + (values[min(low + 1, len(values) - 1)] - values[low]) * (at - low)


def strip(pairs, names, mark):
    """One endpoint as a strip: every compound a mark of its own at its value. pairs: [(compound index, value)].

    With five compounds or more the scale runs over the values within ten median absolute deviations of the median; a value beyond that is drawn
    past a break at its end of the strip, and its number is in the title of its mark. Marks that would cover each other take a lane each.
    Returns (html of the low number, the track and the high number; whether a value lies past a break; whether the scale is logarithmic).
    """
    values = sorted(x for _, x in pairs)
    low, high = values[0], values[-1]
    beyond = {}
    if len(values) >= 5:
        middle = quantile(values, 0.5)
        spread = quantile(sorted(abs(x - middle) for x in values), 0.5)
        kept = [x for x in values if abs(x - middle) <= 10 * spread] if spread else values
        if len(kept) < len(values):
            low, high = kept[0], kept[-1]
            beyond = {k: ("l" if x < low else "r") for k, x in pairs if x < low or x > high}
    typical = sorted(abs(x) for x in values)[len(values) // 2]
    log = not beyond and max(abs(low), abs(high)) > 1000 * max(1.0, typical)
    at = (lambda x: math.copysign(math.log10(1 + abs(x)), x)) if log else (lambda x: x)
    width = (at(high) - at(low)) or 1
    lanes, placed = [], ""
    for k, x in sorted(((k, x) for k, x in pairs if k not in beyond), key=lambda item: item[1]):
        left = (at(x) - at(low)) / width * 100
        lane = next((i for i, last in enumerate(lanes) if left - last >= 4.5), None)
        if lane is None:
            lane = len(lanes)
            lanes.append(left)
        lanes[lane] = left
        placed += mark(k, f"left:{left:.1f}%;--lane:{lane};", f"{names[k]}: {x:g}")
    past = {side: "".join(mark(k, "", f"{names[k]}: {x:g}, past the end of the scale") for k, x in pairs if beyond.get(k) == side) for side in "lr"}
    track = (f'<span class="rg-off">{past["l"]}</span><span class="rg-track" style="--lanes:{max(1, len(lanes))}">{placed}</span><span class="rg-off">{past["r"]}</span>')
    return f'<span class="mono rg-n">{short_number(low)}</span>{track}<span class="mono rg-n">{short_number(high)}</span>', bool(beyond), log


# ---------------------------------------------------------------- the sections

def gene_annotation(dash, viz, kind, links, go=None, families=None):
    genes = viz["genes"]
    n = len(genes)
    roles = d.tally(g["role"] for g in genes if g.get("role"))
    levels = d.tally(g["level"] for g in genes if g.get("level"))
    with_role = n - roles.get("unknown", 0) - roles.get("unknown_conserved", 0)
    named = sum(1 for g in genes if g.get("product_source") not in (None, "none"))
    with_ec = sum(1 for g in genes if g.get("ec"))
    role_level = [(f'{d.role_swatch(r)}{esc(ROLES[r][0])}', d.tally(g["level"] for g in genes if g.get("role") == r and g.get("level"))) for r in roles]
    places = [(k, c, PLACES.get(k, "#94a3b8")) for k, c in d.tally(g["localization"] for g in genes if g.get("localization")).items()]
    naming = d.tally((g.get("product_source") or "none").replace("funsuite:", "") for g in genes)
    naming_rows = [(esc(NAMING.get(k, k)), naming[k], "#94a3b8" if k in ("none", "input_annotation") else None) for k in NAMING if naming.get(k)]
    flags = d.tally(f for g in genes for f in g.get("flags") or [])
    runs = [t for t in viz.get("annotators") or [] if t.get("status") == "done" and t.get("keys_searched") and t.get("annotator") != "annotation_reconcile"]
    best = {}
    for t in runs:   # an annotator with several tools: the tool that gave rows to the most proteins
        if t["annotator"] not in best or t["keys_with_rows"] > best[t["annotator"]]["keys_with_rows"]:
            best[t["annotator"]] = t
    coverage = sorted(best.values(), key=lambda t: -t["keys_with_rows"])
    cover_rows = "".join(f'<div class="cv-row" title="{esc(t["tool"])} {esc(t.get("tool_version") or "")}: {t["keys_with_rows"]} of {t["keys_searched"]} proteins"><span class="mono">{esc(t["annotator"])}</span>'
                         f'<span class="cv-bar"><i style="width:{t["keys_with_rows"] / t["keys_searched"] * 100:.1f}%"></i></span><b>{t["keys_with_rows"] / t["keys_searched"]:.0%}</b></div>' for t in coverage)
    role = ("Role", v.donut("Genes by role", v.role_parts(roles), n, "genes"), "genes", "BA-11", 4)
    level = ("Evidence level by role", v.stacked("Evidence level by role", role_level, LEVELS, {k: k for k in LEVELS}), "genes", "BA-5", 4)
    place = ("Localization", rings("Genes by predicted localization", places), "genes (DeepLoc)", None, 4)
    name = ("Where a product name comes from", bars("Genes by the source of their product name", naming_rows), "genes, in the order of the naming rules", "BA-24", 4)
    flag = ("Review flags", bars("Genes that carry a review flag", [(esc(FLAG_WORDS.get(k, k.replace("_", " "))), c, "#d97706") for k, c in flags.items()]) if flags else "", "genes carrying the flag", "BA-29", 4)
    if kind == "genome":   # the classes and the families of the genes are in BGC Annotation: every annotated gene of a genome is a gene of a cluster
        items = [role, level, name, flag, place, topology_item(genes)]
    else:
        items = [role, level, protein_class_item(genes), place, name, flag]
        if not d.detected(dash):   # a Starship with no cluster has no BGC Annotation section: what that section holds of the genes themselves is drawn here
            items += [integrity_item(genes), *enzyme_items(genes, families)]
    panels = flow(items)
    panels += flow([go_item(go, dash["clusters"])])
    panels.append(panel("Annotator coverage", f'<div class="cover">{cover_rows}</div>', 12, "share of the proteins each annotator gave at least one evidence row") if cover_rows else "")
    stats = [(n, "genes"), (f"{with_role}", "with an assigned role"), (levels.get("E1", 0) + levels.get("E2", 0), "at level E1 or E2"), (named, "with a product name"),
             (with_ec, "with an EC number"), (roles.get("transport"), "transporters"), (roles.get("regulation"), "regulation genes")]
    return sect("ga", stats, panels)


def gene_prediction(dash, viz, support):
    """support: the Gene Prediction report's per-gene records (mockups/data/support_<tag>.json), or None when the snapshot holds none."""
    gp = dash.get("gene_prediction") or {}
    support = support or {}
    genes = viz["genes"]
    total = gp.get("gene_count") or len(genes)
    length = gp.get("input_length_bp") or 0
    tools = gp.get("predictors") or []
    supported = next((p.get("genes_supported") for p in tools if p["label"] == "miniprot"), None)   # the summary's count, for a snapshot without the report
    coding, reach = 0, 0   # the bases under a gene, each counted once: genes overlap
    for start, end in sorted((g["start"], g["end"]) for g in genes):
        coding += max(0, end - max(start - 1, reach))
        reach = max(reach, end)
    components = dash.get("components") or []
    intact = sum(1 for c in components if c.get("state") == "intact")
    model_genes = support.get("genes") or []
    weak = sum(1 for g in model_genes if g["weak"])
    with_alignment = sum(1 for g in model_genes if (g["protein_alignments_intact"] or 0) > 0)
    panels = [
        panel("Models proposed and genes kept", tool_bars(tools, support.get("evidence_tools") or {}, total), 7, "gene models, by tool"),
        panel("Starship machinery", v.machinery_matrix(dash), 5, "starfish's gene families; one mark is one locus", "GP-12") if components else "",
        panel("How the kept gene models are supported", support_figure(support), 12, f"{len(model_genes)} kept genes, the weakest at the left; a column is a gene"),
    ]
    stats = [(total, "genes kept"), (f"{coding / length:.0%}" if length else None, "of the element under a gene"),
             (with_alignment if model_genes else supported, "with an intact protein alignment"), (weak if model_genes else None, "weak gene models"),
             (f"{intact} of {len(components)}" if components else None, "Starship machinery components intact")]
    return sect("gp", stats, panels)


def bgc_prediction(dash, viz, kind, links):
    clusters = d.detected(dash) if kind == "starship" else dash["clusters"]
    extra = {c["id"]: c for c in viz["clusters"]}
    if not clusters:
        ran = ", ".join(d.DETECTORS[t] for t, count in (dash.get("tool_runs") or {}).items() if t in d.DETECTORS)
        applied = (dash.get("whole_starship_bgc") or {}).get("applied")
        return sect("bp", [(0, "clusters detected")] if applied else [], [], empty=f"No detector called a cluster on this element. Detectors that ran: {esc(ran)}." if applied and ran else "")
    n = len(clusters)
    tiers = dash.get("tier_summary") or {}
    if kind == "starship":
        panels = []
        for c in clusters:
            x = extra[c["id"]]
            called = [p for p in x["predictions"] if p["tool"] in d.DETECTORS and p["start"]]
            low = max(0, min([c["start"]] + [p["start"] for p in called]) - 3000)
            high = max([c["end"]] + [p["end"] for p in called]) + 3000
            rows = [("Cluster", c["start"], c["end"], CLASS_COLORS.get(c["class"], CLASS_COLORS["Other"])[0], f'{(c["end"] - c["start"] + 1) / 1000:.1f} kb')]
            if x["core"].get("start"):
                rows.append(("Core extent", x["core"]["start"], x["core"]["end"], "var(--text)", f'{x["core"]["gene_count"]} genes'))
            rows += [(esc(d.DETECTORS.get(p["tool"], p["tool"])), p["start"], p["end"], TOOL_TONES.get(d.DETECTORS.get(p["tool"], ""), "#94a3b8"),
                      esc(p["raw_class"] or "") + (f' {p["score"]:.2f}' if isinstance(p.get("score"), (int, float)) else ""))
                     for p in x["predictions"] if p["tool"] in d.DETECTORS and p["start"]]
            facts = d.kv([("Class", class_label(c["class"])), ("Consensus tier", f'<span class="mono">{esc(c["tier"])}</span>'), ("Genes", bp(c["genes"])),
                          ("Core genes", bp(x["core"].get("gene_count") or 0))] + [("Captain", f'{esc(h.get("captain_family") or "")}, {bp(h["distance_bp"])} bp') for h in c.get("captains") or []], "rows")
            panels += [panel(f"What each detector called: {d.short_id(c['id'])}", spans("Predicted spans of the cluster", rows, low, high), 8, "spans on the element; the detector's own class at the right"),
                       panel("The cluster", facts, 4)]
        return sect("bp", [(n, "cluster detected" if n == 1 else "clusters detected"), (", ".join(c["class"] for c in clusters), "")], panels)
    by_class = d.classes_in_order(clusters)
    class_parts = [(esc(name), len(members), CLASS_COLORS.get(name, CLASS_COLORS["Other"])[0], name) for name, members in by_class]
    tier_rows = [(class_label(name), d.tally(c.get("tier") for c in members if c.get("tier"))) for name, members in by_class]
    tier_tones = {"multi_evidence": "var(--sec)", "single_evidence": "#a5b4fc", "anchor_only": "#e0e7ff"}
    order = [c for _, members in by_class for c in members]
    detectors = [name for name in d.DETECTOR_ORDER if any(name in d.detectors_of(c) for c in order)]
    cells = "".join(f'<span class="bc-name">{esc(det)}</span><div class="bc-row">' + "".join(
        f'<i class="{"on" if det in d.detectors_of(c) else ""}" style="--c:{TOOL_TONES.get(det, "#64748b")}" title="{esc(d.short_id(c["id"]))}: {"called" if det in d.detectors_of(c) else "not called"}"></i>' for c in order) + '</div>'
        for det in detectors)
    band = '<span class="bc-name">Class</span><div class="bc-row">' + "".join(f'<i class="on" style="--c:{CLASS_COLORS.get(c["class"], CLASS_COLORS["Other"])[0]}" title="{esc(c["id"])}: {esc(c["class"])}"></i>' for c in order) + '</div>'
    core = '<span class="bc-name">Core genes</span><div class="bc-row tall">' + "".join(
        f'<i class="{"on" if extra[c["id"]]["core"].get("gene_count") else "none"}" style="--c:var(--sec);height:{max(4, min(100, (extra[c["id"]]["core"].get("gene_count") or 0) / max(1, c["genes"]) * 100)):.0f}%" title="{esc(d.short_id(c["id"]))}: {extra[c["id"]]["core"].get("gene_count") or 0} of {c["genes"]} genes in the core"></i>' for c in order) + '</div>'
    barcode = (f'<div class="barcode" role="img" aria-label="Each of the {n} clusters as a column: its class, the detectors that called it, and the share of its genes in the core extent">{band}{cells}{core}</div>'
               + keys_line([(esc(det), TOOL_TONES.get(det, "#64748b")) for det in detectors] + [("share of the genes in the core", "var(--sec)")]))
    edge = sum(1 for c in clusters if c.get("contig_edge"))
    captains = d.captains_table(dash, links)
    panels = [
        panel("Clusters by class", v.donut("Clusters by class", class_parts, n, "clusters"), 3, "clusters"),
        panel("Detector agreement", v.upset(dash), 4, "clusters called by each combination of detectors"),
        panel("Cluster size", v.scatter(dash, links), 5, "one point for each cluster"),
        panel("Evidence tier by class", v.stacked("Tier by class", tier_rows, tier_tones, {k: k for k in tier_tones}), 3 if captains else 4, "clusters", "BM-9"),
        panel("Every cluster, column by column", barcode, 5 if captains else 8, "class, detectors and core share of each cluster"),
        panel(f'Candidate captains ({len(dash.get("captains") or [])})', captains, 4, "starfish calls, with the nearest cluster on the contig", "BM-14") if captains else "",
    ]
    reach = viz.get("captain_max_distance_bp")
    near = sum(1 for c in clusters if extra[c["id"]].get("nearest_captain")) if dash.get("captains") and reach else None   # a count only where starfish found a captain to measure from
    stats = [(n, "clusters"), (tiers.get("multi_evidence"), "with two or more detector types"), (edge or None, "at a contig edge"),
             (f'{sum(c["end"] - c["start"] + 1 for c in clusters) / 1e6:.2f} Mb', "in clusters"), (near, f"with a captain within {bp(reach)} bp" if reach else "")]
    if n > 40:   # the gene maps of every cluster would be taller than the rest of the page: the column chart above shows each cluster, the view Clusters lists them
        return sect("bp", stats, panels)
    atlas = d.atlas(dash, links).replace(d.headline(dash), "")
    return sect("bp", stats, panels) + f'<div class="sect-more" style="--sec:{SECTIONS["bp"][2]}">{atlas}</div>'


def bgc_annotation(dash, viz, kind, links, families=None):
    """families: the names of the regulator families and the InterPro entries of the tailoring genes (mockups/data/families_<tag>.json)."""
    clusters = d.detected(dash) if kind == "starship" else dash["clusters"]
    if not clusters:
        return ""
    families = families or {}
    family_names = {k: x["description"] for k, x in (families.get("names") or {}).items()}
    family_status = {k: x.get("status") for k, x in (families.get("names") or {}).items()}
    family_release = {k: x.get("interpro_release") for k, x in (families.get("names") or {}).items()}
    tc_names = families.get("tc_names") or {}

    def family_text(f):
        """The description of a regulator family; the package's list keeps an accession that InterPro has since deleted, and says so."""
        retired = family_status.get(f) == "deleted"
        return esc(family_names.get(f, "")) + (f' <span class="fam-old" title="The package\'s family list marks this accession as deleted; the list was checked against InterPro {esc(family_release.get(f) or "")}">'
                                                'deleted from InterPro</span>' if retired else "")
    extra = {c["id"]: c for c in viz["clusters"]}
    genes = viz["genes"]
    key = dash["sample"]["key"]
    labels = d.tally((c.get("curated") or {}).get("label") or "none" for c in clusters)
    role_tone = {r: ROLES[r][1] for r in ROLES}
    role_words = {r: ROLES[r][0] for r in ROLES}
    if kind == "starship":
        panels = []
        for c in clusters:
            x = extra[c["id"]]
            records = [r for r in x["annotation"]["records"] if r.get("decides")]
            gauges = ""
            for r in records[:2]:
                source = "MIBiG" if r["source"] == "mibig" else "FunBGCs"
                gauges += (f'<div class="gauge"><div class="g-ring">{v.ring(round((r["mean_identity"] or 0) * 1000), 1000, 64)}<b>{(r["mean_identity"] or 0):.1%}</b></div>'
                           f'<p><span class="mono">{source} {esc(r["accession"])}</span><span class="sub">mean identity of the paired genes</span>'
                           f'<span class="sub">{r["reference_genes_matched"]} of {r["reference_genes"]} reference genes matched</span>'
                           + (f'<span class="sub">gene order agreement {r["kendall_tau_abs"]:.2f} over {r["pairs"]} pairs</span>' if r.get("kendall_tau_abs") is not None else "")
                           + (f'<span class="sub">{esc((r.get("taxon_relation") or "").replace("_", " "))}: {esc(r.get("taxon_name") or "")}</span>' if r.get("taxon_relation") else "") + '</p></div>')
            label = (c.get("curated") or {}).get("label")
            head = (f'<p class="match"><span class="lbl mono" style="--c:{LABEL_TONES.get(label, "#94a3b8")}">{esc(label or "none")}</span>{esc(d.LABEL_WORDS.get(label, "No curated label"))}'
                    + (f'<span class="sub clamp">{esc(records[0]["entry_label"])}</span>' if records else "") + '</p>')
            inside = [g for g in genes if g["cluster"] == c["id"]]
            outside = [g for g in genes if g["cluster"] != c["id"]]
            rows = [(f'Cluster genes ({len(inside)})', d.tally(g["role"] for g in inside if g.get("role"))), (f'Other genes ({len(outside)})', d.tally(g["role"] for g in outside if g.get("role")))]
            where = {"cluster": role_tone["regulation"], "rest": "#cbd5e1"}
            where_words = {"cluster": "In the cluster", "rest": "Elsewhere on the element"}
            is_regulator = lambda g: g.get("role") == "regulation" and g.get("protein_class") == "transcription_factor" and g.get("subclass")  # noqa: E731
            listed = x["annotation"]["tf_families"]
            regulator_rows = []
            for f in sorted(dict.fromkeys(listed + [g["subclass"] for g in outside if is_regulator(g)]), key=lambda f: (f not in listed, -sum(1 for g in genes if is_regulator(g) and g["subclass"] == f), f)):
                parts = {"cluster": sum(1 for g in inside if is_regulator(g) and g["subclass"] == f), "rest": sum(1 for g in outside if is_regulator(g) and g["subclass"] == f)}
                regulator_rows.append((f, family_text(f), parts, "a further family of one of the regulators"))
            tc = x["annotation"]["tc_families"]
            unknown = x["annotation"].get("unknown_fraction")
            n_regulators = sum(1 for g in inside if g.get("role") == "regulation")
            cores = core_items([c], extra, kind)
            members_ = {g["locus_tag"] for g in inside}
            items = [
                ("Roles: the cluster against the rest of the element", v.stacked("Roles of the cluster genes and of the other genes", rows, role_tone, role_words, scale=max(len(inside), len(outside)))
                 + (d.kv([("Genes of unknown role in the cluster", f"{unknown:.0%}")], "rows") if unknown is not None else ""), "genes", "BA-11", 4),
                cores["classes"], cores["checks"], integrity_item(genes), cores["domains"],
                *enzyme_items(genes, families, members_),
                ("Regulator families", family_chart("Regulators by family", regulator_rows, where, where_words) if regulator_rows else "",
                 f"InterPro and Pfam families of the cluster's {n_regulators} regulators; the bar counts the regulators that record the family as theirs", "BA-14", 4),
                ("Transporter families", family_chart("Transporters of the cluster by TCDB family", [(f, esc(tc_names.get(f, "")), {"cluster": sum(1 for g in inside if g.get("role") == "transport" and (g.get("subclass") or "").startswith(f))}, "") for f in tc],
                                                      {"cluster": role_tone["transport"]}, {"cluster": "In the cluster"}, legend=False) if tc else "", "TCDB families of the cluster's transporters", "BA-19", 4),
                (f"Curated reference match: {d.short_id(c['id'])}", head + f'<div class="gauges">{gauges}</div>', "", "BA-31", 8),
                virulence_item(genes, viz), resistance_item(genes, clusters, viz),
            ]
            panels += flow(items)
        return sect("ba", [(labels.get("S1", 0) + labels.get("S2", 0), "curated match"), ((clusters[0].get("curated") or {}).get("label"), "label")], panels)
    label_rows = [(f'<span class="mono">{k}</span> {esc(d.LABEL_WORDS[k])}', labels[k], LABEL_TONES[k]) for k in ("S1", "S2", "S3", "S4") if labels.get(k)] + ([("No curated label", labels["none"], "#e2e8f0")] if labels.get("none") else [])
    points = []
    for c in clusters:
        record = next((r for r in extra[c["id"]]["annotation"]["records"] if r.get("decides")), None) or next(iter(extra[c["id"]]["annotation"]["records"]), None)
        if record and record.get("mean_identity") is not None and record.get("reference_coverage") is not None:
            tone = LABEL_TONES.get(record.get("label"), "#94a3b8")
            words = f'{c["id"]}: {record["label"]} with {record["accession"]}, coverage {record["reference_coverage"]:.0%}, mean identity {record["mean_identity"]:.0%}'
            points.append((record["reference_coverage"] * 100, record["mean_identity"] * 100, tone, "#334155", False, links.get(c["id"], address(key, c["id"], "synteny")), words))
    match_plot = xy(points, 106, 106, (0, 25, 50, 75, 100), (0, 25, 50, 75, 100), "reference genes matched, %", "mean identity, %",
                    keys_line([(f'<span class="mono">{k}</span> {esc(d.LABEL_WORDS[k])}', LABEL_TONES[k]) for k in ("S1", "S2", "S3", "S4") if any(p[2] == LABEL_TONES[k] for p in points)])) if points else ""
    order = [c for _, members in d.classes_in_order(clusters) for c in members]
    cols = [(d.short_id(c["id"]), {r: n for r, n in (c.get("role_counts") or {}).items() if n}, links.get(c["id"], address(key, c["id"], "bgc-annotate")), CLASS_COLORS.get(c["class"], CLASS_COLORS["Other"])[0]) for c in order]
    class_keys = [(esc(name), CLASS_COLORS.get(name, CLASS_COLORS["Other"])[0]) for name, _ in d.classes_in_order(clusters)]
    tf = d.tally(f for c in clusters for f in extra[c["id"]]["annotation"]["tf_families"])
    tc = d.tally(f for c in clusters for f in extra[c["id"]]["annotation"]["tc_families"])
    class_of = {c["id"]: c["class"] for c in clusters}
    cell = {}
    for g in genes:
        if g.get("role"):
            pair = (class_of.get(g["cluster"]), g["role"])
            cell[pair] = cell.get(pair, 0) + 1
    role_cols = [r for r in ROLES if any(g.get("role") == r for g in genes)]
    cores = core_items(clusters, extra, kind)
    items = [
        ("Role composition of every cluster", columns("Genes of each cluster by role", cols, role_tone, role_words, class_keys), "genes; one column for each cluster, grouped by class (the band under a column)", "BA-11", 12),
        ("Curated label", bars("Clusters by curated label", label_rows), "clusters", "BA-31", 3),
        ("How close to a curated cluster", match_plot, "one point for each cluster with a curated record", None, 5),
        protein_class_item(genes, 4),
        ("Gene roles by class", v.heatmap("Genes of the clusters by class and role; a cell is shaded by its share of the row", [name for name, _ in d.classes_in_order(clusters)], role_cols,
                                          lambda r, c: cell.get((r, c), 0), class_label, lambda c: esc(ROLES[c][0])), "genes; shading is the share of the row", None, 7),
        cores["classes"], cores["checks"], integrity_item(genes),
        *enzyme_items(genes, families),
        ("Regulator families", family_chart("Clusters by transcription-factor family", [(k, family_text(k), {"clusters": n}, "") for k, n in list(tf.items())[:8]], {"clusters": role_tone["regulation"]}, {"clusters": "Clusters"}, legend=False) if tf else "",
         "clusters holding the family (InterPro, Pfam, CDD)" + (f"; the 8 most frequent of {len(tf)}" if len(tf) > 8 else ""), "BA-14", 4),
        ("Transporter families", family_chart("Clusters by transporter family", [(k, esc(tc_names.get(k, "")), {"clusters": n}, "") for k, n in list(tc.items())[:8]], {"clusters": role_tone["transport"]}, {"clusters": "Clusters"}, legend=False) if tc else "",
         "clusters holding the family (TCDB)" + (f"; the 8 most frequent of {len(tc)}" if len(tc) > 8 else ""), "BA-19", 4),
        virulence_item(genes, viz), resistance_item(genes, clusters, viz),
    ]
    roles = d.tally(g["role"] for g in genes if g.get("role"))
    stats = [(labels.get("S1", 0) + labels.get("S2", 0), "curated matches (S1, S2)"), (labels.get("S3", 0), "related (S3)"), (labels.get("S4", 0), "weak (S4)"),
             (roles.get("scaffold_biosynthesis"), "scaffold biosynthesis genes"), (roles.get("tailoring"), "tailoring enzymes"), (len(tf), "regulator families"), (len(tc), "transporter families")]
    return sect("ba", stats, flow(items))


def chemical_structures(dash, viz, kind, links):
    clusters = d.detected(dash) if kind == "starship" else dash["clusters"]
    if not clusters:
        return ""
    extra = {c["id"]: c for c in viz["clusters"]}
    key = dash["sample"]["key"]
    structs = [x["structure"] for c in clusters for x in [extra[c["id"]]]]
    routes = d.tally(s["route"] for s in structs if s.get("route"))
    route_parts = [(esc(d.ROUTE_WORDS[k]), routes[k], ROUTES[k], d.ROUTE_WORDS[k]) for k in ROUTES if routes.get(k)]
    cores = core_items(clusters, extra, kind)
    records = []   # every structure of record: a cluster's curated compounds, else its predicted structure
    for c in clusters:
        st = extra[c["id"]]["structure"]
        for m in st["curated"]:
            records.append({"cluster": c["id"], "kind": "curated", "name": m["name"], "svg": m.get("svg_content"),
                            "facts": (m.get("formula") or "") + (f' {m["mass"]:.2f} Da' if isinstance(m.get("mass"), (int, float)) else ""), "source": f'curated: {m.get("structure_source") or ""}'})
        p = st.get("predicted")
        if p:
            records.append({"cluster": c["id"], "kind": "predicted", "name": scaffold_name(c["id"]), "svg": p.get("svg_content"),
                            "facts": f'{len(p["monomers"])} monomers' + (f' {p["mass"]:.2f} Da' if isinstance(p.get("mass"), (int, float)) else ""),
                            "source": "predicted core scaffold" + (f', {p["alternatives"]} alternatives' if p.get("alternatives") else "")})
    kinds = [r["kind"] for r in records]
    mark = compound_marks(kinds)
    curated = [r for r in records if r["kind"] == "curated"]
    cards = ""
    for k, r in enumerate(records):
        tone = KIND_TONES[r["kind"]] if len(records) > MANY else COMPOUND_TONES[k % len(COMPOUND_TONES)]
        picture = img(r["svg"], f'Structure of {r["name"]}') if r.get("svg") else '<span class="muted">no drawing recorded</span>'
        href = links.get(r["cluster"], address(key, r["cluster"], "chemical-structure", "show=curated" if r["kind"] == "curated" else ""))
        cards += (f'<a class="mol-card" href="{esc(href)}" style="--c:{tone}"><span class="mol-pic">{picture}</span><span class="mol-name">{mark(k)}{esc(r["name"])}</span>'
                  f'<span class="mono muted">{esc(r["facts"])}</span><span class="muted">{esc(r["source"])}</span></a>')
    scores = [(f'<span class="mono">{esc(d.short_id(c["id"]))}</span>', p["bgc_map_match_score"], KIND_TONES["predicted"])
              for c in clusters for p in [extra[c["id"]]["structure"].get("predicted")] if p and isinstance(p.get("bgc_map_match_score"), (int, float))]
    hints = {}
    for c in clusters:
        for h in extra[c["id"]]["structure"]["hints"]:
            if h.get("svg_content"):
                ids = hints.setdefault(h["smiles"], (h, []))[1]
                if d.short_id(c["id"]) not in ids:
                    ids.append(d.short_id(c["id"]))
    hint_cards = ""
    shown_hints = sorted(hints.values(), key=lambda item: -len(item[1]))[:10]   # the most shared; the unit line says of how many
    for h, ids in shown_hints:
        polymer = h.get("polymer") or ""
        more = f" +{len(ids) - 4}" if len(ids) > 4 else ""
        hint_cards += (f'<div class="mol-card hint"><span class="mol-pic">{img(h["svg_content"], "antiSMASH core structure " + polymer)}</span>'
                       f'<span class="mono">{esc(polymer)}</span><span class="muted">{esc(", ".join(ids[:4]))}{more}</span></div>')
    scored = sorted(((c, h) for c in clusters for h in extra[c["id"]]["structure"]["analog_hits"] if isinstance(h.get("similarity"), (int, float))), key=lambda pair: -pair[1]["similarity"])
    genome_analogs = [((f'<span class="mono">{esc(d.short_id(c["id"]))}</span> ' if len(clusters) > 1 else "") + f'<span class="mono{" muted" if len(clusters) > 1 else ""}">{esc(h["accession"])}</span>', h["similarity"], "#6366f1" if h["source"].startswith("mibig") else "#0e7490") for c, h in scored]
    analog_sources = [str(h["source"]).lower() for _, h in scored]
    by_source = [(words_, [row for row, src in zip(genome_analogs, analog_sources, strict=True) if src.startswith(prefix)]) for prefix, words_ in (("mibig", "MIBiG, KnownClusterBlast similarity (%)"), ("funbgc", "FunBGCs, FunBGCeX score"))]
    by_source = [(words_, rows_) for words_, rows_ in by_source if rows_]
    a_domains = [(c["id"], a) for c in clusters for a in extra[c["id"]]["structure"]["a_domains"]]
    tools = [t for t in ("antiSMASH_NRPSPredictor", "Stachelhaus-NN", "MASPR", "PARAS") if any(call["tool"] == t for _, a in a_domains for call in a["calls"])]
    a_rows = ""
    for cluster_id, a in a_domains:
        calls = {call["tool"]: call for call in a["calls"]}
        cells = "".join(f'<td>{esc(calls[t]["substrate"] or "") if t in calls else ""}</td>' for t in tools)
        a_rows += f'<tr><th scope="row"><span class="mono">{esc(d.short_id(cluster_id))}</span> <span class="muted mono">{esc(a["locus_tag"][-6:])}</span></th>{cells}</tr>'
    a_table = (d.scroller("A-domain substrate calls", '<table class="small calls"><caption class="sr-only">The substrate each predictor called for each A domain</caption><thead><tr><th scope="col">A domain</th>'
                          + "".join(f'<th scope="col">{esc(t.replace("antiSMASH_NRPSPredictor", "antiSMASH"))}</th>' for t in tools) + f'</tr></thead><tbody>{a_rows}</tbody></table>') if a_rows else "")
    a_unit = "the substrate each predictor called"
    if len(a_domains) > 14:   # too many A domains for a table on a dashboard: how many predictors called each, and the substrates of the first calls
        called = d.tally(len({call["tool"] for call in a["calls"]}) for _, a in a_domains)
        substrates = d.tally(a["substrate"] for _, a in a_domains if a.get("substrate"))
        a_table = (bars("A domains by the number of predictors that called them", [(f'{n} predictor{"" if n == 1 else "s"}', called[n], "#b45309") for n in sorted(called) if n])
                   + '<h4 class="sub-h">Substrates of the first call</h4>' + bars("A domains by the substrate of their first call", [(esc(k), n, None) for k, n in list(substrates.items())[:10]]))
        a_unit = f"{len(a_domains)} A domains of {len({cid for cid, _ in a_domains})} clusters; then the 10 most frequent of {len(substrates)} substrates"
    held = sum(1 for s in structs if s.get("basis") in ("curated", "curated_analogue", "predicted"))
    panels = flow([
        ("Structures of record" if len(curated) < len(records) else "Compounds of the structure of record", f'<div class="mols">{cards}</div>' + (compound_legend([r["name"] for r in records], kinds, mark) if len(records) > MANY else "") if cards else "",
         "the pipeline's own drawings: PIKAChU's of a curated compound, RAIChU's of a predicted scaffold" if len(curated) < len(records) else "the pipeline's own drawings (PIKAChU)", "CJ-1", 12 if len(records) > 3 else 8),
        ("Structure route", v.donut("Clusters by structure route", route_parts, len(structs), "clusters") if len(structs) > 1 and route_parts else "", "clusters", "CS-5", 4),
        ("A-domain substrates", a_table, a_unit, None, 4),
        ("BGC-MAP match score", bars("BGC-MAP match score of each predicted scaffold", scores) if scores else "", "predicted scaffolds", "CS-12", 4),
        ("Closest characterized clusters", "".join(f'<h4 class="sub-h">{esc(words_)}</h4>' + bars(f"Similarity of the named similar clusters, {words_}", rows_[:4]) for words_, rows_ in by_source),
         "a name, not a structure; " + (("the 4 highest of each source, whose two numbers are not comparable" if len(clusters) > 1 else "the numbers of the two sources are not comparable") if len(by_source) > 1 else "the similarity as the tool gives it"), "CS-9", 4),
        cores["domains"] if kind == "genome" else None,
        ("antiSMASH's core structures", f'<div class="mols small">{hint_cards}</div>' if hint_cards else "", "assuming collinear assembly: not a prediction; a wildcard atom is drawn as *"
         + (f"; the {len(shown_hints)} most shared of {len(hints)}" if len(hints) > len(shown_hints) else ""), "CS-9", 12),
    ])
    stats = [(held, "with a structure of record"), (len(curated) or None, "curated compounds"), (len(records) - len(curated) or None, "predicted scaffolds"),
             (cores["count"] or None, "core enzyme" if cores["count"] == 1 else "core enzymes"), (len(hints) or None, "antiSMASH core structures"),
             (d.ROUTE_WORDS.get(structs[0].get("route")) if kind == "starship" else None, "route")]
    return sect("cs", stats, panels, empty="No structure, core enzyme or structure hint is recorded for this sample.")


def chemical_classification(dash, viz, kind, links):
    clusters = d.detected(dash) if kind == "starship" else dash["clusters"]
    if not clusters:
        return ""
    extra = {c["id"]: c for c in viz["clusters"]}
    compounds = []   # the classes of every structure of record: the curated compounds, else the predicted scaffold
    for c in clusters:
        x = extra[c["id"]]["classification"]
        compounds += x["compounds"]
        if x.get("predicted"):
            compounds.append({**x["predicted"], "name": scaffold_name(c["id"])})
    rule_classes = d.tally(extra[c["id"]]["classification"].get("rule_based_class") or "not assigned" for c in clusters)
    rule_tones = {"Terpene": CLASS_COLORS["Terpene"][0], "Polyketide": CLASS_COLORS["PKS"][0], "NRP": CLASS_COLORS["NRPS"][0], "Polyketide+NRP": CLASS_COLORS["Hybrid PKS-NRPS"][0], "RiPP": CLASS_COLORS["RiPP"][0]}
    panels = []
    if compounds:
        np_paths = [[x for x in m["npclassifier"] if x] for m in compounds if any(m["npclassifier"])]
        cf_paths = [[x for x in m["classyfire"] if x] for m in compounds if any(m["classyfire"])]
        substituents = d.tally(s for m in compounds for s in m.get("substituents") or [])
        parents = d.tally(s for m in compounds for s in m.get("alternative_parents") or [])
        cloud = "".join(f'<span class="chip" style="--w:{n}">{esc(s)}<b>{n}</b></span>' for s, n in list(substituents.items())[:24])
        panels += [
            panel("NP-Classifier", icicle("NP-Classifier classes of the compounds", np_paths, "#be185d"), 6, f"{len(np_paths)} structures; pathway, superclass, class; a block is as tall as its number of structures") if np_paths else "",
            panel("ClassyFire", icicle("ClassyFire classes of the compounds", cf_paths, "#7c3aed"), 6, f"{len(cf_paths)} structures; kingdom, superclass, class, subclass") if cf_paths else "",
            panel("Substituents", f'<p class="chips cloud">{cloud}</p>', 6, f"ClassyFire's substituents, with the number of the {len(cf_paths)} structures that carry each") if cloud else "",
            panel("Alternative parents", bars("ClassyFire's alternative parents", [(esc(k), n, "#7c3aed") for k, n in list(parents.items())[:8]]), 6, "compounds") if parents else "",
        ]
    in_class_order = [c for _, members in d.classes_in_order(clusters) for c in members] if kind == "genome" else clusters
    chamois_rows = [(c, [k for k in extra[c["id"]]["classification"]["chamois"] if (k.get("probability") or 0) >= 0.9]) for c in in_class_order if extra[c["id"]]["classification"]["chamois_ran"]]
    if kind == "starship":
        for c in clusters:
            classes = sorted(extra[c["id"]]["classification"]["chamois"], key=lambda k: -(k.get("probability") or 0))
            if classes:
                rows = "".join(f'<div class="lp-row{" strong" if k["probability"] >= 0.9 else ""}"><span>{esc(k["name"])}</span><span class="lp-track"><i style="width:{k["probability"] * 100:.1f}%"></i></span><b>{k["probability"]:.2f}</b></div>' for k in classes)
                panels.append(panel(f"CHAMOIS classes: {d.short_id(c['id'])}", f'<div class="lollipop" style="--mark:90%">{rows}</div>', 6, "probability of each ChemOnt class; a class counts from 0.9 (the line)", "CC-10"))
            x = extra[c["id"]]["classification"]
            facts = [("Rule-based class", esc(x.get("rule_based_class") or "")), ("MIBiG class of the reference", esc(x.get("mibig_chemical_class") or "")), ("KnownClusterBlast cluster type", esc(x.get("kcb_cluster_type") or ""))]
            panels.append(panel("Classes of the cluster", d.kv([(a, b) for a, b in facts if b], "rows"), 6))
    else:
        names = [name for name, _ in d.tally(k["name"] for _, ks in chamois_rows for k in ks).items()][:14]
        chamois_panel = ""
        if names and chamois_rows:
            prob = {(c["id"], k["name"]): k["probability"] for c, ks in chamois_rows for k in ks}
            banded = len(chamois_rows) > 50   # too many columns for a readable id on each: the class band names the group, the title names the cluster
            head = "".join(f'<th scope="col" title="{esc(d.short_id(c["id"]))}: {esc(c["class"])}"><a class="hm-band" style="--c:{CLASS_COLORS.get(c["class"], CLASS_COLORS["Other"])[0]}" '
                           f'href="{esc(links.get(c["id"], address(dash["sample"]["key"], c["id"], "chemical-classification")))}"><span class="sr-only">{esc(d.short_id(c["id"]))}</span></a></th>' if banded else
                           f'<th scope="col"><span><a href="{esc(links.get(c["id"], address(dash["sample"]["key"], c["id"], "chemical-classification")))}">{esc(d.short_id(c["id"]))}</a></span></th>' for c, _ in chamois_rows)
            class_keys_ = keys_line([(esc(name), CLASS_COLORS.get(name, CLASS_COLORS["Other"])[0]) for name, _ in d.classes_in_order([c for c, _ in chamois_rows])]) if banded else ""
            body = "".join(f'<tr><th scope="row">{esc(nm)}</th>' + "".join(
                f'<td class="{"hot" if (c["id"], nm) in prob else ""}" style="--h:{((prob[(c["id"], nm)] - 0.9) * 600 + 40) if (c["id"], nm) in prob else 0:.0f}%" '
                f'title="{esc(d.short_id(c["id"]))}, {esc(nm)}: {prob.get((c["id"], nm), 0):.2f}"></td>' for c, _ in chamois_rows)
                + f'<td class="num mono">{sum(1 for c, _ in chamois_rows if (c["id"], nm) in prob)}</td></tr>' for nm in names)
            table = d.scroller("CHAMOIS classes of each cluster", f'<table class="heat mini{" banded" if banded else ""}"><caption class="sr-only">ChemOnt classes CHAMOIS gives each cluster at probability 0.9 or more</caption><thead><tr><td></td>{head}<th scope="col" class="num">Clusters</th></tr></thead><tbody>{body}</tbody></table>')
            chamois_panel = panel("CHAMOIS classes of each cluster", table + class_keys_, 12, f"{len(chamois_rows)} clusters with an antiSMASH region (columns); a filled cell is a class at probability 0.9 or more, darker is nearer 1", "CC-10")
        agree = {}
        for c in clusters:
            pair = (c["class"], extra[c["id"]]["classification"].get("rule_based_class") or "not assigned")
            agree[pair] = agree.get(pair, 0) + 1
        rows_ = [name for name, _ in d.classes_in_order(clusters)]
        cols_ = list(rule_classes)
        panels += [
            panel("Rule-based class", v.donut("Clusters by rule-based class", [(esc(k), n, rule_tones.get(k, "#cbd5e1"), k) for k, n in rule_classes.items()], len(clusters), "clusters"), 4, "clusters"),
            panel("Class of the cluster against the rule-based class", v.heatmap("Clusters by consensus class and rule-based class", rows_, cols_, lambda r, c: agree.get((r, c), 0), class_label, esc), 8, "clusters; rows are the consensus class of BGC Mining"),
            chamois_panel,
        ]
    np_set = d.tally(part for m in compounds if m["npclassifier"][0] for part in m["npclassifier"][0].split("; "))
    stats = [(sum(1 for m in compounds if any(m["npclassifier"]) or any(m["classyfire"])) or None, "structures classified"), ((", ".join(np_set) if len(np_set) < 3 else len(np_set)) or None, "NP-Classifier pathway" if len(np_set) < 2 else "NP-Classifier pathways"), (len(chamois_rows) or None, "cluster with a CHAMOIS answer" if len(chamois_rows) == 1 else "clusters with a CHAMOIS answer"),
             (sum(n for k, n in rule_classes.items() if k != "not assigned") if kind == "genome" else None, "with a rule-based class")]
    return sect("cc", stats, panels, empty="No class is recorded for this sample.")


def bioactivities(dash, viz, kind, links):
    clusters = d.detected(dash) if kind == "starship" else dash["clusters"]
    if not clusters:
        return ""
    extra = {c["id"]: c for c in viz["clusters"]}
    compounds, kinds = [], []   # the profile of every structure of record: the curated compounds, else the predicted scaffold
    for c in clusters:
        x = extra[c["id"]]["bioactivity"]
        for m in x["compounds"]:
            compounds.append(m)
            kinds.append("curated")
        p = x.get("predicted")
        if isinstance(p, dict) and p.get("physchem"):   # a snapshot taken before the predicted profile was copied holds four numbers here
            compounds.append({**p, "name": scaffold_name(c["id"])})
            kinds.append("predicted")
    if not compounds:
        return sect("bio", [], [], empty="No cluster of this sample has a structure, so no property, pharmacokinetic or toxicity prediction was asked for.")
    names = [m["name"] for m in compounds]
    mark = compound_marks(kinds)
    legend = compound_legend(names, kinds, mark)
    many = len(compounds) > 4
    axes = [("Mass", "molecular_weight"), ("LogP", "logP"), ("H donors", "hydrogen_bond_donors"), ("H acceptors", "hydrogen_bond_acceptors"), ("TPSA", "tpsa"), ("QED", "QED"), ("Stereo centres", "stereo_centers")]
    pct = [(m["name"], [m["admet_ai"]["drugbank_percentiles"].get(f"{k}_drugbank_approved_percentile", 0) for _, k in axes]) for m in compounds if m["admet_ai"]["drugbank_percentiles"]]
    phys = [(m["name"], m["physchem"]) for m in compounds]
    rule5 = [("Molecular weight, Da", "molecular_weight", 0, 800, 500, lambda x: f"{x:.0f}"), ("LogP", "logp", -2, 9, 5, lambda x: f"{x:.1f}"), ("H-bond donors", "hbd", 0, 10, 5, lambda x: f"{x:g}"),
             ("H-bond acceptors", "hba", 0, 15, 10, lambda x: f"{x:g}"), ("TPSA, Å²", "tpsa", 0, 200, None, lambda x: f"{x:.0f}"), ("QED", "qed", 0, 1, None, lambda x: f"{x:.2f}")]
    violations = "".join(f'<span class="viol">{mark(k)}<b>{m["physchem"].get("lipinski_violations")}</b></span>'
                         for k, m in enumerate(compounds) if m["physchem"].get("lipinski_violations") is not None)
    def admet_label(key):   # CYP2C9_Veith and CYP2C9_Substrate_CarbonMangels are two endpoints: only the name of the data set goes
        tokens = key.split("_")
        return " ".join(tokens[:-1] if len(tokens) > 1 and tokens[-1] in ADMET_AUTHORS else tokens)
    groups = [(g, [(admet_label(k), k) for k in keys if any(k in m["admet_ai"]["admet"] for m in compounds)]) for g, keys in ADMET_GROUPS]

    def admet_cell(k, endpoint):
        m = compounds[k]["admet_ai"]
        value, percentile = m["admet"].get(endpoint), m["drugbank_percentiles"].get(f"{endpoint}_drugbank_approved_percentile")
        if percentile is None:
            return "", "", "", f"{endpoint}: not recorded"
        return ("hot" if percentile > 62 else ""), f"--h:{percentile:.0f}%", f"{percentile:.0f}", f"{endpoint}: {value:.3g}, percentile {percentile:.0f} among approved drugs"
    answered = [k for k, m in enumerate(compounds) if m["deeppk"]["endpoints"]]   # the compounds Deep-PK answered for
    endpoints = {(e["category"], e["name"]) for m in compounds for e in m["deeppk"]["endpoints"]}
    calls = [{e["name"]: e for e in compounds[k]["deeppk"]["endpoints"]} for k in answered]
    classified = [(cat, [(nm, nm) for c2, nm in sorted(endpoints) if c2 == cat and any(call.get(nm, {}).get("task") == "classification" for call in calls)]) for cat in DEEPPK_ORDER]

    def call_cell(k, endpoint):
        e = calls[k].get(endpoint)
        if not e:
            return "", "", "", f"{endpoint}: not recorded"
        label = str(e["prediction"])
        cls = CALLS.get(label, ("pos" if label in POSITIVE else "neg" if label.startswith("Non-") else "other",))[0]
        glyph = {"safe": "", "toxic": "!", "pos": "●", "neg": "", "other": "·"}[cls]
        return f"c-{cls}", "", glyph, f'{endpoint}: {label}' + (f' (probability {e["probability"]:.2f})' if e.get("probability") is not None else "")
    tox_rows = []
    for i, k in enumerate(answered):
        toxic, safe = (sum(1 for e in calls[i].values() if e["prediction"] == word) for word in ("Toxic", "Safe"))
        if toxic + safe:
            tox_rows.append((f'{mark(k)}{esc(names[k])}', {"Toxic": toxic, "Safe": safe}))
    tox_total = max((sum(parts.values()) for _, parts in tox_rows), default=0)
    regression = [(cat, [nm for c2, nm in sorted(endpoints) if c2 == cat and all(call.get(nm, {}).get("task") == "regression" for call in calls if nm in call)]) for cat in DEEPPK_ORDER]
    reg_html, past_a_break, on_a_log_scale = "", False, False
    for cat, items in regression:
        rows = ""
        for nm in items:
            pairs = [(answered[i], call[nm]["prediction"]) for i, call in enumerate(calls) if nm in call and isinstance(call[nm]["prediction"], (int, float))]
            if not pairs:
                continue
            drawn, beyond, log = strip(pairs, names, mark)
            past_a_break, on_a_log_scale = past_a_break or beyond, on_a_log_scale or log
            rows += f'<div class="rg-row"><span>{esc(nm)}{" <b class=rg-log>log</b>" if log else ""}</span>{drawn}</div>'
        reg_html += f'<div class="rg-group"><h4>{esc(cat)}</h4>{rows}</div>' if rows else ""
    reg_unit = ("every regression endpoint, as the service answered; one mark for each compound; a strip runs from the lowest to the highest value on its scale"
                + ("; a mark past the dashed end lies far outside the others (more than ten median absolute deviations from the median): its value is in its title" if past_a_break else "")
                + ("; a strip marked log is on a logarithmic scale" if on_a_log_scale else ""))
    reg_panel = panel("Deep-PK: the measured values", symbol_legend(names, answered, mark) + f'<div class="rg two{" has-off" if past_a_break else ""}">{reg_html}</div>', 12, reg_unit) if reg_html else ""
    method = next((compounds[k]["deeppk"].get("method") for k in answered), None) or ""
    profiled = [k for k, m in enumerate(compounds) if m["admet_ai"]["admet"]]   # the compounds ADMET-AI answered for
    admet_table = fingerprint("ADMET-AI endpoints of each compound as the percentile among DrugBank's approved drugs", groups, [names[k] for k in profiled], lambda i, e: admet_cell(profiled[i], e), mark=lambda i: mark(profiled[i]))
    calls_table = (fingerprint("Deep-PK classification endpoints of each compound", classified, [names[k] for k in answered], call_cell, "narrow", mark=lambda i: mark(answered[i]))
                   + '<p class="chart-keys"><span><i class="key c-toxic"></i>Toxic (!)</span><span><i class="key c-safe"></i>Safe</span>'
                   '<span><i class="key c-pos"></i>Inhibitor, substrate, absorbed, bioavailable or penetrable (●)</span><span><i class="key c-neg"></i>Not</span></p>'
                   f'<p class="rest-note">REST service, not reproducible. <span class="mono">{esc(method)}</span></p>') if answered else ""
    n_admet = len(groups) and sum(len(names_) for _, names_ in groups)
    tox_panel = (lambda span: panel("Toxicity calls", f'<div class="{"flow3" if span == 12 else ""}">' + v.stacked("Toxicity endpoints called toxic and safe", tox_rows, {"Toxic": "#dc2626", "Safe": "#10b981"}, {"Toxic": "Toxic", "Safe": "Safe"}) + '</div>',
                                    span, f"of the {tox_total} toxicity endpoints with a call (Deep-PK)") if tox_rows else "")
    admet_panel = panel("ADMET-AI: percentile among approved drugs", admet_table, 12, f"{n_admet} endpoints; the number and the shade are the percentile (0 to 100)") if profiled else ""
    calls_panel = panel("Deep-PK: the calls", calls_table, 12, "every classification endpoint, by category")
    if many:   # a row for each compound in every chart: a mark says the kind, the row says which
        matrix_rows = [("Mass, Da" if label.startswith("Molecular") else label.replace("H-bond", "H"), *rest) for label, *rest in rule5] + [("Violations", "lipinski_violations", 0, 4, None, lambda x: f"{x:g}")]
        drug_cols = [("DrugBank percentile", [(label, key_) for label, key_ in axes])]

        def drug_cell(i, key_):
            percentile = compounds[with_pct[i]]["admet_ai"]["drugbank_percentiles"].get(f"{key_}_drugbank_approved_percentile")
            if percentile is None:
                return "", "", "", f"{key_}: not recorded"
            return ("hot" if percentile > 62 else ""), f"--h:{percentile:.0f}%", f"{percentile:.0f}", f"{key_}: percentile {percentile:.0f} among approved drugs"
        with_pct = [k for k, m in enumerate(compounds) if m["admet_ai"]["drugbank_percentiles"]]
        panels = [
            panel("Physicochemical properties", property_matrix("Physicochemical properties of each structure", [(names[k], compounds[k]["physchem"]) for k in range(len(compounds))], matrix_rows, mark) + legend, 8,
                  "the line is the limit of the rule of five, where it has one; a bar past it is red"),
            panel("Against the approved drugs", fingerprint("Percentile of each property among DrugBank's approved drugs", drug_cols, [names[k] for k in with_pct], drug_cell, mark=lambda i: mark(with_pct[i])), 4,
                  "percentile of each property among DrugBank's approved drugs (ADMET-AI)") if with_pct else "",
            admet_panel, calls_panel, tox_panel(12), reg_panel,
        ]
    else:
        panels = [
            panel("Against the approved drugs", radar(pct, axes) + legend, 4, "percentile of each property among DrugBank's approved drugs (ADMET-AI)") if pct else "",
            panel("Physicochemical properties", bullets(phys, rule5) + f'<p class="viol-line">Rule-of-five violations {violations}</p>' + legend, 4, "the line is the limit of the rule of five, where it has one"),
            tox_panel(4), admet_panel, calls_panel, reg_panel,
        ]
    qed = [m["physchem"].get("qed") for m in compounds if m["physchem"].get("qed") is not None]
    stats = [(len(compounds), "structures profiled"), (len(endpoints) or None, "Deep-PK endpoints each"), (n_admet or None, "ADMET-AI endpoints each"),
             (f"{min(qed):.2f} to {max(qed):.2f}" if qed else None, "QED")]
    return sect("bio", stats, panels)


# ---------------------------------------------------------------- the two pages

def genome_page(dash, viz, links, families=None, go=None):
    sample = dash["sample"]
    organism, strain = (sample.get("organism") or "").strip(), (sample.get("strain") or "").strip()
    title = ((f"<em>{esc(organism)}</em> " if organism else "") + esc(strain)) or esc(sample["sample_id"])
    facts = [f'<span class="mono">{esc(sample["sample_id"])}</span>', "Genome"] + d.taxon_facts(sample) + ([f'Run of {d.day(sample["created_at"])}'] if d.day(sample.get("created_at")) else [])
    parts = [gene_annotation(dash, viz, "genome", links, go, families), bgc_prediction(dash, viz, "genome", links), bgc_annotation(dash, viz, "genome", links, families),
             chemical_structures(dash, viz, "genome", links), chemical_classification(dash, viz, "genome", links), bioactivities(dash, viz, "genome", links)]
    return v.head(dash, title, facts) + sect_nav(["ga", "bp", "ba", "cs", "cc", "bio"]) + "".join(parts)


def starship_page(dash, viz, links, support=None, families=None, go=None):
    """Only the records of the Starship shown: nothing of the other samples of its folder is drawn."""
    sample = dash["sample"]
    summary = (dash.get("final_output") or {}).get("starship_summary") or {}
    facts = [f'{label} <b>{esc(summary[col])}</b>' for col, label in (("family", "Family"), ("navis", "Navis"), ("haplotype", "Haplotype")) if (summary.get(col) or "").strip() and "not recorded" not in summary[col]]
    organism, strain = (sample.get("organism") or "").strip(), (sample.get("strain") or "").strip()
    facts += [(f"<em>{esc(organism)}</em> " if organism else "") + esc(strain), "Starship"] + d.taxon_facts(sample) + ([f'Run of {d.day(sample["created_at"])}'] if d.day(sample.get("created_at")) else [])
    keys = ["gp", "ga", "bp"] + (["ba", "cs", "cc", "bio"] if d.detected(dash) else [])
    parts = [gene_prediction(dash, viz, support), gene_annotation(dash, viz, "starship", links, go, families), bgc_prediction(dash, viz, "starship", links), bgc_annotation(dash, viz, "starship", links, families),
             chemical_structures(dash, viz, "starship", links), chemical_classification(dash, viz, "starship", links), bioactivities(dash, viz, "starship", links)]
    record = d.element_section(dash)
    return (v.head(dash, f'<span class="mono">{esc(sample["sample_id"])}</span>', facts) + sect_nav(keys) + d.element_map(dash, links) + "".join(parts)
            + (f'<div class="dash-cols cols-2"><div class="col">{record}</div></div>' if record else ""))
