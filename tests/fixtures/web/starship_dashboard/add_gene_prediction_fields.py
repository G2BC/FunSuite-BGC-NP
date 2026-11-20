"""Bring the Gene Prediction summary of the Starship dashboard's fixtures up to the current summary (T815), with no server and no step run.

``PYTHONPATH=src python tests/fixtures/web/starship_dashboard/add_gene_prediction_fields.py <records.json> <tag>=<gene_prediction.json> [<tag>=<gene_prediction.json> ...]`` reads each
Gene Prediction report (the kept 368-Starship EBC batch: ``~/funsuite-batch/starbase-curated-ebc-v0.2/results/<SSB>/b_step0_gene_prediction/gene_prediction.json``, read-only), builds the
summary the server's merge puts in the dataset (``gene_prediction_summary``, the code under test) and writes into ``metadata.gene_prediction`` of the record ``<tag>`` the fields the record
does not hold yet, after ``make_records.py``'s own ``scrub`` (``genes_by_stage``, and ``evidence_loci`` of each tool). Every field the record already holds must equal the summary's, or nothing is written: the fixture stays the
served dataset of ``make_records.py``, with the fields a newer server serves added.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path


def merge_new_fields(held: dict, made: dict, where: str) -> dict:
    """``held`` with the keys of ``made`` it lacks; a key both hold must have the same value (a list of tools is compared tool by tool)."""
    out = dict(held)
    for key, value in made.items():
        if key == "predictors":
            tools = {tool["tool"]: tool for tool in value}
            out[key] = [merge_new_fields(tool, tools[tool["tool"]], f"{where}.{tool['tool']}") for tool in held[key]]
        elif key not in held:
            out[key] = value
        elif held[key] != value:
            raise SystemExit(f"{where}.{key}: the fixture holds {held[key]!r}, the summary {value!r}; regenerate the fixture with make_records.py")
    return out


if __name__ == "__main__":
    from make_records import scrub  # the one edit make_records.py makes to a served string

    from funsuite_bgc_np.consolidation.models import GenePredictionReport
    from funsuite_bgc_np.gene_prediction.report import gene_prediction_summary

    path = Path(sys.argv[1])
    data = json.loads(path.read_text(encoding="utf-8"))
    for pair in sys.argv[2:]:
        tag, _, report_path = pair.partition("=")
        metadata = data["records"][tag]["metadata"]
        held = metadata["gene_prediction"]
        report = GenePredictionReport.model_validate_json(Path(report_path).read_text(encoding="utf-8"))
        made = scrub(gene_prediction_summary(report, read_by_bgc_mining=held.get("read_by_bgc_mining")).model_dump(mode="json"))
        made = {key: value for key, value in made.items() if key in held or key in ("genes_by_stage",)}
        metadata["gene_prediction"] = merge_new_fields(held, made, tag)
    # the layout of make_records.py: one line for each record, keys sorted
    body = ",\n".join(f"  {json.dumps(tag)}: {json.dumps(record, ensure_ascii=False, sort_keys=True, separators=(',', ':'))}" for tag, record in data["records"].items())
    path.write_text('{\n "made_by": ' + json.dumps(data["made_by"]) + ',\n "records": {\n' + body + "\n }\n}\n", encoding="utf-8")
