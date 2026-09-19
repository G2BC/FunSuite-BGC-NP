"""Multi-threaded REST and static HTTP server for FunSuite-BGC-NP."""

from __future__ import annotations

import contextlib
import email
import email.policy
import io
import json
import logging
import os
import shutil
import socketserver
import sys
import tarfile
import urllib.parse
import webbrowser
import zipfile
from email.parser import BytesFeedParser
from functools import partial
from http import HTTPStatus
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

# Force headless non-GUI matplotlib backend (Agg) for thread safety across workers
os.environ["MPLBACKEND"] = "Agg"
try:
    import matplotlib
    matplotlib.use("Agg", force=True)
except Exception:
    pass

from ..base import extract_sample_name
from .job_manager import JobManager, global_job_manager
from .pipeline_runner import enrich_consolidated_json, launch_pipeline_async

logger = logging.getLogger(__name__)

# Valid extensions strictly required to start Step 1
STEP1_ALLOWED_EXTENSIONS = {
    ".gbk",
    ".gbff",
    ".gb",
    ".genbank",
    ".fasta",
    ".fna",
    ".fa",
    ".gff",
    ".gff3",
    ".zip",
    ".tar.gz",
    ".tgz",
}


def is_allowed_step1_file(filename: str) -> bool:
    fn_lower = filename.lower()
    if fn_lower.endswith(".tar.gz") or fn_lower.endswith(".tgz"):
        return True
    _, ext = os.path.splitext(fn_lower)
    return ext in STEP1_ALLOWED_EXTENSIONS


