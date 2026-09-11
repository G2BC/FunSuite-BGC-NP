"""CoreFinder/BGC-Finder annotation orchestration."""

from __future__ import annotations

import csv
import importlib.util
import os
import subprocess
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
from typing import Any

from .base import BaseTool, registry
from .reporting import PipelineReporter

# BGC-Finder's current reader accepts exactly these GenBank suffixes.
GENBANK_EXTENSIONS = (".gb", ".gbk")
COREFINDER_REPOSITORY = "https://github.com/HUST-NingKang-Lab/BGC-Finder.git"
COREFINDER_MODEL_REPOSITORY = "KangHuggingface/BGC-Finder"
COREFINDER_RUNTIME_MODULES = ("pkg_resources", "torch", "transformers", "tqdm")
UPSTREAM_ESM_LOAD = (
    "EsmModel.from_pretrained(embedder_path, output_hidden_states=True).to(device)"
)
PATCHED_ESM_LOAD = """EsmModel.from_pretrained(
        embedder_path, output_hidden_states=True, add_pooling_layer=False
    ).to(device)"""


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


def corefinder_assets_dir() -> Path:
    """Return the managed, repository-local location for CoreFinder assets."""
    configured = os.environ.get("FUNSUITE_COREFINDER_DIR")
    return (
        Path(configured).expanduser().resolve()
        if configured
        else _project_root() / "third_party" / "corefinder"
    )


def verify_corefinder_dependencies() -> None:
    """Fail before analysis if CoreFinder's Python runtime is incomplete."""
    missing = [
        module
        for module in COREFINDER_RUNTIME_MODULES
        if importlib.util.find_spec(module) is None
    ]
    if missing:
        packages = ", ".join(missing)
        raise RuntimeError(
            f"CoreFinder dependencies are missing: {packages}. "
            "Install the project environment from envs/mamba_env.yaml before running FunSuite."
        )


def prepare_corefinder(reporter: PipelineReporter | None = None) -> tuple[Path, Path]:
    """Verify CoreFinder dependencies and assets before analysis.

    All downloads and configurations must occur during installation and not during initialization.
    This function verifies assets and fails if any are missing.
    """
    verify_corefinder_dependencies()
    assets = corefinder_assets_dir()
    script = assets / "source" / "main.py"
    model_dir = assets / "model" / "corefinder_model"

    if not script.is_file() or not model_dir.is_dir() or not any(model_dir.iterdir()):
        raise RuntimeError(
            f"CoreFinder source or model is missing in {assets}.\n"
            "All downloads and configurations must occur during installation and not during initialization.\n"
            "Please run 'funsuite setup' (or 'funsuite bootstrap-corefinder') during installation."
        )

    _disable_unused_esm_pooler(script)

    if reporter:
        reporter.initialization(f"Python: {sys.version.split()[0]}")
        for package in ("torch", "transformers", "huggingface-hub"):
            try:
                reporter.initialization(f"{package}: {version(package)}")
            except PackageNotFoundError:
                reporter.initialization(f"{package}: version unavailable")
        reporter.initialization(f"CoreFinder script: {script}")
        reporter.initialization(f"CoreFinder model: {model_dir}")

    return script, model_dir


def _disable_unused_esm_pooler(script: Path) -> None:
    """Patch the managed upstream source to avoid an irrelevant ESM warning.

    CoreFinder only reads ``hidden_states`` and never reads ESM's pooler output.
    The published ESM checkpoint has no pooler weights, so disabling that unused
    layer avoids Transformers initializing and warning about two random tensors.
    """
    annotation_source = script.parent / "annotate.py"
    source = annotation_source.read_text()
    if PATCHED_ESM_LOAD in source:
        return
    if UPSTREAM_ESM_LOAD not in source:
        raise RuntimeError(
            f"Unsupported BGC-Finder annotate.py layout: {annotation_source}"
        )
    annotation_source.write_text(source.replace(UPSTREAM_ESM_LOAD, PATCHED_ESM_LOAD))


@contextmanager
def _bootstrap_lock(assets_dir: Path) -> Iterator[None]:
    """Serialize bootstrap work when multiple Snakemake samples start together."""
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


