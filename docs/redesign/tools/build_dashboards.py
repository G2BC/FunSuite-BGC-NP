"""The two dashboards of the proposal (a genome and a Starship) and the Starship's gene table, as static HTML bodies.

Imported by build_mockups.py, which wraps each body in the bars of option A and writes the page.
Every number is a tally of the real records in mockups/data/dash_*.json (made by snapshot_dashboard_data.py from the
server's own answers); every word for a class, a role, a level, a route, a label or a state is the app's own word
(the tables below mirror web/src/utils/*.ts, named beside each). Nothing is drawn for a value the record does not hold,
and a negative ("No reference match", "No cluster detected") is printed only where the run recorded that the question
was asked.
"""
import math
import re
from datetime import datetime

from mock_common import CHEVRON, FILE, ROLES, address, bp, class_label, esc, swatch

# ---- The app's words (each table mirrors the file named) ----
KNOWN_WORDS = {"curated_match": "Curated match", "weak_similarity": "Weak similarity", "no_reference_match": "No reference match",
               "funbgcs_entry_only": "FunBGCs entry only", "not_assessed": "Not assessed", "not_recorded": "Not recorded"}   # utils/knownCluster.ts
LABEL_WORDS = {"S1": "Same cluster", "S2": "Orthologous cluster", "S3": "Related, partial", "S4": "Weak"}                   # utils/annotationRecord.ts
ROUTE_WORDS = {"A_ASSEMBLE": "Assembled", "A_PARTIAL": "Partial", "B_HOMOLOGY": "Homology analog", "B_CLASS": "Class only",
               "REVIEW": "Needs review", "SKIP": "Skipped"}                                                                 # utils/structureRoute.ts
LEVEL_NAMES = {"E1": "Characterized reference, no catalytic site lost", "E2": "Specialized classifier or curated model, catalytic site verified",
               "E3": "Family from sequence models or orthology", "E4": "ML, structural or heuristic only", "E5": "Nothing informative"}   # utils/annotationRecord.ts
BASIS_WORDS = {"curated": "Curated compound set of the same cluster (S1)", "curated_analogue": "Curated analogue from an orthologous cluster (S2)",
               "predicted": "Chemical Structure's prediction", "none": "No structure"}                                      # utils/structureOfRecord.ts
FAMILY_WORDS = {"tyr": "tyrosine recombinase (YR, Starship captain)", "duf3723": "DUF3723", "fre": "ferric reductase (FRE)", "myb": "Myb DNA-binding",
                "nlr": "NLR (NACHT, HET)", "plp": "patatin-like phospholipase (PLP)"}                                        # utils/starshipComponents.ts
FAMILY_SHORT = {"duf3723": "DUF3723", "fre": "FRE", "myb": "Myb", "nlr": "NLR", "plp": "PLP", "tyr": "YR"}
FAMILY_ORDER = ["tyr", "duf3723", "fre", "nlr", "plp", "myb"]                                                              # starfish's six gene families (rule GP-12)
STATE_WORDS = {"intact": "Intact", "disrupted": "Disrupted", "truncated": "Truncated", "remnant": "Remnant (no gene model)"}  # utils/starshipComponents.ts
VIRULENCE_WORDS = {"candidate": "Virulence candidate", "tested_negative": "Tested, no virulence phenotype"}                 # utils/annotationRecord.ts
HOST_WORDS = {"plant": "Plant", "animal": "Animal", "both": "Plant and animal"}                                              # utils/hostContext.ts (a declared host only)
HOST_STATUS_WORDS = {"used": "Used", "not_requested": "Not requested", "no_host": "No host found", "no_annotation": "Host found, no annotation",
                     "unavailable": "Unavailable", "placement_failed": "The sequence did not place on the host"}            # utils/genePrediction.ts
GENE_FLAG_WORDS = {"boundary_partial": "cut by the end of the sequence (partial)", "ambiguous_residues": "holds a codon with an ambiguity code",
                   "possible_truncation_at_lesion": "possibly truncated at a lesion", "lesion_in_intron": "a called lesion lies in one of its introns",
                   "single_source": "the only predictor with a model here (no other predictor overlaps it)",
                   "weak_gene_model": "weakly supported (one predictor, no intact protein alignment, no host-genome model)"}  # utils/genePrediction.ts
ORIENTATION_WORDS = {"same": "Oriented like first gene", "opposite": "Oriented against first gene"}                         # utils/captainOrientation.ts
SIDE_WORDS = {"3prime": "3′ of captain", "5prime": "5′ of captain"}                                                          # utils/captainOrientation.ts
TIER_RANK = {"multi_evidence": 4, "single_evidence": 3, "anchor_only": 2, "no_detector": 1, "High": 4, "Medium": 3, "Low": 2}   # utils/evidenceTier.ts
TIER_ORDER = ["multi_evidence", "single_evidence", "anchor_only", "no_detector", "High", "Medium", "Low"]                   # utils/evidenceTier.ts
FILE_LABELS = {"json": "Merged report (JSON)", "gbk": "Whole sequence (GenBank)", "gff3": "Genes and BGCs (GFF3)", "bgc_summary": "BGC summary (TSV)",
               "compounds": "Compounds (TSV)", "genes": "Genes (TSV)", "genome_summary": "Genome summary (TSV)", "starship_summary": "Starship summary (TSV)",
               "starship_components": "Starship components (TSV)", "readme": "README", "manifest": "Manifest (TSV)"}        # utils/finalOutputFiles.ts
# The Starbase record: the columns of <sample>.starship_summary.tsv that the heading and the figure do not already show.
ELEMENT_ROWS = [("starship_id", "StarshipID"), ("direct_repeats", "Direct repeats (DR)"), ("terminal_inverted_repeats", "Terminal inverted repeats (TIR)"),   # shown by the app today
                ("host_assembly", "Host assembly"), ("curation_status", "Curation status"), ("evidence", "Evidence"), ("source_dataset", "Source dataset"),
                ("starbase_release", "Starbase release")]                                                                 # in the same file, not shown today
DETECTORS = {"antiSMASH_8": "antiSMASH", "antiSMASH": "antiSMASH", "FunBGCeX": "FunBGCeX", "f-BGM": "f-BGM", "icsbgc": "ICSBGC", "CASSIS": "CASSIS", "SMIPS": "SMIPS"}
DETECTOR_ORDER = ["antiSMASH", "FunBGCeX", "f-BGM", "CASSIS", "ICSBGC", "SMIPS"]
STEP_TITLES = {"gene_prediction": "Gene Prediction", "bgc_mining": "BGC Mining", "bgc_annotate": "BGC Annotate", "chemical_structure": "Chemical Structure",
               "chemical_classification": "Chemical Classification", "bioactivity_properties": "Bioactivity & Properties"}
STEP_NUMBERS = {"bgc_mining": 1, "bgc_annotate": 2, "chemical_structure": 3, "chemical_classification": 4, "bioactivity_properties": 5}
TOOL_STATE_WORDS = {"failed": "Failed", "degraded": "Partly answered"}                                                     # the step status panel's chips
ATLAS_PX_PER_KB = 2.8     # one scale for every cluster of the atlas
PRODUCT_NAMES_SHOWN = 8  # the product names a Starship dashboard lists; the Genes view has them all
MAP_ROW_BP = 250_000      # an element longer than this is drawn in several rows, all at one scale
MAP_NOMINAL_PX = 1150     # the width the flag labels are laid out for (the map at a 1280 px window); wider windows only add room
PLAIN_MARK = ('<svg class="tm" width="10" height="10" viewBox="0 0 10 10" aria-hidden="true">'
              '<rect x="1.7" y="1.7" width="6.6" height="6.6" fill="none" stroke="currentColor" stroke-width="1.4"/></svg>')   # a cluster whose tier word has no shape


def short_id(cluster_id):
    """`BGC_003` of `BGC_003_Redu_c0002`: the counter and its part letter, which name a cluster within one sample."""
    match = re.match(r"(BGC_\d+[a-z]?)", cluster_id)
    return match.group(1) if match else cluster_id


def day(iso):
    try:
        when = datetime.fromisoformat(iso)
    except (TypeError, ValueError):
        return None
    return f"{when.day} {when.strftime('%b %Y')}"


def size_words(n):
    if n >= 1_000_000:
        return f"{n / 1_000_000:.1f} MB"
    if n >= 1000:
        return f"{n / 1000:.0f} kB"
    return f"{n} B"


def plural(n, word, many=None):
    return f"{bp(n)} {word if n == 1 else (many or word + 's')}"


def tally(values):
    out = {}
    for value in values:
        out[value] = out.get(value, 0) + 1
    return dict(sorted(out.items(), key=lambda item: (-item[1], str(item[0]))))


def detected(dash):
    """The clusters a detector called. The whole-sequence BGC of a Starship is not a detection and is not listed as a cluster."""
    return [c for c in dash["clusters"] if not c.get("whole_sequence")]


