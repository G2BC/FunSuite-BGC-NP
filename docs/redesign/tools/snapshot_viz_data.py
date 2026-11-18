"""Snapshot of the extra real records that the sectioned dashboards plot (pages f1 to f4).

Reads a running FunSuite server, as the web app does (GET /api/results?sample=<key>), and writes
docs/redesign/mockups/data/viz_<tag>.json beside the dash_<tag>.json of snapshot_dashboard_data.py: per gene the
annotation fields the charts read, the annotators' tool runs, per cluster the extents, the tool predictions, the curated
record, the cores, the A domains, the hints, the compounds with their drawings, classes, ADMET-AI and Deep-PK answers; and,
where the run records them, each gene's virulence and self-resistance blocks and the run's own counts of both.
Nothing is invented and nothing is derived: fields are copied, long recorded sentences are left out.

Usage: python3 docs/redesign/tools/snapshot_viz_data.py [server base URL] [tags, comma separated]      (default http://127.0.0.1:8791, every sample)
"""
import json
import sys
import urllib.parse
import urllib.request
from pathlib import Path

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8791"
OUT = Path(__file__).resolve().parents[1] / "mockups" / "data"
FOLDER = "ab5f1d891200"
ONLY = set(sys.argv[2].split(",")) if len(sys.argv) > 2 else None
VIRULENCE_FIELDS = ("association_level", "independent_supports", "predicted_virulence_role", "reference_phenotype", "effector_candidate", "host_track", "conflicts_with_tested_negative")
RESISTANCE_FIELDS = ("candidate", "busco_model", "copies_total", "copies_outside_bgc", "in_core_extent", "nearest_boundary_distance", "target_family", "target_panel_status", "not_assessable_reason")
SAMPLES = {"genome": "Redulis_v2.2.1_nuclear_v6_final", "genome_fusarium": "GCA_012959155.1", "starship_example": f"{FOLDER}/SSB002279.1", "starship_typical": f"{FOLDER}/SSB000683.1"}


def get(key):
    with urllib.request.urlopen(BASE + "/api/results?sample=" + urllib.parse.quote(key, safe=""), timeout=300) as response:
        return json.loads(response.read())


def gene(g, cluster_id):
    a = g.get("annotation") or {}
    support = g.get("detector_support") or {}
    return {
        "locus_tag": g.get("locus_tag"), "cluster": cluster_id, "start": g.get("start"), "end": g.get("end"), "strand": g.get("strand"),
        "tm_count": a.get("tm_count"), "integrity": a.get("integrity"), "ec": a.get("ec") or [],
        "ec_families": sorted({f for v in a.get("ec_votes") or [] if v.get("status") == "accepted" for f in v.get("families") or []}),
        "flags": [f.get("flag") for f in a.get("flags") or []], "conflicts": len(a.get("conflicts") or []), "evidence_rows": len(a.get("evidence_ids") or []),
        "level_independent": a.get("level_independent"), "secretion": a.get("secretion_class"), "localization": a.get("localization_top"),
        "protein_class": a.get("protein_class"), "subclass": a.get("subclass"), "role": a.get("role"), "level": a.get("level"), "product": a.get("product"), "product_source": a.get("product_source"),
        "virulence": (a.get("virulence") or {}).get("association"), "virulence_kinds": (a.get("virulence") or {}).get("evidence_kinds") or [],
        "virulence_block": {k: a["virulence"].get(k) for k in VIRULENCE_FIELDS} if a.get("virulence") else None,
        "self_resistance": {k: a["self_resistance"].get(k) for k in RESISTANCE_FIELDS} if a.get("self_resistance") else None,
        "gpi_proxy": a.get("gpi_proxy"),
        "in_core": support.get("in_core"), "detector_types": support.get("tier_types") or [], "corefinder": (g.get("annotations") or {}).get("corefinder_function"),
        "domains": sorted({d.get("domain") for d in g.get("domains") or [] if d.get("domain")}),
    }


