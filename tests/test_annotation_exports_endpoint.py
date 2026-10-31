"""T368 (board decision 51): BGC Annotate's exports as downloads, ``GET /api/results/annotation-exports``.

The annotated TSV, GFF3 and GenBank that BGC Annotate writes in ``bgc_annotate/exports/`` are the outputs that carry its
summaries (``consolidated/`` stays as BGC Mining wrote it). The endpoint lists them and sends one as an attachment; this is
where its server rules are tested: the allow-list, the resolution inside the exports directory, the checks every endpoint of the
results family shares, no CORS, the Host guard. Every file is synthetic; no tool ran.
"""

from __future__ import annotations

import io
import json
import threading
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from pathlib import Path
from typing import Any

import pytest
from test_annotation_rows_endpoint import BGC, _tree

from funsuite_bgc_np import step_reports
from funsuite_bgc_np.pipeline_steps import CHEMICAL_STRUCTURE
from funsuite_bgc_np.server import FunSuiteHTTPServer, FunSuiteServerHandler, JobManager
from funsuite_bgc_np.server.annotation_exports import (
    EXPORT_FLAT_FILES,
    GENBANK_NAME,
    export_archive_files,
    export_path,
    list_exports,
)
from funsuite_bgc_np.server.annotation_rows import AnnotationRowsRefused
from funsuite_bgc_np.server.pipeline_runner import write_merged_dataset
from funsuite_bgc_np.server.app import ANNOTATION_EXPORTS_ENDPOINT, attachment_disposition

SAMPLE = "NC_007199.1"
EXPORTS = step_reports.BGC_ANNOTATE_EXPORTS_DIR
FLAT = {
    "fungi_bgc_annotated.tsv": b"consolidated_id\tgenes\nBGC_001_NC_007199.1\t2\n",
    "fungi_bgc_annotated.gff3": b"##gff-version 3\nNC_007199.1\tfunsuite\tCDS\t1\t9\t.\t+\t0\tID=a;fs_role=core\n",
    "fungi_bgc_annotated_genes.tsv": b"sample_id\tbgc_id\tlocus_tag\nNC_007199.1\tBGC_001_NC_007199.1\tAFUA_6G08470\n",
    "fungi_bgc_curated_compounds.tsv": b"consolidated_id\trecord_id\tcompound_name\nBGC_001_NC_007199.1\tBGC0000001\tgliotoxin\n",
}
GENBANK = {f"{BGC}.gbk": b"LOCUS       BGC_001   100 bp    DNA     linear   UNK 01-JAN-1980\n//\n", "BGC_002_NC_007199.1.gbk": b"LOCUS x\n//\n"}


def _with_exports(sample: Path) -> Path:
    directory = sample / EXPORTS
    (directory / "clusters").mkdir(parents=True)
    for name, data in FLAT.items():
        (directory / name).write_bytes(data)
    for name, data in GENBANK.items():
        (directory / "clusters" / name).write_bytes(data)
    return directory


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


def _fetch(url: str, headers: dict[str, str] | None = None) -> tuple[int, bytes, Any]:
    request = urllib.request.Request(url, headers=headers or {})
    try:
        response = urllib.request.urlopen(request)
    except urllib.error.HTTPError as err:
        response = err
    with response:
        return response.getcode(), response.read(), response.headers


def _ask(base: str, sample: str = SAMPLE, **extra: str) -> tuple[int, bytes, Any]:
    return _fetch(f"{base}{ANNOTATION_EXPORTS_ENDPOINT}?{urllib.parse.urlencode({'sample': sample, **extra})}")


def _snapshot(root: Path) -> dict[str, bytes]:
    return {str(p.relative_to(root)): p.read_bytes() for p in sorted(root.rglob("*")) if p.is_file()}


