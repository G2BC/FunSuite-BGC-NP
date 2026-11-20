"""Cut the Gene Prediction summaries of two real Starships down to what the support figure reads (T790).

``PYTHONPATH=src python tests/fixtures/gene_prediction/make_gene_support_fixture.py <out.json> <tag>=<gene_prediction.json> [<tag>=<gene_prediction.json> ...]`` reads each report
(the Gene Prediction reports of the Starbase Starships SSB002279.1 and SSB000683.1 in the kept 368-Starship EBC batch, ``funsuite gene-prediction`` strategy ``combined``, policy 1.18.0,
read-only), builds the summary the server's merge puts in the dataset (``gene_prediction_summary``: the code under test, so run it with ``PYTHONPATH=src``) and keeps of it the
fields the support figure and the Gene Prediction page's tools table read: the strategy, policy version, limit, input record and length, gene count, the status level, the report's
flags, ``gene_flags``, the tools (tool, label, role, state, version, ``genes_called``, ``genes_kept``, ``genes_supported``, ``evidence_models``, ``evidence_loci``), ``gene_support`` whole,
``weak_flag_source`` and ``genes_by_stage`` (T815). No sequence, no path and no sentence of a run is kept. ``web/src/tests/genePrediction.support.json`` is the output the web tests read; the two Starships' numbers
(46 genes: 8 weak, 36 not weak, 2 not assessed; 58 genes: 12, 42, 4) are the ones of the approved mock-ups (``docs/redesign/mockups/data/support_starship_*.json``), which
``tests/test_gene_prediction_report.py`` compares gene by gene.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

SUMMARY_FIELDS = (
    "strategy", "policy_version", "max_sequence_bp_used", "input_record_id", "input_length_bp", "gene_count", "predictors", "flags", "status_level", "gene_flags", "gene_support", "weak_flag_source", "genes_by_stage",
)
TOOL_FIELDS = ("tool", "label", "role", "state", "version", "genes_called", "genes_kept", "genes_supported", "evidence_models", "evidence_loci")


def cut(summary: dict) -> dict:
    kept = {field: summary[field] for field in SUMMARY_FIELDS}
    kept["predictors"] = [{field: tool[field] for field in TOOL_FIELDS} for tool in summary["predictors"]]
    return kept


if __name__ == "__main__":
    from funsuite_bgc_np.consolidation.models import GenePredictionReport
    from funsuite_bgc_np.gene_prediction.report import gene_prediction_summary

    out = {}
    for pair in sys.argv[2:]:
        tag, _, path = pair.partition("=")
        report = GenePredictionReport.model_validate_json(Path(path).read_text(encoding="utf-8"))
        out[tag] = cut(gene_prediction_summary(report, read_by_bgc_mining=True).model_dump(mode="json"))
    Path(sys.argv[1]).write_text(json.dumps(out, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
