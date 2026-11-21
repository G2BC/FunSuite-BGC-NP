"""Cut `web/src/tests/newData.records.json` (T827) from the served datasets of a replay of the current code on the kept runs.

The records are REAL: the dataset `GET /api/results` serves for the Fusarium avenaceum genome `GCA_012959155.1` (KA13) and for the Starship `SSB000683.1` (no detector called a cluster on it), made by
`runner._reconcile` and `merge_step_reports` with no tool process run (the replay of the kept evidence tables). Nothing is edited but the cut: the clusters the tests need are kept whole, with every
gene and its summary, and of the metadata the parts the pages read (`reconciliation`, `bgc_annotate`, `captain_max_distance_bp`; not `step_status`, whose Gene Prediction sentence was written before the rule that no sentence names Gene Prediction by its number).

    python make_records.py <served-GCA_012959155.1.json> <served-SSB000683.1.json> <out.json>

The clusters: BGC_001 (a gene at E5 of unknown role), BGC_004 (a gene of the role virulence, E3, whose association is supported; transcription-factor and TCDB families), BGC_003 (a virulence gene at E1).
"""

import json
import sys

KEEP_BGCS = ("BGC_001_JABCRA010000001.1", "BGC_003_JABCRA010000001.1", "BGC_004_JABCRA010000001.1")
KEEP_METADATA = ("reconciliation", "bgc_annotate", "captain_max_distance_bp")


def cut(report: dict, bgc_ids: tuple[str, ...] | None) -> dict:
    out = {key: report[key] for key in ("sample_id", "assembly_id", "organism", "strain", "tax_id", "tools_detected") if key in report}
    out["metadata"] = {key: report["metadata"][key] for key in KEEP_METADATA if key in report.get("metadata", {})}
    if report["metadata"].get("input_from_step"):
        out["metadata"]["input_from_step"] = report["metadata"]["input_from_step"]
    out["bgcs"] = [bgc for bgc in report["bgcs"] if bgc_ids is None or bgc["consolidated_id"] in bgc_ids]
    return out


def main(genome_path: str, starship_path: str, out_path: str) -> None:
    genome = json.load(open(genome_path))
    starship = json.load(open(starship_path))
    reconciliation = genome["metadata"]["reconciliation"]
    genome_cut = cut(genome, KEEP_BGCS)
    genome_cut["metadata"]["reconciliation"] = {key: reconciliation[key] for key in ("family_names", "secretion", "virulence", "resistance") if key in reconciliation}
    document = {
        "source": "REAL: the served datasets of a replay of the current code (main cfba5e36) on the kept Fusarium avenaceum genome GCA_012959155.1 (three of its 81 clusters, whole) and on the Starship SSB000683.1 (no cluster); made by tests/fixtures/web/new_data/make_records.py",
        "samples": {"fusarium": genome_cut, "starship_without_cluster": cut(starship, None)},
    }
    with open(out_path, "w") as handle:
        json.dump(document, handle, separators=(",", ":"))


if __name__ == "__main__":
    main(*sys.argv[1:4])
