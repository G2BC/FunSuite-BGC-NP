"""f-BGM (fungi-specific BGC mining) orchestration."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import urllib.request
import zipfile
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from .base import BaseTool, registry, resolve_tool_output_dir
from .mining import resolve_genome_inputs
from .reporting import PipelineReporter

FBGM_REPOSITORY = "https://github.com/bingozhyr/f-BGM.git"
FBGM_FIGSHARE_DOI = "10.6084/m9.figshare.29396423.v1"
FBGM_FIGSHARE_API_URL = "https://api.figshare.com/v2/articles/29396423"


def _find_augustus_config_path() -> str:
    """Locate a valid Augustus config directory or create a managed fallback."""
    configured = os.environ.get("AUGUSTUS_CONFIG_PATH")
    if configured and Path(configured).is_dir():
        return configured

    prefix = Path(sys.prefix)
    candidates = [
        prefix / "config",
        prefix / "share" / "augustus" / "config",
        prefix / "etc" / "augustus" / "config",
    ]
    if prefix.parent.is_dir():
        for env_dir in prefix.parent.iterdir():
            if env_dir.is_dir() and env_dir != prefix:
                candidates.append(env_dir / "config")
                candidates.append(env_dir / "share" / "augustus" / "config")

    pkgs_dir = prefix.parents[1] / "pkgs" if len(prefix.parents) >= 2 else None
    if pkgs_dir and pkgs_dir.is_dir():
        for pkg in pkgs_dir.glob("augustus-*"):
            if pkg.is_dir():
                candidates.append(pkg / "config")

    for cand in candidates:
        if cand.is_dir() and (cand / "species").is_dir():
            return str(cand)

    fallback = fbgm_assets_dir() / "augustus_config"
    fallback.mkdir(parents=True, exist_ok=True)
    return str(fallback)


def _patch_fbgm_compat(source_dir: Path) -> None:
    """Patch f-BGM upstream code for modern PyHMMER and IUPAC nucleotide compatibility.

    Fixes applied:
    1. IUPAC Degenerate Nucleotides: Upstream f-BGM's precheck.py originally hardcoded a strict
       four-base alphabet {'A', 'C', 'G', 'T', 'N'}. Wild fungal genomes frequently contain IUPAC
       ambiguity characters ('R', 'Y', 'S', 'W', 'K', 'M', 'B', 'D', 'H', 'V'). This patch
       expands the validation set to prevent spurious input rejection.
    2. PyHMMER Compatibility: In pyhmmer >= 0.8, 'hits.query.name' replaced 'hits.query_name',
       and accession/name fields can be str or bytes depending on the platform. This patch provides
       safe attribute access and decoding across both older and newer PyHMMER versions.
    """
    precheck_file = source_dir / "src" / "input_processing" / "precheck.py"
    if precheck_file.is_file():
        content = precheck_file.read_text(encoding="utf-8")
        old_alpha = "set_alphabet_nucleotide={'A','C','G','T','a','c','g','t','N'}"
        new_alpha = (
            "set_alphabet_nucleotide={'A','C','G','T','a','c','g','t','N','n',"
            "'R','Y','S','W','K','M','B','D','H','V','r','y','s','w','k','m','b','d','h','v'}"
        )
        if old_alpha in content:
            precheck_file.write_text(
                content.replace(old_alpha, new_alpha), encoding="utf-8"
            )

    pfam_file = source_dir / "src" / "input_processing" / "generate_pfam_annotation.py"
    if pfam_file.is_file():
        content = pfam_file.read_text(encoding="utf-8")
        old_snippet = (
            "            query_name=hits.query_name.decode()\n"
            "            for hit in hits:\n"
            "                accession,name,description=hit.accession.decode(),hit.name.decode(),hit.description.decode()"
        )
        new_snippet = (
            "            raw_q = hits.query.name if hasattr(hits, 'query') else getattr(hits, 'query_name', '')\n"
            "            query_name = raw_q.decode() if isinstance(raw_q, bytes) else str(raw_q)\n"
            "            for hit in hits:\n"
            "                accession = hit.accession.decode() if isinstance(hit.accession, bytes) else str(hit.accession or '')\n"
            "                name = hit.name.decode() if isinstance(hit.name, bytes) else str(hit.name or '')\n"
            "                description = hit.description.decode() if isinstance(hit.description, bytes) else str(hit.description or '')"
        )
        if old_snippet in content:
            content = content.replace(old_snippet, new_snippet)
            pfam_file.write_text(content, encoding="utf-8")


FBGM_RUNTIME_MODULES = {
    "torch": "torch",
    "Bio": "biopython",
    "pandas": "pandas",
    "numpy": "numpy",
    "pygustus": "pygustus",
    "pyhmmer": "pyhmmer",
    "esm": "fair-esm",
}


def _project_root() -> Path:
    """Find the checkout root, preferring the directory from which FunSuite runs."""
    for candidate in (
        Path.cwd(),
        *Path.cwd().parents,
        Path(__file__).resolve().parents[2],
    ):
        if (candidate / "pyproject.toml").is_file():
            return candidate
    return Path.cwd()


def fbgm_assets_dir() -> Path:
    """Return the managed location for f-BGM assets."""
    configured = os.environ.get("FUNSUITE_FBGM_DIR")
    return (
        Path(configured).expanduser().resolve()
        if configured
        else _project_root() / "third_party" / "fbgm"
    )


def verify_fbgm_dependencies() -> None:
    """Verify runtime dependencies required for f-BGM."""
    import importlib.util

    missing = [
        pkg
        for mod, pkg in FBGM_RUNTIME_MODULES.items()
        if importlib.util.find_spec(mod) is None
    ]
    if missing:
        packages_list = ", ".join(missing)
        raise RuntimeError(
            f"f-BGM Python dependencies are missing: {packages_list}.\n"
            "They are installed when the environment is created (extras ml,web of "
            "pyproject.toml): environment.yml, or the isolated f-BGM environment:\n"
            "    mamba env create -f workflow/envs/fbgm.yaml\n"
            "Nothing is installed at run time."
        )


def prepare_fbgm(reporter: PipelineReporter | None = None) -> tuple[Path, Path, Path]:
    """Verify f-BGM dependencies and assets before analysis.

    All downloads and configurations must occur during installation and not during initialization.
    This function verifies assets and fails if any are missing.
    """
    verify_fbgm_dependencies()
    assets = fbgm_assets_dir()
    script = assets / "source" / "f-bgm.py"
    model_dir = assets / "model"
    external_dir = assets / "external_file"

    if (
        not script.is_file()
        or not model_dir.is_dir()
        or not any(model_dir.iterdir())
        or not external_dir.is_dir()
        or not any(external_dir.iterdir())
    ):
        raise RuntimeError(
            f"f-BGM source code or Figshare models/external files are missing in {assets}.\n"
            "All downloads and configurations must occur during installation and not during initialization.\n"
            "Please run 'funsuite setup' (or 'funsuite bootstrap-fbgm') during installation."
        )

    _patch_fbgm_compat(script.parent)

    if reporter:
        reporter.initialization(f"f-BGM script: {script}")
        reporter.initialization(f"f-BGM models: {model_dir}")
        reporter.initialization(f"f-BGM external files: {external_dir}")

    return script, model_dir, external_dir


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


def _download_and_extract_figshare_zip(
    zip_name: str, target_dir: Path, reporter: PipelineReporter | None = None
) -> None:
    """Download an asset zip from the f-BGM Figshare article and extract it."""
    try:
        req = urllib.request.Request(
            FBGM_FIGSHARE_API_URL,
            headers={"User-Agent": "FunSuite-BGC-NP"},
        )
        with urllib.request.urlopen(req, timeout=30) as response:
            article_data = json.loads(response.read().decode())
    except Exception as exc:
        raise RuntimeError(
            f"Failed to query Figshare API for f-BGM files ({FBGM_FIGSHARE_DOI}): {exc}. "
            f"Please manually download '{zip_name}' from https://figshare.com/articles/software/f-BGM/29396423 "
            f"and extract into '{target_dir}'."
        ) from exc

    download_url = None
    for file_info in article_data.get("files", []):
        if file_info.get("name") == zip_name:
            download_url = file_info.get("download_url")
            break

    if not download_url:
        raise RuntimeError(
            f"File '{zip_name}' was not found in Figshare article 29396423. "
            f"Please visit https://figshare.com/articles/software/f-BGM/29396423 and extract into '{target_dir}'."
        )

    temp_zip = target_dir.parent / f"{zip_name}.tmp"
    if reporter:
        reporter.initialization(f"downloading {zip_name} from Figshare")
    urllib.request.urlretrieve(download_url, temp_zip)

    if reporter:
        reporter.initialization(f"extracting {zip_name} to {target_dir}")
    target_dir.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(temp_zip, "r") as zf:
        zf.extractall(target_dir)
    if temp_zip.exists():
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


def bootstrap_fbgm(
    assets_dir: str | Path | None = None,
    reporter: PipelineReporter | None = None,
    download_models: bool = True,
) -> tuple[Path, Path, Path]:
    """Download f-BGM source repository and its Figshare model/external files.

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
            command = ["git", "clone", "--depth", "1", FBGM_REPOSITORY, str(source_dir)]
            if reporter:
                reporter.initialization("downloading f-BGM source")
                reporter.run_command(command, log_file=reporter.initialization_log)
            else:
                subprocess.run(command, check=True)

        if download_models:
            if not model_dir.is_dir() or not any(model_dir.iterdir()):
                _download_and_extract_figshare_zip(
                    "model.zip", model_dir, reporter=reporter
                )

            if not external_dir.is_dir() or not any(external_dir.iterdir()):
                _download_and_extract_figshare_zip(
                    "external_file.zip", external_dir, reporter=reporter
                )

        # Apply compatibility patches for PyHMMER and IUPAC nucleotides
        if source_dir.is_dir():
            _patch_fbgm_compat(source_dir)

        if reporter:
            reporter.version(
                "f-BGM source",
                ["git", "-C", str(source_dir), "rev-parse", "--short", "HEAD"],
            )
            reporter.initialization(f"f-BGM Figshare DOI: {FBGM_FIGSHARE_DOI}")

    return script, model_dir, external_dir


