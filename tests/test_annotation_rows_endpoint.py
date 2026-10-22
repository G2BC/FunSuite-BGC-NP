"""T350 (decision 42, option B): BGC Annotate's BGC-level evidence rows are not in the dataset, one BGC's are served.

``GET /api/results`` leaves ``context_rows`` out of every BGC's ``annotation`` (and so does a web job's write of the merged
dataset into ``consolidated/fungi_bgc_consolidated.json``); ``GET /api/results/annotation-context?sample=&bgc=`` gives one
BGC's rows from the sample's ``bgc_annotate/bgc_annotate.json``. The checks every endpoint of the family shares live in
``FunSuiteServerHandler._handle_annotation_rows`` and are tested once here, through the registry card T352 adds its second
endpoint to. Every record is synthetic (``tests/test_annotation_contract.py``'s builders); no tool ran.
"""

from __future__ import annotations

import json
import os
import threading
import urllib.error
import urllib.parse
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path
from typing import Any

import pytest
from test_annotation_contract import bgc_row, bgc_summary, gene_summary, report, unknown_gene

from funsuite_bgc_np import step_reports
from funsuite_bgc_np.consolidation import models
from funsuite_bgc_np.pipeline_steps import CHEMICAL_STRUCTURE
from funsuite_bgc_np.server import FunSuiteServerHandler, JobManager
from funsuite_bgc_np.server.annotation_rows import (
    ANNOTATION_ROWS_ENDPOINTS,
    MAX_BGC_ID_CHARS,
    AnnotationRowsRefused,
    bgc_context_rows,
    tree_file,
)
from funsuite_bgc_np.server.pipeline_runner import enrich_consolidated_json, load_merged_dataset

BGC = "BGC_001_NC_007199.1"
ENDPOINT = "/api/results/annotation-context"


def _rows() -> list[models.AnnotationEvidence]:
    return [
        bgc_row(),
        bgc_row(
            annotator="antismash_harvest",
            tool="antiSMASH",
            tool_version="8.0.4",
            method="upstream:antiSMASH@8.0.4",
            feature_type="mibig_similarity",
            feature_id="BGC0000001",
            feature_label="a known cluster",
            score=0.8,
            score_kind="similarity",
            level_hint="E4",
        ),
    ]


def _tree(root: Path, name: str = "NC_007199.1", *, rows: list[models.AnnotationEvidence] | None = None) -> Path:
    """A sample with the BGC Mining dataset of ``test_annotation_contract`` and a BGC Annotate report holding ``rows``."""
    held = _rows() if rows is None else rows
    sample = root / name
    genes = [
        {"locus_tag": tag, "start": start, "end": start + 900, "strand": 1, "origins": []}
        for tag, start in (("AFUA_6G08470", 1000), ("AFUA_6G08480", 2000))
    ]
    dataset = {
        "sample_id": name,
        "created_at": "2026-10-19T00:00:00Z",
        "bgcs": [
            {
                "consolidated_id": BGC, "scaffold": "NC_007199.1", "consensus_class": "PKS", "consensus_tier": "Low",
                "max_start": 1000, "max_end": 2900, "genes": genes, "tool_predictions": [], "mobilome": {"nearest_captain": None},
            }
        ],
    }
    (sample / "consolidated").mkdir(parents=True)
    (sample / step_reports.BGC_MINING_REPORT).write_text(json.dumps(dataset), encoding="utf-8")
    (sample / "bgc_annotate").mkdir()
    data = report(
        genes=[gene_summary(), unknown_gene()],
        bgcs=[bgc_summary(context_rows={row.evidence_id: row.model_dump() for row in held})],
    )
    (sample / step_reports.BGC_ANNOTATE_REPORT).write_text(json.dumps(data), encoding="utf-8")
    return sample


@pytest.fixture
def server(tmp_path):
    dist_dir = tmp_path / "dist"
    dist_dir.mkdir()
    (dist_dir / "index.html").write_text("<html></html>", encoding="utf-8")
    results_dir = tmp_path / "results"
    results_dir.mkdir()
    upload_dir = tmp_path / "uploads"
    upload_dir.mkdir()
    jm = JobManager()

    def handler(*args, **kwargs):
        return FunSuiteServerHandler(*args, dist_dir=dist_dir, results_dir=results_dir, upload_dir=upload_dir, job_manager=jm, **kwargs)

    httpd = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{httpd.server_address[1]}", results_dir
    httpd.shutdown()
    httpd.server_close()


