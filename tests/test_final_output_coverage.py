"""T638: a Gene Prediction run records and checks that every gene Gene Prediction kept is annotated (BGC Annotate) and exported; a shortfall is ``degraded`` (the user's decision of 2026-11-01).
CoreFinder's label is no part of the check (T823): it reads the cluster GenBank of a BGC a detector called, so a gene outside every BGC has none; the record counts the genes it labelled.

A tiny synthetic Gene Prediction sample (``final_genes_testkit``); the GenBank and GFF3 are read back, so a gene that the writer left bare is caught. No tool runs."""

from __future__ import annotations

import csv
import json
from pathlib import Path

from final_genes_testkit import report, tree

from funsuite_bgc_np import cli, final_genes
from funsuite_bgc_np.final_output import export_final_output, final_report_schema
from funsuite_bgc_np.json_schema_lite import validate

COUNTS = ("step2_annotated", "genes_tsv", "gbk_annotated", "gff3_annotated")


def _rows(path: Path) -> list[dict[str, str]]:
    with open(path, encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle, delimiter="\t"))


def _export(tmp_path: Path, data: dict | None = None, **kwargs) -> tuple[Path, dict]:
    root = tree(tmp_path, data, **kwargs)
    return root, export_final_output(root)


def test_a_complete_step0_tree_is_complete_everywhere(tmp_path):
    root, final = _export(tmp_path)
    coverage = final["gene_coverage"]
    assert coverage["step0_kept"] == 3 and [coverage[c] for c in COUNTS] == [3] * 4
    assert coverage["complete"] is True and coverage["status"] == "complete" and all(v == [] for v in coverage["missing"].values())
    # CoreFinder read the BGC's cluster only: one of the three genes carries its label, and that is no shortfall
    assert coverage["corefinder_labelled"] == 1 and "corefinder_reasons" not in coverage and "corefinder_labelled" not in coverage["missing"]
    assert coverage["summary"].startswith("Gene coverage complete: all 3 gene(s)") and "CoreFinder labelled 1 of them" in coverage["summary"]
    out = root / "h_final_output"
    genome = _rows(out / "S.genome_summary.tsv")[0]
    assert (genome["genes_kept"], genome["genes_annotated"], genome["genes_corefinder_labelled"], genome["gene_coverage_complete"]) == ("3", "3", "1", "true")
    written = json.loads((out / "S.json").read_text(encoding="utf-8"))
    assert written["final_report"]["gene_coverage"] == coverage
    assert validate(written, final_report_schema()) == []
    readme = (out / "README.txt").read_text(encoding="utf-8")
    assert "gene_coverage (final_report.gene_coverage" in readme and "This run: Gene coverage complete" in readme
    assert "gene_coverage_complete" in readme.split("genome_summary columns: ")[1].splitlines()[0]
    assert cli.main(["export", str(root)]) == 0  # nothing to say: exit 0, no coverage line


def test_one_gene_without_its_annotation_degrades_the_output_and_names_the_locus_tag(tmp_path, capsys):
    root, final = _export(tmp_path, report(drop_annotation="S_g3"))
    coverage = final["gene_coverage"]
    assert coverage["step0_kept"] == 3 and coverage["step2_annotated"] == 2 and coverage["genes_tsv"] == 3 and coverage["gbk_annotated"] == 2 and coverage["gff3_annotated"] == 2
    assert coverage["corefinder_labelled"] == 1  # the label is recorded (S_g1's); the summary is what is missing
    assert coverage["missing"]["step2_annotated"] == coverage["missing"]["gbk_annotated"] == coverage["missing"]["gff3_annotated"] == ["S_g3"]
    assert coverage["missing"]["genes_tsv"] == [] and coverage["complete"] is False and coverage["status"] == "degraded" == final_genes.GENE_COVERAGE_SHORTFALL_LEVEL
    assert "Missing: step2_annotated, gbk_annotated, gff3_annotated: S_g3." in coverage["summary"]  # the counts that lack the same gene are named once
    out = root / "h_final_output"
    assert _rows(out / "S.genome_summary.tsv")[0]["gene_coverage_complete"] == "false" and (out / "S.gbk").is_file() and (out / "S.gff3").is_file()  # every file is still written
    assert cli.main(["export", str(root)]) == 0  # a degraded step is not a failure: exit 0 (the exit codes are unchanged)
    line = capsys.readouterr().out.strip().splitlines()[-1]
    assert line.startswith("⚠ Final output degraded — Gene coverage incomplete: of the 3 gene(s) Gene Prediction kept") and "S_g3" in line
    assert final_genes.coverage_line(coverage) == line


