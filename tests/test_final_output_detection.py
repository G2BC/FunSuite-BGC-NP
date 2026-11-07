"""T644: the summaries say whether a detector found a BGC, apart from the whole-sequence BGC of a Gene Prediction sequence (a tiny synthetic sample; no tool runs)."""

from __future__ import annotations

import csv
import json
from pathlib import Path

from final_genes_testkit import report, tree

from funsuite_bgc_np.final_detection import DETECTION_COLUMNS, STARSHIP_DETECTION_COLUMNS, detection_cells
from funsuite_bgc_np.final_genes import GENE_COVERAGE_COLUMNS
from funsuite_bgc_np.final_output import GENOME_COLUMNS, export_final_output, final_report_schema
from funsuite_bgc_np.provenance import PROVENANCE_COLUMNS
from funsuite_bgc_np.json_schema_lite import validate


def _rows(path: Path) -> list[dict[str, str]]:
    with open(path, encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle, delimiter="\t"))


def _rule(applied: bool) -> dict:
    return {"method": "funsuite-heuristic:whole-starship-bgc", "rule_version": "1", "enabled": True, "applied": applied, "reason": "r", "rule": "x"}


def _whole_sequence_report() -> dict:
    """The whole-sequence BGC of a Gene Prediction sequence no detector called (T589): every gene in it, no tool prediction, class Other, and the consolidation's record that the rule applied."""
    data = report()
    bgc = data["bgcs"][0]
    bgc["genes"] = [*bgc["genes"], *({k: v for k, v in gene.items() if k != "scaffold"} for gene in data["genes_outside_bgcs"])]
    bgc.update(consensus_class="Other", whole_sequence={"rule_version": "1", "reason": "no detector called a BGC", "input_from_step": "gene_prediction", "start": 1, "end": 160, "gene_count": 3})
    data["genes_outside_bgcs"] = []
    data["metadata"]["whole_starship_bgc"] = _rule(True)
    return data


def test_a_whole_sequence_bgc_is_counted_as_a_bgc_but_not_as_detected(tmp_path):
    data = _whole_sequence_report()
    root = tree(tmp_path, data)
    final = export_final_output(root)
    out = root / "h_final_output"
    genome = _rows(out / "S.genome_summary.tsv")[0]
    assert genome["bgcs"] == "1" and genome["genes_in_bgcs"] == "3"  # the older columns keep their meaning: they include the whole-sequence BGC
    assert (genome["no_bgc_detected"], genome["bgcs_detected"], genome["whole_sequence_bgc"], genome["classes_detected"], genome["genes_in_detected_bgcs"]) == ("yes", "0", "yes", "", "0")
    before_code = tuple(genome)[: -len(PROVENANCE_COLUMNS)]  # T645's provenance columns stay last
    assert before_code[-len(DETECTION_COLUMNS):] == DETECTION_COLUMNS and tuple(genome)[: len(GENOME_COLUMNS)] == GENOME_COLUMNS
    assert tuple(DETECTION_COLUMNS)[0] == "no_bgc_detected"
    written = json.loads((out / "S.json").read_text(encoding="utf-8"))
    assert final["no_bgc_detected"] is True and written["final_report"]["no_bgc_detected"] is True and validate(written, final_report_schema()) == []
    # the flag agrees with the consolidation's own record of the rule for a Gene Prediction input
    assert data["metadata"]["whole_starship_bgc"]["applied"] is True and (genome["no_bgc_detected"] == "yes") == data["metadata"]["whole_starship_bgc"]["applied"]
    assert "no_bgc_detected" in (out / "README.txt").read_text(encoding="utf-8") and "detection: the older counts" in (out / "README.txt").read_text(encoding="utf-8")


def test_a_detected_bgc_is_detected_and_an_evidence_only_prediction_is_not(tmp_path):
    detected = report(detectors=("f-BGM",), evidence=("CoreFinder",))  # CoreFinder at sequence scope is an annotator: only f-BGM detects
    detected["metadata"]["whole_starship_bgc"] = _rule(False)
    root = tree(tmp_path / "a", detected)
    final = export_final_output(root)
    genome = _rows(root / "h_final_output" / "S.genome_summary.tsv")[0]
    assert (genome["no_bgc_detected"], genome["bgcs_detected"], genome["whole_sequence_bgc"], genome["classes_detected"], genome["genes_in_detected_bgcs"]) == ("no", "1", "no", "Terpene=1", "1")
    assert final["no_bgc_detected"] is False and (genome["no_bgc_detected"] == "yes") == detected["metadata"]["whole_starship_bgc"]["applied"]
    only_evidence = report(evidence=("CoreFinder", "BiG-SCAPE"))  # no detector among the predictions: not detected, and not the whole-sequence BGC either
    assert detection_cells(only_evidence) == {"no_bgc_detected": "yes", "bgcs_detected": 0, "whole_sequence_bgc": "no", "classes_detected": "", "genes_in_detected_bgcs": 0}


def test_a_genome_with_no_bgc_is_no_bgc_detected():
    data = report(outside=False, step0=False, corefinder={})
    data["bgcs"] = []
    assert detection_cells(data) == {"no_bgc_detected": "yes", "bgcs_detected": 0, "whole_sequence_bgc": "no", "classes_detected": "", "genes_in_detected_bgcs": 0}


def test_the_starship_summary_carries_the_flag_first_among_the_new_columns(tmp_path):
    root = tree(tmp_path, _whole_sequence_report(), starbase=True)
    export_final_output(root)
    row = _rows(root / "h_final_output" / "S.starship_summary.tsv")[0]
    tail = (*GENE_COVERAGE_COLUMNS[1:], *STARSHIP_DETECTION_COLUMNS)  # genes_kept is Gene Prediction's own column; the coverage columns, then the detection ones
    before_code = tuple(row)[: -(1 + len(PROVENANCE_COLUMNS))]  # T645: funsuite_version and the provenance columns stay last
    assert before_code[-len(tail):] == tail and STARSHIP_DETECTION_COLUMNS[0] == "no_bgc_detected" and "genes_in_detected_bgcs" not in row
    assert (row["bgc_count"], row["no_bgc_detected"], row["bgcs_detected"], row["whole_sequence_bgc"], row["classes_detected"]) == ("1", "yes", "0", "yes", "")
    assert row["bgc_classes"] == "Other"  # the older column keeps its meaning: it includes the whole-sequence BGC
