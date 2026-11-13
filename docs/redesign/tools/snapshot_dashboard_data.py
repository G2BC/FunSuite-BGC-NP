"""Snapshot of the real records the two dashboards show (nothing is invented, nothing is derived beyond copying fields).

Reads a running FunSuite server, as the web app does, and writes under docs/redesign/mockups/data/:
  dash_<tag>.json         one per sample: the records of the merged dataset that a dashboard reads, cut to the fields used
  starship_batch.json     what the 368 Starship summaries of the opened folder say, tallied (lengths, genes, clusters, families)

Usage: python3 docs/redesign/tools/snapshot_dashboard_data.py [server base URL] [tags, comma separated]
Default base URL: http://127.0.0.1:8791 (a server started for the proposal, never the one on port 8080). With tags, only those
samples are taken and the batch summary is left as it is.

Two endpoints are read, both of which the app already calls: GET /api/results?sample=<key> (the merged dataset) and
GET /api/results/final-output?sample=<key>[&file=<name>] (the files of the final output, here the Starship summary table).
The tallies the mock-ups print (genes per role, clusters per class ...) are made by build_dashboards.py from these records.
"""
import csv
import io
import json
import sys
import urllib.parse
import urllib.request
from pathlib import Path

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8791"
OUT = Path(__file__).resolve().parents[1] / "mockups" / "data"
FOLDER = "ab5f1d891200"   # the id the server gives the opened results folder of the 368 Starships
ONLY = set(sys.argv[2].split(",")) if len(sys.argv) > 2 else None
SAMPLES = {
    "genome": "Redulis_v2.2.1_nuclear_v6_final",
    "genome_fusarium": "GCA_012959155.1",              # Fusarium avenaceum: 81 clusters, predicted and curated structures (the sectioned genome dashboard)
    "starship_typical": f"{FOLDER}/SSB000683.1",       # no cluster detected: 344 of the 368 Starships are like it
    "starship_cluster": f"{FOLDER}/SSB001884.1",       # one cluster that matches a curated reference
    "starship_largest": f"{FOLDER}/SSB000637.1",       # the longest element of the batch (697,938 bp, 365 genes)
    "starship_example": f"{FOLDER}/SSB002279.1",       # the element the owner named as the example to plot
}


def get(path, text=False):
    with urllib.request.urlopen(BASE + path, timeout=180) as response:
        body = response.read()
    return body.decode("utf-8") if text else json.loads(body)


def q(value):
    return urllib.parse.quote(value, safe="")


def gene_row(gene, cluster_id):
    a = gene.get("annotation") or {}
    virulence = a.get("virulence") or {}
    return {
        "locus_tag": gene.get("locus_tag"), "cluster": cluster_id, "start": gene.get("start"), "end": gene.get("end"), "strand": gene.get("strand"),
        "role": a.get("role"), "level": a.get("level"), "protein_class": a.get("protein_class"),
        "product": a.get("product") or gene.get("product"), "product_source": a.get("product_source"), "gene_name": a.get("gene_name") or gene.get("gene_name"),
        "gene_symbol": a.get("gene_symbol"), "localization": a.get("localization_top"), "secretion": a.get("secretion_class"),
        "flags": [f.get("flag") if isinstance(f, dict) else f for f in a.get("flags") or []],
        "virulence": virulence.get("association"), "corefinder": (gene.get("annotations") or {}).get("corefinder_function"),
        "summarised": bool(a),
    }


def curated_block(match):
    if not match:
        return None
    best = match.get("best") or {}
    return {
        "label": match.get("label"), "label_name": match.get("label_name"), "known_cluster": match.get("known_cluster"),
        "records_by_label": match.get("records_by_label"), "weak_not_listed": match.get("weak_not_listed"),
        "record_id": best.get("record_id"), "claim": best.get("claim"), "label_basis": best.get("label_basis"),
        "sources": [{"source": s.get("source"), "accession": s.get("accession"), "entry_label": s.get("entry_label"), "release": s.get("release"),
                     "label": s.get("label"), "decides": s.get("decides"), "reference_genes": s.get("reference_genes"),
                     "reference_genes_matched": s.get("reference_genes_matched"), "mean_identity": s.get("mean_identity"),
                     "taxon_relation": (s.get("taxon") or {}).get("relation_name"), "taxon_name": (s.get("taxon") or {}).get("name")}
                    for s in best.get("source_records") or []],
    }


