"""Build ``web/src/tests/knownCluster.records.json`` from a real *A. fumigatus* Af293 consolidation (T503).

    python build_web_records.py <results/GCF_000002655.1 consolidated with the T503 code, the T443 part (c) split ON> <out dir>

The records of a few BGCs as the consolidation wrote them (``mibig_top_hit``, ``funbgcs_similar_bgc``), the hit of a report written before T479
(the same hit minus the keys ``consolidation.mibig_label`` adds) and a hit the rule could not assess (the real ``annotate_hit`` run without a
core extent). Nothing is typed by hand; ``web/src/tests/knownCluster.test.mjs`` reads the result.
"""
import json, sys
from pathlib import Path
from funsuite_bgc_np.consolidation.mibig_label import METRIC_KEYS, LABEL_KEYS, LabelRule, annotate_hit

tree = Path(sys.argv[1]) / "consolidated" / "fungi_bgc_consolidated.json"
report = json.loads(tree.read_text())
by_id = {b["consolidated_id"]: b for b in report["bgcs"]}
pick = lambda i: {"consolidated_id": i, "mibig_top_hit": by_id[i].get("mibig_top_hit"), "funbgcs_similar_bgc": by_id[i].get("funbgcs_similar_bgc")}
out = {
    "source": "Af293 (GCF_000002655.1) consolidated with the T443 part (c) split on: funsuite consolidate --only antismash,fbgm,funbgcex,icsbgc,starfish --skip-bigscape --skip-corefinder",
    "mibig_blast": report["metadata"]["mibig_blast"],
    "curated": pick("BGC_045_NC_007199.1"),            # fumiquinazoline A: 5 of 5 reference genes, 5 of 5 genes of the core extent (5 of 27 of the envelope)
    "curated_core_only": pick("BGC_002b_NC_007194.1"),   # nidulanin A: 3 of 8 core genes (3 of 11 of the part)
    "borderline": pick("BGC_053_NC_007201.1"),          # asperipin 2a, a RiPP: 2 of 4 reference genes, the core rule exempt
    "weak_small_reference": pick("BGC_044b_NC_007199.1"),  # sesterfisherol: a reference of 2 genes at "100 %"
    "weak_below_floor": pick("BGC_050a_NC_007201.1"),   # notoamide A: 4 of 18 reference genes
    "weak_three_checks": pick("BGC_030_NC_007198.1"),   # chrysoxanthone: no core gene, too little coverage, below the floor
    "no_hit": next(pick(b["consolidated_id"]) for b in report["bgcs"] if not b.get("mibig_top_hit") and not b.get("funbgcs_similar_bgc")),
}
entry = next((b["funbgcs_similar_bgc"] for b in report["bgcs"] if b.get("funbgcs_similar_bgc")), None)
# no BGC of the genome has a FunBGCs entry and no MIBiG hit: the no-hit BGC with a real entry of another BGC (FunBGCeX's own record), to test the reader
out["funbgcs_only"] = {**out["no_hit"], "funbgcs_similar_bgc": entry, "composed": "the no_hit BGC with the FunBGCs entry of another BGC of the genome"}
hit = by_id["BGC_045_NC_007199.1"]["mibig_top_hit"]
derived = set(METRIC_KEYS) | set(LABEL_KEYS) | {"label_detail", "derived_by"}
out["before_t479"] = {"consolidated_id": "BGC_045_NC_007199.1", "mibig_top_hit": {k: v for k, v in hit.items() if k not in derived and k != "ref_genes_total"}, "funbgcs_similar_bgc": None}
bgc = by_id["BGC_045_NC_007199.1"]
genes = {g["locus_tag"] for g in bgc["genes"]}
raw = out["before_t479"]["mibig_top_hit"] | {"ref_genes_total": hit["ref_genes_total"]}
unassessed = annotate_hit(raw, bgc_genes=genes, core_genes=set(), core_extent_genes=None, rule=LabelRule.from_defaults())  # a BGC whose report records no core extent
out["not_assessable"] = {"consolidated_id": "BGC_045_NC_007199.1", "mibig_top_hit": unassessed, "funbgcs_similar_bgc": None}
(Path(sys.argv[2]) / "knownCluster.records.json").write_text(json.dumps(out, indent=1, sort_keys=True) + "\n")
print({k: (v["mibig_top_hit"] or {}).get("label_eligible") if isinstance(v, dict) and "mibig_top_hit" in v else None for k, v in out.items()})
