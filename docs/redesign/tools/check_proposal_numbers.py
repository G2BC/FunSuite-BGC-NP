"""Check the numbers that docs/redesign/proposal.md quotes against the evidence files they come from.

Usage: python3 docs/redesign/tools/check_proposal_numbers.py
Each check recomputes a number from an evidence file (the measurements of the mock-ups, the survey of today's pages, the
snapshots of the real records) and looks for the sentence fragment that states it. A fragment that is not in the proposal
is printed and the script exits 1: either the text or the evidence moved. No server and no browser are needed.
"""
import gzip
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TEXT = re.sub(r"\s+", " ", (ROOT / "proposal.md").read_text(encoding="utf-8"))
ROWS = json.loads((ROOT / "mockups" / "screenshots" / "measurements.json").read_text())
SURVEY = json.loads(gzip.open(ROOT / "before" / "first-layer-survey-1440.json.gz").read())
DATA = ROOT / "mockups" / "data"
BATCH = json.loads((DATA / "starship_batch.json").read_text())
SCAN = json.loads((DATA / "starship_whole_sequence_scan.json").read_text())
GENOME = json.loads((DATA / "dash_genome.json").read_text())
TYPICAL = json.loads((DATA / "dash_starship_typical.json").read_text())
LARGEST = json.loads((DATA / "dash_starship_largest.json").read_text())


def n(value):
    return f"{value:,}"


def row(page, width, run):
    return next(r for r in ROWS if r["page"] == page and r["width"] == width and r["run"].startswith(run))


def today(tag, route):
    return next(r for r in SURVEY if r["tag"] == tag and r["route"] == route)


def spare(r):
    return r["contextRight"] - r["lastViewRight"]


checks = []


def expect(what, fragment):
    checks.append((what, fragment))


