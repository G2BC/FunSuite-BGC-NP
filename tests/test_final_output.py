"""T620 part (c): ``h_final_output/`` built from a tiny synthetic merged report; round trip and schema (no tool runs)."""

from __future__ import annotations

import csv
import hashlib
import json
from pathlib import Path

import pytest

from funsuite_bgc_np.final_output import (
    BGC_SUMMARY_COLUMNS,
    FinalOutputError,
    export_final_output,
    final_report_schema,
)
from funsuite_bgc_np.results_layout import FOLDERS, ResultsLayout, migrate_tree


def _report() -> dict:
    gene = {"locus_tag": "S_g1", "start": 1, "end": 90, "strand": 1, "annotation": {"role": "tailoring", "level": "E3", "ec": ["EC:1.1.1.1"], "flags": [{"flag": "x"}], "product": "p"}}
    bgc = {
        "consolidated_id": "BGC_001", "scaffold": "S", "consensus_class": "NRPS", "consensus_tier": "High", "max_start": 1, "max_end": 90,
        "genes": [gene], "tool_predictions": [{"tool_name": "antiSMASH"}], "core": {"start": 1, "end": 90, "status": "ok"},
        "annotation": {"bgc_id": "B1", "tools_run": ["antismash_harvest"], "method": "funsuite-heuristic:annotation-reconcile", "role_counts": {"tailoring": 1, "other": 0}, "level_counts": {"E3": 1},
                       "curated_match": {"label": "S1", "label_name": "same_cluster", "known_cluster": "curated_match", "best": {"record_id": "R1"}}},
        "structure_prediction": {"structure_route": "A_ASSEMBLE", "structure_source": "assembled", "predicted_structure_smiles": "CC"},
        "chemical_classification": {"classyfire_class": "Peptides"}, "bioactivity_properties": {"molecular_weight": 30.07, "qed": 0.4},
    }
    return {"sample_id": "S", "organism": "A b", "tax_id": "taxon:1", "tier_summary": {"High": 1, "Medium": 0, "Low": 0}, "class_summary": {"NRPS": 1},
            "bgcs": [bgc], "starfish_captains": [], "metadata": {"step_status": {"bgc_mining": {"level": "complete", "method": "funsuite-heuristic:step-status", "unit": "tool_run", "summary": "s", "tools": []}}}}


def _tree(tmp_path: Path) -> Path:
    root = tmp_path / "S"
    (root / "merged").mkdir(parents=True)
    (root / "merged" / "fungi_bgc_merged.json").write_text(json.dumps(_report()), encoding="utf-8")
    (root / "chemical_structure").mkdir()
    join = {"entries": [{"bgc_id": "BGC_001", "structure_of_record": {"basis": "curated", "reason": "S1", "compound_names": ["gliotoxin"]},
                         "curated_structures": [{"name": "gliotoxin", "key": "k", "smiles": "CCO", "label": "S1", "record_id": "R1", "structure_origin": "curated:mibig:BGC1"}]}]}
    (root / "chemical_structure" / "structure_of_record.json").write_text(json.dumps(join), encoding="utf-8")
    return root


def _rows(path: Path) -> list[dict[str, str]]:
    with open(path, encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle, delimiter="\t"))


def test_round_trip_numbers_equal_the_report(tmp_path):
    root = _tree(tmp_path)
    final = export_final_output(root)
    out = root / "h_final_output"
    report = json.loads((out / "S.json").read_text(encoding="utf-8"))
    bgc = report["bgcs"][0]
    row = _rows(out / "S.bgc_summary.tsv")[0]
    assert tuple(row) == BGC_SUMMARY_COLUMNS
    assert (row["genes"], row["curated_label"], row["curated_compounds"], row["structure_of_record"]) == (str(len(bgc["genes"])), "S1", "gliotoxin", "curated")
    assert (row["tools"], row["evidence_tools"]) == ("antiSMASH", "")
    assert float(row["molecular_weight"]) == bgc["bioactivity_properties"]["molecular_weight"]
    assert row["annotation_role_counts"] == "tailoring=1"
    assert [r["basis"] for r in _rows(out / "S.compounds.tsv")] == ["curated", "predicted"]
    assert _rows(out / "S.genes.tsv")[0]["ec"] == "EC:1.1.1.1"
    genome = _rows(out / "S.genome_summary.tsv")
    assert len(genome) == 1 and genome[0]["bgcs"] == "1" and genome[0]["known_cluster_counts"] == "curated_match=1"
    assert report["final_report"] == final


