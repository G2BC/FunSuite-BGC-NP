"""T540 probe: the genes with a membrane segment that ConTP would pass at each distance cut-off.
usage: af293_rule_preview.py <results tree> <contp_scores.py output>  (root env python)"""
import csv, sys, collections
csv.field_size_limit(10**9)
T = sys.argv[1]; sc = {}
for r in csv.DictReader(open(sys.argv[2]), delimiter="\t"):
    key, tags = r["name"].split("|", 1)
    for t in tags.split(","): sc[t] = r
genes = {r["locus_tag"]: r for r in csv.DictReader(open(f"{T}/bgc_annotate/exports/fungi_bgc_annotated_genes.tsv"), delimiter="\t")}
def tm(g):
    try: return int(float(g["tm_count"]))
    except Exception: return None
tcdb_rows = collections.defaultdict(list)
for r in csv.DictReader(open(f"{T}/bgc_annotate/evidence/tcdb.tsv"), delimiter="\t"):
    if r["feature_type"] == "transporter_tc": tcdb_rows[r["locus_tag"]].append(r["feature_id"])
ROLE_T = [t for t, g in genes.items() if g["role"] == "transport"]
print("transport-role genes", len(ROLE_T), " scored", sum(1 for t in ROLE_T if t in sc))
tmpos = [t for t, g in genes.items() if (tm(g) or 0) >= 1]
print("genes with TM>=1:", len(tmpos), " scored:", sum(1 for t in tmpos if t in sc), " not scored (len>1022):", [t for t in tmpos if t not in sc][:12])
nontr = [t for t in tmpos if genes[t]["role"] != "transport" and t in sc]
print("TM>=1 genes whose role is not transport:", len(nontr))
for cut in (0.30, 0.40, 0.50, 0.60, 0.70, 0.80):
    hit = [t for t in nontr if float(sc[t]["tc_top1_dist"]) <= cut]
    print(f"\ncut-off {cut}: {len(hit)} of {len(nontr)} TM>=1 non-transport genes pass")
    if cut in (0.50, 0.60, 0.75):
        for t in sorted(hit, key=lambda t: float(sc[t]["tc_top1_dist"])):
            g = genes[t]
            print(f"   {t:14s} d={sc[t]['tc_top1_dist']} ConTP={sc[t]['tc_top1']:9s} tm={g['tm_count']:>2s} class={g['protein_class'][:28]:28s} role={g['role'][:14]:14s} tcdb={tcdb_rows.get(t, [])[:2]} | {g['product'][:40]}")
print("\nrole=transport genes ConTP distances > 0.5:")
for t in ROLE_T:
    if t in sc and float(sc[t]["tc_top1_dist"]) > 0.5: print("  ", t, sc[t]["tc_top1_dist"], sc[t]["tc_top1"], genes[t]["protein_class"], tcdb_rows[t][:2])