def detectors_of(cluster):
    """The detectors that predicted the cluster, in one fixed order (CoreFinder, BiG-SCAPE and the MIBiG search are annotators, not detectors)."""
    names = {DETECTORS[tool] for tool in cluster["tools"] if tool in DETECTORS}
    return [name for name in DETECTOR_ORDER if name in names]


def rule(rule_id):
    """A rule is cited by its id and linked to the rules page (the app's RuleLink); a page never explains a rule."""
    return f'<a class="rule" href="#/rules?rule={rule_id}">Rule {rule_id}</a>'


def tier_mark(tier):
    """A shape for the evidence tier, so it never rests on colour: filled for two or more detector types, a ring for one,
    a dashed ring for an anchor only. A tool-count word of an older report is not comparable and gets no mark."""
    if tier == "multi_evidence":
        return '<svg class="tm" width="10" height="10" viewBox="0 0 10 10" aria-hidden="true"><circle cx="5" cy="5" r="4.2" fill="currentColor"/></svg>'
    if tier in ("single_evidence", "anchor_only"):
        dash = ' stroke-dasharray="2 1.6"' if tier == "anchor_only" else ""
        return f'<svg class="tm" width="10" height="10" viewBox="0 0 10 10" aria-hidden="true"><circle cx="5" cy="5" r="3.4" fill="none" stroke="currentColor" stroke-width="1.6"{dash}/></svg>'
    return ""


def step_tag(*steps):
    """Which step a section summarises: the step's number as a badge and its title, as in the view menu of a cluster."""
    parts = "".join(f'<span class="steptag"><span class="n" aria-hidden="true">{STEP_NUMBERS[s]}</span>{esc(STEP_TITLES[s])}</span>' for s in steps)
    return f'<span class="steptags">{parts}</span>'


def plain_tag(words):
    return f'<span class="steptags"><span class="steptag">{esc(words)}</span></span>'


def section(title, body, tags="", cls="", more=""):
    slug = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")
    return (f'<section class="{f"sec {cls}".strip()}" aria-labelledby="sec-{slug}"><div class="sec-head"><h2 id="sec-{slug}">{esc(title)}</h2>{tags}</div>'
            f'{body}{more}</section>')


def more_link(href, words):
    return f'<p class="more-link"><a href="{esc(href)}">{esc(words)}</a></p>'


def rank_table(caption, rows, total=None):
    """A ranked list as a table: label, a bar, the count. The table is its own text alternative; the bar adds the comparison.

    rows: [(label html, count, (fill, edge) or None, title or None)]
    """
    top = max((count for _, count, _, _ in rows), default=0) or 1
    body = []
    for label, count, colour, title in rows:
        colours = f";--bar:{colour[0]};--bar-edge:{colour[1]}" if colour else ""
        hover = f' title="{esc(title)}"' if title else ""
        share = f'<span class="share">{count / total:.0%}</span>' if total else ""
        long = " long" if len(re.sub(r"<[^>]+>", "", label)) > 34 else ""   # a long recorded label wraps inside a box of fixed width
        body.append(f'<tr{hover}><th scope="row"><span class="lab{long}">{label}</span></th>'
                    f'<td class="bar" aria-hidden="true"><i style="width:{max(1.5, count / top * 100):.1f}%{colours}"></i></td>'
                    f'<td class="num">{bp(count)}{share}</td></tr>')
    return (f'<table class="rank"><caption class="sr-only">{esc(caption)}</caption><thead class="sr-only"><tr><th scope="col">Name</th>'
            f'<th scope="col">Share of the largest</th><th scope="col">Count</th></tr></thead><tbody>{"".join(body)}</tbody></table>')


def seg_bar(name, parts):
    """One whole split into ordered parts: a thin bar, read from the list of numbers beside it. parts: [(label, count, tone index)]"""
    words = ", ".join(f"{label} {count}" for label, count, _ in parts)
    cells = "".join(f'<i class="tone-{tone}" style="flex:{count} 0 0"></i>' for _, count, tone in parts if count)
    return f'<div class="seg-bar" role="img" aria-label="{esc(name)}: {esc(words)}">{cells}</div>'


def scroller(label, table):
    """A table in its own labelled scroll region: a narrow window scrolls the table and never the page."""
    return f'<div class="scroll-x" role="region" aria-label="{esc(label)}" tabindex="0">{table}</div>'


def kv(rows, cls=""):
    """Label and value rows. rows: [(label html, value html)]"""
    body = "".join(f'<div><dt>{label}</dt><dd>{value}</dd></div>' for label, value in rows)
    return f'<dl class="kv {cls}">{body}</dl>' if rows else ""


def files_menu(dash):
    files = (dash.get("final_output") or {}).get("files") or []
    if not files:
        return ""
    sample = dash["sample"]["key"]
    rows = []
    for role in FILE_LABELS:
        for f in files:
            if f["role"] == role:
                href = f"/api/results/final-output?sample={sample}&file={f['name']}"
                rows.append(f'<li><a href="{esc(href)}" download><span>{esc(FILE_LABELS[role])}</span><span class="mono muted">{size_words(f["size_bytes"])}</span></a></li>')
    return (f'<details class="files"><summary class="btn">{FILE}<span>Files</span>{CHEVRON}</summary>'
            f'<ul class="pop pop-files" aria-label="Final output of this sample">{"".join(rows)}</ul></details>')


def taxon_facts(sample):
    """The taxon id and the last ranks of the lineage, as today's organism strip prints them; nothing when not recorded."""
    out = []
    if sample.get("tax_id"):
        recorded = str(sample["tax_id"])
        out.append(f'<span class="mono">{esc(recorded if ":" in recorded else "NCBI:" + recorded)}</span>')
    lineage = [rank for rank in sample.get("taxonomy") or [] if rank]
    if lineage:
        out.append(f'<span title="{esc(" › ".join(lineage))}">{esc(" › ".join(lineage[-3:]))}</span>')
    return out


def step_alerts(dash):
    """One line for each step that ended degraded or failed, with the tools that lack a result. A completed step says nothing."""
    out = []
    for step in dash["steps"]:
        if step["level"] not in ("degraded", "failed"):
            continue
        tools = "; ".join(f'{esc(p["label"])}: {TOOL_STATE_WORDS.get(p["state"], p["state"])}'
                          + (f', {p["answered"]} of {p["eligible"]} BGCs' if p.get("eligible") is not None else "") for p in step["problems"])
        out.append(f'<p class="alert-line" role="note"><strong>{esc(STEP_TITLES.get(step["id"], step["id"]))}: {step["level"].capitalize()}</strong>'
                   f'<span>{tools}</span></p>')
    return "".join(out)


def level_bar(levels):
    parts = [(level, levels[level], i + 1) for i, level in enumerate(("E1", "E2", "E3", "E4", "E5")) if levels.get(level)]
    if not parts:
        return ""
    numbers = kv([(f'<i class="dot tone-{tone}"></i><abbr title="{esc(LEVEL_NAMES[level])}">{level}</abbr>', bp(count)) for level, count, tone in parts], "inline")
    return f'<h3>By evidence level {rule("BA-5")}</h3>' + seg_bar("Evidence levels", parts) + numbers


def role_swatch(role):
    """The role's colour with a second cue: an outline for a gene of unknown role, a taller mark for scaffold biosynthesis (as the figures draw them)."""
    _, fill, edge = ROLES.get(role, ROLES["unknown"])
    shape = " sw-open" if role == "unknown" else (" sw-tall" if role == "scaffold_biosynthesis" else "")
    return swatch((fill, edge), shape)


def roles_rows(role_counts):
    rows = []
    for role, count in sorted(role_counts.items(), key=lambda item: -item[1]):
        if not count:
            continue
        label, fill, edge = ROLES.get(role, (role, "#64748b", "#334155"))
        rows.append((f'{role_swatch(role)}{esc(label)}', count, (fill, edge), None))
    return rows


def virulence_rows(dash):
    """The counts of the virulence axis; the host context only when one was declared (an undeclared host is no value to print)."""
    virulence = dash.get("virulence") or {}
    by = virulence.get("by_association") or {}
    rows = [(esc(VIRULENCE_WORDS[k]), bp(by[k])) for k in ("candidate", "tested_negative") if by.get(k)]
    if rows and virulence.get("host_context") in HOST_WORDS:
        rows.insert(0, ("Host context", esc(HOST_WORDS[virulence["host_context"]])))
    return rows


# ---------------------------------------------------------------- the genome dashboard

