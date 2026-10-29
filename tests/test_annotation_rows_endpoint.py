"""T350 (decision 42, option B): BGC Annotate's BGC-level evidence rows are not in the dataset, one BGC's are served.

``GET /api/results`` leaves ``context_rows`` out of every BGC's ``annotation`` (and so does the one write of the merged
dataset, ``merged/fungi_bgc_merged.json``: a web job, ``funsuite merge-reports``, the Snakemake rule, T368);
``GET /api/results/annotation-context?sample=&bgc=`` gives one
BGC's rows from the sample's ``bgc_annotate/bgc_annotate.json``. The checks every endpoint of the family shares live in
``FunSuiteServerHandler._handle_annotation_rows`` and are tested once here, through the registry. T352 added the second
endpoint, ``GET /api/results/annotation-evidence``: a BGC's genes' rows from the sample's gene evidence tables, which the
last classes test (and the registry test shows a third endpoint inherits every shared check). Every record is synthetic
(``tests/test_annotation_contract.py``'s builders); no tool ran.
"""

from __future__ import annotations

import json
import os
import threading
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

import pytest
from test_annotation_contract import bgc_row, bgc_summary, gene_row, gene_summary, report, unknown_gene

from funsuite_bgc_np import step_reports
from funsuite_bgc_np.annotation_contract import GENE_EVIDENCE_COLUMNS
from funsuite_bgc_np.bgc_annotate.runner import _write_table
from funsuite_bgc_np.consolidation import models
from funsuite_bgc_np.pipeline_steps import CHEMICAL_STRUCTURE
from funsuite_bgc_np.server import FunSuiteHTTPServer, FunSuiteServerHandler, JobManager
from funsuite_bgc_np.server.annotation_rows import (
    ANNOTATION_ROWS_ENDPOINTS,
    MAX_BGC_ID_CHARS,
    AnnotationRowsRefused,
    bgc_context_rows,
    gene_evidence_rows,
    tree_file,
)
from funsuite_bgc_np.server.pipeline_runner import load_merged_dataset, write_merged_dataset

BGC = "BGC_001_NC_007199.1"
ENDPOINT = "/api/results/annotation-context"
EVIDENCE_ENDPOINT = "/api/results/annotation-evidence"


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

    httpd = FunSuiteHTTPServer(("127.0.0.1", 0), handler)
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

    def test_the_merged_datasets_write_leaves_them_out_and_the_report_keeps_them(self, tmp_path):
        sample = _tree(tmp_path)
        consolidated = sample / step_reports.BGC_MINING_REPORT
        consolidated_bytes = consolidated.read_bytes()
        report_bytes = (sample / step_reports.BGC_ANNOTATE_REPORT).read_bytes()
        enrichment = write_merged_dataset(consolidated)
        assert enrichment.failures == [] and enrichment.save_error is None
        assert consolidated.read_bytes() == consolidated_bytes  # T368: consolidated/ is never rewritten
        written = json.loads((sample / step_reports.MERGED_DATASET_REPORT).read_text(encoding="utf-8"))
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
    def test_the_registry_holds_the_two_endpoints_and_their_loaders(self):
        assert ANNOTATION_ROWS_ENDPOINTS == {ENDPOINT: bgc_context_rows, EVIDENCE_ENDPOINT: gene_evidence_rows}

    def test_another_endpoint_added_to_the_registry_gets_every_shared_check(self, server, monkeypatch):
        """What card T352 did for its endpoint, and a third card would: a loader and a row in the registry; the handler's checks come with it."""
        base, results_dir = server
        sample = _tree(results_dir)
        seen: list[tuple[str, str]] = []

        def evidence(sample_dir: Path, bgc_id: str) -> dict[str, Any]:
            seen.append((sample_dir.name, bgc_id))
            tree_file(sample_dir, Path("bgc_annotate/evidence/missing.tsv"), "evidence table")
            return {"rows": []}

        path = "/api/results/annotation-third"
        monkeypatch.setitem(ANNOTATION_ROWS_ENDPOINTS, path, evidence)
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

        monkeypatch.setitem(ANNOTATION_ROWS_ENDPOINTS, "/api/results/annotation-third", broken)
        status, data, _ = _ask(base, "NC_007199.1", path="/api/results/annotation-third")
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


# --------------------------------------------------------------------------- every endpoint of the family