def source_record(r):
    taxon, col = r.get("taxon") or {}, r.get("collinearity") or {}
    return {"source": r.get("source"), "accession": r.get("accession"), "entry_label": r.get("entry_label"), "label": r.get("label"), "decides": r.get("decides"),
            "reference_genes": r.get("reference_genes"), "reference_genes_matched": r.get("reference_genes_matched"), "reference_coverage": r.get("reference_coverage"),
            "mean_identity": r.get("mean_identity"), "taxon_relation": taxon.get("relation_name"), "taxon_name": taxon.get("name"),
            "kendall_tau_abs": col.get("kendall_tau_abs"), "pairs": col.get("pairs"), "collinear_blocks": col.get("collinear_blocks"),
            "query_genes_paired": r.get("query_genes_paired") or [], "missing_genes": len(r.get("missing_genes") or [])}


def compound_class(c):
    cf = ((c.get("metadata") or {}).get("classyfire")) or {}
    return {"key": c.get("key"), "name": c.get("name"),
            "npclassifier": [c.get("npclassifier_pathway"), c.get("npclassifier_superclass"), c.get("npclassifier_class")],
            "classyfire": [c.get("classyfire_kingdom"), c.get("classyfire_superclass"), c.get("classyfire_class"), c.get("classyfire_subclass")],
            "molecular_framework": cf.get("molecular_framework"), "substituents": cf.get("substituents") or [],
            "alternative_parents": [p.get("name") for p in cf.get("alternative_parents") or []], "matched_on": cf.get("matched_on")}


def compound_profile(c):
    ai = ((c.get("metadata") or {}).get("admet_ai")) or {}
    deeppk = c.get("deeppk") or {}
    return {"key": c.get("key"), "name": c.get("name"),
            "physchem": {k: c.get(k) for k in ("molecular_weight", "logp", "tpsa", "hbd", "hba", "qed", "lipinski_violations")},
            "admet_ai": {"method": ai.get("method"), "physchem": ai.get("physchem") or {}, "admet": ai.get("admet") or {}, "drugbank_percentiles": ai.get("drugbank_percentiles") or {}},
            "deeppk": {"method": deeppk.get("method"), "endpoints": [{k: e.get(k) for k in ("category", "name", "task", "prediction", "probability")} for e in deeppk.get("endpoints") or []]},
            "curated_bioactivities": c.get("curated_bioactivities") or []}


def predicted_structure(sp, bio):
    """The predicted structure of a cluster, when it is the structure of record: the SMILES, RAIChU's own drawing, the monomers, the scope."""
    if not sp.get("predicted_structure_smiles") or (sp.get("structure_of_record") or {}).get("basis") != "predicted":
        return None
    completeness = sp.get("structure_completeness") or {}
    search = sp.get("alternatives_search") or {}
    return {"smiles": sp["predicted_structure_smiles"], "svg_content": sp.get("raichu_product_svg_content"), "method": sp.get("method"),
            "monomers": [m.get("name") if isinstance(m, dict) else m for m in sp.get("predicted_monomer_sequence") or []],
            "scope": sp.get("structure_scope"), "wildcard_status": completeness.get("wildcard_status"), "wildcard_atoms": completeness.get("wildcard_atoms"),
            "cyclic_forms": len(sp.get("predicted_structure_cyclic_smiles") or []), "bgc_map_match_score": sp.get("bgc_map_match_score"),
            "alternatives": len(sp.get("structure_alternatives") or []), "combinations": search.get("combinations"), "mass": bio.get("molecular_weight")}


def predicted_class(b, cc):
    """The classes of the predicted structure: NP-Classifier's and ClassyFire's answers recorded on the cluster itself."""
    if not cc.get("predicted_structure_smiles") or cc.get("curated_compounds"):
        return None
    cf = ((cc.get("metadata") or {}).get("classyfire")) or {}
    return {"key": b.get("consolidated_id"), "name": None, "predicted": True,
            "npclassifier": [cc.get("npclassifier_pathway"), cc.get("npclassifier_superclass"), cc.get("npclassifier_class")],
            "classyfire": [cc.get("classyfire_kingdom"), cc.get("classyfire_superclass"), cc.get("classyfire_class"), cc.get("classyfire_subclass")],
            "molecular_framework": cf.get("molecular_framework"), "substituents": cf.get("substituents") or [],
            "alternative_parents": [p.get("name") for p in cf.get("alternative_parents") or []], "matched_on": cf.get("matched_on"),
            "classyfire_error": (cc.get("metadata") or {}).get("classyfire_error")}


