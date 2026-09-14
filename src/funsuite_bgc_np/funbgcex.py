"""FunBGCeX (Fungal Biosynthetic Gene Cluster eXtractor) orchestration."""

from __future__ import annotations

import importlib.util
import os
import shutil
import subprocess
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from .base import BaseTool, registry, resolve_tool_output_dir
from .mining import GENBANK_EXTENSIONS, resolve_genome_inputs
from .reporting import PipelineReporter

FUNBGCEX_REPOSITORY = "https://github.com/ydmatsd/funbgcex.git"

FUNBGCEX_RUNTIME_MODULES = {
    "Bio": "biopython",
    "pandas": "pandas",
    "natsort": "natsort",
    "tensorflow": "tensorflow",
}

FUNBGCEX_RUNTIME_BINARIES = [
    "diamond",
    "hmmscan",
    "hmmfetch",
    "hmmpress",
]


def funbgcex_assets_dir() -> Path:
    """Directory holding downloaded FunBGCeX source and models."""
    override = os.environ.get("FUNSUITE_FUNBGCEX_DIR")
    if override:
        return Path(override).expanduser().resolve()
    return Path(__file__).resolve().parents[2] / "third_party" / "funbgcex"


def find_funbgcex_executable(explicit_path: str | Path | None = None) -> list[str]:
    """Locate the funbgcex command or Python entrypoint with PyArrow conflict protection.

    Search order:
    1. Explicit path parameter or FUNSUITE_FUNBGCEX_SCRIPT env var.
    2. Python module execution: uses an inline python launcher with a PyArrow guard.
       NOTE: Pandas 2.0+ imports the native pyarrow C extension (pyarrow.lib) when installed,
       which links against Conda-Forge's dynamic libprotobuf.dylib. When TensorFlow subsequently
       initializes its C++ runtime with internal static protobuf symbols on macOS arm64,
       the duplicate symbol collision causes an immediate SIGSEGV (signal 11).
       Masking pyarrow in sys.modules prior to importing funbgcex completely prevents this crash.
    3. 'main.py' in third_party/funbgcex/source/funbgcex/main.py.
    4. 'funbgcex' binary on PATH (fallback).
    """
    if explicit_path:
        path = Path(explicit_path).expanduser().resolve()
        if not path.exists():
            raise FileNotFoundError(f"FunBGCeX script does not exist: {path}")
        if path.suffix == ".py":
            return [sys.executable, str(path)]
        return [str(path)]

    env_path = os.environ.get("FUNSUITE_FUNBGCEX_SCRIPT")
    if env_path:
        path = Path(env_path).expanduser().resolve()
        if not path.exists():
            raise FileNotFoundError(f"FUNSUITE_FUNBGCEX_SCRIPT does not exist: {path}")
        if path.suffix == ".py":
            return [sys.executable, str(path)]
        return [str(path)]

    # 2. Check if funbgcex is an importable python package.
    # We launch via Python with sys.modules['pyarrow'] = None to prevent
    # macOS Apple Silicon C++ Protobuf duplicate symbol collisions between pyarrow and tensorflow,
    # and configure pandas to maintain object dtype for strings (avoiding Pandas 3.0 StringDtype crashes).
    launcher_preamble = (
        "import sys\n"
        "sys.modules['pyarrow'] = None\n"
        "sys.modules['pyarrow.lib'] = None\n"
        "import pandas as pd\n"
        "if hasattr(pd.options, 'future') and hasattr(pd.options.future, 'infer_string'):\n"
        "    pd.options.future.infer_string = False\n"
        "try:\n"
        "    import funbgcex.BGfinder as bgf\n"
        "    _orig_repeat = bgf.RepeatSeqFinder\n"
        "    bgf.RepeatSeqFinder = lambda *a, **k: (lambda r: (r[0], str(r[1]) if r[1] is not None else r[1]))(_orig_repeat(*a, **k))\n"
        "except Exception:\n"
        "    pass\n"
    )

    if importlib.util.find_spec("funbgcex") is not None:
        return [
            sys.executable,
            "-c",
            f"{launcher_preamble}from funbgcex.main import main\nsys.exit(main())",
        ]

    # 3. Check third_party source clone
    managed_main = funbgcex_assets_dir() / "source" / "funbgcex" / "main.py"
    if managed_main.is_file():
        source_root = managed_main.parents[1]
        return [
            sys.executable,
            "-c",
            (
                f"import sys; sys.path.insert(0, {str(source_root)!r})\n"
                f"{launcher_preamble}from funbgcex.main import main\nsys.exit(main())"
            ),
        ]

    # 4. Check PATH binary fallback
    binary = shutil.which("funbgcex")
    if binary:
        return [binary]

    raise FileNotFoundError(
        "Could not locate FunBGCeX executable or entrypoint.\n"
        "All tools must be downloaded and configured during installation.\n"
        "Run 'funsuite bootstrap-funbgcex' or 'funsuite setup' during installation."
    )


