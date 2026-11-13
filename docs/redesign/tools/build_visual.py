"""The chart-first versions of the two dashboards (pages e1 to e4), as static HTML bodies.

Same real records and the same words as build_dashboards.py; what changes is the form. Following the three dashboard
skills the owner installed: a row of headline figures with context (kpi-dashboard-design), then rows of chart panels
from summary to detail on a 12-column grid, each panel with a title and its unit (grafana-dashboards), and every chart
carries its actual numbers as text so they can be read back (the quality bar of firecrawl-dashboard-reporting).
Charts are HTML and inline SVG written by hand: the project has no chart library.
"""
import math

import build_dashboards as d
from mock_common import CLASS_COLORS, ROLES, address, bp, class_label, esc

C = 2 * math.pi * 54   # circumference of the donut's ring
TIER_TONES = {"multi_evidence": "var(--tone-1)", "single_evidence": "var(--tone-2)", "anchor_only": "var(--tone-3)"}
ROUTE_TONES = {"A_ASSEMBLE": "#0e7490", "A_PARTIAL": "#06b6d4", "B_HOMOLOGY": "#6366f1", "B_CLASS": "#94a3b8", "REVIEW": "#f59e0b", "SKIP": "#cbd5e1"}
LEVEL_TONES = {"E1": "#0e7490", "E2": "#06b6d4", "E3": "#94a3b8", "E4": "#cbd5e1", "E5": "#e2e8f0"}
STATE_ORDER = ["intact", "disrupted", "truncated", "remnant"]


def panel(title, body, span=4, unit="", tag="", more=""):
    """One chart panel: a title, what its numbers count, the step it comes from."""
    slug = "p-" + "".join(ch if ch.isalnum() else "-" for ch in title.lower())
    sub = f'<span class="p-unit">{unit}</span>' if unit else ""
    return (f'<section class="vpanel s{span}" aria-labelledby="{slug}"><header><h2 id="{slug}">{title}</h2>{sub}{tag}</header>'
            f'<div class="p-body">{body}</div>{more}</section>')


def ring(part, whole, size=44):
    """A small progress ring: a share of a whole, always beside its two numbers."""
    r, c = 18, 2 * math.pi * 18
    share = part / whole if whole else 0
    return (f'<svg class="ring" width="{size}" height="{size}" viewBox="0 0 44 44" aria-hidden="true"><circle cx="22" cy="22" r="{r}" fill="none" stroke="var(--tone-4)" stroke-width="6"/>'
            f'<circle cx="22" cy="22" r="{r}" fill="none" stroke="var(--accent)" stroke-width="6" stroke-dasharray="{share * c:.1f} {c:.1f}" transform="rotate(-90 22 22)"/></svg>')


def kpi(label, value, context, visual="", rule_id=None):
    link = d.rule(rule_id) if rule_id else ""
    return (f'<div class="kpi"><div class="k-text"><p class="k-label">{label}{link}</p><p class="k-value">{value}</p><div class="k-context">{context}</div></div>{visual}</div>')


def donut(name, parts, centre, centre_label):
    """parts: [(label html, count, colour, plain label)]. The legend beside it is the chart's table."""
    total = sum(count for _, count, _, _ in parts) or 1
    offset, arcs = 0.0, []
    for _, count, colour, _ in parts:
        length = count / total * C
        arcs.append(f'<circle cx="70" cy="70" r="54" fill="none" stroke="{colour}" stroke-width="20" stroke-dasharray="{max(0.0, length - 2):.2f} {C:.2f}" stroke-dashoffset="{-offset:.2f}" transform="rotate(-90 70 70)"/>')
        offset += length
    words = ", ".join(f"{plain} {count}" for _, count, _, plain in parts)
    rows = "".join(f'<li><i class="key" style="background:{colour}"></i><span>{label}</span><b>{bp(count)}</b><span class="pct">{count / total:.0%}</span></li>' for label, count, colour, _ in parts)
    return (f'<div class="donut-wrap"><div class="donut" role="img" aria-label="{esc(name)}: {esc(words)}"><svg width="140" height="140" viewBox="0 0 140 140" aria-hidden="true">{"".join(arcs)}</svg>'
            f'<div class="centre"><b>{centre}</b><span>{centre_label}</span></div></div><ul class="keys">{rows}</ul></div>')


