"""Build the static HTML mock-ups of the navigation proposal from the real records in mockups/data/.

Usage: python3 docs/redesign/tools/build_mockups.py
Writes docs/redesign/mockups/*.html (plain HTML that links mockup.css; no build step, no script).

Every label, id, count and coordinate comes from the snapshots under mockups/data/:
  genome.json, starship.json, samples.json   made by snapshot_mockup_data.py (the server's own answers)
  explorer.json                              made by scrape_explorer.js (the app's cluster table as rendered)
  view_widths.json                           made by capture_mockups.js in mode "widths" (measured item widths)
The one exception is a9-stress-long-ids, which says so on the page: its ids and row count are DERIVED from the
genome's records (longer names, the 49 rows repeated) to show how the bars behave beyond the real data.

The pickers and the More menu are <details> elements, so they open in a browser without script. In the app they
would be a button with aria-expanded and a panel, with the keys the proposal lists (section 6.3).
"""
import json
import math

import build_dashboards as dashboards
import build_sections as sections
import build_visual as visual
from mock_common import (
    BACK,
    BAR_PAD,
    BRAND,
    CHEVRON,
    CLUSTER_VIEWS,
    CURRENT_PAGE,
    CURRENT_TRUE,
    DATA,
    DIVIDER,
    FILE,
    LEFT,
    MOON,
    OUT,
    PULSE,
    RIGHT,
    ROLE_BY_LABEL,
    ROLES,
    SCOPE_WORDS,
    OPTIONAL_GENOME_VIEWS,
    SCROLLBAR_ALLOWANCE,
    STEPS,
    TOOL_NAMES,
    VIEW_GAP,
    VIEW_TITLES,
    WHOLE_VIEWS,
    address,
    bp,
    class_label,
    esc,
    id_value,
    kb,
    organism_words,
    swatch,
)


def picker(kind, name, caption, value, popover, open_pop, id_chars):
    return (f'<details class="pick pick-{kind}" style="--id-ch:{id_chars}"{" open" if open_pop else ""}>'
            f'<summary class="picker" aria-label="{esc(name)}"><span class="lines"><span class="cap">{caption}</span>{value}</span>{CHEVRON}</summary>'
            f'{popover}</details>')


def kind_of(data):
    """`starship` when the dataset records that BGC Mining read Gene Prediction's output (the app's readsStepZeroOutput), else `genome`."""
    sample = data["sample"]
    return "starship" if sample.get("kind") == "starship" or sample.get("has_gene_prediction") else "genome"


def detected(data):
    """The clusters a detector called: the whole-sequence BGC of a Starship is not one and is never offered as a cluster."""
    return [c for c in data["clusters"] if not c.get("whole_sequence")]


def sample_popover(samples, current_key):
    """Every sample opens on its dashboard: the list does not say which kind a sample is, so no other view can be promised."""
    groups = {}
    for s in samples:
        groups.setdefault(s.get("folder_path") or "Results folder of this server", []).append(s)
    blocks = []
    for folder, members in groups.items():
        rows = []
        for s in members:
            current = CURRENT_TRUE if s["id"] == current_key else ""
            rows.append(f'<li><a href="{esc(address(s["id"], "all", "dashboard"))}"{current}><span class="mono id">{esc(s["name"])}</span>'
                        f'<span class="org">{organism_words(s)}</span></a></li>')
        blocks.append(f'<p class="group">{esc(folder)} ({len(members)})</p><ul aria-label="{esc(folder)}">{"".join(rows)}</ul>')
    return (f'<div class="pop pop-sample" role="group" aria-label="Samples"><p class="pop-title">Samples</p>'
            f'<input type="search" aria-label="Filter the samples" placeholder="Filter {len(samples)} samples by id, organism or strain">'
            f'<p class="hint"><span>Type to filter. Down and Up move through the list, Enter opens, Esc closes.</span>'
            f'<span role="status">{len(samples)} of {len(samples)} samples</span></p>'
            f'<div class="list">{"".join(blocks)}</div>'
            f'<p class="pop-foot"><a href="#/">Open another results folder, or start a job (Home)</a></p></div>')


def cluster_popover(data, current_id, view):
    clusters = detected(data)
    rows = []
    for index, c in enumerate(clusters, 1):
        current = CURRENT_TRUE if c["id"] == current_id else ""
        rows.append(f'<li><a href="{esc(address(data["sample"]["key"], c["id"], view))}"{current}><span class="num">{index}</span>'
                    f'<span class="mono id">{esc(c["id"])}</span>{class_label(c["class"])}'
                    f'<span class="len">{kb(c["start"], c["end"])}</span><span class="genes">{c["genes"]} {"gene" if c["genes"] == 1 else "genes"}</span></a></li>')
    return (f'<div class="pop pop-cluster" role="group" aria-label="Clusters of {esc(data["sample"]["sample_id"])}">'
            f'<p class="pop-title">Clusters of {esc(data["sample"]["sample_id"])}</p>'
            f'<input type="search" aria-label="Filter the clusters" placeholder="Filter {len(clusters)} clusters by id, class or scaffold">'
            f'<p class="hint"><span>Type to filter. Down and Up move through the list, Enter opens, Esc closes.</span>'
            f'<span role="status">{len(clusters)} of {len(clusters)} clusters</span></p>'
            f'<ol class="list">{"".join(rows)}</ol></div>')