def find_fbgm_script(script: str | Path | None = None) -> Path:
    """Locate the f-BGM entry point."""
    candidates = [script, os.environ.get("FBGM_SCRIPT")]
    for candidate in candidates:
        if candidate and Path(candidate).expanduser().is_file():
            return Path(candidate).expanduser().resolve()
    return bootstrap_fbgm(download_models=False)[0]


def is_fbgm_complete(output_dir: Path) -> bool:
    """Check whether f-BGM completed successfully in output_dir."""
    pred_dir = output_dir / "prediction_result"
    if not pred_dir.is_dir():
        return False
    csv_files = list(pred_dir.glob("*/putative_BGC.csv"))
    return len(csv_files) > 0


def run_fbgm(
    input_path: str | Path,
    output_dir: str | Path = "results",
    fbgm_script: str | Path | None = None,
    pred_score_top_ratio: float | None = 0.01,
    pred_score_threshold: float | None = None,
    n_submodel: int = 16,
    reporter: PipelineReporter | None = None,
    log_file: Path | None = None,
    tool_idx: int = 1,
    total_tools: int = 1,
    **kwargs: Any,
) -> Path:
    """Execute f-BGM on a genome folder, generating putative BGC predictions.

    Args:
        input_path: Path to directory containing GenBank file or FASTA/GFF pair.
        output_dir: Root output directory (sample subfolder will be created).
        fbgm_script: Path to f-BGM main.py (auto-discovered if None).
        pred_score_top_ratio: Top ratio threshold for prediction score.
        pred_score_threshold: Direct threshold for prediction score.
        n_submodel: Number of submodels to use (default: 16).
        reporter: Pipeline reporter instance.
        log_file: Dedicated tool log file.
        tool_idx: Tool index in the execution sequence.
        total_tools: Total number of tools to run.

    Returns:
        Path to the sample output directory containing 'putative_BGC.csv' and 'putative_BGC_detail/'.
    """
    resolved_input = Path(input_path).expanduser().resolve()
    genome_info = resolve_genome_inputs(resolved_input)
    genome_file = genome_info.genome
    annotation_file = genome_info.annotation

    sample_output = resolve_tool_output_dir(
        resolved_input, output_dir, "fbgm", sample_name=kwargs.get("sample_name")
    )
    sample_name = sample_output.parent.name
    display_name = f"f-BGM ({sample_name})"

    own_tool_lifecycle = False
    if log_file is None and reporter is not None:
        log_file = reporter.start_tool(1, tool_idx, total_tools, display_name)
        own_tool_lifecycle = True

    # Idempotency check: reuse complete runs
    if is_fbgm_complete(sample_output):
        if reporter and log_file:
            reporter.progress(
                f"Reused completed f-BGM output: {sample_output}",
                log_file=log_file,
            )
            if own_tool_lifecycle:
                reporter.complete_tool(
                    1,
                    tool_idx,
                    total_tools,
                    display_name,
                    details=str(sample_output),
                )
        return sample_output

    script = find_fbgm_script(fbgm_script)
    sample_output.mkdir(parents=True, exist_ok=True)

    command = [
        sys.executable,
        str(script),
        "-s",
        str(genome_file),
        "-p",
        str(sample_output),
        "--n_submodel",
        str(n_submodel),
    ]

    if annotation_file is not None:
        command.extend(["-a", str(annotation_file)])

    if pred_score_threshold is not None:
        command.extend(["--pred_score_threshold", str(pred_score_threshold)])
    elif pred_score_top_ratio is not None:
        command.extend(["--pred_score_top_ratio", str(pred_score_top_ratio)])

    environment = os.environ.copy()
    aug_path = _find_augustus_config_path()
    if aug_path:
        environment["AUGUSTUS_CONFIG_PATH"] = aug_path

    # Link or point to model and external_file directories inside f-BGM source root
    assets = script.parent
    local_model = assets / "model"
    local_external = assets / "external_file"
    managed_assets = fbgm_assets_dir()

    # Ensure compatibility patches are applied to the source code
    _patch_fbgm_compat(assets)

    # Determine actual paths (handling flat or nested Figshare extractions)
    if (managed_assets / "model" / "f-BGM").exists():
        actual_model = managed_assets / "model"
    elif (managed_assets / "model" / "model" / "f-BGM").exists():
        actual_model = managed_assets / "model" / "model"
    else:
        actual_model = managed_assets / "model"

    if (managed_assets / "external_file" / "Pfam-A.hmm.dat").exists() or (
        managed_assets / "external_file" / "Pfam-A.hmm.h3i"
    ).exists():
        actual_external = managed_assets / "external_file"
    elif (managed_assets / "external_file" / "external_file").exists():
        actual_external = managed_assets / "external_file" / "external_file"
    else:
        actual_external = managed_assets / "external_file"

    if local_model.is_symlink() or local_model.is_file():
        local_model.unlink()
    elif local_model.is_dir() and not any(local_model.iterdir()):
        local_model.rmdir()
    if not local_model.exists() and actual_model.exists():
        try:
            os.symlink(actual_model, local_model)
        except OSError:
            pass

    if local_external.is_symlink() or local_external.is_file():
        local_external.unlink()
    elif local_external.is_dir() and not any(local_external.iterdir()):
        local_external.rmdir()
    if not local_external.exists() and actual_external.exists():
        try:
            os.symlink(actual_external, local_external)
        except OSError:
            pass

    if reporter and log_file:
        reporter.progress(
            f"Model: deep learning BGC predictor (submodels: {n_submodel}) | Input: {genome_file.name}",
            log_file=log_file,
        )
        reporter.run_command(command, log_file=log_file, cwd=script.parent, env=environment)
    else:
        subprocess.run(command, check=True, cwd=script.parent, env=environment)

    if not is_fbgm_complete(sample_output):
        raise RuntimeError(
            f"f-BGM completed without creating putative_BGC.csv in {sample_output}"
        )

    # Expose convenience symlink / copy at sample_output root
    csv_candidates = sorted(sample_output.glob("prediction_result/*/putative_BGC.csv"))
    num_bgcs = 0
    if csv_candidates:
        latest_csv = csv_candidates[-1]
        try:
            with open(latest_csv, encoding="utf-8") as fh:
                num_bgcs = max(0, sum(1 for line in fh if line.strip()) - 1)
        except OSError:
            num_bgcs = 0
        top_csv = sample_output / "putative_BGC.csv"
        if not top_csv.exists():
            try:
                os.symlink(latest_csv, top_csv)
            except OSError:
                shutil.copy2(latest_csv, top_csv)
        detail_dir = latest_csv.parent / "putative_BGC_detail"
        top_detail = sample_output / "putative_BGC_detail"
        if detail_dir.is_dir() and not top_detail.exists():
            try:
                os.symlink(detail_dir, top_detail)
            except OSError:
                pass

    if reporter and log_file:
        reporter.progress(
            f"f-BGM: identified {num_bgcs} putative BGC cluster(s)",
            log_file=log_file,
        )
        if own_tool_lifecycle:
            reporter.complete_tool(
                1,
                tool_idx,
                total_tools,
                display_name,
                details=str(sample_output),
            )

    return sample_output