# ---- the mock-ups
d1 = {w: row("d1-genome-dashboard", w, "dashboards") for w in (1280, 1440, 1920)}
d2 = {w: row("d2-starship-dashboard-no-cluster", w, "dashboards") for w in (1280, 1440, 1920)}
d3 = {w: row("d3-starship-dashboard-one-cluster", w, "dashboards") for w in (1280, 1440, 1920)}
d7 = row("d7-genome-dashboard-compact", 1280, "the genome dashboard")
a1 = row("a1-cluster-bgc-mining", 1280, "three widths")
a1_scrollbar = row("a1-cluster-bgc-mining", 1263, "1280 px window")
a1_fonts = row("a1-cluster-bgc-mining", 1263, "web fonts refused")
a4 = row("a4-starship-chemical-structure", 1280, "three widths")
a3 = {w: row("a3-all-clusters", w, "three widths") for w in (1280, 1920)}
shots = len(list((ROOT / "mockups" / "screenshots").glob("*.png")))
expect("screenshots and measurements", f"the {shots} screenshots and the {len(ROWS)} measurements")
expect("measurements in the summary", f"({len(ROWS)} measurements)")
expect("height of both bars", f"both bars are {a1['bars']['height']} px high")
expect("genome dashboard height, summary", f"The genome dashboard is {n(d1[1280]['pageHeight'])} px tall")
expect("Starship dashboard heights, summary", f"the Starship dashboard {n(d2[1280]['pageHeight'])} px ({n(d3[1280]['pageHeight'])} px with a cluster)")
expect("genome dashboard heights", f"At 1280 px the page is {n(d1[1280]['pageHeight'])} px tall ({n(d1[1440]['pageHeight'])} px at 1440 px, {n(d1[1920]['pageHeight'])} px at 1920 px)")
expect("Starship dashboard heights", f"At 1280 px the page is {n(d2[1280]['pageHeight'])} px tall for the Starship without a cluster and {n(d3[1280]['pageHeight'])} px for the one with a cluster")
expect("opening figures compared", f"The figure is {d7['hero']['height']} px tall instead of {d1[1280]['hero']['height']} px")
expect("first sections compared", f"the first section starts {d7['sectionsTop']} px from the top instead of {d1[1280]['sectionsTop']} px")
expect("the genome's figure by width", f"({d1[1280]['hero']['height']}, {d1[1440]['hero']['height']} and {d1[1920]['hero']['height']} px at 1280, 1440 and 1920 px)")
expect("decision 3", f"({'`d1`'}: every cluster with its genes, {d1[1280]['hero']['height']} px tall at 1280 px")
expect("decision 3, compact", f"one mark for each cluster, {d7['hero']['height']} px")
expect("view menu, a genome's cluster", f"| {n(a1['lastViewRight'])} px | {n(a1['contextRight'])} px | {spare(a1)} px |")
expect("view menu, classic scrollbar", f"| {n(a1_scrollbar['lastViewRight'])} px | {n(a1_scrollbar['contextRight'])} px | {spare(a1_scrollbar)} px |")
expect("view menu, system fonts", f"| {n(a1_fonts['lastViewRight'])} px | {n(a1_fonts['contextRight'])} px | {spare(a1_fonts)} px |")
expect("view menu, a Starship's cluster", f"| {n(a4['lastViewRight'])} px | {n(a4['contextRight'])} px | {spare(a4)} px |")
expect("view menu, whole Starship", f"| {d2[1280]['lastViewRight']} px | {n(d2[1280]['contextRight'])} px | {spare(d2[1280])} px |")
expect("view menu, whole genome", f"| {d1[1280]['lastViewRight']} px | {n(d1[1280]['contextRight'])} px | {n(spare(d1[1280]))} px |")
shown = {w: len(next(r for r in ROWS if r["page"] in ("a1-cluster-bgc-mining", "a8-more-menu-open") and r["width"] == w)["views"]) for w in (1152, 1100, 1024, 768, 390, 320)}
expect("the More menu by width", f"{shown[1152]} items and `More` at 1152 px, {shown[1100]} at 1100 and 1024 px, {shown[768]} at 768 px, {shown[390]} at 390 px, {shown[320]} at 320 px")
assert shown[1100] == shown[1024]
t = a3[1280]["table"]
expect("cluster table rows", f"rows of {t['rowMin']} to {t['rowMax']} px, {round(t['rowMean'])} px on average at 1280 px and {round(a3[1920]['table']['rowMean'])} px at 1920 px")
expect("where a dashboard's figure starts", f"a dashboard's figure starts {min(d2[1280]['hero']['top'], d2[1440]['hero']['top'])} to {d1[1280]['hero']['top']} px from the top")
for r in ROWS:   # the checks the proposal states as passed
    assert r["pageOverflow"] == 0 and not r.get("overflowing") and not r.get("emptyMarks"), (r["page"], r["width"], r["run"])
    assert r["width"] < 1280 or not (r.get("flagOverlaps") or r.get("flagsOutside")), (r["page"], r["width"])

# ---- today's pages about the whole sample (1440 px)
genome_pages = ["#/bgc-mining", "#/bgc-annotate", "#/chemical-structure", "#/chemical-classification", "#/bioactivity-properties", "#/bgcs", "#/gcf-network"]
total = sum(today("genome", route)["pageHeight"] for route in genome_pages)
expect("the genome's seven pages", f"seven pages that are together {n(total)} px tall")
expect("Gene Prediction page of a Starship", f"the Gene Prediction page ({n(today('starship-no-cluster', '#/gene-prediction')['pageHeight'])} px)")
expect("BGC Mining page of a Starship", f"the BGC Mining page ({n(today('starship-no-cluster', '#/bgc-mining')['pageHeight'])} px)")
cells = {
    ("genome", "#/gene-prediction"): "| Gene Prediction | {h} px:", ("starship-no-cluster", "#/gene-prediction"): "| {h} px: the run, three tables (12, 2 and 7 rows)",
    ("starship-one-cluster", "#/gene-prediction"): "the files | {h} px |",
    ("genome", "#/bgc-mining"): "| BGC Mining | {h} px:", ("starship-no-cluster", "#/bgc-mining"): "| {h} px: the tiles read", ("starship-one-cluster", "#/bgc-mining"): "no detector called it\" | {h} px |",
    ("genome", "#/bgc-annotate"): "| BGC Annotate | {h} px: one table, 49 rows", ("starship-no-cluster", "#/bgc-annotate"): "| {h} px: a table of one row", ("starship-one-cluster", "#/bgc-annotate"): "58 genes | {h} px |",
    ("genome", "#/chemical-structure"): "| Chemical Structure | {h} px:", ("starship-one-cluster", "#/chemical-structure"): "| {h} px: three figures |",
    ("genome", "#/chemical-classification"): "| Chemical Classification | {h} px: 49 rows",
    ("genome", "#/bioactivity-properties"): "| Bioactivity & Properties | {h} px:", ("starship-one-cluster", "#/bioactivity-properties"): "| {h} px: three rows |",
    ("genome", "#/bgcs"): "| BGC Explorer | {h} px: 15 of 49 rows a page",
}
for (tag, route), pattern in cells.items():
    expect(f"today's {route} for {tag}", pattern.format(h=n(today(tag, route)["pageHeight"])))
