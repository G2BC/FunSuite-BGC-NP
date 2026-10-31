"""T620: the final output as downloads, ``GET /api/results/final-output``: manifest allow-list, checks shared with the results family, no write, no CORS."""

from __future__ import annotations

import hashlib
import json
import threading
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

import pytest
from test_annotation_exports_endpoint import _fetch
from test_annotation_rows_endpoint import _tree

from funsuite_bgc_np.server import FunSuiteHTTPServer, FunSuiteServerHandler, JobManager
from funsuite_bgc_np.server.app import FINAL_OUTPUT_ENDPOINT

SAMPLE = "NC_007199.1"
FILES = {f"{SAMPLE}.json": ("json", b'{"a": 1}'), f"{SAMPLE}.genes.tsv": ("genes", b"h\n1\n")}


@pytest.fixture
def server(tmp_path):
    dist_dir = tmp_path / "dist"
    dist_dir.mkdir()
    (dist_dir / "index.html").write_text("<html></html>", encoding="utf-8")
    results_dir = tmp_path / "results"
    results_dir.mkdir()
    (tmp_path / "uploads").mkdir()
    jm = JobManager()

    def handler(*args, **kwargs):
        return FunSuiteServerHandler(*args, dist_dir=dist_dir, results_dir=results_dir, upload_dir=tmp_path / "uploads", job_manager=jm, **kwargs)

    httpd = FunSuiteHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{httpd.server_address[1]}", results_dir
    httpd.shutdown()
    httpd.server_close()


def _final(sample: Path) -> Path:
    directory = sample / "h_final_output"
    directory.mkdir()
    lines = ["file\trole\tbytes\tsha256"]
    for name, (role, data) in FILES.items():
        (directory / name).write_bytes(data)
        lines.append(f"{name}\t{role}\t{len(data)}\t{hashlib.sha256(data).hexdigest()}")
    (directory / "manifest.tsv").write_text("\n".join(lines) + "\n", encoding="utf-8")
    (directory / "README.txt").write_text("readme\n", encoding="utf-8")
    (directory / "secret.txt").write_text("not in the manifest", encoding="utf-8")
    return directory


def _ask(base: str, **extra: str):
    return _fetch(f"{base}{FINAL_OUTPUT_ENDPOINT}?{urllib.parse.urlencode({'sample': SAMPLE, **extra})}")


def test_listing_and_download_follow_the_manifest(server):
    base, results = server
    _final(_tree(results))
    status, body, headers = _ask(base)
    assert status == 200 and "Access-Control-Allow-Origin" not in headers
    listing = json.loads(body)
    assert [f["name"] for f in listing["files"]] == [*FILES, "README.txt", "manifest.tsv"] and listing["dir"] == "h_final_output"
    status, body, headers = _ask(base, file=f"{SAMPLE}.genes.tsv")
    assert status == 200 and body == b"h\n1\n" and headers["Content-Type"].startswith("text/tab-separated-values")
    assert "attachment" in headers["Content-Disposition"]


def test_a_name_the_manifest_does_not_list_is_refused(server):
    base, results = server
    _final(_tree(results))
    for name in ("secret.txt", "../consolidated/fungi_bgc_consolidated.json", "nope.json"):
        assert _ask(base, file=name)[0] == 400
    assert _ask(base, sample="missing")[0] == 404


def test_a_changed_file_is_a_conflict_and_no_final_output_is_a_404(server):
    base, results = server
    sample = _tree(results)
    assert _ask(base)[0] == 404  # no manifest yet
    directory = _final(sample)
    (directory / f"{SAMPLE}.json").write_bytes(b'{"a": 2}')
    assert _ask(base, file=f"{SAMPLE}.json")[0] == 409


def test_one_bgc_genbank_is_cut_on_request_from_the_final_genbank_and_never_stored(server):
    """T621 (D-O5): ``?bgc=<region_id>`` slices ``<sample>.gbk`` to the region and keeps the features inside it; a bad id is 400, an unknown one 404; nothing is written."""
    from Bio.Seq import Seq
    from Bio.SeqFeature import FeatureLocation, SeqFeature
    from Bio.SeqRecord import SeqRecord
    from Bio import SeqIO
    import io

    base, results = server
    sample = _tree(results)
    record = SeqRecord(Seq("ACGT" * 50), id="ctg1", name="ctg1", description="x", annotations={"molecule_type": "DNA"})
    record.features = [
        SeqFeature(FeatureLocation(20, 100, strand=1), type="region", qualifiers={"region_id": ["BGC_001"]}),
        SeqFeature(FeatureLocation(30, 60, strand=1), type="CDS", qualifiers={"locus_tag": ["G1"]}),
        SeqFeature(FeatureLocation(150, 180, strand=1), type="CDS", qualifiers={"locus_tag": ["OUTSIDE"]}),
    ]
    buffer = io.StringIO()
    SeqIO.write(record, buffer, "genbank")
    data = buffer.getvalue().encode()
    directory = sample / "h_final_output"
    directory.mkdir()
    (directory / f"{SAMPLE}.gbk").write_bytes(data)
    (directory / "manifest.tsv").write_text(f"file\trole\tbytes\tsha256\n{SAMPLE}.gbk\tgbk\t{len(data)}\t{hashlib.sha256(data).hexdigest()}\n", encoding="utf-8")
    before = sorted(p.name for p in directory.iterdir())
    status, body, headers = _ask(base, bgc="BGC_001")
    cut = next(SeqIO.parse(io.StringIO(body.decode()), "genbank"))
    assert status == 200 and len(cut.seq) == 80 and [f.type for f in cut.features if f.type == "CDS"] == ["CDS"] and "OUTSIDE" not in body.decode()
    assert "attachment" in headers["Content-Disposition"] and "BGC_001" in headers["Content-Disposition"]
    assert _ask(base, bgc="BGC_404")[0] == 404 and _ask(base, bgc="../x")[0] == 400
    assert sorted(p.name for p in directory.iterdir()) == before  # cut on request, not stored
