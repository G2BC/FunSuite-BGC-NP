"""T540 probe: rule (b), the genes with a TCDB call and no membrane segment, ConTP beside TCDB.
usage: af293_rule_b_preview.py <results tree> <contp_scores.py output>  (root env python)"""
import csv, sys, json, collections
csv.field_size_limit(10**9)
T = sys.argv[1]; sc = {}
for r in csv.DictReader(open(sys.argv[2]), delimiter="\t"):
    key, tags = r["name"].split("|", 1)
    for t in tags.split(","): sc[t] = r
genes = {r["locus_tag"]: r for r in csv.DictReader(open(f"{T}/bgc_annotate/exports/fungi_bgc_annotated_genes.tsv"), delimiter="\t")}
tc = collections.defaultdict(list)
for r in csv.DictReader(open(f"{T}/bgc_annotate/evidence/tcdb.tsv"), delimiter="\t"):
    if r["feature_type"] != "transporter_tc": continue
    q = json.loads(r["qualifiers"]); tc[r["locus_tag"]].append((r["feature_id"], q.get("tc_level"), str(q.get("tc_class")), r["level_hint"]))
def tm(g):
    try: return int(float(g["tm_count"]))
    except Exception: return None
print("genes with a TCDB family/subfamily row of class 1-5 or 9:", sum(1 for t, v in tc.items() if any(c in "123459" and c for _, _, c, _ in v)))
rows = []
for t, v in tc.items():
    g = genes.get(t)
    if not g or t not in sc: continue
    fam = [x for x in v if x[2] in ("1", "2", "3", "4", "5", "9")]
    if not fam: continue
    rows.append((t, tm(g), g["role"], g["protein_class"], fam[0][0], fam[0][1], sc[t]["tc_top1"], float(sc[t]["tc_top1_dist"]), g["product"][:36], g["flags"]))
print("TCDB-called genes (scored):", len(rows), " with tm_count==0:", sum(1 for r in rows if r[1] == 0), " tm unknown:", sum(1 for r in rows if r[1] is None))
print("TCDB-called genes WITHOUT a membrane segment (the rule (b) candidates):")
for r in sorted(rows, key=lambda r: r[7]):
    if not r[1]:
        print(f"  {r[0]:13s} tm={r[1]} role={r[2][:14]:14s} class={r[3][:26]:26s} TCDB={r[4]:9s}({r[5]}) ConTP={r[6]:9s} d={r[7]:.3f} | {r[8]}")
