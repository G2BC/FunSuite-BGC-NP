"""Multi-threaded REST and static HTTP server for FunSuite-BGC-NP."""

from __future__ import annotations

import contextlib
import errno
import io
import ipaddress
import json
import logging
import lzma
import os
import re
import shutil
import subprocess
import tarfile
import tempfile
import urllib.parse
import webbrowser
import zipfile
import zlib
from collections.abc import Callable, Iterator
from functools import partial
from http import HTTPStatus
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

# Force headless non-GUI matplotlib backend (Agg) for thread safety across workers
os.environ["MPLBACKEND"] = "Agg"
# Best effort by design: Agg only keeps a request thread off the GUI backends, and nothing here
# needs matplotlib. `matplotlib.use(..., force=True)` raises ImportError when the backend cannot
# be loaded (matplotlib not installed included) and ValueError for a name it does not know
# (probed with matplotlib 3.11); nothing else.
with contextlib.suppress(ImportError, ValueError):
    import matplotlib

    matplotlib.use("Agg", force=True)

from .. import __version__, provenance
from ..base import extract_sample_name
from ..bgc_annotate.structure_search import DEFAULT_SCOPE as STRUCTURE_SEARCH_DEFAULT_SCOPE
from ..bgc_annotate.structure_search import scope_problem as structure_search_scope_problem
from ..cassis import resolve_anchors
from ..consolidation.etl import BIGSCAPE_STEP_0_REFUSAL
from ..defaults import available_cpus
from ..host_context import DEFAULT_HOST_CONTEXT, check_host_context
from ..licensed_tools import installation_summary
from ..pipeline_steps import ANALYSIS_STEPS, BGC_ANNOTATE, BGC_MINING, CHEMICAL_STRUCTURE, GENE_PREDICTION, step_title
from ..setup_envs import env_variables_warning
from ..results_layout import locate
from ..step_reports import BGC_MINING_REPORT, pre_five_step_problem
from .annotation_exports import (
    ARCHIVE_CONTENT_TYPE,
    EXPORTS_ARCHIVE,
    content_type_of,
    export_archive_files,
    export_path,
    list_exports,
)
from .annotation_rows import ANNOTATION_ROWS_ENDPOINTS, MAX_BGC_ID_CHARS, AnnotationRowsLoader, AnnotationRowsRefused
from .final_output_files import cluster_genbank as final_output_cluster_genbank
from .final_output_files import content_type_of as final_output_content_type
from .final_output_files import file_path as final_output_file_path
from .final_output_files import list_files as list_final_output_files
from .gene_prediction_files import content_type_of as gene_prediction_content_type
from .gene_prediction_files import file_path as gene_prediction_file_path
from .gene_prediction_files import list_files as list_gene_prediction_files
from .gene_prediction_job import (
    HOST_MODELS_UPLOAD_EXTENSIONS,
    HOST_MODELS_UPLOAD_NAME,
    MAX_HOST_MODELS_BYTES,
    GenePredictionRefused,
    gene_prediction_options,
    parse_gene_prediction_request,
)
from .job_manager import JobManager, global_job_manager, pipeline_catalogue
from .multipart import (
    BodyReader,
    MultipartError,
    ReceivedFile,
    UploadRefused,
    boundary_of,
    receive_files,
)
from .pipeline_runner import (
    EnrichmentError,
    PreFiveStepTreeDataset,
    cached_launcher_tool_availability,
    launch_pipeline_async,
    load_merged_dataset,
    plain_name,
)
from .results_folders import (
    LOOPBACK_ONLY_MESSAGE,
    FolderRefused,
    SampleKey,
    parse_sample_key,
    registry_for,
)
from .rules_document import (
    RULES_DOCUMENT_CONTENT_TYPE,
    RULES_DOCUMENT_ENDPOINT,
    RulesDocumentUnavailable,
    package_docs_dir,
    read_rules_document,
)

logger = logging.getLogger(__name__)

#: The extensions of a BGC Mining upload, by kind. The allow-list below and the text a refused upload is
#: answered with (``bgc_mining_rejection_message``) both come from this table, so they cannot disagree
#: (T123); ``web/src/pages/HomePage.tsx`` keeps the same table, which a frontend test compares.
BGC_MINING_EXTENSION_GROUPS = (
    ("GenBank", (".gbk", ".gbff", ".gb", ".genbank")),
    ("FASTA", (".fasta", ".fna", ".fa")),
    ("GFF", (".gff", ".gff3")),
    ("archive", (".zip", ".tar.gz", ".tgz")),
)

# Valid extensions strictly required to start BGC Mining
BGC_MINING_ALLOWED_EXTENSIONS = frozenset(ext for _, extensions in BGC_MINING_EXTENSION_GROUPS for ext in extensions)


def bgc_mining_rejection_message(filename: str) -> str:
    """The answer to an upload whose extension is not in ``BGC_MINING_ALLOWED_EXTENSIONS``."""
    kinds = {kind: ", ".join(extensions) for kind, extensions in BGC_MINING_EXTENSION_GROUPS}
    return (
        f"Invalid file format '{filename}'. {step_title(BGC_MINING)} requires genome sequences in GenBank ({kinds['GenBank']}), "
        f"FASTA ({kinds['FASTA']}) with optional GFF ({kinds['GFF']}), or a compressed archive ({kinds['archive']}). "
        "Raw JSON and other formats cannot be mined."
    )


def is_allowed_bgc_mining_file(filename: str) -> bool:
    fn_lower = filename.lower()
    if fn_lower.endswith(".tar.gz") or fn_lower.endswith(".tgz"):
        return True
    _, ext = os.path.splitext(fn_lower)
    return ext in BGC_MINING_ALLOWED_EXTENSIONS


#: Request and archive bounds (T61). A request body larger than ``MAX_UPLOAD_BYTES`` is refused with
#: 413 before any of it is read; below it, an upload is read in chunks and each file part is written
#: to disk as it arrives, so its memory use does not depend on its size (T123, ``server/multipart.py``).
#: An uploaded archive is checked against its own index before anything is extracted: ``zipfile``
#: never writes more than a member's declared size, and a tar member's size is exact.
MAX_UPLOAD_BYTES = 2 * 1024**3
MAX_JSON_BODY_BYTES = 1024**2
#: The ``Cache-Control`` of every ``index.html`` the server sends: the root, ``/index.html``, the SPA fallback and a
#: directory index (T456). Vite names its scripts and styles by content hash (``assets/index-<hash>.js``) and writes
#: ``index.html`` under a fixed name that points at them, so a copy of it that outlives a rebuild runs the old script
#: against a server that has moved on (the 2026-10-22 update: ``Cannot read properties of undefined (reading
#: 'interproscan_ready')``). ``no-store``, not ``no-cache``: the stdlib handler validates by modification time alone
#: (``Last-Modified`` / ``If-Modified-Since``, no ``ETag``), so a revalidation would answer 304 for an ``index.html`` that
#: was replaced by a copy with an older date (an ``rsync -a`` of a ``dist/``), and the stale page is what is being fixed;
#: the file is 1.4 KB on the loopback. The hashed assets are not touched: their names change with their content, so
#: whatever a browser kept is still the right file for the ``index.html`` that names it.
INDEX_CACHE_CONTROL = "no-store"
#: Parts (files and form fields) one upload may hold. The web app sends one; ``curl`` sends one per ``-F``.
MAX_UPLOAD_PARTS = 1000
#: How long an upload may go without a byte before the server answers 408 and lets go of it: a client
#: that stops sending would otherwise hold its handler thread, and the files it began, for ever.
UPLOAD_READ_TIMEOUT_SECONDS = 60
#: Where an upload is written until it is known to be acceptable: ``<upload dir>/.incoming-<pid>-*``,
#: removed when the request ends (a name that is not a ``plain_name``, so no run can take it as a genome).
INCOMING_PREFIX = ".incoming-"
MAX_ARCHIVE_MEMBERS = 10_000
MAX_ARCHIVE_UNCOMPRESSED_BYTES = 8 * 1024**3


def _size_text(n_bytes: int) -> str:
    for unit, factor in (("GiB", 1024**3), ("MiB", 1024**2), ("KiB", 1024)):
        if n_bytes >= factor:
            return f"{n_bytes / factor:g} {unit}"
    return f"{n_bytes} bytes"


def max_job_cpus() -> int:
    """The most CPU threads a web job may use, and the default of one that names none: every CPU
    this server may use (``defaults.available_cpus``: affinity and cgroup limits honoured; T100).
    ``GET /api/health`` reports it as ``cpus``, so the launcher's slider is sized by the server."""
    return available_cpus()


def upload_file_name(filename: str) -> str | None:
    """The name an uploaded file is stored under: the last component of the client's file name
    (``/`` and ``\\`` both separate, as some browsers send a full Windows path), or ``None`` when
    nothing usable is left (empty, ``.``, ``..``, or a control character)."""
    name = filename.replace("\\", "/").rsplit("/", 1)[-1].strip()
    if not name or name in (".", "..") or any(ord(ch) < 32 or ord(ch) == 127 for ch in name):
        return None
    return name


def _check_bgc_mining_upload(raw_name: str) -> None:
    """Refuse (``UploadRefused``, a 400) an uploaded file that cannot be stored under a usable name
    or is not BGC Mining input. It runs on the first byte of the file, before any of it is kept."""
    name = upload_file_name(raw_name)
    if name is None:
        raise UploadRefused(f"Invalid upload file name {raw_name!r}")
    if not is_allowed_bgc_mining_file(name):
        raise UploadRefused(bgc_mining_rejection_message(name))


def _check_archive_bounds(members: int, uncompressed: int) -> None:
    if members > MAX_ARCHIVE_MEMBERS:
        raise ValueError(f"it holds more than {MAX_ARCHIVE_MEMBERS:,} members")
    if uncompressed > MAX_ARCHIVE_UNCOMPRESSED_BYTES:
        raise ValueError(f"it expands to more than {_size_text(MAX_ARCHIVE_UNCOMPRESSED_BYTES)}")