@pytest.mark.parametrize("endpoint", [ENDPOINT, EVIDENCE_ENDPOINT])
class TestEveryEndpointOfTheFamilyGetsTheSharedChecks:
    """T352: the checks of ``_handle_annotation_rows`` reach each registered endpoint, not only the first one."""

    def test_the_request_is_checked_before_the_loader_runs(self, server, endpoint):
        base, results_dir = server
        _tree(results_dir)
        for sample in ("", "..", "a/b", "a\\b", ".hidden", "../NC_007199.1", "a\x01b"):
            status, data, _ = _ask(base, sample, path=endpoint)
            assert status == 400 and "'sample'" in data["error"], sample
        assert _get(f"{base}{endpoint}?sample=NC_007199.1")[0] == 400
        for bgc in ("", "x" * (MAX_BGC_ID_CHARS + 1)):
            status, data, _ = _ask(base, "NC_007199.1", bgc, path=endpoint)
            assert status == 400 and "'bgc'" in data["error"]
        for name in ("nc_007199.1", "NC_007199", "NC_00719"):  # a sample is matched by its exact directory name
            status, data, _ = _ask(base, name, path=endpoint)
            assert status == 404 and f"No results directory found for sample '{name}'" in data["error"]

    def test_a_tree_from_before_the_five_step_layout_is_a_409(self, server, endpoint):
        base, results_dir = server
        sample = _tree(results_dir)
        old, _ = step_reports.PRE_FIVE_STEP_REPORTS[CHEMICAL_STRUCTURE]
        (sample / old).parent.mkdir()
        (sample / old).write_text("{}", encoding="utf-8")
        status, data, _ = _ask(base, "NC_007199.1", path=endpoint)
        assert status == 409 and "predates the five-step layout" in data["error"]

    def test_no_cors_header_and_the_host_guard(self, server, endpoint):
        base, results_dir = server
        _evidence_tree(results_dir)
        status, _, headers = _ask(base, "NC_007199.1", path=endpoint)
        assert status == 200 and not [name for name in headers if name.lower().startswith("access-control-")]
        status, data, _ = _get(f"{base}{endpoint}?sample=NC_007199.1&bgc={BGC}", headers={"Host": "evil.example"})
        assert status == 403 and "refused" in data["error"]

    def test_a_bgc_the_report_does_not_hold_is_a_404_naming_it(self, server, endpoint):
        base, results_dir = server
        _evidence_tree(results_dir)
        status, data, _ = _ask(base, "NC_007199.1", "BGC_999_NC_007199.1", path=endpoint)
        assert status == 404 and "BGC_999_NC_007199.1" in data["error"] and "Re-run BGC Annotate" in data["error"]

    def test_a_missing_report_is_a_404_that_says_the_step_has_not_run(self, server, endpoint):
        base, results_dir = server
        sample = _evidence_tree(results_dir)
        (sample / step_reports.BGC_ANNOTATE_REPORT).unlink()
        status, data, _ = _ask(base, "NC_007199.1", path=endpoint)
        assert status == 404 and "has no BGC Annotate report" in data["error"] and "has not run" in data["error"]

    @pytest.mark.parametrize("text", ["{ not json", "[]", json.dumps({"bgcs": "none"})])
    def test_a_report_that_cannot_be_read_is_a_500_that_is_logged(self, server, caplog, endpoint, text):
        base, results_dir = server
        sample = _evidence_tree(results_dir)
        (sample / step_reports.BGC_ANNOTATE_REPORT).write_text(text, encoding="utf-8")
        with caplog.at_level("ERROR"):
            status, data, _ = _ask(base, "NC_007199.1", path=endpoint)
        assert status == 500 and "bgc_annotate.json" in data["error"] and "Re-run BGC Annotate" in data["error"]
        assert any("bgc_annotate.json" in r.getMessage() for r in caplog.records)

    def test_a_report_that_is_a_link_out_of_the_tree_is_not_followed(self, server, tmp_path, endpoint):
        base, results_dir = server
        sample = _evidence_tree(results_dir)
        outside = tmp_path / "elsewhere.json"
        outside.write_bytes((sample / step_reports.BGC_ANNOTATE_REPORT).read_bytes())
        (sample / step_reports.BGC_ANNOTATE_REPORT).unlink()
        os.symlink(outside, sample / step_reports.BGC_ANNOTATE_REPORT)
        status, data, _ = _ask(base, "NC_007199.1", path=endpoint)
        assert status == 403 and "outside the sample's results tree" in data["error"]