def mini_map(cluster, genes, scale):
    """One cluster as a small gene map at the atlas's scale: every gene an arrow in its direction, coloured by its role.

    The role never rests on the hue alone: a scaffold-biosynthesis gene is taller than the others, a gene of unknown role is
    an outline, the key under the figure names every role, and the cluster's own views give each gene's role as text.
    """
    low = min([cluster["start"]] + [g["start"] for g in genes])
    high = max([cluster["end"]] + [g["end"] for g in genes])
    width = max(6.0, (high - low + 1) / 1000 * scale)
    shapes = []
    for g in genes:
        x1 = (g["start"] - low) / 1000 * scale
        x2 = max(x1 + 1.5, (g["end"] - low + 1) / 1000 * scale)
        head = min(3.0, (x2 - x1) / 2)
        _, fill, edge = ROLES.get(g["role"], ROLES["unknown"])
        top, bottom = (0.5, 17.5) if g["role"] == "scaffold_biosynthesis" else (4.0, 14.0)
        middle = (top + bottom) / 2
        if g["strand"] == 1:
            points = f"{x1:.1f},{top} {x2 - head:.1f},{top} {x2:.1f},{middle} {x2 - head:.1f},{bottom} {x1:.1f},{bottom}"
        elif g["strand"] == -1:
            points = f"{x2:.1f},{top} {x1 + head:.1f},{top} {x1:.1f},{middle} {x1 + head:.1f},{bottom} {x2:.1f},{bottom}"
        else:
            points = f"{x1:.1f},{top} {x2:.1f},{top} {x2:.1f},{bottom} {x1:.1f},{bottom}"
        paint = 'fill="var(--surface)" stroke="var(--control)"' if g["role"] in (None, "unknown") else f'fill="{fill}" stroke="{edge}"'
        shapes.append(f'<polygon points="{points}" {paint} stroke-width="0.6"/>')
    return (f'<svg width="{width:.0f}" height="18" viewBox="0 0 {width:.1f} 18" aria-hidden="true">'
            f'<line x1="0" y1="9" x2="{width:.1f}" y2="9" stroke="var(--control)" stroke-width="0.6"/>{"".join(shapes)}</svg>')


def classes_in_order(clusters):
    """The classes by their number of clusters; within a class the order of the app's table of candidates: tier, then length."""
    by_class = {}
    for c in clusters:
        by_class.setdefault(c["class"], []).append(c)
    for members in by_class.values():
        members.sort(key=lambda c: (-TIER_RANK.get(c.get("tier"), 0), -(c["end"] - c["start"])))
    return [(name, by_class[name]) for name in sorted(by_class, key=lambda name: (-len(by_class[name]), name))]


def cluster_words(c):
    """The accessible name of a cluster's mark: everything the mark and its label encode, in words."""
    curated = c.get("curated") or {}
    label = f', curated label {curated["label"]} {LABEL_WORDS[curated["label"]]}' if curated.get("label") in ("S1", "S2", "S3") else ""
    tier = f', {c["tier"]}' if c.get("tier") else ""
    return f'{c["id"]}, {c["class"]}, {(c["end"] - c["start"] + 1) / 1000:.1f} kb, {plural(c["genes"], "gene")}{tier}{label}'


def hero_head(dash):
    clusters = dash["clusters"]
    total_bp = sum(c["end"] - c["start"] + 1 for c in clusters)
    scaffolds = len({c["scaffold"] for c in clusters})
    return (f'<h2 id="hero-title"><span class="big">{len(clusters)}</span> clusters</h2>'
            f'<span class="fact">on {plural(scaffolds, "scaffold")}</span><span class="fact">{total_bp / 1_000_000:.2f} Mb in clusters</span>'
            f'<span class="fact">{plural(len(dash["genes"]), "gene")}</span>')


def marks_key(clusters, labels=True):
    tiers = [t for t in TIER_ORDER if tier_mark(t) and any(c.get("tier") == t for c in clusters)]
    marks = "".join(f'<span>{tier_mark(t)}<span class="mono">{t}</span></span>' for t in tiers)
    labelled = labels and any((c.get("curated") or {}).get("label") in ("S1", "S2", "S3") for c in clusters)
    label = f'<span><span class="lbl mono">S1</span>to<span class="lbl mono">S3</span>curated label {rule("BA-31")}</span>' if labelled else ""
    return f'<span class="k">Consensus tier {rule("BM-9")}</span>{marks}{label}' if marks or label else ""


def role_key(genes):
    present = [r for r in ROLES if any(g["role"] == r for g in genes)]
    return "".join(f'<span>{role_swatch(r)}{esc(ROLES[r][0])}</span>' for r in present)


def headline(dash):
    """Three figures every reader asks first, each one whole split into parts: a thin bar and its numbers as text.

    Each is printed only from what the run recorded: a status such as No reference match exists in a record only when the
    search that decides it ran, so no negative is stated for a question nobody asked.
    """
    clusters = dash["clusters"]
    out = []
    tiers = dash.get("tier_summary") or {}
    parts = [(code, tiers[code], i + 1) for i, code in enumerate(TIER_ORDER) if tiers.get(code)]
    if parts:
        out.append((f'Consensus tier {rule("BM-9")}', seg_bar("Consensus tier", parts),
                    [(f'<i class="dot tone-{tone}"></i><span class="mono">{esc(code)}</span>', bp(count)) for code, count, tone in parts]))
    counts = tally((c.get("curated") or {}).get("known_cluster") for c in clusters)
    counts.pop(None, None)
    if counts:
        order = [k for k in KNOWN_WORDS if k in counts or k == "curated_match"]
        parts = [(KNOWN_WORDS[k], counts.get(k, 0), i + 1) for i, k in enumerate(order)]
        out.append((f'Curated reference match {rule("BA-31")}', seg_bar("Curated reference match", parts),
                    [(f'<i class="dot tone-{tone}"></i>{esc(label)}', bp(count)) for label, count, tone in parts]))
    bases = tally(c.get("structure_basis") for c in clusters)
    bases.pop(None, None)
    if bases:
        held = sum(n for b, n in bases.items() if b in ("curated", "curated_analogue", "predicted"))
        parts = [("With a structure", held, 1), ("No structure", bases.get("none", 0), 3)]
        out.append((f'Structure of record {rule("CJ-1")}', seg_bar("Structure of record", parts),
                    [(f'<i class="dot tone-{tone}"></i>{esc(label)}', bp(count)) for label, count, tone in parts]))
    blocks = "".join(f'<div class="headline"><h3>{title}</h3>{bar}{kv(rows, "inline")}</div>' for title, bar, rows in out)
    return f'<div class="headlines">{blocks}</div>' if blocks else ""


def atlas(dash, links):
    """The genome's hero: every cluster as a small gene map at one scale, a row for each class, each map a link to its cluster."""
    clusters = dash["clusters"]
    genes_of = {}
    for g in dash["genes"]:
        genes_of.setdefault(g["cluster"], []).append(g)
    rows = []
    for name, members in classes_in_order(clusters):
        glyphs = []
        for c in members:
            href = links.get(c["id"], address(dash["sample"]["key"], c["id"], "bgc-mining"))
            curated = c.get("curated") or {}
            tag = f'<span class="lbl mono">{curated["label"]}</span>' if curated.get("label") in ("S1", "S2", "S3") else ""
            named = ""
            if curated.get("label") in ("S1", "S2") and curated.get("sources"):
                named = f'<span class="gname clamp">{esc(curated["sources"][0]["entry_label"])}</span>'
            words = cluster_words(c)
            glyphs.append(f'<a class="glyph" href="{esc(href)}" aria-label="{esc(words)}" title="{esc(words)}">'
                          f'{mini_map(c, genes_of.get(c["id"], []), ATLAS_PX_PER_KB)}'
                          f'<span class="gid mono">{tier_mark(c.get("tier"))}{esc(short_id(c["id"]))}{tag}</span>{named}</a>')
        rows.append(f'<div class="atlas-row" role="group" aria-label="{esc(name)}: {plural(len(members), "cluster")}">'
                    f'<div class="atlas-class">{class_label(name)}<span class="count">{len(members)}</span></div>'
                    f'<div class="atlas-items">{"".join(glyphs)}</div></div>')
    scale_px = ATLAS_PX_PER_KB * 10
    key = marks_key(clusters)
    return (f'<section class="hero atlas" aria-labelledby="hero-title"><div class="hero-head">{hero_head(dash)}'
            f'<span class="scale" aria-label="Scale: the bar is 10 kb"><i style="width:{scale_px:.0f}px"></i>10 kb</span></div>'
            f'{headline(dash)}<div class="atlas-rows">{"".join(rows)}</div>'
            f'<div class="legend"><span class="k">Genes by role {rule("BA-11")}</span>{role_key(dash["genes"])}</div>'
            + (f'<div class="legend plain">{key}</div>' if key else "") + '</section>')


