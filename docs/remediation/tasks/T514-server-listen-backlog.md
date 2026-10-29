# T514 · The web server's listen backlog: concurrent opens are refused beyond five under load

**Status:** done (branch `t514-server-listen-backlog`, this commit; cause measured with the accept loop held and in two live servers, `FunSuiteHTTPServer` with backlog 128 answers 300 of 300 simultaneous requests where the stdlib class lost 36 to 42 of 100; `ruff check` 0; `python -m pytest -m "not integration" -q` twice: 7328 passed, 127 deselected both times; not verified: Linux, where an overflowing SYN is retried and not reset, so the held-loop tests pass without the fix there; no browser was driven)

**Feature:** Web server (`server/app.py`, `funsuite view`) · found by the round 14 full unit runs, 2026-10-29

Python · effort S · depends on: none · related: T151 (the opened sample writes nothing: the test that failed), T123 (upload hygiene, the other place the server's socket limits live)

This file is self-contained. Board protocol as for every card (one task = one branch = one commit in its own worktree). The server's security behaviour
(Host/Origin guard, upload allow-list, body caps, loopback bind by default) is not part of this card and must not change.

## Why this card exists

`tests/test_server.py::TestOpeningASampleWritesNothing::test_concurrent_opens_all_serve_the_same_dataset_and_write_nothing` failed in most full unit
runs of round 14 on the author's Mac while other work loaded it (load average about 9), with `assert len(answers) == 8` -> `5 == 8`, and passed alone
every time. The test starts 8 threads that each `GET /api/results?sample=S1`; a thread whose request raises dies without appending, so 3 of 8 requests
raised and nothing said which error.

The cause is not the test: `http.server.ThreadingHTTPServer` inherits `socketserver.TCPServer.request_queue_size = 5`, the argument of `listen()`.
`funsuite view` builds a plain `ThreadingHTTPServer((host, port), handler)` (`server/app.py`, `run_server`), the handler speaks HTTP/1.0 (no
`protocol_version`, so every request is a new connection: the live server answers `HTTP/1.0 200 OK`), and a browser opens up to six connections
per host at once when a page loads (the bundle, the stylesheet and the page's API calls). While the accept loop is busy (a loaded host; a handler holding the GIL), more than five
connections that arrive together overflow the kernel's accept queue and the extra ones are lost: on macOS the three-way handshake finishes from the
client's side and the connection is then reset, so the browser's request fails with a network error although the server is up.

## Task

1. **Prove the cause first, with no reliance on machine load.** Build a real `ThreadingHTTPServer` (bound and listening, so the kernel's accept queue
   exists), hold its accept loop (do not call `serve_forever`), open N connections, then start the loop and count the answers. Record what was measured.
   If the cause is another, stop and fix that.
2. **Fix it once.** `server/app.py` gets `class FunSuiteHTTPServer(ThreadingHTTPServer)` with `request_queue_size` set from one documented constant
   (`SERVER_LISTEN_BACKLOG`), everything else (`daemon_threads`, `allow_reuse_address`, the address family) as the stdlib class has it; `run_server`
   uses it and so do the test fixtures that build a server (`tests/test_server.py`, `test_annotation_rows_endpoint.py`,
   `test_annotation_exports_endpoint.py`, `test_report_names.py`), so the tests exercise what ships.
3. **Make the concurrent-opens test deterministic.** The 8 connections are opened and queued while the accept loop is held, the loop is then started,
   and each thread's exception is recorded (`errors`, named by thread) instead of killing the thread silently. It must fail on the base under the
   reproduction of step 1 (5 answered of 8, 3 named errors) and pass with the fix. A second test holds the loop with 32 connections of the real
   `/api/health` and checks that every one is answered, and pins the constants of the class.
4. **Docs.** `CLAUDE.md`'s sentence on the server names the class and the number's home; the Outcome records the measurement.

## Verify

```bash
python -m pytest tests/test_server.py -q -k "ListenBacklog or concurrent_opens"
python -m pytest -m "not integration" -q
ruff check src workflow tests
```

Live: `funsuite view <scratch results> --upload-dir <scratch uploads> --host 127.0.0.1 --port 8514 --no-browser`, then about 20 concurrent `GET
/api/health` from a script, all answered.

## Acceptance

- The measurement of step 1 is recorded in the Outcome and shows the cause (the queue of five), not the load.
- `funsuite view` serves with a listen backlog of `SERVER_LISTEN_BACKLOG`, in one place, with the reason next to it.
- The concurrent-opens test fails on the stdlib class and passes on `FunSuiteHTTPServer`, whatever the load of the host; a failing request names its error.
- No security behaviour of the server changed.

## Outcome

**Cause (step 1, measured on macOS 27.2, Python 3.12.14, 2026-10-29; scripts in the session scratchpad `T514/`).**

- A bare listening socket, no `accept()` at all: `listen(5)` held 5 of 100 connections; `listen(128)` held all. The other 95 completed the handshake from the
  client's side (`connect()` returned 0) and were reset afterwards (the first `send` raised `BrokenPipeError`, the first read `ConnectionResetError`).
- A real `ThreadingHTTPServer` bound and listening with its accept loop held (no `serve_forever`), N connections opened, the loop then started, one
  `GET` per connection: with `request_queue_size` 5, N = 5 -> 5 answered, N = 6 -> 5, N = 8 -> 5 answered and 3 reset (the `5 == 8` of the report), N = 32 -> 5
  answered and 27 reset; with 128, all N answered. The count is the queue's, not the machine's.
- The original racing test (copied from the base commit, unchanged) at the host's load of the moment (load average 7 to 9, other jobs running): 5 of 20 runs failed
  with the stdlib backlog (`7 == 8`, `6 == 8`, `5 == 8`: how many connections the loop reached before the queue was full), 0 of 20 with only the backlog set to 128.
- Live, the same bursts at two real `funsuite view` servers on this host: the base (main checkout, stdlib class, port 8515) failed 36, 36 and 42 of 100 requests
  in 5 rounds of 20 simultaneous `GET /api/health` (`URLError`, `ConnectionResetError`); the branch (`FunSuiteHTTPServer`, port 8514) answered 300 of 300. The live
  server answers `HTTP/1.0 200 OK`, so each request is a new connection.

**Change.** `server/app.py`: `SERVER_LISTEN_BACKLOG = 128` (the one place, with the reason) and `class FunSuiteHTTPServer(ThreadingHTTPServer)` setting only
`request_queue_size`; `daemon_threads` (True), `allow_reuse_address` and the address family are the stdlib class's, as before. `run_server` builds it; `server/__init__.py`
exports it. No handler, guard, allow-list or body cap was touched. Tests: the five fixtures that built a stdlib server (`test_server.py` twice, `test_annotation_rows_endpoint.py`,
`test_annotation_exports_endpoint.py`, `test_report_names.py`) build the shipped class (the `FakeServer` monkeypatches of `run_server` name `FunSuiteHTTPServer`); `test_server.py`
gets `build_server` (port 0, no free-port race), `HeldServer` / `held_server` (accept loop held until `release()`), `_queue_connections`, `_get_on_queued_connections` (one thread per
connection, each error recorded by name) and `TestListenBacklog` (class pinned to the stdlib one plus its backlog; 32 queued connections of the real `/api/health` all answered;
a scan that no server is built from `ThreadingHTTPServer((...` in the package or the tests). The concurrent-opens test queues its 8 connections while the loop is held and passes
its errors to the assertion. With the shipped class's backlog put back to 5 the three tests that rely on it fail (`request 5: ConnectionResetError ...`, 3 errors of 8 in the
concurrent-opens test, 27 of 32 in the burst), and the scan test fails when a fixture is switched back to the stdlib class.

**Not changed, on purpose.** A kernel that drops the SYN of an overflowing connection (Linux) retries it after about a second, so there the old backlog slowed a burst instead of
failing it: the held-loop tests pass on any platform with the fix and fail without it on macOS / BSD (and the class and constant are pinned everywhere). The accept loop itself
(`serve_forever`'s 0.5 s poll, one thread per connection) is unchanged.

**Verified.** `ruff check src workflow tests`: All checks passed. `python -m pytest -m "not integration" -q` (twice, with other jobs loading the Mac, load average 7 to 9): 7328 passed,
127 deselected, 724 subtests passed, in 360 s and 304 s. The four T514 tests, run ten times in a row under the same load: 10 of 10 passed. Live: `funsuite view` from the branch
on port 8514 and from the main checkout's code (the base) on port 8515, both on a scratch results / uploads tree, both stopped with `kill <pid>`; the main checkout was only read.
