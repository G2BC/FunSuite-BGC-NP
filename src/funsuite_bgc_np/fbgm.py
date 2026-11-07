"""f-BGM (fungi-specific BGC mining) wrapper.

Runs the upstream ``f-bgm.py`` CLI (https://github.com/bingozhyr/f-BGM, cloned at
:data:`FBGM_COMMIT`) with the model and Pfam files of its Figshare record
(:data:`FBGM_FIGSHARE_DOI`). Installation (``funsuite setup`` / ``funsuite bootstrap-fbgm``)
clones and pins the source, downloads and md5-verifies the Figshare archives, applies the two
compatibility edits of :func:`_patch_fbgm_compat` and links the assets next to ``f-bgm.py``.
The run path only verifies (:func:`fbgm_asset_problems`) and runs; it never clones, downloads,
patches or links anything. ``f-bgm.py`` and its Python stack (torch, fair-esm, pyhmmer, pygustus,
bokeh, plotly) and AUGUSTUS live only in ``workflow/envs/fbgm.yaml`` (conda env ``funsuite-fbgm``):
the script runs with that environment's interpreter, named by ``FUNSUITE_FBGM_ENV``
(:func:`fbgm_python`), which ``funsuite setup`` creates and stores.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import urllib.request
import zipfile
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from .base import BaseTool, keyword_options, own_options, registry, resolve_tool_output_dir
from .pipeline_steps import BGC_MINING
from .bgc_mac_map import torch_hub_checkpoints_dir
from .consolidation.parsers.fbgm import (
    FBGM_CSV_NAME,
    FBGM_MANIFEST_NAME,
    FBGM_NO_BGC_MESSAGE,
    FBGM_RESULT_NO_BGC,
    FBGM_TOOL,
    fbgm_no_bgc_record,
    latest_fbgm_run_dir,
)
from .defaults import TOOL_DEFAULTS, resolve_cpus, thread_environment
from .mining import resolve_genome_inputs
from .reporting import PipelineReporter, TimeLimit, run_installation, run_process
from .toolchain import write_tool_record
from .tool_assets import asset_root_hint, tool_asset_root
from .tool_envs import (
    env_bin_dir,
    env_prefix,
    env_python,
    module_status,
    tool_subprocess_env,
    unset_variable_note,
)

#: Set on every f-BGM process (T654): upstream's ``src/result_analysis/generate_prediction_detail.py`` draws each contig's charts with Bokeh and
#: calls ``bokeh.io.show``, which saves the HTML and then opens it in the user's default browser, a tab for every contig with a putative BGC.
#: ``BOKEH_BROWSER=none`` is Bokeh's own setting for that (``bokeh.util.browser.get_browser_controller`` returns its ``DummyWebBrowser``): the
#: chart files are still written, nothing is opened. Upstream's code is not changed.
FBGM_NO_BROWSER = {"BOKEH_BROWSER": "none"}

#: The dedicated f-BGM environment and the variable naming its prefix (or ``bin/``).
FBGM_ENV_FILE = "workflow/envs/fbgm.yaml"
FBGM_ENV_NAME = "funsuite-fbgm"
FBGM_ENV_VAR = "FUNSUITE_FBGM_ENV"

FBGM_REPOSITORY = "https://github.com/bingozhyr/f-BGM.git"
#: Upstream commit the clone is pinned to (``main`` on 2026-02-05, "Update README.md").
#: What f-bgm.py stages in its output folder besides the run (``prediction_result/``): the tool's working data (T621).
FBGM_WORKING_NAMES: tuple[str, ...] = ("seq", "tmp_result", "log.pkl")
#: The step folder name inside ``z_work/`` for BGC Mining's tools.
BGC_MINING_WORK_STEP = "c_step1_bgc_mining"

FBGM_COMMIT = "1d5430b6c419f88af60b3b2c35fc28cf8f9e6c4f"
FBGM_FIGSHARE_DOI = "10.6084/m9.figshare.29396423.v1"
FBGM_FIGSHARE_URL = "https://figshare.com/articles/software/f-BGM/29396423"
#: Figshare v1 files: archive name -> (download URL, md5 published by the Figshare API).
FBGM_FIGSHARE_FILES: dict[str, tuple[str, str]] = {
    "model.zip": (
        "https://ndownloader.figshare.com/files/55623857",
        "845fc143111f71503a3e7e3f8e2cc499",
    ),
    "external_file.zip": (
        "https://ndownloader.figshare.com/files/55623854",
        "7537632b8fa5d3a6cdee9b37552200e0",
    ),
}

#: Input suffixes ``f-bgm.py`` accepts (``src/static.py``); it raises on any other.
FBGM_SEQUENCE_SUFFIXES = ("gbk", "gb", "gbff", "fa", "fasta", "fna")
FBGM_ANNOTATION_SUFFIXES = ("gff", "gff3")

#: Files ``f-bgm.py`` reads from ``<script dir>/model/f-BGM/`` (plus submodels ``0``..``15``).
FBGM_MODEL_FILES = (
    "core_enzyme_identification_model_config.json",
    "core_enzyme_list.npy",
    "esm.pkl",
    "esm_config.json",
    "genome_mining_model_config.json",
    "pfam2index.json",
)
FBGM_SUBMODELS = 16
#: Files ``f-bgm.py`` reads from ``<script dir>/external_file/`` (pressed Pfam-A + its .dat).
FBGM_EXTERNAL_FILES = (
    "Pfam-A.hmm.dat",
    "Pfam-A.hmm.h3f",
    "Pfam-A.hmm.h3i",
    "Pfam-A.hmm.h3m",
    "Pfam-A.hmm.h3p",
)

#: The protein language model ``f-bgm.py`` loads (T589). ``src/model/fbgm/model.py:260`` builds it with ``eval("esm.pretrained." + name + "()")``
#: where ``name`` is ``pretrained_model_name`` of the Figshare file ``model/f-BGM/esm_config.json``; fair-esm 2.0.0 then reads the checkpoint
#: and its contact-regression head from torch's hub cache and DOWNLOADS whichever is missing, which is a run-time download. ``funsuite
#: setup`` puts both there instead (:func:`fetch_fbgm_esm`) and the pre-flight and :func:`run_fbgm` refuse to run without them.
FBGM_ESM_MODEL = "esm2_t30_150M_UR50D"
#: file name -> (URL fair-esm fetches it from, size, sha256). Sizes are the server's Content-Length; the sha256 is of the files downloaded on
#: 2026-10-30 (the checkpoint twice, both runs equal; the 3,431-byte head's md5 equals the server's ETag ``539e6b14...``).
FBGM_ESM_FILES: dict[str, tuple[str, int, str]] = {
    f"{FBGM_ESM_MODEL}.pt": (
        f"https://dl.fbaipublicfiles.com/fair-esm/models/{FBGM_ESM_MODEL}.pt",
        592_774_773,
        "881c7176cf198ef8dec26a3c375d40eb58d0c33df95c22562ca6cc6d3f812c62",
    ),
    f"{FBGM_ESM_MODEL}-contact-regression.pt": (
        f"https://dl.fbaipublicfiles.com/fair-esm/regression/{FBGM_ESM_MODEL}-contact-regression.pt",
        3_431,
        "6a604b96722ed052eef8a094ad90b275ba2e987d406315dbed0bdc6b3c4238a7",
    ),
}

_SETUP_HINT = "Run 'funsuite setup' (or 'funsuite bootstrap-fbgm') during installation."
_ESM_SETUP_HINT = "Run 'funsuite setup --tools fbgm' during installation (it puts the weights in torch's hub cache)."

_IUPAC_OLD = "set_alphabet_nucleotide={'A','C','G','T','a','c','g','t','N'}"
_IUPAC_NEW = (
    "set_alphabet_nucleotide={'A','C','G','T','a','c','g','t','N','n',"
    "'R','Y','S','W','K','M','B','D','H','V','r','y','s','w','k','m','b','d','h','v'}"
)
_PYHMMER_OLD = (
    "            query_name=hits.query_name.decode()\n"
    "            for hit in hits:\n"
    "                accession,name,description=hit.accession.decode(),hit.name.decode(),hit.description.decode()"
)
_PYHMMER_NEW = (
    "            raw_q = hits.query.name if hasattr(hits, 'query') else getattr(hits, 'query_name', '')\n"
    "            query_name = raw_q.decode() if isinstance(raw_q, bytes) else str(raw_q)\n"
    "            for hit in hits:\n"
    "                accession = hit.accession.decode() if isinstance(hit.accession, bytes) else str(hit.accession or '')\n"
    "                name = hit.name.decode() if isinstance(hit.name, bytes) else str(hit.name or '')\n"
    "                description = hit.description.decode() if isinstance(hit.description, bytes) else str(hit.description or '')"
)
#: (file relative to the clone, upstream text, replacement) applied by ``_patch_fbgm_compat``.
FBGM_COMPAT_PATCHES: tuple[tuple[str, str, str], ...] = (
    ("src/input_processing/precheck.py", _IUPAC_OLD, _IUPAC_NEW),
    ("src/input_processing/generate_pfam_annotation.py", _PYHMMER_OLD, _PYHMMER_NEW),
)


def fbgm_python() -> Path:
    """Interpreter that runs ``f-bgm.py``: the ``funsuite-fbgm`` environment's when
    ``FUNSUITE_FBGM_ENV`` is set (strict), else this one (inside that environment or its rule
    environment). The path may not exist; :func:`verify_fbgm_dependencies` reports it."""
    return env_python(FBGM_ENV_VAR) or Path(sys.executable)


def fbgm_env_prefix() -> Path:
    """Prefix of the environment :func:`fbgm_python` belongs to."""
    return env_prefix(FBGM_ENV_VAR) or Path(sys.prefix)


def _find_augustus_config_path() -> str | None:
    """AUGUSTUS config directory for pygustus, or ``None`` when the f-BGM environment has none.

    ``f-bgm.py`` imports pygustus at start-up and pygustus refuses to import without
    ``AUGUSTUS_CONFIG_PATH``, whatever the input format. bioconda's ``augustus`` sets that
    variable on activation and installs the config in ``<prefix>/config``; the prefix of the
    f-BGM environment (:func:`fbgm_env_prefix`) is searched so its interpreter also works
    without activation. A variable that is set must point at a config directory (one with
    ``species/``).
    """
    configured = os.environ.get("AUGUSTUS_CONFIG_PATH")
    if configured:
        return configured if (Path(configured) / "species").is_dir() else None
    prefix = fbgm_env_prefix()
    for candidate in (
        prefix / "config",
        prefix / "share" / "augustus" / "config",
        prefix / "etc" / "augustus" / "config",
    ):
        if (candidate / "species").is_dir():
            return str(candidate)
    return None


def _patch_fbgm_compat(source_dir: Path) -> None:
    """Apply FunSuite's two edits to the pinned f-BGM checkout (installation only).

    1. IUPAC codes: ``precheck.py`` accepts only ``ACGTacgtN`` in nucleotide sequences
       (``checkFASTAFile`` and ``checkGenBankFile``) and rejects a genome with any other IUPAC
       ambiguity code; the edit adds ``n`` and ``RYSWKMBDHV`` (both cases) in both checks, so
       such genomes are no longer rejected. Nothing else in the input handling changes.
    2. pyhmmer API: upstream pins pyhmmer 0.8.1 and reads ``TopHits.query_name`` and
       ``bytes`` hit names. ``TopHits.query`` arrived in pyhmmer 0.10.15, ``query_name`` was
       removed in 0.11.0 and names became ``str`` in 0.12.0; the edit reads whichever
       attribute exists and decodes only ``bytes``. The hmmscan search itself is unchanged.

    Raises ``RuntimeError`` when an edit no longer applies (the upstream text changed).
    """
    for relative, old, new in FBGM_COMPAT_PATCHES:
        path = source_dir / relative
        content = path.read_text(encoding="utf-8")
        if old in content:
            content = content.replace(old, new)
            path.write_text(content, encoding="utf-8")
        if new not in content:
            raise RuntimeError(
                f"f-BGM compatibility edit no longer applies to {path}: the upstream text "
                f"changed. Is the clone at the pinned commit {FBGM_COMMIT}?"
            )


def _pending_fbgm_patches(source_dir: Path) -> list[str]:
    """Clone-relative files that do not carry their compatibility edit yet."""
    pending = []
    for relative, old, new in FBGM_COMPAT_PATCHES:
        try:
            content = (source_dir / relative).read_text(encoding="utf-8")
        except OSError:
            content = ""
        if old in content or new not in content:
            pending.append(relative)
    return pending


FBGM_RUNTIME_MODULES = {
    "torch": "torch",
    "Bio": "biopython",
    "pandas": "pandas",
    "numpy": "numpy",
    "pygustus": "pygustus",
    # pygustus imports it when f-bgm.py starts; find_spec does not import pygustus, so it is looked for itself (T666)
    "pkg_resources": "setuptools<81 (pkg_resources, which pygustus imports)",
    "pyhmmer": "pyhmmer",
    "esm": "fair-esm",
}


def fbgm_assets_dir() -> Path:
    """Managed f-BGM assets (the pinned clone with its Figshare files): ``FUNSUITE_FBGM_DIR``,
    else ``third_party/fbgm`` of the checkout (:func:`tool_assets.tool_asset_root`)."""
    return tool_asset_root("fbgm")


def fbgm_source_commit(source_dir: Path) -> str | None:
    """Full commit of the f-BGM clone's HEAD, or ``None`` when it is not a git checkout."""
    git = shutil.which("git")
    if git is None or not (source_dir / ".git").exists():
        return None
    try:
        res = subprocess.run(
            [git, "-C", str(source_dir), "rev-parse", "HEAD"],
            capture_output=True,
            text=True,
            timeout=15,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if res.returncode != 0:
        return None
    return res.stdout.strip() or None


def fbgm_package_status(modules: dict[str, str] | None = None) -> dict[str, bool]:
    """``{pip name: importable}`` in :func:`fbgm_python` (default :data:`FBGM_RUNTIME_MODULES`)."""
    modules = modules or FBGM_RUNTIME_MODULES
    python = fbgm_python()
    if not python.is_file():
        return {pip: False for pip in modules.values()}
    return module_status(python, modules)


def fbgm_packages_problem(status: dict[str, bool]) -> str | None:
    """Diagnostic for the packages :func:`fbgm_package_status` found missing, or ``None``."""
    missing = [pkg for pkg, present in status.items() if not present]
    if not missing:
        return None
    python = fbgm_python()
    where = (
        f"{FBGM_ENV_VAR} names {env_bin_dir(FBGM_ENV_VAR)}, which has no python"
        if not python.is_file()
        else f"missing for {python}"
    )
    return (
        f"f-BGM Python dependencies are missing: {', '.join(missing)} ({where}).\n"
        f"They live only in the f-BGM environment, {FBGM_ENV_FILE} (conda env '{FBGM_ENV_NAME}', "
        f"extras ml,web of pyproject.toml), which 'funsuite setup' creates and stores in "
        f"{FBGM_ENV_VAR}.{unset_variable_note(FBGM_ENV_VAR)}\n"
        "Nothing is installed at run time."
    )


def verify_fbgm_dependencies() -> None:
    """Verify the Python packages ``f-bgm.py`` imports, in :func:`fbgm_python`."""
    problem = fbgm_packages_problem(fbgm_package_status())
    if problem:
        raise RuntimeError(problem)


def find_fbgm_script(script: str | Path | None = None) -> Path:
    """Locate ``f-bgm.py``: the explicit path, then ``FBGM_SCRIPT``, then the managed clone.

    Nothing is cloned here: a missing script raises ``RuntimeError`` (installation problem).
    """
    for candidate in (script, os.environ.get("FBGM_SCRIPT")):
        if candidate:
            path = Path(candidate).expanduser()
            if not path.is_file():
                raise RuntimeError(f"f-BGM script {path} does not exist.")
            return path.resolve()
    managed = fbgm_assets_dir() / "source" / "f-bgm.py"
    if not managed.is_file():
        raise RuntimeError(
            f"f-BGM source is missing: {managed} does not exist. {_SETUP_HINT}"
            f"{asset_root_hint('fbgm')}"
        )
    return managed


#: Keys of :func:`fbgm_asset_problems`.
FBGM_ASSET_KEYS: tuple[str, ...] = ("source", "model", "external_file", "esm2_150M", "augustus_config")


def fbgm_asset_problems(script: str | Path | None = None) -> dict[str, list[str]]:
    """Problems per asset key (:data:`FBGM_ASSET_KEYS`); every list empty when f-BGM can run.

    Verification only, nothing is downloaded. ``source``: ``f-bgm.py`` present, clone HEAD
    at :data:`FBGM_COMMIT`, compatibility edits applied. ``model`` / ``external_file``: the
    Figshare files ``f-bgm.py`` reads from ``model/f-BGM/`` and ``external_file/`` beside
    itself. ``esm2_150M``: the ESM-2 150M checkpoint and its regression head in torch's hub cache,
    which ``f-bgm.py`` loads through fair-esm and would download when missing (T589). ``augustus_config``: the AUGUSTUS config directory pygustus needs at import.
    """
    problems: dict[str, list[str]] = {key: [] for key in FBGM_ASSET_KEYS}
    try:
        script_path = find_fbgm_script(script)
    except RuntimeError as exc:
        problems["source"].append(str(exc))
        problems["esm2_150M"].extend(fbgm_esm_problems())
    else:
        for key, found in _installed_asset_problems(script_path.parent).items():
            problems[key].extend(found)
        problems["esm2_150M"].extend(fbgm_esm_problems(model_dir=script_path.parent / "model" / "f-BGM"))

    if _find_augustus_config_path() is None:
        configured = os.environ.get("AUGUSTUS_CONFIG_PATH")
        where = (
            f"AUGUSTUS_CONFIG_PATH={configured} has no species/ directory"
            if configured
            else f"AUGUSTUS_CONFIG_PATH is unset and {fbgm_env_prefix()}/config does not exist"
        )
        problems["augustus_config"].append(
            f"f-BGM imports pygustus, which needs an AUGUSTUS config directory: {where}. "
            f"augustus comes from {FBGM_ENV_FILE} (conda env '{FBGM_ENV_NAME}', named by "
            f"{FBGM_ENV_VAR}); or point AUGUSTUS_CONFIG_PATH at its config/ directory."
        )
    return problems


def _sha256(path: Path, chunk_size: int = 8 * 1024 * 1024) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(chunk_size), b""):
            digest.update(chunk)
    return digest.hexdigest()