def repertoire(dash, links):
    """The runner-up hero: a row for each class, one mark for each cluster (so a row's length is its count), the tier as the
    mark's shape, the three headline figures beside the rows. Compact: the sections under it start on the first screen."""
    clusters = dash["clusters"]
    rows = []
    for name, members in classes_in_order(clusters):
        units = []
        for c in members:
            href = links.get(c["id"], address(dash["sample"]["key"], c["id"], "bgc-mining"))
            curated = c.get("curated") or {}
            tag = f'<span class="lbl mono">{curated["label"]}</span>' if curated.get("label") in ("S1", "S2", "S3") else ""
            words = cluster_words(c)
            units.append(f'<a class="unit" href="{esc(href)}" aria-label="{esc(words)}" title="{esc(words)}">{tier_mark(c.get("tier")) or PLAIN_MARK}{tag}</a>')
        tiers = tally(c.get("tier") for c in members)
        split = sorted(((t, n) for t, n in tiers.items() if t), key=lambda item: -TIER_RANK.get(item[0], 0))
        tier_words = "".join(f'<span>{tier_mark(t) or PLAIN_MARK}{n}</span>' for t, n in split)
        spoken = ", ".join(f"{t} {n}" for t, n in split)
        rows.append(f'<div class="lane" role="group" aria-label="{esc(name)}: {plural(len(members), "cluster")}">'
                    f'<div class="atlas-class">{class_label(name)}<span class="count">{len(members)}</span></div>'
                    f'<div class="units">{"".join(units)}</div><div class="lane-tiers" role="img" aria-label="{esc(spoken)}">{tier_words}</div></div>')
    key = marks_key(clusters)
    return (f'<section class="hero lanes" aria-labelledby="hero-title"><div class="hero-head">{hero_head(dash)}</div>'
            f'<div class="lanes-grid"><div class="lane-rows">{"".join(rows)}</div>{headline(dash)}</div>'
            + (f'<div class="legend plain">{key}</div>' if key else "") + '</section>')


def detection_section(dash):
    clusters = dash["clusters"]
    combos = tally(tuple(detectors_of(c)) for c in clusters)
    rows = [(esc(" + ".join(names) + (" only" if len(names) == 1 else "")), count, None, None) for names, count in combos.items() if names]
    if not rows:
        return ""
    per_detector = [(esc(name), bp(sum(1 for c in clusters if name in detectors_of(c)))) for name in DETECTOR_ORDER if any(name in detectors_of(c) for c in clusters)]
    types = tally(len(c.get("tier_types") or []) for c in clusters)
    facts = [(f'Supported by {plural(n, "detector type")}', bp(count)) for n, count in sorted(types.items(), reverse=True) if n]
    edge = sum(1 for c in clusters if c.get("contig_edge"))
    split = sum(1 for c in clusters if c.get("split_from"))
    empty_core = sum(1 for c in clusters if c.get("core_status") == "empty")
    if edge:
        facts.append(("Reach a contig edge", bp(edge)))
    if split:
        facts.append(("Parts of a split locus", bp(split)))
    if empty_core:
        facts.append(("With an empty core", bp(empty_core)))
    body = ('<h3>Detectors that called each cluster</h3>' + rank_table("Clusters by the detectors that called them", rows)
            + '<h3>Clusters each detector called</h3>' + kv(per_detector, "inline") + (f'<h3>Tier and boundaries {rule("BM-9")}</h3>' + kv(facts) if facts else ""))
    return section("Detection", body, step_tag("bgc_mining"), more=more_link(address(dash["sample"]["key"], "all", "clusters"), "All clusters with their tier"))


def references_table(dash, links, limit=None):
    """The clusters with a curated label of S1 to S3 or a chosen analogue, each with the reference it resembles (the first ``limit``, best label first)."""
    clusters = dash["clusters"]
    rows = []
    for c in clusters:
        curated = c.get("curated") or {}
        analogue = c.get("analogue") or {}
        label = curated.get("label")
        chosen = analogue.get("status") == "chosen" and analogue.get("accession")
        if label not in ("S1", "S2", "S3") and not chosen:
            continue
        if label in ("S1", "S2", "S3"):
            sources = curated.get("sources") or []
            reference = [f'{"MIBiG" if s["source"] == "mibig" else "FunBGCs"} {s["accession"]}' for s in sources[:2]]
            name = sources[0]["entry_label"] if sources else ""
            same = chosen and any(str(analogue["accession"]).split(".")[0] == s["accession"] for s in sources)
            similarity = f'{analogue["similarity_one_to_one"]} %' if same and analogue.get("similarity_one_to_one") is not None else ""
        else:
            reference = [f'{"FunBGCs" if str(analogue["accession"]).startswith("FBGC") else "MIBiG"} {analogue["accession"]}']
            name = analogue.get("name") or ""
            similarity = f'{analogue["similarity_one_to_one"]} %' if analogue.get("similarity_one_to_one") is not None else ""
        label_cell = f'<span class="sub nowrap"><span class="mono">{label}</span> {esc(LABEL_WORDS[label])}</span>' if label in LABEL_WORDS else ""
        lines = "".join(f'<span class="mono refline">{esc(line)}</span>' for line in reference)
        href = links.get(c["id"], address(dash["sample"]["key"], c["id"], "synteny"))
        rows.append((label or "S9", c["id"], f'<tr><td><a class="mono id" href="{esc(href)}">{esc(short_id(c["id"]))}</a>{label_cell}</td>'
                     f'<td>{lines}<span class="sub clamp" title="{esc(name)}">{esc(name)}</span></td><td class="num mono">{similarity}</td></tr>'))
    rows.sort(key=lambda r: (r[0], r[1]))
    if not rows:
        return ""
    return scroller(
            "Closest curated references",
            '<table class="small"><caption class="sr-only">Clusters with a curated label of S1 to S3 or a chosen analogue, and the reference each resembles</caption>'
            '<thead><tr><th scope="col">Cluster and label</th><th scope="col">Reference</th><th scope="col" class="num nowrap">One-to-one</th></tr></thead>'
            f'<tbody>{"".join(r[2] for r in rows[:limit])}</tbody></table>')


def references_section(dash, links):
    clusters = dash["clusters"]
    rows = references_table(dash, links)
    table = '<h3>Closest curated references</h3>' + rows if rows else ""
    labels = tally((c.get("curated") or {}).get("label") for c in clusters)
    facts = [(f'<span class="mono">{label}</span> {esc(LABEL_WORDS[label])}', bp(labels[label])) for label in ("S1", "S2", "S3", "S4") if labels.get(label)]
    big = dash.get("bigscape") or {}
    if big.get("status") == "completed" and big.get("gcf_reported") is False:   # one genome: MIBiG reference families, never gene cluster families
        facts.append((f'With a MIBiG {esc(big.get("mibig_version"))} reference family (BiG-SCAPE, cutoff {big.get("cutoff")}) {rule("BM-13")}', bp(big.get("bgcs_with_reference_family") or 0)))
    if not (rows or facts):
        return ""
    body = f'<h3>Clusters by curated label {rule("BA-31")}</h3>' + kv(facts) + table
    return section("Reference matches", body, step_tag("bgc_annotate"), more=more_link(address(dash["sample"]["key"], "all", "clusters"), "All clusters with their reference"))


def routes_section(dash):
    clusters = dash["clusters"]
    counts = tally(c.get("route") for c in clusters)
    rows = [(esc(ROUTE_WORDS[r]), counts[r], None, None) for r in ROUTE_WORDS if counts.get(r)]
    if not rows:
        return ""
    bases = tally(c.get("structure_basis") for c in clusters)
    facts = [(esc(BASIS_WORDS.get(b, str(b))), bp(n)) for b, n in bases.items() if b and b != "none"]
    hints = sum(1 for c in clusters if c.get("hints"))
    analogs = sum(1 for c in clusters if c.get("analog_hits"))
    if hints:
        facts.append(("With an antiSMASH core structure (not a prediction)", bp(hints)))
    if analogs:
        facts.append(("With a named similar cluster", bp(analogs)))
    body = f'<h3>Structure route of each cluster {rule("CS-5")}</h3>' + rank_table("Clusters by structure route", rows) + kv(facts)
    return section("Structures", body, step_tag("chemical_structure"),
                   more=more_link(address(dash["sample"]["key"], "all", "clusters", "columns=chemistry"), "All clusters with their chemistry"))


def genes_section(dash):
    roles, levels = {}, {}
    for c in dash["clusters"]:
        for role, count in (c.get("role_counts") or {}).items():
            roles[role] = roles.get(role, 0) + count
        for level, count in (c.get("level_counts") or {}).items():
            levels[level] = levels.get(level, 0) + count
    total = sum(roles.values())
    if not total:
        return ""
    body = f'<h3>{plural(total, "gene")} by role {rule("BA-11")}</h3>' + rank_table("Genes of the clusters by role", roles_rows(roles)) + level_bar(levels)
    rows = virulence_rows(dash)
    if rows:
        body += '<h3>Virulence axis</h3>' + kv(rows)
    return section("Genes of the clusters", body, step_tag("bgc_annotate"),
                   more=more_link(address(dash["sample"]["key"], "all", "clusters", "columns=annotation"), "All clusters with their annotation"))