def predicted_profile(b, bio):
    """The properties predicted for the predicted structure, recorded on the cluster itself (None where a scorer was withheld)."""
    if not bio.get("predicted_structure_smiles") or bio.get("curated_compounds") or bio.get("molecular_weight") is None:
        return None
    out = compound_profile(bio)
    out.update(key=b.get("consolidated_id"), name=None, predicted=True)
    return out


def cluster(b):
    a = b.get("annotation") or {}
    sp = b.get("structure_prediction") or {}
    cc = b.get("chemical_classification") or {}
    bio = b.get("bioactivity_properties") or {}
    best = (a.get("curated_match") or {}).get("best") or {}
    core, envelope = b.get("core") or {}, b.get("envelope") or {}
    return {
        "id": b.get("consolidated_id"), "class": b.get("consensus_class"), "scaffold": b.get("scaffold"), "whole_sequence": bool(b.get("whole_sequence")),
        "envelope": {k: envelope.get(k) for k in ("start", "end", "gene_count", "contig_edge")},
        "core": {k: core.get(k) for k in ("status", "start", "end", "gene_count")},
        "predictions": [{"tool": p.get("tool_name"), "raw_class": p.get("raw_class"), "start": p.get("start"), "end": p.get("end"), "score": p.get("score")} for p in b.get("tool_predictions") or []],
        "annotation": {"tailoring_profile": a.get("tailoring_profile") or {}, "tf_families": a.get("tf_families") or [], "tc_families": a.get("tc_families") or [],
                       "unknown_fraction": a.get("unknown_fraction"), "integrity_fraction": a.get("integrity_fraction"),
                       "label": (a.get("curated_match") or {}).get("label"), "records": [source_record(r) for r in best.get("source_records") or []]},
        "structure": {
            "route": sp.get("structure_route"), "basis": (sp.get("structure_of_record") or {}).get("basis"), "smiles": bool(sp.get("predicted_structure_smiles")),
            "cores": [{"locus_tag": c.get("locus_tag"), "canonical_class": c.get("canonical_class"), "route": c.get("structure_route"), "ks_subtype": c.get("ks_subtype"),
                       "integrity": (c.get("integrity") or {}).get("flag"), "modules_antismash": (c.get("module_counts") or {}).get("antismash"),
                       "labels": [f'{s.get("tool")}: {s.get("label")}' for s in c.get("source_labels") or []],
                       "domains": [{"name": d.get("name"), "subtype": d.get("subtype")} for d in c.get("domain_architecture") or []]} for c in sp.get("cores") or []],
            "a_domains": [{"locus_tag": d.get("locus_tag"), "domain_id": d.get("domain_id"), "substrate": d.get("predicted_substrate"), "tool": d.get("tool"),
                           "calls": [{"tool": p.get("tool"), "substrate": p.get("substrate"), "score": p.get("score"), "score_type": p.get("score_type")} for p in d.get("predictor_calls") or []]}
                          for d in sp.get("a_domains") or []],
            "hints": [{"smiles": h.get("smiles"), "polymer": h.get("polymer"), "wildcards": (h.get("structure_completeness") or {}).get("wildcard_atoms"),
                       "svg_content": h.get("svg_content"), "svg_method": h.get("svg_method")} for h in sp.get("hint_smiles") or []],
            "analog_hits": [{k: h.get(k) for k in ("source", "accession", "name", "similarity", "similarity_basis")} for h in sp.get("analog_hit") or []],
            "curated": [{k: c.get(k) for k in ("key", "name", "formula", "mass", "smiles", "structure_source", "svg_content", "svg_method")} for c in sp.get("curated_structures") or []],
            "predicted": predicted_structure(sp, bio),
        },
        "resistance": ({"status": (a.get("resistance_candidates") or {}).get("status"), "candidates": [c.get("locus_tag") for c in (a.get("resistance_candidates") or {}).get("candidates") or []]}
                       if a.get("resistance_candidates") else None),
        "nearest_captain": ({k: ((b.get("mobilome") or {}).get("nearest_captain") or {}).get(k) for k in ("captain_family", "distance_bp")} if (b.get("mobilome") or {}).get("nearest_captain") else None),
        "reference_family": [{k: r.get(k) for k in ("accession", "family_id", "distance")} for r in (b.get("reference_family") or {}).get("references") or []],
        "classification": {"rule_based_class": cc.get("funsuite_rule_based_class"), "mibig_chemical_class": cc.get("mibig_chemical_class"), "kcb_cluster_type": cc.get("kcb_cluster_type"),
                           "npclassifier": [cc.get("npclassifier_pathway"), cc.get("npclassifier_superclass"), cc.get("npclassifier_class")],
                           "chamois": [{"name": k.get("name"), "probability": k.get("probability")} for k in (cc.get("chamois") or {}).get("classes") or []],
                           "chamois_ran": bool(cc.get("chamois")), "compounds": [compound_class(c) for c in cc.get("curated_compounds") or []], "predicted": predicted_class(b, cc)},
        "bioactivity": {"compounds": [compound_profile(c) for c in bio.get("curated_compounds") or []], "predicted": predicted_profile(b, bio)},
    }


