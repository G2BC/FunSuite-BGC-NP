"""Snapshot of the real records the mock-ups show (nothing is invented).

Reads a running FunSuite server and writes three small JSON files under docs/redesign/mockups/data/:
the cluster list of the genome sample with one cluster in detail, one Starship cluster with its curated
compounds, and the list of samples the server offers.

Usage: python3 snapshot_mockup_data.py <server base URL> <genome sample id> <genome cluster id> <starship sample id> <out dir>
"""
import json
import sys
import urllib.parse
import urllib.request

base, genome_id, focus_id, starship_id, out_dir = sys.argv[1:6]


def get(path):
    with urllib.request.urlopen(base + path, timeout=120) as response:
        return json.load(response)


def results(sample):
    return get("/api/results?sample=" + urllib.parse.quote(sample, safe=""))


def gene_row(gene):
    annotation = gene.get("annotation") or {}
    return {
        "locus_tag": gene.get("locus_tag"),
        "start": gene.get("start"),
        "end": gene.get("end"),
        "strand": gene.get("strand"),
        "role": annotation.get("role"),
        "level": annotation.get("level"),
        "product": annotation.get("product") or gene.get("product"),
        "protein_class": annotation.get("protein_class"),
    }


def prediction_row(prediction):
    return {key: prediction.get(key) for key in ("tool_name", "original_id", "raw_class", "start", "end", "score", "method")}


def cluster_row(bgc):
    structure = bgc.get("structure_prediction") or {}
    record = structure.get("structure_of_record") or {}
    return {
        "id": bgc.get("consolidated_id"),
        "class": bgc.get("consensus_class"),
        "tier": bgc.get("consensus_tier"),
        "scaffold": bgc.get("scaffold"),
        "start": bgc.get("max_start"),
        "end": bgc.get("max_end"),
        "genes": len(bgc.get("genes") or []),
        "tools": [p.get("tool_name") for p in bgc.get("tool_predictions") or []],
        "route": structure.get("structure_route"),
        "structure_basis": record.get("basis"),
        "split_from": bgc.get("split_from"),
    }


def sample_block(dataset, key):
    return {
        "key": key,
        "sample_id": dataset.get("sample_id"),
        "organism": dataset.get("organism"),
        "strain": dataset.get("strain"),
        "clusters": len(dataset.get("bgcs") or []),
        "scaffolds": len({b.get("scaffold") for b in dataset.get("bgcs") or []}),
        "has_gene_prediction": (dataset.get("metadata") or {}).get("input_from_step") == "gene_prediction",
        "genes_outside_bgcs": len(dataset.get("genes_outside_bgcs") or []),
    }


genome = results(genome_id)
focus = next(b for b in genome["bgcs"] if b["consolidated_id"] == focus_id)
json.dump({
    "sample": sample_block(genome, genome_id),
    "clusters": [cluster_row(b) for b in genome["bgcs"]],
    "focus": {**cluster_row(focus), "gene_rows": [gene_row(g) for g in focus.get("genes") or []],
              "predictions": [prediction_row(p) for p in focus.get("tool_predictions") or []]},
}, open(f"{out_dir}/genome.json", "w"), indent=1)

starship = results(starship_id)
bgc = starship["bgcs"][0]
structure = bgc.get("structure_prediction") or {}
json.dump({
    "sample": sample_block(starship, starship_id),
    "clusters": [cluster_row(b) for b in starship["bgcs"]],
    "focus": {**cluster_row(bgc), "gene_rows": [gene_row(g) for g in bgc.get("genes") or []],
              "predictions": [prediction_row(p) for p in bgc.get("tool_predictions") or []],
              "structure_of_record": structure.get("structure_of_record"),
              "curated_structures": [{k: c.get(k) for k in ("name", "formula", "smiles", "structure_origin", "monoisotopic_mass")}
                                     for c in structure.get("curated_structures") or []]},
}, open(f"{out_dir}/starship.json", "w"), indent=1)

samples = get("/api/samples")["samples"]
json.dump([{k: s.get(k) for k in ("id", "name", "organism", "strain", "folder", "folder_path")} for s in samples],
          open(f"{out_dir}/samples.json", "w"), indent=1)
print("genome clusters:", len(genome["bgcs"]), "| focus genes:", len(focus.get("genes") or []), "| predictions:", len(focus.get("tool_predictions") or []))
print("starship curated structures:", len(structure.get("curated_structures") or []), "| samples:", len(samples))