for route in ("#/chemical-structure", "#/chemical-classification", "#/bioactivity-properties", "#/bgcs", "#/gcf-network"):
    assert today("starship-no-cluster", route)["pageHeight"] == 900, route   # the five pages the table gives as 900 px
assert [t_["rows"] for t_ in today("starship-no-cluster", "#/gene-prediction")["tables"]] == [12, 2, 7]
assert [today("starship-no-cluster", route)["tables"][0]["rows"] for route in ("#/chemical-classification", "#/bioactivity-properties", "#/bgcs")] == [1, 1, 1]
expect("text of the Chemical Structure page of a Starship", f"{today('starship-no-cluster', '#/chemical-structure')['mainText']} characters of text")
expect("captures", f"{len(list((ROOT / 'before').glob('*.png')))} captures in")

# ---- the batch, the scan and the samples
clusters = {int(k): v for k, v in BATCH["clusters_detected"].items()}
samples = BATCH["samples_in_folder"]
expect("the batch without a cluster", f"{clusters[0]} of the {samples} Starships of the batch ({clusters[0] / samples:.1%}".replace("%", " %"))
expect("the batch with a cluster", f"({sum(v for k, v in clusters.items() if k)} of {samples})")
length, genes = BATCH["element_length_bp"], BATCH["genes_kept"]
expect("element lengths", f"elements of {n(length['min'])} to {n(length['max'])} bp (median {n(length['median'])})")
expect("genes kept", f"{genes['min']} to {genes['max']} kept genes (median {genes['median']})")
expect("clusters detected", f"no cluster detected on {clusters[0]}, one on {clusters[1]}, two on {clusters[2]}")
captains = {int(k): v for k, v in BATCH["captains_per_element"].items()}
expect("captains", f"one captain on {captains[1]} elements, two on {captains[2]}, three to six on {sum(v for k, v in captains.items() if k >= 3)}, none on {captains[0]}")
assert SCAN["samples_with_a_whole_sequence_bgc"] == clusters[0] and not SCAN["labelled_s1_to_s3"] and not SCAN["samples_that_failed_to_load"]
assert set(SCAN["curated_label"]) <= {"not recorded", "S4"} and SCAN["structure_basis"] == {"none": clusters[0]} and SCAN["with_a_mibig_top_hit"] == 0
assert SCAN["with_a_predicted_smiles"] == 0 and SCAN["with_curated_structures"] == 0 and SCAN["rule_based_class"] == {"not recorded": clusters[0]}
assert SCAN["with_chamois_classes"] == 0 and SCAN["with_an_npclassifier_pathway"] == 0
expect("the scan", f"all {clusters[0]} Starships without a detected cluster")
by = GENOME["virulence"]["by_association"]
expect("virulence counts", f"({by['candidate']} candidates and {by['tested_negative']} tested negatives among the genome's {len(GENOME['genes'])} cluster genes)")
expect("the genome's clusters", f"one genome with {len(GENOME['clusters'])} clusters")
gp = TYPICAL["gene_prediction"]
expect("the Starship without a cluster", f"`{TYPICAL['sample']['sample_id']}` ({n(gp['input_length_bp'])} bp, {gp['gene_count']} genes)")
big = LARGEST["gene_prediction"]
expect("the longest element", f"({n(big['input_length_bp'])} bp, {big['gene_count']} genes, {len(LARGEST['components'])} components)")