def test_manifest_lists_every_file_with_its_sha256(tmp_path):
    root = _tree(tmp_path)
    export_final_output(root)
    out = root / "h_final_output"
    manifest = _rows(out / "manifest.tsv")
    assert {m["file"] for m in manifest} == {p.name for p in out.iterdir()} - {"manifest.tsv"}
    for m in manifest:
        assert hashlib.sha256((out / m["file"]).read_bytes()).hexdigest() == m["sha256"]


def test_final_json_matches_the_schema_envelope(tmp_path):
    # jsonschema is not a declared dependency: the envelope is checked by hand against the shipped schema's own lists
    root = _tree(tmp_path)
    export_final_output(root)
    report = json.loads((root / "h_final_output" / "S.json").read_text(encoding="utf-8"))
    schema = final_report_schema()
    for key in schema["required"]:
        assert key in report
    block = report["final_report"]
    for key in schema["properties"]["final_report"]["required"]:
        assert key in block
    assert block["schema_version"] == schema["properties"]["final_report"]["properties"]["schema_version"]["const"]
    for entry in block["files"]:
        assert set(schema["properties"]["final_report"]["properties"]["files"]["items"]["required"]) <= set(entry)


def test_layout_two_tree_and_missing_report(tmp_path):
    root = _tree(tmp_path)
    migrate_tree(root)
    assert ResultsLayout(root).version == 2
    export_final_output(root)
    assert (root / FOLDERS["final"] / "S.genome_summary.tsv").is_file()
    with pytest.raises(FinalOutputError, match="merge-reports"):
        export_final_output(tmp_path / "nothing")


def test_clean_gff3_is_what_gff3_1_26_accepts():
    from funsuite_bgc_np.final_output import clean_gff3

    text = "##gff-version 3\n##species A b\nS\tsrc\tgene_cluster\t1\t90\t.\t+\t.\tID=B;tools=;note=x\n"
    cleaned = clean_gff3(text, {"S": 90}).splitlines()
    assert cleaned[:2] == ["##gff-version 3", "##sequence-region S 1 90"]
    assert cleaned[-1] == "S\tsrc\tgene_cluster\t1\t90\t.\t+\t.\tID=B;note=x"  # the empty tools= is gone


def test_gene_lines_give_every_gene_its_mrna_exons_and_phased_cds():
    from Bio.Seq import Seq
    from Bio.SeqFeature import CompoundLocation, FeatureLocation, SeqFeature
    from Bio.SeqRecord import SeqRecord

    from funsuite_bgc_np.final_gff3 import gene_lines, phases

    def feature(kind, parts, strand, **q):
        location = [FeatureLocation(a - 1, b, strand=strand) for a, b in parts]
        return SeqFeature(location[0] if len(location) == 1 else CompoundLocation(location), type=kind, qualifiers={k: [v] for k, v in q.items()})

    record = SeqRecord(Seq("A" * 400), id="S")
    for kind, parts, strand, tag in (("gene", [(10, 100)], 1, "g1"), ("mRNA", [(10, 40), (61, 100)], 1, "g1"), ("CDS", [(10, 40), (61, 100)], 1, "g1"),
                                     ("gene", [(200, 300)], -1, "g2"), ("CDS", [(200, 250), (261, 300)], -1, "g2")):
        extra = {"codon_start": "1", "product": "p", "fs_role": "tailoring"} if kind == "CDS" and tag == "g1" else {"codon_start": "1"} if kind == "CDS" else {}
        record.features.append(feature(kind, parts, strand, locus_tag=tag, **extra))
    rows = [line.split("\t") for line in gene_lines(record, {"g1": ["BGC_1"]})]
    assert [r[2] for r in rows] == ["gene", "mRNA", "exon", "exon", "CDS", "CDS", "gene", "mRNA", "exon", "exon", "CDS", "CDS"]
    assert "bgc=BGC_1" in rows[0][8] and "fs_role=tailoring" in rows[4][8] and "fs_role" not in rows[5][8]  # the summary once, on the first segment
    assert [r[7] for r in rows if r[2] == "CDS"][:2] == ["0", "2"]  # 31 nt in the first exon: two more bases finish its last codon
    minus = [r for r in rows[6:] if r[2] == "CDS"]
    assert [(r[3], r[4], r[6]) for r in minus] == [("261", "300", "-"), ("200", "250", "-")]  # transcription order on the minus strand
    assert phases([(1, 31, 1), (50, 80, 1)]) == [0, 2] and phases([(1, 30, 1)], codon_start=2) == [1]
    # T628: a gene that is a Starship component says its family and state on its gene line and the first CDS line; the note of a degraded one only on the CDS
    said = {"g1": {"starship_component": "tyr:SC001", "starship_component_state": "disrupted", "starship_component_note": "Starship component tyr (SC001) is disrupted: x"}}
    rows = [line.split("\t") for line in gene_lines(record, {"g1": ["BGC_1"]}, starship=said)]
    assert "starship_component=tyr:SC001;starship_component_state=disrupted" in rows[0][8] and "starship_component_note" not in rows[0][8]
    assert "starship_component_note=Starship component tyr (SC001) is disrupted" in rows[4][8] and "starship_component" not in rows[5][8] and "starship_component" not in rows[6][8]