def bootstrap_corefinder(
    assets_dir: str | Path | None = None, reporter: PipelineReporter | None = None
) -> tuple[Path, Path]:
    """Download the upstream source and model into FunSuite's managed assets.

    The download is idempotent. Source is stored in ``source/`` and the model in
    ``model/corefinder_model/``, matching the path expected by upstream code.
    """
    assets = (
        Path(assets_dir).expanduser().resolve()
        if assets_dir
        else corefinder_assets_dir()
    )
    source_dir = assets / "source"
    script = source_dir / "main.py"
    model_dir = assets / "model"
    model = model_dir / "corefinder_model"

    with _bootstrap_lock(assets):
        if not script.is_file():
            if source_dir.exists() and any(source_dir.iterdir()):
                raise RuntimeError(
                    f"Incomplete CoreFinder source directory: {source_dir}"
                )
            command = [
                "git",
                "clone",
                "--depth",
                "1",
                COREFINDER_REPOSITORY,
                str(source_dir),
            ]
            if reporter:
                reporter.initialization("downloading CoreFinder source")
                reporter.run_command(command, log_file=reporter.initialization_log)
            else:
                subprocess.run(command, check=True)

        if not model.is_dir() or not any(model.iterdir()):
            try:
                from huggingface_hub import disable_progress_bars, snapshot_download
            except ImportError as error:
                raise RuntimeError(
                    "CoreFinder bootstrap requires huggingface-hub. Reinstall FunSuite-BGC-NP to install it."
                ) from error
            model.mkdir(parents=True, exist_ok=True)
            if reporter:
                reporter.initialization("downloading CoreFinder model")
                disable_progress_bars()
            snapshot_download(repo_id=COREFINDER_MODEL_REPOSITORY, local_dir=str(model))
        _disable_unused_esm_pooler(script)
        if reporter:
            reporter.version(
                "CoreFinder source",
                ["git", "-C", str(source_dir), "rev-parse", "--short", "HEAD"],
            )
            reporter.initialization(f"CoreFinder model: {COREFINDER_MODEL_REPOSITORY}")

    return script, model_dir


def find_corefinder_script(script: str | Path | None = None) -> Path:
    """Locate the upstream BGC-Finder ``main.py`` entry point.

    The upstream project was formerly named CoreFinder.  Its repository is now
    BGC-Finder, but the Python package, model and command-line messages retain
    the CoreFinder name.
    """
    candidates = [script, os.environ.get("COREFINDER_SCRIPT")]
    for candidate in candidates:
        if candidate and Path(candidate).expanduser().is_file():
            return Path(candidate).expanduser().resolve()
    return bootstrap_corefinder()[0]


def find_corefinder_inputs(input_path: str | Path) -> list[Path]:
    """Return antiSMASH region GenBank files, in deterministic order."""
    path = Path(input_path).expanduser().resolve()
    if not path.exists():
        raise FileNotFoundError(f"CoreFinder input does not exist: {path}")
    if path.is_file():
        if path.suffix.lower() not in GENBANK_EXTENSIONS:
            raise ValueError(f"CoreFinder input must be a GenBank file: {path}")
        return [path]

    region_files = sorted(
        path.glob("*.region*.gbk"), key=lambda item: item.name.lower()
    )
    if region_files:
        return region_files
    genbank_files = sorted(
        (
            item
            for item in path.iterdir()
            if item.is_file() and item.suffix.lower() in GENBANK_EXTENSIONS
        ),
        key=lambda item: item.name.lower(),
    )
    if not genbank_files:
        raise FileNotFoundError(
            f"No GenBank files were found in CoreFinder input: {path}"
        )
    return genbank_files