def fbgm_esm_problems(
    hub_dir: Path | None = None, *, deep: bool = False, model_dir: Path | None = None
) -> list[str]:
    """What is missing of the ESM-2 150M weights ``f-bgm.py`` loads (T589); empty when it can run.

    Sizes always, sha256 when ``deep`` (``funsuite setup --check-only`` and the install). With ``model_dir`` (``model/f-BGM`` of the
    clone) it also checks that the installed ``esm_config.json`` still names :data:`FBGM_ESM_MODEL`: another name is another file
    fair-esm would download, so it is an installation problem and not a silent download.
    """
    hub = hub_dir or torch_hub_checkpoints_dir()
    problems: list[str] = []
    for name, (_url, size, digest) in FBGM_ESM_FILES.items():
        path = hub / name
        try:
            actual = path.stat().st_size if path.is_file() else None
        except OSError:
            actual = None
        if actual != size:
            problems.append(
                f"f-BGM's ESM-2 150M weights are missing or truncated in torch's hub cache: {path} (expected {size} bytes). "
                f"f-bgm.py loads them through fair-esm, which would download them during the run. {_ESM_SETUP_HINT}"
            )
        elif deep and _sha256(path) != digest:
            problems.append(
                f"{path} does not match the pinned sha256 {digest[:12]}...: delete it and run 'funsuite setup --tools fbgm' again."
            )
    config = (model_dir / "esm_config.json") if model_dir is not None else None
    if config is not None and config.is_file():
        try:
            named = json.loads(config.read_text(encoding="utf-8")).get("pretrained_model_name")
        except (OSError, ValueError, AttributeError):
            named = None
        if named != FBGM_ESM_MODEL:
            problems.append(
                f"{config} names the protein language model {named!r}, not the pinned {FBGM_ESM_MODEL!r}: f-bgm.py would download "
                "another checkpoint during the run. The pin (FBGM_ESM_FILES) and the Figshare model must move together."
            )
    return problems