def vbars(name, groups, legend):
    """Vertical bars, one group for each item. groups: [(label, [(value, css class)])]"""
    top = max((v for _, bars in groups for v, _ in bars), default=0) or 1
    cols = "".join('<div class="vg"><div class="vb">' + "".join(f'<i class="{cls}" style="height:{v / top * 100:.1f}%{"" if len(groups) > 8 else f";min-width:{len(bp(v))}ch"}"><b>{bp(v)}</b></i>' for v, cls in bars)
                   + f'</div><span>{esc(label)}</span></div>' for label, bars in groups)
    keys = "".join(f'<span><i class="key {cls}"></i>{esc(words)}</span>' for words, cls in legend)
    words = "; ".join(f"{label} " + " and ".join(str(v) for v, _ in bars) for label, bars in groups)
    chart = f'<div class="vbars{" many" if len(groups) > 8 else ""}" role="img" aria-label="{esc(name)}: {esc(words)}">{cols}</div>' + (f'<p class="chart-keys">{keys}</p>' if keys else "")
    return d.scroller(name, chart)


def hbars(caption, rows):
    """Horizontal bars with the number at the end. rows: [(label html, count, colour or None)]"""
    return d.rank_table(caption, [(label, count, (colour, colour) if colour else None, None) for label, count, colour in rows])


def stacked(name, rows, tones, words, scale=None):
    """One stacked bar for each row, all on one scale. rows: [(label html, {key: count})]"""
    top = scale or max((sum(parts.values()) for _, parts in rows), default=0) or 1
    out = []
    for label, parts in rows:
        segs = "".join(f'<i style="width:{parts[k] / top * 100:.2f}%;background:{tones[k]}" title="{esc(words[k])}: {parts[k]}"></i>' for k in tones if parts.get(k))
        said = ", ".join(f"{words[k]} {parts[k]}" for k in tones if parts.get(k))
        out.append(f'<div class="st-row"><span class="st-lab">{label}</span><span class="st-bar" role="img" aria-label="{esc(said)}">{segs}</span><b>{sum(parts.values())}</b></div>')
    present = [k for k in tones if any(parts.get(k) for _, parts in rows)]
    keys = "".join(f'<span><i class="key" style="background:{tones[k]}"></i>{esc(words[k])} {sum(parts.get(k, 0) for _, parts in rows)}</span>' for k in present)
    return f'<div class="stacked" aria-label="{esc(name)}">{"".join(out)}</div><p class="chart-keys">{keys}</p>'


def heatmap(caption, row_names, col_names, value, row_label, col_label):
    """A table whose cells are shaded by their share of the row; every cell prints its count."""
    head = "".join(f'<th scope="col"><span>{col_label(c)}</span></th>' for c in col_names)
    body = []
    for r in row_names:
        total = sum(value(r, c) for c in col_names) or 1
        cells = []
        for c in col_names:
            v = value(r, c)
            share = v / total
            cells.append(f'<td class="{"hot" if share > 0.42 else ""}" style="--h:{min(100, share * 150):.0f}%" title="{esc(c)}: {v} ({share:.0%} of the row)">{v or ""}</td>')
        body.append(f'<tr><th scope="row">{row_label(r)}</th>{"".join(cells)}</tr>')
    return (f'<div class="scroll-x" role="region" aria-label="{esc(caption)}" tabindex="0"><table class="heat"><caption class="sr-only">{esc(caption)}</caption>'
            f'<thead><tr><td></td>{head}</tr></thead><tbody>{"".join(body)}</tbody></table></div>')


def upset(dash):
    """Detector agreement as an UpSet plot: a bar for each combination over a matrix that says which detectors it joins."""
    clusters = dash["clusters"]
    combos = [(names, count) for names, count in d.tally(tuple(d.detectors_of(c)) for c in clusters).items() if names]
    detectors = [name for name in d.DETECTOR_ORDER if any(name in names for names, _ in combos)]
    top = max(count for _, count in combos)
    bars = "".join(f'<div class="u-col"><b>{count}</b><i style="height:{count / top * 100:.0f}%"></i></div>' for _, count in combos)
    rows = []
    for det in detectors:
        total = sum(count for names, count in combos if det in names)
        dots = "".join(f'<span class="u-dot{" on" if det in names else ""}"></span>' for names, _ in combos)
        rows.append(f'<div class="u-name">{esc(det)}<b>{total}</b></div><div class="u-dots">{dots}</div>')
    said = "; ".join(f'{" + ".join(names)}: {count}' for names, count in combos)
    return (f'<div class="upset" role="img" aria-label="Clusters by the detectors that called them. {esc(said)}" style="--n:{len(combos)}">'
            f'<div class="u-name"></div><div class="u-bars">{bars}</div>{"".join(rows)}</div>')


