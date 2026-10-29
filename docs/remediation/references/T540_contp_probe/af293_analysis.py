"""T540 probe: AUROC of the substrate and TC heads, TC family agreement with TCDB, and the 8 genes T522 withheld.
usage: af293_analysis.py <results tree> <contp_scores.py output>  (root env python)"""
import csv, sys, collections, numpy as np
csv.field_size_limit(10**9)
T = sys.argv[1]  # tree
scores = {}
for r in csv.DictReader(open(sys.argv[2]), delimiter="\t"):
    key, tags = r["name"].split("|")
    for t in tags.split(","):
        scores[t] = r
genes = {r["locus_tag"]: r for r in csv.DictReader(open(f"{T}/bgc_annotate/exports/fungi_bgc_annotated_genes.tsv"), delimiter="\t")}
tcdb = collections.defaultdict(list)
for r in csv.DictReader(open(f"{T}/bgc_annotate/evidence/tcdb.tsv"), delimiter="\t"):
    if r["feature_type"] == "transporter_tc":
        tcdb[r["locus_tag"]].append((r["feature_id"], r["level_hint"], float(r["identity"] or 0), float(r["q_coverage"] or 0), float(r["t_coverage"] or 0)))
withheld = [t for t, g in genes.items() if "transport_role_withheld" in g["flags"]]
print("genes", len(genes), "scored genes", len(scores), "withheld flag", len(withheld))
def auroc(pos, neg):
    pos, neg = np.asarray(pos), np.asarray(neg)
    allv = np.concatenate([pos, neg]); ranks = allv.argsort().argsort() + 1
    # average ranks for ties
    order = allv.argsort(); sv = allv[order]; r = np.empty(len(allv)); i = 0
    while i < len(sv):
        j = i
        while j + 1 < len(sv) and sv[j + 1] == sv[i]: j += 1
        r[order[i:j + 1]] = (i + j) / 2 + 1; i = j + 1
    u = r[:len(pos)].sum() - len(pos) * (len(pos) + 1) / 2
    return u / (len(pos) * len(neg))
def tmn(g):
    try: return int(float(g["tm_count"]))
    except Exception: return None
pos = [t for t, g in genes.items() if g["role"] == "transport" and t in scores]
transport_class = {"mfs_transporter", "abc_transporter", "secondary_transporter", "tcdb_transport_system", "tcdb_putative_transport_system"}
neg_all = [t for t, g in genes.items() if t in scores and g["role"] in ("scaffold_biosynthesis", "regulation", "tailoring", "other_enzymatic", "housekeeping_likely", "precursor_biosynthesis")]
neg_tm = [t for t in neg_all if (tmn(genes[t]) or 0) >= 1]
neg_notm = [t for t in neg_all if (tmn(genes[t]) or 0) == 0]
unk = [t for t, g in genes.items() if t in scores and g["role"] in ("unknown_conserved", "unknown")]
print("positives (role transport = TCDB + TM):", len(pos), "| negatives enzymes/TFs:", len(neg_all), "of which with TM:", len(neg_tm), "no TM:", len(neg_notm), "| unknown:", len(unk))
def col(ts, k): return [float(scores[t][k]) for t in ts]
for k, sign in (("sub_top1_prob", 1), ("sub_min_dist", -1), ("tc_top1_dist", -1)):
    print(f"\n{k}  (higher score = more transporter-like: sign {sign})")
    for nm, grp in (("neg_all", neg_all), ("neg_with_TM", neg_tm), ("neg_noTM", neg_notm)):
        a = auroc([sign * v for v in col(pos, k)], [sign * v for v in col(grp, k)])
        print(f"  AUROC transport vs {nm:12s}: {a:.3f}")
    for nm, grp in (("transport", pos), ("neg_all", neg_all), ("neg_TM", neg_tm), ("unknown", unk)):
        v = np.array(col(grp, k)); print(f"   {nm:10s} n={len(v):4d} p5={np.percentile(v,5):.4f} p25={np.percentile(v,25):.4f} med={np.median(v):.4f} p75={np.percentile(v,75):.4f} p95={np.percentile(v,95):.4f}")
# ConTP's own multi-label decision: how many genes get a label? (all by construction)
print("\ngenes with >=1 substrate label at 0.034:", sum(1 for t in scores if int(scores[t]["n_labels_034"]) >= 1), "of", len(scores))
# TC-family concordance of ConTP vs TCDB's DIAMOND family on the transport genes
agree = tot = agree3 = 0
mism = []
for t in pos:
    rows = [x for x in tcdb.get(t, []) if x[0].count(".") >= 2]
    if not rows: continue
    fam = rows[0][0]; fam3 = ".".join(fam.split(".")[:3]); c = scores[t]["tc_top1"]
    tot += 1; agree3 += c.startswith(fam3) ; agree += (".".join(c.split(".")[:2]) == ".".join(fam.split(".")[:2]))
    if not c.startswith(fam3): mism.append((t, fam, c, scores[t]["tc_top1_dist"]))
print(f"\nConTP TC top-1 vs TCDB family on the {tot} transport genes: same TC subclass.family(2 levels) {agree}/{tot}, same family(3 levels) {agree3}/{tot}")
print("  3-level mismatches (first 12):", mism[:12])
print("\nthe 8 withheld genes:")
for t in ["AFUA_3G02610","AFUA_3G15300","AFUA_4G00260","AFUA_4G01480","AFUA_5G10140","AFUA_7G00220","AFUA_8G00140","AFUA_6G00440"]:
    s = scores.get(t); g = genes[t]
    print(f"  {t} class={g['protein_class']} tm={g['tm_count']} tcdb={tcdb.get(t, [])[:1]} | ConTP TC1={s and s['tc_top1']} d={s and s['tc_top1_dist']} sub={s and s['labels_034']} p1={s and s['sub_top1_prob']}")