# ---- revision 5: the sectioned pages, the support of the kept gene models, the families
f2, f1 = row("f2-starship-dashboard-sections", 1440, "sectioned dashboards, three widths"), row("f1-genome-dashboard-sections", 1440, "sectioned dashboards, three widths")
expect("lengths of the sectioned pages", f"({n(f2['pageHeight'])} px for the Starship and {n(f1['pageHeight'])} px for the genome at 1440 px)")
for tag, words in (("starship_example", "For `{id}` it reads {w} weak, {s} not weak and {u} not assessed of {n} kept genes"), ("starship_typical", "for `{id}` (`f3`), {w}, {s} and {u} of {n}")):
    support = json.loads((DATA / f"support_{tag}.json").read_text())
    weak = [g["weak"] for g in support["genes"]]
    assert not support["weak_flag"]["recorded_by_the_report"]   # the text says these results were written before the flag
    expect(f"gene model support, {tag}", words.format(id=support["sample"].split("/")[-1], w=weak.count(True), s=weak.count(False), u=weak.count(None), n=len(weak)))
example = json.loads((DATA / "support_starship_example.json").read_text())
assert all(g["curation"] == "family_domain_choice" for g in example["genes"] if g["weak"] is None)   # "models that a family-domain choice put in place"
families = json.loads((DATA / "families_starship_example.json").read_text())
cluster = next(iter(families["clusters"].values()))
expect("regulator families with a served row", f"covers {len(cluster['regulators'])} of the {len(cluster['tf_families'])} families")
listed = sum(1 for _ in (ROOT.parents[1] / "src" / "funsuite_bgc_np" / "resources" / "tf" / "tf_domains.tsv").open(encoding="utf-8")) - 1
expect("the package's family list", f"`resources/tf/tf_domains.tsv`, {listed} rows")
expect("the family list in decision 14", f"({listed} ids and names")
assert len(families.get("served_labels_compared") or []) + len(json.loads((DATA / "families_genome.json").read_text()).get("served_labels_compared") or []) == 6   # "the six families ... that have a served row"
typical = json.loads((DATA / "support_starship_typical.json").read_text())
cell = [g for g in typical["genes"] if g["predictors_agreeing"] == 1 and g["protein_alignments_intact"] == 0]
expect("the weak cell of the second Starship", f"The red cell of the grid showed {len(cell)} for `SSB000683.1`, which has {sum(1 for g in cell if g['weak'])} weak genes")
assert sum(1 for g in typical["genes"] if g["curation"] in ("host_recovered", "host_corrected")) == 10   # "(10 are host models)"

# ---- revision 6: the genome dashboard on the Fusarium run
fus, fus_viz = json.loads((DATA / "dash_genome_fusarium.json").read_text()), json.loads((DATA / "viz_genome_fusarium.json").read_text())
curated_n = sum(len(c["structure"]["curated"]) for c in fus_viz["clusters"])
predicted_n = sum(1 for c in fus_viz["clusters"] if c["structure"].get("predicted"))
expect("the Fusarium genome", f"{len(fus['clusters'])} clusters on {len({c['scaffold'] for c in fus['clusters']})} scaffolds, {n(len(fus_viz['genes']))} cluster genes, and {curated_n + predicted_n} structures of record, "
                              f"of which {curated_n} are curated compounds of an orthologous cluster (S2) and {predicted_n} are predicted core scaffolds")
