"""CoreFinder/BGC-Finder annotation orchestration."""

from __future__ import annotations

import csv
import importlib.util
import json
import os
import pickle
import shutil
import subprocess
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
from typing import Any

from .base import BaseTool, extract_sample_name, registry, resolve_tool_output_dir
from .reporting import PipelineReporter

# BGC-Finder accepts GenBank suffixes (.gb, .gbk), with staging support for .gbff and .genbank.
GENBANK_EXTENSIONS = (".gb", ".gbk", ".gbff", ".genbank")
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
            "Create workflow/envs/corefinder.yaml (conda env 'funsuite-corefinder') and run "
            "CoreFinder inside it; the root environment.yml does not carry transformers."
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
                from huggingface_hub import snapshot_download
                try:
                    from huggingface_hub import disable_progress_bars
                except ImportError:
                    try:
                        from huggingface_hub.utils import disable_progress_bars
                    except ImportError:
                        def disable_progress_bars() -> None:
                            pass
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


def find_corefinder_inputs(
    input_path: str | Path,
    antismash_dir: str | Path | None = None,
) -> list[Path]:
    """Return antiSMASH region GenBank files or genome GenBank files, in deterministic order."""
    path = Path(input_path).expanduser().resolve()
    if not path.exists():
        raise FileNotFoundError(f"CoreFinder input does not exist: {path}")
    if path.is_file():
        if path.suffix.lower() not in GENBANK_EXTENSIONS:
            raise ValueError(f"CoreFinder input must be a GenBank file: {path}")
        return [path]

    # 1. Direct cluster or region GenBank files in input_path
    region_or_clusters = sorted(
        (
            item
            for item in path.iterdir()
            if item.is_file()
            and item.suffix.lower() in GENBANK_EXTENSIONS
            and (
                ".region" in item.name.lower()
                or "_bgc" in item.name.lower()
                or "cluster" in item.name.lower()
                or "cluster" in path.name.lower()
                or "consolidated" in path.name.lower()
            )
        ),
        key=lambda item: item.name.lower(),
    )
    if region_or_clusters:
        return region_or_clusters

    # 2. Check if antiSMASH outputs exist for this sample (e.g. from preceding antiSMASH step)
    sample_name = extract_sample_name(path)
    candidates: list[Path] = []
    if antismash_dir:
        candidates.append(Path(antismash_dir).expanduser().resolve())
        candidates.append(
            Path(antismash_dir).expanduser().resolve() / sample_name
        )
    candidates.extend([
        # Sample-centric structure: results/<sample>/antismash
        path.parent / "results" / sample_name / "antismash",
        Path.cwd() / "results" / sample_name / "antismash",
        Path("results") / sample_name / "antismash",
        # Legacy tool-centric structure: results/antismash/<sample>
        path.parent / "results" / "antismash" / sample_name,
        Path.cwd() / "results" / "antismash" / sample_name,
        Path("results/antismash") / sample_name,
    ])
    for cand in candidates:
        if cand.is_dir():
            cand_regions = sorted(
                cand.glob("*.region*.gbk"), key=lambda item: item.name.lower()
            )
            if cand_regions:
                return cand_regions

    # 3. Direct GenBank files in input directory (fallback for whole-genome GenBank)
    direct_genbanks = sorted(
        (
            item
            for item in path.iterdir()
            if item.is_file() and item.suffix.lower() in GENBANK_EXTENSIONS
        ),
        key=lambda item: item.name.lower(),
    )
    if direct_genbanks:
        return direct_genbanks

    raise FileNotFoundError(
        f"No GenBank files or antiSMASH regions were found in CoreFinder input: {path}"
    )


def is_corefinder_complete(output_path: Path, sample_name: str | None = None) -> bool:
    """Check whether CoreFinder completed and produced manifest and summary outputs."""
    out = Path(output_path)
    if not out.is_dir():
        return False
    if not (out / "manifest.tsv").is_file():
        return False
    if sample_name:
        return (out / f"{sample_name}_corefinder_summary.tsv").is_file()
    return len(list(out.glob("*_corefinder_summary.tsv"))) > 0