def fetch_fbgm_esm(hub_dir: Path | None = None, reporter: PipelineReporter | None = None) -> Path:
    """Put the ESM-2 150M checkpoint and its regression head in torch's hub cache (installation only, T589).

    A file present with the pinned size and sha256 is left alone; any other is downloaded again from the URL fair-esm itself uses,
    through a ``.part`` file, and verified before it replaces anything.
    """
    hub = hub_dir or torch_hub_checkpoints_dir()
    hub.mkdir(parents=True, exist_ok=True)
    for name, (url, size, digest) in FBGM_ESM_FILES.items():
        target = hub / name
        if target.is_file() and target.stat().st_size == size and _sha256(target) == digest:
            if reporter:
                reporter.initialization(f"{name} already present and intact in {hub}")
            continue
        part = target.with_name(target.name + ".part")
        if reporter:
            reporter.initialization(f"Downloading {url} ({size} bytes) -> {target}")
        sha = hashlib.sha256()
        try:
            request = urllib.request.Request(url, headers={"User-Agent": "FunSuite-BGC-NP"})
            with urllib.request.urlopen(request, timeout=60) as response, part.open("wb") as out:
                for chunk in iter(lambda: response.read(8 * 1024 * 1024), b""):
                    sha.update(chunk)
                    out.write(chunk)
        except OSError as exc:
            part.unlink(missing_ok=True)
            raise RuntimeError(
                f"Failed to download {url}: {exc}. Download it by hand into {hub} (sha256 {digest}) and rerun "
                "'funsuite setup --tools fbgm'."
            ) from exc
        problem = None
        if part.stat().st_size != size:
            problem = f"{part.stat().st_size} bytes, not the pinned {size}"
        elif sha.hexdigest() != digest:
            problem = f"sha256 {sha.hexdigest()}, not the pinned {digest}"
        if problem:
            part.unlink()
            raise RuntimeError(f"The download of {url} has {problem}; it was deleted and nothing was installed.")
        os.replace(part, target)
    problems = fbgm_esm_problems(hub, deep=True)
    if problems:
        raise RuntimeError("f-BGM's ESM-2 weights are incomplete:\n  - " + "\n  - ".join(problems))
    return hub