def reconciliation(r):
    """What the run recorded of the virulence axis and of the resistance track as a whole: the counts and the state of each release gate."""
    vir, res = r.get("virulence"), r.get("resistance")
    return {
        "virulence": ({"status": vir.get("status"), "host_context": vir.get("host_context"), "by_association": vir.get("by_association"), "by_evidence_kind": vir.get("by_evidence_kind"),
                       "effector_candidates": vir.get("effector_candidates"), "release_gate_open": (vir.get("release_gate") or {}).get("open")} if vir else None),
        "resistance": ({"status": res.get("status"), "bgcs_with_block": res.get("bgcs_with_block"), "bgcs_with_candidates": res.get("bgcs_with_candidates"), "candidate_genes": res.get("candidate_genes"),
                        "colocated_genes": res.get("colocated_genes"), "candidates_by_target_panel_status": res.get("candidates_by_target_panel_status"),
                        "release_gate_state": (res.get("release_gate") or {}).get("state"), "release_gate_awaiting": (res.get("release_gate") or {}).get("awaiting")} if res else None),
    }


def main():
    for tag, key in SAMPLES.items():
        if ONLY is not None and tag not in ONLY:
            continue
        report = get(key)
        metadata = report.get("metadata") or {}
        gp = metadata.get("gene_prediction") or {}
        genes = [gene(g, b.get("consolidated_id")) for b in report.get("bgcs") or [] if not b.get("whole_sequence") for g in b.get("genes") or []]
        seen = {g["locus_tag"] for g in genes}
        for b in report.get("bgcs") or []:   # the genes of a whole-sequence BGC belong to no detected cluster
            genes += [gene(g, None) for g in b.get("genes") or [] if b.get("whole_sequence") and g.get("locus_tag") not in seen]
        genes += [gene(g, None) for g in report.get("genes_outside_bgcs") or [] if g.get("locus_tag") not in seen]
        genes.sort(key=lambda g: (g["cluster"] or "~", g["start"] or 0) if tag == "genome" else (g["start"] or 0))
        out = {
            "tag": tag, "sample": key,
            "annotators": [{k: t.get(k) for k in ("annotator", "tool", "status", "tool_version", "keys_searched", "keys_with_rows")} for t in (metadata.get("bgc_annotate") or {}).get("tool_runs") or []],
            "gene_prediction": {"rejected_by_rule": [{"rule": r.get("rule"), "count": r.get("count")} for r in gp.get("rejected_by_rule") or []],
                                "curation_by_kind": gp.get("curation_by_kind") or {}, "unsupported_candidates": gp.get("unsupported_candidates"),
                                "deferred_lesion_loci": gp.get("deferred_lesion_loci"), "strategy": gp.get("strategy")},
            "captain_max_distance_bp": metadata.get("captain_max_distance_bp"),
            "reconciliation": reconciliation(metadata.get("reconciliation") or {}),
            "genes": genes, "clusters": [cluster(b) for b in report.get("bgcs") or []],
        }
        (OUT / f"viz_{tag}.json").write_text(json.dumps(out, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
        print(f"viz_{tag}.json: {len(out['genes'])} genes, {len(out['clusters'])} clusters, {len(out['annotators'])} tool runs")


if __name__ == "__main__":
    main()
