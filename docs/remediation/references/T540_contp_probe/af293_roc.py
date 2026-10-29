"""T540 probe: ConTP TC-head distance of the Af293 transport-role genes against enzymes/TFs, by cut-off.
usage: af293_roc.py <results tree with bgc_annotate/exports> <contp_scores.py output>  (root env python)"""
import csv, sys, numpy as np
csv.field_size_limit(10**9)
T = sys.argv[1]; sc = {}
for r in csv.DictReader(open(sys.argv[2]), delimiter="\t"):
    key, tags = r["name"].split("|", 1)
    for t in tags.split(","): sc[t] = float(r["tc_top1_dist"])
genes = {r["locus_tag"]: r for r in csv.DictReader(open(f"{T}/bgc_annotate/exports/fungi_bgc_annotated_genes.tsv"), delimiter="\t")}
def tm(g):
    try: return int(float(g["tm_count"]))
    except Exception: return 0
pos = np.array([sc[t] for t, g in genes.items() if g["role"] == "transport" and t in sc])
enz = [t for t, g in genes.items() if t in sc and g["role"] in ("scaffold_biosynthesis","regulation","tailoring","other_enzymatic","housekeeping_likely","precursor_biosynthesis")]
neg = np.array([sc[t] for t in enz]); negtm = np.array([sc[t] for t in enz if tm(genes[t]) >= 1])
print(f"Af293: transport-role n={len(pos)}, enzyme/TF n={len(neg)}, of which TM>=1 n={len(negtm)}")
print("cut-off  TPR(transport)  FPR(all enzymes/TFs)  FPR(with TM)")
for c in (0.30, 0.40, 0.45, 0.50, 0.55, 0.60, 0.65, 0.70, 0.75, 0.80):
    print(f"  {c:.2f}    {np.mean(pos<=c):.3f}           {np.mean(neg<=c):.3f}                 {np.mean(negtm<=c):.3f}")