# --------------------------------------------------------------------------- the gene evidence endpoint (T352)

GENE_A, GENE_B, GENE_C = "AFUA_6G08470", "AFUA_6G08480", "AFUA_6G08490"
IPS = dict(
    annotator="interproscan_ingest", tool="InterProScan", tool_version="6.0.2.2", method="upstream:InterProScan@6.0.2.2",
    feature_type="domain", evidence_class="sequence_model_match", db_name="Pfam", db_version="38.0",
)
OTHER_PROTEIN = "b" * 64


class Evidence:
    """The rows of a sample of two genes, as the tables hold them: A and B carry the same protein, so their antiSMASH row has
    one ``evidence_id`` and two lines (one per locus tag)."""

    a_ks = gene_row(locus_tag=GENE_A)  # antismash_harvest, cited by A
    a_ips = gene_row(locus_tag=GENE_A, feature_id="PF00109", qualifiers={"hmm": {"from": 1, "to": 400}, "note": "é"}, **IPS)  # cited by A
    a_at = gene_row(locus_tag=GENE_A, feature_id="PKS_AT")  # in the table, cited by no summary
    b_ks = gene_row(locus_tag=GENE_B, protein_id=None)  # same protein and feature as a_ks: the same evidence id
    b_dh = gene_row(locus_tag=GENE_B, protein_id=None, seq_key=OTHER_PROTEIN, feature_id="PKS_DH")  # cited by B's flag only

    @classmethod
    def tables(cls) -> dict[str, list[models.AnnotationEvidence]]:
        return {"antismash_harvest": [cls.a_ks, cls.a_at, cls.b_ks, cls.b_dh], "interproscan_ingest": [cls.a_ips]}


def _evidence_tree(root: Path, name: str = "NC_007199.1", *, tables: dict[str, list[models.AnnotationEvidence]] | None = None) -> Path:
    """A sample whose BGC lists genes A and B, whose summaries cite the rows of :class:`Evidence`, with the evidence tables
    written by the step's own writer."""
    ev = Evidence
    sample = _tree(root, name, rows=[])
    flag = {"flag": "membership_support_weak", "reason": "the BGC's evidence for the gene is thin", "evidence_ids": [ev.b_dh.evidence_id]}
    genes = [
        gene_summary(locus_tag=GENE_A, evidence_ids=sorted([ev.a_ips.evidence_id, ev.a_ks.evidence_id]), tools_run=["antismash_harvest", "interproscan_ingest"]),
        gene_summary(
            locus_tag=GENE_B, protein_id=None, evidence_ids=sorted([ev.b_ks.evidence_id, ev.b_dh.evidence_id]), flags=[flag],
            tools_run=["antismash_harvest"],
        ),
    ]
    data = report(
        genes=genes,
        bgcs=[bgc_summary(
            role_counts={**bgc_summary()["role_counts"], "scaffold_biosynthesis": 2, "unknown": 0},
            level_counts={**bgc_summary()["level_counts"], "E3": 2, "E5": 0}, unknown_fraction=0.0,
            tools_run=["antismash_harvest", "interproscan_ingest"],
        )],
        tool_runs=[
            report()["tool_runs"][0],
            {**report()["tool_runs"][0], "annotator": "interproscan_ingest", "tool": "InterProScan", "tool_version": "6.0.2.2"},
            report()["tool_runs"][1],
        ],
    )
    models.BgcAnnotateReport.model_validate(data)  # the report this class writes is a valid one
    (sample / step_reports.BGC_ANNOTATE_REPORT).write_text(json.dumps(data), encoding="utf-8")
    for annotator, rows in (Evidence.tables() if tables is None else tables).items():
        _write_table(sample / step_reports.bgc_annotate_evidence_table(annotator), rows, GENE_EVIDENCE_COLUMNS)
    return sample


def _dump(row: models.AnnotationEvidence) -> dict[str, Any]:
    return row.model_dump(mode="json")


