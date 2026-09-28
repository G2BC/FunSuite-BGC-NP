"""FunBGCeX (Fungal Biosynthetic Gene Cluster eXtractor) orchestration.

Runs only the pinned ``funbgcex`` release (:data:`FUNBGCEX_VERSION`) that
``workflow/envs/funbgcex.post-deploy.sh`` installs, hash-checked and with its declared
requirements resolved against ``workflow/envs/funbgcex.yaml``. The wheel ships its DIAMOND
databases, HMMs and signal-peptide model in ``funbgcex/data``, so installation downloads
nothing else and no source clone is made (T74). The run path downloads, patches and rewrites
nothing: its only runtime guards live in ``funbgcex_launcher``.
"""

from __future__ import annotations

import importlib.metadata
import importlib.util
import json
import os
import shutil
import subprocess
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from .base import BaseTool, registry, resolve_tool_output_dir
from .consolidation.parsers.funbgcex import FUNBGCEX_MANIFEST_NAME, FUNBGCEX_TOOL
from .mining import GENBANK_EXTENSIONS, resolve_genome_inputs
from .reporting import PipelineReporter

#: The only FunBGCeX release the wrapper runs (pinned in funbgcex.post-deploy.sh).
FUNBGCEX_VERSION = "1.0.1"
FUNBGCEX_LAUNCHER_MODULE = "funsuite_bgc_np.funbgcex_launcher"
#: Directory, inside the output directory, holding the one staged GenBank file (the input
#: directory upstream scans); upstream names its main log after it (``_staged_gbk.log``).
FUNBGCEX_STAGE_DIR = "_staged_gbk"
#: What a run leaves in the output directory: upstream 1.0.1's ``BGCeXtractorMain`` and
#: ``HTMLgenerator`` (``temp/``, ``results/<stem>_results/``, ``all_clusters/``, ``data/``,
#: ``allBGCs.html``, ``allBGCs.csv``, the main log) plus this wrapper's staging directory and
#: manifest. Upstream merges every ``**/BGCs.csv`` below the output directory into
#: ``allBGCs.csv`` and appends rows to an existing ``allBGCs.html``, so an interrupted run's
#: entries are removed before a rerun (T74).
FUNBGCEX_RUN_ENTRIES = (
    "allBGCs.csv",
    "allBGCs.html",
    "all_clusters",
    "data",
    "results",
    "temp",
    FUNBGCEX_STAGE_DIR,
    f"{FUNBGCEX_STAGE_DIR}.log",
    FUNBGCEX_MANIFEST_NAME,
)
#: Databases the pinned wheel ships under ``funbgcex/data`` and the run modes read.
FUNBGCEX_DATA_FILES = (
    "proteins.csv",
    "signal_peptide_model.keras",
    "DIAMOND/fungal_SM_proteins.dmnd",
    "DIAMOND/AspfumDB.dmnd",
    "DIAMOND/HumanDB.dmnd",
    "hmm/core/core.hmm",
    "hmm/fungalSM/fungalSM.hmm",
)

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


