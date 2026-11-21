"""T644, narrowed by T823: the summaries say whether a detector found a BGC (a tiny synthetic sample; no tool runs).

A BGC exists only when a BGC Mining detector called it, so a Gene Prediction sequence no detector called has no BGC: ``no_bgc_detected`` is ``yes`` exactly when the report has no BGC a
detector predicted, and the older columns (``bgcs``, ``classes``, ``genes_in_bgcs``, the tiers) count detected BGCs only."""

from __future__ import annotations

import csv
import json
from pathlib import Path

from final_genes_testkit import report, tree

from funsuite_bgc_np.final_detection import DETECTION_COLUMNS, STARSHIP_DETECTION_COLUMNS, detection_cells
from funsuite_bgc_np.final_genes import GENE_COVERAGE_COLUMNS
from funsuite_bgc_np.final_output import GENOME_COLUMNS, export_final_output, final_report_schema
from funsuite_bgc_np.json_schema_lite import validate
from funsuite_bgc_np.provenance import PROVENANCE_COLUMNS


def _rows(path: Path) -> list[dict[str, str]]:
    with open(path, encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle, delimiter="\t"))


def test_a_sequence_no_detector_called_has_no_bgc_and_says_so(tmp_path):
    data = report(with_bgc=False)
    root = tree(tmp_path, data)
    final = export_final_output(root)
    out = root / "h_final_output"
    genome = _rows(out / "S.genome_summary.tsv")[0]
    assert genome["bgcs"] == "0" and genome["genes_in_bgcs"] == "0" and genome["classes"] == ""
    assert (genome["no_bgc_detected"], genome["bgcs_detected"], genome["classes_detected"], genome["genes_in_detected_bgcs"]) == ("yes", "0", "", "0")
    assert "whole_sequence_bgc" not in genome and "tier_no_detector" not in genome
    before_code = tuple(genome)[: -len(PROVENANCE_COLUMNS)]  # T645's provenance columns stay last
    assert before_code[-len(DETECTION_COLUMNS):] == DETECTION_COLUMNS and tuple(genome)[: len(GENOME_COLUMNS)] == GENOME_COLUMNS
    assert tuple(DETECTION_COLUMNS)[0] == "no_bgc_detected" and "whole_sequence_bgc" not in DETECTION_COLUMNS
    written = json.loads((out / "S.json").read_text(encoding="utf-8"))
    assert final["no_bgc_detected"] is True and written["final_report"]["no_bgc_detected"] is True and validate(written, final_report_schema()) == []
    readme = (out / "README.txt").read_text(encoding="utf-8")
    assert "no_bgc_detected" in readme and "whole-sequence" not in readme
    # the flag is the report's own: a Gene Prediction input with no BGC in it
    assert data["bgcs"] == [] and data["metadata"]["input_from_step"] == "gene_prediction" and "whole_starship_bgc" not in data["metadata"]


def test_a_detected_bgc_is_detected_and_an_evidence_only_prediction_is_not(tmp_path):
    detected = report(detectors=("f-BGM",), evidence=("CoreFinder",))  # CoreFinder is an annotator: only f-BGM detects
    root = tree(tmp_path / "a", detected)
    final = export_final_output(root)
    genome = _rows(root / "h_final_output" / "S.genome_summary.tsv")[0]
    assert (genome["no_bgc_detected"], genome["bgcs_detected"], genome["classes_detected"], genome["genes_in_detected_bgcs"]) == ("no", "1", "Terpene=1", "1")
    assert final["no_bgc_detected"] is False
    only_evidence = report(evidence=("CoreFinder", "BiG-SCAPE"))  # no detector among the predictions: not detected
    assert detection_cells(only_evidence) == {"no_bgc_detected": "yes", "bgcs_detected": 0, "classes_detected": "", "genes_in_detected_bgcs": 0}


def test_a_genome_with_no_bgc_is_no_bgc_detected():
    data = report(outside=False, step0=False, corefinder={})
    data["bgcs"] = []
    assert detection_cells(data) == {"no_bgc_detected": "yes", "bgcs_detected": 0, "classes_detected": "", "genes_in_detected_bgcs": 0}


def test_the_starship_summary_carries_the_flag_first_among_the_new_columns(tmp_path):
    root = tree(tmp_path, report(with_bgc=False), starbase=True)
    export_final_output(root)
    row = _rows(root / "h_final_output" / "S.starship_summary.tsv")[0]
    tail = (*GENE_COVERAGE_COLUMNS[1:], *STARSHIP_DETECTION_COLUMNS)  # genes_kept is Gene Prediction's own column; the coverage columns, then the detection ones
    before_code = tuple(row)[: -(1 + len(PROVENANCE_COLUMNS))]  # T645: funsuite_version and the provenance columns stay last
    assert before_code[-len(tail):] == tail and STARSHIP_DETECTION_COLUMNS[0] == "no_bgc_detected" and "genes_in_detected_bgcs" not in row
    assert (row["bgc_count"], row["no_bgc_detected"], row["bgcs_detected"], row["classes_detected"]) == ("0", "yes", "0", "")
    assert row["bgc_classes"] == "" and "whole_sequence_bgc" not in row
