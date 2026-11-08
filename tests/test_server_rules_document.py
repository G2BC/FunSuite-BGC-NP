"""``GET /api/docs/features-and-rules``: the features and rules document of the version the server runs, which the web app shows at ``#/rules`` (T772a).

The document is read from a scratch ``docs/`` directory the handler is given (and, once, from the real checkout's); nothing here reads a
genome or runs a tool.
"""

from __future__ import annotations

import threading
import urllib.error
import urllib.request
from pathlib import Path

import pytest

from funsuite_bgc_np import provenance
from funsuite_bgc_np.server import FunSuiteServerHandler, JobManager
from funsuite_bgc_np.server.app import FunSuiteHTTPServer
from funsuite_bgc_np.server.rules_document import (
    MAX_DOCUMENT_BYTES,
    RULES_DOCUMENT_CONTENT_TYPE,
    RULES_DOCUMENT_ENDPOINT,
    RULES_DOCUMENT_MISSING,
    RULES_DOCUMENT_NAME,
    RulesDocumentUnavailable,
    package_docs_dir,
    read_rules_document,
)
from test_server import _send

REPO_ROOT = Path(__file__).resolve().parents[1]
DOCUMENT = "# Rules\n\n**X-1 A rule.** Text with `code` and <script>alert(1)</script>.\n\n| a | b |\n| - | - |\n| 1 | 2 |\n"


def serve(tmp_path: Path, docs_dir: Path | None):
    """``(httpd, base url)`` of the SHIPPED server class over a scratch dist / results / uploads tree, given ``docs_dir`` (``None``: the default, the checkout's)."""
    dist_dir = tmp_path / "dist"
    dist_dir.mkdir()
    (dist_dir / "index.html").write_text("<html></html>", encoding="utf-8")
    results_dir, upload_dir = tmp_path / "results", tmp_path / "uploads"
    results_dir.mkdir()
    upload_dir.mkdir()
    jm = JobManager()
    extra = {} if docs_dir is None else {"docs_dir": docs_dir}

    def handler(*args, **kwargs):
        return FunSuiteServerHandler(
            *args, dist_dir=dist_dir, results_dir=results_dir, upload_dir=upload_dir, job_manager=jm, **extra, **kwargs
        )

    httpd = FunSuiteHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=lambda: httpd.serve_forever(poll_interval=0.01), daemon=True).start()
    return httpd, f"http://127.0.0.1:{httpd.server_address[1]}"


@pytest.fixture
def scratch_docs(tmp_path):
    docs = tmp_path / "checkout" / "docs"
    docs.mkdir(parents=True)
    (docs / RULES_DOCUMENT_NAME).write_text(DOCUMENT, encoding="utf-8")
    return docs


@pytest.fixture
def known_provenance(monkeypatch):
    record = provenance.Provenance("a" * 40, False, 0, "9.9.9", "git")
    monkeypatch.setattr(provenance, "current_provenance", lambda: record)
    return record


def fetch(url: str, **kwargs):
    """``(status, body bytes, headers)``; HTTP errors are returned, not raised."""
    request = urllib.request.Request(url, **kwargs)
    try:
        response = urllib.request.urlopen(request)
    except urllib.error.HTTPError as err:
        response = err
    with response:
        return response.getcode(), response.read(), response.headers


class TestRulesDocumentEndpoint:
    @pytest.fixture
    def served(self, tmp_path, scratch_docs, known_provenance):
        httpd, base = serve(tmp_path, scratch_docs)
        yield base, scratch_docs
        httpd.shutdown()
        httpd.server_close()

    def test_it_answers_the_text_of_the_document_with_the_code_s_version_and_commit(self, served, known_provenance):
        base, docs = served
        status, body, headers = fetch(f"{base}{RULES_DOCUMENT_ENDPOINT}")
        assert status == 200
        assert body == (docs / RULES_DOCUMENT_NAME).read_bytes()
        assert headers["Content-Type"] == RULES_DOCUMENT_CONTENT_TYPE == "text/markdown; charset=utf-8"
        assert headers["Content-Length"] == str(len(body))
        assert headers["X-FunSuite-Version"] == "9.9.9"
        assert headers["X-FunSuite-Commit"] == known_provenance.commit
        assert headers["X-FunSuite-Dirty"] == "false"
        assert headers.get("Access-Control-Allow-Origin") is None  # no CORS header, as on every endpoint

    def test_a_commit_that_is_not_known_is_said_so_never_left_out(self, tmp_path, scratch_docs, monkeypatch):
        monkeypatch.setattr(provenance, "current_provenance", lambda: provenance.Provenance("not_available", None, None, "9.9.9", "not_available", "not a checkout"))
        httpd, base = serve(tmp_path, scratch_docs)
        try:
            _, _, headers = fetch(f"{base}{RULES_DOCUMENT_ENDPOINT}")
        finally:
            httpd.shutdown()
            httpd.server_close()
        assert headers["X-FunSuite-Commit"] == "not_available" and headers["X-FunSuite-Dirty"] == "not_available"

    def test_a_request_never_names_the_file(self, served):
        """No query part selects another file: the answer is the one document whatever the query says."""
        base, docs = served
        (docs.parent / "secret.md").write_text("never served", encoding="utf-8")
        (docs / "other.md").write_text("never served", encoding="utf-8")
        expected = (docs / RULES_DOCUMENT_NAME).read_bytes()
        for query in ("?file=../secret.md", "?name=other.md", "?path=/etc/passwd", "?sample=x&file=%2e%2e%2fsecret.md", "?"):
            status, body, _ = fetch(f"{base}{RULES_DOCUMENT_ENDPOINT}{query}")
            assert (status, body) == (200, expected), query

    def test_the_document_is_found_by_exact_path_only(self, served):
        base, docs = served
        (docs / "other.md").write_text("never served", encoding="utf-8")
        for path in (f"{RULES_DOCUMENT_ENDPOINT}/", f"{RULES_DOCUMENT_ENDPOINT}/other.md", "/api/docs/other.md", "/api/docs"):
            status, body, _ = fetch(f"{base}{path}")
            assert b"never served" not in body and b"A rule." not in body, path

    def test_a_foreign_host_name_is_refused_like_on_every_endpoint(self, served):
        base, _ = served
        status, data, _ = _send(f"{base}{RULES_DOCUMENT_ENDPOINT}", headers={"Host": "evil.example"})
        assert status == 403 and "DNS rebinding" in data["error"]

    def test_the_document_is_a_get_only(self, served):
        base, _ = served
        status, _, _ = _send(f"{base}{RULES_DOCUMENT_ENDPOINT}", body=b"{}", headers={"Content-Type": "application/json"})
        assert status in (404, 405, 501)


