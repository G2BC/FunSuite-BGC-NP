# T123 · Uploads: the rejection message omits accepted extensions, and the whole multipart body is parsed in memory (found in T63, T61)

Phase 4 · effort M · depends on: T61, T63; after T65 (source offer edits `server/app.py`), T100, T116 (same file) · spec: —

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, and the files listed under **Files**. Do not read the audit report or other task files.

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, and the files the card lists. Do **not** read the audit report, its journals, or other task files. If the card says "spec: C1.3", the task file already embeds that paragraph.
2. Budget: one task = one branch = one commit. A card lists at most ~10 files; if the work grows beyond that, stop, split the remainder into a new card in `docs/remediation/tasks/`, and commit what is done and green.
3. Rules that apply to every card: never reimplement a wrapped tool's algorithm; a missing binary/package/weight is a loud preflight failure; any value not produced by upstream carries `method: funsuite-heuristic:<name>` (T01) or is `null`; anything marked *unverified* in the card is verified against the named upstream source (fetch it) before it is coded, never guessed; a wrapper that cannot run on this host is marked unverified in its docstring and README.
4. Every task ends with: its `Verify` commands run and their output reported honestly; docs touched in the card updated; the Conventional-Commits message printed (commit only when asked); the task's checkbox ticked in `docs/remediation/README.md`.
5. Statuses in `docs/remediation/README.md`: `todo` / `in-progress (branch)` / `done (commit)` / `blocked (why)`.

## Standing rules

never reimplement a wrapped tool's core algorithm; a missing binary/package/weight is a loud preflight failure, never a silent fallback; any value not produced by the upstream tool says so in its `method`/provenance field; a wrapper that cannot be exercised on this host is marked **unverified pending an environment where the real tool is present**. Efforts: S < 1 day, M 1–3 days, L 3–7 days, XL > 1 week.

## Why this card exists (state on 2026-09-29, tip `322d859`)

- **(25) The message lists fewer extensions than the allow-list.** `STEP1_ALLOWED_EXTENSIONS` (`server/app.py:47-60`) accepts `.gbk .gbff .gb .genbank .fasta .fna .fa .gff .gff3 .zip .tar.gz .tgz`; `_handle_upload` rejects with a text that names `.gbk, .gbff`, `.fasta, .fna, .fa`, `.gff, .gff3` and `.zip, .tar.gz` (`:585-591`): `.gb`, `.genbank` and `.tgz` are accepted but never mentioned, and the staging code later treats `.gb`/`.genbank` as GenBank (`:644-646`).
- **(26) The multipart body is held in memory several times.** `MAX_UPLOAD_BYTES = 2 GiB` (`:75`). `_read_multipart_files` (`:464-497`) does `body_bytes = self.rfile.read(content_length)` (`:479`), feeds it to `email.parser.BytesFeedParser` (`:481-484`, which builds its own copy of every part), then takes `part.get_payload(decode=True)` (`:489`, another copy) into `uploaded_files`, and `_handle_upload` keeps the list (`named_files`) while writing each file with `write_bytes` (`:629`). The T61 comment above the constant says it: "A request body is read into memory whole". A 2 GiB genome archive can therefore need several GiB of resident memory in the server process for the duration of the request (a multiple of the upload, an estimate to measure), on a localhost tool that also runs the pipeline. `cgi` (the old stdlib multipart reader) is deprecated and gone in Python 3.13; the project targets 3.10+ and has no web framework (CLAUDE.md: stdlib `ThreadingHTTPServer`).

## Task card

**T123 · Upload message and a streaming multipart reader** — M · spec — · depends T61, T63 (after T65, T100, T116)

Files: `src/funsuite_bgc_np/server/app.py` (`_read_multipart_files`, `_handle_upload`, `_handle_interproscan_tsv_upload`, `STEP1_ALLOWED_EXTENSIONS`), possibly a new small module `src/funsuite_bgc_np/server/multipart.py` (a stdlib-only reader), `tests/test_server.py`, `README.md` (upload limits), `docs/` web section if it states memory behaviour.

Do:
1. **(25)** Build the rejection text from `STEP1_ALLOWED_EXTENSIONS` (grouped GenBank / FASTA / GFF / archive), so it can never disagree with the allow-list; a test compares the message with the set.
2. **(26)** Replace the in-memory parse by a streaming one: read the request body from `rfile` in bounded chunks (for example 1 MiB), find the multipart boundary across chunk edges (RFC 2046 §5.1, RFC 7578), parse each part's headers, and write each file part straight to a temporary file inside the upload root, never holding a whole part in memory. Keep every T61 guard: the `Content-Length` cap before reading (`MAX_UPLOAD_BYTES`, 413), `upload_file_name` for the stored name, `is_allowed_step1_file` before anything is stored, `plain_name` for sample names, the Host/Origin guard, the archive member/size caps, and the "Empty request payload" / "No files found" errors. The parts' count and each part's size are bounded (a part over the cap is refused mid-stream and its temporary file removed). No new dependency (CLAUDE.md: propose it first); if a dependency such as `python-multipart` looks better, stop and write that proposal instead.
3. Cleanup: a refused or aborted upload leaves no temporary file (`try/finally`), and the staging directory logic works from the on-disk files (moving them) instead of `bytes`.
4. Tests: a multi-part body with a boundary split across chunk boundaries (chunk size 1 in the test), two files, a file whose content contains the boundary prefix, CRLF handling, a truncated body (client closed early), a part over the cap; peak memory on a 200 MB synthetic upload measured with `tracemalloc` stays a small constant (state the number); the InterProScan TSV route keeps working.

Verify:

```bash
conda activate funsuite-bgc-np
python -m pytest tests/test_server.py -q
python -m pytest -m "not integration" -q
ruff check src workflow tests
# peak memory of the server on a 300 MB upload, before and after the change (same commands each time)
B="$(mktemp -d)" && (echo ">c1"; head -c 300000000 /dev/zero | tr '\0' 'A') > "$B/big.fasta"
funsuite view "$B/results" --host 127.0.0.1 --port 8080 --no-browser --upload-dir "$B/uploads" --log-dir "$B/logs" &
SRV=$!; sleep 5
(while kill -0 $SRV 2>/dev/null; do ps -o rss= -p $SRV; sleep 0.5; done | sort -n | tail -1 > "$B/peak_rss_kb") &
curl -sS -F "file=@$B/big.fasta" -H "Origin: http://127.0.0.1:8080" http://127.0.0.1:8080/api/upload | head -c 300
kill $SRV; sleep 1; cat "$B/peak_rss_kb"       # peak RSS in KiB
```

(`kill`, not Ctrl-C: a backgrounded `funsuite view` ignores SIGINT.)

Done when: the rejection text is derived from the allow-list, an upload's memory use no longer grows with its size, every T61 guard still holds (tests), and the measured peak is recorded in the commit message.

Commit: `fix(server): derive the upload error from the allow-list; stream multipart bodies to disk`

## Reporting

End with: the `Verify` output (honest, including failures), the docs you updated, the Conventional Commits message, and the status update in `docs/remediation/README.md`.