def compounds_block(bgc):
    """The curated compounds of the structure of record, joined by key from the three steps (as utils/curatedChemistry.ts joins them)."""
    structure = bgc.get("structure_prediction") or {}
    classes = {c.get("key"): c for c in (bgc.get("chemical_classification") or {}).get("curated_compounds") or []}
    profiles = {c.get("key"): c for c in (bgc.get("bioactivity_properties") or {}).get("curated_compounds") or []}
    out = []
    for c in structure.get("curated_structures") or []:
        key = c.get("key") or (c.get("name") or "").lower()
        cls = classes.get(key) or next((v for v in classes.values() if v.get("name") == c.get("name")), {})
        pro = profiles.get(key) or next((v for v in profiles.values() if v.get("name") == c.get("name")), {})
        out.append({"name": c.get("name"), "formula": c.get("formula"), "smiles": c.get("smiles"), "structure_origin": c.get("structure_origin"),
                    "structure_source": c.get("structure_source"),
                    "npclassifier": [cls.get("npclassifier_pathway"), cls.get("npclassifier_superclass"), cls.get("npclassifier_class")],
                    "classyfire": [cls.get("classyfire_superclass"), cls.get("classyfire_class"), cls.get("classyfire_subclass")],
                    "molecular_weight": pro.get("molecular_weight"), "logp": pro.get("logp"), "tpsa": pro.get("tpsa"), "qed": pro.get("qed"),
                    "lipinski_violations": pro.get("lipinski_violations"),
                    "deeppk_endpoints": len(((pro.get("deeppk") or {}).get("endpoints")) or [])})
    return out


def cluster_row(bgc):
    structure = bgc.get("structure_prediction") or {}
    record = structure.get("structure_of_record") or {}
    a = bgc.get("annotation") or {}
    cc = bgc.get("chemical_classification") or {}
    bp = bgc.get("bioactivity_properties") or {}
    mob = bgc.get("mobilome") or {}
    analogue = (a.get("mibig_analogue") or {})
    chosen = analogue.get("analogue") or {}
    top = bgc.get("mibig_top_hit") or {}
    return {
        "id": bgc.get("consolidated_id"), "class": bgc.get("consensus_class"), "tier": bgc.get("consensus_tier"),
        "tier_types": (bgc.get("tier_basis") or {}).get("types"), "scaffold": bgc.get("scaffold"),
        "start": bgc.get("max_start"), "end": bgc.get("max_end"), "genes": len(bgc.get("genes") or []),
        "split_from": bgc.get("split_from"), "contig_edge": (bgc.get("envelope") or {}).get("contig_edge"),
        "core_status": (bgc.get("core") or {}).get("status"), "whole_sequence": bool(bgc.get("whole_sequence")),
        "tools": [p.get("tool_name") for p in bgc.get("tool_predictions") or []],
        "route": structure.get("structure_route"), "structure_basis": record.get("basis"), "structure_label": record.get("label"),
        "has_predicted_smiles": bool(structure.get("predicted_structure_smiles")),
        "hints": len(structure.get("hint_smiles") or []),
        "analog_hits": [{k: h.get(k) for k in ("source", "accession", "name", "similarity", "similarity_basis")} for h in structure.get("analog_hit") or []],
        "rule_based_class": cc.get("funsuite_rule_based_class"), "chamois": bool(cc.get("chamois")),
        "npclassifier_pathway": cc.get("npclassifier_pathway"), "qed": bp.get("qed"), "molecular_weight": bp.get("molecular_weight"),
        "curated": curated_block(a.get("curated_match")), "curated_lookup": (a.get("curated_match_lookup") or {}).get("state"),
        "analogue": {"status": analogue.get("status"), "accession": chosen.get("accession"), "name": chosen.get("name"), "source": chosen.get("source"),
                     "release": chosen.get("release"), "similarity_one_to_one": chosen.get("similarity_one_to_one")} if analogue else None,
        "mibig_top_hit": {k: top.get(k) for k in ("accession", "compound", "similarity", "label_eligible", "known_cluster")} if top else None,
        "funbgcs_similar_bgc": bgc.get("funbgcs_similar_bgc"),
        "reference_family": bool(bgc.get("reference_family")), "gcf_id": bgc.get("gcf_id"),
        "nearest_captain": mob.get("nearest_captain"), "captains": mob.get("captains"),
        "role_counts": a.get("role_counts"), "level_counts": a.get("level_counts"),
        "tf_families": a.get("tf_families"), "tc_families": a.get("tc_families"),
        "compounds": compounds_block(bgc),
    }