def test_the_summary_names_a_few_tags_and_the_record_all_of_them():
    many = [f"S_g{n:03d}" for n in range(30)]
    assert final_genes._named(many) == ", ".join(many[:8]) + " and 22 more"
    assert final_genes._named(many[:3]) == ", ".join(many[:3])


def test_the_genes_a_report_does_not_list_are_the_ones_missing_from_every_file(tmp_path):
    """The shortfall T636 closed, kept as a test: a Gene Prediction report that records no genes outside the BGCs exports the BGC gene alone, and the 2 others are named in four counts."""
    _, final = _export(tmp_path, report(outside=False))
    coverage = final["gene_coverage"]
    assert [coverage[c] for c in COUNTS] == [1, 1, 1, 1] and coverage["status"] == "degraded"
    assert all(coverage["missing"][c] == ["S_g2", "S_g3"] for c in COUNTS)


def test_a_corefinder_that_did_not_run_is_no_shortfall(tmp_path):
    """CoreFinder is opt-in (T823): a Starship it was not asked about, or that has no BGC, is complete with no label at all."""
    data = report(corefinder={})
    for gene in [*data["bgcs"][0]["genes"], *data["genes_outside_bgcs"]]:
        gene["annotations"] = {}
    _, final = _export(tmp_path / "off", data)
    coverage = final["gene_coverage"]
    assert coverage["corefinder_labelled"] == 0 and coverage["step2_annotated"] == 3 and coverage["complete"] is True and coverage["status"] == "complete"
    assert "CoreFinder labelled 0 of them" in coverage["summary"]
    _, no_bgc = _export(tmp_path / "no_bgc", report(with_bgc=False))  # a Starship no detector called: every gene outside, none labelled, complete
    assert no_bgc["gene_coverage"]["complete"] is True and no_bgc["gene_coverage"]["corefinder_labelled"] == 0 and no_bgc["no_bgc_detected"] is True


def test_a_missing_step0_report_cannot_be_checked(tmp_path):
    _, final = _export(tmp_path, step0_genes=None)
    coverage = final["gene_coverage"]
    assert coverage["step0_kept"] is None and coverage["complete"] is False and coverage["status"] == "degraded" and "cannot be checked" in coverage["summary"]
    assert [coverage[c] for c in COUNTS] == [3] * 4  # the counts of what is there, set against nothing
    assert validate(coverage, {"$ref": "#/$defs/geneCoverage", "$defs": final_report_schema()["$defs"]}) == []  # step0_kept null is part of the contract


def test_a_genome_input_writes_no_gene_coverage(tmp_path):
    data = report(outside=False, step0=False, corefinder={})
    root, final = _export(tmp_path, data, step0_genes=None)
    assert "gene_coverage" not in final
    genome = _rows(root / "h_final_output" / "S.genome_summary.tsv")[0]
    assert (genome["genes_kept"], genome["genes_annotated"], genome["genes_corefinder_labelled"], genome["gene_coverage_complete"]) == ("", "", "", "")
    assert "gene_coverage: not applicable" in (root / "h_final_output" / "README.txt").read_text(encoding="utf-8")
    assert cli.main(["export", str(root)]) == 0


def test_the_schema_catches_a_broken_coverage_block(tmp_path):
    _, final = _export(tmp_path)
    broken = {**final["gene_coverage"], "status": "fine"}
    broken.pop("missing")
    problems = validate(broken, {"$ref": "#/$defs/geneCoverage", "$defs": final_report_schema()["$defs"]})
    assert any("status" in p for p in problems) and any("missing" in p for p in problems), problems