class TestTheGeneEvidenceEndpoint:
    def test_it_gives_each_gene_the_rows_its_summary_cites_and_nothing_else(self, server):
        base, results_dir = server
        sample = _evidence_tree(results_dir)
        before = _snapshot(sample)
        ev = Evidence
        status, data, headers = _ask(base, "NC_007199.1", path=EVIDENCE_ENDPOINT)
        assert status == 200 and headers.get_content_type() == "application/json"
        assert (data["sample"], data["bgc_id"], data["count"]) == ("NC_007199.1", BGC, 4)
        assert data["tables"] == ["bgc_annotate/evidence/antismash_harvest.tsv", "bgc_annotate/evidence/interproscan_ingest.tsv"]
        assert data["gene_rows"] == {
            GENE_A: {ev.a_ips.evidence_id: _dump(ev.a_ips), ev.a_ks.evidence_id: _dump(ev.a_ks)},
            # B's summary cites the row it shares with A, and the row of its flag
            GENE_B: {ev.b_ks.evidence_id: _dump(ev.b_ks), ev.b_dh.evidence_id: _dump(ev.b_dh)},
        }
        assert ev.a_at.evidence_id not in data["gene_rows"][GENE_A]  # a row in the table that no value rests on is not sent
        assert _snapshot(sample) == before  # reading writes nothing

    def test_the_rows_only_a_predicted_product_rests_on_are_served_after_the_gene_values_rows(self, server):
        """T509: reconciliation does not list a predicted name's evidence in ``evidence_ids`` (no value of the gene rests on a name),
        so the endpoint cites ``predicted_product_evidence_ids`` too, once each, after the ids the summary lists."""
        base, results_dir = server
        sample = _evidence_tree(results_dir)
        ev = Evidence
        data = json.loads((sample / step_reports.BGC_ANNOTATE_REPORT).read_text(encoding="utf-8"))
        gene = data["genes"][0]
        assert gene["locus_tag"] == GENE_A and ev.a_at.evidence_id not in gene["evidence_ids"]
        gene.update(
            predicted_product="polyketide synthase", predicted_product_source="funsuite:N2_core_architecture_name",
            predicted_product_evidence_ids=sorted([ev.a_at.evidence_id, ev.a_ks.evidence_id]), predicted_product_rule_version="1",
        )
        models.BgcAnnotateReport.model_validate(data)
        (sample / step_reports.BGC_ANNOTATE_REPORT).write_text(json.dumps(data), encoding="utf-8")
        _, answer, _ = _ask(base, "NC_007199.1", path=EVIDENCE_ENDPOINT)
        assert list(answer["gene_rows"][GENE_A]) == [*gene["evidence_ids"], ev.a_at.evidence_id]  # the shared id once, the new one last
        assert answer["gene_rows"][GENE_A][ev.a_at.evidence_id] == _dump(ev.a_at)
        assert answer["count"] == 5 and list(answer["gene_rows"][GENE_B]) == sorted([ev.b_ks.evidence_id, ev.b_dh.evidence_id])

    def test_a_predicted_products_row_the_tables_hold_none_of_is_left_out_not_invented(self, server):
        base, results_dir = server
        ev = Evidence
        sample = _evidence_tree(results_dir, tables={"antismash_harvest": [ev.a_ks, ev.b_ks, ev.b_dh], "interproscan_ingest": [ev.a_ips]})
        data = json.loads((sample / step_reports.BGC_ANNOTATE_REPORT).read_text(encoding="utf-8"))
        data["genes"][0].update(
            predicted_product="polyketide synthase", predicted_product_source="funsuite:N2_core_architecture_name",
            predicted_product_evidence_ids=[ev.a_at.evidence_id], predicted_product_rule_version="1",
        )
        (sample / step_reports.BGC_ANNOTATE_REPORT).write_text(json.dumps(data), encoding="utf-8")
        _, answer, _ = _ask(base, "NC_007199.1", path=EVIDENCE_ENDPOINT)
        assert ev.a_at.evidence_id not in answer["gene_rows"][GENE_A] and answer["count"] == 4

    def test_a_gene_gets_its_own_line_of_a_row_two_locus_tags_share(self, server):
        base, results_dir = server
        _evidence_tree(results_dir)
        ev = Evidence
        assert ev.a_ks.evidence_id == ev.b_ks.evidence_id
        _, data, _ = _ask(base, "NC_007199.1", path=EVIDENCE_ENDPOINT)
        shared = ev.a_ks.evidence_id
        assert data["gene_rows"][GENE_A][shared]["locus_tag"] == GENE_A and data["gene_rows"][GENE_A][shared]["protein_id"] == "XP_000001.1"
        assert data["gene_rows"][GENE_B][shared]["locus_tag"] == GENE_B and data["gene_rows"][GENE_B][shared]["protein_id"] is None

    def test_a_genes_rows_come_in_the_order_its_summary_lists_the_ids(self, server):
        base, results_dir = server
        sample = _evidence_tree(results_dir)
        ev = Evidence
        reported = json.loads((sample / step_reports.BGC_ANNOTATE_REPORT).read_text(encoding="utf-8"))["genes"]
        _, answer, _ = _ask(base, "NC_007199.1", path=EVIDENCE_ENDPOINT)
        assert list(answer["gene_rows"][GENE_A]) == reported[0]["evidence_ids"] == sorted([ev.a_ips.evidence_id, ev.a_ks.evidence_id])
        assert list(answer["gene_rows"][GENE_B]) == sorted([ev.b_ks.evidence_id, ev.b_dh.evidence_id])
        assert list(answer["gene_rows"]) == [GENE_A, GENE_B]  # the BGC's gene order

    def test_every_value_of_a_row_is_the_tables_own(self, server):
        base, results_dir = server
        sample = _evidence_tree(results_dir)
        _, data, _ = _ask(base, "NC_007199.1", path=EVIDENCE_ENDPOINT)
        row = data["gene_rows"][GENE_A][Evidence.a_ips.evidence_id]
        assert row["qualifiers"] == {"hmm": {"from": 1, "to": 400}, "note": "é"}
        assert (row["tool"], row["tool_version"], row["method"], row["level_hint"]) == ("InterProScan", "6.0.2.2", "upstream:InterProScan@6.0.2.2", "E3")
        assert (row["db_name"], row["db_version"], row["q_start"], row["q_end"], row["score"], row["score_kind"]) == ("Pfam", "38.0", 10, 200, 312.5, "bitscore")
        line = next(
            line.split("\t") for line in (sample / "bgc_annotate/evidence/interproscan_ingest.tsv").read_text(encoding="utf-8").splitlines()[1:]
        )
        assert dict(zip(GENE_EVIDENCE_COLUMNS, line, strict=True))["evidence_id"] == row["evidence_id"]
        models.AnnotationEvidence.model_validate(row)

    def test_the_answer_is_the_same_each_time_and_reads_the_bgc_asked_for(self, server):
        base, results_dir = server
        _evidence_tree(results_dir)
        first = _ask(base, "NC_007199.1", path=EVIDENCE_ENDPOINT)[1]
        assert _ask(base, "NC_007199.1", path=EVIDENCE_ENDPOINT)[1] == first
        models.BgcGeneEvidenceRows.model_validate(first)

    def test_an_id_the_tables_hold_no_row_for_is_left_out_not_invented(self, server):
        base, results_dir = server
        ev = Evidence
        _evidence_tree(results_dir, tables={"antismash_harvest": [ev.a_ks, ev.b_ks], "interproscan_ingest": []})
        _, data, _ = _ask(base, "NC_007199.1", path=EVIDENCE_ENDPOINT)
        assert data["count"] == 2 and list(data["gene_rows"][GENE_A]) == [ev.a_ks.evidence_id] and list(data["gene_rows"][GENE_B]) == [ev.b_ks.evidence_id]

    def test_a_gene_with_no_row_is_not_listed_and_an_unreferenced_table_is_still_read(self, server):
        base, results_dir = server
        ev = Evidence
        _evidence_tree(results_dir, tables={"antismash_harvest": [ev.a_ks, ev.a_at], "interproscan_ingest": []})
        _, data, _ = _ask(base, "NC_007199.1", path=EVIDENCE_ENDPOINT)
        assert list(data["gene_rows"]) == [GENE_A] and data["count"] == 1
        assert data["tables"] == ["bgc_annotate/evidence/antismash_harvest.tsv", "bgc_annotate/evidence/interproscan_ingest.tsv"]

    def test_a_row_whose_table_line_names_other_bgcs_is_not_this_bgcs(self, server):
        base, results_dir = server
        ev = Evidence
        other = [gene_row(locus_tag=GENE_A, bgc_ids=["BGC_002_NC_007199.1"]), ev.b_ks, ev.b_dh]
        _evidence_tree(results_dir, tables={"antismash_harvest": other, "interproscan_ingest": [ev.a_ips]})
        _, data, _ = _ask(base, "NC_007199.1", path=EVIDENCE_ENDPOINT)
        assert list(data["gene_rows"][GENE_A]) == [ev.a_ips.evidence_id]  # a_ks's line is for another BGC
        assert list(data["gene_rows"][GENE_B]) == sorted([ev.b_ks.evidence_id, ev.b_dh.evidence_id])

    def test_a_gene_of_two_bgcs_is_served_to_each_with_the_same_rows(self, server):
        base, results_dir = server
        ev = Evidence
        both = gene_row(locus_tag=GENE_A, bgc_ids=[BGC, "BGC_002_NC_007199.1"])
        sample = _evidence_tree(results_dir, tables={"antismash_harvest": [both, ev.b_ks, ev.b_dh], "interproscan_ingest": [ev.a_ips]})
        assert both.evidence_id == ev.a_ks.evidence_id
        data = json.loads((sample / step_reports.BGC_ANNOTATE_REPORT).read_text(encoding="utf-8"))
        data["genes"][0]["bgc_ids"] = [BGC, "BGC_002_NC_007199.1"]
        (sample / step_reports.BGC_ANNOTATE_REPORT).write_text(json.dumps(data), encoding="utf-8")
        _, answer, _ = _ask(base, "NC_007199.1", path=EVIDENCE_ENDPOINT)
        assert answer["gene_rows"][GENE_A][both.evidence_id]["bgc_ids"] == [BGC, "BGC_002_NC_007199.1"]

    def test_a_bgc_whose_genes_cite_no_row_needs_no_table_and_gets_an_empty_answer(self, server):
        base, results_dir = server
        _tree(results_dir)  # genes AFUA_6G08470 (one cited row) and an unknown gene; no evidence directory
        sample = results_dir / "NC_007199.1"
        data = json.loads((sample / step_reports.BGC_ANNOTATE_REPORT).read_text(encoding="utf-8"))
        data["genes"] = [unknown_gene(GENE_A), unknown_gene(GENE_B)]
        data["bgcs"][0]["locus_tags"] = [GENE_A, GENE_B]
        (sample / step_reports.BGC_ANNOTATE_REPORT).write_text(json.dumps(data), encoding="utf-8")
        status, answer, _ = _ask(base, "NC_007199.1", path=EVIDENCE_ENDPOINT)
        assert status == 200 and answer == {"sample": "NC_007199.1", "bgc_id": BGC, "count": 0, "gene_rows": {}, "tables": []}

    def test_cited_rows_with_no_evidence_directory_are_a_404_that_says_the_step_has_not_run(self, server):
        base, results_dir = server
        sample = _evidence_tree(results_dir)
        for table in (sample / "bgc_annotate" / "evidence").iterdir():
            table.unlink()
        (sample / "bgc_annotate" / "evidence").rmdir()
        status, data, _ = _ask(base, "NC_007199.1", path=EVIDENCE_ENDPOINT)
        assert status == 404 and "has no evidence tables" in data["error"] and "has not run" in data["error"]

    def test_a_directory_of_bgc_tables_only_is_a_404(self, server):
        base, results_dir = server
        sample = _evidence_tree(results_dir, tables={})
        (sample / "bgc_annotate" / "evidence").mkdir(exist_ok=True)
        (sample / "bgc_annotate" / "evidence" / "context_ingest.bgc.tsv").write_text("x\n", encoding="utf-8")
        status, data, _ = _ask(base, "NC_007199.1", path=EVIDENCE_ENDPOINT)
        assert status == 404 and "no gene evidence table" in data["error"]

    def test_a_table_with_another_header_is_a_500_naming_it(self, server, caplog):
        base, results_dir = server
        sample = _evidence_tree(results_dir)
        table = sample / "bgc_annotate/evidence/interproscan_ingest.tsv"
        table.write_text(table.read_text(encoding="utf-8").replace("locus_tag", "gene", 1), encoding="utf-8")
        with caplog.at_level("ERROR"):
            status, data, _ = _ask(base, "NC_007199.1", path=EVIDENCE_ENDPOINT)
        assert status == 500 and "interproscan_ingest.tsv is not a gene-evidence table" in data["error"] and "Re-run BGC Annotate" in data["error"]
        assert any("interproscan_ingest.tsv" in r.getMessage() for r in caplog.records)

    def test_a_first_line_longer_than_the_header_is_no_header(self, server):
        base, results_dir = server
        sample = _evidence_tree(results_dir)
        table = sample / "bgc_annotate/evidence/interproscan_ingest.tsv"
        table.write_text("\t".join(GENE_EVIDENCE_COLUMNS) + "\textra\n" + table.read_text(encoding="utf-8").split("\n", 1)[1], encoding="utf-8")
        status, data, _ = _ask(base, "NC_007199.1", path=EVIDENCE_ENDPOINT)
        assert status == 500 and "is not a gene-evidence table" in data["error"]

    def test_a_line_that_is_not_a_row_is_a_500_with_its_number(self, server):
        base, results_dir = server
        sample = _evidence_tree(results_dir)
        table = sample / "bgc_annotate/evidence/antismash_harvest.tsv"
        lines = table.read_text(encoding="utf-8").splitlines()
        lines.insert(2, "just one cell")
        table.write_text("\n".join(lines) + "\n", encoding="utf-8")
        status, data, _ = _ask(base, "NC_007199.1", path=EVIDENCE_ENDPOINT)
        assert status == 500 and "Line 3 of the evidence table bgc_annotate/evidence/antismash_harvest.tsv is not a row" in data["error"]

    def test_a_blank_line_is_skipped(self, server):
        base, results_dir = server
        sample = _evidence_tree(results_dir)
        table = sample / "bgc_annotate/evidence/antismash_harvest.tsv"
        table.write_text(table.read_text(encoding="utf-8") + "\n\n", encoding="utf-8")
        assert _ask(base, "NC_007199.1", path=EVIDENCE_ENDPOINT)[1]["count"] == 4

    def test_a_cited_row_that_breaks_the_contract_is_a_500_not_served(self, server):
        base, results_dir = server
        sample = _evidence_tree(results_dir)
        table = sample / "bgc_annotate/evidence/interproscan_ingest.tsv"
        header, line = table.read_text(encoding="utf-8").splitlines()
        cells = line.split("\t")
        cells[GENE_EVIDENCE_COLUMNS.index("feature_id")] = "PF99999"  # a hand-edited table: the evidence id no longer hashes the row
        table.write_text(f"{header}\n" + "\t".join(cells) + "\n", encoding="utf-8")
        status, data, _ = _ask(base, "NC_007199.1", path=EVIDENCE_ENDPOINT)
        assert status == 500 and "Line 2 of the evidence table" in data["error"] and "is not the hash of the row" in data["error"]

    def test_a_row_nobody_cites_is_never_read_so_its_faults_do_not_matter(self, server):
        base, results_dir = server
        sample = _evidence_tree(results_dir)
        table = sample / "bgc_annotate/evidence/antismash_harvest.tsv"
        lines = table.read_text(encoding="utf-8").splitlines()
        row = next(i for i, line in enumerate(lines) if "PKS_AT" in line)
        cells = lines[row].split("\t")
        cells[-1] = "{not json"
        lines[row] = "\t".join(cells)
        table.write_text("\n".join(lines) + "\n", encoding="utf-8")
        assert _ask(base, "NC_007199.1", path=EVIDENCE_ENDPOINT)[1]["count"] == 4

    def test_a_table_that_is_not_text_is_a_500(self, server):
        base, results_dir = server
        sample = _evidence_tree(results_dir)
        (sample / "bgc_annotate/evidence/interproscan_ingest.tsv").write_bytes(b"\xff\xfe\x00\x01")
        status, data, _ = _ask(base, "NC_007199.1", path=EVIDENCE_ENDPOINT)
        assert status == 500 and "interproscan_ingest.tsv" in data["error"]

    def test_a_gene_summary_the_report_lacks_or_breaks_is_a_500(self, server):
        base, results_dir = server
        sample = _evidence_tree(results_dir)
        path = sample / step_reports.BGC_ANNOTATE_REPORT
        original = json.loads(path.read_text(encoding="utf-8"))
        missing = {**original, "genes": original["genes"][:1]}
        path.write_text(json.dumps(missing), encoding="utf-8")
        status, data, _ = _ask(base, "NC_007199.1", path=EVIDENCE_ENDPOINT)
        assert status == 500 and f"gene '{GENE_B}'" in data["error"] and "breaks the BGC Annotate contract" in data["error"]
        broken = json.loads(json.dumps(original))
        broken["genes"][0]["level"] = "E9"
        path.write_text(json.dumps(broken), encoding="utf-8")
        status, data, _ = _ask(base, "NC_007199.1", path=EVIDENCE_ENDPOINT)
        assert status == 500 and f"gene '{GENE_A}'" in data["error"]

    def test_a_table_that_is_a_link_out_of_the_tree_is_not_followed(self, server, tmp_path):
        base, results_dir = server
        sample = _evidence_tree(results_dir)
        table = sample / "bgc_annotate/evidence/interproscan_ingest.tsv"
        outside = tmp_path / "elsewhere.tsv"
        outside.write_bytes(table.read_bytes())
        table.unlink()
        os.symlink(outside, table)
        status, data, _ = _ask(base, "NC_007199.1", path=EVIDENCE_ENDPOINT)
        assert status == 403 and "outside the sample's results tree" in data["error"] and "interproscan_ingest.tsv" in data["error"]

    def test_an_evidence_directory_that_is_a_link_out_of_the_tree_is_not_followed(self, server, tmp_path):
        base, results_dir = server
        sample = _evidence_tree(results_dir)
        moved = tmp_path / "moved_evidence"
        (sample / "bgc_annotate" / "evidence").rename(moved)
        os.symlink(moved, sample / "bgc_annotate" / "evidence")
        status, data, _ = _ask(base, "NC_007199.1", path=EVIDENCE_ENDPOINT)
        assert status == 403 and "outside the sample's results tree" in data["error"]

    def test_a_link_to_a_table_inside_the_tree_is_followed(self, server):
        base, results_dir = server
        sample = _evidence_tree(results_dir)
        table = sample / "bgc_annotate/evidence/interproscan_ingest.tsv"
        real = sample / "bgc_annotate" / "copy.tsv"
        table.rename(real)
        os.symlink("../copy.tsv", table)
        status, data, _ = _ask(base, "NC_007199.1", path=EVIDENCE_ENDPOINT)
        assert status == 200 and data["count"] == 4

    def test_a_sample_directory_that_is_itself_a_link_is_served(self, server, tmp_path):
        base, results_dir = server
        real = _evidence_tree(tmp_path / "bigger_disk", "NC_007199.1")
        os.symlink(real, results_dir / "linked")
        status, data, _ = _ask(base, "linked", path=EVIDENCE_ENDPOINT)
        assert status == 200 and data["sample"] == "linked" and data["count"] == 4

    def test_the_loader_alone_gives_the_body_the_contract_validates(self, tmp_path):
        sample = _evidence_tree(tmp_path)
        body = gene_evidence_rows(sample, BGC)
        parsed = models.BgcGeneEvidenceRows.model_validate(body)
        assert parsed.count == 4 and parsed.model_dump(mode="json") == body
        with pytest.raises(AnnotationRowsRefused) as missing:
            gene_evidence_rows(sample, "BGC_404")
        assert missing.value.status == 404