def captains_table(dash, links, words="Candidate captains"):
    """The starfish calls, each with the nearest cluster on its contig; and how many clusters have one within the recorded distance."""
    captains = dash.get("captains") or []
    if not captains:
        return ""
    near = {}
    for c in dash["clusters"]:
        for hit in c.get("captains") or []:
            if hit["gene_id"] not in near or hit["distance_bp"] < near[hit["gene_id"]][1]["distance_bp"]:
                near[hit["gene_id"]] = (c["id"], hit)
    rows = []
    for cap in captains:
        cell = ""
        if cap["gene_id"] in near:
            cluster_id, hit = near[cap["gene_id"]]
            href = links.get(cluster_id, address(dash["sample"]["key"], cluster_id, "starship-machinery"))
            more = ", ".join(x for x in (SIDE_WORDS.get(hit.get("bgc_side")), ORIENTATION_WORDS.get(hit.get("strand_relation"))) if x)
            cell = (f'<a class="mono id" href="{esc(href)}">{esc(short_id(cluster_id))}</a><span class="sub nowrap">{bp(hit["distance_bp"])} bp</span>'
                    + (f'<span class="sub">{esc(more)}</span>' if more else ""))
        strand = {1: " (+)", -1: " (-)"}.get(cap.get("strand"), "")
        rows.append(f'<tr><td class="mono">{esc(cap["gene_id"])}<span class="sub">{esc(cap.get("captain_family") or "no family hit")}</span></td>'
                    f'<td class="mono">{esc(cap["contig"])}<span class="sub nowrap">{bp(cap["start"])}-{bp(cap["end"])}{strand}</span></td><td>{cell}</td></tr>')
    threshold = dash.get("captain_max_distance_bp")
    within = sum(1 for c in dash["clusters"] if c.get("nearest_captain"))
    facts = kv([(f"Clusters with one within {bp(threshold)} bp", bp(within))]) if threshold is not None else ""
    table = scroller(words, f'<table class="small"><caption class="sr-only">{esc(words)} found by starfish, each with the nearest cluster on its contig</caption>'
                            '<thead><tr><th scope="col">Gene and family</th><th scope="col">Contig</th><th scope="col">Nearest cluster on the contig</th></tr></thead>'
                            f'<tbody>{"".join(rows)}</tbody></table>')
    return table + facts


def captains_section(dash, links, words="Candidate captains"):
    table = captains_table(dash, links, words)
    if not table:
        return ""
    return section(f'{words} ({len(dash.get("captains") or [])})', table, f'<span class="steptags">{rule("BM-14")}{step_tag("bgc_mining")}</span>')


def genome_dashboard(dash, links, hero="atlas"):
    sample = dash["sample"]
    organism = (sample.get("organism") or "").strip()
    strain = (sample.get("strain") or "").strip()
    title = ((f"<em>{esc(organism)}</em> " if organism else "") + esc(strain)) if (organism or strain) else esc(sample["sample_id"])
    facts = [f'<span class="mono">{esc(sample["sample_id"])}</span>', "Genome"] + taxon_facts(sample)
    if day(sample.get("created_at")):
        facts.append(f'Run of {day(sample["created_at"])}')
    head = (f'<div class="dash-head"><div class="who"><h1>{title}</h1><p class="facts">{"".join(f"<span>{f}</span>" for f in facts)}</p></div>'
            f'{files_menu(dash)}</div>{step_alerts(dash)}')
    figure = repertoire(dash, links) if hero == "compact" else atlas(dash, links)
    columns = [detection_section(dash) + captains_section(dash, links), references_section(dash, links) + routes_section(dash), genes_section(dash)]
    return head + figure + '<div class="dash-cols cols-3">' + "".join(f'<div class="col">{c}</div>' for c in columns) + '</div>'


# ---------------------------------------------------------------- the Starship dashboard

def state_mark(state):
    """A shape for each state beside its word, so the state never rests on colour."""
    shapes = {
        "intact": '<circle cx="6" cy="6" r="4.5" fill="currentColor"/>',
        "disrupted": '<circle cx="6" cy="6" r="4.5" fill="none" stroke="currentColor" stroke-width="1.6"/><path d="M3 9l6-6" stroke="currentColor" stroke-width="1.6"/>',
        "truncated": '<circle cx="6" cy="6" r="4.5" fill="none" stroke="currentColor" stroke-width="1.6"/><path d="M6 1.5a4.5 4.5 0 0 0 0 9z" fill="currentColor"/>',
        "remnant": '<circle cx="6" cy="6" r="4.5" fill="none" stroke="currentColor" stroke-width="1.6" stroke-dasharray="2 2"/>',
    }
    return f'<svg class="st st-{esc(state)}" width="12" height="12" viewBox="0 0 12 12" aria-hidden="true">{shapes.get(state, shapes["remnant"])}</svg>'


def flag_label(component):
    family = component["family"]
    if family == "tyr" and component.get("captain_call") == "called":
        name = f'Captain {component.get("captain_family") or "no family hit"}'
        marker = '<svg width="10" height="10" viewBox="0 0 10 10" aria-hidden="true"><path d="M5 0.5L9.5 5 5 9.5 0.5 5z" fill="#9333ea" stroke="#6b21a8"/></svg>'
    else:
        name = FAMILY_SHORT.get(family, family)
        marker = '<svg width="10" height="10" viewBox="0 0 10 10" aria-hidden="true"><path d="M5 1L9.3 9H0.7z" fill="#9333ea" stroke="#6b21a8"/></svg>'
    return name, marker


def tick_step(span_bp):
    for step in (1000, 2000, 5000, 10_000, 20_000, 25_000, 50_000, 100_000):
        if span_bp / step <= 12:
            return step
    return 200_000


def place_flags(flags):
    """Where each flag's label goes: its lane (0 is the lowest) and its side (False: right of its stem, True: left of it).

    flags: [(stem x, label width)] in px of the nominal map. Labels that could meet are solved together, by a search for the
    fewest lanes in which no two labels of a lane meet, no stem runs through a label below it and every label stays inside
    the map. A label hangs to the right of its stem unless only the other side fits.
    """
    order = sorted(range(len(flags)), key=lambda i: flags[i][0])
    groups, reach = [], None
    for i in order:
        x, width = flags[i]
        if reach is None or x - width - 16 > reach:
            groups.append([])
        groups[-1].append(i)
        reach = max(reach or 0, x + width + 16)
    out = {}
    for group in groups:
        for lanes in range(1, len(group) + 2):
            placed, choice = [], []

            def fits(lane, box, x, placed=placed):
                for other, a, b, stem in placed:
                    if other == lane and not (box[1] + 8 < a or box[0] - 8 > b):
                        return False   # two labels of one lane would meet
                    if other < lane and a - 3 <= x <= b + 3:
                        return False   # this stem would run through a label below it
                    if other > lane and box[0] - 3 <= stem <= box[1] + 3:
                        return False   # a stem from above would run through this label
                return True

            def search(k, group=group, lanes=lanes, placed=placed, choice=choice, fits=fits):
                if k == len(group):
                    return True
                x, width = flags[group[k]]
                for lane in range(lanes):
                    for left in (False, True):
                        box = (x + 8 - width, x + 8) if left else (x - 8, x - 8 + width)
                        if box[0] < 0 or box[1] > MAP_NOMINAL_PX - 2 or not fits(lane, box, x):
                            continue
                        placed.append((lane, box[0], box[1], x))
                        choice.append((lane, left))
                        if search(k + 1):
                            return True
                        placed.pop()
                        choice.pop()
                return False

            if search(0):
                break
            choice = [(k, flags[i][0] + flags[i][1] > MAP_NOMINAL_PX - 2) for k, i in enumerate(group)]   # no layout fits: a staircase
        for i, where in zip(group, choice, strict=True):
            out[i] = where
    return [out[i] for i in range(len(flags))]


