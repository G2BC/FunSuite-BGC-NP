"""T540 probe: distance distributions of 150 name-matched Swiss-Prot Fungi transporters and 150 non-transporters (noisy sets).
usage: swissprot_analysis.py <contp_scores.py output>  (root env python)"""
import csv, numpy as np, sys
rows = list(csv.DictReader(open(sys.argv[1]), delimiter="\t"))
pos = np.array([float(r["tc_top1_dist"]) for r in rows if "|POS|" in r["name"]])
neg = np.array([float(r["tc_top1_dist"]) for r in rows if "|NEG|" in r["name"]])
print("Swiss-Prot Fungi probe: positives", len(pos), "negatives", len(neg))
def auroc(p, n):
    return float(np.mean([(1.0 if a < b else 0.5 if a == b else 0.0) for a in p for b in n]))
print("AUROC (smaller distance = transporter):", round(auroc(pos, neg), 3))
for nm, v in (("SP transporters", pos), ("SP non-transporters", neg)):
    print(f"  {nm:20s} p5={np.percentile(v,5):.3f} p25={np.percentile(v,25):.3f} med={np.median(v):.3f} p75={np.percentile(v,75):.3f} p95={np.percentile(v,95):.3f}")
print("cut-off  TPR(SP pos)  FPR(SP neg)")
for c in (0.30, 0.40, 0.45, 0.50, 0.55, 0.60, 0.65, 0.70, 0.75, 0.80):
    print(f"  {c:.2f}    {np.mean(pos<=c):.3f}        {np.mean(neg<=c):.3f}")
for q in (1, 2.5, 5, 10):
    print(f"  distance at the {q}th percentile of the SP non-transporters: {np.percentile(neg, q):.3f}")