#: What unpacking an upload raises when the archive itself is at fault (T116): not an archive at
#: all or cut short (``BadZipFile``, ``TarError``, ``EOFError``), corrupt compressed data
#: (``zlib.error``, ``lzma.LZMAError``), a compression method ``zipfile`` does not implement
#: (``NotImplementedError``), an archive over the bounds or an encrypted member (``ValueError``
#: from ``extract_zip``). Probed on Python 3.12 against a text file, an empty file, a cut and a
#: corrupt zip and tar.gz, an encrypted and an unsupported zip member and a 300-character member
#: name. Every other exception is the server's own (a bug, a full disk) and is a 500.
ARCHIVE_FAULTS = (
    zipfile.BadZipFile,
    tarfile.TarError,
    EOFError,
    zlib.error,
    lzma.LZMAError,
    NotImplementedError,
    ValueError,
)
#: ``OSError`` numbers that are the server's disk or permissions, not the archive: anything else an
#: extraction raises as ``OSError`` (a member name too long for the file system, a file where a
#: folder is needed, ``bz2`` or ``gzip`` refusing the data, which carry no number) is the archive's.
SERVER_FAULT_ERRNOS = frozenset(
    {errno.ENOSPC, errno.EDQUOT, errno.EROFS, errno.EACCES, errno.EPERM, errno.EIO, errno.EMFILE, errno.ENFILE, errno.ENOMEM}
)


def is_archive_fault(err: BaseException) -> bool:
    """Whether ``err``, raised while unpacking an upload, is the archive's fault (a 400) and not
    the server's (a 500 with its traceback in the server log)."""
    if isinstance(err, OSError):
        return err.errno not in SERVER_FAULT_ERRNOS
    return isinstance(err, ARCHIVE_FAULTS)


def extract_zip(archive: Path, dest: Path) -> None:
    """Extract ``archive`` into ``dest`` within the archive bounds (``ValueError`` otherwise).
    ``zipfile`` drops absolute and ``..`` parts of member names and creates no links. An encrypted
    member is refused (``ValueError``): the server has no password to give."""
    with zipfile.ZipFile(archive, "r") as z:
        infos = z.infolist()
        _check_archive_bounds(len(infos), sum(info.file_size for info in infos))
        encrypted = next((info.filename for info in infos if info.flag_bits & 0x1), None)
        if encrypted is not None:
            raise ValueError(f"member '{encrypted}' is encrypted and the server has no password for it")
        z.extractall(dest)


def extract_tar_gz(archive: Path, dest: Path) -> None:
    """Extract ``archive`` into ``dest`` within the archive bounds (``ValueError`` otherwise),
    through the ``data`` extraction filter (PEP 706): an absolute or ``..`` member, a link that
    leaves ``dest`` or a device file raises ``tarfile.FilterError``."""
    with tarfile.open(archive, "r:gz") as t:
        members: list[tarfile.TarInfo] = []
        uncompressed = 0
        for member in t:  # stops at the first member over a bound
            members.append(member)
            uncompressed += member.size if member.isreg() else 0
            _check_archive_bounds(len(members), uncompressed)
        t.extractall(dest, members=members, filter="data")


#: The notice a results ZIP carries when some entries of the sample could not be archived (T138).
MISSING_ENTRIES_NAME = "MISSING.txt"
#: The endpoint that lists BGC Annotate's exports and sends one of them (T368, ``server/annotation_exports.py``).
ANNOTATION_EXPORTS_ENDPOINT = "/api/results/annotation-exports"
#: Gene Prediction's files (T553, ``server/gene_prediction_files.py``): the listing, or one file by its role.
GENE_PREDICTION_FILES_ENDPOINT = "/api/results/gene-prediction-files"
#: The deliverables of a sample (T620, ``server/final_output_files.py``): the files of ``h_final_output/`` listed in its manifest.
FINAL_OUTPUT_ENDPOINT = "/api/results/final-output"
#: What the launcher asks about opt-in Gene Prediction (T553): the size limit, the strategies that can run, the host-model ways and the network note.
GENE_PREDICTION_OPTIONS_ENDPOINT = "/api/pipeline/gene-prediction"
#: The upload of a host-model file for a staged genome (T553): ``POST ?sample=<staged sample>``, one GFF3.
HOST_MODELS_UPLOAD_ENDPOINT = "/api/upload-host-models"


def attachment_disposition(filename: str) -> str:
    """A ``Content-Disposition`` that downloads as ``filename`` whatever it holds: a plain ASCII fallback (anything outside
    ``[A-Za-z0-9._-]`` becomes ``_``, so no quote, separator or control character reaches the header) and the real name
    percent-encoded as RFC 6266's ``filename*``."""
    fallback = re.sub(r"[^A-Za-z0-9._-]", "_", filename)
    return f"attachment; filename=\"{fallback}\"; filename*=UTF-8''{urllib.parse.quote(filename, safe='')}"


def zip_results_tree(zf: zipfile.ZipFile, sample_dir: Path, arc_root: str) -> list[str]:
    """Add every file under ``sample_dir`` to ``zf`` as ``<arc_root>/<path relative to it>``.

    A link is archived through its target, a link to a directory included: ``os.walk`` lists it
    with the directories and does not enter it, so it dropped out of the ZIP without a word
    (f-BGM's ``putative_BGC_detail``, T138). What the walk cannot reach does not stop the
    archive: it is returned, one line per entry, for the caller to report. That is a link to
    nothing (an absolute link in a tree that was copied or moved, which made ``zf.write`` raise), a
    link back to a directory that contains it (followed once, never in a circle), and an entry
    or a directory the server cannot stat or list (``os.walk`` skipped these silently). A file
    that exists and cannot be read still raises, as before. Empty directories are not archived.
    """
    unarchived: list[str] = []

    def add(directory: Path, walking: frozenset[Path]) -> None:
        walking = walking | {directory.resolve()}
        try:
            names = sorted(os.listdir(directory))
        except OSError as err:
            where = directory.relative_to(sample_dir).as_posix()
            unarchived.append(f"{where} (directory cannot be listed: {err.strerror or type(err).__name__})")
            return
        for name in names:
            path = directory / name
            relative = path.relative_to(sample_dir).as_posix()
            try:
                if path.is_dir():
                    kind = "loop" if path.resolve() in walking else "directory"
                else:
                    kind = "file" if path.exists() else "nothing"
                target = os.readlink(path) if kind == "nothing" and path.is_symlink() else None
            except OSError as err:
                unarchived.append(f"{relative} (cannot be examined: {err.strerror or type(err).__name__})")
                continue
            if relative == "z_work":
                continue  # working data (T621): never zipped
            if kind == "directory":
                add(path, walking)
            elif kind == "file":
                zf.write(path, arcname=str(Path(arc_root) / relative))
            elif kind == "loop":
                unarchived.append(f"{relative} (a link to a directory that contains it; not followed)")
            else:
                unarchived.append(f"{relative}{f' -> {target}' if target else ''} (a link to nothing)")

    add(sample_dir, frozenset())
    return unarchived


def missing_entries_notice(sample: str, unarchived: list[str]) -> str:
    """Text of the ``MISSING.txt`` of a results ZIP that could not hold every entry."""
    count = f"{len(unarchived)} entr{'y' if len(unarchived) == 1 else 'ies'}"
    return (
        f"{count} of results/{sample} could not be archived, so they are not in this ZIP:\n\n"
        + "\n".join(f"  {line}" for line in unarchived)
        + "\n\nA link to nothing is either a link written with an absolute path (f-BGM's "
        "putative_BGC.csv and putative_BGC_detail before T138) in a tree that was copied or moved "
        "afterwards (docs/results.md, 'Moving or copying a results tree', gives the repair), or a relative link "
        "to a sibling that is gone: usually a tool's own scratch folder it removed at the end of its run "
        "(MetaEuk's 'latest' link in starfish's geneFinder/ before T627; `funsuite results migrate` removes it). "
        "Nothing of the results is lost in either case.\n"
    )


def is_loopback_host(host: str) -> bool:
    """Whether ``host`` (a name or an address, IPv6 with or without brackets) is this machine."""
    name = host.strip().strip("[]").lower()
    if name == "localhost" or name.endswith(".localhost"):
        return True
    try:
        return ipaddress.ip_address(name).is_loopback
    except ValueError:
        return False


#: SPDX identifier of the package licence (``pyproject.toml``, ``LICENSE``).
LICENSE_SPDX = "AGPL-3.0-or-later"

#: Where this version's Corresponding Source is offered (AGPL-3.0 section 13: a modified version
#: must prominently offer every user who reaches it through a network the source of that version).
#: The project repository (``[project.urls]`` in ``pyproject.toml``, pinned by a test); whoever
#: modifies and exposes the app points it at their own source with ``funsuite view --source-url``.
DEFAULT_SOURCE_URL = "https://github.com/G2BC/FunSuite-BGC-NP"


def validate_source_url(value: str) -> str:
    """``value`` when it is an http(s) address with a host, else ``ValueError``.

    The address ends up in the start-up banner, ``GET /api/health`` and an ``href`` of the web
    footer, so a ``javascript:`` or ``data:`` URL, or one with a space or control character, is
    refused.
    """
    url = value.strip()
    parts = urllib.parse.urlsplit(url)
    if (
        parts.scheme not in ("http", "https")
        or not parts.hostname
        or any(ord(ch) <= 32 or ord(ch) == 127 for ch in url)
    ):
        raise ValueError(f"'{value}' is not an http(s) URL; the source offer must be an address users can open")
    return url


