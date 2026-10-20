"""Trim a real antiSMASH 8.0.4 13-toggle JSON to the fixture of ``test_annotation_antismash_harvest.py`` (T267).

    python -I trim_antismash_json.py <antismash output>/NC_007199.1.json NC_007199.1.json

Every value kept is the one antiSMASH wrote; what is dropped is listed in the README beside this file. The genes kept
(``KEEP``) cover every module that emits something for A. fumigatus chromosome 6; ``OUTSIDE`` are two genes that no
test BGC holds, so their genome-wide (``--fullhmmer``) hits are counted and not ingested.
"""

from __future__ import annotations

import json
import sys

KEEP = {
    "AFUA_6G00260",  # region 1: Pfam (clusterhmmer + fullhmmer) and Pfam2GO
    "AFUA_6G00290",  # region 1: smCOG with its tree, an nrps_pks_domains Aminotran domain
    "AFUA_6G00440",  # region 1: TIGRFAM
    "AFUA_6G00460",  # region 1: terpene core gene (TS_Pyr4), terpene domain, CASSIS anchor
    "AFUA_6G03470",  # region 2: Resfams (resist)
    "AFUA_6G08460",  # region 3: p450 active-site check on a fullhmmer domain
    "AFUA_6G09610",  # region 4: NRPS core, A domain (consensus Trp), E domain, module
    "AFUA_6G09770",  # region 4: terpene PT_FPPS_like domain and the GFPP product
    "AFUA_6G13930",  # region 6: PKS core, KS/AT/DH/KR, AT and KR predictions, active-site checks
    "AFUA_6G13950",  # region 6: terpene TS_Pyr4 C15 polyketide subtype
}
OUTSIDE = {"AFUA_6G00100", "AFUA_6G00110"}
REGIONS = {1, 4, 6}
PROTOCLUSTERS = {1, 4, 5, 7, 8}
TOP = 2  # ranked references kept per region and search