class TestTheGeneEvidenceBodyIsChecked:
    def _body(self, **changes: Any) -> dict[str, Any]:
        ev = Evidence
        body = {
            "sample": "S", "bgc_id": BGC, "count": 2, "tables": ["bgc_annotate/evidence/antismash_harvest.tsv"],
            "gene_rows": {GENE_A: {ev.a_ks.evidence_id: _dump(ev.a_ks)}, GENE_B: {ev.b_ks.evidence_id: _dump(ev.b_ks)}},
        }
        body.update(changes)
        return body

    def test_a_valid_body(self):
        assert models.BgcGeneEvidenceRows.model_validate(self._body()).count == 2

    @pytest.mark.parametrize(
        "changes, message",
        [
            ({"count": 3}, "count is the number of rows"),
            ({"gene_rows": {GENE_A: {}}, "count": 0}, "only when it has a row"),
            ({"bgc_id": "BGC_002_NC_007199.1"}, "own gene rows"),  # a row that does not list this BGC
        ],
    )
    def test_a_body_that_breaks_a_rule_is_refused(self, changes, message):
        with pytest.raises(ValueError, match=message):
            models.BgcGeneEvidenceRows.model_validate(self._body(**changes))

    def test_a_row_under_another_gene_or_another_id_or_a_bgc_row_is_refused(self):
        ev = Evidence
        for rows in (
            {GENE_B: {ev.a_ks.evidence_id: _dump(ev.a_ks)}},  # A's row under B
            {GENE_A: {"0" * 20: _dump(ev.a_ks)}},  # under another id
            {GENE_A: {bgc_row().evidence_id: _dump(bgc_row())}},  # a BGC-level row
        ):
            with pytest.raises(ValueError, match="own gene rows"):
                models.BgcGeneEvidenceRows.model_validate(self._body(gene_rows=rows, count=1))