def _get(url: str, headers: dict[str, str] | None = None) -> tuple[int, dict[str, Any], Any]:
    request = urllib.request.Request(url, headers=headers or {})
    try:
        response = urllib.request.urlopen(request)
    except urllib.error.HTTPError as err:
        response = err
    with response:
        return response.getcode(), json.loads(response.read().decode("utf-8")), response.headers


def _ask(base: str, sample: str, bgc: str = BGC, path: str = ENDPOINT, **extra: str) -> tuple[int, dict[str, Any], Any]:
    query = {"sample": sample, "bgc": bgc, **extra}
    return _get(f"{base}{path}?{urllib.parse.urlencode(query)}")


def _snapshot(root: Path) -> dict[str, bytes]:
    return {str(p.relative_to(root)): p.read_bytes() for p in sorted(root.rglob("*")) if p.is_file()}


# --------------------------------------------------------------------------- the dataset leaves the rows out


class TestTheDatasetLeavesTheRowsOut:
    def test_the_one_field_the_dataset_does_not_carry(self):
        assert models.BGC_ANNOTATION_NOT_IN_DATASET == {"context_rows"}
        assert models.BGC_ANNOTATION_NOT_IN_DATASET <= set(models.BgcAnnotationSummary.model_fields)

    def test_the_merge_places_every_other_field_of_the_summary_and_no_row(self, tmp_path):
        sample = _tree(tmp_path)
        enrichment = load_merged_dataset(sample / step_reports.BGC_MINING_REPORT)
        assert enrichment.failures == [] and enrichment.warnings == []
        annotation = enrichment.data["bgcs"][0]["annotation"]
        assert "context_rows" not in annotation
        assert set(annotation) == set(models.BgcAnnotationSummary.model_fields) - models.BGC_ANNOTATION_NOT_IN_DATASET
        # the rest of the block is the report's, unchanged
        reported = json.loads((sample / step_reports.BGC_ANNOTATE_REPORT).read_text(encoding="utf-8"))["bgcs"][0]
        expected = models.BgcAnnotationSummary.model_validate(reported).model_dump(mode="json", exclude=models.BGC_ANNOTATION_NOT_IN_DATASET)
        assert annotation == expected and annotation["tools_run"] == reported["tools_run"]
        # and the genes' blocks are untouched by it
        assert [g["annotation"]["level"] for g in enrichment.data["bgcs"][0]["genes"]] == ["E3", "E5"]

    def test_what_the_web_receives_still_validates_as_the_consolidated_contract(self, tmp_path):
        enrichment = load_merged_dataset(_tree(tmp_path) / step_reports.BGC_MINING_REPORT)
        bgc = models.ConsolidatedBGC.model_validate(enrichment.data["bgcs"][0])
        assert bgc.annotation is not None and bgc.annotation.context_rows == {}  # "not carried", never read from a dataset

    def test_the_dataset_is_much_smaller_without_them(self, tmp_path):
        many = [
            bgc_row(feature_id=f"BGC{n:07d}", feature_type="mibig_similarity", annotator="antismash_harvest", tool="antiSMASH",
                    tool_version="8.0.4", method="upstream:antiSMASH@8.0.4", level_hint="E4", feature_label="x" * 80)
            for n in range(300)
        ]
        sample = _tree(tmp_path, rows=many)
        report_size = (sample / step_reports.BGC_ANNOTATE_REPORT).stat().st_size
        served = json.dumps(load_merged_dataset(sample / step_reports.BGC_MINING_REPORT).data)
        assert len(served) < report_size / 10

    def test_a_web_jobs_write_of_the_dataset_leaves_them_out_and_the_report_keeps_them(self, tmp_path):
        sample = _tree(tmp_path)
        consolidated = sample / step_reports.BGC_MINING_REPORT
        report_bytes = (sample / step_reports.BGC_ANNOTATE_REPORT).read_bytes()
        enrichment = enrich_consolidated_json(consolidated)
        assert enrichment.failures == [] and enrichment.save_error is None
        written = json.loads(consolidated.read_text(encoding="utf-8"))
        assert "context_rows" not in written["bgcs"][0]["annotation"]
        assert written["bgcs"][0]["annotation"]["bgc_id"] == BGC
        assert (sample / step_reports.BGC_ANNOTATE_REPORT).read_bytes() == report_bytes
        assert len(json.loads(report_bytes)["bgcs"][0]["context_rows"]) == 2

    def test_the_results_endpoint_serves_it_without_them(self, server, tmp_path):
        base, results_dir = server
        _tree(results_dir)
        status, data, _ = _get(f"{base}/api/results?sample=NC_007199.1")
        assert status == 200 and "context_rows" not in data["bgcs"][0]["annotation"]
        assert data["bgcs"][0]["annotation"]["tools_run"] == ["antismash_harvest"]