def steps_block(metadata):
    out = []
    for step_id, status in (metadata.get("step_status") or {}).items():
        problems = [{"label": t.get("label"), "state": t.get("state"), "eligible": t.get("eligible"), "answered": t.get("answered")}
                    for t in status.get("tools") or [] if t.get("state") in ("failed", "degraded")]
        out.append({"id": step_id, "level": status.get("level"), "unit": status.get("unit"), "problems": problems})
    return out


def final_output_block(key, sample_id, with_starship):
    try:
        listing = get(f"/api/results/final-output?sample={q(key)}")
    except Exception as error:  # noqa: BLE001  the block then says why it has no file
        return {"files": [], "error": str(error)}
    block = {"dir": listing.get("dir"), "files": [{"name": f.get("name"), "role": f.get("role"), "size_bytes": f.get("size_bytes")} for f in listing.get("files") or []]}
    if with_starship:
        name = f"{sample_id}.starship_summary.tsv"
        if any(f["name"] == name for f in block["files"]):
            rows = list(csv.DictReader(io.StringIO(get(f"/api/results/final-output?sample={q(key)}&file={q(name)}", text=True)), delimiter="\t"))
            block["starship_summary"] = rows[0] if rows else None
    return block


def snapshot(tag, key):
    data = get(f"/api/results?sample={q(key)}")
    metadata = data.get("metadata") or {}
    starship = metadata.get("input_from_step") == "gene_prediction"
    genes, seen = [], set()
    for bgc in data.get("bgcs") or []:
        for gene in bgc.get("genes") or []:
            if gene.get("locus_tag") not in seen:
                seen.add(gene.get("locus_tag"))
                genes.append(gene_row(gene, bgc.get("consolidated_id")))
    for gene in data.get("genes_outside_bgcs") or []:
        if gene.get("locus_tag") not in seen:
            seen.add(gene.get("locus_tag"))
            genes.append(gene_row(gene, None))
    genes.sort(key=lambda g: (g["cluster"] or "") if not starship else "", reverse=False)
    if starship:
        genes.sort(key=lambda g: g["start"] or 0)
    reconciliation = metadata.get("reconciliation") or {}
    virulence = reconciliation.get("virulence") or {}
    resistance = reconciliation.get("resistance") or {}
    gp = metadata.get("gene_prediction") or {}
    block = {
        "tag": tag,
        "sample": {"key": key, "sample_id": data.get("sample_id"), "organism": data.get("organism"), "strain": data.get("strain"), "tax_id": data.get("tax_id"),
                   "taxonomy": data.get("taxonomy"), "created_at": data.get("created_at"), "input_from_step": metadata.get("input_from_step"),
                   "kind": "starship" if starship else "genome"},
        "class_summary": data.get("class_summary"), "tier_summary": data.get("tier_summary"),
        "tool_runs": {name: run.get("predictions") for name, run in (metadata.get("tool_runs") or {}).items()},
        "tools_detected": data.get("tools_detected"),
        "steps": steps_block(metadata),
        # the recorded sentences of these two records are not copied: no dashboard prints them, and they name a step by a number that a repository test forbids in prose under docs/
        "bigscape": {k: (metadata.get("bigscape") or {}).get(k) for k in ("status", "gcf_reported", "genomes", "cutoff", "mibig_version", "bgcs_with_reference_family", "reference_entries")},
        "mibig_search": {k: (metadata.get("mibig_blast") or {}).get(k) for k in ("status", "outcome", "bgcs_searched", "bgcs_ranked")},
        "whole_starship_bgc": {"applied": (metadata.get("whole_starship_bgc") or {}).get("applied")} if starship else None,
        "captain_max_distance_bp": metadata.get("captain_max_distance_bp"),
        "captains": [{k: c.get(k) for k in ("gene_id", "contig", "start", "end", "strand", "captain_family", "family_bitscore", "gene_origin")} for c in data.get("starfish_captains") or []],
        "components": [{k: c.get(k) for k in ("component_id", "family", "state", "locus_tag", "start", "end", "strand", "gene_start", "gene_end", "captain_call", "captain_family",
                                               "domain_coverage", "coverage_profile", "lesions_assessed")} for c in data.get("starship_components") or []] if starship else None,
        "virulence": {k: virulence.get(k) for k in ("status", "host_context", "genes_with_block", "by_association", "by_evidence_kind")} if virulence else None,
        "resistance_gate": (resistance.get("release_gate") or {}).get("state") if resistance else None,
        "secretion": (reconciliation.get("secretion") or {}).get("genes_by_class"),
        "gene_prediction": {
            "strategy": gp.get("strategy"), "policy_version": gp.get("policy_version"), "input_record_id": gp.get("input_record_id"), "input_length_bp": gp.get("input_length_bp"),
            "gene_count": gp.get("gene_count"), "status_level": gp.get("status_level"), "gene_flags": gp.get("gene_flags"), "rejected_count": gp.get("rejected_count"),
            "unsupported_candidates": gp.get("unsupported_candidates"), "curation_by_kind": gp.get("curation_by_kind"), "non_acgt_bp": gp.get("non_acgt_bp"),
            "host_models": {k: (gp.get("host_models") or {}).get(k) for k in ("status", "source", "assembly_accession", "assembly_name", "organism", "strain", "placement_identity", "reason")},
            "predictors": [{k: p.get(k) for k in ("tool", "label", "role", "state", "version", "genes_called", "genes_kept", "genes_supported")} for p in gp.get("predictors") or []],
        } if starship else None,
        "clusters": [cluster_row(b) for b in data.get("bgcs") or []],
        "genes": genes,
        "final_output": final_output_block(key, data.get("sample_id"), starship),
    }
    (OUT / f"dash_{tag}.json").write_text(json.dumps(block, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"dash_{tag}.json: {len(block['clusters'])} clusters, {len(genes)} genes, kind {block['sample']['kind']}")


def batch_summary():
    """Every sample of the opened folder that has a Starship summary in its final output: the table's own values, tallied."""
    samples = [s for s in get("/api/samples")["samples"] if s.get("folder") == FOLDER]
    rows = []
    for s in samples:
        name = f"{s['name']}.starship_summary.tsv"
        try:
            text = get(f"/api/results/final-output?sample={q(s['id'])}&file={q(name)}", text=True)
        except Exception:  # noqa: BLE001  a sample without the table is counted below
            continue
        parsed = list(csv.DictReader(io.StringIO(text), delimiter="\t"))
        if parsed:
            rows.append({**parsed[0], "organism": s.get("organism")})

    def numbers(column):
        return sorted(int(r[column]) for r in rows if (r.get(column) or "").isdigit())

    def spread(column):
        v = numbers(column)
        return {"n": len(v), "min": v[0], "p25": v[len(v) // 4], "median": v[len(v) // 2], "p75": v[3 * len(v) // 4], "p95": v[int(len(v) * 0.95)], "max": v[-1]}

    def tally(column):
        out = {}
        for r in rows:
            out[r.get(column) or ""] = out.get(r.get(column) or "", 0) + 1
        return dict(sorted(out.items(), key=lambda kv: -kv[1]))
    captains = {}
    for r in rows:
        n = len([x for x in (r.get("starfish_captains") or "").split(";") if x.strip()])
        captains[n] = captains.get(n, 0) + 1
    classes = {}
    for r in rows:
        for part in (r.get("classes_detected") or "").split(";"):
            if "=" in part:
                name, n = part.rsplit("=", 1)
                classes[name] = classes.get(name, 0) + int(n)
    block = {
        "folder": FOLDER, "samples_in_folder": len(samples), "with_starship_summary": len(rows),
        "element_length_bp": spread("element_length_bp"), "genes_kept": spread("genes_kept"),
        "clusters_detected": {k: v for k, v in sorted(tally("bgcs_detected").items(), key=lambda kv: int(kv[0]))},
        "no_cluster_detected": tally("no_bgc_detected"), "family": tally("family"),
        "captains_per_element": dict(sorted(captains.items())), "classes_detected": dict(sorted(classes.items(), key=lambda kv: -kv[1])),
        "with_direct_repeats": sum(1 for r in rows if (r.get("direct_repeats") or "").strip()),
        "with_host_assembly": sum(1 for r in rows if (r.get("host_assembly") or "") not in ("", "not recorded")),
        "organisms": len({r.get("organism") for r in rows}), "step_status": tally("step_status"),
    }
    (OUT / "starship_batch.json").write_text(json.dumps(block, indent=1) + "\n", encoding="utf-8")
    print(f"starship_batch.json: {len(rows)} summaries of {len(samples)} samples")


for tag, key in SAMPLES.items():
    if ONLY is None or tag in ONLY:
        snapshot(tag, key)
if ONLY is None:
    batch_summary()