profiled = sum(len(c["bioactivity"]["compounds"]) + (1 if c["bioactivity"].get("predicted") else 0) for c in fus_viz["clusters"])
expect("profiled structures", f"Physicochemical properties of the {profiled} profiled structures")
with_reference = sum(1 for c in fus["clusters"] if (c.get("curated") or {}).get("label") in ("S1", "S2", "S3") or ((c.get("analogue") or {}).get("status") == "chosen" and (c.get("analogue") or {}).get("accession")))
matches = sum(1 for c in fus["clusters"] if (c.get("curated") or {}).get("label") in ("S1", "S2"))
long_cores = sum(1 for c in fus_viz["clusters"] for core in c["structure"]["cores"] if len(core.get("domains") or []) > 1)
hints = len({h["smiles"] for c in fus_viz["clusters"] for h in c["structure"]["hints"] if h.get("svg_content")})
expect("lists that are cut", f"the {matches} curated matches of {with_reference} clusters with a reference, the 12 longest assembly lines of {long_cores} core enzymes with two or more domains, the 10 most shared of {hints} core structures")
fam = json.loads((DATA / "families_genome_fusarium.json").read_text())
tf_ids = {f for c in fus_viz["clusters"] for f in c["annotation"]["tf_families"]}
assert all(f in fam["names"] for f in tf_ids) and sum(1 for f in tf_ids if fam["names"][f].get("status") == "deleted") == 1
expect("regulator families of the Fusarium genome", f"All {len(tf_ids)} regulator families of the clusters have a description")
tc = {}
for cluster in fus_viz["clusters"]:
    for family in cluster["annotation"]["tc_families"]:
        tc[family] = tc.get(family, 0) + 1
shown = [k for k, _ in sorted(tc.items(), key=lambda kv: (-kv[1], kv[0]))[:8]]
expect("transporter families with a name", f"Of the {len(shown)} transporter families shown, {sum(1 for k in shown if k in fam['tc_names'])} have a name")
problems = {p["label"]: p for step in fus["steps"] for p in step["problems"]}
expect("degraded steps", f"PARAS answered for {problems['PARAS']['answered']} of {problems['PARAS']['eligible']} clusters, and ClassyFire for {problems['ClassyFire']['answered']} of the {problems['ClassyFire']['eligible']} predicted structures")

# ---- revision 7: the full check of both dashboards (section 6.18)
genes7 = fus_viz["genes"]
roles7 = {}
for g in genes7:
    roles7[g.get("role")] = roles7.get(g.get("role"), 0) + 1
expect("the heading of Gene Annotation", f"counts {roles7['transport']} transporters in place of the membrane proteins, and {roles7['regulation']} regulation genes")
near = sum(1 for c in fus_viz["clusters"] if c.get("nearest_captain"))
edge = sum(1 for c in fus["clusters"] if c.get("contig_edge"))
expect("the heading of BGC Prediction", f"{len(fus['clusters'])} clusters, {fus['tier_summary']['multi_evidence']} with two or more detector types, {edge} at a contig edge, "
                                        f"{sum(c['end'] - c['start'] + 1 for c in fus['clusters']) / 1e6:.2f} Mb in clusters, {near} with a captain within {n(fus_viz['captain_max_distance_bp'])} bp")
expect("the heading of BGC Annotation", f"counts {roles7['scaffold_biosynthesis']} scaffold biosynthesis genes before the {roles7['tailoring']} tailoring enzymes")
makers = [g for g in genes7 if g.get("role") in ("tailoring", "precursor_biosynthesis")]
expect("precursor and tailoring enzymes", f"The {len(makers)} genes of the two roles by enzyme class")
assert sum(1 for g in makers if g["role"] == "precursor_biosynthesis") == 1   # "the one precursor enzyme"
cazy_served = fam.get("cazy_families") or {}


def cazy_class(g):
    named = [f for f in [g.get("subclass") or ""] + list(cazy_served.get(g["locus_tag"], [])) if re.match(r"(GH|GT|PL|CE|AA|CBM)\d", f)]
    family = named[0] if named else {"glycosyltransferase": "GT", "cazy_auxiliary_activity": "AA"}.get(g["protein_class"])
    return re.match(r"[A-Z]+", family).group(0) if family else None