def check_funbgcex_assets(assets_dir: Path | None = None) -> bool:
    """Check whether FunBGCeX package or source assets are present on disk."""
    # Check if installed package contains data
    try:
        import funbgcex

        pkg_dir = Path(funbgcex.__file__).parent
        data_dir = pkg_dir / "data"
        if data_dir.is_dir():
            diamond_db = data_dir / "DIAMOND" / "fungal_SM_proteins.dmnd"
            hmm_file = data_dir / "hmm" / "fungalSM" / "fungalSM.hmm"
            if diamond_db.is_file() and hmm_file.is_file():
                return True
    except (ImportError, OSError, AttributeError):
        pass

    # Check third_party clone
    assets = assets_dir or funbgcex_assets_dir()
    source_dir = assets / "source"
    main_py = source_dir / "funbgcex" / "main.py"
    diamond_db = (
        source_dir / "funbgcex" / "data" / "DIAMOND" / "fungal_SM_proteins.dmnd"
    )
    hmm_file = source_dir / "funbgcex" / "data" / "hmm" / "fungalSM" / "fungalSM.hmm"
    return main_py.is_file() and diamond_db.is_file() and hmm_file.is_file()


def verify_funbgcex_dependencies() -> list[str]:
    """Verify that all required binaries and Python packages for FunBGCeX are present."""
    missing: list[str] = []

    # Check required binaries
    for binary in FUNBGCEX_RUNTIME_BINARIES:
        if not shutil.which(binary):
            missing.append(
                f"Binary '{binary}' not found on PATH (install via conda: conda install -c bioconda {binary})"
            )

    # Check Python modules
    for mod, pkg in FUNBGCEX_RUNTIME_MODULES.items():
        if importlib.util.find_spec(mod) is None:
            missing.append(
                f"Python package '{pkg}' is missing (install via pip: pip install {pkg})"
            )

    # Check funbgcex package or executable
    funbgcex_installed = importlib.util.find_spec("funbgcex") is not None
    funbgcex_bin = shutil.which("funbgcex") is not None
    managed_source = (
        funbgcex_assets_dir() / "source" / "funbgcex" / "main.py"
    ).is_file()
    if not (funbgcex_installed or funbgcex_bin or managed_source):
        missing.append(
            "FunBGCeX package or source not found. Run 'funsuite setup' or 'pip install funbgcex'"
        )

    if not check_funbgcex_assets():
        missing.append(
            "FunBGCeX database assets missing. Run 'funsuite setup' or 'funsuite bootstrap-funbgcex'"
        )

    return missing


def bootstrap_funbgcex(
    assets_dir: Path | None = None,
    reporter: PipelineReporter | None = None,
    clone_repo: bool = True,
    install_package: bool = True,
) -> Path:
    """Clone FunBGCeX source repository and configure dependencies during installation.

    Mandatory Rule:
    All downloads and configurations must occur during installation and NOT during initialization.
    """
    target = assets_dir or funbgcex_assets_dir()
    source_dir = target / "source"

    if reporter:
        reporter.initialization(f"Bootstrapping FunBGCeX into: {target}")

    if clone_repo and not (source_dir / "funbgcex" / "main.py").is_file():
        if reporter:
            reporter.initialization(
                f"Cloning FunBGCeX repository: {FUNBGCEX_REPOSITORY}"
            )
        else:
            print(f"  ➜ Cloning FunBGCeX repository into {source_dir}...")
        source_dir.parent.mkdir(parents=True, exist_ok=True)
        if source_dir.exists():
            shutil.rmtree(source_dir)
        subprocess.run(
            ["git", "clone", "--depth", "1", FUNBGCEX_REPOSITORY, str(source_dir)],
            check=True,
        )

    if install_package and importlib.util.find_spec("funbgcex") is None:
        if reporter:
            reporter.initialization("Installing funbgcex package via pip")
        else:
            print("  ➜ Installing funbgcex package via pip...")
        try:
            subprocess.run(
                [sys.executable, "-m", "pip", "install", "--no-deps", "funbgcex"],
                check=True,
            )
        except subprocess.CalledProcessError:
            if (source_dir / "setup.py").is_file() or (
                source_dir / "setup.cfg"
            ).is_file():
                subprocess.run(
                    [
                        sys.executable,
                        "-m",
                        "pip",
                        "install",
                        "--no-deps",
                        "-e",
                        str(source_dir),
                    ],
                    check=True,
                )

    _patch_funbgcex_pandas_compatibility(target)
    return target