class FunSuiteServerHandler(SimpleHTTPRequestHandler):
    """HTTP Request Handler providing REST API and serving compiled static assets."""

    server_version = "FunSuite-Server/1.0"

    def __init__(
        self,
        *args: Any,
        dist_dir: Path,
        results_dir: Path,
        upload_dir: Path,
        job_manager: JobManager = global_job_manager,
        **kwargs: Any,
    ) -> None:
        self.dist_dir = dist_dir
        self.results_dir = results_dir
        self.upload_dir = upload_dir
        self.job_manager = job_manager
        super().__init__(*args, directory=str(dist_dir), **kwargs)

    # -----------------------------------------------------------------
    # CORS & HEADERS
    # -----------------------------------------------------------------
    def end_headers(self) -> None:
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS, PUT, DELETE")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, Authorization, X-Requested-With")
        super().end_headers()

    def do_OPTIONS(self) -> None:
        self.send_response(HTTPStatus.NO_CONTENT)
        self.end_headers()

    # -----------------------------------------------------------------
    # JSON HELPER RESPONSES
    # -----------------------------------------------------------------
    def send_json_response(self, data: Any, status: int = 200) -> None:
        payload = json.dumps(data, indent=2).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def send_error_json(self, message: str, status: int = 400) -> None:
        self.send_json_response({"error": message, "status": status}, status=status)

    # -----------------------------------------------------------------
    # GET ROUTING
    # -----------------------------------------------------------------
    def do_GET(self) -> None:
        parsed_url = urllib.parse.urlparse(self.path)
        path = parsed_url.path
        query = urllib.parse.parse_qs(parsed_url.query)

        if path == "/api/health":
            self.send_json_response({"status": "healthy", "service": "FunSuite-BGC-NP Server", "version": "1.0.0"})
            return

        if path == "/api/pipeline/status":
            job_id = query.get("job_id", [None])[0]
            job = self.job_manager.get_job(job_id) if job_id else self.job_manager.get_active_job()
            if not job:
                self.send_json_response({"status": "idle", "job": None})
                return
            self.send_json_response({"status": job.status, "job": job.to_dict()})
            return

        if path == "/api/pipeline/logs":
            job_id = query.get("job_id", [None])[0]
            offset_str = query.get("offset", ["0"])[0]
            try:
                offset = int(offset_str)
            except ValueError:
                offset = 0

            job = self.job_manager.get_job(job_id) if job_id else self.job_manager.get_active_job()
            if not job:
                self.send_json_response({"job_id": None, "offset": offset, "lines": [], "total_logs": 0})
                return

            lines = self.job_manager.get_logs(job.id, offset=offset)
            self.send_json_response(
                {
                    "job_id": job.id,
                    "offset": offset + len(lines),
                    "lines": lines,
                    "total_logs": len(job.logs),
                    "status": job.status,
                    "progress_percent": job.progress_percent,
                    "current_step": job.current_step,
                }
            )
            return

        if path == "/api/samples":
            samples = self._list_available_samples()
            self.send_json_response({"samples": samples})
            return

        if path == "/api/results":
            sample_id = query.get("sample", [None])[0]
            result_json = self._load_sample_results(sample_id)
            if result_json is None:
                self.send_error_json(f"No consolidated results found for sample '{sample_id}'", status=404)
                return
            self.send_json_response(result_json)
            return

        if path in ("/api/results/download", "/api/download"):
            self._handle_download(query)
            return

        # Static assets fallback for SPA
        # If path does not have an extension and is not an existing file, serve index.html
        local_path = (self.dist_dir / path.lstrip("/")).resolve()
        if not local_path.is_file() and not (local_path / "index.html").is_file():
            # Check if requesting root or SPA route
            if "." not in os.path.basename(path):
                self.path = "/index.html"

        super().do_GET()

    # -----------------------------------------------------------------
    # POST ROUTING
    # -----------------------------------------------------------------
    def do_POST(self) -> None:
        parsed_url = urllib.parse.urlparse(self.path)
        path = parsed_url.path

        if path == "/api/upload":
            self._handle_upload()
            return

        if path == "/api/pipeline/start":
            self._handle_pipeline_start()
            return

        if path == "/api/pipeline/stop":
            self._handle_pipeline_stop()
            return

        self.send_error_json(f"Endpoint not found: {path}", status=404)

    # -----------------------------------------------------------------
    # HANDLERS
    # -----------------------------------------------------------------
    def _handle_upload(self) -> None:
        """Handle file upload with strict Step 1 extension validation."""
        content_type = self.headers.get("Content-Type", "")
        if "multipart/form-data" not in content_type:
            self.send_error_json("Expected multipart/form-data request", status=400)
            return

        content_length = int(self.headers.get("Content-Length", 0))
        if content_length <= 0:
            self.send_error_json("Empty request payload", status=400)
            return

        body_bytes = self.rfile.read(content_length)

        header_bytes = f"Content-Type: {content_type}\r\nMIME-Version: 1.0\r\n\r\n".encode("utf-8")
        parser = BytesFeedParser(policy=email.policy.default)
        parser.feed(header_bytes + body_bytes)
        msg = parser.close()

        uploaded_files: list[tuple[str, bytes]] = []
        for part in msg.iter_parts():
            filename = part.get_filename()
            if filename:
                payload = part.get_payload(decode=True)
                if payload:
                    uploaded_files.append((filename, payload))

        if not uploaded_files:
            self.send_error_json("No files found in upload payload", status=400)
            return

        # Strict validation: Check every uploaded file
        for fn, _ in uploaded_files:
            if not is_allowed_step1_file(fn):
                allowed_str = ", ".join(sorted(STEP1_ALLOWED_EXTENSIONS))
                self.send_error_json(
                    f"Invalid file format '{fn}'. Step 1 requires genome sequences in GenBank (.gbk, .gbff), "
                    f"FASTA (.fasta, .fna, .fa) with optional GFF (.gff, .gff3), or a compressed archive (.zip, .tar.gz). "
                    f"Raw JSON and other formats cannot be mined.",
                    status=400,
                )
                return

        # Prepare staging directory
        main_filename, main_bytes = uploaded_files[0]
        base_stem = Path(main_filename).stem
        if base_stem.endswith(".tar"):
            base_stem = Path(base_stem).stem
        cleaned_stem = base_stem
        for suffix in ("_sequence", "_genomic", "_assembly", "_contigs", "_scaffolds"):
            if cleaned_stem.lower().endswith(suffix):
                cleaned_stem = cleaned_stem[: -len(suffix)]
                break
        sample_name = extract_sample_name(cleaned_stem)

        staging_dir = self.upload_dir / sample_name
        if staging_dir.exists():
            shutil.rmtree(staging_dir)
        staging_dir.mkdir(parents=True, exist_ok=True)

        saved_files: list[str] = []
        detected_format = "GenBank"

        for fn, data in uploaded_files:
            dest_file = staging_dir / fn
            dest_file.write_bytes(data)
            saved_files.append(fn)

            fn_lower = fn.lower()
            # Unpack archives
            if fn_lower.endswith(".zip"):
                detected_format = "ZIP Archive"
                try:
                    with zipfile.ZipFile(dest_file, "r") as z:
                        z.extractall(staging_dir)
                except Exception as err:
                    self.send_error_json(f"Failed to uncompress zip archive: {err}", status=400)
                    return
            elif fn_lower.endswith(".tar.gz") or fn_lower.endswith(".tgz"):
                detected_format = "Tar.gz Archive"
                try:
                    with tarfile.open(dest_file, "r:gz") as t:
                        t.extractall(staging_dir)
                except Exception as err:
                    self.send_error_json(f"Failed to uncompress tar archive: {err}", status=400)
                    return
            elif any(fn_lower.endswith(ext) for ext in (".fasta", ".fna", ".fa")):
                detected_format = "FASTA / GFF"
            elif any(fn_lower.endswith(ext) for ext in (".gbk", ".gbff", ".gb", ".genbank")):
                detected_format = "GenBank"

        # List all valid staged genome files
        all_staged = [p.name for p in staging_dir.glob("*") if p.is_file()]

        self.send_json_response(
            {
                "success": True,
                "sample_name": sample_name,
                "staging_dir": str(staging_dir),
                "filename": main_filename,
                "detected_format": detected_format,
                "size_bytes": len(main_bytes),
                "files": all_staged,
            }
        )

    def _handle_pipeline_start(self) -> None:
        """Start execution of full 4-step pipeline in a background thread."""
        try:
            content_length = int(self.headers.get("Content-Length", 0))
            body = self.rfile.read(content_length) if content_length > 0 else b"{}"
            data = json.loads(body.decode("utf-8"))
        except Exception as err:
            self.send_error_json(f"Invalid JSON body: {err}", status=400)
            return

        sample_name = data.get("sample_name")
        input_folder = data.get("input_folder")
        tools = data.get("tools", "antismash")
        tool_set = set(t.strip().lower() for t in tools.split(",")) if isinstance(tools, str) else set(tools)
        cpus = int(data.get("cpus", 8))
        if "skip_corefinder" in data:
            skip_corefinder = bool(data["skip_corefinder"])
        elif "run_corefinder" in data:
            skip_corefinder = not bool(data["run_corefinder"])
        else:
            skip_corefinder = "corefinder" not in tool_set

        if "skip_bigscape" in data:
            skip_bigscape = bool(data["skip_bigscape"])
        elif "run_bigscape" in data:
            skip_bigscape = not bool(data["run_bigscape"])
        else:
            # BiG-SCAPE always executes after consensus unless explicitly skipped
            skip_bigscape = False

        skip_mibig_blast = bool(data.get("skip_mibig_blast", False))

        # Filter out post-consensus/consolidation tools from mining tools string
        non_mining_tools = {"bigscape", "combgc", "consolidate", "consolidation", "mibig_blast"}
        mining_tools_list = [t for t in tool_set if t not in non_mining_tools] or ["antismash"]
        tools = ",".join(sorted(mining_tools_list))

        if not sample_name or not input_folder:
            self.send_error_json("Missing required fields: 'sample_name' and 'input_folder'", status=400)
            return

        input_path = Path(input_folder).resolve()
        if not input_path.exists():
            self.send_error_json(f"Staged input folder not found: {input_path}", status=400)
            return

        job_id = launch_pipeline_async(
            sample_name=sample_name,
            input_folder=input_path,
            output_root=self.results_dir,
            tools=tools,
            cpus=cpus,
            skip_corefinder=skip_corefinder,
            skip_bigscape=skip_bigscape,
            skip_mibig_blast=skip_mibig_blast,
            job_manager=self.job_manager,
        )

        self.send_json_response(
            {
                "success": True,
                "job_id": job_id,
                "sample_name": sample_name,
                "status": "running",
                "message": "FunSuite-BGC-NP pipeline started across Steps 1, 2, 3, and 4.",
            }
        )

    def _handle_pipeline_stop(self) -> None:
        """Cancel a running job."""
        try:
            content_length = int(self.headers.get("Content-Length", 0))
            body = self.rfile.read(content_length) if content_length > 0 else b"{}"
            data = json.loads(body.decode("utf-8"))
            job_id = data.get("job_id")
        except Exception:
            job_id = None

        if not job_id:
            active = self.job_manager.get_active_job()
            job_id = active.id if active else None

        if not job_id:
            self.send_error_json("No active job to stop", status=400)
            return

        success = self.job_manager.cancel_job(job_id)
        self.send_json_response({"success": success, "job_id": job_id, "status": "cancelled"})

    def _list_available_samples(self) -> list[dict[str, Any]]:
        """List all available processed samples from results_dir only (no mock or bundled datasets)."""
        samples: list[dict[str, Any]] = []
        seen_ids: set[str] = set()

        if self.results_dir.is_dir():
            dirs = [p for p in self.results_dir.iterdir() if p.is_dir()]
            dirs.sort(key=lambda p: p.stat().st_mtime, reverse=True)
            for p in dirs:
                if p.name not in seen_ids:
                    cand = p / "consolidated" / "fungi_bgc_consolidated.json"
                    if not cand.is_file():
                        cand = p / "fungi_bgc_consolidated.json"
                    if cand.is_file():
                        seen_ids.add(p.name)
                        # Extract organism/strain metadata without loading full BGC list
                        organism: str = ""
                        strain: str = ""
                        try:
                            import json as _json
                            with cand.open("r", encoding="utf-8") as fh:
                                data = _json.load(fh)
                            organism = (
                                data.get("organism")
                                or data.get("species")
                                or (data.get("metadata") or {}).get("organism")
                                or (data.get("metadata") or {}).get("species")
                                or ""
                            )
                            strain = (
                                data.get("strain")
                                or (data.get("metadata") or {}).get("strain")
                                or ""
                            )
                        except Exception:
                            pass
                        samples.append(
                            {
                                "id": p.name,
                                "name": p.name,
                                "organism": organism,
                                "strain": strain,
                                "path": str(cand),
                                "is_bundled": False,
                            }
                        )

        return samples

    def _load_sample_results(self, sample_id: str | None) -> dict[str, Any] | None:
        """Locate, dynamically enrich, and return the consolidated JSON payload for a sample."""
        cand: Path | None = None
        target_sample: str | None = sample_id.strip() if (sample_id and sample_id.strip()) else None

        if target_sample:
            candidates: list[Path] = [
                self.results_dir / target_sample / "consolidated" / "fungi_bgc_consolidated.json",
                self.results_dir / target_sample / "fungi_bgc_consolidated.json",
            ]
            ext_name = extract_sample_name(target_sample)
            if ext_name != target_sample:
                candidates.extend([
                    self.results_dir / ext_name / "consolidated" / "fungi_bgc_consolidated.json",
                    self.results_dir / ext_name / "fungi_bgc_consolidated.json",
                ])
            stem = target_sample
            for suffix in ("_genomic", "_sequence", "_assembly", "_contigs", "_scaffolds"):
                if stem.lower().endswith(suffix):
                    stem = stem[: -len(suffix)]
                    candidates.extend([
                        self.results_dir / stem / "consolidated" / "fungi_bgc_consolidated.json",
                        self.results_dir / stem / "fungi_bgc_consolidated.json",
                    ])
                    break
            # Prefix or substring directory match in results_dir
            if self.results_dir.is_dir():
                for d in self.results_dir.iterdir():
                    if d.is_dir() and (d.name == target_sample or d.name.startswith(stem) or stem.startswith(d.name)):
                        candidates.extend([
                            d / "consolidated" / "fungi_bgc_consolidated.json",
                            d / "fungi_bgc_consolidated.json",
                        ])
            for c in candidates:
                if c.is_file():
                    cand = c
                    target_sample = c.parent.parent.name if c.parent.name == "consolidated" else c.parent.name
                    break

        if not cand or not cand.is_file():
            # Check active job
            active = self.job_manager.get_active_job()
            if active and active.results_path and os.path.isfile(active.results_path):
                cand = Path(active.results_path)
                target_sample = active.sample_name
            elif not target_sample:
                # If no specific sample was requested, fallback to the most recently modified consolidated dataset in results_dir
                if self.results_dir.is_dir():
                    all_consolidated = list(self.results_dir.glob("*/consolidated/fungi_bgc_consolidated.json")) + \
                                       list(self.results_dir.glob("*/fungi_bgc_consolidated.json"))
                    if all_consolidated:
                        all_consolidated.sort(key=lambda p: p.stat().st_mtime, reverse=True)
                        cand = all_consolidated[0]
                        target_sample = cand.parent.parent.name if cand.parent.name == "consolidated" else cand.parent.name
                    else:
                        return None
                else:
                    return None
            else:
                return None

        if cand and cand.is_file():
            try:
                enrich_consolidated_json(cand)
            except Exception as err:
                logger.warning(f"Error enriching consolidated JSON for sample '{target_sample}': {err}")

            try:
                return json.loads(cand.read_text(encoding="utf-8"))
            except Exception as err:
                logger.error(f"Error reading consolidated JSON for sample '{target_sample}': {err}")
                return None

        return None

    def _handle_download(self, query: dict[str, list[str]]) -> None:
        """Stream a complete ZIP archive containing all results and execution logs."""
        sample_id = query.get("sample", [None])[0]
        job_id = query.get("job_id", [None])[0]

        if not sample_id and job_id:
            job = self.job_manager.get_job(job_id)
            if job:
                sample_id = job.sample_name

        if not sample_id:
            active = self.job_manager.get_active_job()
            if active:
                sample_id = active.sample_name

        if not sample_id:
            self.send_error_json("Missing 'sample' or 'job_id' parameter", status=400)
            return

        # Sanitize sample_id against path traversal
        safe_sample = os.path.basename(sample_id.strip())
        sample_dir = (self.results_dir / safe_sample).resolve()

        if not sample_dir.is_dir():
            self.send_error_json(
                f"No results directory found for sample '{safe_sample}'", status=404
            )
            return

        # Build in-memory zip archive containing results and logs
        zip_buffer = io.BytesIO()
        with zipfile.ZipFile(zip_buffer, "w", zipfile.ZIP_DEFLATED) as zf:
            for root, _, files in os.walk(sample_dir):
                for file in sorted(files):
                    full_p = Path(root) / file
                    rel_p = full_p.relative_to(sample_dir)
                    zf.write(full_p, arcname=str(Path(safe_sample) / rel_p))

            # Ensure execution log is packaged inside the zip
            job = self.job_manager.get_job(job_id) if job_id else None
            if not job:
                active = self.job_manager.get_active_job()
                if active and active.sample_name == safe_sample:
                    job = active

            log_arc = f"{safe_sample}/logs/pipeline_execution.log"
            if job and job.logs and log_arc not in zf.namelist():
                zf.writestr(log_arc, "\n".join(job.logs).encode("utf-8"))

        zip_data = zip_buffer.getvalue()
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", "application/zip")
        self.send_header(
            "Content-Disposition",
            f'attachment; filename="{safe_sample}_results_and_logs.zip"',
        )
        self.send_header("Content-Length", str(len(zip_data)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(zip_data)


def run_server(
    port: int = 8080,
    host: str = "0.0.0.0",
    results_dir: str | Path = "results",
    upload_dir: str | Path = "uploads",
    no_browser: bool = False,
) -> int:
    """Launch multi-threaded FunSuite-BGC-NP client-server platform."""
    root_dir = Path(__file__).resolve().parent.parent.parent.parent
    dist_dir = root_dir / "web" / "dist"
    if not dist_dir.is_dir():
        cwd_dist = Path("web/dist").resolve()
        if cwd_dist.is_dir():
            dist_dir = cwd_dist
        else:
            print(f"Error: Web frontend dist directory not found at {dist_dir}.")
            print("Please build the frontend: cd web && npm run build")
            return 1

    res_dir = Path(results_dir).resolve()
    res_dir.mkdir(parents=True, exist_ok=True)

    up_dir = Path(upload_dir).resolve()
    up_dir.mkdir(parents=True, exist_ok=True)

    handler = partial(
        FunSuiteServerHandler,
        dist_dir=dist_dir,
        results_dir=res_dir,
        upload_dir=up_dir,
        job_manager=global_job_manager,
    )

    url = f"http://localhost:{port}"
    print("\n" + "=" * 60)
    print("  🚀 FunSuite-BGC-NP — Client-Server Pipeline Platform")
    print(f"  Server active at: {url}")
    print(f"  REST API:         {url}/api/health")
    print(f"  Serving UI from:  {dist_dir}")
    print(f"  Staging folder:   {up_dir}")
    print(f"  Results folder:   {res_dir}")
    print("  Press Ctrl+C to shutdown the server.")
    print("=" * 60 + "\n")

    if not no_browser:
        with contextlib.suppress(Exception):
            webbrowser.open(url)

    try:
        with ThreadingHTTPServer((host, port), handler) as httpd:
            httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down FunSuite-BGC-NP server.")
    return 0