class TestTheListing:
    def test_it_names_each_export_with_its_size_and_the_archive(self, server):
        base, results = server
        sample = _tree(results)
        _with_exports(sample)
        status, body, headers = _ask(base)
        assert status == 200 and headers["Content-Type"].startswith("application/json")
        data = json.loads(body)
        assert data["sample"] == SAMPLE and data["dir"] == "bgc_annotate/exports" and data["archive"] == "exports.zip"
        assert data["files"] == [
            {"name": name, "kind": EXPORT_FLAT_FILES[name][0], "size_bytes": len(FLAT[name])} for name in EXPORT_FLAT_FILES
        ]
        assert data["genbank"] == [
            {"name": f"clusters/{name}", "bgc_id": name[: -len(".gbk")], "size_bytes": len(content)} for name, content in sorted(GENBANK.items())
        ]

    def test_it_lists_what_is_there_and_nothing_else(self, server):
        base, results = server
        sample = _tree(results)
        directory = _with_exports(sample)
        (directory / "fungi_bgc_annotated.gff3").unlink()
        (directory / "notes.txt").write_text("not an export", encoding="utf-8")
        (directory / "clusters" / "BGC_003.gb").write_text("wrong extension", encoding="utf-8")
        (directory / "clusters" / ".hidden.gbk").write_text("hidden", encoding="utf-8")
        (directory / "clusters" / "sub").mkdir()
        data = json.loads(_ask(base)[1])
        assert [f["name"] for f in data["files"]] == ["fungi_bgc_annotated.tsv", "fungi_bgc_annotated_genes.tsv", "fungi_bgc_curated_compounds.tsv"]
        assert [g["bgc_id"] for g in data["genbank"]] == [BGC, "BGC_002_NC_007199.1"]

    def test_a_sample_without_exports_is_a_404_that_says_why(self, server):
        base, results = server
        _tree(results)
        status, body, _ = _ask(base)
        error = json.loads(body)
        assert status == 404 and "BGC Annotate has not run on this sample" in error["error"] and "bgc_annotate/exports" in error["error"]

    def test_the_checks_every_results_endpoint_makes(self, server, tmp_path):
        base, results = server
        _with_exports(_tree(results))
        for bad in ("", "..", ".hidden", "a/b", "a\\b", "bad\x01name", " NC_007199.1"):
            assert _ask(base, bad)[0] == 400, repr(bad)
        assert _fetch(f"{base}{ANNOTATION_EXPORTS_ENDPOINT}")[0] == 400  # no sample at all
        assert _ask(base, "other")[0] == 404
        assert _ask(base, "nc_007199.1")[0] == 404  # an exact directory name, also on a case-insensitive disk
        old = results / "OLD"
        (old / "consolidated").mkdir(parents=True)
        (old / "consolidated" / "fungi_bgc_consolidated.json").write_text("{}", encoding="utf-8")
        old_report, _ = step_reports.PRE_FIVE_STEP_REPORTS[CHEMICAL_STRUCTURE]  # a step report under its name before the five steps
        (old / old_report).parent.mkdir()
        (old / old_report).write_text("{}", encoding="utf-8")
        status, body, _ = _ask(base, "OLD")
        assert status == 409 and "predates the five-step layout" in json.loads(body)["error"]

    def test_no_cors_header_and_the_host_guard(self, server):
        base, results = server
        _with_exports(_tree(results))
        status, _, headers = _ask(base)
        assert status == 200 and not [name for name in headers if name.lower().startswith("access-control")]
        status, body, _ = _fetch(
            f"{base}{ANNOTATION_EXPORTS_ENDPOINT}?sample={SAMPLE}&file=fungi_bgc_annotated.tsv", headers={"Host": "evil.example"}
        )
        assert status == 403 and b"TOP" not in body and b"consolidated_id" not in body
        assert _fetch(f"{base}{ANNOTATION_EXPORTS_ENDPOINT}?sample={SAMPLE}", headers={"Host": "evil.example"})[0] == 403