def test_the_final_json_is_valid_against_the_whole_schema_and_the_validator_catches_a_broken_block(tmp_path):
    """T623: the schema pins the step blocks as well as the envelope; ``jsonschema`` is no dependency, ``json_schema_lite`` checks the subset the schema uses."""
    import copy

    from funsuite_bgc_np.json_schema_lite import validate

    root = _tree(tmp_path)
    export_final_output(root)
    report = json.loads((root / "h_final_output" / "S.json").read_text(encoding="utf-8"))
    schema = final_report_schema()
    assert validate(report, schema) == []
    broken = copy.deepcopy(report)
    broken["bgcs"][0].pop("consensus_tier")
    broken["final_report"]["schema_version"] = "2"
    broken["metadata"].setdefault("step_status", {})["bgc_mining"] = {"level": "fine", "method": "x", "unit": "tool_run", "summary": "s", "tools": []}
    problems = validate(broken, schema)
    assert any("consensus_tier" in p for p in problems) and any("schema_version" in p for p in problems) and any("level" in p for p in problems), problems
    with pytest.raises(ValueError, match="does not implement"):
        validate({}, {"type": "object", "oneOf": []})


def test_tools_are_the_detectors_and_evidence_tools_the_annotators():
    """T643: ``tools`` read the key ``tool`` (the record says ``tool_name``) and was empty for every BGC; it is the set of ``metadata.tools``, annotators apart."""
    from funsuite_bgc_np.consolidation.models import detector_tool_names
    from funsuite_bgc_np.final_output import bgc_summary_rows

    corefinder = {"tool_name": "CoreFinder", "metadata": {"scope": "whole_sequence"}}
    bgc = {"consolidated_id": "B1", "tool_predictions": [{"tool_name": "f-BGM"}, {"tool_name": "antiSMASH"}, {"tool_name": "f-BGM"}, corefinder, {"tool_name": "BiG-SCAPE"}],
           "metadata": {"tools": ["antiSMASH", "f-BGM"], "tool_count": 2}}
    evidence_only = {"consolidated_id": "B2", "tool_predictions": [], "metadata": {"corefinder_evidence": {"raw_class": "Terpene"}}}
    nothing = {"consolidated_id": "B3"}
    rows = {r["bgc_id"]: r for r in bgc_summary_rows({"sample_id": "S", "bgcs": [bgc, evidence_only, nothing]}, {})}
    assert rows["B1"]["tools"] == "antiSMASH;f-BGM" == ";".join(bgc["metadata"]["tools"]) == ";".join(detector_tool_names(p["tool_name"] for p in bgc["tool_predictions"]))
    assert rows["B1"]["evidence_tools"] == "BiG-SCAPE;CoreFinder"
    assert (rows["B2"]["tools"], rows["B2"]["evidence_tools"]) == ("", "CoreFinder")  # CoreFinder kept as evidence only (T611): no prediction, still an annotator
    assert (rows["B3"]["tools"], rows["B3"]["evidence_tools"]) == ("", "")