def element_map(dash, links):
    """The Starship's hero: the whole element on one ruler, every gene in its place, the machinery flagged, a cluster bracketed."""
    gp = dash["gene_prediction"]
    length = gp["input_length_bp"]
    genes = dash["genes"]
    components = dash.get("components") or []
    clusters = detected(dash)
    key = dash["sample"]["key"]
    n_rows = max(1, math.ceil(length / MAP_ROW_BP))
    span = length / n_rows
    step = tick_step(span)
    rows_html = []
    for r in range(n_rows):
        lo, hi = r * span, (r + 1) * span

        def pct(position, lo=lo):
            return (position - lo) / span * 100

        # flags: the captain and the components whose locus lies in this row, each label beside its stem. The layout is
        # computed for the narrowest desktop map and only gains room on a wider one.
        here = [c for c in components if lo <= (c["start"] + c["end"]) / 2 < hi or (r == n_rows - 1 and (c["start"] + c["end"]) / 2 >= hi)]
        named = [flag_label(c) for c in here]
        spots = place_flags([(pct((c["start"] + c["end"]) / 2) / 100 * MAP_NOMINAL_PX, 7.4 * len(name) + 40) for c, (name, _) in zip(here, named, strict=True)])
        entries = []
        for c, (name, marker), (lane, right) in zip(here, named, spots, strict=True):
            state = c.get("state") or ""
            entries.append((pct((c["start"] + c["end"]) / 2), lane, right, c, name, marker, state, STATE_WORDS.get(state, state).lower()))
        flags = []
        for x, lane, right, c, name, marker, state, state_word in sorted(entries, key=lambda e: e[0]):
            href = address(key, "all", "genes", f'gene={c["locus_tag"]}') if c.get("locus_tag") else None
            words = f'<span>{esc(name)}</span>{state_mark(state)}<span class="sr-only">, {esc(state_word)}</span>'
            inner = words + marker if right else marker + words
            cls = f'flag{" right" if right else ""}'
            tip = f' title="{esc(name)}, {esc(state_word)}"'
            flags.append(f'<a class="{cls}" href="{esc(href)}"{tip} style="left:{x:.2f}%;--lane:{lane}">{inner}</a>' if href
                         else f'<span class="{cls}"{tip} style="left:{x:.2f}%;--lane:{lane}">{inner}</span>')
        lanes_used = max((lane for lane, _ in spots), default=0) + 1
        flag_box = f'<div class="flags" style="--lanes:{lanes_used}">{"".join(flags)}</div>' if flags else ""
        # ruler
        ticks = []
        position = math.ceil(lo / step) * step
        while position <= hi + 1:
            x = pct(position)
            if 0 <= x <= 100:
                label = "0" if position == 0 else f"{position / 1000:g} kb"
                side = " end" if x > 96 else (" start" if x < 1 else "")
                ticks.append(f'<span class="tick{side}" style="left:{x:.2f}%">{label}</span>')
            position += step
        # genes: an arrow in the gene's direction. Beside the hue of its role, a scaffold-biosynthesis gene is taller and a
        # gene of unknown role is an outline; every arrow names its gene, product and role.
        shapes = []
        for g in genes:
            if g["end"] < lo or g["start"] > hi:
                continue
            x1 = max(0.0, (g["start"] - lo) / span * 1000)
            x2 = min(1000.0, (g["end"] - lo) / span * 1000)
            x2 = max(x2, x1 + 1.2)
            head = min(6.0, (x2 - x1) / 2)
            label, fill, edge = ROLES.get(g["role"], ROLES["unknown"])
            top, bottom = (2, 30) if g["role"] == "scaffold_biosynthesis" else (7, 25)
            middle = (top + bottom) / 2
            if g["strand"] == 1 and g["end"] <= hi:
                points = f"{x1:.1f},{top} {x2 - head:.1f},{top} {x2:.1f},{middle} {x2 - head:.1f},{bottom} {x1:.1f},{bottom}"
            elif g["strand"] == -1 and g["start"] >= lo:
                points = f"{x2:.1f},{top} {x1 + head:.1f},{top} {x1:.1f},{middle} {x1 + head:.1f},{bottom} {x2:.1f},{bottom}"
            else:
                points = f"{x1:.1f},{top} {x2:.1f},{top} {x2:.1f},{bottom} {x1:.1f},{bottom}"
            paint = 'fill="var(--surface)" stroke="var(--control)" stroke-dasharray="3 2"' if g["role"] in (None, "unknown") else f'fill="{fill}" stroke="{edge}"'
            product = g.get("product") or "no product recorded"
            shapes.append(f'<polygon points="{points}" {paint} stroke-width="1" vector-effect="non-scaling-stroke">'
                          f'<title>{esc(g["locus_tag"])}: {esc(product)} ({esc(label)})</title></polygon>')
        # detected clusters, as brackets under their genes
        brackets = []
        for c in clusters:
            if c["end"] < lo or c["start"] > hi:
                continue
            x1, x2 = max(0.0, pct(c["start"])), min(100.0, pct(c["end"]))
            first_part = c["start"] >= lo
            href = links.get(c["id"], address(key, c["id"], "bgc-mining"))
            words = f'{class_label(c["class"])}<span class="mono">{esc(short_id(c["id"]))}</span>' if first_part else ""
            brackets.append(f'<a class="span-mark{" right" if x1 > 60 else ""}" href="{esc(href)}" style="left:{x1:.2f}%;width:{x2 - x1:.2f}%" '
                            f'aria-label="Cluster {esc(c["id"])}, {esc(c["class"])}, {bp(c["start"])} to {bp(c["end"])}"><span class="lab">{words}</span></a>')
        bracket_box = f'<div class="spans">{"".join(brackets)}</div>' if brackets else ""
        row_words = f'{bp(round(lo) + (1 if r else 0))} to {bp(round(hi))} bp'
        rows_html.append(f'<div class="map-row">{flag_box}<div class="ruler" aria-hidden="true">{"".join(ticks)}</div>'
                         f'<svg class="track" viewBox="0 0 1000 32" preserveAspectRatio="none" role="img" aria-label="Genes of the element, {row_words}">'
                         f'<line x1="0" y1="16" x2="1000" y2="16" stroke="var(--control)" stroke-width="1" vector-effect="non-scaling-stroke"/>{"".join(shapes)}</svg>'
                         f'{bracket_box}</div>')
    counts = tally(g["role"] for g in genes)
    legend = "".join(f'<span>{role_swatch(r)}{esc(ROLES[r][0])} {counts[r]}</span>' for r in ROLES if counts.get(r))
    captains = dash.get("captains") or []
    facts = [plural(len(genes), "gene")]
    if captains:
        facts.append(plural(len(captains), "captain"))
    if components:
        facts.append(plural(len(components), "Starship component"))
    if clusters:
        facts.append(f'{plural(len(clusters), "cluster")} detected')
    elif (dash.get("whole_starship_bgc") or {}).get("applied"):   # BGC Mining ran and recorded that no detector called a cluster
        facts.append("No cluster detected")
    stop = "" if (components or clusters) else ' tabindex="0"'
    return (f'<section class="hero emap" aria-labelledby="hero-title"><div class="hero-head"><h2 id="hero-title"><span class="big">{bp(length)}</span> bp</h2>'
            + "".join(f'<span class="fact">{esc(f)}</span>' for f in facts)
            + f'</div><div class="map-scroll" role="region" aria-label="Map of the element"{stop}><div class="map">{"".join(rows_html)}</div></div>'
            f'<div class="legend"><span class="k">Genes by role {rule("BA-11")}</span>{legend}</div></section>')


def machinery_section(dash):
    """starfish's six gene families as a checklist: a row for each family with a locus, its loci counted by the state of their gene."""
    components = sorted(dash.get("components") or [], key=lambda c: c["start"])
    if not components:
        return ""
    key = dash["sample"]["key"]
    rows, missing = [], []
    families = FAMILY_ORDER + sorted({c["family"] for c in components} - set(FAMILY_ORDER))
    for family in families:
        members = [c for c in components if c["family"] == family]
        if not members:
            missing.append(FAMILY_WORDS.get(family, family))
            continue
        if family == "tyr":   # every captain call on its own line: none is "the" captain
            lines = []
            for c in members:
                state = c.get("state") or ""
                strand = {1: " (+)", -1: " (-)"}.get(c.get("strand"), "")
                name = esc(c.get("captain_family") or "no family hit")
                gene = (f'<a class="mono id" href="{esc(address(key, "all", "genes", "gene=" + c["locus_tag"]))}">{name}</a>' if c.get("locus_tag")
                        else f'<span class="mono">{name}</span>')
                lines.append(f'<span class="line">{gene}<span class="st-word">{state_mark(state)}{esc(STATE_WORDS.get(state, state))}</span>'
                             f'<span class="mono muted nowrap">{bp(c["start"])}-{bp(c["end"])}{strand}</span></span>')
            cell = "".join(lines)
        else:
            states = tally(c.get("state") for c in members)
            order = sorted(states.items(), key=lambda item: list(STATE_WORDS).index(item[0]) if item[0] in STATE_WORDS else 9)
            cell = '<span class="line">' + "".join(f'<span class="st-word">{state_mark(s)}{n} {esc(STATE_WORDS.get(s, s).lower())}</span>' for s, n in order) + '</span>'
        rows.append(f'<tr><th scope="row">{esc(FAMILY_WORDS.get(family, family))}</th><td class="num mono">{len(members)}</td><td>{cell}</td></tr>')
    table = scroller("Starship components by family",
                     '<table class="small check"><caption class="sr-only">The Starship components of this element by gene family, with the state of the gene on each locus</caption>'
                     '<thead><tr><th scope="col">Family</th><th scope="col" class="num">Loci</th><th scope="col">State of the gene on each locus</th></tr></thead>'
                     f'<tbody>{"".join(rows)}</tbody></table>')
    absent = kv([("No locus", esc(", ".join(missing)))], "rows") if missing else ""
    return section("Machinery", table + absent, f'<span class="steptags">{rule("GP-12")}<span class="steptag">Gene Prediction</span></span>',
                   more=more_link(address(key, "all", "gene-prediction"), "Each locus with its profiles and coverage, in Gene Prediction"))