class TestTheDownload:
    @pytest.mark.parametrize("name", list(FLAT))
    def test_a_flat_export_is_sent_whole_as_an_attachment(self, server, name):
        base, results = server
        _with_exports(_tree(results))
        status, body, headers = _ask(base, file=name)
        assert status == 200 and body == FLAT[name]
        assert headers["Content-Type"] == EXPORT_FLAT_FILES[name][1]
        assert headers["Content-Disposition"].startswith(f'attachment; filename="{SAMPLE}_{name}"')
        assert headers["Content-Length"] == str(len(FLAT[name])) and headers["X-Content-Type-Options"] == "nosniff"
        assert not [h for h in headers if h.lower().startswith("access-control")]

    def test_a_genbank_of_the_listing_is_sent(self, server):
        base, results = server
        _with_exports(_tree(results))
        status, body, headers = _ask(base, file=f"clusters/{BGC}.gbk")
        assert status == 200 and body == GENBANK[f"{BGC}.gbk"]
        assert headers["Content-Disposition"].startswith(f'attachment; filename="{SAMPLE}_{BGC}.gbk"')

    @pytest.mark.parametrize(
        "name",
        [
            "../../consolidated/fungi_bgc_consolidated.json",
            "..%2F..%2Fconsolidated%2Ffungi_bgc_consolidated.json",
            "/etc/passwd",
            "bgc_annotate.json",
            "../bgc_annotate.json",
            "clusters/../fungi_bgc_annotated.tsv",
            "clusters/sub/x.gbk",
            "clusters/.x.gbk",
            "clusters/x.gb",
            "clusters/x.gbk/",
            "fungi_bgc_annotated.tsv/",
            "fungi_bgc_annotated.TSV",
            "fungi_bgc_annotated.tsv\x00.gbk",
            "clusters\\x.gbk",
            "evidence/antismash_harvest.tsv",
        ],
    )
    def test_a_name_off_the_allow_list_is_a_400_and_reads_nothing(self, server, name):
        base, results = server
        sample = _tree(results)
        _with_exports(sample)
        (results / "secret.txt").write_text("TOP SECRET", encoding="utf-8")
        before = _snapshot(results)
        # the name is sent as given: a percent sign decodes once, as the client library would
        status, body, _ = _fetch(f"{base}{ANNOTATION_EXPORTS_ENDPOINT}?sample={SAMPLE}&file={urllib.parse.quote(name, safe='%') }")
        assert status == 400, (name, status, body[:80])
        assert b"SECRET" not in body and b"consolidated_id" not in body
        assert _snapshot(results) == before  # nothing written

    def test_a_blank_file_is_no_file_and_gives_the_listing(self, server):
        base, results = server
        _with_exports(_tree(results))
        status, body, _ = _fetch(f"{base}{ANNOTATION_EXPORTS_ENDPOINT}?sample={SAMPLE}&file=")
        assert status == 200 and json.loads(body)["archive"] == "exports.zip"

    def test_an_allowed_name_that_is_not_there_is_a_404(self, server):
        base, results = server
        directory = _with_exports(_tree(results))
        (directory / "fungi_bgc_annotated.gff3").unlink()
        for name in ("fungi_bgc_annotated.gff3", "clusters/BGC_999.gbk"):
            status, body, _ = _ask(base, file=name)
            assert status == 404 and "BGC Annotate has not run on this sample" in json.loads(body)["error"], name

    def test_a_link_out_of_the_exports_directory_is_not_followed(self, server, tmp_path):
        base, results = server
        sample = _tree(results)
        directory = _with_exports(sample)
        outside = tmp_path / "outside.tsv"
        outside.write_text("TOP SECRET", encoding="utf-8")
        inside_tree = sample / "consolidated" / "fungi_bgc_consolidated.json"
        (directory / "fungi_bgc_annotated.tsv").unlink()
        (directory / "fungi_bgc_annotated.tsv").symlink_to(outside)  # out of the tree
        (directory / "fungi_bgc_annotated.gff3").unlink()
        (directory / "fungi_bgc_annotated.gff3").symlink_to(inside_tree)  # in the tree, out of the exports
        (directory / "clusters" / f"{BGC}.gbk").unlink()
        (directory / "clusters" / f"{BGC}.gbk").symlink_to(Path("..") / ".." / ".." / "consolidated" / "fungi_bgc_consolidated.json")
        for name in ("fungi_bgc_annotated.tsv", "fungi_bgc_annotated.gff3", f"clusters/{BGC}.gbk"):
            status, body, _ = _ask(base, file=name)
            assert status == 403 and "follows no link out of it" in json.loads(body)["error"], name
            assert b"SECRET" not in body
        # and they are neither listed nor archived
        listing = json.loads(_ask(base)[1])
        assert [f["name"] for f in listing["files"]] == ["fungi_bgc_annotated_genes.tsv", "fungi_bgc_curated_compounds.tsv"]
        assert [g["bgc_id"] for g in listing["genbank"]] == ["BGC_002_NC_007199.1"]
        _, archive, _ = _ask(base, file="exports.zip")
        assert b"SECRET" not in archive and b"sample_id" in zipfile.ZipFile(io.BytesIO(archive)).read(f"{SAMPLE}/fungi_bgc_annotated_genes.tsv")

    def test_a_link_to_a_file_inside_the_exports_directory_is_served(self, server):
        base, results = server
        directory = _with_exports(_tree(results))
        (directory / "fungi_bgc_annotated.gff3").unlink()
        (directory / "fungi_bgc_annotated.gff3").symlink_to("fungi_bgc_annotated.tsv")
        status, body, _ = _ask(base, file="fungi_bgc_annotated.gff3")
        assert status == 200 and body == FLAT["fungi_bgc_annotated.tsv"]

    def test_the_archive_holds_the_listed_files_under_the_sample(self, server):
        base, results = server
        _with_exports(_tree(results))
        status, body, headers = _ask(base, file="exports.zip")
        assert status == 200 and headers["Content-Type"] == "application/zip"
        assert headers["Content-Disposition"].startswith(f'attachment; filename="{SAMPLE}_annotation_exports.zip"')
        with zipfile.ZipFile(io.BytesIO(body)) as archive:
            assert sorted(archive.namelist()) == sorted(
                [f"{SAMPLE}/{name}" for name in FLAT] + [f"{SAMPLE}/clusters/{name}" for name in GENBANK]
            )
            assert archive.read(f"{SAMPLE}/fungi_bgc_annotated.tsv") == FLAT["fungi_bgc_annotated.tsv"]

    def test_the_archive_of_a_sample_without_exports_is_a_404(self, server):
        base, results = server
        _tree(results)
        assert _ask(base, file="exports.zip")[0] == 404