# --------------------------------------------------------------------------- the endpoint


class TestTheContextRowsEndpoint:
    def test_it_gives_the_reports_rows_of_the_bgc_by_evidence_id(self, server):
        base, results_dir = server
        sample = _tree(results_dir)
        before = _snapshot(sample)
        status, data, headers = _ask(base, "NC_007199.1")
        assert status == 200 and headers.get_content_type() == "application/json"
        held = json.loads((sample / step_reports.BGC_ANNOTATE_REPORT).read_text(encoding="utf-8"))["bgcs"][0]["context_rows"]
        assert data["context_rows"] == held and data["count"] == 2 == len(held)
        assert list(data["context_rows"]) == list(held)  # the report's order
        assert (data["sample"], data["bgc_id"], data["source"]) == ("NC_007199.1", BGC, "bgc_annotate/bgc_annotate.json")
        for evidence_id, row in data["context_rows"].items():
            assert row["evidence_id"] == evidence_id and row["bgc_id"] == BGC and row["locus_tag"] is None
            models.AnnotationEvidence.model_validate(row)  # every field of the row, as the contract declares it
        assert _snapshot(sample) == before  # reading writes nothing

    def test_a_bgc_with_no_row_is_an_empty_answer_not_an_error(self, server):
        base, results_dir = server
        _tree(results_dir, rows=[])
        status, data, _ = _ask(base, "NC_007199.1")
        assert status == 200 and data["count"] == 0 and data["context_rows"] == {}

    def test_no_cors_header_is_sent(self, server):
        base, results_dir = server
        _tree(results_dir)
        _, _, headers = _ask(base, "NC_007199.1")
        assert not [name for name in headers if name.lower().startswith("access-control-")]

    def test_a_host_that_is_not_loopback_is_refused_like_every_route(self, server):
        base, results_dir = server
        _tree(results_dir)
        status, data, _ = _get(f"{base}{ENDPOINT}?sample=NC_007199.1&bgc={BGC}", headers={"Host": "evil.example"})
        assert status == 403 and "refused" in data["error"]

    @pytest.mark.parametrize("sample", ["", "..", ".", ".hidden", "a/b", "a\\b","../NC_007199.1", " NC_007199.1", "NC_007199.1 ", "a\x01b"])
    def test_a_sample_that_is_not_a_plain_name_is_a_400_and_nothing_outside_the_root_is_read(self, server, sample):
        base, results_dir = server
        _tree(results_dir)
        status, data, _ = _ask(base, sample)
        assert status == 400 and "'sample'" in data["error"] and data["status"] == 400

    def test_a_missing_sample_parameter_is_a_400(self, server):
        base, results_dir = server
        _tree(results_dir)
        status, data, _ = _get(f"{base}{ENDPOINT}?bgc={BGC}")
        assert status == 400 and "'sample'" in data["error"]

    @pytest.mark.parametrize("bgc", ["", "x" * (MAX_BGC_ID_CHARS + 1)])
    def test_a_bgc_that_is_empty_or_too_long_is_a_400(self, server, bgc):
        base, results_dir = server
        _tree(results_dir)
        status, data, _ = _ask(base, "NC_007199.1", bgc)
        assert status == 400 and "'bgc'" in data["error"]

    def test_a_missing_bgc_parameter_is_a_400(self, server):
        base, results_dir = server
        _tree(results_dir)
        status, data, _ = _get(f"{base}{ENDPOINT}?sample=NC_007199.1")
        assert status == 400 and "'bgc'" in data["error"]

    def test_a_sample_is_matched_by_its_exact_directory_name(self, server):
        base, results_dir = server
        _tree(results_dir)
        for name in ("NC_007199", "nc_007199.1", "NC_007199.1_genomic", "NC_00719"):
            status, data, _ = _ask(base, name)
            assert status == 404 and f"No results directory found for sample '{name}'" in data["error"], name

    def test_a_sample_whose_step_has_not_run_is_a_404_that_says_so(self, server):
        base, results_dir = server
        sample = _tree(results_dir)
        (sample / step_reports.BGC_ANNOTATE_REPORT).unlink()
        status, data, _ = _ask(base, "NC_007199.1")
        assert status == 404 and "has no BGC Annotate report" in data["error"] and "has not run" in data["error"]

    def test_a_bgc_the_report_does_not_hold_is_a_404_naming_it(self, server):
        base, results_dir = server
        _tree(results_dir)
        status, data, _ = _ask(base, "NC_007199.1", "BGC_999_NC_007199.1")
        assert status == 404 and "BGC_999_NC_007199.1" in data["error"] and "Re-run BGC Annotate" in data["error"]

    def test_a_tree_from_before_the_five_step_layout_is_a_409_with_the_one_message(self, server):
        base, results_dir = server
        sample = _tree(results_dir)
        old, _ = step_reports.PRE_FIVE_STEP_REPORTS[CHEMICAL_STRUCTURE]  # the name before the renumbering, never spelled here
        (sample / old).parent.mkdir()
        (sample / old).write_text("{}", encoding="utf-8")
        status, data, _ = _ask(base, "NC_007199.1")
        assert status == 409 and "predates the five-step layout" in data["error"] and "re-run the pipeline on this sample" in data["error"]

    @pytest.mark.parametrize("text", ["{ not json", "[]", json.dumps({"bgcs": "none"}), "��"])
    def test_a_report_that_cannot_be_read_is_a_500_that_names_it(self, server, caplog, text):
        base, results_dir = server
        sample = _tree(results_dir)
        (sample / step_reports.BGC_ANNOTATE_REPORT).write_text(text, encoding="utf-8")
        with caplog.at_level("ERROR"):
            status, data, _ = _ask(base, "NC_007199.1")
        assert status == 500 and "bgc_annotate.json" in data["error"] and "Re-run BGC Annotate" in data["error"]
        assert any("bgc_annotate.json" in r.getMessage() and r.levelname == "ERROR" for r in caplog.records)

    def test_a_bgc_summary_that_breaks_the_contract_is_a_500_not_rows(self, server):
        base, results_dir = server
        sample = _tree(results_dir)
        path = sample / step_reports.BGC_ANNOTATE_REPORT
        data = json.loads(path.read_text(encoding="utf-8"))
        row = next(iter(data["bgcs"][0]["context_rows"].values()))
        data["bgcs"][0]["context_rows"] = {"wrong-id": row}
        path.write_text(json.dumps(data), encoding="utf-8")
        status, answer, _ = _ask(base, "NC_007199.1")
        assert status == 500 and "breaks the BGC Annotate contract" in answer["error"]

    def test_a_report_that_is_a_link_out_of_the_tree_is_not_followed(self, server, tmp_path):
        base, results_dir = server
        sample = _tree(results_dir)
        outside = tmp_path / "elsewhere.json"
        outside.write_bytes((sample / step_reports.BGC_ANNOTATE_REPORT).read_bytes())
        (sample / step_reports.BGC_ANNOTATE_REPORT).unlink()
        os.symlink(outside, sample / step_reports.BGC_ANNOTATE_REPORT)
        status, data, _ = _ask(base, "NC_007199.1")
        assert status == 403 and "outside the sample's results tree" in data["error"]

    def test_a_report_directory_that_is_a_link_out_of_the_tree_is_not_followed(self, server, tmp_path):
        base, results_dir = server
        sample = _tree(results_dir)
        moved = tmp_path / "moved_bgc_annotate"
        (sample / "bgc_annotate").rename(moved)
        os.symlink(moved, sample / "bgc_annotate")
        status, data, _ = _ask(base, "NC_007199.1")
        assert status == 403 and "outside the sample's results tree" in data["error"]

    def test_a_link_to_a_file_inside_the_tree_is_followed(self, server):
        base, results_dir = server
        sample = _tree(results_dir)
        real = sample / "bgc_annotate" / "copy.json"
        (sample / step_reports.BGC_ANNOTATE_REPORT).rename(real)
        os.symlink("copy.json", sample / step_reports.BGC_ANNOTATE_REPORT)
        status, data, _ = _ask(base, "NC_007199.1")
        assert status == 200 and data["count"] == 2

    def test_a_sample_directory_that_is_itself_a_link_is_served(self, server, tmp_path):
        """A results tree may be a link to a bigger disk (T138): the tree is the link's target."""
        base, results_dir = server
        real = _tree(tmp_path / "bigger_disk", "NC_007199.1")
        os.symlink(real, results_dir / "linked")
        status, data, _ = _ask(base, "linked")
        assert status == 200 and data["sample"] == "linked" and data["count"] == 2