def _patch_funbgcex_pandas_compatibility(target_dir: Path | None = None) -> None:
    """Ensure FunBGCeX BGfinder.py safely casts repeat_count to string for Pandas 3.0+ compatibility."""
    candidates: list[Path] = []
    if target_dir:
        candidates.append(target_dir / "funbgcex" / "BGfinder.py")
        candidates.append(target_dir / "source" / "funbgcex" / "BGfinder.py")
    spec = importlib.util.find_spec("funbgcex")
    if spec and spec.origin:
        candidates.append(Path(spec.origin).parent / "BGfinder.py")

    target_code = 'df.loc[df["locus_tag"] == locus_tag_list[i], "repeat_count"] = count'
    replacement_code = 'df.loc[df["locus_tag"] == locus_tag_list[i], "repeat_count"] = str(count)'

    for path in candidates:
        if path.is_file():
            try:
                content = path.read_text(encoding="utf-8")
                if target_code in content:
                    path.write_text(content.replace(target_code, replacement_code), encoding="utf-8")
            except OSError:
                pass


def prepare_funbgcex(
    reporter: PipelineReporter | None = None,
    explicit_path: str | Path | None = None,
) -> list[str]:
    """Verify FunBGCeX before execution (NO downloads during initialization)."""
    missing = verify_funbgcex_dependencies()
    if missing:
        errors = "\n  - ".join(missing)
        raise RuntimeError(
            f"FunBGCeX dependencies or assets are missing:\n  - {errors}\n\n"
            "Rule: All downloads and configurations must occur during installation and NOT during initialization.\n"
            "Please run 'funsuite setup' or 'funsuite bootstrap-funbgcex' during installation."
        )

    cmd = find_funbgcex_executable(explicit_path=explicit_path)
    if reporter:
        reporter.initialization(f"FunBGCeX entrypoint: {' '.join(cmd)}")
    return cmd


def is_funbgcex_complete(output_dir: Path) -> bool:
    """Check if FunBGCeX output directory contains complete results."""
    if not output_dir.is_dir():
        return False
    # Check for allBGCs.csv (written on completion) or all_clusters directory
    summary_csv = output_dir / "allBGCs.csv"
    clusters_dir = output_dir / "all_clusters"
    return summary_csv.is_file() or (
        clusters_dir.is_dir() and any(clusters_dir.iterdir())
    )


@contextmanager
def stage_genbank_inputs(genome_folder: Path, stage_dir: Path) -> Iterator[Path]:
    """Stage only the resolved GenBank file in an isolated directory.

    FunBGCeX scans all files in the input directory with BioPython GenBank parser.
    Non-GenBank files (.fna, .gff, .DS_Store) cause crashes. Staging isolates the GenBank file.
    """
    stage_dir.mkdir(parents=True, exist_ok=True)
    try:
        resolved = resolve_genome_inputs(genome_folder)
        genome_file = resolved.genome
        if genome_file.suffix.lower() not in GENBANK_EXTENSIONS:
            raise ValueError(
                f"FunBGCeX requires an annotated GenBank file (.gbff, .gbk, or .genbank) with CDS features, "
                f"but resolved: {genome_file.name}. "
                "Provide an annotated GenBank file in the genome directory to use FunBGCeX."
            )

        staged_file = stage_dir / genome_file.name
        if not staged_file.exists():
            try:
                staged_file.symlink_to(genome_file.resolve())
            except OSError:
                shutil.copy2(genome_file, staged_file)

        yield stage_dir
    finally:
        shutil.rmtree(stage_dir, ignore_errors=True)