def scatter(dash, links):
    """Every cluster by its length and its number of genes: the class is the colour and the legend, the tier the fill."""
    clusters = dash["clusters"]
    x_max = math.ceil(max(c["end"] - c["start"] + 1 for c in clusters) / 10_000) * 10
    y_max = math.ceil(max(c["genes"] for c in clusters) / 5) * 5
    points = []
    for c in clusters:
        kb_len = (c["end"] - c["start"] + 1) / 1000
        fill, edge = CLASS_COLORS.get(c["class"], CLASS_COLORS["Other"])
        solid = c.get("tier") == "multi_evidence"
        href = links.get(c["id"], address(dash["sample"]["key"], c["id"], "bgc-mining"))
        words = d.cluster_words(c)
        points.append(f'<a class="pt{"" if solid else " open"}" href="{esc(href)}" style="left:{kb_len / x_max * 100:.2f}%;bottom:{c["genes"] / y_max * 100:.2f}%;--c:{fill};--e:{edge}" aria-label="{esc(words)}" title="{esc(words)}"></a>')
    xt = "".join(f'<span style="left:{v / x_max * 100:.1f}%">{v}</span>' for v in range(0, x_max + 1, 20))
    yt = "".join(f'<span style="bottom:{v / y_max * 100:.1f}%">{v}</span>' for v in range(0, y_max + 1, 10))
    classes = [name for name, _ in d.classes_in_order(clusters)]
    keys = "".join(f"<span>{class_label(name)}</span>" for name in classes)
    return (f'<div class="scatter"><div class="y-ticks" aria-hidden="true">{yt}</div><div class="plot">{"".join(points)}</div><div class="x-ticks" aria-hidden="true">{xt}</div>'
            f'<span class="y-title">genes</span><span class="x-title">length, kb</span></div>'
            f'<p class="chart-keys">{keys}<span><i class="pt-key"></i>multi_evidence</span><span><i class="pt-key open"></i>single_evidence</span></p>')