# --------------------------------------------------------------------------- the pattern T352 reuses


class TestTheEndpointPattern:
    def test_the_registry_holds_the_context_endpoint_and_its_loader(self):
        assert ANNOTATION_ROWS_ENDPOINTS == {ENDPOINT: bgc_context_rows}

    def test_a_second_endpoint_added_to_the_registry_gets_every_shared_check(self, server, monkeypatch):
        """What card T352 does: a loader and a row in the registry; the handler's checks come with it."""
        base, results_dir = server
        sample = _tree(results_dir)
        seen: list[tuple[str, str]] = []

        def evidence(sample_dir: Path, bgc_id: str) -> dict[str, Any]:
            seen.append((sample_dir.name, bgc_id))
            tree_file(sample_dir, Path("bgc_annotate/evidence/missing.tsv"), "evidence table")
            return {"rows": []}

        monkeypatch.setitem(ANNOTATION_ROWS_ENDPOINTS, "/api/results/annotation-evidence", evidence)
        path = "/api/results/annotation-evidence"
        assert _ask(base, "..", path=path)[0] == 400
        assert _ask(base, "NC_007199.1", "", path=path)[0] == 400
        assert _ask(base, "nc_007199.1", path=path)[0] == 404
        assert seen == []  # no loader ran for a request the shared checks refused
        status, data, _ = _ask(base, "NC_007199.1", path=path)
        assert status == 404 and "evidence table" in data["error"] and seen == [("NC_007199.1", BGC)]
        (sample / "bgc_annotate" / "evidence").mkdir()
        (sample / "bgc_annotate" / "evidence" / "missing.tsv").write_text("x\n", encoding="utf-8")
        status, data, _ = _ask(base, "NC_007199.1", path=path)
        assert status == 200 and data == {"rows": []}

    def test_a_loader_that_raises_something_else_is_the_servers_500_not_a_closed_connection(self, server, monkeypatch):
        base, results_dir = server
        _tree(results_dir)

        def broken(sample_dir: Path, bgc_id: str) -> dict[str, Any]:
            raise KeyError("boom")

        monkeypatch.setitem(ANNOTATION_ROWS_ENDPOINTS, "/api/results/annotation-evidence", broken)
        status, data, _ = _ask(base, "NC_007199.1", path="/api/results/annotation-evidence")
        assert status == 500 and "KeyError" in data["error"]

    def test_tree_file_refuses_what_it_cannot_resolve_inside_the_tree(self, tmp_path):
        sample = tmp_path / "S"
        sample.mkdir()
        (sample / "a.json").write_text("{}", encoding="utf-8")
        assert tree_file(sample, Path("a.json"), "x") == sample / "a.json"
        with pytest.raises(AnnotationRowsRefused) as missing:
            tree_file(sample, Path("b.json"), "x")
        assert missing.value.status == 404
        os.symlink(sample / "loop", sample / "loop")
        with pytest.raises(AnnotationRowsRefused) as loop:
            tree_file(sample, Path("loop"), "x")
        assert loop.value.status == 404  # a link loop is no file