def gene_prediction_section(dash):
    """How the genes of the element were made and how far to trust them: the predictors, the support, the flags."""
    gp = dash.get("gene_prediction") or {}
    key = dash["sample"]["key"]
    total = gp.get("gene_count") or 0
    tools = gp.get("predictors") or []
    top = max((p.get("genes_called") or 0 for p in tools), default=0) or 1
    rows, facts = [], [("Genes kept", bp(total))]
    for p in tools:
        if p["role"] in ("predictor", "consensus") and p.get("genes_called") is not None and isinstance(p.get("genes_kept"), int):
            pair = (f'<span class="pair" aria-hidden="true"><i class="all" style="width:{p["genes_called"] / top * 100:.1f}%"></i>'
                    f'<i class="kept" style="width:{p["genes_kept"] / top * 100:.1f}%"></i></span>')
            rows.append(f'<tr><td>{esc(p["label"])}</td><td class="pairs">{pair}</td><td class="num mono">{bp(p["genes_called"])}</td><td class="num mono">{bp(p["genes_kept"])}</td></tr>')
        elif p["role"] == "protein_evidence" and p.get("genes_supported") is not None:
            facts.append((f'Supported by an intact protein alignment ({esc(p["label"])})', f'{bp(p["genes_supported"])} of {bp(total)}'))
        elif p["role"] == "projection" and p.get("genes_kept"):
            facts.append((esc(p["label"]), bp(p["genes_kept"])))
        elif p["role"] == "host_curation" and p.get("genes_kept"):
            facts.append(("From a host-genome model", bp(p["genes_kept"])))
    host = gp.get("host_models") or {}
    if host.get("status") == "used" and host.get("assembly_accession"):
        facts.append(("Host assembly", f'<span class="mono">{esc(host["assembly_accession"])}</span>'))
    elif host.get("status") in HOST_STATUS_WORDS and host["status"] not in ("used", "not_requested"):
        facts.append(("Host-genome models", esc(HOST_STATUS_WORDS[host["status"]])))
    if gp.get("rejected_count"):
        facts.append(("Candidate models the gate rejected", bp(gp["rejected_count"])))
    table = scroller("Gene predictors",
                     '<table class="small"><caption class="sr-only">The gene predictors with the gene models each proposed and the kept genes that resulted from it</caption>'
                     '<thead><tr><th scope="col">Tool</th><th scope="col"><span class="sr-only">Proposed and kept, as bars</span></th>'
                     '<th scope="col" class="num">Proposed</th><th scope="col" class="num">Kept</th></tr></thead>'
                     f'<tbody>{"".join(rows)}</tbody></table>') if rows else ""
    flags = []
    for name, count in (gp.get("gene_flags") or {}).items():
        if name in GENE_FLAG_WORDS and count:
            words = GENE_FLAG_WORDS[name]
            short = words.split(" (")[0]
            label = f'<span title="{esc(words[0].upper() + words[1:])}">{esc(short[0].upper() + short[1:])}</span>' + (f' {rule("GP-18")}' if name == "weak_gene_model" else "")
            flags.append((label, f"{bp(count)} of {bp(total)}"))
    body = ('<h3>Models proposed and genes kept</h3>' + table + kv(facts, "rows")
            + ('<h3>Gene models to read with care</h3>' + kv(flags, "rows") if flags else ""))
    return section("Gene prediction", body, plain_tag("Gene Prediction"),
                   more=more_link(address(key, "all", "gene-prediction"), "Every tool, the rejected models and the files, in Gene Prediction"))


def cargo_section(dash):
    """What the genes of the element are: roles, evidence levels, and the product names the annotation gives."""
    genes = dash["genes"]
    key = dash["sample"]["key"]
    roles = tally(g["role"] for g in genes if g["role"])
    if not roles:
        return ""
    named = sum(1 for g in genes if g.get("product_source") not in (None, "none"))
    levels = tally(g["level"] for g in genes if g.get("level"))
    body = (f'<h3>{plural(len(genes), "gene")} by role {rule("BA-11")}</h3>' + rank_table("Genes of the element by role", roles_rows(roles)) + level_bar(levels)
            + kv([("With a product name", f"{bp(named)} of {bp(len(genes))}")], "rows"))
    rows = virulence_rows(dash)
    if rows:
        body += '<h3>Virulence axis</h3>' + kv(rows)
    # The product names of the genes that have one, the Starship's own machinery aside: most frequent first, then in map order
    products = {}
    for g in genes:
        if g.get("product_source") not in (None, "none") and g.get("role") != "starship_machinery" and g.get("product"):
            products.setdefault(g["product"], []).append(g)
    if products:
        ordered = sorted(products.items(), key=lambda item: (-len(item[1]), item[1][0]["start"]))
        rows = []
        for name, members in ordered[:PRODUCT_NAMES_SHOWN]:
            tags = ", ".join(f'<a class="mono id" href="{esc(address(key, "all", "genes", "gene=" + g["locus_tag"]))}" title="{esc(g["locus_tag"])}">{esc(g["locus_tag"].rsplit("_", 1)[-1])}</a>'
                             for g in members[:3]) + (f' <span class="muted">+{len(members) - 3}</span>' if len(members) > 3 else "")
            rows.append(f'<tr><td>{esc(name)}<span class="sub">{tags}</span></td><td class="num mono">{len(members)}</td></tr>')
        total_named = sum(len(m) for m in products.values())
        caption = f'{plural(len(products), "product name")} on {plural(total_named, "gene")}' + (f', the {len(rows)} most frequent' if len(products) > len(rows) else "")
        body += f'<h3>{esc(caption)}</h3>' + scroller(
            "Product names",
            '<table class="small"><caption class="sr-only">Product names of the genes of the element, the Starship components aside</caption>'
            '<thead><tr><th scope="col">Product and genes</th><th scope="col" class="num">Genes</th></tr></thead>'
            f'<tbody>{"".join(rows)}</tbody></table>')
    return section("Genes", body, step_tag("bgc_annotate"), more=more_link(address(key, "all", "genes"), f"All {len(genes)} genes"))


def element_section(dash):
    summary = (dash.get("final_output") or {}).get("starship_summary") or {}
    rows = []
    for column, label in ELEMENT_ROWS:
        value = (summary.get(column) or "").strip()
        if value and "not recorded" not in value:
            mono = column in ("starship_id", "direct_repeats", "terminal_inverted_repeats", "host_assembly")
            rows.append((label, f'<span class="mono wrap-any">{esc(value)}</span>' if mono else esc(value)))
    if not rows:
        return ""
    return section("Element record", kv(rows, "rows"), plain_tag("Starbase"))


def worth_a_block(cluster):
    """A whole-sequence BGC is no detection, but it is shown like a cluster when a later step recorded something on it:
    a curated label of S1 to S3, a structure of record or a predicted structure (none of the 344 of the batch has one)."""
    curated = cluster.get("curated") or {}
    return (curated.get("label") in ("S1", "S2", "S3") or cluster.get("structure_basis") in ("curated", "curated_analogue", "predicted")
            or bool(cluster.get("has_predicted_smiles")))