def trail(data, cluster, view, open_pop, samples, scope_href=None):
    """Sample picker, the whole sample, cluster picker, Prev and Next: one control per level, every choice a link.

    The words of the whole-sample level follow the kind of input (Whole genome, Whole Starship) and are always shown, so
    the path always says which scope the views below belong to. A Starship on which no detector called a cluster has no
    cluster level: its path ends at Whole Starship, with no picker that would open an empty list.
    """
    sample, kind, clusters = data["sample"], kind_of(data), detected(data)
    key = sample["key"]
    cluster_view = view if view in {s for s, _, _ in STEPS + CLUSTER_VIEWS[kind]} else "bgc-mining"
    organism = organism_words(sample)
    sample_name = f'Sample: {sample["sample_id"]}' + (f', {sample.get("organism", "")} {sample.get("strain", "")}'.rstrip() if organism else "")
    out = [picker("sample", sample_name, organism or "Sample", id_value(sample["sample_id"]),
                  sample_popover(samples, key), open_pop == "sample", len(sample["sample_id"]))]
    # Prev and Next sample, for a sample of a results folder that holds several: a batch of Starships is read one after another
    siblings = [s for s in samples if s.get("folder") and s.get("folder") == next((x.get("folder") for x in samples if x["id"] == key), None)]
    if len(siblings) > 1:
        position = next(i for i, s in enumerate(siblings) if s["id"] == key)

        def hop(target, label, icon):
            if target is None:
                return f'<a class="icon-btn" role="link" aria-disabled="true" tabindex="0" aria-label="No {label} sample in this folder">{icon}</a>'
            return f'<a class="icon-btn" href="{esc(address(target["id"], "all", "dashboard"))}" aria-label="{label.capitalize()} sample: {esc(target["name"])}">{icon}</a>'
        out.append('<span class="stepper">' + hop(siblings[position - 1] if position > 0 else None, "previous", LEFT)
                   + hop(siblings[position + 1] if position + 1 < len(siblings) else None, "next", RIGHT) + '</span>')
    out.append(f'<span class="crumb" aria-hidden="true">{RIGHT}</span>')
    scope = SCOPE_WORDS[kind]
    if cluster:   # from a cluster: the way back to the dashboard of the whole sample
        out.append(f'<a class="scope" href="{esc(scope_href or address(key, "all", "dashboard"))}">{scope}</a>')
    else:         # the whole sample is the scope: the path's current level, plain text
        out.append(f'<span class="scope"{CURRENT_TRUE}>{scope}</span>')
    if kind == "starship" and not clusters:
        return f'<nav class="trail" aria-label="Sample and scope">{"".join(out)}</nav>'
    out.append(f'<span class="crumb" aria-hidden="true">{RIGHT}</span>')
    popover = cluster_popover(data, cluster["id"] if cluster else None, cluster_view)
    if cluster:
        position = next(i for i, c in enumerate(clusters) if c["id"] == cluster["id"])
        caption = f'Cluster {position + 1} of {len(clusters)} <span class="dot" aria-hidden="true">·</span> {class_label(cluster["class"])}'
        name = f'Cluster: {cluster["id"]}, {position + 1} of {len(clusters)}, {cluster["class"]}'
        out.append(picker("cluster", name, caption, id_value(cluster["id"]), popover, open_pop == "cluster", len(cluster["id"])))
        if len(clusters) > 1:
            def step(target, label, icon):
                if target is None:
                    return f'<a class="icon-btn" role="link" aria-disabled="true" tabindex="0" aria-label="No {label} cluster">{icon}</a>'
                return f'<a class="icon-btn" href="{esc(address(key, target["id"], cluster_view))}" aria-label="{label.capitalize()} cluster: {esc(target["id"])}">{icon}</a>'
            out.append('<span class="stepper">' + step(clusters[position - 1] if position > 0 else None, "previous", LEFT)
                       + step(clusters[position + 1] if position + 1 < len(clusters) else None, "next", RIGHT) + '</span>')
    else:
        words = "Choose a cluster" if clusters else "No cluster in this sample"
        count = f'{len(clusters)} {"cluster" if len(clusters) == 1 else "clusters"}'
        out.append(picker("cluster", f"Cluster: none chosen, {count} in this sample", count, id_value(words, mono=False), popover,
                          open_pop == "cluster", len(words)))
    return f'<nav class="trail" aria-label="Sample and cluster">{"".join(out)}</nav>'


def menu_items(data, cluster):
    """The one view menu. A cluster: the five steps, then what only a cluster has. The whole sample: its dashboard, then the
    lists a dashboard cannot hold. Both depend on the kind of input. Returns the items (None is the divider) and the name
    under which the measured widths of this menu are kept."""
    kind = kind_of(data)
    if cluster:
        return STEPS + [None] + CLUSTER_VIEWS[kind], ("cluster" if kind == "genome" else "cluster_starship")
    if kind == "genome":
        return WHOLE_VIEWS[kind] + [v for v in OPTIONAL_GENOME_VIEWS if v[0] in data.get("optional_views", ())], "genome"
    return list(WHOLE_VIEWS[kind]), "starship"


def view_link(slug, number, title, href, current, extra=""):
    name = f' aria-label="Step {number}: {esc(title)}"' if number is not None else ""
    badge = f'<span class="n" aria-hidden="true">{number}</span>' if number is not None else ""
    return f'<a class="view{extra}" href="{esc(href)}"{name}{CURRENT_PAGE if current else ""}>{badge}<span class="t" data-t="{esc(title)}">{esc(title)}</span></a>'


def more_states(kind, current_index, widths, divider_at):
    """Which items leave the bar, in which order, and the page width under which each one does.

    The rule reads the WIDTH OF THE BAR only, never the data: items leave from the end, the current view never leaves,
    and a `More` button takes their place. Returns [(index of the item, width below which it is hidden)].
    """
    w = widths[kind]
    rights, item_widths, more = w["rights"], w["widths"], w["more"]
    order = [i for i in range(len(rights) - 1, -1, -1) if i != current_index]
    out, hidden = [], set()
    for index in order:
        # the width the bar needs while this item is still shown (with everything hidden so far already in More)
        shown = [i for i in range(len(rights)) if i not in hidden]
        prefix = max(i for i in shown if all(j in shown for j in range(i + 1))) if 0 in shown else -1
        need = rights[prefix] if prefix >= 0 else BAR_PAD
        for i in shown:
            if i > prefix:
                need += VIEW_GAP + item_widths[i]
        if divider_at is not None and prefix < divider_at and any(i >= divider_at for i in shown):
            need += VIEW_GAP + DIVIDER
        if hidden:
            need += VIEW_GAP + more
        out.append((index, math.ceil(need + BAR_PAD + SCROLLBAR_ALLOWANCE)))
        hidden.add(index)
    return out