cazymes = [g for g in genes7 if g.get("protein_class") in ("carbohydrate_active_enzyme", "cazy_auxiliary_activity", "glycosyltransferase")]
assert {cazy_class(g) for g in cazymes} == {"GH", "GT", "AA", "CBM", "CE", "PL"}
expect("CAZymes", f"The {len(cazymes)} genes of the three CAZy classes of the class map, by CAZy class (GH, GT, AA, CBM, CE, PL)")
p450 = [g for g in genes7 if g.get("protein_class") == "cytochrome_p450"]
expect("P450", f"The {len(p450)} cytochromes P450 by PANTHER family ({len({(g.get('subclass') or '').split(':')[0] for g in p450})} families)")
peptidases = [g for g in genes7 if g.get("protein_class") == "peptidase"]
expect("MEROPS", f"The {len(peptidases)} peptidases by catalytic type ({len({g['subclass'][:1] for g in peptidases})} types), each with its MEROPS families ({len({g['subclass'] for g in peptidases})})")
classical = [g for g in genes7 if g.get("secretion") == "classical"]
retained = [g for g in genes7 if g.get("secretion") == "sp_retained"]
expect("transmembrane and secreted proteins", f"{len(classical)} classically secreted, of which {sum(1 for g in classical if g.get('tm_count') == 0)} have no helix; {len(retained)} with a retained signal peptide, "
                                             f"of which {sum(1 for g in retained if g.get('gpi_proxy') == 'positive')} carry a GPI anchor by the proxy")
assert sum(1 for g in genes7 if g.get("gpi_proxy") == "positive") == sum(1 for g in retained if g.get("gpi_proxy") == "positive")
claimed = [g for g in genes7 if g.get("virulence") in ("supported", "candidate")]
supported = [g for g in genes7 if g.get("virulence") == "supported"]
candidates = [g for g in genes7 if g.get("virulence") == "candidate"]
backed = [g for g in claimed if {"curated_reference", "family"} & set(g.get("virulence_kinds") or [])]
assert {g["virulence_block"]["association_level"] for g in supported} == {"E3"}
expect("the virulence claims", f"{len(claimed)} genes carry a claim: {len(candidates)} candidates at level E4 and {len(supported)} supported genes at level E3. "
                               f"Of the {len(candidates)} candidates, {sum(1 for g in candidates if g.get('virulence_kinds') == ['classifier'])} rest on the classifier alone")
expect("the virulence filter", f"{len(claimed)} with a claim, {len(backed)} of them with a curated reference or a virulence family, {len(supported)} supported")
assert sum(1 for g in supported if g.get("secretion") == "classical") == 8   # "(8 are)"
families7 = {}
for g in supported:
    families7[g["virulence_block"]["predicted_virulence_role"]] = families7.get(g["virulence_block"]["predicted_virulence_role"], 0) + 1
assert sorted(families7.values()) == [1, 1, 2, 2, 6]   # six S08, two CFEM, two CVNH, one M36, one hydrophobin
expect("tested negatives", f"The {len(candidates)} candidates and the {sum(1 for g in genes7 if g.get('virulence') == 'tested_negative')} genes tested with no virulence phenotype")
resistant = [g for g in genes7 if (g.get("self_resistance") or {}).get("candidate")]
expect("self resistance", f"{len(resistant)} genes in {len({g['cluster'] for g in resistant})} of the {len(fus_viz['clusters'])} clusters")
expect("candidates in a core extent", f"the {sum(1 for g in resistant if g['self_resistance'].get('in_core_extent'))} candidates inside a core extent")
class_of7 = {c["id"]: c["class"] for c in fus["clusters"]}
holders7 = {g["cluster"] for g in resistant}
held7 = {name: (sum(1 for c in holders7 if class_of7[c] == name), sum(1 for k in class_of7.values() if k == name)) for name in set(class_of7.values())}
expect("clusters with a candidate, by class", "{} of the {} NRPS clusters, {} of the {} terpene clusters, {} of the {} PKS clusters, {} of the {} hybrid PKS-NRPS clusters and {} of the {} alkaloid clusters".format(
    *held7["NRPS"], *held7["Terpene"], *held7["PKS"], *held7["Hybrid PKS-NRPS"], *held7["Alkaloid"]))