def annotate_with_corefinder(
    input_path: str | Path,
    output_dir: str | Path = "results",
    corefinder_script: str | Path | None = None,
    model_dir: str | Path | None = None,
    reporter: PipelineReporter | None = None,
    log_file: Path | None = None,
    tool_idx: int = 1,
    total_tools: int = 1,
    **kwargs: Any,
) -> Path:
    """Run CoreFinder annotation for every selected antiSMASH region or genome GenBank.

    Generates manifest.tsv, <sample>_corefinder_summary.tsv, and
    <sample>_corefinder_summary.json alongside upstream pickle outputs.
    """
    output_path = resolve_tool_output_dir(
        input_path, output_dir, "corefinder", sample_name=kwargs.get("sample_name")
    )
    input_p = Path(input_path).expanduser().resolve()
    sample_name = extract_sample_name(input_p)
    display_name = f"CoreFinder ({sample_name})" if sample_name else "CoreFinder"

    own_tool_lifecycle = False
    if log_file is None and reporter is not None:
        log_file = reporter.start_tool(1, tool_idx, total_tools, display_name)
        own_tool_lifecycle = True

    if is_corefinder_complete(output_path, sample_name):
        if reporter and log_file:
            reporter.progress(
                f"Reused completed CoreFinder output: {output_path}",
                log_file=log_file,
            )
            if own_tool_lifecycle:
                reporter.complete_tool(
                    1,
                    tool_idx,
                    total_tools,
                    display_name,
                    details=str(output_path),
                )
        return output_path / "manifest.tsv"

    script = find_corefinder_script(corefinder_script)
    antismash_candidate = output_path.parent / "antismash"
    inputs = find_corefinder_inputs(
        input_path,
        antismash_dir=kwargs.get("antismash_dir", antismash_candidate),
    )
    output_path.mkdir(parents=True, exist_ok=True)
    resolved_model = (
        Path(model_dir).expanduser().resolve()
        if model_dir
        else bootstrap_corefinder(reporter=reporter)[1]
    )

    if reporter and log_file:
        reporter.progress(
            f"Model: {resolved_model.name} | Input clusters: {len(inputs)} GenBank file(s)",
            log_file=log_file,
        )

    rows: list[tuple[str, str]] = []
    staged_dir = output_path / ".staged_inputs"
    for source in inputs:
        target_source = source
        # Upstream BGC-Finder annotate.py only recognizes .gb/.gbk; stage if other GenBank format
        if source.suffix.lower() not in (".gb", ".gbk"):
            staged_dir.mkdir(parents=True, exist_ok=True)
            target_source = staged_dir / f"{source.stem}.gbk"
            if not target_source.exists():
                try:
                    target_source.symlink_to(source)
                except OSError:
                    shutil.copyfile(source, target_source)

        command = [
            sys.executable,
            "-c",
            "from main import main; main()",
            "annotate",
            "-i",
            str(target_source),
            "-o",
            str(output_path),
            "-m",
            str(resolved_model),
            # Upstream parser requires these pipeline arguments even in annotate mode
            "-p",
            str(output_path),
            "-of",
            str(target_source),
            "-gf",
            str(output_path),
        ]
        environment = os.environ.copy()
        environment.setdefault("HF_HOME", str(corefinder_assets_dir() / "huggingface"))
        environment.setdefault("KMP_DUPLICATE_LIB_OK", "TRUE")
        if reporter and log_file:
            reporter.run_command(
                command, log_file=log_file, cwd=script.parent, env=environment
            )
        else:
            subprocess.run(command, check=True, cwd=script.parent, env=environment)

        output_file = output_path / f"{target_source.name}_annotations.pkl"
        if not output_file.is_file():
            raise RuntimeError(
                f"CoreFinder completed without creating its expected output: {output_file}"
            )
        rows.append((str(source), str(output_file)))

    # Export standardized TSV and JSON summaries for downstream aggregation
    summary_tsv = output_path / f"{sample_name}_corefinder_summary.tsv"
    summary_json = output_path / f"{sample_name}_corefinder_summary.json"
    tsv_rows: list[list[str]] = []
    json_data: dict[str, Any] = {
        "sample": sample_name,
        "regions": {},
    }

    total_core = 0
    total_tailoring = 0
    for source_path_str, pkl_path_str in rows:
        pkl_path = Path(pkl_path_str)
        preds: dict[str, Any] = {}
        if pkl_path.is_file() and pkl_path.stat().st_size > 0:
            try:
                with pkl_path.open("rb") as handle:
                    preds = pickle.load(handle)
            except (
                pickle.UnpicklingError,
                EOFError,
                AttributeError,
                ValueError,
                OSError,
            ):
                preds = {}

        region_name = Path(source_path_str).stem.replace(".region", "_region")
        product = str(preds.get("product", "Unknown"))
        gene_functions = preds.get("gene_function", [])
        gene_names = preds.get("gene_name", [])

        region_entry: dict[str, Any] = {
            "source_genbank": source_path_str,
            "product": product,
            "core_genes": [],
            "tailoring_genes": [],
            "regulatory_genes": [],
            "transport_genes": [],
            "other_genes": [],
            "genes": [],
        }

        for idx, locus_tag in enumerate(gene_names):
            func = str(gene_functions[idx]) if idx < len(gene_functions) else "unknown"
            is_core = func.lower() == "biosynthetic"
            is_tailoring = func.lower() == "biosynthetic-additional"
            if is_core:
                region_entry["core_genes"].append(locus_tag)
                total_core += 1
            elif is_tailoring:
                region_entry["tailoring_genes"].append(locus_tag)
                total_tailoring += 1
            elif func.lower() == "regulatory":
                region_entry["regulatory_genes"].append(locus_tag)
            elif func.lower() == "transport":
                region_entry["transport_genes"].append(locus_tag)
            else:
                region_entry["other_genes"].append(locus_tag)

            gene_info = {
                "locus_tag": locus_tag,
                "gene_function": func,
                "is_core": is_core,
                "is_tailoring": is_tailoring,
            }
            region_entry["genes"].append(gene_info)
            tsv_rows.append([
                sample_name,
                region_name,
                product,
                locus_tag,
                func,
                str(is_core),
                str(is_tailoring),
            ])

        json_data["regions"][region_name] = region_entry

    with summary_tsv.open("w", newline="") as handle:
        writer = csv.writer(handle, delimiter="\t")
        writer.writerow([
            "sample",
            "region",
            "product",
            "locus_tag",
            "gene_function",
            "is_core",
            "is_tailoring",
        ])
        writer.writerows(tsv_rows)

    with summary_json.open("w") as handle:
        json.dump(json_data, handle, indent=2)

    if reporter and log_file:
        reporter.progress(
            f"CoreFinder: annotated {len(rows)} BGC cluster(s) "
            f"({total_core} core enzyme(s), {total_tailoring} tailoring enzyme(s))",
            log_file=log_file,
        )
        if own_tool_lifecycle:
            reporter.complete_tool(
                1, tool_idx, total_tools, display_name, details=str(output_path)
            )

    manifest = output_path / "manifest.tsv"
    with manifest.open("w", newline="") as handle:
        writer = csv.writer(handle, delimiter="\t")
        writer.writerow(("input_genbank", "annotation_pickle"))
        writer.writerows(rows)
    return manifest


class CoreFinderTool(BaseTool):
    """CoreFinder / BGC-Finder BGC identification and annotation tool."""

    name = "corefinder"
    step = 1
    step_name = "BGC Identification"
    description = (
        "BGC-Finder / CoreFinder: context-aware deep learning framework leveraging ESM2 and RoBERTa "
        "for core biosynthetic and tailoring gene identification and BGC product typing"
    )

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

    def prepare(self, reporter: PipelineReporter | None = None) -> None:
        prepare_corefinder(reporter=reporter)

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
        kwargs_copy = dict(kwargs)
        corefinder_script = kwargs_copy.pop("corefinder_script", None)
        model_dir = kwargs_copy.pop("model_dir", None)

        manifest = annotate_with_corefinder(
            input_path,
            output_dir=output_dir,
            corefinder_script=corefinder_script,
            model_dir=model_dir,
            reporter=reporter,
            log_file=log_file,
            tool_idx=tool_idx,
            total_tools=total_tools,
            **kwargs_copy,
        )
        return manifest.parent

    def is_complete(self, result_dir: str | Path) -> bool:
        return is_corefinder_complete(Path(result_dir))


registry.register(CoreFinderTool())