def _installed_asset_problems(source_dir: Path) -> dict[str, list[str]]:
    """Problems with what installation puts in place: the clone and the Figshare files."""
    problems: dict[str, list[str]] = {"source": [], "model": [], "external_file": []}
    head = fbgm_source_commit(source_dir)
    if head != FBGM_COMMIT:
        found = f"at commit {head}" if head else "not a git checkout"
        problems["source"].append(
            f"f-BGM clone {source_dir} is {found}, not the pinned {FBGM_COMMIT}. {_SETUP_HINT}"
        )
    pending = _pending_fbgm_patches(source_dir)
    if pending:
        problems["source"].append(
            f"f-BGM compatibility edits are not applied in {source_dir} ({', '.join(pending)}). "
            f"{_SETUP_HINT}"
        )

    model_dir = source_dir / "model" / "f-BGM"
    missing_model = [name for name in FBGM_MODEL_FILES if not (model_dir / name).is_file()]
    missing_model += [
        f"{index}/" for index in range(FBGM_SUBMODELS) if not (model_dir / str(index)).is_dir()
    ]
    if missing_model:
        problems["model"].append(
            f"f-BGM Figshare model files missing in {model_dir} ({', '.join(missing_model)}). "
            f"{_SETUP_HINT}"
        )
    external_dir = source_dir / "external_file"
    missing_external = [
        name for name in FBGM_EXTERNAL_FILES if not (external_dir / name).is_file()
    ]
    if missing_external:
        problems["external_file"].append(
            f"f-BGM Figshare Pfam files missing in {external_dir} "
            f"({', '.join(missing_external)}). {_SETUP_HINT}"
        )
    return problems