class FBGMTool(BaseTool):
    """f-BGM: fungi-specific BGC mining tool."""

    name = "fbgm"
    step = 1
    step_name = "BGC Identification"
    description = "Fungi-specific BGC detection and core enzyme identification using deep learning (f-DLC)"

    def check_dependencies(self) -> bool:
        verify_fbgm_dependencies()
        assets = fbgm_assets_dir()
        script = assets / "source" / "f-bgm.py"
        model_dir = assets / "model"
        external_dir = assets / "external_file"
        if (
            not script.is_file()
            or not model_dir.is_dir()
            or not any(model_dir.iterdir())
            or not external_dir.is_dir()
            or not any(external_dir.iterdir())
        ):
            raise RuntimeError(
                f"f-BGM source code or Figshare models/external files are missing in {assets}.\n"
                "All downloads and configurations must occur during installation and not during initialization.\n"
                "Please run 'funsuite setup' (or 'funsuite bootstrap-fbgm') during installation."
            )
        return True

    def bootstrap(
        self, reporter: PipelineReporter | None = None
    ) -> tuple[Path, Path, Path]:
        return bootstrap_fbgm(reporter=reporter)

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
        fbgm_kwargs = dict(kwargs)
        fbgm_script = fbgm_kwargs.pop("fbgm_script", None)
        pred_score_top_ratio = fbgm_kwargs.pop("pred_score_top_ratio", 0.01)
        pred_score_threshold = fbgm_kwargs.pop("pred_score_threshold", None)
        n_submodel = fbgm_kwargs.pop("n_submodel", 16)
        return run_fbgm(
            input_path,
            output_dir=output_dir,
            reporter=reporter,
            log_file=log_file,
            tool_idx=tool_idx,
            total_tools=total_tools,
            fbgm_script=fbgm_script,
            pred_score_top_ratio=pred_score_top_ratio,
            pred_score_threshold=pred_score_threshold,
            n_submodel=n_submodel,
            **fbgm_kwargs,
        )

    def is_complete(self, result_dir: str | Path) -> bool:
        return is_fbgm_complete(Path(result_dir))


# Register in tool registry
registry.register(FBGMTool())