def view_menu(data, cluster, current, links, widths, more_open=False):
    sample = data["sample"]
    scope = cluster["id"] if cluster else "all"
    items, kind = menu_items(data, cluster)
    real = [item for item in items if item is not None]
    current_index = next(i for i, (slug, _, _) in enumerate(real) if slug == current)
    out, more_rows, index = [], [], 0
    for item in items:
        if item is None:
            out.append(f'<span class="view-gap g-{index}" aria-hidden="true"></span>')
            continue
        slug, number, title = item
        href = (links or {}).get(slug, address(sample["key"], scope, slug))
        out.append(view_link(slug, number, title, href, slug == current, f" v-{index}"))
        more_rows.append(f'<li class="m-{index}">{view_link(slug, number, title, href, False)}</li>')
        index += 1
    out.append(f'<details class="more"{" open" if more_open else ""}><summary class="view">More{CHEVRON}</summary>'
               f'<ul class="pop pop-more">{"".join(more_rows)}</ul></details>')
    rules = []
    if widths and kind in widths:
        divider_at = items.index(None) if None in items else None   # the divider stands before this item
        states = more_states(kind, current_index, widths, divider_at)
        for item_index, below in states:
            rules.append(f"@media (width < {below}px) {{ .v-{item_index} {{ display: none; }} .m-{item_index} {{ display: block; }} .more {{ display: block; }} }}")
        # the divider goes once nothing after it is left in the bar
        if divider_at is not None:
            after = [below for item_index, below in states if item_index >= divider_at]
            if len(after) == len(real) - divider_at and after:
                rules.append(f"@media (width < {min(after)}px) {{ .g-{divider_at} {{ display: none; }} }}")
    words = f'Views of {esc(cluster["id"])}' if cluster else f"Views of the {SCOPE_WORDS[kind_of(data)].lower()}"
    return f'<nav class="bar bar-views" aria-label="{words}">{"".join(out)}</nav>', "\n".join(rules)


def app_links(current=None, job=False):
    def mark(slug):
        return CURRENT_PAGE if slug == current else ""
    pill = (f'<a class="job" href="#/progress" aria-label="Executing Steps: the pipeline is running, open the live progress">{PULSE}'
            '<span>Executing Steps</span></a>') if job else ""
    return (f'{pill}<nav class="app-links" aria-label="Application">'
            f'<a href="#/pipeline" aria-label="About FunSuite-BGC-NP"{mark("about")}><span class="long">About FunSuite-BGC-NP</span><span class="short">About</span></a>'
            f'<a href="#/help"{mark("help")}>How to Use</a>'
            f'<button type="button" class="icon-btn" aria-label="Switch to Dark Mode">{MOON}</button></nav>')


def brand():
    return f'<a class="brand" href="#/" aria-label="FunSuite-BGC-NP: Home, start a job or open results">{BRAND}<span>FunSuite-BGC-NP</span></a>'


def bars(data, cluster, current, widths, open_pop=None, samples=(), links=None, job=False, more_open=False):
    menu, rules = view_menu(data, cluster, current, links, widths, more_open)
    longest = max(len(data["sample"]["sample_id"]), len(cluster["id"]) if cluster else 0)
    tight = " tight" if longest > 32 else ""   # the app would measure the bar; the static page reads the id lengths
    scope_href = (links or {}).get("__scope__")
    return (f'<header class="bars"><div class="bar bar-context{tight}">{brand()}<span class="sep" aria-hidden="true"></span>'
            f'{trail(data, cluster, current, open_pop, samples, scope_href)}<span class="spacer"></span>{app_links(job=job)}</div>{menu}</header>'), rules


def gene_strip(cluster, selected=None):
    genes = cluster["gene_rows"]
    low = min([cluster["start"]] + [g["start"] for g in genes])
    high = max([cluster["end"]] + [g["end"] for g in genes])
    width, scale = 1200.0, 1200.0 / (high - low)
    shapes, counts = [], {}
    for g in genes:
        x1, x2 = (g["start"] - low) * scale, (g["end"] - low) * scale
        head = min(9.0, (x2 - x1) / 2)
        role = g["role"] if g["role"] in ROLES else "unknown"
        label, fill, edge = ROLES[role]
        counts[role] = counts.get(role, 0) + 1
        if g["strand"] == 1:
            points = f"{x1:.1f},16 {x2 - head:.1f},16 {x2:.1f},28 {x2 - head:.1f},40 {x1:.1f},40"
        elif g["strand"] == -1:
            points = f"{x2:.1f},16 {x1 + head:.1f},16 {x1:.1f},28 {x1 + head:.1f},40 {x2:.1f},40"
        else:
            points = f"{x1:.1f},16 {x2:.1f},16 {x2:.1f},40 {x1:.1f},40"
        # A second cue beside the hue: an unknown gene is drawn as an outline, every other role as a filled shape with a darker edge
        paint = 'fill="var(--surface)" stroke="var(--control)" stroke-dasharray="3 2"' if role == "unknown" else f'fill="{fill}" stroke="{edge}"'
        if g["locus_tag"] == selected:
            paint = f'fill="{fill}" stroke="var(--mark)"'
        stroke = "2.5" if g["locus_tag"] == selected else "1"
        shapes.append(f'<polygon points="{points}" {paint} stroke-width="{stroke}" vector-effect="non-scaling-stroke">'
                      f'<title>{esc(g["locus_tag"])}: {esc(g["product"] or "no product recorded")} ({esc(label)})</title></polygon>')
    legend = "".join(f'<span>{swatch((ROLES[r][1], ROLES[r][2]), " sw-open" if r == "unknown" else "")}{esc(ROLES[r][0])} {counts[r]}</span>'
                     for r in ROLES if r in counts)
    roles_words = ", ".join(f"{ROLES[r][0]} {counts[r]}" for r in ROLES if r in counts)
    return (f'<section class="strip" aria-label="Genes of {esc(cluster["id"])}">'
            f'<div class="axis"><span class="mono">{bp(low)}</span><span>{esc(cluster["scaffold"])}, {len(genes)} genes by role (BGC Annotate)</span><span class="mono">{bp(high)}</span></div>'
            f'<svg viewBox="0 0 {width:.0f} 56" preserveAspectRatio="none" role="img" aria-label="Gene map of {esc(cluster["id"])}: {len(genes)} genes. {esc(roles_words)}.">'
            f'<line x1="0" y1="28" x2="{width:.0f}" y2="28" stroke="var(--control)" stroke-width="1" vector-effect="non-scaling-stroke"/>{"".join(shapes)}</svg>'
            f'<div class="legend">{legend}<button type="button" class="link-btn" aria-expanded="false">Show the full track</button></div></section>')