def source_revision(checkout: Path) -> str | None:
    """The git revision of the checkout the server runs from (``<12 hex>``, plus ``-dirty`` when
    tracked files differ from it), or ``None`` when it is not a git checkout or git is missing."""
    if not (checkout / ".git").exists() or not (checkout / "pyproject.toml").is_file():
        return None
    try:
        done = subprocess.run(
            ["git", "-C", str(checkout), "describe", "--always", "--dirty", "--abbrev=12", "--exclude=*"],
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    revision = done.stdout.strip()
    return revision if done.returncode == 0 and revision else None


def _header_hostname(host_header: str) -> str:
    try:
        return urllib.parse.urlsplit(f"//{host_header}").hostname or ""
    except ValueError:
        return ""


#: Launcher inputs other than the genome (T70) were kept per staged genome under
#: ``<upload_dir>/.launcher_inputs/<staged sample>/``: the InterProScan TSV SMIPS could read, which went with SMIPS's
#: place in BGC Mining (decision 41, T316). Staging a genome still removes what an older server left there.
LAUNCHER_INPUTS_DIR = ".launcher_inputs"

#: Opened results folders (T759): the list and the open (GET, POST) and the remove (POST). Loopback binds only.
RESULTS_FOLDERS_ENDPOINT = "/api/results/folders"
RESULTS_FOLDERS_REMOVE_ENDPOINT = "/api/results/folders/remove"

#: Request fields that would name a tool installation or a server path. The server is
#: unauthenticated (it binds 127.0.0.1 by default, but ``--host`` can expose it to a network), so
#: an executable location from a request would let any client that reaches it make it run a
#: program of its choosing: InterProScan, MEME and the perl environments come only from the
#: server's own installation (``funsuite setup``).
LAUNCHER_PATH_FIELDS = frozenset(
    {
        "interproscan",
        "interproscan_dir",
        "smips_interproscan",
        "interproscan_tsv",
        "smips_interproscan_tsv",
        "anchors_file",
        "cassis_anchors_file",
        "meme_dir",
        "meme_bin_dir",
        "cassis_meme_bin_dir",
        "icsbgc_meme_bin_dir",
    }
)
#: The BGC Mining tools that left BGC Mining (decision 41, T316): BGC Annotate runs them on the proteins of the
#: consolidated BGCs in every job, so a launch that lists one is refused, naming why.
MOVED_TO_BGC_ANNOTATE = ("interproscan", "smips")


def find_sample_dir(results_dir: Path, name: str) -> Path | None:
    """``results_dir / name`` when ``name`` is a directory directly under ``results_dir``, matched by its exact name; else ``None``.

    Byte-wise against the directory listing (not ``Path.is_dir()``), so a case-insensitive filesystem such as the macOS
    APFS default cannot resolve ``gca_x`` to ``GCA_x``; a name with a separator, ``.`` or ``..`` is no name. The one
    lookup of ``GET /api/results`` and of the annotation-rows endpoints.
    """
    if not name or name in (".", "..") or name != os.path.basename(name) or not results_dir.is_dir():
        return None
    with os.scandir(results_dir) as entries:
        if not any(entry.name == name and entry.is_dir() for entry in entries):
            return None
    return results_dir / name


def parse_anchor_ids(raw: Any) -> list[str]:
    """Anchor gene IDs from a request: a list, or text separated by commas, semicolons,
    whitespace or new lines. Validated with the rules of ``cassis.pl --anchor``."""
    items = raw if isinstance(raw, list) else [raw] if isinstance(raw, str) else []
    ids = [part for item in items for part in re.split(r"[\s,;]+", str(item)) if part]
    return resolve_anchors(ids)


class SampleResultsError(RuntimeError):
    """A sample's results exist on disk and cannot be served (``GET /api/results`` answers ``status`` with
    the message): the consolidated dataset cannot be read, or a Chemical Structure, Chemical Classification and Bioactivity & Properties report cannot be merged (500), or
    the tree was written before the five-step renumbering and must be re-run (409, T252)."""

    def __init__(self, message: str, status: int = HTTPStatus.INTERNAL_SERVER_ERROR) -> None:
        super().__init__(message)
        self.status = int(status)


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
        source_url: str = DEFAULT_SOURCE_URL,
        revision: str | None = None,
        docs_dir: Path | None = None,
        **kwargs: Any,
    ) -> None:
        self.dist_dir = dist_dir
        self.results_dir = results_dir
        self.upload_dir = upload_dir
        self.job_manager = job_manager
        self.source_url = source_url
        self.revision = revision
        # `docs/` of the checkout this server runs from, where the one document of GET /api/docs/features-and-rules is read (T772a); a request never names it.
        self.docs_dir = package_docs_dir() if docs_dir is None else docs_dir
        self._cache_control: str | None = None  # set by send_head for one response, used and cleared by end_headers
        super().__init__(*args, directory=str(dist_dir), **kwargs)

    # -----------------------------------------------------------------
    # REQUEST ORIGIN (T61)
    # -----------------------------------------------------------------
    # No CORS header is sent: the UI is served by this server, and the Vite dev server proxies
    # /api to it without changing Host (web/vite.config.ts), so every legitimate request is
    # same-origin. A browser still sends a cross-site "simple" request (a multipart upload, a
    # text/plain body) without a preflight, hence the Origin check on every POST.
    def _refuse_foreign_request(self, *, state_changing: bool) -> bool:
        """Send 403 and return ``True`` for a request this server must not act on.

        - On a loopback bind, a ``Host`` that is not a loopback name is refused: that is a page
          reaching 127.0.0.1 through a name it controls (DNS rebinding).
        - A state-changing request whose ``Origin`` is not this server's own (scheme aside,
          ``Origin``'s host and port equal ``Host``) is refused. A request without ``Origin``
          (curl, scripts) is not a browser acting for another site and passes.
        """
        host = self.headers.get("Host", "")
        bound_to_loopback = is_loopback_host(str(self.server.server_address[0]))
        if host and bound_to_loopback and not is_loopback_host(_header_hostname(host)):
            self.send_error_json(
                f"Host '{host}' refused: this server listens on a loopback address and answers "
                "only localhost names (a guard against DNS rebinding)",
                status=403,
            )
            return True
        origin = self.headers.get("Origin")
        if state_changing and origin is not None:
            try:
                parsed = urllib.parse.urlsplit(origin)
                same_origin = parsed.scheme in ("http", "https") and parsed.netloc.lower() == host.lower()
            except ValueError:
                same_origin = False
            if not same_origin:
                self.send_error_json(
                    f"Cross-origin request refused: Origin '{origin}' is not this server ('{host}'). "
                    "Uploads and runs are accepted only from the FunSuite web app this server "
                    "serves (or the Vite dev server that proxies to it).",
                    status=403,
                )
                return True
        return False

    def _body_length(self, limit: int) -> int:
        """The request's ``Content-Length`` when it is valid and at most ``limit``; otherwise
        ``UploadRefused`` (400, or 413 before any of the body is read)."""
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            length = -1
        if length < 0:
            raise UploadRefused("Invalid Content-Length header")
        if length > limit:
            raise UploadRefused(
                f"Request body of {_size_text(length)} exceeds this server's limit of {_size_text(limit)}",
                status=413,
            )
        return length

    def _request_body_length(self, limit: int) -> int | None:
        """``_body_length``, with the error sent and ``None`` returned."""
        try:
            return self._body_length(limit)
        except UploadRefused as err:
            self.send_error_json(err.message, status=err.status)
            return None

    def _read_json_object(self) -> dict[str, Any] | None:
        """The JSON object of a state-changing request, or ``None`` once the error is sent.

        ``Content-Type: application/json`` is required: a ``text/plain`` or form body is a CORS
        "simple" request that another site's page can send without a preflight.
        """
        if self.headers.get_content_type() != "application/json":
            self.send_error_json(
                "Expected a JSON body with 'Content-Type: application/json'",
                status=415,
            )
            return None
        length = self._request_body_length(MAX_JSON_BODY_BYTES)
        if length is None:
            return None
        try:
            data = json.loads(self.rfile.read(length).decode("utf-8")) if length else {}
        except ValueError as err:  # JSONDecodeError and UnicodeDecodeError are both ValueErrors
            self.send_error_json(f"Invalid JSON body: {err}", status=400)
            return None
        if not isinstance(data, dict):
            self.send_error_json("Invalid JSON body: expected an object", status=400)
            return None
        return data

    # -----------------------------------------------------------------
    # STATIC FILES: CACHE POLICY (T456)
    # -----------------------------------------------------------------
    def _serves_index_html(self) -> bool:
        """Whether the stdlib's ``send_head`` is about to send an ``index.html``: the file the path names, or the one in the
        directory it names. ``self.path`` is already ``/index.html`` for the SPA fallback (``_route_get``)."""
        target = Path(self.translate_path(self.path))
        if target.is_dir():
            target = target / "index.html"
        return target.name == "index.html" and target.is_file()

    def send_head(self):
        """The stdlib's headers and file, with ``Cache-Control: no-store`` on an ``index.html`` (``INDEX_CACHE_CONTROL``).
        ``do_GET`` and ``do_HEAD`` both come through here, so the header is the same for both."""
        self._cache_control = INDEX_CACHE_CONTROL if self._serves_index_html() else None
        return super().send_head()

    def end_headers(self) -> None:
        cache_control, self._cache_control = self._cache_control, None  # one response only: a kept connection starts clean
        if cache_control is not None:
            self.send_header("Cache-Control", cache_control)
        super().end_headers()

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
    def do_HEAD(self) -> None:
        if self._refuse_foreign_request(state_changing=False):
            return
        super().do_HEAD()

    def _guarded(self, route: Callable[[], None]) -> None:
        """Run ``route``; an exception it does not handle is logged with its traceback and
        answered with a 500 (T116), never a 400 that blames the client and never a closed
        connection. The body names the exception type only: the traceback is in the server log."""
        try:
            route()
        except ConnectionError:
            # The client went away mid-request (a closed tab, a cancelled download): nothing to answer.
            logger.info("Client closed the connection during %s %s", self.command, self.path)
        except Exception as err:
            logger.exception("Unhandled error serving %s %s", self.command, self.path)
            with contextlib.suppress(OSError):  # the client may be gone too: the log above is the record
                self.send_error_json(
                    f"Internal server error ({type(err).__name__}) while handling {self.command} "
                    f"{urllib.parse.urlparse(self.path).path}; the traceback is in the server log",
                    status=500,
                )

    def do_GET(self) -> None:
        self._guarded(self._route_get)

    def _route_get(self) -> None:
        if self._refuse_foreign_request(state_changing=False):
            return
        parsed_url = urllib.parse.urlparse(self.path)
        path = parsed_url.path
        query = urllib.parse.parse_qs(parsed_url.query)

        if path == "/api/health":
            # The source offer of AGPL-3.0 section 13 (T65): the running version, its git revision
            # when known, the licence and where the Corresponding Source is. The web footer reads it.
            self.send_json_response(
                {
                    "status": "healthy",
                    "service": "FunSuite-BGC-NP Server",
                    "version": __version__,
                    "commit": self.revision,
                    "license": LICENSE_SPDX,
                    "source_url": self.source_url,
                    # The most threads a job may ask for and its default (T100): the launcher's
                    # slider maximum. Read-only, like every other field here.
                    "cpus": max_job_cpus(),
                    # The managed FUNSUITE_* variables this server's environment lacks, with the
                    # exact remedy (null when none): a server started from a shell that predates
                    # 'funsuite setup' reports its tools as missing, and the launcher says why.
                    "env_warning": env_variables_warning(),
                    # Which licensed tools (SignalP 6, DeepLoc 2.1, Phobius) this installation uses (T668): the user's choice at 'funsuite
                    # setup', read from the record beside each tool's assets. Read-only, no path.
                    "licensed_tools": installation_summary(),
                }
            )
            return

        if path == "/api/pipeline/tools":
            # The cards and stages every job has (T122, T253): the progress page shows them, and the
            # stage badges, titles and descriptions, from this list instead of one of its own before a job exists.
            self.send_json_response(pipeline_catalogue())
            return

        if path == GENE_PREDICTION_OPTIONS_ENDPOINT:
            # Opt-in Gene Prediction (T553): read-only, the same for everyone. The launcher shows the limit as the server reports it, never a number of its own.
            self.send_json_response(gene_prediction_options())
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
                    "running_stages": list(job.running_stages),
                }
            )
            return

        if path == "/api/samples":
            samples = self._list_available_samples()
            if self._folders_allowed():
                samples = samples + registry_for(self.upload_dir).samples()  # the samples of the opened results folders (T759)
            self.send_json_response({"samples": samples})
            return

        if path == RESULTS_FOLDERS_ENDPOINT:
            self._handle_results_folders_list()
            return

        if path == "/api/results":
            sample_id = (query.get("sample", [""])[0] or "").strip()
            if not sample_id:
                self.send_error_json(
                    "Missing 'sample' query parameter: results are served only for an explicitly named "
                    "sample directory under the results root (there is no most-recent-run fallback)",
                    status=404,
                )
                return
            try:
                result_json = self._load_sample_results(sample_id)
            except SampleResultsError as err:
                self.send_error_json(str(err), status=err.status)
                return
            if result_json is None:
                self.send_error_json(
                    f"No consolidated results found for sample '{sample_id}': expected "
                    f"<results>/{sample_id}/consolidated/fungi_bgc_consolidated.json",
                    status=404,
                )
                return
            self.send_json_response(result_json)
            return

        if path in ("/api/results/download", "/api/download"):
            self._handle_download(query)
            return

        if path in ANNOTATION_ROWS_ENDPOINTS:
            self._handle_annotation_rows(ANNOTATION_ROWS_ENDPOINTS[path], query)
            return

        if path == ANNOTATION_EXPORTS_ENDPOINT:
            self._handle_annotation_exports(query)
            return

        if path == GENE_PREDICTION_FILES_ENDPOINT:
            self._handle_gene_prediction_files(query)
            return

        if path == FINAL_OUTPUT_ENDPOINT:
            self._handle_final_output(query)
            return

        if path == RULES_DOCUMENT_ENDPOINT:
            self._handle_rules_document()
            return

        if path == "/api/tools/availability":
            # The launcher's CASSIS / SMIPS cards (T70) and icsBGC modes (T71), from the job
            # pre-flight's own checks; the Home page asks on every visit, so one run answers 30 s (T140).
            self.send_json_response({"tools": cached_launcher_tool_availability()})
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
        self._guarded(self._route_post)

    def _route_post(self) -> None:
        if self._refuse_foreign_request(state_changing=True):
            return
        parsed_url = urllib.parse.urlparse(self.path)
        path = parsed_url.path

        if path == "/api/upload":
            self._handle_upload()
            return

        if path == HOST_MODELS_UPLOAD_ENDPOINT:
            self._handle_upload_host_models(parsed_url.query)
            return

        if path == "/api/pipeline/start":
            self._handle_pipeline_start()
            return

        if path == "/api/pipeline/stop":
            self._handle_pipeline_stop()
            return

        if path == RESULTS_FOLDERS_ENDPOINT:
            self._handle_results_folder_open()
            return

        if path == RESULTS_FOLDERS_REMOVE_ENDPOINT:
            self._handle_results_folder_remove()
            return

        self.send_error_json(f"Endpoint not found: {path}", status=404)

    # -----------------------------------------------------------------
    # HANDLERS
    # -----------------------------------------------------------------
    @contextlib.contextmanager
    def _incoming_files(self) -> Iterator[Path]:
        """A private directory under the upload root for the files of one request, removed when
        the request ends however it ends (``.incoming-<pid>-*``: a name no run can take as a genome)."""
        root = self.upload_dir.resolve()
        root.mkdir(parents=True, exist_ok=True)
        incoming = Path(tempfile.mkdtemp(prefix=f"{INCOMING_PREFIX}{os.getpid()}-", dir=root))
        try:
            yield incoming
        finally:
            shutil.rmtree(incoming, ignore_errors=True)

    def _open_multipart_body(self, limit: int | None = None) -> BodyReader:
        """The body of a multipart request, checked before any of it is read: ``UploadRefused`` for
        a request that is not multipart, whose ``Content-Length`` is invalid or over
        ``limit`` (``MAX_UPLOAD_BYTES``, 413) or that is empty."""
        content_type = self.headers.get("Content-Type", "")
        if "multipart/form-data" not in content_type:
            raise UploadRefused("Expected multipart/form-data request")
        content_length = self._body_length(MAX_UPLOAD_BYTES if limit is None else limit)
        if content_length == 0:
            raise UploadRefused("Empty request payload")
        self.connection.settimeout(UPLOAD_READ_TIMEOUT_SECONDS)
        return BodyReader(self.rfile, content_length)

    def _receive_multipart_files(
        self, body: BodyReader, incoming: Path, check_file: Callable[[str], None], max_part_bytes: int | None = None
    ) -> list[ReceivedFile]:
        """The file parts of a multipart request, written to ``incoming`` as they arrive (never held
        in memory: ``server/multipart.py``). ``check_file(filename)`` runs on the first byte of each
        file part and raises ``UploadRefused`` for one the route will not take. Every refusal
        (``UploadRefused``) leaves the rest of the body read and dropped, so a browser that is still
        sending gets the answer instead of a reset connection; a client that goes silent for
        ``UPLOAD_READ_TIMEOUT_SECONDS`` is answered 408."""
        try:
            files = receive_files(
                body,
                boundary_of(self.headers.get("Content-Type", "")),
                incoming,
                check_file=check_file,
                max_part_bytes=MAX_UPLOAD_BYTES if max_part_bytes is None else max_part_bytes,
                max_parts=MAX_UPLOAD_PARTS,
                too_large=lambda name, limit: f"File '{name}' exceeds this server's limit of {_size_text(limit)} per file",
            )
        except UploadRefused:
            body.drain()
            raise
        except MultipartError as err:
            body.drain()
            raise UploadRefused(f"Malformed multipart/form-data request: {err}") from err
        except TimeoutError as err:
            raise UploadRefused(
                f"The upload stalled: no data arrived for {UPLOAD_READ_TIMEOUT_SECONDS} seconds, so the server "
                "gave it up",
                status=408,
            ) from err
        if not files:
            raise UploadRefused("No files found in upload payload")
        return files

    def _staged_genome_dir(self, input_folder: Any) -> Path | None:
        """The resolved staged-genome folder ``input_folder`` names: a directory directly under the
        upload root with a plain name (so never ``.launcher_inputs``), or ``None``."""
        if not isinstance(input_folder, str) or not input_folder.strip() or "\x00" in input_folder:
            return None
        upload_root = self.upload_dir.resolve()
        candidate = (upload_root / input_folder).resolve()
        if candidate.parent != upload_root or plain_name(candidate.name) is None or not candidate.is_dir():
            return None
        return candidate

    def _launcher_inputs_dir(self, staged_sample: str) -> Path:
        return self.upload_dir / LAUNCHER_INPUTS_DIR / staged_sample

    def _handle_upload(self) -> None:
        """Handle file upload with strict BGC Mining extension validation."""
        try:
            body = self._open_multipart_body()
            with self._incoming_files() as incoming:
                received = self._receive_multipart_files(body, incoming, _check_bgc_mining_upload)
                result = self._stage_upload(received)
        except UploadRefused as err:  # sent once the request's files are gone, never before
            self.send_error_json(err.message, status=err.status)
            return
        self.send_json_response(result)

    def _handle_upload_host_models(self, raw_query: str) -> None:
        """Store a host-genome model file (a GFF3) for a genome already staged, for a Gene Prediction job that asks for ``gene_prediction_host_models: file`` (T553).

        ``?sample=<staged sample>`` names the folder POST /api/upload staged (a plain name directly under the upload root, so never ``.launcher_inputs``);
        the body is multipart with one file whose extension is on :data:`HOST_MODELS_UPLOAD_EXTENSIONS` (checked on its first byte, before anything is
        kept) and at most :data:`MAX_HOST_MODELS_BYTES`. It is stored by the server under ``<upload dir>/.launcher_inputs/<sample>/host_models.gff3``,
        never in the staged genome's folder (a GFF3 beside the sequence is refused by Gene Prediction's input guard) and never at a path the request names; a start
        request refers to it by the mode, not by a path. Staging the genome again removes it.
        """
        staged_name = (urllib.parse.parse_qs(raw_query).get("sample", [""])[0] or "").strip()
        if self._staged_genome_dir(staged_name) is None:
            self.send_error_json(
                f"sample {staged_name!r} is not a staged genome: upload the genome first (POST /api/upload) and name the folder it staged",
                status=400,
            )
            return

        def check_host_models_file(raw_name: str) -> None:
            name = upload_file_name(raw_name)
            if name is None or not name.lower().endswith(HOST_MODELS_UPLOAD_EXTENSIONS):
                raise UploadRefused(
                    f"Invalid file format '{raw_name}'. A host-genome model file is a GFF3 ({', '.join(HOST_MODELS_UPLOAD_EXTENSIONS)}) in the coordinates "
                    "of the sequence (its seqid is the record id)."
                )

        try:
            # the body is bounded by the host-model limit (plus the multipart framing), so a larger one is refused before it is read
            body = self._open_multipart_body(MAX_HOST_MODELS_BYTES + 64 * 1024)
            with self._incoming_files() as incoming:
                received = self._receive_multipart_files(body, incoming, check_host_models_file, MAX_HOST_MODELS_BYTES)
                if len(received) != 1:
                    raise UploadRefused(f"Send one host-model file, not {len(received)}")
                target_dir = self._launcher_inputs_dir(staged_name)
                target_dir.mkdir(parents=True, exist_ok=True)
                target = target_dir / HOST_MODELS_UPLOAD_NAME
                os.replace(received[0].path, target)  # the received file moves: it is on the same file system
                result = {"success": True, "sample": staged_name, "filename": upload_file_name(received[0].filename), "size_bytes": received[0].size}
        except UploadRefused as err:  # sent once the request's files are gone, never before
            self.send_error_json(err.message, status=err.status)
            return
        self.send_json_response(result)

    def _stage_upload(self, received: list[ReceivedFile]) -> dict[str, Any]:
        """Move the received files into ``<upload dir>/<sample>/`` (every one stored under its own
        last name component, T61), unpack archives within the bounds and describe the staged genome.
        ``UploadRefused`` for a name that cannot be a sample or an archive that is refused."""
        named_files = [(upload_file_name(file.filename) or "", file) for file in received]

        # Prepare staging directory
        main_filename, main_file = named_files[0]
        base_stem = Path(main_filename).stem
        if base_stem.endswith(".tar"):
            base_stem = Path(base_stem).stem
        cleaned_stem = base_stem
        for suffix in ("_sequence", "_genomic", "_assembly", "_contigs", "_scaffolds"):
            if cleaned_stem.lower().endswith(suffix):
                cleaned_stem = cleaned_stem[: -len(suffix)]
                break
        sample_name = plain_name(extract_sample_name(cleaned_stem)) if plain_name(cleaned_stem) else None
        if sample_name is None:
            raise UploadRefused(
                f"Cannot name a sample after '{main_filename}': the staged folder takes the file "
                "name without its extension, which must be a plain name (no leading '.')"
            )

        staging_dir = self.upload_dir.resolve() / sample_name
        if staging_dir.exists():
            shutil.rmtree(staging_dir)
        staging_dir.mkdir(parents=True, exist_ok=True)
        # Inputs uploaded for an earlier genome of the same name never apply to this one.
        shutil.rmtree(self._launcher_inputs_dir(sample_name), ignore_errors=True)

        detected_format = "GenBank"

        for fn, file in named_files:
            dest_file = (staging_dir / fn).resolve()
            if dest_file.parent != staging_dir.resolve():
                # A link an archive extracted earlier in this upload would lead the write elsewhere.
                shutil.rmtree(staging_dir, ignore_errors=True)
                raise UploadRefused(f"Upload file name '{fn}' resolves outside the staging folder")
            os.replace(file.path, dest_file)  # the received file moves: it is on the same file system

            fn_lower = fn.lower()
            # Unpack archives, within the archive bounds; nothing of a refused archive stays staged.
            extract = None
            if fn_lower.endswith(".zip"):
                detected_format, extract = "ZIP Archive", extract_zip
            elif fn_lower.endswith(".tar.gz") or fn_lower.endswith(".tgz"):
                detected_format, extract = "Tar.gz Archive", extract_tar_gz
            if extract is not None:
                try:
                    extract(dest_file, staging_dir)
                except BaseException as err:
                    # Nothing of a refused or failed archive stays staged, whatever went wrong.
                    shutil.rmtree(staging_dir, ignore_errors=True)
                    if not is_archive_fault(err):
                        raise  # the server's own failure (a bug, a full disk): a 500, traceback logged
                    raise UploadRefused(f"Refused archive '{fn}': {err}") from err
            elif any(fn_lower.endswith(ext) for ext in (".fasta", ".fna", ".fa")):
                detected_format = "FASTA / GFF"
            elif any(fn_lower.endswith(ext) for ext in (".gbk", ".gbff", ".gb", ".genbank")):
                detected_format = "GenBank"

        # List all valid staged genome files
        all_staged = [p.name for p in staging_dir.glob("*") if p.is_file()]

        return {
            "success": True,
            "sample_name": sample_name,
            "staging_dir": str(staging_dir),
            "filename": main_filename,
            "detected_format": detected_format,
            "size_bytes": main_file.size,
            "files": all_staged,
        }

    def _handle_pipeline_start(self) -> None:
        """Start a web job of the five steps in a background thread (BGC Annotate beside Chemical Structure, T266)."""
        data = self._read_json_object()
        if data is None:
            return
        path_fields = sorted(key for key in data if key in LAUNCHER_PATH_FIELDS)
        if path_fields:
            self.send_error_json(
                f"The launcher never takes a tool location or a server path ({', '.join(path_fields)}): "
                "InterProScan, MEME and the perl environments come from this server's installation "
                "('funsuite setup').",
                status=400,
            )
            return

        sample_name = data.get("sample_name")
        input_folder = data.get("input_folder")
        tools = data.get("tools", "antismash")
        if isinstance(tools, str):
            tool_set = set(t.strip().lower() for t in tools.split(","))
        elif isinstance(tools, list) and all(isinstance(t, str) for t in tools):
            tool_set = set(tools)
        else:
            self.send_error_json("tools must be a comma-separated string or a list of tool names", status=400)
            return
        moved = sorted(tool_set & set(MOVED_TO_BGC_ANNOTATE))
        if moved:
            self.send_error_json(
                f"{', '.join(moved)} no longer run in BGC Mining (decision 41): every job's BGC Annotate runs InterProScan "
                "and SMIPS on the proteins of the consolidated BGCs. Remove them from tools.",
                status=400,
            )
            return
        # Threads: a positive integer, capped at this machine's CPU count (T61); a request that
        # names none uses every CPU this server may use (T100).
        raw_cpus = data.get("cpus", max_job_cpus())
        try:
            requested_cpus = 0 if isinstance(raw_cpus, bool) else int(raw_cpus)
        except (TypeError, ValueError):
            requested_cpus = 0
        if requested_cpus < 1:
            self.send_error_json(f"cpus must be a positive integer, not {raw_cpus!r}", status=400)
            return
        cpus = min(requested_cpus, max_job_cpus())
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

        # A request for BiG-SCAPE is `run_bigscape` true or `bigscape` among the tools; `skip_bigscape: false` is the default and no request. With Gene Prediction
        # BiG-SCAPE is never run (T616, decided 2026-10-31), so a request is refused once the Gene Prediction box is known, below.
        bigscape_requested = "bigscape" in tool_set or ("run_bigscape" in data and bool(data["run_bigscape"]))

        skip_mibig_blast = bool(data.get("skip_mibig_blast", False))

        # Filter out post-consensus/consolidation tools from mining tools string
        non_mining_tools = {"bigscape", "consensus", "consolidate", "consolidation", "mibig_blast"}
        mining_tools_list = [t for t in tool_set if t not in non_mining_tools] or ["antismash"]
        tools = ",".join(sorted(mining_tools_list))

        if not sample_name or not input_folder:
            self.send_error_json("Missing required fields: 'sample_name' and 'input_folder'", status=400)
            return
        # The sample names <results>/<sample>: a plain name only (T61).
        if plain_name(sample_name) is None:
            self.send_error_json(
                f"Invalid sample_name {sample_name!r}: it names the results folder <results>/<sample>, "
                "so it must be a plain name (no '/', '\\', control characters or leading '.')",
                status=400,
            )
            return
        # The input is a genome staged by POST /api/upload: a folder directly under the upload
        # root (T61). A relative name resolves under that root.
        input_path = self._staged_genome_dir(input_folder)
        if input_path is None:
            self.send_error_json(
                f"input_folder {input_folder!r} is not a staged genome: the launcher runs only on a "
                "folder that POST /api/upload staged (its 'staging_dir')",
                status=400,
            )
            return

        # CASSIS runs only with its anchor gene IDs (T70), as `funsuite bgc-mining` requires them. SMIPS lists no anchor
        # in BGC Mining any more (decision 41, T316): `cassis_anchor_source` 'smips' is refused.
        cassis_anchors: list[str] | None = None
        if "cassis" in mining_tools_list:
            source = data.get("cassis_anchor_source", "ids")
            if source != "ids":
                self.send_error_json(
                    "CASSIS needs anchor genes: cassis_anchor_source 'ids' with cassis_anchors (locus tags of the genome "
                    "annotation); SMIPS lists no anchor in BGC Mining (decision 41) and cassis.pl has no genome-wide mode",
                    status=400,
                )
                return
            try:
                cassis_anchors = parse_anchor_ids(data.get("cassis_anchors"))
            except ValueError as err:
                self.send_error_json(f"CASSIS anchor genes: {err}", status=400)
                return

        # icsBGC's anchor scan alone (T71): an explicit JSON boolean, off unless sent. With it the
        # job skips cassis.pl and every icsBGC locus keeps boundary_method = not_computed; without
        # it the job's pre-flight requires the CASSIS stack and fails when it is missing.
        icsbgc_skip_cassis = data.get("icsbgc_skip_cassis", False)
        if not isinstance(icsbgc_skip_cassis, bool):
            self.send_error_json(
                f"icsbgc_skip_cassis must be true or false, not {icsbgc_skip_cassis!r}", status=400
            )
            return
        icsbgc_skip_cassis = icsbgc_skip_cassis and "icsbgc" in mining_tools_list

        # Deep-PK (T95, decision 15): an explicit JSON boolean, off unless sent. True sends the
        # unique predicted SMILES of Bioactivity & Properties to the Deep-PK server (University of Queensland),
        # which keeps them 7 days; anything but true or false is refused, never coerced. The web
        # job always runs Bioactivity & Properties, so the field always applies.
        deeppk = data.get("deeppk", False)
        if not isinstance(deeppk, bool):
            self.send_error_json(f"deeppk must be true or false, not {deeppk!r}", status=400)
            return

        # CHAMOIS (T101, decision 15): an explicit JSON boolean, off unless sent. True runs the
        # upstream chamois predict locally in Chemical Classification (nothing is sent anywhere); anything but true
        # or false is refused, never coerced. The web job always runs Chemical Classification, so it always applies.
        chamois = data.get("chamois", False)
        if not isinstance(chamois, bool):
            self.send_error_json(f"chamois must be true or false, not {chamois!r}", status=400)
            return

        # PARAS (T243; ON unless sent as false since T453, board decision 56): an explicit JSON boolean. True asks upstream PARAS's
        # standard model about the A domains of Chemical Structure, run locally (nothing is sent anywhere); false passes --no-paras; anything
        # but true or false is refused, never coerced. The web job always runs Chemical Structure, so it always applies.
        paras = data.get("paras", True)
        if not isinstance(paras, bool):
            self.send_error_json(f"paras must be true or false, not {paras!r}", status=400)
            return

        # CUPP (T339, decision 42; decision 38's opt-in pattern): an explicit JSON boolean, off unless sent. True adds BGC
        # Annotate's cupp annotator (CUPP 4.0.0 with its 2023.1 library, run locally: nothing is sent anywhere); anything
        # but true or false is refused, never coerced. The web job always runs BGC Annotate, so it always applies.
        cupp = data.get("cupp", False)
        if not isinstance(cupp, bool):
            self.send_error_json(f"cupp must be true or false, not {cupp!r}", status=400)
            return

        # The structure search (T287 split (b), gate G4, the user's decision of 2026-11-12; decision 38's opt-in pattern): an explicit JSON boolean, off unless sent. True adds BGC Annotate's
        # structure_search annotator (Baktfold: ProstT5 on the CPU and Foldseek against Swiss-Prot, AFDBClusters, PDB and CATH, run locally: nothing is sent anywhere); anything but true or
        # false is refused, never coerced. `structure_search_scope` is a JSON string, `all` unless sent: `all` or `dark` (only the proteins the InterProScan rows of the job leave unnamed);
        # a scope other than `all` without the box, or an unknown scope, is refused. The web job always runs BGC Annotate, so it always applies.
        structure_search = data.get("structure_search", False)
        if not isinstance(structure_search, bool):
            self.send_error_json(f"structure_search must be true or false, not {structure_search!r}", status=400)
            return
        structure_search_scope = data.get("structure_search_scope", STRUCTURE_SEARCH_DEFAULT_SCOPE)
        scope_problem = structure_search_scope_problem(structure_search_scope, None) if isinstance(structure_search_scope, str) else f"the structure search scope {structure_search_scope!r} is not a string"
        if scope_problem:
            self.send_error_json(f"structure_search_scope: {scope_problem}", status=400)
            return
        if structure_search_scope != STRUCTURE_SEARCH_DEFAULT_SCOPE and not structure_search:
            self.send_error_json("structure_search_scope applies to the structure search: send structure_search: true with it", status=400)
            return

        # HIT-EC (T471, decision 58): an explicit JSON boolean, ON unless sent as false. False leaves BGC Annotate's default-on
        # ec_predictor_hitec annotator (HIT-EC 2.0.0, run locally: nothing is sent anywhere) out of the job; anything but true or
        # false is refused, never coerced. The web job always runs BGC Annotate, so it always applies.
        hitec = data.get("hitec", True)
        if not isinstance(hitec, bool):
            self.send_error_json(f"hitec must be true or false, not {hitec!r}", status=400)
            return

        # ConTP (T540, the user's answers of 2026-10-29): an explicit JSON boolean, ON unless sent as false. False leaves BGC Annotate's
        # default-on contp annotator (ConTP 1.0.0, non-commercial licence, run locally: nothing is sent anywhere) out of the job; anything
        # but true or false is refused, never coerced. The web job always runs BGC Annotate, so it always applies.
        contp = data.get("contp", True)
        if not isinstance(contp, bool):
            self.send_error_json(f"contp must be true or false, not {contp!r}", status=400)
            return

        # eggNOG-mapper's opt-in sensitive search (T594, the user's decision of 2026-10-30): an explicit JSON boolean, off unless sent. True
        # searches DIAMOND's sensitive sensitivity with --iterate instead of its default one, still on the Fungi-only database (the only
        # one eggNOG-mapper searches: nothing here can ask for the whole eggNOG database); anything but true or false is refused, never
        # coerced. The web job always runs BGC Annotate, so it always applies.
        eggnog_sensitive = data.get("eggnog_sensitive", False)
        if not isinstance(eggnog_sensitive, bool):
            self.send_error_json(f"eggnog_sensitive must be true or false, not {eggnog_sensitive!r}", status=400)
            return

        # DeepTMHMM2 in BGC Annotate's InterProScan run (T655, the user's decision of 2026-11-01): an explicit JSON boolean, ON unless sent as false.
        # False passes --no-deeptmhmm2: DeepTMHMM2, the run's critical path on an engine that emulates its image, is left out and its engine-memory
        # floor is not demanded; anything but true or false is refused, never coerced. The web job always runs BGC Annotate, so it always applies.
        deeptmhmm2 = data.get("deeptmhmm2", True)
        if not isinstance(deeptmhmm2, bool):
            self.send_error_json(f"deeptmhmm2 must be true or false, not {deeptmhmm2!r}", status=400)
            return

        # The host context (T677 D2, board decision 79): a JSON string, `unknown` unless sent: plant | animal | both | unknown. It is where the host of
        # the organism lives, never inferred; an annotator whose positive class needs a declared host reads it (`funsuite bgc-annotate --host-context`).
        # Anything else (a boolean, a number, another spelling) is refused, never coerced. The web job always runs BGC Annotate, so it always applies.
        host_context = data.get("host_context", DEFAULT_HOST_CONTEXT)
        try:
            host_context = check_host_context(host_context)
        except ValueError as err:
            self.send_error_json(str(err), status=400)
            return

        # Opt-in Gene Prediction (T553, board decision 65, T542 D2): the launcher's box, an explicit JSON boolean, off unless sent. Ticked, the job runs
        # `funsuite gene-prediction` before BGC Mining on this staged genome (one small sequence; its guard fails the job with its messages). The
        # strategy must be one that can run (none sent is the decided default `combined`, T559; one that cannot run is refused with the reason, never replaced by a
        # single predictor), the host-genome models are had by one of four ways, and nothing here names a path.
        try:
            gene_prediction = parse_gene_prediction_request(data, self._launcher_inputs_dir(input_path.name), sample_name)
        except GenePredictionRefused as err:
            self.send_error_json(str(err), status=400)
            return
        if gene_prediction is not None and bigscape_requested:
            # BiG-SCAPE is never run with Gene Prediction, the mirror of CoreFinder always running with it (T616): the job would record it skipped, so a request for it is refused
            self.send_error_json(BIGSCAPE_STEP_0_REFUSAL, status=400)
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
            cassis_anchors=cassis_anchors,
            icsbgc_skip_cassis=icsbgc_skip_cassis,
            deeppk=deeppk,
            chamois=chamois,
            paras=paras,
            cupp=cupp,
            structure_search=structure_search,
            structure_search_scope=structure_search_scope,
            hitec=hitec,
            contp=contp,
            eggnog_sensitive=eggnog_sensitive,
            gene_prediction=gene_prediction,
            deeptmhmm2=deeptmhmm2,
            host_context=host_context,
            job_manager=self.job_manager,
        )
        if cpus < requested_cpus:
            self.job_manager.append_log(
                job_id, f"CPU threads: {cpus} ({requested_cpus} requested; this server has {cpus} CPUs)"
            )

        self.send_json_response(
            {
                "success": True,
                "job_id": job_id,
                "sample_name": sample_name,
                "cpus": cpus,
                "status": "running",
                "message": f"FunSuite-BGC-NP pipeline started: its {len(ANALYSIS_STEPS)} steps, {step_title(BGC_ANNOTATE)} beside {step_title(CHEMICAL_STRUCTURE)}"
                + (f", after opt-in {step_title(GENE_PREDICTION)}." if gene_prediction is not None else "."),
            }
        )

    def _handle_pipeline_stop(self) -> None:
        """Cancel a running job (``job_id`` from the JSON body, else the active job)."""
        data = self._read_json_object()
        if data is None:
            return
        job_id = data.get("job_id")
        if not job_id:
            active = self.job_manager.get_active_job()
            job_id = active.id if active else None

        if not job_id:
            self.send_error_json("No active job to stop", status=400)
            return

        success = self.job_manager.cancel_job(job_id)
        self.send_json_response({"success": success, "job_id": job_id, "status": "cancelled"})

    # -----------------------------------------------------------------
    # OPENED RESULTS FOLDERS (T759, ``server/results_folders.py``)
    # -----------------------------------------------------------------
    def _refuse_unless_loopback(self) -> bool:
        """Send 403 and return ``True`` when the server is not bound to a loopback address (the endpoints below read a path of this machine)."""
        if self._folders_allowed():
            return False
        self.send_error_json(LOOPBACK_ONLY_MESSAGE, status=HTTPStatus.FORBIDDEN)
        return True

    def _handle_results_folders_list(self) -> None:
        """``GET /api/results/folders``: the opened folders with their samples and states. Nothing is written."""
        if self._refuse_unless_loopback():
            return
        self.send_json_response({"folders": registry_for(self.upload_dir).listing()})

    def _handle_results_folder_open(self) -> None:
        """``POST /api/results/folders`` with ``{"path": "<a folder of this machine>"}``: open it (again, scanning it again) and answer
        ``{"folder", "refreshed", "warning"}``. A refusal carries its sentence (400, 403, 404, 409, 422); a refused folder is not added."""
        if self._refuse_unless_loopback():
            return
        body = self._read_json_object()
        if body is None:
            return
        try:
            folder, refreshed, warning = registry_for(self.upload_dir).open(body.get("path"), own_results=self.results_dir)
        except FolderRefused as err:
            self.send_error_json(err.message, status=err.status)
            return
        self.send_json_response({"folder": folder, "refreshed": refreshed, "warning": warning})

    def _handle_results_folder_remove(self) -> None:
        """``POST /api/results/folders/remove`` with ``{"id": "<folder id>"}``: forget the folder (the entry only, never a file of it)."""
        if self._refuse_unless_loopback():
            return
        body = self._read_json_object()
        if body is None:
            return
        if not registry_for(self.upload_dir).remove(body.get("id")):
            self.send_error_json("No such opened folder", status=HTTPStatus.NOT_FOUND)
            return
        self.send_json_response({"removed": True, "id": body.get("id")})

    # -----------------------------------------------------------------
    # THE SAMPLE OF A REQUEST (T759)
    # -----------------------------------------------------------------
    # One reading of the ``sample`` parameter for every endpoint that takes one: a plain name is a directory directly under the results root, as
    # before; ``<folder id>/<name>`` is a sample of an opened results folder (``server/results_folders.py``). The name is a plain_name in both.
    _INVALID_SAMPLE_MESSAGE = (
        "Missing or invalid 'sample' query parameter: it names the results directory <results>/<sample>, so it must "
        "be a plain name (no '/', '\\', control characters or leading '.')"
    )

    def _folders_allowed(self) -> bool:
        """Whether opened folders are served: only while the server listens on a loopback address (it has no authentication)."""
        return is_loopback_host(str(self.server.server_address[0]))

    def _sample_key(self, raw: Any) -> SampleKey | None:
        """``raw`` as a :class:`SampleKey`, or ``None`` once the 400 is sent."""
        key = parse_sample_key(raw)
        if key is None:
            self.send_error_json(self._INVALID_SAMPLE_MESSAGE, status=HTTPStatus.BAD_REQUEST)
        return key

    def _sample_dir(self, key: SampleKey) -> Path | None:
        """The sample's directory, or ``None`` once the error is sent: 404 when there is none, 403 for an opened folder on a server that is not
        loopback-bound, 409 for a sample of an opened folder that cannot be loaded (its listing says why; it is never read)."""
        if key.folder is None:
            sample_dir = find_sample_dir(self.results_dir, key.name)
            if sample_dir is None:
                self.send_error_json(f"No results directory found for sample '{key.name}'", status=HTTPStatus.NOT_FOUND)
            return sample_dir
        if not self._folders_allowed():
            self.send_error_json(LOOPBACK_ONLY_MESSAGE, status=HTTPStatus.FORBIDDEN)
            return None
        found = registry_for(self.upload_dir).sample(key.folder, key.name)
        if found is None:
            self.send_error_json(f"No results directory found for sample '{key.raw}'", status=HTTPStatus.NOT_FOUND)
            return None
        if found.problem is not None:
            self.send_error_json(f"Sample '{key.name}' cannot be read: {found.problem}", status=HTTPStatus.CONFLICT)
            return None
        return found.path

    def _list_available_samples(self) -> list[dict[str, Any]]:
        """List all available processed samples from results_dir only (no mock or bundled datasets).

        A sample whose consolidated JSON cannot be read (missing permissions, cut, not JSON, not a
        JSON object) is listed with ``unreadable: true`` and the reason in ``error`` (T116), not as
        a normal sample without an organism; a readable one has ``unreadable: false`` and
        ``error: null``. A tree written before the five-step renumbering is listed the same way, with
        the one message every reader gives it (T252): opening it is refused until it is re-run.
        """
        samples: list[dict[str, Any]] = []
        seen_ids: set[str] = set()

        if self.results_dir.is_dir():
            dirs = [p for p in self.results_dir.iterdir() if p.is_dir()]
            dirs.sort(key=lambda p: p.stat().st_mtime, reverse=True)
            for p in dirs:
                if p.name not in seen_ids:
                    cand = locate(p, BGC_MINING_REPORT)
                    if not cand.is_file():
                        cand = p / "fungi_bgc_consolidated.json"
                    if cand.is_file():
                        seen_ids.add(p.name)
                        # Extract organism/strain metadata without loading full BGC list
                        organism: str = ""
                        strain: str = ""
                        error: str | None = None
                        try:
                            data = json.loads(cand.read_text(encoding="utf-8"))
                        except (OSError, ValueError) as err:  # ValueError: JSONDecodeError, UnicodeDecodeError
                            error = f"{type(err).__name__}: {err}"
                        else:
                            if isinstance(data, dict):
                                metadata = data.get("metadata")
                                metadata = metadata if isinstance(metadata, dict) else {}
                                organism = data.get("organism") or data.get("species") or metadata.get("organism") or metadata.get("species") or ""
                                strain = data.get("strain") or metadata.get("strain") or ""
                            else:
                                error = f"the file holds a JSON {type(data).__name__}, not a BGC report (an object)"
                        if error is not None:
                            logger.warning("Sample '%s': consolidated JSON %s cannot be read: %s", p.name, cand, error)
                        else:
                            # The list names the sample and the web shows it in a row of buttons: the sentence alone, without
                            # the tree's path and file names (a 390 px row could not hold them); opening the sample gives them.
                            error = pre_five_step_problem(p, detail=False)
                        samples.append(
                            {
                                "id": p.name,
                                "name": p.name,
                                "organism": organism,
                                "strain": strain,
                                "path": str(cand),
                                "is_bundled": False,
                                "unreadable": error is not None,
                                "error": error,
                            }
                        )

        return samples

    def _load_sample_results(self, sample_id: str | None) -> dict[str, Any] | None:
        """Return the consolidated JSON for ``<results_dir>/<sample_id>``, matched by exact directory name.

        There is deliberately no prefix/suffix matching, no lookup through the active job and no
        "most recently modified run" fallback: the request must name a directory that sits directly
        under ``results_dir`` and contains ``consolidated/fungi_bgc_consolidated.json`` (or the
        legacy flat ``fungi_bgc_consolidated.json``). Anything else returns ``None`` and the caller
        answers 404, so the UI can only ever show results that exist for the sample it asked for.

        The Chemical Structure, Chemical Classification and Bioactivity & Properties reports of the sample are merged into the dataset **in memory** and nothing is
        written (T151): opening a sample leaves every file under ``<results_dir>/<sample_id>`` as it
        was, so the dataset Snakemake's Chemical Structure, Chemical Classification and Bioactivity & Properties take as an input never looks newer than their
        outputs, and a read-only results tree opens like any other.

        A dataset that exists and cannot be served is not a 404 (T116): ``SampleResultsError`` names
        the file and the reason and the caller answers 500, for a dataset that cannot be read and for
        a Chemical Structure, Chemical Classification and Bioactivity & Properties report that exists and cannot be merged into it (serving the dataset without that
        step would show the step as empty). A RAIChU diagram that cannot be read, or whose recorded
        path is not a ``.svg`` inside the sample's tree and is not read (T248), is logged at WARNING
        and the dataset is served.
        """
        target = (sample_id or "").strip()
        key = parse_sample_key(target)
        if key is None:
            return None
        if key.folder is None:
            sample_dir = find_sample_dir(self.results_dir, target)
        else:
            # A sample of an opened results folder (T759): served only on a loopback bind, and a sample the folder's listing marks as not loadable is never read.
            if not self._folders_allowed():
                raise SampleResultsError(LOOPBACK_ONLY_MESSAGE, status=HTTPStatus.FORBIDDEN)
            found = registry_for(self.upload_dir).sample(key.folder, key.name)
            if found is not None and found.problem is not None:
                raise SampleResultsError(f"Sample '{key.name}' cannot be loaded: {found.problem}", status=HTTPStatus.CONFLICT)
            sample_dir = found.path if found is not None else None
        if sample_dir is None:
            return None

        cand = locate(sample_dir, BGC_MINING_REPORT)
        if not cand.is_file():
            cand = sample_dir / "fungi_bgc_consolidated.json"
        if not cand.is_file():
            return None

        try:
            enrichment = load_merged_dataset(cand)
        except PreFiveStepTreeDataset as err:
            # Not a server fault: the tree is read only once it is re-run (decisions 30 and 39, T252).
            logger.warning("Sample '%s' is not served: %s", target, err)
            raise SampleResultsError(f"Sample '{target}' cannot be loaded: {err}", status=HTTPStatus.CONFLICT) from err
        except EnrichmentError as err:
            logger.error("Sample '%s' cannot be served: %s", target, err)
            raise SampleResultsError(f"Sample '{target}' cannot be loaded: {err}") from err
        if enrichment.failures:
            reasons = "; ".join(enrichment.failures)
            logger.error("Sample '%s' cannot be served: %s", target, reasons)
            raise SampleResultsError(
                f"Sample '{target}' cannot be loaded: its results exist but are not all readable: {reasons}"
            )
        for warning in enrichment.warnings:
            logger.warning("Sample '%s': %s", target, warning)
        return enrichment.data

    def _handle_annotation_rows(self, loader: AnnotationRowsLoader, query: dict[str, list[str]]) -> None:
        """Serve one BGC's evidence rows (T350, ``server/annotation_rows.py``): the checks every endpoint of the family shares,
        then ``loader(sample directory, bgc id)``.

        ``sample`` is a plain name (400), ``bgc`` a non-empty id of at most ``MAX_BGC_ID_CHARS`` characters (400), the sample a
        directory directly under the results root (404), its tree written in the five-step layout (409, the message every
        reader gives); the loader's own refusals carry their status (``AnnotationRowsRefused``), anything else is a 500.
        """
        key = self._sample_key(query.get("sample", [""])[0])
        if key is None:
            return
        sample = key.name
        bgc_id = query.get("bgc", [""])[0]
        if not bgc_id or len(bgc_id) > MAX_BGC_ID_CHARS:
            self.send_error_json(
                f"Missing or invalid 'bgc' query parameter: the id of one BGC of the sample (1 to {MAX_BGC_ID_CHARS} characters)",
                status=HTTPStatus.BAD_REQUEST,
            )
            return
        sample_dir = self._sample_dir(key)
        if sample_dir is None:
            return
        problem = pre_five_step_problem(sample_dir)
        if problem:
            self.send_error_json(f"Sample '{sample}' cannot be read: {problem}", status=HTTPStatus.CONFLICT)
            return
        try:
            payload = loader(sample_dir, bgc_id)
        except AnnotationRowsRefused as err:
            if err.status >= HTTPStatus.INTERNAL_SERVER_ERROR:
                logger.error("Sample '%s': %s", sample, err.message)
            self.send_error_json(err.message, status=err.status)
            return
        self.send_json_response(payload)

    def _handle_annotation_exports(self, query: dict[str, list[str]]) -> None:
        """BGC Annotate's exports (T368, board decision 51; ``server/annotation_exports.py``): the listing of
        ``<sample>/bgc_annotate/exports/`` as JSON, or, with ``file``, one export as an attachment.

        The checks of the rows endpoints come first and in the same order: ``sample`` a plain name (400), a directory directly
        under the results root (404), written in the five-step layout (409). ``file`` is matched against the allow-list and
        must resolve inside the exports directory (400, 404, 403); a missing ``file`` is the listing. Nothing is written.
        """
        key = self._sample_key(query.get("sample", [""])[0])
        if key is None:
            return
        sample = key.name
        sample_dir = self._sample_dir(key)
        if sample_dir is None:
            return
        problem = pre_five_step_problem(sample_dir)
        if problem:
            self.send_error_json(f"Sample '{sample}' cannot be read: {problem}", status=HTTPStatus.CONFLICT)
            return
        name = query.get("file", [None])[0]
        try:
            if name is None:
                self.send_json_response(list_exports(sample_dir))
            elif name == EXPORTS_ARCHIVE:
                self._send_exports_archive(sample, export_archive_files(sample_dir))
            else:
                self._send_export_file(sample, name, export_path(sample_dir, name))
        except AnnotationRowsRefused as err:
            self.send_error_json(err.message, status=err.status)

    def _handle_gene_prediction_files(self, query: dict[str, list[str]]) -> None:
        """Gene Prediction's files (T553, ``server/gene_prediction_files.py``): the listing of ``<sample>/gene_prediction/`` as JSON, or, with ``file``, one file
        by its role as an attachment.

        The checks of the exports endpoint come first and in the same order: ``sample`` a plain name (400), a directory directly under the results
        root (404), written in the five-step layout (409). ``file`` is a role matched against the allow-list (400, 404, 403); a missing ``file`` is
        the listing. Nothing is written.
        """
        key = self._sample_key(query.get("sample", [""])[0])
        if key is None:
            return
        sample = key.name
        sample_dir = self._sample_dir(key)
        if sample_dir is None:
            return
        problem = pre_five_step_problem(sample_dir)
        if problem:
            self.send_error_json(f"Sample '{sample}' cannot be read: {problem}", status=HTTPStatus.CONFLICT)
            return
        role = query.get("file", [None])[0]
        try:
            if role is None:
                self.send_json_response(list_gene_prediction_files(sample_dir))
            else:
                path = gene_prediction_file_path(sample_dir, role)
                self._send_export_file(sample, path.name, path, gene_prediction_content_type(role))
        except AnnotationRowsRefused as err:
            self.send_error_json(err.message, status=err.status)

    def _handle_rules_document(self) -> None:
        """The features and rules document of the version this server runs (T772a; ``server/rules_document.py``): the text of ``docs/features_and_rules.md`` as
        ``text/markdown``, with the code's version, commit and whether it had uncommitted changes in ``X-FunSuite-Version``, ``X-FunSuite-Commit`` and
        ``X-FunSuite-Dirty`` (``not_available`` where not known). The query is ignored: nothing in a request selects the file. 404 with one sentence when the
        installation has no docs. The Host guard has already run."""
        try:
            document = read_rules_document(self.docs_dir)
        except RulesDocumentUnavailable as err:
            self.send_error_json(str(err), status=err.status)
            return
        columns = provenance.current_provenance().columns()
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", RULES_DOCUMENT_CONTENT_TYPE)
        self.send_header("Content-Length", str(len(document.body)))
        self.send_header("X-FunSuite-Version", columns["funsuite_version"])
        self.send_header("X-FunSuite-Commit", columns["funsuite_commit"])
        self.send_header("X-FunSuite-Dirty", columns["funsuite_dirty"])
        self.end_headers()
        self.wfile.write(document.body)

    def _handle_final_output(self, query: dict[str, list[str]]) -> None:
        """The final output (T620; ``server/final_output_files.py``): the listing of ``<sample>/h_final_output/`` as JSON, or, with ``file``, one file of its
        manifest as an attachment. The checks of the exports endpoint come first and in the same order (400 plain name, 404 directory, 409 layout)."""
        key = self._sample_key(query.get("sample", [""])[0])
        if key is None:
            return
        sample = key.name
        sample_dir = self._sample_dir(key)
        if sample_dir is None:
            return
        problem = pre_five_step_problem(sample_dir)
        if problem:
            self.send_error_json(f"Sample '{sample}' cannot be read: {problem}", status=HTTPStatus.CONFLICT)
            return
        name = query.get("file", [None])[0]
        bgc = query.get("bgc", [None])[0]
        try:
            if bgc is not None:
                # one BGC's GenBank, cut from <sample>.gbk on request and never stored (T621, D-O5)
                data = final_output_cluster_genbank(sample_dir, bgc)
                self.send_response(HTTPStatus.OK)
                self.send_header("Content-Type", "text/plain; charset=utf-8")
                self.send_header("Content-Disposition", attachment_disposition(f"{sample}_{bgc}.gbk"))
                self.send_header("Content-Length", str(len(data)))
                self.send_header("X-Content-Type-Options", "nosniff")
                self.end_headers()
                self.wfile.write(data)
            elif name is None:
                self.send_json_response(list_final_output_files(sample_dir))
            else:
                self._send_export_file(sample, name, final_output_file_path(sample_dir, name), final_output_content_type(name))
        except AnnotationRowsRefused as err:
            self.send_error_json(err.message, status=err.status)

    def _send_export_file(self, sample: str, name: str, path: Path, content_type: str | None = None) -> None:
        """One export, streamed from disk as ``<sample>_<file name>``."""
        with open(path, "rb") as handle:
            size = os.fstat(handle.fileno()).st_size
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", content_type or content_type_of(name))
            self.send_header("Content-Disposition", attachment_disposition(f"{sample}_{os.path.basename(name)}"))
            self.send_header("Content-Length", str(size))
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            shutil.copyfileobj(handle, self.wfile)

    def _send_exports_archive(self, sample: str, files: list[tuple[str, Path]]) -> None:
        """The listed exports in one ZIP, ``<sample>_annotation_exports.zip``, every member under its export name."""
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
            for arcname, path in files:
                archive.write(path, arcname=f"{sample}/{arcname}")
        data = buffer.getvalue()
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", ARCHIVE_CONTENT_TYPE)
        self.send_header("Content-Disposition", attachment_disposition(f"{sample}_annotation_exports.zip"))
        self.send_header("Content-Length", str(len(data)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(data)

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

        # A plain name only (T61): a basename alone let '..' and '.' zip the results root's parent
        # or the whole results root.
        key = parse_sample_key(sample_id.strip())
        safe_sample = key.name if key is not None else None
        sample_dir: Path | None = None
        if key is not None and key.folder is None:
            sample_dir = (self.results_dir / key.name).resolve()
        elif key is not None:
            # A sample of an opened results folder (T759): loopback only; one the listing marks as not loadable is not archived.
            if not self._folders_allowed():
                self.send_error_json(LOOPBACK_ONLY_MESSAGE, status=HTTPStatus.FORBIDDEN)
                return
            found = registry_for(self.upload_dir).sample(key.folder, key.name)
            if found is not None and found.problem is not None:
                self.send_error_json(f"Sample '{key.name}' cannot be downloaded: {found.problem}", status=HTTPStatus.CONFLICT)
                return
            sample_dir = found.path if found is not None else None

        if sample_dir is None or not sample_dir.is_dir():
            self.send_error_json(
                f"No results directory found for sample '{sample_id}'", status=404
            )
            return
        # A tree written before the five-step renumbering is not served in any form (T252): the same message as
        # `GET /api/results` gives it, before anything is archived.
        problem = pre_five_step_problem(sample_dir)
        if problem:
            self.send_error_json(f"Sample '{safe_sample}' cannot be downloaded: {problem}", status=HTTPStatus.CONFLICT)
            return

        # Build in-memory zip archive containing results and logs
        zip_buffer = io.BytesIO()
        with zipfile.ZipFile(zip_buffer, "w", zipfile.ZIP_DEFLATED) as zf:
            unarchived = zip_results_tree(zf, sample_dir, safe_sample)
            if unarchived:
                # Said in the archive and in the server log, never a failed download (T138).
                logger.warning(
                    "Download of sample '%s': %d entries could not be archived: %s",
                    safe_sample,
                    len(unarchived),
                    "; ".join(unarchived),
                )
                zf.writestr(f"{safe_sample}/{MISSING_ENTRIES_NAME}", missing_entries_notice(safe_sample, unarchived))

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
        self.end_headers()
        self.wfile.write(zip_data)


def _process_is_alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)  # signal 0 only checks that the process exists
    except ProcessLookupError:
        return False
    except OSError:  # PermissionError: it exists and belongs to someone else
        return True
    return True


def sweep_stale_incoming(upload_root: Path) -> list[str]:
    """Remove the ``.incoming-<pid>-*`` directories that server processes which no longer exist left
    in ``upload_root`` (a server killed in the middle of an upload cannot clean up after itself), and
    return their names. Another server that is running keeps its own: the pid is in the name."""
    removed: list[str] = []
    if os.name != "posix":  # os.kill(pid, 0) is not a probe on Windows
        return removed
    for entry in upload_root.glob(f"{INCOMING_PREFIX}*"):
        pid_text = entry.name[len(INCOMING_PREFIX) :].split("-", 1)[0]
        if not entry.is_dir() or not pid_text.isdigit() or int(pid_text) == os.getpid():
            continue
        if not _process_is_alive(int(pid_text)):
            shutil.rmtree(entry, ignore_errors=True)
            removed.append(entry.name)
    return removed


#: The ``listen()`` backlog of the web server (T514): how many connections the kernel keeps waiting for
#: ``accept()``. ``socketserver.TCPServer`` listens with 5, which ``http.server.ThreadingHTTPServer``
#: inherits. The handler speaks HTTP/1.0, so every request is a new connection, and a browser opens
#: several at once when a page loads; while the accept loop is busy (a loaded host, a handler holding
#: the GIL) the sixth and later ones overflow that queue and are lost, and on macOS they are reset
#: after the handshake: a request fails although the server is up. 128 is the cap ``socket.listen()``
#: itself applies when it is given none (``min(SOMAXCONN, 128)``) and the default ``kern.ipc.somaxconn``
#: of macOS; the kernel lowers a larger number to its own limit. The one place the number lives.
SERVER_LISTEN_BACKLOG = 128


class FunSuiteHTTPServer(ThreadingHTTPServer):
    """``ThreadingHTTPServer`` with a listen backlog that survives a burst of connections (T514).

    Nothing else differs from the standard class: one daemon thread per connection, the address is
    reusable, the address family and the handler contract are the same. ``run_server`` and the tests'
    servers build this class, so the tests exercise what ships."""

    request_queue_size = SERVER_LISTEN_BACKLOG


def run_server(
    port: int = 8080,
    host: str = "127.0.0.1",
    results_dir: str | Path = "results",
    upload_dir: str | Path = "uploads",
    no_browser: bool = False,
    source_url: str = DEFAULT_SOURCE_URL,
) -> int:
    """Launch multi-threaded FunSuite-BGC-NP client-server platform.

    The server has no authentication. It binds ``127.0.0.1`` by default; any other ``host``
    (``0.0.0.0``, a network address) lets every client that reaches the port upload files and
    start runs, and the banner says so. ``source_url`` is the address of this version's source
    (AGPL-3.0 section 13); the banner, ``GET /api/health`` and the web footer show it.
    """
    source_url = validate_source_url(source_url)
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
    for name in sweep_stale_incoming(up_dir):
        logger.info("Removed %s: an upload a server that is gone left unfinished", name)

    registry_for(up_dir)  # reads the remembered results folders now (T759); each is scanned when first asked for

    handler = partial(
        FunSuiteServerHandler,
        dist_dir=dist_dir,
        results_dir=res_dir,
        upload_dir=up_dir,
        job_manager=global_job_manager,
        source_url=source_url,
        revision=source_revision(root_dir),
    )

    wildcard = host in ("", "0.0.0.0", "::")
    url_host = "localhost" if wildcard else f"[{host}]" if ":" in host else host
    url = f"http://{url_host}:{port}"
    print("\n" + "=" * 60)
    print("  🚀 FunSuite-BGC-NP — Client-Server Pipeline Platform")
    print(f"  Server active at: {url}")
    print(f"  REST API:         {url}/api/health")
    print(f"  Serving UI from:  {dist_dir}")
    print(f"  Staging folder:   {up_dir}")
    print(f"  Results folder:   {res_dir}")
    print(f"  Source code:      {source_url}  ({LICENSE_SPDX}, section 13)")
    if not is_loopback_host(host):
        print(f"  WARNING: bound to {host or '0.0.0.0'}, not a loopback address. The server has no")
        print("  authentication: every client that reaches this port can upload files and start runs.")
    env_warning = env_variables_warning()
    if env_warning:
        print(f"  WARNING: {env_warning}")
    print("  Press Ctrl+C to shutdown the server.")
    print("=" * 60 + "\n")

    if not no_browser:
        # The address is printed above: a browser that cannot be started (webbrowser.Error, or the
        # OSError of a missing launcher) is not a reason to stop the server.
        with contextlib.suppress(webbrowser.Error, OSError):
            webbrowser.open(url)

    try:
        with FunSuiteHTTPServer((host, port), handler) as httpd:
            httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down FunSuite-BGC-NP server.")
    return 0