assert all(held7[name][0] == 0 for name in ("Isocyanide", "RiPP", "Other")) and set(held7) == {"NRPS", "Terpene", "PKS", "Hybrid PKS-NRPS", "Alkaloid", "Isocyanide", "RiPP", "Other"}
by_role7 = {}
for g in resistant:
    by_role7[g["role"]] = by_role7.get(g["role"], 0) + 1
expect("candidates by role", f"{by_role7['unknown_conserved']} of unknown role, {by_role7['transport']} transporters, {by_role7['regulation']} regulators, {by_role7['scaffold_biosynthesis']} scaffold biosynthesis genes, "
                             f"{by_role7['other_enzymatic']} other enzyme and {by_role7['tailoring']} tailoring enzyme")
assert sum(by_role7.values()) == len(resistant) and len(by_role7) == 6
outside7 = [g["self_resistance"]["copies_outside_bgc"] for g in resistant]
expect("candidates by copies outside", f"{outside7.count(1)} have one further copy, {outside7.count(2)} have two and {sum(1 for x in outside7 if x >= 3)} have three or more")
run7 = fus_viz["reconciliation"]["resistance"]
assert run7["release_gate_state"] == "closed" and run7["candidates_by_target_panel_status"]["matched"] == 0 and run7["candidate_genes"] == len(resistant)
go7 = json.loads((DATA / "go_genome_fusarium.json").read_text())
expect("genes with a GO term", f"{go7['annotated_genes']} of the {n(go7['genes'])} cluster genes carry a term")
by_class = {t["group"]: t["significant"] for t in go7["tests"]}
expect("significant GO terms", f"NRPS clusters give {by_class['NRPS']} significant terms, PKS {by_class['PKS']}, terpene {by_class['Terpene']}, isocyanide {by_class['Isocyanide']}, alkaloid {by_class['Alkaloid']} "
                               f"and the class Other {by_class['Other']}")
assert by_class["Hybrid PKS-NRPS"] == 0 and by_class["RiPP"] == 0 and go7["method"]["alpha"] == 0.05
go_rows = sum(v for k, v in go7["rows"].items() if k.endswith(": rows"))
expect("GO rows", f"(18 of the {n(go_rows)} GO rows of this genome)")
go_star = json.loads((DATA / "go_starship_example.json").read_text())
test7 = go_star["tests"][0]
expect("the Starship's GO terms", f"{go_star['annotated_genes']} of the {go_star['genes']} genes carry a term, {test7['annotated']} of them in the cluster")
expect("the Starship's GO test", f"none of the {test7['terms_tested']} terms tested is over-represented")
assert test7["significant"] == 0 and go_star["slim"]["subset"] == "goslim_yeast"
answered7 = [m for c in fus_viz["clusters"] for m in c["bioactivity"]["compounds"] + ([c["bioactivity"]["predicted"]] if c["bioactivity"].get("predicted") else []) if m["deeppk"]["endpoints"]]
regression7 = {e["name"] for m in answered7 for e in m["deeppk"]["endpoints"] if e["task"] == "regression"}
expect("Deep-PK strips", f"Each of the {len(regression7)} endpoints is a strip with one mark for each of the {len(answered7)} compounds")
for tag in ("starship_example", "starship_typical"):
    star = json.loads((DATA / f"viz_{tag}.json").read_text())
    assert not any(g.get("virulence_block") or g.get("self_resistance") for g in star["genes"])   # "the Starship pages cannot show yet"
missing = [(what, fragment) for what, fragment in checks if re.sub(r"\s+", " ", fragment) not in TEXT]
for what, fragment in missing:
    print(f"NOT IN THE PROPOSAL  {what}: {fragment}")
print(f"{len(checks) - len(missing)} of {len(checks)} quoted numbers match the evidence files")
sys.exit(1 if missing else 0)