def cluster_head(cluster, tier_words):
    return (f'<div class="page-head"><h1 class="mono">{esc(cluster["id"])}</h1>{class_label(cluster["class"])}'
            f'<span class="fact">Consensus tier <span class="mono">{esc(cluster["tier"])}</span>{esc(tier_words)}</span>'
            f'<span class="fact mono">{esc(cluster["scaffold"])}:{bp(cluster["start"])}-{bp(cluster["end"])} ({kb(cluster["start"], cluster["end"])})</span>'
            f'<span class="fact">{cluster["genes"]} {"gene" if cluster["genes"] == 1 else "genes"}</span></div>')


def sample_head(view, explorer):
    """The view's name as the page heading, and the facts of today's organism panel on one line."""
    panel = explorer["organism_panel"]
    facts, index = [], 0
    while index < len(panel):
        item = panel[index]
        if item.isdigit() and index + 1 < len(panel):     # "49", "BGCs" are one fact
            facts.append(f"{item} {panel[index + 1]}")
            index += 2
        elif index + 1 < len(panel) and panel[index + 1] == "›":   # the lineage is one fact
            lineage = [item]
            while index + 1 < len(panel) and panel[index + 1] == "›":
                lineage.append(panel[index + 2])
                index += 2
            facts.append(" › ".join(lineage))
            index += 1
        else:
            facts.append(item)
            index += 1
    organism = f"<em>{esc(facts[0])}</em> {esc(facts[1])}" if len(facts) > 1 else esc(facts[0])
    rest = "".join(f'<span class="fact">{esc(f)}</span>' for f in facts[2:])
    return (f'<div class="page-head"><h1>{esc(VIEW_TITLES[view])}</h1><span class="fact mono">{esc(explorer["sample"].split("/")[-1])}</span>'
            f'<span class="fact">{organism}</span>{rest}</div>')


def predictions_panel(cluster):
    rows = []
    for p in cluster["predictions"]:
        tool = TOOL_NAMES.get(p["tool_name"], p["tool_name"])
        score = f'{p["score"]:.3f}' if isinstance(p["score"], (int, float)) else ''
        rows.append(f'<tr><td><strong>{esc(tool)}</strong></td><td class="mono">{esc(p["original_id"])}</td><td>{esc(p["raw_class"])}</td>'
                    f'<td class="mono nowrap">{bp(p["start"])}-{bp(p["end"])}</td><td class="num mono">{kb(p["start"], p["end"])}</td><td class="num mono">{score}</td>'
                    f'<td class="mono muted wrap-any">{esc(p["method"] or "")}</td></tr>')
    return (f'<h2 class="view-title">BGC Mining</h2><section class="panel"><div class="panel-head"><h3>Tool predictions</h3><span class="meta">{len(rows)} predictions</span></div>'
            '<div class="scroll-x" role="region" aria-label="Tool predictions" tabindex="0"><table><thead><tr><th scope="col">Tool</th><th scope="col">Original cluster id</th><th scope="col">Detected class</th>'
            '<th scope="col">Predicted coordinates</th><th scope="col" class="num">Length</th><th scope="col" class="num">Tool score</th><th scope="col">Method</th></tr></thead>'
            f'<tbody>{"".join(rows)}</tbody></table></div></section>')


def role_list(lines):
    """`['12 genes', 'Scaffold biosynthesis', '1', ...]` as the app's cell prints it, on wrapping lines."""
    if not lines:
        return ""
    chips = []
    for label, count in zip(lines[1::2], lines[2::2], strict=False):
        key, fill, edge = ROLE_BY_LABEL.get(label, ("", "#64748b", "#334155"))
        # the swatch is glued to the first word and the count to the last, so neither stands alone at a line end
        words = label.split(" ")
        mark = swatch((fill, edge), " sw-open" if key == "unknown" else "")
        if len(words) == 1:
            text = f'<span class="nb">{mark}{esc(words[0])} {esc(count)}</span>'
        else:
            middle = "".join(f" {esc(w)}" for w in words[1:-1])
            text = f'<span class="nb">{mark}{esc(words[0])}</span>{middle} <span class="nb">{esc(words[-1])} {esc(count)}</span>'
        chips.append(f'<span class="role">{text}</span> ')
    return f'<span class="genes">{esc(lines[0])}</span><span class="roles">{"".join(chips)}</span>'


def clusters_table(explorer, sample_key, rows):
    """The app's cluster table (BgcDataGrid) with its own columns and words, read from the running app."""
    head = explorer["head"]
    column = {name: index for index, name in enumerate(head)}
    body = []
    for row in rows:
        cells = row["cells"]
        cluster_id = cells[column["Cluster ID"]][0]
        extra = "".join(f'<span class="sub">{esc(line)}</span>' for line in cells[column["Cluster ID"]][1:])
        scaffold, length, coordinates = (cells[column["Coordinates & Length"]] + ["", "", ""])[:3]
        tier = cells[column["Consensus Tier"]]
        curated = cells[column["Curated reference match"]]
        tds = [f'<td><a class="mono id{" id-long" if len(cluster_id) > 24 else ""}" href="{esc(address(sample_key, cluster_id, "bgc-mining"))}">{esc(cluster_id)}</a>{extra}</td>',
               f'<td>{class_label(cells[column["Biosynthetic Class"]][0])}</td>']
        for name in ("QED", "Top Bioactivity"):
            if name in column:
                tds.append(f'<td>{esc(" ".join(cells[column[name]]))}</td>')
        tds += [f'<td class="mono loc"><span class="scaffold">{esc(scaffold)}</span><span class="sub">{esc(coordinates.replace(" bp", ""))}</span></td>',
                f'<td class="num mono">{esc(length.strip("[]"))}</td>',
                f'<td class="nowrap"><span class="mono">{esc(tier[-1])}</span><span class="sub">{esc(" ".join(tier[:-1]))}</span></td>']
        if "BGC Annotate" in column:
            tds.append(f'<td class="annotate">{role_list(cells[column["BGC Annotate"]])}</td>')
        spoken = "".join(f'<span class="sr-only">{esc(line.lstrip(". "))}</span>' for line in curated[1:] if line.startswith(". "))
        tds.append(f'<td class="curated"><span class="lead">{esc(curated[0]) if curated else ""}</span>'
                   + "".join(f'<span class="sub">{esc(line)}</span>' for line in join_pairs([x for x in curated[1:] if not x.startswith(". ")])) + spoken + '</td>')
        for name in ("GCF ID", "MIBiG reference family"):
            if name in column:
                tds.append(f'<td>{esc(" ".join(cells[column[name]]))}</td>')
        tds.append(f'<td class="num"><button type="button" class="icon-btn small" aria-label="Export {esc(cluster_id)} JSON">{FILE}</button></td>')
        body.append(f'<tr>{"".join(tds)}</tr>')
    heads = ['<th scope="col">Cluster ID</th>', '<th scope="col">Biosynthetic class</th>']
    heads += [f'<th scope="col">{esc(name)}</th>' for name in ("QED", "Top Bioactivity") if name in column]
    heads += ['<th scope="col">Coordinates (bp)</th>', '<th scope="col" class="num">Length</th>', '<th scope="col">Consensus tier</th>']
    if "BGC Annotate" in column:
        heads.append('<th scope="col">BGC Annotate</th>')
    heads.append('<th scope="col">Curated reference match</th>')
    heads += [f'<th scope="col" class="narrow">{esc(name)}</th>' for name in ("GCF ID", "MIBiG reference family") if name in column]
    heads.append('<th scope="col" class="num"><span class="sr-only">Export</span></th>')
    return f'<div class="scroll-x" role="region" aria-label="Cluster table"><table class="clusters"><thead><tr>{"".join(heads)}</tr></thead><tbody>{"".join(body)}</tbody></table></div>'