def clusters_section(dash, links):
    clusters = detected(dash) + [c for c in dash["clusters"] if c.get("whole_sequence") and worth_a_block(c)]
    if not clusters:
        return ""
    key = dash["sample"]["key"]
    blocks = []
    for c in clusters:
        href = links.get(c["id"], address(key, c["id"], "bgc-mining"))
        curated = c.get("curated") or {}
        facts = [("Span", f'<span class="mono">{bp(c["start"])}-{bp(c["end"])}</span> ({(c["end"] - c["start"] + 1) / 1000:.1f} kb), {plural(c["genes"], "gene")}'),
                 ("Detectors", esc(", ".join(detectors_of(c)) or "Whole sequence, no detector called it"))]
        if curated.get("known_cluster"):
            words = KNOWN_WORDS.get(curated["known_cluster"], curated["known_cluster"])
            label = f', <span class="mono">{curated["label"]}</span> {esc(LABEL_WORDS[curated["label"]])} {rule("BA-31")}' if curated.get("label") in LABEL_WORDS else ""
            facts.append(("Curated reference", f"{esc(words)}{label}"))
            sources = [s for s in curated.get("sources") or [] if curated.get("label") in ("S1", "S2", "S3")]
            if sources:
                accessions = " + ".join(f'{"MIBiG" if s["source"] == "mibig" else "FunBGCs"} {s["accession"]}' for s in sources[:2])
                relation = sources[0].get("taxon_relation")
                facts.append(("Reference", f'<span class="mono">{esc(accessions)}</span> {esc(sources[0]["entry_label"])}'
                              + (f' <span class="muted">({esc(relation.replace("_", " "))})</span>' if relation else "")))
        if c.get("route") in ROUTE_WORDS:
            facts.append(("Structure route", f'{esc(ROUTE_WORDS[c["route"]])} {rule("CS-5")}'))
        for hit in c.get("captains") or []:
            more = ", ".join(x for x in (SIDE_WORDS.get(hit.get("bgc_side")), ORIENTATION_WORDS.get(hit.get("strand_relation"))) if x)
            facts.append(("Captain", f'<span class="mono">{esc(hit.get("captain_family") or hit["gene_id"])}</span>, {bp(hit["distance_bp"])} bp' + (f', {esc(more)}' if more else "")))
        compounds = c.get("compounds") or []
        table = ""
        if compounds:
            rows = []
            for m in compounds:
                npc = " / ".join(x for x in m["npclassifier"] if x)
                cfy = " / ".join(x for x in m["classyfire"] if x)
                mw = f'{m["molecular_weight"]:.1f}' if isinstance(m.get("molecular_weight"), (int, float)) else ""
                logp = f'{m["logp"]:.2f}' if isinstance(m.get("logp"), (int, float)) else ""
                qed = f'{m["qed"]:.2f}' if isinstance(m.get("qed"), (int, float)) else ""
                rows.append(f'<tr><td><a class="id" href="{esc(address(key, c["id"], "chemical-structure", "show=curated"))}">{esc(m["name"])}</a><span class="sub mono">{esc(m["formula"] or "")}</span></td>'
                            f'<td>{esc(npc)}</td><td>{esc(cfy)}</td><td class="num mono">{mw}</td><td class="num mono">{logp}</td><td class="num mono">{qed}</td></tr>')
            basis = BASIS_WORDS.get(c.get("structure_basis"), "")
            table = (f'<h3>{esc(basis)} {rule("CJ-1")}</h3>' + scroller(
                f'Compounds of {c["id"]}',
                f'<table class="small"><caption class="sr-only">The compounds of the structure of record of {esc(c["id"])}</caption>'
                '<thead><tr><th scope="col">Compound</th><th scope="col">NP-Classifier</th><th scope="col">ClassyFire</th><th scope="col" class="num">MW (Da)</th>'
                f'<th scope="col" class="num">LogP</th><th scope="col" class="num">QED</th></tr></thead><tbody>{"".join(rows)}</tbody></table>'))
        blocks.append(f'<div class="cluster-block{"" if compounds else " solo"}"><div class="cluster-facts"><p class="cluster-id"><a class="mono id" href="{esc(href)}">{esc(c["id"])}</a>{class_label(c["class"])}</p>'
                      f'{kv(facts, "rows")}</div>' + (f'<div class="cluster-compounds">{table}</div>' if compounds else "") + '</div>')
    title = "Cluster" if len(clusters) == 1 else f"Clusters ({len(clusters)})"
    return section(title, "".join(blocks), step_tag("bgc_mining", "bgc_annotate", "chemical_structure"), cls="full")


def starship_dashboard(dash, links):
    sample = dash["sample"]
    summary = (dash.get("final_output") or {}).get("starship_summary") or {}
    facts = []
    for column, label in (("family", "Family"), ("navis", "Navis"), ("haplotype", "Haplotype")):
        value = (summary.get(column) or "").strip()
        if value and "not recorded" not in value:
            facts.append(f'{label} <b>{esc(value)}</b>')
    organism = (sample.get("organism") or "").strip()
    strain = (sample.get("strain") or "").strip()
    if organism or strain:
        facts.append((f"<em>{esc(organism)}</em> " if organism else "") + esc(strain))
    facts.append("Starship")
    facts += taxon_facts(sample)
    if day(sample.get("created_at")):
        facts.append(f'Run of {day(sample["created_at"])}')
    head = (f'<div class="dash-head"><div class="who"><h1 class="mono">{esc(sample["sample_id"])}</h1><p class="facts">{"".join(f"<span>{f}</span>" for f in facts)}</p></div>'
            f'{files_menu(dash)}</div>{step_alerts(dash)}')
    columns = [machinery_section(dash) + element_section(dash), gene_prediction_section(dash), cargo_section(dash)]
    return (head + element_map(dash, links) + clusters_section(dash, links)
            + '<div class="dash-cols cols-s">' + "".join(f'<div class="col">{c}</div>' for c in columns) + '</div>')


# ---------------------------------------------------------------- the Starship's gene table

def starship_genes_view(dash, tables):
    """Every gene of the element in one table, with the words of the app's two gene tables (read from the running app by scrape_tables.js)."""
    key = dash["sample"]["key"]
    all_genes, sequence = tables["all_genes"], tables["sequence_genes"]
    head = {name: i for i, name in enumerate(all_genes["head"])}
    seq_head = {name: i for i, name in enumerate(sequence["head"])}
    starship_cell = {row[0][0]: row[seq_head["Starship"]] for row in sequence["rows"]}
    detectors_cell = {row[0][0]: row[seq_head["Detectors"]] for row in sequence["rows"]}
    has_cluster = bool(detected(dash))
    corefinder_name = next(name for name in all_genes["head"] if name.startswith("CoreFinder"))
    body = []
    for row in all_genes["rows"]:
        tag, place = row[head["Gene"]][0], (row[head["Gene"]] + [""])[1]
        product = row[head["Product"]]
        role = row[head["Role and level"]]
        level = next((x for x in role if re.fullmatch(r"E[1-5]", x)), "")
        role_word = role[0] if role else ""
        role_name = next((k for k, v in ROLES.items() if v[0] == role_word), "unknown")
        level_html = f' <abbr class="lvl mono" title="{esc(LEVEL_NAMES.get(level, ""))}">{esc(level)}</abbr>' if level else ""
        klass = row[head["Protein class and integrity"]]
        place_cell = row[head["Localization and secretion"]]
        star = starship_cell.get(tag) or []
        star_html = ""
        if star:
            state = star[-1] if len(star) > 1 else ""
            state_key = next((k for k, v in STATE_WORDS.items() if v == state), "")
            star_html = f'{esc(star[0])}' + (f'<span class="sub st-word">{state_mark(state_key)}{esc(state)}</span>' if state else "")
        tds = [f'<td><a class="mono id" href="{esc(address(key, "all", "genes", "gene=" + tag))}">{esc(tag)}</a><span class="sub mono">{esc(place)}</span></td>',
               f'<td>{esc(product[0]) if product else ""}' + "".join(f'<span class="sub">{esc(x)}</span>' for x in product[1:]) + '</td>',
               f'<td><span class="rolecell">{role_swatch(role_name)}<span>{esc(role_word)}</span>{level_html}</span></td>',
               f'<td>{esc(klass[0]) if klass else ""}' + "".join(f'<span class="sub mono">{esc(x)}</span>' for x in klass[1:]) + '</td>',
               f'<td>{esc(place_cell[0]) if place_cell else ""}' + "".join(f'<span class="sub">{esc(x)}</span>' for x in place_cell[1:]) + '</td>']
        if has_cluster:
            bgc = row[head["BGC"]]
            cluster_id = bgc[0] if bgc and bgc[0] != "none" else ""
            link = f'<a class="mono id" href="{esc(address(key, cluster_id, "bgc-annotate"))}">{esc(short_id(cluster_id))}</a>' if cluster_id else ""
            names = ", ".join(x for x in detectors_cell.get(tag, []) if x != "none") if cluster_id else ""
            tds.append(f'<td>{link}' + (f'<span class="sub">{esc(names)}</span>' if names else "") + '</td>')
        tds.append(f'<td class="mono">{esc(" ".join(row[head[corefinder_name]]))}</td>')
        tds.append(f'<td>{star_html}</td>')
        body.append(f'<tr>{"".join(tds)}</tr>')
    heads = ['<th scope="col" class="c-gene">Gene</th>', '<th scope="col" class="c-product">Product</th>', '<th scope="col" class="c-role">Role and level</th>',
             '<th scope="col" class="c-class">Protein class and integrity</th>', '<th scope="col" class="c-place">Localization and secretion</th>']
    if has_cluster:
        heads.append('<th scope="col" class="c-cluster">Cluster and detectors</th>')
    heads += [f'<th scope="col" class="c-core">{esc(corefinder_name)}</th>', '<th scope="col" class="c-star">Starship</th>']
    sample = dash["sample"]
    organism = (f"<em>{esc(sample.get('organism') or '')}</em> " if sample.get("organism") else "") + esc(sample.get("strain") or "")
    gp = dash.get("gene_prediction") or {}
    page_head = (f'<div class="page-head"><h1>Genes</h1><span class="fact mono">{esc(sample["sample_id"])}</span><span class="fact">{organism}</span>'
                 f'<span class="fact">{bp(gp.get("input_length_bp") or 0)} bp</span><span class="fact">{plural(len(all_genes["rows"]), "gene")}</span></div>')
    filters = ('<section class="panel filters-panel" aria-label="Filters of the gene table"><div class="filters">'
               '<input class="field search" type="search" aria-label="Search locus tag, gene name or product" placeholder="Search locus tag, gene name, product">'
               f'<span class="meta" role="status">Showing {len(body)} of {len(body)} genes</span></div></section>')
    table = (f'<section class="panel" aria-label="Genes"><div class="scroll-x" role="region" aria-label="Gene table"><table class="genes"><thead><tr>{"".join(heads)}</tr></thead>'
             f'<tbody>{"".join(body)}</tbody></table></div></section>')
    return page_head + filters + table