class TestAnInstallationWithoutTheDocument:
    @pytest.mark.parametrize("layout", ["no_docs_dir", "empty_docs_dir", "a_directory_of_that_name", "a_link_to_nowhere"])
    def test_it_answers_404_with_one_sentence_the_page_shows(self, tmp_path, layout):
        docs = tmp_path / "docs"
        if layout != "no_docs_dir":
            docs.mkdir()
        if layout == "a_directory_of_that_name":
            (docs / RULES_DOCUMENT_NAME).mkdir()
        if layout == "a_link_to_nowhere":
            (docs / RULES_DOCUMENT_NAME).symlink_to(tmp_path / "nowhere.md")
        httpd, base = serve(tmp_path, docs)
        try:
            status, data, _ = _send(f"{base}{RULES_DOCUMENT_ENDPOINT}")
        finally:
            httpd.shutdown()
            httpd.server_close()
        assert status == 404 and data["error"] == RULES_DOCUMENT_MISSING
        assert "not part of this installation" in data["error"] and data["error"].count(". ") == 1

    def test_a_link_to_a_file_outside_docs_is_not_this_installation_s_document(self, tmp_path):
        docs = tmp_path / "docs"
        docs.mkdir()
        (tmp_path / "outside.md").write_text("# not ours", encoding="utf-8")
        (docs / RULES_DOCUMENT_NAME).symlink_to(tmp_path / "outside.md")
        with pytest.raises(RulesDocumentUnavailable) as refused:
            read_rules_document(docs)
        assert refused.value.status == 404

    def test_a_link_inside_docs_is_followed(self, tmp_path):
        docs = tmp_path / "docs"
        (docs / "src").mkdir(parents=True)
        (docs / "src" / "real.md").write_text("# ours", encoding="utf-8")
        (docs / RULES_DOCUMENT_NAME).symlink_to(docs / "src" / "real.md")
        assert read_rules_document(docs).body == b"# ours"


class TestAnUnusableDocument:
    def test_a_file_over_the_cap_is_refused_never_served_cut(self, tmp_path):
        docs = tmp_path / "docs"
        docs.mkdir()
        (docs / RULES_DOCUMENT_NAME).write_bytes(b"x" * (MAX_DOCUMENT_BYTES + 1))
        with pytest.raises(RulesDocumentUnavailable) as refused:
            read_rules_document(docs)
        assert refused.value.status == 500 and "larger than" in str(refused.value)
        (docs / RULES_DOCUMENT_NAME).write_bytes(b"x" * MAX_DOCUMENT_BYTES)  # exactly the cap is served whole
        assert len(read_rules_document(docs).body) == MAX_DOCUMENT_BYTES

    def test_a_file_that_is_not_utf8_text_is_refused(self, tmp_path):
        docs = tmp_path / "docs"
        docs.mkdir()
        (docs / RULES_DOCUMENT_NAME).write_bytes(b"# ok\n\xff\xfe broken\n")
        with pytest.raises(RulesDocumentUnavailable) as refused:
            read_rules_document(docs)
        assert refused.value.status == 500 and "not UTF-8" in str(refused.value)

    def test_the_server_says_so_with_the_status(self, tmp_path):
        docs = tmp_path / "docs"
        docs.mkdir()
        (docs / RULES_DOCUMENT_NAME).write_bytes(b"\xff")
        httpd, base = serve(tmp_path, docs)
        try:
            status, data, _ = _send(f"{base}{RULES_DOCUMENT_ENDPOINT}")
        finally:
            httpd.shutdown()
            httpd.server_close()
        assert status == 500 and "not UTF-8" in data["error"]


def test_the_default_is_the_docs_of_the_checkout_the_package_runs_from(tmp_path, known_provenance):
    """No `docs_dir` given: the real `docs/features_and_rules.md` of this checkout, found from the package's own location."""
    assert package_docs_dir() == REPO_ROOT / "docs"
    httpd, base = serve(tmp_path, None)
    try:
        status, body, headers = fetch(f"{base}{RULES_DOCUMENT_ENDPOINT}")
    finally:
        httpd.shutdown()
        httpd.server_close()
    assert status == 200 and headers["Content-Type"] == RULES_DOCUMENT_CONTENT_TYPE
    assert body == (REPO_ROOT / "docs" / RULES_DOCUMENT_NAME).read_bytes()
    assert body.startswith(b"# FunSuite-BGC-NP")
