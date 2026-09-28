# T61 · Web server security

Phase 4 · effort S · depends on: — · spec: C4.3

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, and the files listed under **Files**. Do not read the audit report or other task files.

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, and the files the card lists. Do **not** read the audit report, its journals, or other task files. If the card says "spec: C1.3", the task file already embeds that paragraph.
2. Budget: one task = one branch = one commit. A card lists at most ~10 files; if the work grows beyond that, stop, split the remainder into a new card in `docs/remediation/tasks/`, and commit what is done and green.
3. Rules that apply to every card: never reimplement a wrapped tool's algorithm; a missing binary/package/weight is a loud preflight failure; any value not produced by upstream carries `method: funsuite-heuristic:<name>` (T01) or is `null`; anything marked *unverified* in the card is verified against the named upstream source (fetch it) before it is coded, never guessed; a wrapper that cannot run on this host is marked unverified in its docstring and README.
4. Every task ends with: its `Verify` commands run and their output reported honestly; docs touched in the card updated; the Conventional-Commits message printed (commit only when asked); the task's checkbox ticked in `docs/remediation/README.md`.
5. Statuses in `docs/remediation/README.md`: `todo` / `in-progress (branch)` / `done (commit)` / `blocked (why)`.

Dependencies are minimal by design: Phase 1 cards unblock everything; Phase 2 cards (relabel/delete) need only T01; Phase 3 wrappers need T01–T04 and, where noted, T06/T34.

## Standing rules

never reimplement a wrapped tool's core algorithm; a missing binary/package/weight is a loud preflight failure, never a silent fallback; any value not produced by the upstream tool says so in its `method`/provenance field; a wrapper that cannot be exercised on this host is marked **unverified pending an environment where the real tool is present**. Efforts: S < 1 day, M 1–3 days, L 3–7 days, XL > 1 week.

## Review (2026-09-28, `origin/main` `cb5c3ea`)

Partly done; the core items are open. Every line reference in the original card had shifted, and `/api/run` no longer exists (it is `POST /api/pipeline/start`).
- **Done.** The launcher refuses any field naming a tool location or server path (`LAUNCHER_PATH_FIELDS`, `app.py:82-95`, checked at `:490-498`, T70). Results lookup matches the directory name exactly (`:678-698`), and download uses the basename (`:736-738`). The TSV-upload `sample` is sanitised (`:349-355`) and staged inputs are resolve-checked (`:336-344`). Tests: `tests/test_server.py:244` (exact-name results lookup, tries `..`), `:742` (TSV rejections), `:761` (path-field refusal), `:329` (404 download).
- **Open.** Upload filename: `dest_file = staging_dir / fn` with `fn` raw from `part.get_filename()` (`:322`, `:434-436`); a `../` or absolute name escapes. Archives: zip (`:441-448`) already strips `..` and absolute members but has no size or member-count cap; tar (`:449-456`) calls `extractall` with no `filter`. `input_folder` (`:501,527-534`) is only checked with `.exists()`. The host default is still `0.0.0.0` (`cli.py:1087-1089`, `:1757`, `:2318`; `run_server` `app.py:781`). CORS `*` is set on every response (`end_headers`, `app.py:156-160`) and again for downloads (`:774`), so downloads carry it twice.
- **New.** The request's `sample_name` (`app.py:500`) is not sanitised and reaches `pipeline_runner.py:435` as `out_root / sample_name`, so a job can write outside the results root. Request bodies are read unbounded (`rfile.read(Content-Length)`, `:308-313`, `:480-481`), and `cpus` is unbounded (`:504`). Dropping CORS does not stop cross-site requests: a multipart upload is a "simple" request, and `/api/pipeline/start` does not check `Content-Type`, so a `text/plain` JSON body starts a job without a preflight. An `Origin`/`Host` check also covers DNS rebinding once the server binds localhost.

## Task card

**T61 · Web server security** — S · spec C4.3
Files (line numbers as of `cb5c3ea`): `src/funsuite_bgc_np/server/app.py` (upload `:308-456`, start `:480-596`, `end_headers` `:156-160`, download `:774`, `run_server` `:781`, the comment at `:77-81`), `src/funsuite_bgc_np/server/pipeline_runner.py:435`, `src/funsuite_bgc_np/cli.py` (`--host` `:1087-1089`, `:1757`, `:2318`), `tests/test_server.py`, `README.md` (serve section `:561-563`), `CLAUDE.md` (Gotchas: "binds `0.0.0.0` by default").
Do:
- Upload names: `Path(fn).name`, then `resolve()` must stay under `staging_dir`; refuse otherwise.
- Archives: `tarfile.extractall(filter="data")` (the env runs Python 3.12); caps on total uncompressed size and member count for zip and tar.
- `input_folder` must resolve under an allow-listed root (the upload staging root); `sample_name` must be a plain name (the same rule as the TSV `sample`).
- Cap the request body size and `cpus`.
- Default `--host 127.0.0.1` everywhere; binding elsewhere stays possible and is documented as unauthenticated.
- Drop `Access-Control-Allow-Origin: *` (the Vite dev server proxies same-origin, `web/vite.config.ts`). Refuse state-changing requests whose `Origin` is not the server's own, and require `Content-Type: application/json` on `/api/pipeline/start`.
- Docs: README serve section (also fix `:563`, which says Vite proxies to `:8000`; `web/vite.config.ts:12` targets `:8080`), the `CLAUDE.md` Gotchas line, and the `app.py:77-81` comment.
Verify: `python -m pytest tests/test_server.py -q` with new tests for `../` and absolute upload names, a tar member escaping, an oversized archive, an `input_folder` and a `sample_name` outside the root, a cross-origin start and a `text/plain` start; `python -m pytest -m "not integration" -q`; `funsuite view --no-browser` prints `127.0.0.1`; the web app still uploads and starts a run through the Vite proxy (`npm --prefix web run dev`).
Commit: `fix(server): sanitise uploads and run paths, bind localhost, refuse cross-origin writes`

## Specification (from the audit report, Section C4.3)

- **C4.3 Web server security.** Sanitize upload names (`basename` + `resolve()` inside `staging_dir`, `app.py:276`); `tarfile.extractall(filter='data')` and size-bounded extraction (:294); validate `/api/run` `input_folder` against an allow-list root (:359); default `--host 127.0.0.1`; drop `Access-Control-Allow-Origin: *` or scope it.

## Reporting

End with: the `Verify` output (honest, including failures), the docs you updated, the Conventional Commits message, and the status update in `docs/remediation/README.md`.