def join_pairs(lines):
    """`['MIBiG', 'BGC0002173', '. BGC0002173 · S1 ...', 'FunBGCs', 'FBGC00466']` as the lines the app's cell shows."""
    out, index = [], 0
    while index < len(lines):
        if lines[index] in ("MIBiG", "FunBGCs") and index + 1 < len(lines):
            out.append(f"{lines[index]} {lines[index + 1]}")
            index += 2
        else:
            out.append(lines[index])
            index += 1
    return out


def columns_switch(sample_key):
    """Which columns the cluster table shows: one table in place of the per-cluster tables of three of today's pages."""
    sets = (("Overview", ""), ("Annotation", "columns=annotation"), ("Chemistry", "columns=chemistry"))
    links = "".join(f'<a href="{esc(address(sample_key, "all", "clusters", query))}"{CURRENT_TRUE if not query else ""}>{label}</a>' for label, query in sets)
    return f'<div class="seg" role="group" aria-label="Columns of the cluster table"><span class="k">Columns</span><span class="seg-group">{links}</span></div>'


def filters_panel(explorer, shown, total, sample_key):
    controls = [columns_switch(sample_key)]
    for f in explorer["filters"]:
        label = esc(f["label"])
        if f["tag"] == "select":
            options = "".join(f"<option>{esc(o)}</option>" for o in f["options"])
            controls.append(f'<select class="field" aria-label="{label}">{options}</select>')
        elif f["type"] == "range":
            controls.append(f'<label class="range">{esc(explorer["slider"])} <input type="range" min="0" max="100" value="0" aria-label="{label}"> <span class="mono">0%</span></label>')
        else:
            controls.append(f'<input class="field search" type="search" aria-label="{label}" placeholder="{esc(f["placeholder"] or "")}">')
    return (f'<section class="panel filters-panel" aria-label="Filters of the cluster table"><div class="filters">{"".join(controls)}'
            f'<span class="meta" role="status">Showing {shown} of {total} BGCs</span></div></section>')


def pager(first, last, total, per_page, sample_key):
    pages = max(1, math.ceil(total / per_page))
    page = (first - 1) // per_page + 1

    def link(label, target, icon):
        if target is None:
            return f'<a class="icon-btn" role="link" aria-disabled="true" tabindex="0" aria-label="No {label} page">{icon}</a>'
        return f'<a class="icon-btn" href="{esc(address(sample_key, "all", "clusters", f"page={target}"))}" aria-label="{label.capitalize()} page">{icon}</a>'
    return (f'<div class="pager"><span>Rows {first} to {last} of {total}</span><span class="muted">{per_page} rows a page</span>'
            f'<span class="stepper">{link("previous", page - 1 if page > 1 else None, LEFT)}<span class="pos">Page {page} of {pages}</span>'
            f'{link("next", page + 1 if page < pages else None, RIGHT)}</span></div>')


def clusters_view(data, explorer, rows=None, total=None, per_page=50):
    rows = explorer["rows"] if rows is None else rows
    total = len(rows) if total is None else total
    shown = rows[:per_page]
    return (sample_head("clusters", explorer) + filters_panel(explorer, total, total, data["sample"]["key"])
            + f'<section class="panel" aria-label="Clusters">{clusters_table(explorer, data["sample"]["key"], shown)}'
            + (pager(1, len(shown), total, per_page, data["sample"]["key"]) if total > per_page else "") + '</section>')


def structure_panel(data, cluster):
    record = cluster["structure_of_record"] or {}
    entries = " ".join(f'<span class="mono">{esc(e)}</span>' for e in str(record.get("record_id", "")).split("+") if e)
    cards = []
    for c in cluster["curated_structures"]:
        cards.append(f'<article class="card"><h4>{esc(c["name"])} <span class="muted">({esc(c["formula"])})</span></h4>'
                     '<div class="drawing">structure drawing, unchanged from today</div>'
                     f'<div class="smiles">{esc(c["smiles"])}</div><div class="muted">Source: <span class="mono">{esc(c["structure_origin"])}</span></div></article>')
    key = data["sample"]["key"]
    return (f'<h2 class="view-title">Chemical Structure</h2><section class="panel"><div class="panel-head"><h3>Structure of record: curated compound set of the same cluster ({esc(record.get("label", ""))})</h3>'
            f'<span class="meta">{entries}</span></div><div class="panel-body">'
            '<div class="seg" role="group" aria-label="Chemistry shown"><span class="k">Show</span><span class="seg-group">'
            f'<a href="{esc(address(key, cluster["id"], "chemical-structure", "show=curated"))}" aria-current="true">Curated compounds ({len(cards)})</a>'
            f'<a href="{esc(address(key, cluster["id"], "chemical-structure", "show=predicted"))}">Predicted (superseded)</a></span></div>'
            f'<div class="cards" style="margin-top:12px">{"".join(cards)}</div></div></section>')