def run_funbgcex(
    genome_folder: str | Path,
    output_dir: str | Path = "results",
    funbgcex_script: str | Path | None = None,
    mode: str = "all",
    fasta: str | Path | None = None,
    pfam: str | None = None,
    gap: int = 2500,
    bgc_gap: int = 15000,
    min_length: int = 200,
    num_checked: int = 20,
    min_identity: int = 50,
    additional_genes: int = 0,
    no_core: bool = False,
    no_usty: bool = False,
    no_kexb: bool = False,
    workers: int = 1,
    csv: bool = True,
    reporter: PipelineReporter | None = None,
    auto_download: bool = False,
    log_file: Path | None = None,
    tool_idx: int = 1,
    total_tools: int = 1,
    **kwargs: Any,
) -> Path:
    """Run FunBGCeX on a genome input directory.

    FunBGCeX extracts fungal secondary metabolite BGCs by searching for core enzymes
    and cluster-correlated genes using profile HMMs and DIAMOND alignments against the
    manually curated FunBGCs database.
    """
    genome_path = Path(genome_folder).expanduser().resolve()
    sample_out = resolve_tool_output_dir(genome_path, output_dir, "funbgcex")
    sample_name = sample_out.parent.name
    display_name = f"FunBGCeX ({sample_name})"

    own_tool_lifecycle = False
    if log_file is None and reporter is not None:
        log_file = reporter.start_tool(1, tool_idx, total_tools, display_name)
        own_tool_lifecycle = True

    if is_funbgcex_complete(sample_out):
        if reporter and log_file:
            reporter.progress(
                f"Reused completed FunBGCeX output: {sample_out}",
                log_file=log_file,
            )
            if own_tool_lifecycle:
                reporter.complete_tool(
                    1,
                    tool_idx,
                    total_tools,
                    display_name,
                    details=str(sample_out),
                )
        return sample_out

    # Pre-flight check: verification only (silent at runtime)
    cmd_base = prepare_funbgcex(reporter=None, explicit_path=funbgcex_script)

    sample_out.mkdir(parents=True, exist_ok=True)
    staging_dir = sample_out / "_staged_gbk"

    with stage_genbank_inputs(genome_path, staging_dir) as clean_input_dir:
        command = [
            *cmd_base,
            str(clean_input_dir),
            str(sample_out),
            "-m",
            str(mode),
            "-g",
            str(gap),
            "-bg",
            str(bgc_gap),
            "-ml",
            str(min_length),
            "-n",
            str(num_checked),
            "-mi",
            str(min_identity),
            "-ag",
            str(additional_genes),
            "-w",
            str(workers),
        ]

        if fasta:
            command.extend(["-f", str(Path(fasta).resolve())])
        if pfam:
            command.extend(["-p", str(pfam)])
        if no_core:
            command.append("--no_core")
        if no_usty:
            command.append("--no_usty")
        if no_kexb:
            command.append("--no_kexb")
        if csv:
            command.append("--csv")

        cmd_log = log_file or (sample_out / f"{sample_name}.log")
        if reporter and log_file:
            reporter.progress(
                f"Mode: {mode} | Staged input: {clean_input_dir.name}",
                log_file=log_file,
            )
            reporter.run_command(command, log_file=cmd_log, cwd=sample_out)
        else:
            with cmd_log.open("w", encoding="utf-8") as fh:
                subprocess.run(
                    command,
                    stdout=fh,
                    stderr=subprocess.STDOUT,
                    check=True,
                    cwd=sample_out,
                )

    bgc_count = 0
    csv_file = sample_out / "allBGCs.csv"
    if csv_file.is_file():
        try:
            with open(csv_file, encoding="utf-8") as fh:
                bgc_count = max(0, sum(1 for line in fh if line.strip()) - 1)
        except OSError:
            bgc_count = 0

    if reporter and log_file:
        reporter.progress(
            f"FunBGCeX: identified {bgc_count} BGC cluster(s)",
            log_file=log_file,
        )
        if own_tool_lifecycle:
            reporter.complete_tool(
                1,
                tool_idx,
                total_tools,
                display_name,
                details=str(sample_out),
            )

    return sample_out


class FunBGCeXTool(BaseTool):
    """Step 1 tool wrapper for FunBGCeX."""

    name = "funbgcex"
    step = 1
    step_name = "BGC Identification"
    description = (
        "Fungal BGC identification using profile HMMs and the curated FunBGCs database"
    )

    def check_dependencies(self) -> bool:
        missing = verify_funbgcex_dependencies()
        if missing:
            raise RuntimeError(
                "FunBGCeX dependencies or assets are missing:\n  - "
                + "\n  - ".join(missing)
            )
        return True

    def bootstrap(self, reporter: PipelineReporter | None = None) -> Any:
        return bootstrap_funbgcex(reporter=reporter)

    def prepare(self, reporter: PipelineReporter | None = None) -> None:
        prepare_funbgcex(reporter=reporter)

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
        return run_funbgcex(
            genome_folder=input_path,
            output_dir=output_dir,
            reporter=reporter,
            log_file=log_file,
            tool_idx=tool_idx,
            total_tools=total_tools,
            **kwargs,
        )

    def is_complete(self, result_dir: str | Path) -> bool:
        return is_funbgcex_complete(Path(result_dir))


# Register FunBGCeX with global registry
registry.register(FunBGCeXTool())