def prepare_fbgm(
    reporter: PipelineReporter | None = None, script: str | Path | None = None
) -> tuple[Path, Path, Path]:
    """Pre-flight: verify f-BGM's packages and assets, and fail before any run if one is missing.

    Nothing is downloaded, patched or linked here (AGENTS.md Mandatory Rule): installation
    does that. Returns ``(script, model_dir, external_file_dir)`` as ``f-bgm.py`` reads them.
    """
    verify_fbgm_dependencies()
    problems = [p for found in fbgm_asset_problems(script).values() for p in found]
    if problems:
        details = "\n  - ".join(problems)
        raise RuntimeError(
            f"f-BGM is not ready:\n  - {details}\n"
            "All downloads and configurations must occur during installation and not during "
            "initialization."
        )
    script_path = find_fbgm_script(script)
    model_dir = script_path.parent / "model"
    external_dir = script_path.parent / "external_file"

    if reporter:
        reporter.initialization(f"f-BGM script: {script_path} (commit {FBGM_COMMIT[:7]})")
        reporter.initialization(f"f-BGM models: {model_dir.resolve()}")
        reporter.initialization(f"f-BGM external files: {external_dir.resolve()}")

    return script_path, model_dir, external_dir


@contextmanager
def _bootstrap_lock(assets_dir: Path) -> Iterator[None]:
    """Serialize bootstrap work across parallel tasks."""
    assets_dir.mkdir(parents=True, exist_ok=True)
    lock_file = assets_dir / ".bootstrap.lock"
    with lock_file.open("w") as handle:
        try:
            import fcntl
        except ImportError:
            yield
            return

        fcntl.flock(handle, fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(handle, fcntl.LOCK_UN)


def _run_setup_command(command: list[str], reporter: PipelineReporter | None) -> None:
    limit = TimeLimit.installation(f"f-BGM installation ({' '.join(command[:2])})")
    if reporter:
        reporter.run_command(command, log_file=reporter.initialization_log, limit=limit)
    else:
        run_installation(command, what="f-BGM installation", check=True)


def _file_md5(path: Path, chunk_size: int = 8 * 1024 * 1024) -> str:
    digest = hashlib.md5()  # integrity against the published Figshare md5, not security
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(chunk_size), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _download_and_extract_figshare_zip(
    zip_name: str, target_dir: Path, reporter: PipelineReporter | None = None
) -> None:
    """Download one f-BGM Figshare archive, check its md5, then extract it into target_dir.

    A download whose md5 differs from :data:`FBGM_FIGSHARE_FILES` is deleted and nothing is
    extracted.
    """
    url, expected_md5 = FBGM_FIGSHARE_FILES[zip_name]
    manual = (
        f"Download {url} (md5 {expected_md5}, Figshare {FBGM_FIGSHARE_DOI}) by hand and "
        f"extract it into '{target_dir}'."
    )
    temp_zip = target_dir.parent / f"{zip_name}.part"
    temp_zip.parent.mkdir(parents=True, exist_ok=True)
    if reporter:
        reporter.initialization(f"downloading {zip_name} from Figshare ({url})")
    try:
        request = urllib.request.Request(url, headers={"User-Agent": "FunSuite-BGC-NP"})
        with urllib.request.urlopen(request, timeout=60) as response, temp_zip.open("wb") as out:
            shutil.copyfileobj(response, out, length=8 * 1024 * 1024)
    except OSError as exc:
        temp_zip.unlink(missing_ok=True)
        raise RuntimeError(f"Failed to download f-BGM {zip_name}: {exc}. {manual}") from exc

    actual_md5 = _file_md5(temp_zip)
    if actual_md5 != expected_md5:
        temp_zip.unlink()
        raise RuntimeError(
            f"f-BGM {zip_name} from {url} has md5 {actual_md5}, expected {expected_md5}; the "
            f"download was deleted and nothing was extracted. Re-run 'funsuite bootstrap-fbgm'. "
            f"{manual}"
        )

    if reporter:
        reporter.initialization(f"{zip_name} md5 {actual_md5} verified; extracting to {target_dir}")
    target_dir.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(temp_zip, "r") as zf:
        zf.extractall(target_dir)
    temp_zip.unlink()

    # Flatten nested folder if archive contains an internal root folder matching target_dir.name
    nested = target_dir / target_dir.name
    if nested.is_dir():
        for item in nested.iterdir():
            dest = target_dir / item.name
            if not dest.exists():
                shutil.move(str(item), str(target_dir))
        try:
            nested.rmdir()
        except OSError:
            pass


def _link_into_source(link: Path, target: Path) -> None:
    """Point ``<clone>/model`` or ``<clone>/external_file`` at the managed asset directory."""
    if link.is_symlink():
        if link.resolve() == target.resolve():
            return
        link.unlink()
    elif link.exists():
        raise RuntimeError(
            f"{link} exists and is not a link to {target}; move it away and re-run "
            "'funsuite bootstrap-fbgm'."
        )
    link.symlink_to(target.resolve(), target_is_directory=True)


def bootstrap_fbgm(
    assets_dir: str | Path | None = None,
    reporter: PipelineReporter | None = None,
    download_models: bool = True,
) -> tuple[Path, Path, Path]:
    """Install f-BGM (installation only; idempotent).

    Clones the upstream repository at :data:`FBGM_COMMIT`, downloads ``model.zip`` and
    ``external_file.zip`` from Figshare when their files are missing (each md5-verified
    before extraction), applies :func:`_patch_fbgm_compat`, and links ``model/`` and
    ``external_file/`` next to ``f-bgm.py``, which reads them relative to itself, and puts the ESM-2 150M weights that
    ``f-bgm.py`` loads in torch's hub cache (:func:`fetch_fbgm_esm`, size and sha256 pinned; T589).

    Returns (script_path, model_dir, external_file_dir).
    """
    assets = (
        Path(assets_dir).expanduser().resolve() if assets_dir else fbgm_assets_dir()
    )
    source_dir = assets / "source"
    script = source_dir / "f-bgm.py"
    model_dir = assets / "model"
    external_dir = assets / "external_file"

    with _bootstrap_lock(assets):
        if not script.is_file():
            if source_dir.exists() and any(source_dir.iterdir()):
                raise RuntimeError(f"Incomplete f-BGM source directory: {source_dir}")
            if reporter:
                reporter.initialization("downloading f-BGM source")
            _run_setup_command(["git", "clone", FBGM_REPOSITORY, str(source_dir)], reporter)

        if fbgm_source_commit(source_dir) != FBGM_COMMIT:
            # Drop the compatibility edits (re-applied below) so the checkout cannot conflict
            # with them; fetching the commit itself also works on a shallow clone.
            _run_setup_command(
                ["git", "-C", str(source_dir), "checkout", "--quiet", "--"]
                + [relative for relative, _old, _new in FBGM_COMPAT_PATCHES],
                reporter,
            )
            _run_setup_command(
                ["git", "-C", str(source_dir), "fetch", "--quiet", "origin", FBGM_COMMIT],
                reporter,
            )
            _run_setup_command(
                ["git", "-C", str(source_dir), "checkout", "--quiet", "--detach", FBGM_COMMIT],
                reporter,
            )
            head = fbgm_source_commit(source_dir)
            if head != FBGM_COMMIT:
                raise RuntimeError(
                    f"f-BGM clone {source_dir} is at {head}, not the pinned {FBGM_COMMIT}."
                )

        _patch_fbgm_compat(source_dir)

        if download_models:
            model_files = model_dir / "f-BGM"
            if any(not (model_files / name).is_file() for name in FBGM_MODEL_FILES):
                _download_and_extract_figshare_zip("model.zip", model_dir, reporter=reporter)
            if any(not (external_dir / name).is_file() for name in FBGM_EXTERNAL_FILES):
                _download_and_extract_figshare_zip(
                    "external_file.zip", external_dir, reporter=reporter
                )

        for link, target in (
            (source_dir / "model", model_dir),
            (source_dir / "external_file", external_dir),
        ):
            if target.is_dir():
                _link_into_source(link, target)

        if download_models:
            # The ESM-2 150M weights f-bgm.py loads through fair-esm, which would download them during a run (T589).
            fetch_fbgm_esm(reporter=reporter)
            problems = [
                p for found in _installed_asset_problems(source_dir).values() for p in found
            ] + fbgm_esm_problems(model_dir=model_dir / "f-BGM")
            if problems:
                details = "\n  - ".join(problems)
                raise RuntimeError(f"f-BGM installation incomplete:\n  - {details}")

        if reporter:
            reporter.initialization(f"f-BGM source commit: {FBGM_COMMIT}")
            reporter.initialization(f"f-BGM Figshare DOI: {FBGM_FIGSHARE_DOI}")

    return script, model_dir, external_dir


def fbgm_run_dir_complete(run_dir: Path | None, tool_dir: Path | None = None) -> bool:
    """Whether one ``prediction_result/<timestamp>/`` run directory holds its CSV.

    With ``tool_dir`` a run that identified no BGC (``f-bgm.py`` printed :data:`FBGM_NO_BGC_MESSAGE`, which the wrapper recorded in
    ``fbgm_manifest.json`` for this very run directory, T589) is complete too: it has no CSV by design.
    """
    if run_dir is None:
        return False
    if (run_dir / FBGM_CSV_NAME).is_file():
        return True
    return tool_dir is not None and fbgm_no_bgc_record(tool_dir, run_dir) is not None


def is_fbgm_complete(output_dir: Path) -> bool:
    """Whether the newest f-BGM run in output_dir wrote ``putative_BGC.csv``.

    Older runs do not count: a failed re-run leaves a newer timestamp directory without the
    CSV, and the previous run's result must not be reused as if it were current.
    """
    return fbgm_run_dir_complete(latest_fbgm_run_dir(Path(output_dir)), Path(output_dir))


_UPSTREAM_EXCEPTION = re.compile(r"^Exception:\s*(.*)$", re.MULTILINE)


def _upstream_exceptions(text: str) -> list[str]:
    """Every ``Exception: ...`` line ``f-bgm.py`` printed, in order (it catches its own errors and exits 0)."""
    return [match.strip() for match in _UPSTREAM_EXCEPTION.findall(text)]


def _upstream_exception(text: str) -> str | None:
    """The last ``Exception: ...`` line ``f-bgm.py`` printed (it catches and exits 0)."""
    matches = _upstream_exceptions(text)
    return matches[-1] if matches else None


def _identified_no_bgc(text: str) -> bool:
    """Whether ``f-bgm.py`` ended with its own "no BGC" answer and nothing else went wrong (T589).

    True only when every ``Exception:`` line it printed is exactly :data:`FBGM_NO_BGC_MESSAGE`, which upstream raises when the model ran and
    no putative BGC passed the prediction-score threshold; any other message, or this one in other words, is a failure.
    """
    found = _upstream_exceptions(text)
    return bool(found) and all(message == FBGM_NO_BGC_MESSAGE for message in found)


def _link_latest_result(sample_output: Path, run_dir: Path) -> None:
    """Point ``putative_BGC.csv`` and ``putative_BGC_detail`` at the sample root to run_dir.

    The links are relative (``prediction_result/<stamp>/putative_BGC.csv``), so a copied, moved or
    zipped results tree keeps them working (T138): an absolute target pointed into the tree where
    the run was made and dangled everywhere else. Where a link cannot be made the file or the
    directory is copied instead.
    """
    for name in (FBGM_CSV_NAME, "putative_BGC_detail"):
        source = run_dir / name
        top = sample_output / name
        if top.is_symlink() or top.is_file():
            top.unlink()
        elif top.is_dir():
            shutil.rmtree(top)
        if not source.exists():
            continue
        try:
            top.symlink_to(os.path.relpath(source, top.parent), target_is_directory=source.is_dir())
        except OSError:
            if source.is_dir():
                shutil.copytree(source, top)
            else:
                shutil.copy2(source, top)


def run_fbgm(
    input_path: str | Path,
    output_dir: str | Path = "results",
    fbgm_script: str | Path | None = None,
    pred_score_top_ratio: float | None = TOOL_DEFAULTS["fbgm"]["pred_score_top_ratio"],
    pred_score_threshold: float | None = TOOL_DEFAULTS["fbgm"]["pred_score_threshold"],
    n_submodel: int = TOOL_DEFAULTS["fbgm"]["n_submodel"],
    threads: int | None = None,
    reporter: PipelineReporter | None = None,
    log_file: Path | None = None,
    tool_idx: int = 1,
    total_tools: int = 1,
    timeout_min: float | None = None,
    **kwargs: Any,
) -> Path:
    """Run upstream ``f-bgm.py`` on a genome folder.

    Args:
        input_path: Directory containing a GenBank file or a FASTA/GFF pair.
        output_dir: Root output directory; results go to ``<output_dir>/<sample>/fbgm``.
        fbgm_script: Path to ``f-bgm.py`` (default: ``FBGM_SCRIPT``, then the managed clone).
        pred_score_top_ratio: ``--pred_score_top_ratio`` (used when no threshold is given).
        pred_score_threshold: ``--pred_score_threshold`` (takes precedence over the ratio).
        n_submodel: ``--n_submodel`` (1-16).
        threads: CPUs for HMMER and AUGUSTUS (``--n_thread_hmmer`` / ``--n_thread_augustus``)
            and torch's thread pool (ESM-2 embeddings, f-BGM model); ``None``: every available CPU.
        reporter: Pipeline reporter instance.
        log_file: Dedicated tool log file.
        tool_idx: Tool index in the execution sequence.
        total_tools: Total number of tools to run.
        timeout_min: ``--timeout-min`` (default ``TOOL_TIMEOUTS_MIN["fbgm"]``): past it the run
            and every process it started are killed (T88).

    Returns:
        The sample output directory. ``f-bgm.py`` writes each run to
        ``prediction_result/<unix time>/`` (``putative_BGC.csv``, ``putative_BGC_detail/``,
        ``contig_detail/``); the newest one is linked at the directory root and described in
        ``fbgm_manifest.json``.

    ``f-bgm.py`` raises ``Exception("No BGC identified. ...")`` when no putative BGC passes the prediction-score
    threshold, catches it and exits 0 without writing ``putative_BGC.csv``: that exact message is an empty answer, recorded in
    ``fbgm_manifest.json`` (``result: "no_bgc_identified"``, count 0), not a failure (T589).

    Raises:
        RuntimeError: when the newest run has no ``putative_BGC.csv`` or ``f-bgm.py`` printed
            an ``Exception:`` line other than that one (it catches its own errors and exits 0), or the
            ESM-2 150M weights it loads are not in torch's hub cache (nothing downloads at run time).
    """
    resolved_input = Path(input_path).expanduser().resolve()
    genome_info = resolve_genome_inputs(resolved_input)
    genome_file = genome_info.genome
    annotation_file = genome_info.annotation
    for path, allowed in (
        (genome_file, FBGM_SEQUENCE_SUFFIXES),
        (annotation_file, FBGM_ANNOTATION_SUFFIXES),
    ):
        if path is not None and path.suffix.lower().lstrip(".") not in allowed:
            raise ValueError(
                f"f-BGM does not accept {path.name}: its input must end in "
                f"{', '.join('.' + s for s in allowed)}. Rename or convert the file."
            )

    sample_output = resolve_tool_output_dir(
        resolved_input, output_dir, "fbgm", sample_name=kwargs.get("sample_name")
    )
    sample_name = sample_output.parent.name
    display_name = f"f-BGM ({sample_name})"

    own_tool_lifecycle = False
    if log_file is None and reporter is not None:
        log_file = reporter.start_tool(BGC_MINING, tool_idx, total_tools, display_name)
        own_tool_lifecycle = True

    # Idempotency check: reuse the newest run only when it completed
    if is_fbgm_complete(sample_output):
        if reporter and log_file:
            reporter.progress(
                f"Reused completed f-BGM output: {sample_output}",
                log_file=log_file,
            )
            if own_tool_lifecycle:
                reporter.complete_tool(
                    BGC_MINING,
                    tool_idx,
                    total_tools,
                    display_name,
                    details=str(sample_output),
                )
        return sample_output

    script = find_fbgm_script(fbgm_script)
    # f-bgm.py loads the ESM-2 150M weights through fair-esm, which downloads a missing file: nothing downloads at run time, so a run
    # without them stops here, naming the setup command (T589).
    esm_problems = fbgm_esm_problems(model_dir=script.parent / "model" / "f-BGM")
    if esm_problems:
        raise RuntimeError("f-BGM is not ready:\n  - " + "\n  - ".join(esm_problems))
    sample_output.mkdir(parents=True, exist_ok=True)
    threads = resolve_cpus(threads)

    python = fbgm_python()
    command = [
        str(python),
        str(script),
        "-s",
        str(genome_file),
        "-p",
        str(sample_output),
        "--n_submodel",
        str(n_submodel),
        "--n_thread_hmmer",
        str(threads),
        "--n_thread_augustus",
        str(threads),
    ]

    if annotation_file is not None:
        command.extend(["-a", str(annotation_file)])

    if pred_score_threshold is not None:
        command.extend(["--pred_score_threshold", str(pred_score_threshold)])
    elif pred_score_top_ratio is not None:
        command.extend(["--pred_score_top_ratio", str(pred_score_top_ratio)])

    # The f-BGM environment's bin/ first: pygustus runs its `augustus` binary.
    environment = thread_environment(threads, base=tool_subprocess_env(python.parent))
    environment.update(FBGM_NO_BROWSER)  # T654: Bokeh's show() saves each chart and opens no browser
    aug_path = _find_augustus_config_path()
    if aug_path:
        environment["AUGUSTUS_CONFIG_PATH"] = aug_path
    limit = TimeLimit.start("fbgm", timeout_min, tool=f"f-BGM ({sample_name})")

    if reporter and log_file:
        reporter.progress(
            f"Model: f-BGM {FBGM_COMMIT[:7]} (submodels: {n_submodel}, threads: {threads}) "
            f"| Input: {genome_file.name}",
            log_file=log_file,
        )
        log_offset = log_file.stat().st_size if log_file.exists() else 0
        reporter.run_command(command, log_file=log_file, cwd=script.parent, env=environment, limit=limit)
        with log_file.open(encoding="utf-8", errors="replace") as handle:
            handle.seek(log_offset)
            run_output = handle.read()
    else:
        completed = run_process(
            command,
            check=True,
            cwd=script.parent,
            env=environment,
            capture_output=True,
            text=True,
            limit=limit,
        )
        run_output = f"{completed.stdout or ''}{completed.stderr or ''}"
        sys.stdout.write(run_output)

    run_dir = latest_fbgm_run_dir(sample_output)
    upstream_error = _upstream_exception(run_output)
    # f-bgm.py's own "No BGC identified" is an answer, not a failure (T589): the model ran and no putative BGC passed the threshold.
    no_bgc = run_dir is not None and not fbgm_run_dir_complete(run_dir) and _identified_no_bgc(run_output)
    if not no_bgc and (run_dir is None or upstream_error or not fbgm_run_dir_complete(run_dir)):
        where = run_dir or sample_output / "prediction_result"
        if upstream_error:
            reason = f"f-bgm.py printed 'Exception: {upstream_error}'"
        else:
            reason = f"no {FBGM_CSV_NAME} in {where}"
        see_log = f"; see {log_file}" if log_file else ""
        raise RuntimeError(
            f"f-BGM failed for {sample_name}: {reason}. f-bgm.py catches its own errors and "
            f"exits 0, so the run in {where} is incomplete{see_log}."
        )

    _link_latest_result(sample_output, run_dir)
    csv_path = run_dir / FBGM_CSV_NAME
    if no_bgc:
        num_bgcs = 0
    else:
        with csv_path.open(encoding="utf-8") as fh:
            num_bgcs = max(0, sum(1 for line in fh if line.strip()) - 1)

    manifest = {
        "tool": FBGM_TOOL,
        "repository": FBGM_REPOSITORY,
        "source_commit": fbgm_source_commit(script.parent),
        "pinned_commit": FBGM_COMMIT,
        "compat_patches": [relative for relative, _old, _new in FBGM_COMPAT_PATCHES],
        "figshare_doi": FBGM_FIGSHARE_DOI,
        "figshare_md5": {name: md5 for name, (_url, md5) in FBGM_FIGSHARE_FILES.items()},
        "run_dir": str(run_dir.relative_to(sample_output)),
        "command": command,
        "parameters": {
            "pred_score_top_ratio": None if pred_score_threshold is not None else pred_score_top_ratio,
            "pred_score_threshold": pred_score_threshold,
            "n_submodel": n_submodel,
            "n_thread_hmmer": threads,
            "n_thread_augustus": threads,
        },
        "putative_bgc_count": num_bgcs,
    }
    if no_bgc:
        # The answer, recorded where the parser and the idempotency check read it (fbgm_no_bgc_record): the message, the run it ends and
        # where upstream raises it. No CSV is made up.
        manifest.update(
            {
                "result": FBGM_RESULT_NO_BGC,
                "upstream_message": FBGM_NO_BGC_MESSAGE,
                "upstream_message_source": "src/model/fbgm/bgc_prediction.py (pinned commit 1d5430b)",
            }
        )
    # f-bgm.py's staging (a copy of the genome, the protein table, its HMMER and Augustus intermediates) is working data, not a result: it moves to z_work/ (T621), and the
    # manifest says where (a copy of the input beside Gene Prediction's own was the first duplicate group of a layout-2 tree).
    from .results_layout import stash_tool_working_data

    moved = stash_tool_working_data(sample_output, "fbgm", FBGM_WORKING_NAMES)
    manifest["working_data"] = moved
    (sample_output / FBGM_MANIFEST_NAME).write_text(
        json.dumps(manifest, indent=2) + "\n", encoding="utf-8"
    )
    write_tool_record(sample_output, "fbgm")  # T748: what this run's pre-flight verified, for the consolidation to record

    if reporter and log_file:
        reporter.progress(
            (
                f"f-BGM: identified no BGC in {run_dir.name} (f-bgm.py: 'Exception: {FBGM_NO_BGC_MESSAGE}'); "
                "an empty answer at its prediction-score threshold, not a failure"
            )
            if no_bgc
            else f"f-BGM: identified {num_bgcs} putative BGC cluster(s) in {run_dir.name}",
            log_file=log_file,
        )
        if own_tool_lifecycle:
            reporter.complete_tool(
                BGC_MINING,
                tool_idx,
                total_tools,
                display_name,
                details=str(sample_output),
            )

    return sample_output


class FBGMTool(BaseTool):
    """f-BGM: fungi-specific BGC mining tool."""

    name = "fbgm"
    step = BGC_MINING
    step_name = "BGC Identification"
    description = "Fungi-specific BGC detection and core enzyme identification using deep learning (f-DLC)"

    def check_dependencies(self) -> bool:
        prepare_fbgm()
        return True

    def bootstrap(
        self, reporter: PipelineReporter | None = None
    ) -> tuple[Path, Path, Path]:
        return bootstrap_fbgm(reporter=reporter)

    # ``cpus`` is the thread count discover_bgcs passes; run_fbgm reads ``sample_name`` from its
    # **kwargs.
    run_options = keyword_options(run_fbgm) | {"cpus", "sample_name"}

    def run(
        self,
        input_path: str | Path,
        output_dir: str | Path = "results",
        reporter: PipelineReporter | None = None,
        log_file: Path | None = None,
        tool_idx: int = 1,
        total_tools: int = 1,
        **kwargs: Any,
    ) -> Path:
        # The f-BGM options a caller leaves out (the web runner passes none) take run_fbgm's
        # own defaults, which read TOOL_DEFAULTS["fbgm"] (T97); the other tools' are dropped.
        fbgm_kwargs = own_options(kwargs, self.run_options)
        cpus = fbgm_kwargs.pop("cpus", None)
        threads = fbgm_kwargs.pop("threads", cpus)
        return run_fbgm(
            input_path,
            output_dir=output_dir,
            reporter=reporter,
            log_file=log_file,
            tool_idx=tool_idx,
            total_tools=total_tools,
            threads=threads,
            **fbgm_kwargs,
        )

    def is_complete(self, result_dir: str | Path) -> bool:
        return is_fbgm_complete(Path(result_dir))


# Register in tool registry
registry.register(FBGMTool())
