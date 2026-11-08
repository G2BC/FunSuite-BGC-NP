"""Cut the kept genes and the run records of a real Gene Prediction report down to what the counts of the genes per tool read (T766).

``python tests/fixtures/gene_prediction/make_tool_genes_fixture.py <gene_prediction.json> <out.json> [<summary.json>]`` reads a ``gene_prediction/gene_prediction.json`` (the report of
the Starbase Starship SSB000429.1 run by ``funsuite gene-prediction`` on 2026-11-07 on the EBC workstation, strategy ``combined``) and writes, for each run record, its tool,
label, role, state, required flag, ``genes_called``, method, version and (for a tool that failed) its reasons, and, for each kept gene, its locus tag, span, strand,
``sources``, ``support``, ``curation``, ``host_source``, ``projected_from`` and ``family``, and the status of the host-model record. Nothing else of the report is kept: no
sequence, no segment, no path. It also writes the independent tallies (plain ``Counter`` over the report's own fields) that the unit test compares the rule's counts to.

With a third argument it also writes the summary the server's merge puts in the dataset for the whole report (``gene_prediction_summary(report, read_by_bgc_mining=True)``: the
file ``web/src/tests/genePrediction.ssb000429.summary.json`` that the web tests read); that needs the package, so run it with ``PYTHONPATH=src``.
"""

from __future__ import annotations

import json
import re
import sys
from collections import Counter
from pathlib import Path

RUN_FIELDS = ("tool", "label", "role", "state", "required", "genes_called", "method", "version", "reasons")
GENE_FIELDS = ("locus_tag", "start", "end", "strand", "sources", "support", "curation", "host_source", "projected_from", "family")


def cut(report: dict) -> dict:
    genes = [{field: gene[field] for field in GENE_FIELDS} for gene in report["genes"]]
    tally = {
        "genes": len(genes),
        "sources": dict(sorted(Counter(source["tool"] for gene in genes for source in gene["sources"]).items())),
        "curation": {str(kind): count for kind, count in sorted(Counter(gene["curation"] for gene in genes).items(), key=lambda item: str(item[0]))},
        "intact_miniprot_alignment": sum(1 for gene in genes if (gene["support"] or {}).get("protein_alignments_intact") not in (None, 0)),
        "projected_from": sum(1 for gene in genes if gene["projected_from"] is not None),
        "host_source": sum(1 for gene in genes if gene["host_source"] is not None),
    }
    return {
        "source": "SSB000429.1, funsuite gene-prediction, strategy combined, EBC workstation, 2026-11-07 (b_step0_gene_prediction/gene_prediction.json)",
        "host_status": report["host_models"]["status"] if report.get("host_models") else None,
        "runs": [{field: run.get(field) for field in RUN_FIELDS} for run in report["predictors"]],
        "genes": genes,
        "tally": tally,
    }


if __name__ == "__main__":
    text = Path(sys.argv[1]).read_text(encoding="utf-8")
    report = json.loads(text)
    Path(sys.argv[2]).write_text(json.dumps(cut(report), indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    if len(sys.argv) > 3:
        from funsuite_bgc_np.consolidation.models import GenePredictionReport
        from funsuite_bgc_np.gene_prediction.report import gene_prediction_summary

        summary = gene_prediction_summary(GenePredictionReport.model_validate_json(text), read_by_bgc_mining=True)
        # the run was made before the sentences stopped naming Gene Prediction by its number (the current code writes "Gene Prediction gene(s)"): the one sentence is worded as today's code words it
        out = re.sub(r" Step [0] gene\(s\)", " Gene Prediction gene(s)", json.dumps(summary.model_dump(mode="json"), indent=2, ensure_ascii=False))
        Path(sys.argv[3]).write_text(out + "\n", encoding="utf-8")