def page(title, note, body, rules="", theme="light"):
    style = f"<style>\n{rules}\n</style>\n" if rules else ""
    return (f'<!doctype html>\n<html lang="en" data-theme="{theme}">\n<head>\n<meta charset="utf-8">\n<meta name="viewport" content="width=device-width, initial-scale=1">\n'
            f'<title>{esc(title)}</title>\n<link rel="preconnect" href="https://fonts.googleapis.com">\n'
            '<link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&family=JetBrains+Mono:wght@400;500;600&display=swap" rel="stylesheet">\n'
            f'<link rel="stylesheet" href="mockup.css">\n{style}</head>\n<body>\n<a class="skip" href="#content">Skip to main content</a>\n'
            f'<div class="mock-note">{note}</div>\n{body}\n</body>\n</html>\n')


def note(option, addr, data_words):
    return f'<span>Static mock-up, {option}.</span><span>Address of this view: <code>{esc(addr)}</code></span><span>{esc(data_words)}</span>'


def title_of(scope_words, view, sample):
    """`<cluster, Whole genome or Whole Starship> · <view> · <sample id> · FunSuite-BGC-NP`: the tab of the browser names the whole location."""
    return f'{scope_words} · {VIEW_TITLES[view]} · {sample["sample_id"]} · FunSuite-BGC-NP'


def nav_of(dash):
    """The part of a dashboard snapshot that the bars read: the sample and its clusters."""
    return {"sample": dash["sample"], "clusters": dash["clusters"]}


def tier_words(explorer, cluster_id):
    """`, 3 types` as the cluster table says it for this cluster (nothing when the table has no such row)."""
    column = explorer["head"].index("Consensus Tier")
    for row in explorer["rows"]:
        if row["cells"][0][0] == cluster_id:
            lines = row["cells"][column]
            return f' ({" ".join(lines[:-1])})' if len(lines) > 1 else ""
    return ""


def stress_variant(genome, explorer):
    """DERIVED data for the stress page only: longer ids and the 49 real rows repeated eight times. Never shown as real."""
    sample = {**genome["sample"], "sample_id": genome["sample"]["sample_id"] + "_polished_round3_masked_contigs_min1kb",
              "key": genome["sample"]["key"] + "_polished_round3_masked_contigs_min1kb"}
    clusters, rows = [], []
    for repeat in range(8):
        for index, (c, row) in enumerate(zip(genome["clusters"], explorer["rows"], strict=True)):
            number = repeat * len(genome["clusters"]) + index + 1
            scaffold = f'NODE_{1 + (number * 7) % 310}_length_{c["end"] * 3 + 100_000}_cov_{20 + number % 40}.{number * 37 % 1000:03d}_pilon'
            new_id = f"BGC_{number:03d}_{scaffold}"
            clusters.append({**c, "id": new_id, "scaffold": scaffold})
            cells = [list(cell) for cell in row["cells"]]
            cells[0][0] = new_id
            cells[explorer["head"].index("Coordinates & Length")][0] = scaffold
            rows.append({**row, "cells": cells})
    focus = {**genome["focus"], "id": clusters[2]["id"], "scaffold": clusters[2]["scaffold"]}
    return {"sample": {**sample, "clusters": len(clusters)}, "clusters": clusters, "focus": focus}, rows