def annotate_with_corefinder(
    input_path: str | Path,
    output_dir: str | Path = "results/corefinder",
    *,
    corefinder_script: str | Path | None = None,
    model_dir: str | Path | None = None,
    reporter: PipelineReporter | None = None,
    log_file: Path | None = None,
    tool_idx: int = 1,
    total_tools: int = 2,
    **kwargs: Any,
) -> Path:
    """Run CoreFinder annotation for every selected antiSMASH region.

    A ``manifest.tsv`` is written beside the upstream pickle outputs so workflow
    tools have a stable, inspectable completion target.
    """
    script = find_corefinder_script(corefinder_script)
    inputs = find_corefinder_inputs(input_path)
    output_path = Path(output_dir).expanduser().resolve()
    output_path.mkdir(parents=True, exist_ok=True)
    resolved_model = (
        Path(model_dir).expanduser().resolve()
        if model_dir
        else bootstrap_corefinder(reporter=reporter)[1]
    )

    display_name = "CoreFinder"
    own_tool_lifecycle = False
    if log_file is None and reporter is not None:
        log_file = reporter.start_tool(2, tool_idx, total_tools, display_name)
        own_tool_lifecycle = True

    if reporter and log_file:
        reporter.progress(
            f"Model: {resolved_model.name} | Input clusters: {len(inputs)} GenBank file(s)",
            log_file=log_file,
        )

    rows: list[tuple[str, str]] = []
    for source in inputs:
        command = [
            sys.executable,
            "-c",
            "from main import main; main()",
            "annotate",
            "-i",
            str(source),
            "-o",
            str(output_path),
            "-m",
            str(resolved_model),
            # The upstream parser incorrectly requires pipeline-only arguments
            # even for annotate mode; annotate() does not use their values.
            "-p",
            str(output_path),
            "-of",
            str(source),
            "-gf",
            str(output_path),
        ]
        environment = os.environ.copy()
        environment.setdefault("HF_HOME", str(corefinder_assets_dir() / "huggingface"))
        # PyTorch and Conda's scientific stack can load separate libomp copies on macOS.
        # Keep this compatibility setting isolated to the CoreFinder child process.
        environment.setdefault("KMP_DUPLICATE_LIB_OK", "TRUE")
        if reporter and log_file:
            reporter.run_command(
                command, log_file=log_file, cwd=script.parent, env=environment
            )
        else:
            subprocess.run(command, check=True, cwd=script.parent, env=environment)
        output_file = output_path / f"{source.name}_annotations.pkl"
        if not output_file.is_file():
            raise RuntimeError(
                f"CoreFinder completed without creating its expected output: {output_file}"
            )
        rows.append((str(source), str(output_file)))

    if reporter and log_file:
        reporter.progress(
            f"CoreFinder: annotated {len(rows)} BGC cluster(s) with deep learning embeddings",
            log_file=log_file,
        )
        if own_tool_lifecycle:
            reporter.complete_tool(
                2, tool_idx, total_tools, display_name, details=str(output_path)
            )

    manifest = output_path / "manifest.tsv"
    with manifest.open("w", newline="") as handle:
        writer = csv.writer(handle, delimiter="\t")
        writer.writerow(("input_genbank", "annotation_pickle"))
        writer.writerows(rows)
    return manifest


class CoreFinderTool(BaseTool):
    """CoreFinder / BGC-Finder BGC annotation tool."""

    name = "corefinder"
    step = 2
    step_name = "BGC Annotation"
    description = "BGC-Finder / CoreFinder: context-aware deep learning framework leveraging ESM2 and RoBERTa"

    def check_dependencies(self) -> bool:
        verify_corefinder_dependencies()
        assets = corefinder_assets_dir()
        script = assets / "source" / "main.py"
        model_dir = assets / "model" / "corefinder_model"
        if (
            not script.is_file()
            or not model_dir.is_dir()
            or not any(model_dir.iterdir())
        ):
            raise RuntimeError(
                f"CoreFinder source or model is missing in {assets}.\n"
                "All downloads and configurations must occur during installation and not during initialization.\n"
                "Please run 'funsuite setup' (or 'funsuite bootstrap-corefinder') during installation."
            )
        return True

    def bootstrap(self, reporter: PipelineReporter | None = None) -> tuple[Path, Path]:
        return bootstrap_corefinder(reporter=reporter)

    def run(
        self,
        input_path: str | Path,
        output_dir: str | Path = "results/corefinder",
        reporter: PipelineReporter | None = None,
        log_file: Path | None = None,
        tool_idx: int = 1,
        total_tools: int = 2,
        **kwargs: Any,
    ) -> Path:
        return annotate_with_corefinder(
            input_path,
            output_dir=output_dir,
            corefinder_script=kwargs.get("corefinder_script"),
            model_dir=kwargs.get("model_dir"),
            reporter=reporter,
            log_file=log_file,
            tool_idx=tool_idx,
            total_tools=total_tools,
            **kwargs,
        )


registry.register(CoreFinderTool())