class TestTheResultsZip:
    """T368 part d: the results ZIP archives the tree, so it holds what the merged dataset and the exports write, and the consolidated
    report as BGC Mining wrote it (no code change: ``zip_results_tree`` archives every file of the sample)."""

    def test_it_holds_the_merged_dataset_the_annotated_exports_and_the_untouched_consolidated_report(self, server):
        base, results = server
        sample = _tree(results)
        _with_exports(sample)
        consolidated = sample / step_reports.BGC_MINING_REPORT
        before = consolidated.read_bytes()
        assert write_merged_dataset(consolidated).failures == []

        status, body, headers = _fetch(f"{base}/api/results/download?sample={SAMPLE}")

        assert status == 200 and headers["Content-Type"] == "application/zip"
        with zipfile.ZipFile(io.BytesIO(body)) as archive:
            names = set(archive.namelist())
            for name in FLAT:
                assert f"{SAMPLE}/{EXPORTS.as_posix()}/{name}" in names, name
                assert archive.read(f"{SAMPLE}/{EXPORTS.as_posix()}/{name}") == FLAT[name]
            for name in GENBANK:
                assert f"{SAMPLE}/{EXPORTS.as_posix()}/clusters/{name}" in names, name
            merged = json.loads(archive.read(f"{SAMPLE}/{step_reports.MERGED_DATASET_REPORT.as_posix()}"))
            assert merged["bgcs"][0]["annotation"]["bgc_id"] == BGC
            assert archive.read(f"{SAMPLE}/{step_reports.BGC_MINING_REPORT.as_posix()}") == before
            assert "annotation" not in json.loads(before)["bgcs"][0]


class TestTheModule:
    def test_the_allow_list_is_what_bgc_annotate_writes(self):
        from funsuite_bgc_np.bgc_annotate.export import ANNOTATED_GENES_TSV, ANNOTATED_GFF3, ANNOTATED_TSV, CURATED_COMPOUNDS_TSV

        assert list(EXPORT_FLAT_FILES) == [ANNOTATED_TSV, ANNOTATED_GFF3, ANNOTATED_GENES_TSV, CURATED_COMPOUNDS_TSV]
        assert GENBANK_NAME.match(f"clusters/{BGC}.gbk").group(1) == BGC
        assert GENBANK_NAME.match("clusters/../x.gbk") is None and GENBANK_NAME.match("clusters/a/b.gbk") is None

    def test_the_functions_refuse_what_the_endpoint_refuses(self, tmp_path):
        sample = tmp_path / SAMPLE
        sample.mkdir()
        with pytest.raises(AnnotationRowsRefused) as nothing:
            list_exports(sample)
        assert nothing.value.status == 404
        with pytest.raises(AnnotationRowsRefused) as nothing:
            export_archive_files(sample)
        assert nothing.value.status == 404
        with pytest.raises(AnnotationRowsRefused) as off_list:
            export_path(sample, "../x")
        assert off_list.value.status == 400

    def test_the_download_name_cannot_split_the_header_or_name_a_path(self):
        header = attachment_disposition('a"b\r\nSet-Cookie: x=1/../é.tsv')
        assert "\r" not in header and "\n" not in header
        assert header.startswith('attachment; filename="a_b__Set-Cookie__x_1_..__.tsv"; filename*=UTF-8\'\'')
        assert "%C3%A9" in header and "/" not in header.split("filename*=UTF-8''")[1]