def find_funbgcex_executable(explicit_path: str | Path | None = None) -> list[str]:
    """Locate the FunBGCeX entrypoint.

    Search order:
    1. Explicit path parameter or FUNSUITE_FUNBGCEX_SCRIPT env var: a user-supplied script
       whose version is not verified, so its output is labelled ``upstream:funbgcex@unknown``.
    2. The installed ``funbgcex`` package, run through ``funsuite_bgc_np.funbgcex_launcher``
       (runtime guards only, see that module). There is no other fallback: no source
       clone is made or run (T74).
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

    if importlib.util.find_spec("funbgcex") is not None:
        return [sys.executable, "-m", FUNBGCEX_LAUNCHER_MODULE]

    raise FileNotFoundError(
        "Could not locate FunBGCeX executable: the funbgcex package is not installed.\n"
        "It is installed only when workflow/envs/funbgcex.yaml is created "
        "(funbgcex.post-deploy.sh); run inside conda env 'funsuite-funbgcex'."
    )


def installed_funbgcex_version() -> str | None:
    """Version of the installed ``funbgcex`` distribution, or ``None`` when it is absent."""
    try:
        return importlib.metadata.version("funbgcex")
    except importlib.metadata.PackageNotFoundError:
        return None


def funbgcex_package_problem() -> str | None:
    """Why the pinned FunBGCeX package cannot run here, or ``None`` when it can."""
    version = installed_funbgcex_version()
    if version is None:
        return (
            f"FunBGCeX package (funbgcex=={FUNBGCEX_VERSION}) is not installed. It is installed "
            "only when workflow/envs/funbgcex.yaml is created (funbgcex.post-deploy.sh); run "
            "inside conda env 'funsuite-funbgcex'."
        )
    if version != FUNBGCEX_VERSION:
        return (
            f"FunBGCeX {version} is installed, but the wrapper runs only the pinned "
            f"funbgcex=={FUNBGCEX_VERSION}. Recreate workflow/envs/funbgcex.yaml and run "
            "workflow/envs/funbgcex.post-deploy.sh."
        )
    unmet = unmet_funbgcex_requirements()
    if unmet:
        return (
            f"funbgcex=={FUNBGCEX_VERSION} is installed, but requirements it declares are not "
            f"met here: {'; '.join(unmet)}. It runs only in workflow/envs/funbgcex.yaml "
            "(conda env 'funsuite-funbgcex')."
        )
    return None


def unmet_funbgcex_requirements() -> list[str]:
    """Requirements of the installed ``funbgcex`` that this environment does not satisfy.

    The run-time counterpart of the ``pip check`` in funbgcex.post-deploy.sh. ``packaging``
    is present wherever funbgcex is properly installed (tensorflow requires it).
    """
    try:
        from packaging.requirements import Requirement
    except ImportError:
        return ["packaging (needed to check the requirements; tensorflow installs it)"]

    unmet: list[str] = []
    for spec in importlib.metadata.requires("funbgcex") or []:
        requirement = Requirement(spec)
        if requirement.marker is not None and not requirement.marker.evaluate({"extra": ""}):
            continue
        try:
            installed = importlib.metadata.version(requirement.name)
        except importlib.metadata.PackageNotFoundError:
            unmet.append(f"{spec} (not installed)")
            continue
        if not requirement.specifier.contains(installed, prereleases=True):
            unmet.append(f"{spec} (installed {installed})")
    return unmet


def check_funbgcex_assets() -> bool:
    """True when the installed ``funbgcex`` package carries every file of ``FUNBGCEX_DATA_FILES``."""
    spec = importlib.util.find_spec("funbgcex")
    if spec is None or not spec.origin:
        return False
    data_dir = Path(spec.origin).parent / "data"
    return all((data_dir / relative).is_file() for relative in FUNBGCEX_DATA_FILES)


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
                f"Python package '{pkg}' is missing (workflow/envs/funbgcex.yaml installs it "
                "when that environment is created)"
            )

    # The pinned package, and the databases its wheel ships
    package_problem = funbgcex_package_problem()
    if package_problem:
        missing.append(package_problem)
    elif not check_funbgcex_assets():
        missing.append(
            f"FunBGCeX package data incomplete (funbgcex/data lacks one of "
            f"{', '.join(FUNBGCEX_DATA_FILES)}). Recreate workflow/envs/funbgcex.yaml."
        )

    return missing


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
            "Please run 'funsuite setup --tools funbgcex' during installation: it creates "
            "workflow/envs/funbgcex.yaml (conda env 'funsuite-funbgcex'), then run FunBGCeX "
            "inside that environment."
        )

    cmd = find_funbgcex_executable(explicit_path=explicit_path)
    if reporter:
        reporter.initialization(f"FunBGCeX entrypoint: {' '.join(cmd)}")
    return cmd


def is_funbgcex_complete(output_dir: Path) -> bool:
    """True when FunBGCeX wrote its final ``allBGCs.csv``.

    Upstream writes ``allBGCs.csv`` once, after every genome is processed (a header-only
    file when no BGC was found). ``all_clusters/`` fills up earlier, so it never proves
    completion.
    """
    summary_csv = output_dir / "allBGCs.csv"
    return summary_csv.is_file() and summary_csv.stat().st_size > 0


def clear_incomplete_funbgcex_run(output_dir: Path) -> None:
    """Remove what an interrupted run left (:data:`FUNBGCEX_RUN_ENTRIES`), and nothing else.

    Otherwise upstream would merge the stale per-genome ``results/<stem>_results/BGCs.csv``
    of an earlier input into the new ``allBGCs.csv``.
    """
    for name in FUNBGCEX_RUN_ENTRIES:
        entry = output_dir / name
        if entry.is_dir() and not entry.is_symlink():
            shutil.rmtree(entry)
        else:
            entry.unlink(missing_ok=True)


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

    Upstream always runs with ``-w 1`` (T74). ``-w`` is "Number of concurrently analyzed
    genomes" and only one GenBank file is staged, so more workers gain nothing; and upstream
    1.0.1 hands ``-w > 1`` to ``ProcessPoolExecutor.map`` without reading its results, so a
    genome whose analysis raises is dropped silently and the header-only ``allBGCs.csv``
    written afterwards reads as "no BGC found" (``-w < 1`` analyses nothing at all). With one
    worker the exception propagates and the run fails.
    """
    genome_path = Path(genome_folder).expanduser().resolve()
    sample_out = resolve_tool_output_dir(
        genome_path, output_dir, "funbgcex", sample_name=kwargs.get("sample_name")
    )
    sample_name = sample_out.parent.name
    display_name = f"FunBGCeX ({sample_name})"

    own_tool_lifecycle = False
    if log_file is None and reporter is not None:
        log_file = reporter.start_tool(1, tool_idx, total_tools, display_name)
        own_tool_lifecycle = True

    # Pre-flight check first, so a reused output never skips it (verification only)
    cmd_base = prepare_funbgcex(reporter=None, explicit_path=funbgcex_script)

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

    clear_incomplete_funbgcex_run(sample_out)
    sample_out.mkdir(parents=True, exist_ok=True)
    staging_dir = sample_out / FUNBGCEX_STAGE_DIR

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
            "1",  # see the docstring: more workers would hide a crashed genome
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

    csv_file = sample_out / "allBGCs.csv"
    if not is_funbgcex_complete(sample_out):
        raise RuntimeError(
            f"FunBGCeX exited without writing {csv_file}: the run is incomplete (see {cmd_log})."
        )
    with open(csv_file, encoding="utf-8") as fh:
        bgc_count = max(0, sum(1 for line in fh if line.strip()) - 1)

    launched_package = cmd_base[1:] == ["-m", FUNBGCEX_LAUNCHER_MODULE]
    manifest = {
        "tool": FUNBGCEX_TOOL,
        # A user-supplied script is not version-checked, so it records no version.
        "version": installed_funbgcex_version() if launched_package else None,
        "pinned_version": FUNBGCEX_VERSION,
        "command": command,
        "bgc_count": bgc_count,
    }
    (sample_out / FUNBGCEX_MANIFEST_NAME).write_text(
        json.dumps(manifest, indent=2) + "\n", encoding="utf-8"
    )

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