def histogram(name, values, step, unit):
    top_bin = int(max(values) // step)
    bins = [0] * (top_bin + 1)
    for v in values:
        bins[int(v // step)] += 1
    top = max(bins)
    bars = "".join(f'<div class="hb" title="{i * step:,} to {(i + 1) * step:,} {unit}: {n}"><i style="height:{n / top * 100:.0f}%"></i></div>' for i, n in enumerate(bins))
    said = ", ".join(f"{i * step} to {(i + 1) * step}: {n}" for i, n in enumerate(bins) if n)
    marks = sorted({0, len(bins) // 2, len(bins)})
    ticks = "".join(f'<span style="left:{m / len(bins) * 100:.1f}%">{m * step:,}</span>' for m in marks)
    return f'<div class="histo" role="img" aria-label="{esc(name)}, {unit}. {esc(said)}">{bars}</div><div class="h-ticks" aria-hidden="true">{ticks}</div>'


def role_parts(counts):
    return [(esc(ROLES.get(r, (r,))[0]), n, ROLES.get(r, ROLES["unknown"])[1], ROLES.get(r, (r,))[0]) for r, n in sorted(counts.items(), key=lambda item: -item[1]) if n]


def level_parts(levels):
    return [(f'<abbr title="{esc(d.LEVEL_NAMES[k])}">{k}</abbr>', levels[k], LEVEL_TONES[k], k) for k in LEVEL_TONES if levels.get(k)]


def head(dash, title, facts):
    return (f'<div class="dash-head"><div class="who"><h1>{title}</h1><p class="facts">{"".join(f"<span>{f}</span>" for f in facts)}</p></div>'
            f'{d.files_menu(dash)}</div>{d.step_alerts(dash)}')


# ---------------------------------------------------------------- genome

def genome_visual(dash, links):
    sample, clusters, genes = dash["sample"], dash["clusters"], dash["genes"]
    n = len(clusters)
    key = sample["key"]
    organism, strain = (sample.get("organism") or "").strip(), (sample.get("strain") or "").strip()
    title = ((f"<em>{esc(organism)}</em> " if organism else "") + esc(strain)) or esc(sample["sample_id"])
    facts = [f'<span class="mono">{esc(sample["sample_id"])}</span>', "Genome"] + d.taxon_facts(sample) + ([f'Run of {d.day(sample["created_at"])}'] if d.day(sample.get("created_at")) else [])
    tiers = dash.get("tier_summary") or {}
    multi = tiers.get("multi_evidence", 0)
    labelled = sum(1 for c in clusters if (c.get("curated") or {}).get("label") in ("S1", "S2", "S3"))
    structures = sum(1 for c in clusters if c.get("structure_basis") in ("curated", "curated_analogue", "predicted"))
    roles, levels = {}, {}
    for c in clusters:
        for k, v in (c.get("role_counts") or {}).items():
            roles[k] = roles.get(k, 0) + v
        for k, v in (c.get("level_counts") or {}).items():
            levels[k] = levels.get(k, 0) + v
    total_genes = sum(roles.values())
    with_role = total_genes - roles.get("unknown", 0) - roles.get("unknown_conserved", 0)
    strong = levels.get("E1", 0) + levels.get("E2", 0)
    total_bp = sum(c["end"] - c["start"] + 1 for c in clusters)
    kpis = [
        kpi("Clusters", n, f'on {len({c["scaffold"] for c in clusters})} scaffolds, {total_bp / 1e6:.2f} Mb'),
        kpi("Two or more detector types", f"{multi} <small>of {n}</small>", "tier multi_evidence", ring(multi, n), "BM-9"),
        kpi("Curated label S1 to S3", f"{labelled} <small>of {n}</small>", "resemble a curated cluster", ring(labelled, n), "BA-31"),
        kpi("With a structure of record", f"{structures} <small>of {n}</small>", "curated or predicted", ring(structures, n), "CJ-1"),
        kpi("Genes with an assigned role", f"{with_role} <small>of {total_genes}</small>", "the rest are of unknown role", ring(with_role, total_genes), "BA-11"),
        kpi("Genes at level E1 or E2", f"{strong} <small>of {total_genes}</small>", "characterized or verified", ring(strong, total_genes), "BA-5"),
    ]
    by_class = d.classes_in_order(clusters)
    class_parts = [(esc(name), len(members), CLASS_COLORS.get(name, CLASS_COLORS["Other"])[0], name) for name, members in by_class]
    route_rows = [(class_label(name), d.tally(c.get("route") for c in members if c.get("route"))) for name, members in by_class]
    tier_rows = [(class_label(name), d.tally(c.get("tier") for c in members if c.get("tier"))) for name, members in by_class]
    class_of = {c["id"]: c["class"] for c in clusters}
    cell = {}
    for g in genes:
        if g.get("role"):
            pair = (class_of.get(g["cluster"]), g["role"])
            cell[pair] = cell.get(pair, 0) + 1
    role_cols = [r for r in ROLES if roles.get(r)]
    labels = d.tally((c.get("curated") or {}).get("label") or "none" for c in clusters)
    label_rows = [(f'<span class="mono">{k}</span> {esc(d.LABEL_WORDS[k])}', labels[k], None) for k in ("S1", "S2", "S3", "S4") if labels.get(k)] + ([("No curated label", labels["none"], None)] if labels.get("none") else [])
    step = d.step_tag
    panels = [
        panel("Clusters by class", donut("Clusters by class", class_parts, n, "clusters"), 4, "clusters", step("bgc_mining")),
        panel("Detector agreement", upset(dash), 4, "clusters called by each combination", step("bgc_mining")),
        panel("Cluster size", scatter(dash, links), 4, "one point for each cluster", step("bgc_mining")),
        panel("Evidence tier by class " + d.rule("BM-9"), stacked("Tier by class", tier_rows, TIER_TONES, {k: k for k in TIER_TONES}), 4, "clusters", step("bgc_mining")),
        panel("Structure route by class " + d.rule("CS-5"), stacked("Structure route by class", route_rows, ROUTE_TONES, d.ROUTE_WORDS), 4, "clusters", step("chemical_structure")),
        panel("Curated label " + d.rule("BA-31"), hbars("Clusters by curated label", label_rows), 4, "clusters", step("bgc_annotate")),
        panel("Gene roles by class " + d.rule("BA-11"),
              heatmap("Genes of the clusters by class and role; a cell is shaded by its share of the row", [name for name, _ in by_class], role_cols,
                      lambda r, c: cell.get((r, c), 0), class_label, lambda c: esc(ROLES[c][0])), 8, "genes; shading is the share of the row", step("bgc_annotate")),
        panel("Evidence level of the genes " + d.rule("BA-5"), donut("Genes by evidence level", level_parts(levels), total_genes, "genes"), 4, "genes", step("bgc_annotate")),
    ]
    tables = "".join(f'<div class="col">{part}</div>' for part in (d.references_section(dash, links), d.captains_section(dash, links)) if part)
    return (head(dash, title, facts) + f'<div class="kpis">{"".join(kpis)}</div><div class="vgrid">{"".join(panels)}</div>'
            + d.atlas(dash, links).replace(d.headline(dash), "") + f'<div class="dash-cols cols-2">{tables}</div>'
            + d.more_link(address(key, "all", "clusters"), "All clusters as a table"))


# ---------------------------------------------------------------- Starship

def range_strip(value, q, unit):
    """Where this element stands among the Starships of its results folder: the range, the middle half, the median, and a mark."""
    lo, hi = q["min"], q["max"]

    def x(v):
        return (math.log10(v) - math.log10(lo)) / (math.log10(hi) - math.log10(lo)) * 100
    return (f'<div class="strip-ctx" role="img" aria-label="Among the {q["n"]} Starships of the folder: {q["min"]:,} to {q["max"]:,} {unit}, median {q["median"]:,}; this element {value:,}">'
            f'<i class="iqr" style="left:{x(q["p25"]):.1f}%;width:{x(q["p75"]) - x(q["p25"]):.1f}%"></i><i class="med" style="left:{x(q["median"]):.1f}%"></i>'
            f'<i class="me" style="left:{min(98.5, max(1.5, x(max(lo, min(hi, value))))):.1f}%"></i></div>')


def machinery_matrix(dash):
    components = dash.get("components") or []
    if not components:
        return ""
    states = [s for s in STATE_ORDER if any(c.get("state") == s for c in components)]
    count = d.tally((c["family"], c.get("state")) for c in components)
    head_ = "".join(f'<th scope="col"><span class="st-word">{d.state_mark(s)}{esc(d.STATE_WORDS[s].split(" (")[0])}</span></th>' for s in states)
    body = []
    for family in d.FAMILY_ORDER:
        cells = "".join(f'<td>{"".join(d.state_mark(s) for _ in range(count.get((family, s), 0)))}<span class="sr-only">{count.get((family, s), 0)}</span></td>' for s in states)
        total = sum(count.get((family, s), 0) for s in states)
        body.append(f'<tr class="{"" if total else "none"}"><th scope="row">{esc(d.FAMILY_WORDS[family])}</th>{cells}<td class="num mono">{total or "no locus"}</td></tr>')
    return d.scroller("Machinery by family and state", '<table class="matrix"><caption class="sr-only">Loci of each starfish gene family by the state of the gene on them; one mark is one locus</caption>'
                      f'<thead><tr><td></td>{head_}<th scope="col" class="num">Loci</th></tr></thead><tbody>{"".join(body)}</tbody></table>')


def starship_visual(dash, links, batch):
    sample, genes = dash["sample"], dash["genes"]
    gp = dash.get("gene_prediction") or {}
    key = sample["key"]
    summary = (dash.get("final_output") or {}).get("starship_summary") or {}
    facts = [f'{label} <b>{esc(summary[col])}</b>' for col, label in (("family", "Family"), ("navis", "Navis"), ("haplotype", "Haplotype")) if (summary.get(col) or "").strip() and "not recorded" not in summary[col]]
    organism, strain = (sample.get("organism") or "").strip(), (sample.get("strain") or "").strip()
    facts += [(f"<em>{esc(organism)}</em> " if organism else "") + esc(strain), "Starship"] + d.taxon_facts(sample) + ([f'Run of {d.day(sample["created_at"])}'] if d.day(sample.get("created_at")) else [])
    components = dash.get("components") or []
    intact = sum(1 for c in components if c.get("state") == "intact")
    total = gp.get("gene_count") or len(genes)
    named = sum(1 for g in genes if g.get("product_source") not in (None, "none"))
    tools = {p["label"]: p for p in gp.get("predictors") or []}
    supported = (tools.get("miniprot") or {}).get("genes_supported")
    clusters = d.detected(dash)
    length = gp.get("input_length_bp") or 0
    folder = f'among the {batch["samples_in_folder"]} of the folder'
    kpis = [
        kpi("Element length", f'{bp(length)} <small>bp</small>', range_strip(length, batch["element_length_bp"], "bp") + folder),
        kpi("Genes kept", total, range_strip(total, batch["genes_kept"], "genes") + folder),
        kpi("Captains", len(dash.get("captains") or []), "starfish calls", "", "BM-14"),
        kpi("Components intact", f"{intact} <small>of {len(components)}</small>", "loci of the six gene families", ring(intact, len(components)), "GP-12") if components else "",
        kpi("Protein-supported genes", f"{supported} <small>of {total}</small>", "an intact alignment (miniprot)", ring(supported, total)) if supported is not None else "",
        kpi("Genes with a product name", f"{named} <small>of {total}</small>", "named by the annotation", ring(named, total)),
    ]
    if clusters:
        kpis.append(kpi("Clusters detected", len(clusters), ", ".join(c["class"] for c in clusters)))
    elif (dash.get("whole_starship_bgc") or {}).get("applied"):
        kpis.append(kpi("Clusters detected", 0, "no detector called one"))
    predictors = [(p["label"], [(p["genes_called"], "all"), (p["genes_kept"], "kept")]) for p in gp.get("predictors") or []
                  if p["role"] in ("predictor", "consensus") and p.get("genes_called") is not None and isinstance(p.get("genes_kept"), int)]
    flags = [(esc((d.GENE_FLAG_WORDS[k].split(" (")[0]).capitalize()), v, None) for k, v in (gp.get("gene_flags") or {}).items() if k in d.GENE_FLAG_WORDS and v]
    roles = d.tally(g["role"] for g in genes if g.get("role"))
    levels = d.tally(g["level"] for g in genes if g.get("level"))
    sources = d.tally((g.get("product_source") or "none").replace("funsuite:", "") for g in genes)
    source_rows = [(f'<span class="mono">{esc(k)}</span>' if k != "none" else "No name (hypothetical protein)", v, None) for k, v in sources.items()]
    places = d.tally(g["localization"] for g in genes if g.get("localization"))
    tag = d.plain_tag("Gene Prediction")
    panels = [
        panel("Machinery " + d.rule("GP-12"), machinery_matrix(dash), 4, "one mark is one locus", tag) if components else "",
        panel("Models proposed and genes kept", vbars("Gene models each predictor proposed, and kept genes that resulted from it", predictors,
                                                      [("proposed", "all"), ("kept", "kept")]), 4, "gene models", tag) if predictors else "",
        panel("Gene models to read with care", hbars("Kept genes that carry a flag", flags), 4, f"of {total} kept genes", tag) if flags else "",
        panel("Genes by role " + d.rule("BA-11"), donut("Genes by role", role_parts(roles), len(genes), "genes"), 4, "genes", d.step_tag("bgc_annotate")),
        panel("Evidence level " + d.rule("BA-5"), donut("Genes by evidence level", level_parts(levels), len(genes), "genes"), 4, "genes", d.step_tag("bgc_annotate")),
        panel("Gene length", histogram("Genes by length", [g["end"] - g["start"] + 1 for g in genes], 500, "bp"), 4, "genes in bins of 500 bp", tag),
        panel("Where a product name comes from", hbars("Genes by the naming rule that named them", source_rows), 6, "genes, by naming rule", d.step_tag("bgc_annotate")),
        panel("Predicted localization", hbars("Genes by predicted localization", [(esc(k), v, None) for k, v in places.items()]), 6, "genes (DeepLoc)", d.step_tag("bgc_annotate")) if places else "",
    ]
    record = d.element_section(dash)
    return (head(dash, f'<span class="mono">{esc(sample["sample_id"])}</span>', facts) + f'<div class="kpis">{"".join(kpis)}</div>' + d.element_map(dash, links)
            + d.clusters_section(dash, links) + f'<div class="vgrid">{"".join(panels)}</div>' + (f'<div class="dash-cols cols-2"><div class="col">{record}</div></div>' if record else "")
            + d.more_link(address(key, "all", "genes"), f"All {len(genes)} genes as a table"))