def main():
    genome = json.loads((DATA / "genome.json").read_text())
    starship = json.loads((DATA / "starship.json").read_text())
    samples = json.loads((DATA / "samples.json").read_text())
    explorer = json.loads((DATA / "explorer.json").read_text())
    dash = {tag: json.loads((DATA / f"dash_{tag}.json").read_text()) for tag in ("genome", "genome_fusarium", "starship_typical", "starship_cluster", "starship_largest", "starship_example")}
    gene_tables = json.loads((DATA / "gene_tables.json").read_text())
    batch = json.loads((DATA / "starship_batch.json").read_text())
    widths_file = DATA / "view_widths.json"
    widths = json.loads(widths_file.read_text()) if widths_file.exists() else None
    g_sample, g_focus = genome["sample"], genome["focus"]
    s_sample, s_focus = starship["sample"], starship["focus"]
    core = next((g["locus_tag"] for g in g_focus["gene_rows"] if g["role"] == "scaffold_biosynthesis"), None)
    g_words = f'Real records of {g_sample["sample_id"]} ({g_sample["clusters"]} clusters).'
    s_words = f'Real records of {s_sample["sample_id"]} (a Starship, {s_sample["clusters"]} cluster).'
    G_DASH, S_DASH_NONE, S_DASH_ONE, S_DASH_BIG = "d1-genome-dashboard.html", "d2-starship-dashboard-no-cluster.html", "d3-starship-dashboard-one-cluster.html", "d4-starship-dashboard-largest.html"
    links = {"bgc-mining": "a1-cluster-bgc-mining.html", "__scope__": G_DASH}
    all_links = {"clusters": "a3-all-clusters.html", "dashboard": G_DASH}
    pages = {}

    # ---- one cluster of the genome
    def cluster_page(open_pop=None, theme="light", more_open=False):
        header, rules = bars(genome, g_focus, "bgc-mining", widths, open_pop, samples, links, more_open=more_open)
        body = header + (f'<main id="content">{cluster_head(g_focus, tier_words(explorer["genome"], g_focus["id"]))}'
                         f'{gene_strip(g_focus, core)}{predictions_panel(g_focus)}</main>')
        return body, rules, theme

    addr_cluster = address(g_sample["key"], g_focus["id"], "bgc-mining")
    title_cluster = title_of(g_focus["id"], "bgc-mining", g_sample)
    for name, words, args in (("a1-cluster-bgc-mining", "option A", {}),
                              ("a2-cluster-picker-open", "option A, cluster picker open", {"open_pop": "cluster"}),
                              ("a6-cluster-bgc-mining-dark", "option A, dark theme", {"theme": "dark"}),
                              ("a8-more-menu-open", "option A, a narrow window: the views that do not fit are in More", {"more_open": True})):
        body, rules, theme = cluster_page(**args)
        pages[name] = page(title_cluster, note(words, addr_cluster, g_words), body, rules, theme)

    # ---- the whole genome: its cluster table, and the sample picker
    addr_all = address(g_sample["key"], "all", "clusters")
    title_all = title_of(SCOPE_WORDS["genome"], "clusters", g_sample)
    for name, words, open_pop, data_words in (("a3-all-clusters", "option A, whole genome, view Clusters", None, g_words),
                                              ("a5-sample-picker-open", "option A, sample picker open", "sample", f"{len(samples)} real samples of the local server.")):
        header, rules = bars(genome, None, "clusters", widths, open_pop, samples, all_links)
        pages[name] = page(title_all, note(words, addr_all, data_words), header + f'<main id="content">{clusters_view(genome, explorer["genome"])}</main>', rules)

    # ---- one cluster of a Starship
    addr_structure = address(s_sample["key"], s_focus["id"], "chemical-structure", "show=curated")
    header, rules = bars(starship, s_focus, "chemical-structure", widths, None, samples, {"__scope__": S_DASH_ONE})
    pages["a4-starship-chemical-structure"] = page(
        title_of(s_focus["id"], "chemical-structure", s_sample), note("option A, a cluster of a Starship", addr_structure, s_words),
        header + f'<main id="content">{cluster_head(s_focus, tier_words(explorer["starship"], s_focus["id"]))}{gene_strip(s_focus)}{structure_panel(starship, s_focus)}</main>', rules)

    # ---- the whole Starship: every gene in one table (the Starship on which no detector called a cluster)
    typical = dash["starship_typical"]
    t_sample = typical["sample"]
    t_words = (f'Real records of {t_sample["sample_id"]}: no cluster detected, as on {batch["no_cluster_detected"].get("yes", 0)} of the {batch["with_starship_summary"]} Starships of the batch. '
               'The cells are the words of the app\'s two gene tables.')
    header, rules = bars(nav_of(typical), None, "genes", widths, None, samples, {"dashboard": S_DASH_NONE, "genes": "a7-starship-genes.html"})
    pages["a7-starship-genes"] = page(
        title_of(SCOPE_WORDS["starship"], "genes", t_sample), note("option A, whole Starship, view Genes", address(t_sample["key"], "all", "genes"), t_words),
        header + f'<main id="content">{dashboards.starship_genes_view(typical, gene_tables["starship_typical"])}</main>', rules)

    # ---- the dashboards
    def dashboard_page(tag, file_name, body_of, words, data_words, cluster_links=None, theme="light", view_links=None):
        d = dash[tag]
        header, rules = bars(nav_of(d), None, "dashboard", widths, None, samples, view_links)
        scope = SCOPE_WORDS[d["sample"]["kind"]]
        pages[file_name] = page(title_of(scope, "dashboard", d["sample"]), note(words, address(d["sample"]["key"], "all", "dashboard"), data_words),
                                header + f'<main id="content">{body_of(d, cluster_links or {})}</main>', rules, theme)

    genome_links = {"dashboard": G_DASH, "clusters": "a3-all-clusters.html"}
    cluster_file = {g_focus["id"]: "a1-cluster-bgc-mining.html"}
    dashboard_page("genome", "d1-genome-dashboard", dashboards.genome_dashboard, "option A, the genome dashboard", g_words, cluster_file, view_links=genome_links)
    dashboard_page("genome", "d5-genome-dashboard-dark", dashboards.genome_dashboard, "option A, the genome dashboard, dark theme", g_words, cluster_file, "dark", genome_links)
    dashboard_page("genome", "d7-genome-dashboard-compact", lambda d, cluster_links: dashboards.genome_dashboard(d, cluster_links, hero="compact"),
                   "option A, the genome dashboard with the alternative opening figure (one mark per cluster)", g_words, cluster_file, view_links=genome_links)
    dashboard_page("starship_typical", "d2-starship-dashboard-no-cluster", dashboards.starship_dashboard, "option A, the Starship dashboard: no cluster detected", t_words,
                   view_links={"dashboard": S_DASH_NONE, "genes": "a7-starship-genes.html"})
    one = dash["starship_cluster"]
    one_words = f'Real records of {one["sample"]["sample_id"]}: one cluster, which matches a curated reference.'
    one_cluster = {c["id"]: "a4-starship-chemical-structure.html" for c in one["clusters"]}
    dashboard_page("starship_cluster", "d3-starship-dashboard-one-cluster", dashboards.starship_dashboard, "option A, the Starship dashboard: one cluster with curated compounds", one_words,
                   one_cluster, view_links={"dashboard": S_DASH_ONE})
    dashboard_page("starship_cluster", "d6-starship-dashboard-dark", dashboards.starship_dashboard, "option A, the Starship dashboard, dark theme", one_words, one_cluster, "dark", {"dashboard": S_DASH_ONE})
    big = dash["starship_largest"]
    big_words = (f'Real records of {big["sample"]["sample_id"]}, the longest element of the batch: {big["gene_prediction"]["input_length_bp"]:,} bp, '
                 f'{len(big["genes"])} genes, {len(big["components"])} Starship components.')
    dashboard_page("starship_largest", "d4-starship-dashboard-largest", dashboards.starship_dashboard, "option A, the Starship dashboard: the largest element", big_words,
                   view_links={"dashboard": S_DASH_BIG})

    # ---- the chart-first dashboards (revision 3): the same records, drawn as charts
    def star(d, cluster_links):
        return visual.starship_visual(d, cluster_links, batch)
    dashboard_page("genome", "e1-genome-dashboard-charts", visual.genome_visual, "option A, the genome dashboard, chart-first", g_words, cluster_file, view_links=genome_links)
    example = dash["starship_example"]
    dashboard_page("starship_example", "e2-starship-dashboard-charts", star, "option A, the Starship dashboard, chart-first",
                   f'Real records of {example["sample"]["sample_id"]}, the example the owner named: one cluster with curated compounds.')
    dashboard_page("starship_typical", "e3-starship-dashboard-charts-no-cluster", star, "option A, the Starship dashboard, chart-first: no cluster detected", t_words,
                   view_links={"dashboard": "e3-starship-dashboard-charts-no-cluster.html", "genes": "a7-starship-genes.html"})
    dashboard_page("genome", "e4-genome-dashboard-charts-dark", visual.genome_visual, "option A, the genome dashboard, chart-first, dark theme", g_words, cluster_file, "dark", genome_links)
    dashboard_page("starship_largest", "e5-starship-dashboard-charts-largest", star, "option A, the Starship dashboard, chart-first: the largest element", big_words)

    # ---- the sectioned dashboards (revisions 4 and 5): seven coloured sections in the owner's order; a Starship page shows that Starship only
    viz = {tag: json.loads((DATA / f"viz_{tag}.json").read_text()) for tag in ("genome_fusarium", "starship_example", "starship_typical")}
    support = {tag: json.loads((DATA / f"support_{tag}.json").read_text()) for tag in ("starship_example", "starship_typical")}
    families = {tag: json.loads((DATA / f"families_{tag}.json").read_text()) for tag in ("genome_fusarium", "starship_example", "starship_typical")}
    go = {tag: json.loads((DATA / f"go_{tag}.json").read_text()) for tag in ("genome_fusarium", "starship_example", "starship_typical")}
    weak_words = ' The weak gene model flag is not in this result (written before the flag): it is derived by the package\'s own function from the counts the report records.'
    example_words = f'Real records of {example["sample"]["sample_id"]}, the example the owner named.' + weak_words

    def starship_sections(tag):
        return lambda d_, l_: sections.starship_page(d_, viz[tag], l_, support[tag], families[tag], go[tag])
    fusarium = dash["genome_fusarium"]["sample"]   # the genome dashboard in sections shows a genome with predicted and curated structures
    f_words = f'Real records of {fusarium["sample_id"]} ({fusarium.get("organism") or ""} {fusarium.get("strain") or ""}, {len(dash["genome_fusarium"]["clusters"])} clusters).'

    def genome_sections(d_, l_):
        return sections.genome_page(d_, viz["genome_fusarium"], l_, families["genome_fusarium"], go["genome_fusarium"])
    dashboard_page("genome_fusarium", "f1-genome-dashboard-sections", genome_sections, "option A, the genome dashboard in sections", f_words, view_links={"dashboard": "f1-genome-dashboard-sections.html"})
    dashboard_page("starship_example", "f2-starship-dashboard-sections", starship_sections("starship_example"), "option A, the Starship dashboard in sections", example_words)
    dashboard_page("starship_typical", "f3-starship-dashboard-sections-no-cluster", starship_sections("starship_typical"), "option A, the Starship dashboard in sections: no cluster detected",
                   f'Real records of {t_sample["sample_id"]}: no cluster detected.' + weak_words)
    dashboard_page("starship_example", "f4-starship-dashboard-sections-dark", starship_sections("starship_example"), "option A, the Starship dashboard in sections, dark theme", example_words, theme="dark")
    dashboard_page("genome_fusarium", "f5-genome-dashboard-sections-dark", genome_sections, "option A, the genome dashboard in sections, dark theme", f_words, theme="dark",
                   view_links={"dashboard": "f5-genome-dashboard-sections-dark.html"})

    # ---- stress pages: derived long ids, 392 rows, a running job. They say so on the page.
    stress, stress_rows = stress_variant(genome, explorer["genome"])
    header, rules = bars(stress, stress["focus"], "bgc-mining", widths, "cluster", samples[:1], job=True)

    def stress_note(scope, view):
        return ('<span><strong>Stress test, derived data: not real results.</strong> The ids are lengthened and the 49 real rows are repeated eight times.</span>'
                f'<span>Address of this view: <code>{esc(address(stress["sample"]["key"], scope, view))}</code></span>')
    pages["a9-stress-long-ids"] = page(
        title_of(stress["focus"]["id"], "bgc-mining", stress["sample"]), stress_note(stress["focus"]["id"], "bgc-mining"),
        header + (f'<main id="content">{cluster_head(stress["focus"], tier_words(explorer["genome"], g_focus["id"]))}'
                  f'{gene_strip(stress["focus"], core)}{predictions_panel(stress["focus"])}</main>'), rules)
    header, rules = bars(stress, None, "clusters", widths, None, samples[:1], job=True)
    panel = [str(len(stress_rows)) if item == str(g_sample["clusters"]) else item for item in explorer["genome"]["organism_panel"]]
    stress_explorer = {**explorer["genome"], "sample": stress["sample"]["key"], "organism_panel": panel}
    pages["a10-stress-all-clusters"] = page(
        title_of(SCOPE_WORDS["genome"], "clusters", stress["sample"]), stress_note("all", "clusters"),
        header + f'<main id="content">{clusters_view(stress, stress_explorer, stress_rows, len(stress_rows))}</main>', rules)

    # ---- a page of the application (no sample in its address), reached from a cluster view
    back = (f'<a class="back" href="{esc(addr_cluster)}">{BACK}<span>Back to <span class="mono">{esc(g_focus["id"])}</span> · BGC Mining'
            f'<span class="muted"> in <span class="mono">{esc(g_sample["sample_id"])}</span></span></span></a>')
    app_body = (f'<header class="bars"><div class="bar bar-context">{brand()}<span class="sep" aria-hidden="true"></span>{back}<span class="spacer"></span>'
                f'{app_links(current="about")}</div></header><main id="content"><div class="page-head"><h1>About FunSuite-BGC-NP</h1></div>'
                '<section class="panel"><div class="panel-body muted">The content of the page is unchanged and is not drawn in this mock-up. '
                'Home, How to Use, the rules page and the Progress page use the same single bar. Without results opened in this browser tab there is no Back link.</div></section></main>')
    pages["a11-application-page"] = page("About FunSuite-BGC-NP · FunSuite-BGC-NP", note("option A, a page of the application", "#/pipeline", "No sample in the address."), app_body)

    # ---- option B: the same controls in a side rail
    menu, _ = view_menu(genome, g_focus, "bgc-mining", links, None)
    rail = (f'<div class="shell"><aside class="rail">{brand()}{trail(genome, g_focus, "bgc-mining", None, samples, G_DASH)}'
            f'<span class="rail-label">Views of this cluster</span>{menu}{app_links()}</aside>'
            f'<main id="content">{cluster_head(g_focus, tier_words(explorer["genome"], g_focus["id"]))}{gene_strip(g_focus, core)}{predictions_panel(g_focus)}</main></div>')
    pages["b1-side-rail-cluster-bgc-mining"] = page(title_cluster, note("option B (side rail)", addr_cluster, g_words), rail)

    for stale in ("a7-starship-all-clusters.html", "d7-genome-dashboard-lanes.html", "e3-starship-dashboard-charts-one-cluster.html"):
        (OUT / stale).unlink(missing_ok=True)
    for name, text in pages.items():
        (OUT / f"{name}.html").write_text(text, encoding="utf-8")
        print(f"{name}.html: {len(text):,} bytes")
    if widths is None:
        print("no data/view_widths.json yet: built without the More rules (run capture_mockups.js in mode 'widths', then build again)")


if __name__ == "__main__":
    main()
