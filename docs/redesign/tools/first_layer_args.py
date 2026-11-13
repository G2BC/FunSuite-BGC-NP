"""Print the JSON arguments of capture_first_layer.js: today's whole-sample pages, for a genome and for two Starships.

Usage: python3 first_layer_args.py <width> <height> <output dir> [max capture height]
The samples are the ones the proposal uses: the genome, a Starship on which no detector called a cluster (344 of the
368 Starships of the batch are like it) and a Starship with one cluster that matches a curated reference.
"""
import json
import sys

width, height, out_dir = int(sys.argv[1]), int(sys.argv[2]), sys.argv[3]
max_height = int(sys.argv[4]) if len(sys.argv) > 4 else 2600

FOLDER = "ab5f1d891200"
samples = [
    dict(key="Redulis_v2.2.1_nuclear_v6_final", tag="genome"),
    dict(key=f"{FOLDER}/SSB000683.1", tag="starship-no-cluster"),
    dict(key=f"{FOLDER}/SSB001884.1", tag="starship-one-cluster"),
]
routes = [
    dict(id="20", slug="gene-prediction-page", route="#/gene-prediction"),
    dict(id="21", slug="bgc-mining-page", route="#/bgc-mining"),
    dict(id="22", slug="bgc-annotate-page", route="#/bgc-annotate"),
    dict(id="23", slug="chemical-structure-page", route="#/chemical-structure"),
    dict(id="24", slug="chemical-classification-page", route="#/chemical-classification"),
    dict(id="25", slug="bioactivity-properties-page", route="#/bioactivity-properties"),
    dict(id="26", slug="bgc-explorer-page", route="#/bgcs"),
    dict(id="27", slug="gcf-network-page", route="#/gcf-network"),
]
print(json.dumps(dict(base="http://127.0.0.1:8791", width=width, height=height, maxHeight=max_height, outDir=out_dir, samples=samples, routes=routes)))