def main(source: str, target: str) -> None:
    data = json.load(open(source, encoding="utf-8"))
    record = data["records"][0]
    genes = KEEP | OUTSIDE
    domain_ids: set[str] = set()
    features = []
    for feature in record["features"]:
        kind, q = feature["type"], feature["qualifiers"]
        tags = set(q.get("locus_tag", [])) | set(q.get("locus_tags", []))
        if kind == "CDS" and tags & genes:
            features.append(feature)
        elif kind in ("aSDomain", "PFAM_domain", "CDS_motif") and tags & KEEP:
            q.pop("translation", None)
            domain_ids.update(q.get("domain_id", []))
            features.append(feature)
        elif kind == "aSModule" and tags & KEEP:
            features.append(feature)
        elif kind in ("protocluster", "proto_core") and int(q["protocluster_number"][0]) in PROTOCLUSTERS:
            features.append(feature)
        elif kind in ("region", "source", "cand_cluster"):
            features.append(feature)
        elif kind in ("gene", "mRNA") and "AFUA_6G00460" in tags:
            features.append(feature)
        elif kind == "subregion" and q.get("label", [""])[0] in KEEP:
            features.append(feature)
        elif kind == "promoter" and "AFUA_6G00460" in tags:
            q["seq"] = [q["seq"][0][:60]]
            features.append(feature)
    modules = record["modules"]
    hd = modules["antismash.detection.hmm_detection"]["rule_results"]
    hd["cds_by_protocluster"] = [
        [pc, [r for r in results if r["cds_name"] in KEEP]]
        for pc, results in hd["cds_by_protocluster"]
        if int(pc["qualifiers"]["protocluster_number"][0]) in PROTOCLUSTERS
    ]
    npd = modules["antismash.detection.nrps_pks_domains"]
    npd["cds_results"] = {k: v for k, v in npd["cds_results"].items() if k in KEEP}
    nps = modules["antismash.modules.nrps_pks"]
    for key in ("domain_predictions", "consensus", "consensus_transat"):
        nps[key] = {k: v for k, v in nps[key].items() if k in domain_ids}
    nps["region_predictions"] = {k: v for k, v in nps["region_predictions"].items() if int(k) in REGIONS}
    for tool in modules["antismash.detection.genefunctions"]["tools"].values():
        for key in ("best_hits", "function_mapping", "group_mapping", "subfunction_mapping"):
            tool[key] = {k: v for k, v in tool[key].items() if k in KEEP}
    trees = modules["antismash.modules.smcog_trees"]["trees"]
    modules["antismash.modules.smcog_trees"]["trees"] = {k: v for k, v in trees.items() if k in KEEP}
    accessions = set()
    for key in ("antismash.detection.cluster_hmmer", "antismash.detection.full_hmmer", "antismash.detection.tigrfam"):
        hits = [h for h in modules[key]["hits"] if h["locus_tag"] in genes]
        for hit in hits:
            hit.pop("translation", None)
            accessions.add(hit["identifier"].split(".")[0])
        modules[key]["hits"] = hits
    pfam2go = modules["antismash.modules.pfam2go"]
    pfam2go["pfams"] = {k: v for k, v in pfam2go["pfams"].items() if k in accessions}
    asf = modules["antismash.modules.active_site_finder"]
    asf["pairings"] = [p for p in asf["pairings"] if p[0] in domain_ids]
    terpene = modules["antismash.modules.terpene"]["protocluster_predictions"]
    for value in terpene.values():
        value["cds_predictions"] = {k: v for k, v in value["cds_predictions"].items() if k in KEEP}
    tfbs = modules["antismash.modules.tfbs_finder"]
    tfbs["hits_by_region"] = {k: v[:3] for k, v in tfbs["hits_by_region"].items() if int(k) in REGIONS}
    cassis = modules["antismash.detection.cassis"]
    cassis["subregions"] = [s for s in cassis["subregions"] if s["qualifiers"]["label"][0] in KEEP]
    cassis["promoters"] = [dict(p, seq=p["seq"][:60]) for p in cassis["promoters"] if p["gene"] == "AFUA_6G00460"]
    cb = modules["antismash.modules.clusterblast"]
    for search in ("general", "subcluster", "knowncluster"):
        cb[search]["results"] = [
            dict(r, ranking=r["ranking"][:TOP]) for r in cb[search]["results"] if r["region_number"] in REGIONS
        ]
        cb[search]["proteins"] = []
    if "mibig_entries" in cb["knowncluster"]:
        cb["knowncluster"]["mibig_entries"] = {}
    for db in modules["antismash.modules.cluster_compare"]["db_results"].values():
        db["by_region"] = {k: v for k, v in db["by_region"].items() if int(k) in REGIONS}
        for modes in db["by_region"].values():
            for mode in modes.values():
                top = sorted(mode["scores_by_region"], key=lambda ref: -mode["scores_by_region"][ref])[:TOP]
                mode["scores_by_region"] = {ref: mode["scores_by_region"][ref] for ref in top}
                mode["reference_regions"] = {ref: mode["reference_regions"][ref] for ref in top if ref in mode["reference_regions"]}
                mode["hits"] = {ref: mode["hits"][ref] for ref in top if ref in mode["hits"]}
                details = mode.get("details")
                if isinstance(details, dict) and isinstance(details.get("details"), list):
                    details["details"] = [d for d in details["details"] if d.get("ref_id") in top]
                elif isinstance(details, dict) and isinstance(details.get("details"), dict):
                    details["details"] = {}
    for module in ("antismash.modules.lanthipeptides", "antismash.modules.lassopeptides", "antismash.modules.sactipeptides", "antismash.modules.thiopeptides"):
        for key in ("comparippson", "comparippson_results"):
            if isinstance(modules[module].get(key), dict):
                for db in modules[module][key].get("db_results", []):
                    db["database"] = {"name": db["database"].get("name"), "version": db["database"].get("version")}
    out = {
        "version": data["version"],
        "schema": data["schema"],
        "taxon": data["taxon"],
        "input_file": data["input_file"],
        "records": [
            {
                "id": record["id"],
                "name": record["name"],
                "description": record["description"],
                "gc_content": record["gc_content"],
                "areas": record["areas"],
                "features": features,
                "modules": modules,
            }
        ],
    }
    with open(target, "w", encoding="utf-8") as handle:
        json.dump(out, handle, separators=(",", ":"))


if __name__ == "__main__":
    main(*sys.argv[1:3])
