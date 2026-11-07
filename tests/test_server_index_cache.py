"""``index.html`` is never served from a stale cache (T456).

Vite writes the page under a fixed name and its scripts and styles under content-hash names, so an ``index.html`` a
browser kept past a rebuild runs the old script against the new server (the 2026-10-22 update). The server sends
``Cache-Control: no-store`` for every ``index.html`` it serves, however it reaches it, and leaves the hashed assets alone.
Every test builds the SHIPPED server class (``FunSuiteHTTPServer``, T514) over a scratch ``dist/``.
"""

from __future__ import annotations

import http.client
import threading
from pathlib import Path

import pytest

from funsuite_bgc_np.server import FunSuiteServerHandler, JobManager
from funsuite_bgc_np.server.app import INDEX_CACHE_CONTROL, FunSuiteHTTPServer

PAGE = b'<html><head><script type="module" src="./assets/index-AbCd1234.js"></script></head><body>FunSuite UI</body></html>'
SCRIPT = b"console.log('hashed asset');\n"


def serve(tmp_path: Path, handler_class=FunSuiteServerHandler):
    """``(httpd, port)`` of the shipped server class over a scratch ``dist/``, accepting connections."""
    dist = tmp_path / "dist"
    (dist / "assets").mkdir(parents=True)
    (dist / "index.html").write_bytes(PAGE)
    (dist / "assets" / "index-AbCd1234.js").write_bytes(SCRIPT)
    (dist / "favicon.svg").write_text("<svg xmlns='http://www.w3.org/2000/svg'/>", encoding="utf-8")
    (dist / "sub").mkdir()
    (dist / "sub" / "index.html").write_bytes(b"<html>sub</html>")
    (tmp_path / "results").mkdir()
    (tmp_path / "uploads").mkdir()
    jobs = JobManager()

    def handler(*args, **kwargs):
        return handler_class(*args, dist_dir=dist, results_dir=tmp_path / "results", upload_dir=tmp_path / "uploads", job_manager=jobs, **kwargs)

    httpd = FunSuiteHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=httpd.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True).start()  # a short poll: shutdown() waits for it
    return httpd, httpd.server_address[1]


@pytest.fixture(scope="module")
def server(tmp_path_factory):
    httpd, port = serve(tmp_path_factory.mktemp("t456"))
    yield port
    httpd.shutdown()
    httpd.server_close()


class KeepAliveHandler(FunSuiteServerHandler):
    """The shipped handler on HTTP/1.1, so one handler instance answers several requests on a connection."""

    protocol_version = "HTTP/1.1"


@pytest.fixture(scope="module")
def keep_alive_server(tmp_path_factory):
    httpd, port = serve(tmp_path_factory.mktemp("t456-keep-alive"), KeepAliveHandler)
    yield port
    httpd.shutdown()
    httpd.server_close()


def fetch(port: int, target: str, *, method: str = "GET", headers: dict[str, str] | None = None):
    """``(status, headers, body)`` of one request, nothing followed."""
    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
    try:
        connection.request(method, target, headers=headers or {})
        response = connection.getresponse()
        return response.status, response, response.read()
    finally:
        connection.close()


def cache_control(response) -> str | None:
    return response.getheader("Cache-Control")


@pytest.mark.parametrize("target", ["/", "/index.html", "/?sample=demo", "/index.html?v=3", "/sub/"])
def test_server_index_html_is_not_cached_whichever_path_reaches_it(server, target):
    status, response, body = fetch(server, target)
    assert status == 200 and body.startswith(b"<html")
    assert cache_control(response) == INDEX_CACHE_CONTROL == "no-store"


@pytest.mark.parametrize("target", ["/bgcs/BGC_001", "/gcf-network", "/anything/at/all"])
def test_server_spa_fallback_serves_index_html_with_the_same_cache_policy(server, target):
    status, response, body = fetch(server, target)
    assert status == 200 and body == PAGE
    assert cache_control(response) == "no-store"


def test_server_head_of_index_html_carries_the_same_cache_policy(server):
    status, response, body = fetch(server, "/", method="HEAD")
    assert status == 200 and body == b""
    assert cache_control(response) == "no-store" and int(response.getheader("Content-Length")) == len(PAGE)


def test_server_hashed_assets_keep_their_caching(server):
    """A hashed asset is the right file for the index.html that names it, whenever it was kept."""
    for target in ("/assets/index-AbCd1234.js", "/favicon.svg"):
        status, response, _ = fetch(server, target)
        assert status == 200
        assert "no-store" not in (cache_control(response) or ""), target
        assert response.getheader("Last-Modified"), "the stdlib's validators are still sent"
    status, response, body = fetch(server, "/assets/index-AbCd1234.js")
    assert body == SCRIPT and response.getheader("Content-Type", "").startswith(("text/javascript", "application/javascript"))


def test_server_cache_policy_does_not_reach_a_missing_file_or_the_api(server):
    status, response, _ = fetch(server, "/assets/missing-0000.js")
    assert status == 404 and cache_control(response) is None
    status, response, _ = fetch(server, "/api/health")
    assert status == 200 and cache_control(response) is None


def test_server_cache_policy_is_not_left_on_a_kept_connection(keep_alive_server):
    """One response only: the response that used the policy clears it, so the next request of the same handler is clean."""
    connection = http.client.HTTPConnection("127.0.0.1", keep_alive_server, timeout=10)
    try:
        for target, expected in (("/", "no-store"), ("/api/health", None), ("/favicon.svg", None), ("/", "no-store"), ("/assets/missing.js", None)):
            connection.request("GET", target)
            response = connection.getresponse()
            response.read()
            assert response.version == 11, "the connection is kept: this is one handler instance"
            assert cache_control(response) == expected, target
    finally:
        connection.close()


def test_server_cache_policy_keeps_every_security_rule(server):
    """No CORS header, a non-loopback Host still refused on the page, a state-changing request from a foreign Origin refused."""
    status, response, _ = fetch(server, "/")
    assert status == 200 and response.getheader("Access-Control-Allow-Origin") is None
    status, response, _ = fetch(server, "/", headers={"Host": f"evil.example:{server}"})
    assert status == 403 and cache_control(response) is None
    status, response, _ = fetch(server, "/index.html", method="HEAD", headers={"Host": f"evil.example:{server}"})
    assert status == 403
    connection = http.client.HTTPConnection("127.0.0.1", server, timeout=10)
    try:
        connection.request("POST", "/api/pipeline/stop", body=b"{}", headers={"Content-Type": "application/json", "Origin": "http://evil.example"})
        assert connection.getresponse().status == 403
    finally:
        connection.close()
